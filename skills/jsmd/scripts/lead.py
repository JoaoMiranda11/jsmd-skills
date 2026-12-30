#!/usr/bin/env python3
__doc__ = """Write and read the ledger the `lead` mode keeps for the sessions it drives, so no row is edited by hand.

The ledger is <routine dir>/lead/<YYYY-MM-DD>.md, one file per day (default: today, in this machine's time zone):
  # Lead <YYYY-MM-DD>

  | Session | Dir | Model · effort | Kind | State | Blocker | Next | Last contact | Nudges | Links |
  |---|---|---|---|---|---|---|---|---|---|
  | <name> | <dir> | <model · effort> | <agent|you> | <state> | <blocker> | <next> | <HH:MM> | <n> | <links> |

  ## Asks for the user
  - <session · question · since HH:MM>          (edited by hand; this script only reads it)

  ## Decisions today
  - <HH:MM · the user's words or a link · sessions told>      (newest first)

The session name is the row's key: the whole Session cell, outer spaces ignored. A name is never an address a
launcher assigned. Values may hold spaces and any letters; outer spaces are dropped. A value with `|` or a line
break is refused, because it would break the table: choose a name without `|` (change lead.name if its template
has one). Cells this script does not change keep their bytes, padding included.

Commands (all print JSON; a refusal prints "refused: <reason>" on stderr, changes nothing, and exits 1):
  day [--nudge-limit N]           the ledger as JSON: rows, broken rows (cell count differs from the header, with
                                  their line), asks, and decisions; `exists: false` and no rows when there is no file.
                                  Also `checkin_needed` and `rollover`, below. Writes nothing
  row add NAME --path DIR --model TEXT --kind agent|you [--state S] [--blocker B] [--next N] [--nudges N]
          [--links L] [--contact HH:MM]
                                  add one row; creates the day's file when missing. Refused: a name already in the
                                  table. Defaults: state working, blocker none, next -, nudges 0, links -, Last
                                  contact now (--contact: the time a row carried from the day before had there,
                                  as "YYYY-MM-DD HH:MM")
  row set NAME [--state S] [--blocker B] [--next N] [--contact HH:MM] [--nudges N] [--links L] [--path DIR]
          [--model TEXT] [--kind K]
                                  replace only the cells given in the one row named NAME; Last contact is set to
                                  now unless --contact is given or the only cell given is --nudges above 0 (a
                                  nudge: the session said nothing). Refused: no such row, more than one, or a row
                                  whose cell count differs from the header (fix that row by hand once)
  decide TEXT [--told NAME ...]   add `- HH:MM · TEXT · NAMES` as the first bullet under `## Decisions today`;
                                  each --told must be a row of the table. Creates the day's file when missing,
                                  unless an earlier day is still open (see `rollover`)

A header not followed by its |---| line is refused with that line's number, before any write.

`checkin_needed` is true while some `agent` row is `working` with Nudges not past the limit (`--nudge-limit`, else
`lead.nudges` from the settings, else 2; Nudges equal to the limit still count, the next silence escalates), while
a row is broken (its session may be working; fix the row by hand), and, with no ledger for the day, while
`rollover.working` is true. Otherwise the lead's check-in has nothing left to do: the lead deletes it and sets it
again when a session goes back to `working`. A session escalated to the user is set to `needs-user`, which also
drops it. No file, no rows, only `you` rows, and every agent row done, failed, blocked, or needs-user are false.

`rollover` is null, or `{"day": "YYYY-MM-DD", "file": PATH, "days": N, "working": BOOL}` when the day has no
ledger and the newest earlier ledger's day was never closed: `<routine dir>/days/<that day>.md` has no `## End`
heading (the one `routine end` writes) or does not exist. `days` is how many days before the day asked for it is;
`working` applies the `checkin_needed` rule to its ledger (false when its table cannot be read), and only when
`days` is 1: an older open day is never working, whatever its rows say. While `working` is true, that day is still
the working day: write to it with `--day <that day>`. Once it is false, the lead writes nothing to either ledger
until the user closes that day or declines to. With no ledger for the day, `row set` and
`decide` refuse and say which day is open and what to do; `row add` still starts the new day, and from then on
`rollover` is null, so the open day is not offered again.

States: working, blocked, needs-user, done, failed. Writes hold the lock and write path of todo.py (`.todo.lock`
and one rename, in the lead folder): concurrent writers never lose each other's rows, a reader never sees half a
file, and a read-only or hard-linked ledger is refused.
"""

import argparse
import contextlib
from datetime import date, datetime
import importlib.util
import json
import os
from pathlib import Path
import re
import sys
import tempfile

COLUMNS = ["Session", "Dir", "Model · effort", "Kind", "State", "Blocker", "Next", "Last contact", "Nudges", "Links"]
KEYS = ["session", "dir", "model", "kind", "state", "blocker", "next", "contact", "nudges", "links"]
STATES = ["working", "blocked", "needs-user", "done", "failed"]
KINDS = ["agent", "you"]
DEFAULT_NUDGES = 2
LEDGER_NAME = re.compile(r"\d{4}-\d{2}-\d{2}\.md")
DAY_END = re.compile(r"^## End\s*$")  # the heading templates/day.md gives the section `routine end` writes
ASKS = "## Asks for the user"
DECISIONS = "## Decisions today"
PIPE = re.compile(r"(?<!\\)\|")  # a table cell ends at a pipe not escaped with a backslash
RULE = re.compile(r"^\s*:?-+:?\s*$")
REWORD = [("todo file", "ledger file"), ("todo.md", "the ledger"), ("another todo.py", "another lead.py"),
          ("the board's", "the ledger's"), ("the board", "the ledger")]


class Refused(Exception):
    """A write that would make the ledger wrong; nothing was written."""


def load_sibling(name: str):
    spec = importlib.util.spec_from_file_location(f"jsmd_{name}", Path(__file__).with_name(f"{name}.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


todo = load_sibling("todo")


def skeleton(day: date) -> str:
    return (f"# Lead {day.isoformat()}\n\n| " + " | ".join(COLUMNS) + " |\n|" + "---|" * len(COLUMNS)
            + f"\n\n{ASKS}\n\n{DECISIONS}\n")


def split_row(line: str) -> tuple[str, list[str], str | None]:
    """A table line as (text before the first pipe, raw cells, text after the last pipe or None when the row has
    no closing pipe). Joining them back with pipes gives the line again."""
    parts = PIPE.split(line)
    before, rest = parts[0], parts[1:]
    if len(rest) > 1 and not rest[-1].strip():
        return before, rest[:-1], rest[-1]
    return before, rest, None


def join_row(before: str, cells: list[str], after: str | None) -> str:
    return before + "|" + "|".join(cells) + ("" if after is None else "|" + after)


def is_row(line: str) -> bool:
    return line.lstrip().startswith("|")


def table(lines: list[str]) -> tuple[int, int]:
    """[start, end) of the ledger's rows: the lines after the one header with COLUMNS and its rule line."""
    found = [n for n, raw in enumerate(lines) if is_row(raw)
             and [cell.strip() for cell in split_row(raw.rstrip("\r\n"))[1]] == COLUMNS]
    if not found:
        raise Refused("the ledger has no table with the header " + " | ".join(COLUMNS) + "; fix it by hand")
    if len(found) > 1:
        raise Refused(f"the ledger has {len(found)} tables with that header (lines "
                      f"{', '.join(str(n + 1) for n in found)}); keep one by hand")
    rule = found[0] + 1
    marks = split_row(lines[rule].rstrip("\r\n"))[1] if rule < len(lines) and is_row(lines[rule]) else []
    if not marks or not all(RULE.match(cell) for cell in marks):
        raise Refused(f"line {rule + 1}: the table's header is not followed by its |---| line; fix it by hand")
    end = rule + 1
    while end < len(lines) and is_row(lines[end]):
        end += 1
    return rule + 1, end


def rows(lines: list[str]) -> list[tuple[int, list[str]]]:
    start, end = table(lines)
    return [(n, split_row(lines[n].rstrip("\r\n"))[1]) for n in range(start, end)]


def named(lines: list[str], name: str) -> list[int]:
    return [n for n, cells in rows(lines) if cells and cells[0].strip() == name]


def bullets(lines: list[str], heading: str) -> list[str]:
    inside, found = False, []
    for raw in lines:
        line = raw.rstrip("\r\n")
        if re.match(r"^#{1,2}[ \t]", line):
            inside = line.rstrip() == heading
        elif inside and line.startswith("- "):
            found.append(line[2:].strip())
    return found


def ending(lines: list[str], at: int) -> str:
    """The line ending of the line before `at`, so a new line matches its neighbours."""
    if at > 0:
        tail = lines[at - 1][len(lines[at - 1].rstrip("\r\n")):]
        if tail:
            return tail
    return "\n"


def value(text: str, what: str) -> str:
    if "|" in text or "\n" in text or "\r" in text:
        raise Refused(f"{what} {text!r} holds a `|` or a line break, which would break the table; "
                      "write it without them")
    text = text.strip()
    if not text:
        raise Refused(f"{what} is empty")
    return text


def checked(cells: dict) -> dict:
    """The cells given, each checked by value(); the Dir cell's flag is --path."""
    return {key: value(text, "--path" if key == "dir" else f"--{key}") for key, text in cells.items()
            if text is not None}


def clock(text: str) -> str:
    """HH:MM, or YYYY-MM-DD HH:MM for a time on another day (a row carried from the day before)."""
    match = re.fullmatch(r"(?:(\d{4}-\d{2}-\d{2}) )?(?:[01]\d|2[0-3]):[0-5]\d", text)
    try:
        if not match or (match.group(1) and not date.fromisoformat(match.group(1))):
            raise ValueError
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a HH:MM time, or YYYY-MM-DD HH:MM: {text!r}") from None
    return text


def count(text: str) -> str:
    if not text.isdigit() or not text.isascii():
        raise argparse.ArgumentTypeError(f"not a whole number of nudges: {text!r}")
    return str(int(text))


def parse(lines: list[str]) -> tuple[list[dict], list[dict]]:
    """The table's rows with all their cells, and the broken ones (cell count differs from the header)."""
    whole, broken = [], []
    for n, cells in rows(lines):
        if len(cells) == len(COLUMNS):
            whole.append({**dict(zip(KEYS, (cell.strip() for cell in cells))), "line": n + 1})
        else:
            broken.append({"line": n + 1, "cells": len(cells), "session": cells[0].strip() if cells else ""})
    return whole, broken


def working(whole: list[dict], broken: list[dict], limit: int) -> bool:
    """Some agent row is working with Nudges not past the limit, or a broken row hides whether one is."""
    return bool(broken) or any(
        row["kind"] == "agent" and row["state"] == "working"
        and (int(row["nudges"]) if row["nudges"].isdigit() and row["nudges"].isascii() else 0) <= limit
        for row in whole)


class Ledger:
    def __init__(self, root: Path, day: date, now: datetime, limit: int = DEFAULT_NUDGES):
        self.root, self.day, self.now, self.limit = root, day, now, limit
        self.path = root / "lead" / f"{day.isoformat()}.md"

    def rollover(self) -> dict | None:
        """The newest earlier day with a ledger, when this day has none and that day was never closed: how many
        days ago it was, and whether its sessions still work: only the day before can (an older day, or an unreadable
        ledger, counts as not working)."""
        if self.path.exists() or self.path.is_symlink():
            return None
        earlier = []
        for found in self.path.parent.glob("*.md") if self.path.parent.is_dir() else []:
            if LEDGER_NAME.fullmatch(found.name) and found.is_file():
                with contextlib.suppress(ValueError):
                    if date.fromisoformat(found.stem) < self.day:
                        earlier.append(found)
        if not earlier:
            return None
        newest = max(earlier, key=lambda found: found.stem)
        try:
            closed = any(DAY_END.match(line) for line in
                         (self.root / "days" / newest.name).read_text(encoding="utf-8", errors="replace").splitlines())
        except OSError:
            closed = False
        if closed:
            return None
        days = (self.day - date.fromisoformat(newest.stem)).days
        busy = False
        with contextlib.suppress(Refused, todo.Refused):
            busy = days == 1 and working(*parse(todo.split_lines(todo.read_board(newest))), self.limit)
        return {"day": newest.stem, "file": str(newest), "days": days, "working": busy}

    def open_day(self) -> str:
        """What a write with no ledger for this day adds to its refusal when an earlier day is still open."""
        pending = self.rollover()
        if not pending:
            return ""
        if pending["working"]:
            return (f"; {pending['day']} is still open with a session working, so its ledger is the one to write: "
                    f"pass `--day {pending['day']}` (after a `start` the user asked for, `row add` opens today's "
                    "ledger first)")
        return (f"; {pending['day']} was never closed (no `## End` in days/{pending['day']}.md), so write nothing "
                f"to either ledger: run `end` for {pending['day']}, then `start`; if the user declined to close it, "
                "`start` alone, whose `row add` opens today's ledger")

    def read(self) -> dict:
        result = {"day": self.day.isoformat(), "file": str(self.path), "exists": self.path.is_file(),
                  "rows": [], "broken": [], "asks": [], "decisions": [], "checkin_needed": False,
                  "rollover": self.rollover()}
        if not result["exists"]:
            result["checkin_needed"] = bool(result["rollover"] and result["rollover"]["working"])
            return result
        lines = todo.split_lines(todo.read_board(self.path))
        result["rows"], result["broken"] = parse(lines)
        result["asks"], result["decisions"] = bullets(lines, ASKS), bullets(lines, DECISIONS)
        result["checkin_needed"] = working(result["rows"], result["broken"], self.limit)
        return result

    def create(self):
        """Write the empty ledger when the day has none, under the same lock the edits take."""
        if self.path.exists() or self.path.is_symlink():
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            raise Refused(f"cannot create {self.path.parent} ({error.strerror})") from None
        with todo.board_lock(self.path.parent.resolve() / self.path.name):
            if self.path.exists() or self.path.is_symlink():
                return
            for stale in self.path.parent.glob(".lead.*.tmp"):  # only a holder of this lock writes these
                with contextlib.suppress(OSError):
                    stale.unlink()
            try:
                number, name = tempfile.mkstemp(dir=self.path.parent, prefix=".lead.", suffix=".tmp")
            except OSError as error:
                raise Refused(f"cannot write beside {self.path} ({error.strerror}); nothing was written") from None
            try:
                with open(number, "wb") as handle:
                    handle.write(skeleton(self.day).encode("utf-8"))
                    handle.flush()
                    os.fsync(handle.fileno())
                umask = os.umask(0)
                os.umask(umask)
                os.chmod(name, 0o666 & ~umask)
                os.replace(name, self.path)
            except OSError as error:
                raise Refused(f"cannot write {self.path} ({error.strerror}); nothing was written") from None
            finally:
                with contextlib.suppress(OSError):
                    os.unlink(name)

    def edit(self, change):
        if not self.path.exists() and not self.path.is_symlink():
            hint = self.open_day() or "; `row add` a session first"
            raise Refused(f"no ledger for {self.day.isoformat()} ({self.path}){hint}")
        return todo.edit(self.path, change)

    def add(self, name: str, cells: dict) -> dict:
        name = value(name, "the session name")
        given = {"state": "working", "blocker": "none", "next": "-", "nudges": "0", "links": "-",
                 "contact": self.now.strftime("%H:%M"), **checked(cells), "session": name}
        new = {key: given[key] for key in KEYS}
        self.create()

        def change(lines):
            same = named(lines, name)
            if same:
                raise Refused(f"a row named {name!r} is already in the ledger (line {same[0] + 1}); "
                              "use `row set` to change it")
            _, end = table(lines)
            lines.insert(end, "| " + " | ".join(new[key] for key in KEYS) + " |" + ending(lines, end))
            return end + 1

        line = self.edit(change)
        return {"day": self.day.isoformat(), "file": str(self.path), "row": {**new, "line": line}}

    def set(self, name: str, cells: dict) -> dict:
        name = value(name, "the session name")
        given = checked(cells)
        if list(given) != ["nudges"] or given["nudges"] == "0":  # a nudge alone is no contact: the session was silent
            given.setdefault("contact", self.now.strftime("%H:%M"))

        def change(lines):
            hits = named(lines, name)
            if not hits:
                listed = [cells[0].strip() for _, cells in rows(lines) if cells]
                raise Refused(f"no row named {name!r} in the ledger (rows: {', '.join(listed) or 'none'}); "
                              "the name is the whole Session cell; `row add` a new session")
            if len(hits) > 1:
                raise Refused(f"{len(hits)} rows are named {name!r} (lines {', '.join(str(n + 1) for n in hits)}); "
                              "merge them by hand first")
            n = hits[0]
            raw = lines[n]
            body, end = raw.rstrip("\r\n"), raw[len(raw.rstrip("\r\n")):]
            before, cells_now, after = split_row(body)
            if len(cells_now) != len(COLUMNS):
                raise Refused(f"line {n + 1}: the row for {name!r} has {len(cells_now)} cells and the header "
                              f"{len(COLUMNS)}; fix that row by hand once, then run row set again")
            for key, text in given.items():
                cells_now[KEYS.index(key)] = f" {text} "
            lines[n] = join_row(before, cells_now, after) + end
            return n, {**dict(zip(KEYS, (cell.strip() for cell in cells_now))), "line": n + 1}

        _, row = self.edit(change)
        return {"day": self.day.isoformat(), "file": str(self.path), "row": row}

    def decide(self, text: str, told: list[str]) -> dict:
        if "\n" in text or "\r" in text:
            raise Refused("a decision is one line; write it without line breaks")
        if not text.strip():
            raise Refused("the decision is empty")
        told = [value(name, "--told") for name in told]
        if not self.path.exists() and (hint := self.open_day()):
            raise Refused(f"no ledger for {self.day.isoformat()}{hint}")
        if told and not self.path.exists():
            raise Refused(f"--told names no row of the ledger: there is no ledger for {self.day.isoformat()} yet")
        entry = " · ".join([self.now.strftime("%H:%M"), text.strip(), *([", ".join(told)] if told else [])])
        self.create()

        def change(lines):
            listed = {cells[0].strip() for _, cells in rows(lines) if cells}
            unknown = [name for name in told if name not in listed]
            if unknown:
                raise Refused(f"--told names no row of the ledger: {', '.join(unknown)}; use the session names "
                              "in the Session column")
            heads = [n for n, raw in enumerate(lines) if raw.rstrip("\r\n").rstrip() == DECISIONS]
            if len(heads) != 1:
                raise Refused(f"the ledger has {len(heads)} `{DECISIONS}` headings and needs one; fix it by hand")
            at = heads[0] + 1
            first = at
            while first < len(lines) and not lines[first].strip():
                first += 1
            if first < len(lines) and lines[first].startswith("- "):
                at = first
            lines.insert(at, f"- {entry}" + ending(lines, heads[0] + 1))
            return at + 1

        line = self.edit(change)
        return {"day": self.day.isoformat(), "file": str(self.path), "decision": entry, "line": line}


def nudge_limit(config_file: Path | None) -> int:
    config = todo.load_config_module()
    data, _ = config.load(config.settings_path(config_file))
    return ((data or {}).get("lead") or {}).get("nudges", DEFAULT_NUDGES)


def main(argv: list[str] | None = None) -> int:
    # UTF-8 in any locale, as config.py prints: a legacy code page stopped a print after the write
    if sys.stdout:  # None when it is closed; stderr keeps the locale's encoding, as in config.py
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(
        description=__doc__.split("\n\n")[0],
        epilog=__doc__.split("\n\n", 1)[1], formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--config", type=Path, help="settings file (default: config.py's path)")
    parser.add_argument("--dir", type=Path, help="routine directory (default: routine.dir from the settings)")
    parser.add_argument("--day", type=date.fromisoformat, help="YYYY-MM-DD ledger to use (default: today)")
    parser.add_argument("--now", help="ISO 8601 time to act at, instead of the clock (for tests)")
    commands = parser.add_subparsers(dest="command", required=True)
    day = commands.add_parser("day", help="print the day's ledger as JSON, with checkin_needed and rollover",
                              description="Print the ledger as JSON, writing nothing. checkin_needed: some agent row "
                                          "is working with Nudges not past the limit, a row is broken, or the "
                                          "day before still works. rollover: an earlier day with a ledger "
                                          "was never closed, with how many days ago (days) and whether its "
                                          "sessions still work (working: only the day before can).")
    day.add_argument("--nudge-limit", type=int, metavar="N",
                     help="nudges a silent session gets before it goes to the user (default: lead.nudges, else 2)")
    row = commands.add_parser("row", help="add a session's row, or change cells of one").add_subparsers(
        dest="verb", required=True)
    cells = {"--state": dict(choices=STATES, help="working, blocked, needs-user, done, or failed"),
             "--blocker": dict(help="what blocks it, or none"), "--next": dict(help="the next milestone"),
             "--nudges": dict(type=count, help="nudges sent since the last report"),
             "--links": dict(help="PR, branch, check, file of each text result"),
             "--path": dict(help="the Dir cell: the session's directory"),
             "--model": dict(help="the Model · effort cell, such as 'opus · high'"),
             "--kind": dict(choices=KINDS, help="agent (runs until done or blocked) or you (the user works in it)")}
    add = row.add_parser("add", help="add one row for a new session name; creates the day's file when missing",
                         description="Add one row; the name must not be in the table yet. Last contact is now.")
    setter = row.add_parser("set", help="replace the given cells of the one row named NAME; stamps Last contact",
                            description="Replace only the given cells of the row whose Session cell is NAME. "
                                        "Last contact becomes now unless --contact is given or the only cell "
                                        "given is --nudges above 0 (a nudge is no contact).")
    for sub in (add, setter):
        sub.add_argument("name", help="the session name, the whole Session cell")
        for flag, options in cells.items():
            sub.add_argument(flag, required=sub is add and flag in ("--path", "--model", "--kind"), **options)
    setter.add_argument("--contact", type=clock, help="HH:MM for Last contact instead of now")
    add.add_argument("--contact", type=clock, help="HH:MM for Last contact instead of now: for a row carried over "
                                                   "from the day before, the time it had there")
    decide = commands.add_parser("decide", help="add a decision as the first bullet under Decisions today",
                                 description="Add `- HH:MM · TEXT · NAMES` as the first bullet under "
                                             f"`{DECISIONS}`, found by its heading.")
    decide.add_argument("text", help="the user's words or a link")
    decide.add_argument("--told", action="append", default=[], metavar="NAME",
                        help="a session told of it (repeat for each); must be a row of the table")
    args = parser.parse_args(argv)

    try:
        try:
            settings = todo.routine_settings(args.config)
        except todo.Refused as error:  # word for word: it quotes the path of the settings, which REWORD would change
            raise Refused(str(error)) from None
        try:
            if not (args.dir or settings.get("dir")):
                raise Refused("no routine directory: pass --dir or set routine.dir (see modes/routine.md Setup)")
            root = todo.routine_dir(args.dir, settings, Refused)  # its own: REWORD would change the path it quotes
            try:
                now = datetime.fromisoformat(args.now) if args.now else datetime.now().astimezone()
            except ValueError:
                raise Refused(f"--now is not an ISO 8601 time: {args.now!r}") from None
            if now.tzinfo is None:
                now = now.astimezone()
            flag = getattr(args, "nudge_limit", None)
            ledger = Ledger(root, args.day or now.date(), now, flag if flag is not None else nudge_limit(args.config))
            if args.command == "day":
                result = ledger.read()
            elif args.command == "decide":
                result = ledger.decide(args.text, args.told)
            else:
                given = {key: getattr(args, key if key != "dir" else "path", None) for key in KEYS[1:]}
                given["contact"] = args.contact
                result = ledger.add(args.name, given) if args.verb == "add" else ledger.set(args.name, given)
        except todo.Refused as error:
            message = str(error)
            for old, new in REWORD:
                message = message.replace(old, new)
            raise Refused(message) from None
    except Refused as error:
        print(f"refused: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, separators=(",", ":"), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
