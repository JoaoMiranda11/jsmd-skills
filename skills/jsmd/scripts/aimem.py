#!/usr/bin/env python3
"""Keep `memory` notes in an ai-memory server instead of .memory/ files, with the same ids, provenance and
staleness rules. The agent writes the fact text; this script derives the id, date, path and metadata.

Used only when the settings say "memory": {"backend": "ai-memory"}. Optional keys: "url" (default
http://127.0.0.1:49374, or $AI_MEMORY_SERVER_URL), "workspace" (default "default"), "project" (default: the
name of the git top-level directory). The token, when the server needs one, comes from $AI_MEMORY_AUTH_TOKEN.

A note is the page jsmd/<id>.md:
  title         the subject
  body          the fact, a blank line, then "observed: <date> · source: <source> · trust: <trust>"
  tags          jsmd, trust-<trust>, and revoked once revoked
  source_files  the depends_on entries, as {path, commit} with the commit resolved to a full sha

Commands (all print JSON):
  ping                                     backend, url, scope, and whether the server answers
  add --fact T --subject S --trust T --source S [--depends PATH@SHA ...]
                                           create the note; refuses when the id already exists
  update ID [--fact T] [--source S] [--trust T] [--depends PATH@SHA ...]
                                           replace those fields; the id stays; refuses if the page changed
  get ID                                   the note, parsed
  index [--limit N]                        L0: id, subject, first line of each recent note (cap 100)
  search TEXT [--limit N]                  notes matching TEXT, with snippets
  check ID                                 git log each dependency since its commit; changed ones are
                                           recorded as `stale` feedback and listed
  revoke ID --reason WHY                   tag it revoked and append the date and reason; never deletes

Exit codes: 0 done, 1 refused (nothing written), 3 server unavailable or backend not set to ai-memory.
"""

import argparse
from datetime import date
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import urllib.error
import urllib.request

DEFAULT_URL = "http://127.0.0.1:49374"
PREFIX = "jsmd/"
TRUST = ["user", "code", "doc", "inferred"]
DEPENDS = re.compile(r"^(?P<path>[^@\s]+)@(?P<sha>[0-9a-fA-F]{4,40})$")
META = re.compile(r"^observed: (?P<observed>\S+) · source: (?P<source>.*) · trust: (?P<trust>\S+)$")


class Refused(Exception):
    """The request would break a rule; nothing was written."""


class Unavailable(Exception):
    """No ai-memory backend to talk to."""


def load_sibling(name: str):
    spec = importlib.util.spec_from_file_location(f"jsmd_{name}", Path(__file__).with_name(f"{name}.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, encoding="utf-8", check=True).stdout.strip()


def settings(config_file: Path | None) -> dict:
    config = load_sibling("config")
    data, _ = config.load((config_file or config.default_path()).expanduser())
    memory = (data or {}).get("memory", {})
    if memory.get("backend") != "ai-memory":
        raise Unavailable("settings do not set memory.backend to ai-memory; use .memory/ files")
    try:
        project = memory.get("project") or Path(git("rev-parse", "--show-toplevel")).name
    except (subprocess.CalledProcessError, FileNotFoundError):
        raise Unavailable("no memory.project in the settings and not inside a git repository")
    return {"url": memory.get("url") or os.environ.get("AI_MEMORY_SERVER_URL") or DEFAULT_URL,
            "workspace": memory.get("workspace") or "default", "project": project}


class Client:
    def __init__(self, cfg: dict):
        self.url = cfg["url"].rstrip("/") + "/mcp"
        self.scope = {"workspace": cfg["workspace"], "project": cfg["project"]}

    def call(self, tool: str, arguments: dict) -> dict:
        payload = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                   "params": {"name": tool, "arguments": {**self.scope, **arguments}}}
        headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
        if os.environ.get("AI_MEMORY_AUTH_TOKEN"):
            headers["Authorization"] = f"Bearer {os.environ['AI_MEMORY_AUTH_TOKEN']}"
        request = urllib.request.Request(self.url, json.dumps(payload).encode(), headers)
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                reply = json.load(response)
        except urllib.error.HTTPError as error:
            raise Unavailable(f"{self.url} answered HTTP {error.code}")
        except (urllib.error.URLError, OSError) as error:
            raise Unavailable(f"{self.url} unreachable: {getattr(error, 'reason', error)}")
        if "error" in reply:
            data = reply["error"].get("data") or {}
            if data.get("reason") == "precondition_failed":
                raise Refused(f"{data.get('path')} changed or already exists (current {data.get('current_page_id')})")
            if "not found" in reply["error"].get("message", ""):
                raise Refused(reply["error"]["message"])
            raise Unavailable(f"{tool}: {reply['error'].get('message')}")
        result = reply["result"]
        text = result["content"][0]["text"] if result.get("content") else "{}"
        if result.get("isError"):
            raise Refused(f"{tool}: {text}")
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            return {"text": text}


def note_id(fact: str) -> str:
    return hashlib.sha256(fact.encode("utf-8")).hexdigest()[:12]


def depends(entries: list[str]) -> list[dict]:
    out = []
    for entry in entries:
        match = DEPENDS.match(entry)
        if not match:
            raise Refused(f"dependency {entry!r} must look like path/to/file@sha")
        try:
            sha = git("rev-parse", "--verify", f"{match['sha']}^{{commit}}")
        except subprocess.CalledProcessError:
            raise Refused(f"commit {match['sha']!r} is not in this repository")
        out.append({"path": match["path"], "commit": sha})
    return out


def body_of(fact: str, observed: str, source: str, trust: str, revocations: list[str]) -> str:
    lines = [fact.strip(), "", f"observed: {observed} · source: {source} · trust: {trust}"]
    return "\n".join(lines + revocations) + "\n"


def parse(page: dict) -> dict:
    """Turn a read_page result back into a note."""
    lines = page.get("body", "").rstrip("\n").split("\n")
    meta_at = next((i for i, line in enumerate(lines) if META.match(line)), None)
    if meta_at is None:
        raise Refused(f"{page.get('path')} is not a jsmd note (no observed/source/trust line)")
    meta = META.match(lines[meta_at])
    front = page.get("frontmatter") or {}
    tags = front.get("tags") or []
    return {"id": page["path"][len(PREFIX):-3], "page_id": page.get("page_id"), "subject": page.get("title"),
            "fact": "\n".join(lines[:meta_at]).strip(), "observed": meta["observed"], "source": meta["source"],
            "trust": meta["trust"], "status": "revoked" if "revoked" in tags else "active",
            "depends_on": [f"{s['path']}@{s['commit']}" for s in front.get("source_files") or []],
            "revocations": lines[meta_at + 1:]}


def write(client: Client, note: dict, deps: list[dict], **precondition) -> dict:
    tags = ["jsmd", f"trust-{note['trust']}"] + (["revoked"] if note["status"] == "revoked" else [])
    return client.call("memory_write_page", {
        "path": f"{PREFIX}{note['id']}.md", "title": note["subject"], "kind": "fact", "tags": tags,
        "source_files": deps, **precondition,
        "body": body_of(note["fact"], note["observed"], note["source"], note["trust"], note["revocations"]),
    })


def get(client: Client, ident: str) -> dict:
    return parse(client.call("memory_read_page", {"path": f"{PREFIX}{ident}.md"}))


def as_deps(entries: list[str]) -> list[dict]:
    return [dict(zip(("path", "commit"), entry.rsplit("@", 1))) for entry in entries]


def check(client: Client, ident: str) -> dict:
    note = get(client, ident)
    changed = []
    for dep in as_deps(note["depends_on"]):
        try:
            log = git("log", "--oneline", f"{dep['commit']}..HEAD", "--", dep["path"])
        except subprocess.CalledProcessError:
            log = "unknown: commit not in this checkout"
        if log:
            changed.append({"depends_on": f"{dep['path']}@{dep['commit'][:12]}", "commits": log.splitlines()})
    if changed:
        reason = "changed since observed: " + ", ".join(c["depends_on"] for c in changed)
        client.call("memory_feedback", {"path": f"{PREFIX}{ident}.md", "signal": "stale", "reason": reason[:500]})
    return {"id": ident, "stale": bool(changed), "changed": changed}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__.split("\n\n")[0],
        epilog=__doc__.split("\n\n", 1)[1], formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--config", type=Path, help="settings file (default: config.py's path)")
    parser.add_argument("--today", help="YYYY-MM-DD to record as observed, instead of the clock (for tests)")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("ping", help="is the backend set and answering")
    add_cmd = commands.add_parser("add", help="create a note")
    add_cmd.add_argument("--fact", required=True)
    add_cmd.add_argument("--subject", required=True)
    add_cmd.add_argument("--trust", required=True, choices=TRUST)
    add_cmd.add_argument("--source", required=True)
    add_cmd.add_argument("--depends", action="append", default=[], metavar="PATH@SHA")
    update_cmd = commands.add_parser("update", help="change a note, keeping its id")
    update_cmd.add_argument("id")
    update_cmd.add_argument("--fact")
    update_cmd.add_argument("--source")
    update_cmd.add_argument("--trust", choices=TRUST)
    update_cmd.add_argument("--depends", action="append", metavar="PATH@SHA")
    for name in ("get", "check"):
        commands.add_parser(name, help=f"{name} one note").add_argument("id")
    index_cmd = commands.add_parser("index", help="L0 list of recent notes")
    index_cmd.add_argument("--limit", type=int, default=100)
    search_cmd = commands.add_parser("search", help="notes matching a text")
    search_cmd.add_argument("text")
    search_cmd.add_argument("--limit", type=int, default=10)
    revoke_cmd = commands.add_parser("revoke", help="mark a note revoked")
    revoke_cmd.add_argument("id")
    revoke_cmd.add_argument("--reason", required=True)
    args = parser.parse_args(argv)
    today = args.today or date.today().isoformat()

    try:
        cfg = settings(args.config)
        client = Client(cfg)
        if args.command == "ping":
            client.call("memory_status", {})
            result = {"backend": "ai-memory", "url": cfg["url"], "workspace": cfg["workspace"],
                      "project": cfg["project"], "reachable": True}
        elif args.command == "add":
            note = {"id": note_id(args.fact), "subject": args.subject, "fact": args.fact, "observed": today,
                    "source": args.source, "trust": args.trust, "status": "active", "revocations": []}
            written = write(client, note, depends(args.depends), create_only=True)
            result = {"id": note["id"], "page_id": written.get("page_id"), "path": written.get("path")}
        elif args.command == "update":
            note = get(client, args.id)
            deps = depends(args.depends) if args.depends else as_deps(note["depends_on"])
            for field in ("fact", "source", "trust"):
                note[field] = getattr(args, field) or note[field]
            note["observed"] = today
            written = write(client, note, deps, expected_page_id=note["page_id"])
            result = {"id": args.id, "page_id": written.get("page_id"), "path": written.get("path")}
        elif args.command == "get":
            result = get(client, args.id)
        elif args.command == "index":
            pages = client.call("memory_recent", {"limit": min(args.limit, 100)}).get("hits", [])
            notes = [p for p in pages if p.get("path", "").startswith(PREFIX)]
            result = {"notes": [{"id": p["path"][len(PREFIX):-3], "subject": p.get("title")} for p in notes],
                      "capped": len(pages) >= min(args.limit, 100)}
        elif args.command == "search":
            hits = client.call("memory_query", {"query": args.text, "path_prefix": PREFIX, "tag": "jsmd",
                                                "limit": min(args.limit, 100)}).get("hits", [])
            result = [{"id": h["path"][len(PREFIX):-3], "subject": h.get("title"), "snippet": h.get("snippet")}
                      for h in hits]
        elif args.command == "check":
            result = check(client, args.id)
        else:
            note = get(client, args.id)
            if note["status"] == "revoked":
                raise Refused(f"note {args.id} is already revoked")
            note["status"] = "revoked"
            note["revocations"] = note["revocations"] + [f"revoked: {today} · {args.reason}"]
            write(client, note, as_deps(note["depends_on"]), expected_page_id=note["page_id"])
            result = {"id": args.id, "status": "revoked"}
    except Refused as error:
        print(f"refused: {error}", file=sys.stderr)
        return 1
    except Unavailable as error:
        print(f"unavailable: {error}", file=sys.stderr)
        return 3
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
