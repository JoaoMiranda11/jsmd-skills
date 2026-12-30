#!/usr/bin/env python3
__doc__ = """Find docs that may have gone stale: match commits that reached the deployed ref against the code paths each doc
says it depends on. Matching only; the agent writes the proposed edits.

Docs: every *.md and *.mdx under the entries in drift.docs. An entry is a folder on disk, or
{"repo": PATH, "ref": REF, "dir": DIR} to read DIR as committed at REF (a branch the clone has, e.g. origin/site,
fetched by you) without checking it out. A doc declares its sources in a section headed `## Source of truth`, one
bullet per glob, optionally scoped to a repo from deployed.repos:
  - `app/retry/**`          any listed repo
  - api: `app/retry/**`     only the repo named api
To keep the section off a rendered page, put it in a comment, each marker on its own line: `<!--` and `-->` in .md,
`{/*` and `*/}` in .mdx. The section ends at the comment's close. In .mdx no glob may contain `*/`.
Globs use fnmatch: `*` also crosses `/`, and `**/` may also match no folder (`app/**/x.py` matches app/x.py).
A section with no bullets is deliberate: the doc has no code source, so no commit links to it and it is not
reported as missing one. A doc without that section is linked weakly: only when its file name
(before the first dot) appears as a word in a commit subject.

Commits: those reachable from each repo's deployed ref (deployed.py's settings) and not from the last commit on its
first-parent line dated before local midnight of the start date, whatever their own date, merges left out. A
fast-forward or a reset to commits dated before then, or a ref created at one, is not seen. In a shallow clone, only
the commits dated from the start date on. A start on or before 1970-01-02 takes the whole history. Usage:
  drift.py [--since YYYY-MM-DD | --days N] [--repo NAME ...]
Prints JSON, in UTF-8 whatever the locale: docs with the commits that touch them, commits that touch no doc
(undocumented), docs without a Source of truth section, `unparsed`: {doc, line} for each bullet of that section that is
not one glob (a glob holds no space; write `?` or `*` for one), and `git`: for each doc read from a {repo, ref, dir}
entry that the output names, {repo: absolute path, ref, path} to read it with `git -C <repo> show <ref>:<path>`.
Where the system's file names are UTF-8, a byte that is not is printed as `\\udcXX`, XX being the byte, in a doc's name,
a repo's name, and the values of `git`: `caf\\udce9.md` is the file `$'caf\\xe9.md'`. In `files`, `subject`, and
`unparsed` it is replaced by U+FFFD: a name in `files` that holds one may not be the file's own.
"""

import argparse
import contextlib
from datetime import date, datetime, timedelta
from fnmatch import fnmatchcase
import importlib.util
from itertools import product
import json
import os
from pathlib import Path
import re
import subprocess
import sys

EARLIEST = date(1970, 1, 2)  # on or before it, in any time zone, no commit is older than the period
HEADING = re.compile(r"^##\s+source of truth\s*$", re.IGNORECASE)
CLOSE = re.compile(r"(-->|\*/\})\s*$")
BULLET = re.compile(r"^\s*[-*]\s+(?:([A-Za-z0-9._-]+):\s*)?`?([^`\s]+)`?\s*(?:\([^()]*\)\s*)?$")
ANY_BULLET = re.compile(r"^\s*[-*]\s+\S")


def load_sibling(name: str):
    spec = importlib.util.spec_from_file_location(f"jsmd_{name}", Path(__file__).with_name(f"{name}.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def sources_of(text: str) -> tuple[list[tuple[str | None, str]] | None, list[str]]:
    """Return (repo or None, glob) per bullet of the Source of truth section, or None when there is no section, and
    the section's bullets that are not one glob (a glob with a space, say), as written."""
    lines, found, inside, unparsed = text.splitlines(), None, False, []
    for line in lines:
        if HEADING.match(line.strip()):
            found, inside = [], True
            continue
        if inside and (line.startswith("#") or CLOSE.search(line)):
            inside = False
        if inside:
            match = BULLET.match(line)
            if match:
                found.append((match.group(1), match.group(2)))
            elif ANY_BULLET.match(line):
                unparsed.append(line.strip())
    return found, unparsed


def doc_entry(label: str, name: str, text: str, where: dict | None = None) -> dict:
    sources, unparsed = sources_of(text)
    stem = os.fsencode(name.split(".")[0]).decode("utf-8", "surrogateescape").lower()  # as in `raw_subject`
    return {"doc": label, "stem": stem, "sources": sources, "unparsed": unparsed, "git": where}


def folder(path: str, kind: str) -> Path:
    with contextlib.suppress(RuntimeError, UnicodeError):  # `~user` with no such user: say which entry it is
        found = Path(path).expanduser()
        if found.is_dir():
            return found
    raise RuntimeError(f"{kind} not found: {path}")


def read_docs(deployed, entries: list) -> list[dict]:
    docs = []
    for entry in entries:
        if isinstance(entry, dict):
            repo, ref = folder(entry["repo"], "docs repo"), deployed.for_git(entry["ref"], "drift.docs: ref")
            place = deployed.for_git(entry.get("dir") or ".", "drift.docs: dir")
            names = deployed.git_bytes(repo, "ls-tree", "-r", "-z", "--name-only", ref, "--", place).split(b"\0")
            for name in sorted(n for n in map(os.fsdecode, names) if n.endswith((".md", ".mdx"))):
                text = deployed.git(repo, "show", f"{ref}:{name}")
                docs.append(doc_entry(f"{repo.name}@{ref}:{name}", Path(name).name, text,
                                      {"repo": str(repo.resolve()), "ref": ref, "path": name}))
            continue
        root = folder(entry, "docs dir")
        for path in sorted(p for p in root.rglob("*") if p.suffix in (".md", ".mdx") and p.is_file()):
            docs.append(doc_entry(str(path), path.name, path.read_text(encoding="utf-8", errors="replace")))
    return docs


def commits(deployed, repo: dict, settings: dict, since: date) -> tuple[dict, list[dict]]:
    head = deployed.resolve(repo, settings)
    # Local midnight, not the current time of that day; -z keeps paths unquoted, so globs match them as written. NUL is
    # the one byte no name or subject holds. Two or more in a row come only between commits: the `:` keeps an empty
    # subject from making a pair, and a commit's files end in one each. With log.showSignature, git would write the
    # signature's check before the commit, out of the format.
    # The period holds what reached the ref in it, whatever the commit's date: log from the ref's tip at its start,
    # strictly before local midnight, as an instant: on the day a clock changes the second before midnight is not
    # 23:59:59 of the day before (--before takes a commit made at that very second; dates hold whole seconds).
    # From 1970-01-02 back that is the whole history. In a shallow clone the tip may lie past the clone's depth, and
    # everything the clone holds would count: there the commit date decides, as it did before.
    if since <= EARLIEST:
        span = [head["sha"]]
    else:
        midnight = int(datetime.combine(since, datetime.min.time()).astimezone().timestamp())
        if deployed.git(repo["path"], "rev-parse", "--is-shallow-repository").strip() == "true":
            span = [f"--since=@{midnight}", head["sha"]]
        else:
            start = deployed.git(repo["path"], "rev-list", "-1", "--first-parent", f"--before=@{midnight - 1}",
                                 head["sha"]).strip()
            span = [f"{start}..{head['sha']}" if start else head["sha"]]
    out = deployed.git_bytes(repo["path"], "log", "-z", "--no-merges", "--no-show-signature", "--name-only",
                             "--date=short", "--format=%x00%x00%h%x00%ad%x00:%s", *span)

    def printed(text: str) -> str:
        return deployed.as_text(text.encode("utf-8", "surrogateescape"))

    found = []
    for block in filter(None, re.split("\0{2,}", out.decode("utf-8", "surrogateescape"))):
        sha, day, subject, *files = block.split("\0")
        subject = subject.removeprefix(":")
        found.append({"repo": repo["name"], "sha": sha, "date": day, "subject": printed(subject),
                      "raw_subject": subject,
                      "files": [f for f in (printed(f).strip("\n") for f in files) if f]})
    return head, found


def glob_match(path: str, glob: str) -> bool:
    """fnmatch, except that each `**/` may also match no folder at all, as in .gitignore."""
    parts = glob.split("**/")
    for keep in product((True, False), repeat=len(parts) - 1):
        candidate = parts[0] + "".join(("**/" if k else "") + part for k, part in zip(keep, parts[1:]))
        if fnmatchcase(path, candidate):
            return True
    return False


def matches(doc: dict, commit: dict) -> list[str]:
    if doc["sources"] is None:
        return []
    return [f for f in commit["files"]
            if any((scope in (None, commit["repo"])) and glob_match(f, glob) for scope, glob in doc["sources"])]


def weak(doc: dict, commit: dict) -> bool:
    return doc["sources"] is None and re.search(rf"(?<!\w){re.escape(doc['stem'])}(?!\w)", commit["raw_subject"],
                                                 re.IGNORECASE) is not None


def reported(commit: dict, files: list[str]) -> dict:
    return {**{key: commit[key] for key in ("repo", "sha", "date", "subject")}, "files": files}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__.split("\n\n")[0],
        epilog=__doc__.split("\n\n", 1)[1], formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--config", type=Path, help="settings file (default: config.py's path)")
    parser.add_argument("--since", type=date.fromisoformat, help="first day to include")
    parser.add_argument("--days", type=int, help="days back from today (default: drift.days, else 7)")
    parser.add_argument("--repo", action="append", default=[], help="only these repos (default: every one)")
    args = parser.parse_args(argv)

    deployed = load_sibling("deployed")
    try:
        config = load_sibling("config")
        path = config.settings_path(args.config)
        cfg_all = deployed.deployed_settings(path)
        data, _ = config.load(path)
        drift = (data or {}).get("drift", {})
        if not drift.get("docs"):
            raise RuntimeError("no docs: set drift.docs to the folders (or {repo, ref, dir}) holding the docs")
        try:
            since = args.since or date.today() - timedelta(days=args.days or drift.get("days", 7))
        except OverflowError:  # more days than the calendar holds: the whole history
            since = date.min
        names = args.repo or [e.get("name") or Path(e["path"]).name for e in cfg_all.get("repos", [])]
        if not names:
            raise RuntimeError("no repos: list them under deployed.repos")
        docs = read_docs(deployed, drift["docs"])
        heads, every = [], []
        for name in names:
            head, found = commits(deployed, deployed.find_repo(name, cfg_all), cfg_all, since)
            heads.append({"repo": head["repo"], "ref": head["ref"], "sha": head["short"], "commits": len(found)})
            every += found
        touched, covered = [], set()
        for doc in docs:
            hits = []
            for commit in every:
                files = matches(doc, commit)
                if files:
                    covered.add((commit["repo"], commit["sha"]))
                    hits.append(reported(commit, files))
                elif weak(doc, commit):
                    hits.append(reported(commit, []))
            if hits:
                touched.append({"doc": doc["doc"], "link": "weak" if doc["sources"] is None else "strong",
                                "commits": hits})
        unparsed = [{"doc": d["doc"], "line": line} for d in docs for line in d["unparsed"]]
        missing = [d["doc"] for d in docs if d["sources"] is None]
        named = {d["doc"] for d in touched} | {u["doc"] for u in unparsed} | set(missing)
        result = {
            "since": since.isoformat(),
            "repos": heads,
            "docs": touched,
            "undocumented": [reported(c, c["files"]) for c in every
                             if (c["repo"], c["sha"]) not in covered and c["files"]],
            "no_source_of_truth": missing,
            "unparsed": unparsed,
            "git": {d["doc"]: d["git"] for d in docs if d["git"] and d["doc"] in named},
        }
    except Exception as error:  # config.py and deployed.py raise their own Refused
        if type(error).__name__ not in ("Refused", "RuntimeError", "TimeoutExpired") and not isinstance(error, OSError):
            raise
        print(f"refused: {error}", file=sys.stderr)
        return 1
    # JSON is UTF-8 in any locale; a byte of a name that is not UTF-8 is a lone surrogate here, printed as `\udcXX`
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    print(json.dumps(result, separators=(",", ":"), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
