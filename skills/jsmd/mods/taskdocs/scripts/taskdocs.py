#!/usr/bin/env python3
__doc__ = """Keep one folder of documents per tracker item, grouped by epic, for the jsmd taskdocs mod.

Layout under the root (mods.taskdocs.settings.dir, default ~/.local/share/jsmd/taskdocs):

  <EPIC>-<slug>/epic.md                    the epic's goal and one row per task
  <EPIC>-<slug>/.id                        the epic's exact id, so `combat` is never found in `combat-ai`
  <EPIC>-<slug>/<ID>-<slug>/scope.md       problem, acceptance criteria, in and out, decisions
                            timeline.md    one line per event, append only
                            plan-vX.Y.Z.md one file per plan version, never edited after the next exists
                            resume.md      the current summary for a person, rewritten
                            evidence/ drafts/  created empty with the folder
                            .id            the item's exact id, so two ids with one folder name never share it

An item without an epic goes under the `no_epic` folder (default _no-epic).

Commands:
  where ID [--read-only]
                       print, as JSON, the item's folder, its files, and its plan versions; in a folder
                       that lacks them it also creates the empty `evidence/` and `drafts/`, unless
                       --read-only, which creates nothing (both paths are still printed). Without a
                       folder `dir` is null and `create` says whether the `auto` setting asks a mode to
                       create it. Either way `older` lists the notes kept before this layout that exist,
                       each with a `state`: `new` (scope.md does not cite the path, or there is no scope),
                       `changed` (cited, but modified after scope.md was written), or `in scope`
  list [--epic EPIC]   print, as JSON, every item with its epic and last timeline line
  init ID --title T [--epic EPIC --epic-title T] [--link URL]
                       create the item's folder and its scope, timeline, and resume from the mod's
                       templates, and the epic's folder and epic.md when new; never overwrites. One
                       init runs at a time under the root, so sessions started together lose no row; it
                       locks with `fcntl`, or with `msvcrt` on Windows. An init that waits 30 s for
                       another one gives up and exits 1
  log ID TEXT [--source S]
                       append "- YYYY-MM-DD HH:MM · TEXT · S" to the item's timeline, local time now
  plan ID --bump major|minor|patch
                       create the next plan file from the template (v1.0.0 for the first, whatever
                       the bump) and print, as JSON, its path, version, and the previous plan's path

The settings come from `config.py get mods.taskdocs.settings`; --dir overrides the root. `older` is a list of
absolute or ~/ paths or globs holding `{id}`, such as "~/notes/{id}.md" or "~/old/{id}-*"; the id is matched
without case, like the folders. The schema refuses a wildcard next to `{id}`, which would also match another
item's id, and `**`: `where` is every mode's first call and must not walk a tree, so write one `*` per level.
"""

import argparse
import contextlib
import datetime
import errno
import glob
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import unicodedata

try:
    import fcntl
except ImportError:
    fcntl = None
msvcrt = None
if fcntl is None:
    try:
        import msvcrt
    except ImportError:
        pass

MOD_DIR = Path(__file__).resolve().parents[1]
CONFIG = MOD_DIR.parents[1] / "scripts" / "config.py"
TEMPLATES = MOD_DIR / "templates"
NO_HOME = 3  # config.py's exit code for a settings path of a user that does not exist
INVALID = 4  # its exit code for a settings file with errors, whose text may end in any words
DEFAULTS = {"dir": "~/.local/share/jsmd/taskdocs", "no_epic": "_no-epic", "slug_words": 5, "auto": False,
            "older": []}
ITEM_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._#/-]*$")
PLAN = re.compile(r"^plan-v(\d+)\.(\d+)\.(\d+)\.md$")
FILES = ("scope.md", "timeline.md", "resume.md")
LOCK_WAIT = 30  # seconds an init waits for another init before it refuses
LOCK_UNSUPPORTED = {errno.ENOSYS, errno.EOPNOTSUPP, errno.EINVAL, errno.ENOLCK}  # no lock here, not a busy one


def settings(root: str | None) -> dict:
    result = subprocess.run([sys.executable, str(CONFIG), "get", "mods.taskdocs.settings"],
                            capture_output=True, encoding="utf-8", timeout=10,
                            env={**os.environ, "PYTHONIOENCODING": "utf-8"})  # else its errors come in the locale's
    if result.returncode == NO_HOME:  # before the words below: the line ends in a path, which may end in them
        sys.exit(result.stderr.removesuffix("\n"))
    # the end of the line, never a part of it: an error of the file quotes its path, which may hold the words
    if result.returncode == INVALID or (
            result.returncode != 0 and not result.stderr.endswith((": not set\n", ": no settings file\n"))):
        sys.exit(f"taskdocs settings could not be read:\n{result.stderr.strip()}")
    found = json.loads(result.stdout) if result.returncode == 0 else {}
    merged = {**DEFAULTS, **found}
    if root:
        merged["dir"] = root
    try:
        merged["dir"] = Path(merged["dir"]).expanduser()
    except (RuntimeError, UnicodeError):  # `~user` with no such user; UnicodeError: a name no user can have
        name = "--dir" if root else "mods.taskdocs.settings.dir"
        sys.exit(f"refused: {name}: no home folder for {merged['dir']!r}")
    return merged


def slugify(title: str, words: int) -> str:
    ascii_text = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode("ascii")
    return "-".join(re.findall(r"[a-z0-9]+", ascii_text.lower())[:max(words, 1)])


def safe_id(item: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "-", item).strip("-")


def modified(path: Path) -> float:
    """When the note last changed; for a folder, the newest of it and everything under it. An entry that cannot
    be read, such as a broken link or a file deleted meanwhile, is skipped."""
    newest = 0.0
    for entry in (path, *(Path(folder, name) for folder, dirs, files in os.walk(path) for name in dirs + files)):
        with contextlib.suppress(OSError):
            newest = max(newest, entry.stat().st_mtime)
    return newest


def cites(text: str, path: str) -> bool:
    """Whether the scope names this very path: not one that only starts with it (`…/ABC-12-plan-v2` does not cite
    `…/ABC-12-plan`) or ends with it. Only a folder's own path cites it, with or without a trailing separator: a
    file inside it (`…/ABC-12-plan/a.md`) does not. Inside backticks the whole span is the path, so
    `` `…/ABC-12.md backup` `` does not cite `…/ABC-12.md`; a `:line` after it still does."""
    for span in re.findall(r"`([^`\n]+)`", text):
        if re.fullmatch(re.escape(path) + r"(?:[/\\]|:\d[\d-]*)?", span.strip()):
            return True
    outside = re.sub(r"`[^`\n]+`", " ", text)
    return bool(re.search(r"(?<![\w/\\.~-])" + re.escape(path) + r"(?![\w-]|\.\w|[/\\](?![.,;:)\]|]*(?:\s|$)))", outside))


def older(patterns: list[str], item: str, scope: Path | None) -> list[dict]:
    """The existing paths the `older` patterns name for this item, in the settings' order, each once. The id
    matches without case: each of its letters becomes a glob class of both cases. A path is `in scope` when
    scope.md cites it, as printed here or with `~` for the home folder, and was written after the note changed."""
    written = scope.stat().st_mtime if scope and scope.is_file() else None
    def any_case(text: str) -> str:
        return "".join(f"[{c.lower()}{c.upper()}]" if c.isalpha() else glob.escape(c) for c in text)

    as_written = (item,) if ".." not in re.split(r"[/\\]", item) else ()  # never a path out of the pattern's folder
    names = [any_case(name) for name in dict.fromkeys((*as_written, safe_id(item)))]  # as written, then as a slug
    paths = []
    for pattern in patterns:
        for name in names:
            for path in sorted(glob.glob(str(Path(pattern.replace("{id}", name)).expanduser()))):
                if path not in paths:
                    paths.append(path)
    text = scope.read_text(encoding="utf-8") if written is not None else ""
    home = str(Path.home())
    found = []
    for path in paths:
        short = "~" + path[len(home):] if path.startswith(home + os.sep) else path
        if not cites(text, path) and not cites(text, short):
            state = "new"
        else:
            state = "changed" if modified(Path(path)) > written else "in scope"
        found.append({"path": path, "state": state})
    return found


def folder_name(item: str, title: str | None, words: int) -> str:
    safe = safe_id(item)
    slug = slugify(title or "", words)
    return f"{safe}-{slug}" if slug else safe


def owner(folder: Path, heading_in: str = "scope.md") -> str | None:
    """The id an item folder, or an epic's with heading_in epic.md, belongs to: its `.id` file, else (missing or
    blank) the `# <id>: ` heading of that file, else None (unknown, as for a folder made before either existed)."""
    with contextlib.suppress(OSError, UnicodeDecodeError):
        if text := (folder / ".id").read_text(encoding="utf-8").strip():
            return text
    with contextlib.suppress(OSError, UnicodeDecodeError):
        with (folder / heading_in).open(encoding="utf-8-sig") as handle:  # a byte order mark is not the heading's
            heading = re.match(r"# (.+?):(?:\s|$)", handle.readline())  # `# <id>: ` or, with no title, `# <id>:`
        return heading.group(1) if heading else None
    return None


def candidates(root: Path, item: str) -> list[Path]:
    """Every folder named <item> or <item>-<slug> in any epic, matched without case, in epic then name order."""
    if not root.is_dir():
        return []
    safe = safe_id(item).lower()
    return [path for epic in sorted(p for p in root.iterdir() if p.is_dir()) for path in sorted(epic.iterdir())
            if path.is_dir() and (path.name.lower() == safe or path.name.lower().startswith(safe + "-"))]


def find_item(root: Path, item: str) -> Path | None:
    """The item's folder: the first one its id owns, else the first whose owner is unknown. A folder another id
    owns is never the item's, even when its name starts with this id's."""
    found = [(path, owner(path)) for path in candidates(root, item)]
    for path, held_by in found:
        if held_by is not None and held_by.lower() == item.lower():
            return path
    return next((path for path, held_by in found if held_by is None), None)


def holds_epic(folder: Path, epic: str) -> bool | None:
    """Whether the folder is the epic's: by its `.id`, else by the `Epic:` an item's scope.md names, else by the
    `# <id>: <title>` heading of its epic.md, else None (unknown). Ids compare without case or the spaces around
    them. An id may hold `: `, so the heading is matched against this id: one that ends in `:` has no title, and
    then the id is all of it (a title that ends in `:` is told by an item)."""
    wanted = epic.strip()
    with contextlib.suppress(OSError, UnicodeDecodeError):
        if text := (folder / ".id").read_text(encoding="utf-8").strip():
            return text.lower() == wanted.lower()
    with contextlib.suppress(OSError):
        for scope in sorted(folder.glob("*/scope.md")):
            with contextlib.suppress(OSError, UnicodeDecodeError):
                named = re.search(r"· Epic: (.*?) · Opened: ", scope.read_text(encoding="utf-8"))
                if named:
                    return named.group(1).strip().lower() == wanted.lower()
    with contextlib.suppress(OSError, UnicodeDecodeError):
        with (folder / "epic.md").open(encoding="utf-8-sig") as handle:  # a byte order mark is not the heading's
            line = handle.readline().rstrip()
        if not line.startswith("# "):
            return None
        found = re.fullmatch(rf"\s*{re.escape(wanted)}\s*:(?:\s+(.*))?", line[2:], re.IGNORECASE | re.DOTALL)
        return found is not None and not (found.group(1) or "").endswith(":")
    return None


def find_epic(root: Path, epic: str) -> Path | None:
    """The epic's folder, as find_item finds an item's: `combat-ai` may be epic `combat-ai` or epic `combat` with
    its title's slug, and only its owner tells."""
    if not root.is_dir():
        return None
    safe = safe_id(epic).lower()
    found = [(path, holds_epic(path, epic)) for path in sorted(root.iterdir()) if path.is_dir()
             and (path.name.lower() == safe or path.name.lower().startswith(safe + "-"))]
    return next((path for path, held in found if held), None) or next((p for p, held in found if held is None), None)


def plans(folder: Path) -> list[tuple[tuple[int, int, int], Path]]:
    found = [(tuple(map(int, m.groups())), p) for p in folder.glob("plan-v*.md") if (m := PLAN.match(p.name))]
    return sorted(found)


def describe(folder: Path) -> dict:
    versions = plans(folder)
    return {
        "dir": str(folder),
        "epic_dir": str(folder.parent),
        "files": {name: str(folder / name) for name in (*FILES, "handoff.md") if (folder / name).is_file()},
        "plans": [str(path) for _, path in versions],
        "latest_plan": str(versions[-1][1]) if versions else None,
        "evidence": str(folder / "evidence"),
        "drafts": str(folder / "drafts"),
    }


def make_parts(folder: Path) -> None:
    """Create evidence/ and drafts/. `where` prints both paths, and a session that writes to one right away got
    "No such file or directory". A folder made before `init` created them gets them on its next `where`; one that
    cannot be written to stays as it is."""
    for name in ("evidence", "drafts"):
        with contextlib.suppress(OSError):
            (folder / name).mkdir(exist_ok=True)


def render(template: str, fields: dict) -> str:
    text = (TEMPLATES / template).read_text(encoding="utf-8")
    return re.sub(r"\{(\w+)\}", lambda m: fields.get(m.group(1), m.group(0)), text)


def now() -> str:
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M")


def append_line(path: Path, line: str) -> None:
    """Append in one write, so two sessions adding a line at once both keep theirs."""
    with path.open("a+b") as handle:
        handle.seek(0, os.SEEK_END)
        if handle.tell():
            handle.seek(-1, os.SEEK_END)
            line = ("" if handle.read(1) == b"\n" else "\n") + line
        handle.write((line + "\n").encode("utf-8"))


class LockBusy(Exception):
    """Another init held the lock for LOCK_WAIT seconds."""


@contextlib.contextmanager
def init_lock(root: Path):
    """Hold <root>/.init.lock: `init` looks for the item and for epic.md and then creates them, and sessions a
    lead starts together run it at the same time. Waits LOCK_WAIT seconds for another init, then raises LockBusy:
    an init stuck with the lock must not hang every other session. The system frees the lock when an init dies,
    so none is ever left behind to break; where the filesystem cannot lock at all, init goes on without one."""
    root.mkdir(parents=True, exist_ok=True)
    with (root / ".init.lock").open("a") as handle:
        if fcntl is not None:
            lock = lambda: fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            busy = (errno.EAGAIN, errno.EWOULDBLOCK, errno.EACCES)
        elif msvcrt is not None:
            handle.seek(0)
            lock = lambda: msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            busy = (errno.EACCES, errno.EDEADLK)
        else:
            lock = None
        deadline = time.monotonic() + LOCK_WAIT
        held = False
        while lock is not None:
            try:
                lock()
                held = True
                break
            except OSError as error:
                if error.errno in LOCK_UNSUPPORTED:
                    break  # this filesystem cannot lock: go on without one
                if error.errno not in busy:
                    raise
                if time.monotonic() >= deadline:
                    raise LockBusy() from None
                time.sleep(0.05)
        try:
            yield
        finally:
            if held and fcntl is None:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)


def command_init(conf: dict, item: str, title: str, epic: str | None, epic_title: str | None,
                 link: str | None) -> int:
    try:
        with init_lock(conf["dir"]):
            return create(conf, item, title, epic, epic_title, link)
    except LockBusy:
        print(f"{item} was not created: another taskdocs.py init has held {conf['dir'] / '.init.lock'} for "
              f"{LOCK_WAIT} s", file=sys.stderr)
        return 1
    except FileExistsError as error:
        print(f"{item} was not created: {error.filename} exists", file=sys.stderr)
        return 1


def create(conf: dict, item: str, title: str, epic: str | None, epic_title: str | None, link: str | None) -> int:
    root, words = conf["dir"], conf["slug_words"]
    existing = find_item(root, item)
    if existing:
        print(f"{item} already has a folder: {existing}", file=sys.stderr)
        return 1
    safe = safe_id(item)
    for path in candidates(root, item):
        held_by = owner(path)
        if held_by is not None and safe_id(held_by).lower() == safe.lower():
            print(f"{item} was not created: {path} already holds {held_by}; both ids give the folder name {safe}",
                  file=sys.stderr)
            return 1
    if epic:
        found = find_epic(root, epic)
        epic_dir = found or root / folder_name(epic, epic_title, words)
        if holds_epic(epic_dir, epic) is False:
            held = owner(epic_dir, "epic.md")  # a guess from the heading: named only when the folder agrees
            held = f"epic {held}" if held and holds_epic(epic_dir, held) else "another epic"
            print(f"{item} was not created: {epic_dir} holds {held}; give epic {epic} "
                  "another --epic-title", file=sys.stderr)
            return 1
    else:
        epic_dir = root / conf["no_epic"]
    folder = epic_dir / folder_name(item, title, words)
    folder.mkdir(parents=True)
    if epic and not found:  # only a folder this init made: an older one keeps its epic.md heading
        (epic_dir / ".id").write_text(epic + "\n", encoding="utf-8")
    fields = {"id": item, "title": title, "link": link or "none", "epic": epic or "none",
              "date": now()[:10], "epic_title": epic_title or ("" if epic else "items without an epic")}
    (folder / ".id").write_text(item + "\n", encoding="utf-8")
    for name in FILES:
        (folder / name).write_text(render(name, fields), encoding="utf-8")
    make_parts(folder)
    append_line(folder / "timeline.md", f"- {now()} · folder created")
    index = epic_dir / "epic.md"
    if not index.exists():
        index.write_text(render("epic.md", {**fields, "id": epic or conf["no_epic"]}), encoding="utf-8")
    append_line(index, f"| [{item}]({folder.name}/resume.md) | {title} | started | {fields['date']} |")
    print(json.dumps(describe(folder), separators=(",", ":"), ensure_ascii=False))
    return 0


def command_plan(folder: Path, item: str, bump: str) -> int:
    versions = plans(folder)
    if versions:
        major, minor, patch = versions[-1][0]
        version = {"major": (major + 1, 0, 0), "minor": (major, minor + 1, 0),
                   "patch": (major, minor, patch + 1)}[bump]
    else:
        version = (1, 0, 0)
    label = ".".join(map(str, version))
    path = folder / f"plan-v{label}.md"
    previous = versions[-1][1] if versions else None
    path.write_text(render("plan.md", {"id": item, "version": label, "date": now()[:10],
                                       "previous": previous.name if previous else "none",
                                       "bump": bump if previous else "first"}), encoding="utf-8")
    print(json.dumps({"path": str(path), "version": label, "previous": str(previous) if previous else None},
                     separators=(",", ":"), ensure_ascii=False))
    return 0


def command_list(root: Path, epic: str | None) -> int:
    rows = []
    epics = [find_epic(root, epic)] if epic else sorted(p for p in root.iterdir() if p.is_dir()) if root.is_dir() else []
    for epic_dir in filter(None, epics):
        for folder in sorted(p for p in epic_dir.iterdir() if p.is_dir()):
            timeline = folder / "timeline.md"
            events = [l for l in timeline.read_text(encoding="utf-8").splitlines() if l.startswith("- ")] \
                if timeline.is_file() else []
            rows.append({"epic": epic_dir.name, "item": folder.name, "dir": str(folder),
                         "last_event": events[-1][2:] if events else None})
    print(json.dumps(rows, separators=(",", ":"), ensure_ascii=False))
    return 0


def main(argv: list[str] | None = None) -> int:
    if sys.stdout:  # None when it is closed
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")  # as config.py prints, in any locale
    parser = argparse.ArgumentParser(
        description=__doc__.split("\n\n")[0],
        epilog=__doc__.split("\n\n", 1)[1], formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--dir", help="root folder, instead of the settings")
    commands = parser.add_subparsers(dest="command", required=True)
    where = commands.add_parser("where", help="print the item's folder, files, and plan versions; create its "
                                              "evidence/ and drafts/ when they are missing")
    where.add_argument("id")
    where.add_argument("--read-only", action="store_true", help="create nothing, not even evidence/ and drafts/")
    listing = commands.add_parser("list", help="print every item with its last timeline line")
    listing.add_argument("--epic")
    init = commands.add_parser("init", help="create the item's folder and files")
    init.add_argument("id")
    init.add_argument("--title", required=True)
    init.add_argument("--epic")
    init.add_argument("--epic-title")
    init.add_argument("--link")
    log = commands.add_parser("log", help="append one event to the item's timeline")
    log.add_argument("id")
    log.add_argument("text")
    log.add_argument("--source")
    plan = commands.add_parser("plan", help="create the next plan version")
    plan.add_argument("id")
    plan.add_argument("--bump", required=True, choices=("major", "minor", "patch"))
    args = parser.parse_args(argv)

    conf = settings(args.dir)
    if args.command == "list":
        return command_list(conf["dir"], args.epic)
    if not ITEM_ID.fullmatch(args.id):
        print(f"{args.id!r} is not an item id", file=sys.stderr)
        return 1
    if args.command == "init":
        return command_init(conf, args.id, args.title, args.epic, args.epic_title, args.link)
    folder = find_item(conf["dir"], args.id)
    if args.command == "where":
        if folder and not args.read_only:
            make_parts(folder)
        found = describe(folder) if folder else {"dir": None, "create": bool(conf["auto"])}
        notes = older(conf["older"], args.id, folder / "scope.md" if folder else None)
        print(json.dumps({**found, "older": notes}, separators=(",", ":"), ensure_ascii=False))
        return 0
    if folder is None:
        print(f"{args.id} has no folder under {conf['dir']}; create it with init", file=sys.stderr)
        return 1
    if args.command == "log":
        if "\n" in args.text or (args.source and "\n" in args.source):
            print("an event is one line", file=sys.stderr)
            return 1
        line = f"- {now()} · {args.text}" + (f" · {args.source}" if args.source else "")
        append_line(folder / "timeline.md", line)
        print(line)
        return 0
    return command_plan(folder, args.id, args.bump)


if __name__ == "__main__":
    sys.exit(main())
