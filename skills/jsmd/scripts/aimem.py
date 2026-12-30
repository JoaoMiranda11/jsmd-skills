#!/usr/bin/env python3
__doc__ = """Keep `memory` notes in an ai-memory server instead of .memory/ files, with the same ids, provenance and
staleness rules. The agent writes the fact text; this script derives the id, date, path and metadata.

Used only when the settings say "memory": {"backend": "ai-memory"}, but for `add`: without that setting it writes the
note as a .memory/<id>.md file at the top of the repository, and its line in .memory/INDEX.md. Optional keys: "url" (default
http://127.0.0.1:49374, or $AI_MEMORY_SERVER_URL), "workspace" (default "default"), "project" (default: the
name of the git top-level directory). The token, when the server needs one, comes from $AI_MEMORY_AUTH_TOKEN.

A note is the page jsmd/<id>.md:
  title         the subject
  body          the fact, a blank line, then "observed: <date> · source: <source> · trust: <trust>"
  tags          jsmd, trust-<trust>, and revoked once revoked
  source_files  the depends_on entries, as {path, commit} with the commit resolved to a full sha
The page jsmd/INDEX.md holds one line per note, "<id> · <subject> · <first line>[ · revoked]". Every write
changes the note and the index in one atomic batch, so the index never misses a note.

Commands (all print JSON):
  ping                                     backend, url, scope ("exists" or "new"), and that the server answers
  add --fact T --subject S --trust T --source S [--depends PATH@SHA ...]
                                           create the note; refuses when the id already exists
  update ID [--fact T] [--source S] [--trust T] [--depends PATH@SHA ...] [--drop PATH ...]
                                           change those fields; the id stays. --depends replaces the entry
                                           for the same path and keeps the others; --drop removes one.
                                           Refuses if the note changed since it was read
  get ID                                   the note, parsed
  index                                    L0: every note's index line
  search TEXT [--limit N]                  notes matching TEXT, with snippets
  check ID                                 git log each dependency since its commit, in the current checkout.
                                           Changed ones are listed and recorded as `stale` feedback; a commit
                                           missing from the checkout is listed as unknown and records nothing
  revoke ID --reason WHY                   tag it revoked and append the date and reason; never deletes

Exit codes: 0 done, 1 refused (the note was not written), 3 the store cannot be used (server unreachable or answering
with an error, settings invalid, backend not set to ai-memory...); the line printed says why.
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

try:
    import fcntl
except ImportError:  # no flock on this system: two adds at once may leave the index in either order
    fcntl = None

DEFAULT_URL = "http://127.0.0.1:49374"
PREFIX = "jsmd/"
INDEX = PREFIX + "INDEX.md"
INDEX_TITLE = "jsmd memory index"
RETRIES = 3
TRUST = ["user", "code", "doc", "inferred"]
DEPENDS = re.compile(r"^(?P<path>\S(?:.*\S)?)@(?P<sha>[0-9a-fA-F]{4,40})$")  # the last @ splits
META = re.compile(r"^observed: (?P<observed>\S+) · source: (?P<source>.*) · trust: (?P<trust>\S+)$")
NO_SCOPE = re.compile(r"^(workspace '[^']*' not found$|project '[^']*' not found in workspace )")
NO_PAGE = re.compile(r"^page \S+ not found in resolved scope")
INDEX_LINE = re.compile(r"^(?P<id>[0-9a-f]{12}) · ")


class Refused(Exception):
    """The request would break a rule, or the server refused it; nothing was written."""


class Unavailable(Exception):
    """No ai-memory backend to talk to."""


class FileStore(Unavailable):
    """The settings name no server, so notes are .memory/ files."""


class RpcError(Exception):
    """The server answered with a JSON-RPC error."""

    def __init__(self, tool: str, error: dict):
        super().__init__(f"{tool}: {error.get('message')}")
        self.message = error.get("message", "")
        self.data = error.get("data") or {}

    @property
    def no_scope(self) -> bool:
        return bool(NO_SCOPE.match(self.message))

    @property
    def no_page(self) -> bool:
        return bool(NO_PAGE.match(self.message))

    @property
    def precondition(self) -> bool:
        return self.data.get("reason") == "precondition_failed"


def load_sibling(name: str):
    spec = importlib.util.spec_from_file_location(f"jsmd_{name}", Path(__file__).with_name(f"{name}.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, encoding="utf-8", check=True).stdout.strip()


def settings(config_file: Path | None) -> dict:
    config = load_sibling("config")
    try:
        path = config.settings_path(config_file)
    except config.Refused as error:
        raise Refused(str(error)) from None
    data, errors = config.load(path)
    if errors:
        raise Unavailable(f"settings at {path} are invalid; run config.py check")
    memory = (data or {}).get("memory", {})
    if memory.get("backend") != "ai-memory":
        raise FileStore("settings do not set memory.backend to ai-memory; use .memory/ files")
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
            raise RpcError(tool, reply["error"])
        result = reply["result"]
        text = result["content"][0]["text"] if result.get("content") else "{}"
        if result.get("isError"):
            raise Refused(f"{tool}: {text}")
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            return {"text": text}


def note_id(fact: str) -> str:
    """Hash the fact as it is stored, without surrounding whitespace, so "fact\n" and "fact" share an id."""
    return hashlib.sha256(fact.strip().encode("utf-8")).hexdigest()[:12]


def depends(entries: list[str]) -> list[dict]:
    out = []
    for entry in entries:
        match = DEPENDS.match(entry)
        if not match:
            raise Refused(f"dependency {entry!r} must look like path/to/file@sha")
        try:
            sha = git("rev-parse", "--verify", f"{match['sha']}^{{commit}}")
        except (subprocess.CalledProcessError, FileNotFoundError):
            raise Refused(f"commit {match['sha']!r} is not in this repository")
        out.append({"path": match["path"], "commit": sha})
    return out


def merge_depends(current: list[dict], new: list[dict], drop: list[str]) -> list[dict]:
    """New entries replace the entry for the same path; --drop removes a path; every other entry stays."""
    unknown = sorted(set(drop) - {d["path"] for d in current})
    if unknown:
        raise Refused(f"cannot drop {', '.join(unknown)}: not a dependency of this note")
    replaced = {d["path"] for d in new} | set(drop)
    return [d for d in current if d["path"] not in replaced] + new


def body_of(note: dict) -> str:
    meta = f"observed: {note['observed']} · source: {note['source']} · trust: {note['trust']}"
    lines = [note["fact"].strip(), "", meta]
    return "\n".join(lines + note["revocations"]) + "\n"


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
            "depends_on": [{"path": s["path"], "commit": s["commit"]} for s in front.get("source_files") or []],
            "revocations": lines[meta_at + 1:]}


def shown(note: dict) -> dict:
    return {**note, "depends_on": [f"{d['path']}@{d['commit']}" for d in note["depends_on"]]}


def get(client: Client, ident: str) -> dict:
    try:
        return parse(client.call("memory_read_page", {"path": f"{PREFIX}{ident}.md"}))
    except RpcError as error:
        if error.no_scope or error.no_page:
            raise Refused(f"note {ident} not found")
        raise Refused(str(error))


def read_index(client: Client) -> tuple[str | None, list[str], bool]:
    """Return the index page id, its entry lines, and whether the scope exists."""
    try:
        page = client.call("memory_read_page", {"path": INDEX})
    except RpcError as error:
        if error.no_scope:
            return None, [], False
        if error.no_page:
            return None, [], True
        raise Refused(str(error))
    return page.get("page_id"), [l for l in page.get("body", "").split("\n") if INDEX_LINE.match(l)], True


def index_line(note: dict) -> str:
    first = note["fact"].strip().splitlines()[0]
    return f"{note['id']} · {note['subject']} · {first}" + (" · revoked" if note["status"] == "revoked" else "")


def page_entry(note: dict, **precondition) -> dict:
    tags = ["jsmd", f"trust-{note['trust']}"] + (["revoked"] if note["status"] == "revoked" else [])
    return {"path": f"{PREFIX}{note['id']}.md", "title": note["subject"], "kind": "fact", "tags": tags,
            "source_files": note["depends_on"], "body": body_of(note), **precondition}


def save(client: Client, note: dict, **precondition) -> dict:
    """Write the note and its index line in one atomic batch. Nothing is written when the batch fails, so a
    batch refused only because the index moved is re-read and retried."""
    for _ in range(RETRIES):
        index_id, lines, scope_exists = read_index(client)
        if not scope_exists:
            try:  # the batch never creates a project; an empty index page does, and is harmless if it races
                client.call("memory_write_page", {"path": INDEX, "title": INDEX_TITLE, "tags": ["jsmd-index"],
                                                  "body": f"# {INDEX_TITLE}\n", "create_only": True})
            except RpcError as error:
                if not error.precondition:
                    raise Refused(str(error))
            continue
        lines = [l for l in lines if INDEX_LINE.match(l)["id"] != note["id"]] + [index_line(note)]
        index_pre = {"expected_page_id": index_id} if index_id else {"create_only": True}
        index_page = {"path": INDEX, "title": INDEX_TITLE, "tags": ["jsmd-index"],
                      "body": "\n".join([f"# {INDEX_TITLE}", ""] + lines) + "\n", **index_pre}
        try:
            reply = client.call("memory_write_pages_batch", {"pages": [page_entry(note, **precondition), index_page]})
        except RpcError as error:
            if error.precondition and error.data.get("path") == INDEX:
                continue
            if error.precondition:
                raise Refused(f"{error.data.get('path')} changed or already exists "
                              f"(current {error.data.get('current_page_id')})")
            raise Refused(str(error))
        page = (reply.get("pages") or [{}])[0]
        return {"id": note["id"], "page_id": page.get("page_id") or page.get("id"), "path": f"{PREFIX}{note['id']}.md"}
    raise Refused(f"{INDEX} kept changing during {RETRIES} attempts; nothing was written")


def check(client: Client, ident: str) -> dict:
    try:
        git("rev-parse", "--show-toplevel")
    except (subprocess.CalledProcessError, FileNotFoundError):
        raise Refused("run check inside the repository the note depends on")
    note = get(client, ident)
    changed, unknown = [], []
    for dep in note["depends_on"]:
        label = f"{dep['path']}@{dep['commit'][:12]}"
        try:
            git("cat-file", "-e", f"{dep['commit']}^{{commit}}")
        except subprocess.CalledProcessError:
            unknown.append(label)
            continue
        # Paths are relative to the repo root and literal, whichever subfolder check runs from.
        log = git("log", "--oneline", f"{dep['commit']}..HEAD", "--", f":(top,literal){dep['path']}")
        if log:
            changed.append({"depends_on": label, "commits": log.splitlines()})
    if changed:
        reason = "changed since observed: " + ", ".join(c["depends_on"] for c in changed)
        client.call("memory_feedback", {"path": f"{PREFIX}{ident}.md", "signal": "stale", "reason": reason[:500]})
    return {"id": ident, "stale": bool(changed), "changed": changed, "unknown": unknown}


def scalar(value: str) -> str:
    """The value as YAML reads it back: plain when it is words and paths, else a JSON string, which is a YAML one."""
    plain = (re.fullmatch(r"[A-Za-z_/][\w ./@,()+~-]*", value)
             and value.lower() not in ("true", "false", "yes", "no", "on", "off", "null", "y", "n"))
    return value if plain else json.dumps(value, ensure_ascii=False)


def add_file(args, today: str) -> dict:
    """`add` with the file store: .memory/<id>.md at the top of the repository, and its line in INDEX.md, under a lock
    on the index. A fact already stored is refused, but for one whose index line is missing, which gets it."""
    fact = args.fact.strip()
    for field, value in (("fact", fact), ("subject", args.subject), ("source", args.source)):
        if not value.strip() or (field != "fact" and len(value.splitlines()) != 1):
            raise Refused(f"--{field} must be {'given' if field == 'fact' else 'one line of text'}")
    try:
        folder = Path(git("rev-parse", "--show-toplevel")) / ".memory"
    except (subprocess.CalledProcessError, FileNotFoundError):
        raise Refused("run add inside the repository the note is about") from None
    needs = [f"  - {scalar(d['path'] + '@' + d['commit'][:12])}" for d in depends(args.depends)]
    ident = note_id(fact)
    out = {"id": ident, "path": f".memory/{ident}.md", "backend": "files"}
    text = "\n".join(["---", f"id: {json.dumps(ident) if re.fullmatch('[0-9]+(e[0-9]+)?', ident) else ident}", f"observed: {today}", f"source: {scalar(args.source.strip())}",
                      f"trust: {args.trust}", *(["depends_on:", *needs] if needs else ["depends_on: []"]),
                      "status: active", "---", fact]) + "\n"
    folder.mkdir(exist_ok=True)
    with (folder / "INDEX.md").open("a+", encoding="utf-8") as index:
        if fcntl is not None:
            fcntl.flock(index, fcntl.LOCK_EX)  # held until the file closes: one add at a time
        index.seek(0)
        before = index.read()
        note, status = folder / f"{ident}.md", "active"
        stored = note.read_text(encoding="utf-8") if note.exists() else ""
        if stored.strip():
            if any(line.startswith(f"{ident} · ") for line in before.splitlines()):
                raise Refused(f"{out['path']} already exists: the same fact is stored; update that note")
            if stored.split("\n---\n", 1)[-1].strip().splitlines() != fact.splitlines():
                raise Refused(f"{out['path']} holds another text and has no index line: add the line for it by hand")
            out["note"] = "already stored; its index line was missing and is back"
            status = "revoked" if "\nstatus: revoked\n" in stored.split("\n---\n", 1)[0] + "\n" else status
        else:
            draft = note.with_suffix(".tmp")
            draft.write_text(text, encoding="utf-8")
            os.replace(draft, note)  # whole or not there: a stopped add leaves no half note
            if any(line.startswith(f"{ident} · ") for line in before.splitlines()):
                return {**out, "note": "its index line was there; the note was missing or empty and is back"}
        line = index_line({"id": ident, "subject": args.subject.strip(), "fact": fact, "status": status})
        index.write(("\n" if before and not before.endswith("\n") else "") + line + "\n")
    return out


def main(argv: list[str] | None = None) -> int:
    # UTF-8 in any locale, as config.py prints: a legacy code page stopped a print after the write
    if sys.stdout:  # None when it is closed; stderr keeps the locale's encoding, as in config.py
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(
        description=__doc__.split("\n\n")[0],
        epilog=__doc__.split("\n\n", 1)[1], formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--config", type=Path, help="settings file (default: config.py's path)")
    parser.add_argument("--today", type=date.fromisoformat, help="YYYY-MM-DD to record as observed, instead of the clock (for tests)")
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
    update_cmd.add_argument("--depends", action="append", default=[], metavar="PATH@SHA")
    update_cmd.add_argument("--drop", action="append", default=[], metavar="PATH")
    for name in ("get", "check"):
        commands.add_parser(name, help=f"{name} one note").add_argument("id")
    commands.add_parser("index", help="L0 list of every note")
    search_cmd = commands.add_parser("search", help="notes matching a text")
    search_cmd.add_argument("text")
    search_cmd.add_argument("--limit", type=int, default=10)
    revoke_cmd = commands.add_parser("revoke", help="mark a note revoked")
    revoke_cmd.add_argument("id")
    revoke_cmd.add_argument("--reason", required=True)
    args = parser.parse_args(argv)
    today = (args.today or date.today()).isoformat()

    try:
        try:
            cfg = settings(args.config)
        except FileStore:
            if args.command != "add":
                raise
            print(json.dumps(add_file(args, today), separators=(",", ":"), ensure_ascii=False))
            return 0
        client = Client(cfg)
        if args.command == "ping":
            _, _, scope_exists = read_index(client)
            result = {"backend": "ai-memory", "url": cfg["url"], "workspace": cfg["workspace"],
                      "project": cfg["project"], "scope": "exists" if scope_exists else "new", "reachable": True}
        elif args.command == "add":
            note = {"id": note_id(args.fact), "subject": args.subject, "fact": args.fact.strip(), "observed": today,
                    "source": args.source, "trust": args.trust, "status": "active", "revocations": [],
                    "depends_on": depends(args.depends)}
            result = save(client, note, create_only=True)
        elif args.command == "update":
            note = get(client, args.id)
            note["depends_on"] = merge_depends(note["depends_on"], depends(args.depends), args.drop)
            for field in ("fact", "source", "trust"):
                note[field] = getattr(args, field) or note[field]
            note["observed"] = today
            result = save(client, note, expected_page_id=note["page_id"])
        elif args.command == "get":
            result = shown(get(client, args.id))
        elif args.command == "index":
            _, lines, _ = read_index(client)
            result = {"notes": lines}
        elif args.command == "search":
            try:
                hits = client.call("memory_query", {"query": args.text, "path_prefix": PREFIX, "tag": "jsmd",
                                                    "limit": min(args.limit, 100)}).get("hits", [])
            except RpcError as error:
                if not error.no_scope:
                    raise Refused(str(error))
                hits = []
            result = [{"id": h["path"][len(PREFIX):-3], "subject": h.get("title"), "snippet": h.get("snippet")}
                      for h in hits if h.get("path") != INDEX]
        elif args.command == "check":
            result = check(client, args.id)
        else:
            note = get(client, args.id)
            if note["status"] == "revoked":
                raise Refused(f"note {args.id} is already revoked")
            note["status"] = "revoked"
            note["revocations"] = note["revocations"] + [f"revoked: {today} · {args.reason}"]
            save(client, note, expected_page_id=note["page_id"])
            result = {"id": args.id, "status": "revoked"}
    except (Refused, RpcError) as error:
        print(f"refused: {error}", file=sys.stderr)
        return 1
    except Unavailable as error:
        print(f"unavailable: {error}", file=sys.stderr)
        return 3
    print(json.dumps(result, separators=(",", ":"), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
