#!/usr/bin/env python3
__doc__ = """Record and read the state of personal todo items, and compute the numbers the agent must not guess. Time worked
is not measured here: metrics.py reads it from session transcripts. start and stop only mark which item is active.

Events are appended to <routine dir>/events.jsonl, one JSON object per line:
  {"ts": "2026-11-30T10:00:00-03:00", "item": "L-001", "event": "start", "by": "...", "note": "..."}
The file is append-only: a mistake is corrected by a new event, never by editing a line. In todo.md this script
changes one item at a time and nothing else: `add --name`, `move` and `next`, `wait`, which moves the item to Waiting, `back`,
which returns it to the section the wait took it from, and `done`, which moves it to the day file. Each edit holds
a lock and replaces the file in one step, so sessions that share a board do not lose each other's; see `edit` for
what it keeps and refuses.

Commands (all print JSON):
  start ITEM               open a work period; for an ITEM with one already open it records nothing and says so
  stop [ITEM]              close the open period of ITEM, or of every item without ITEM; for an ITEM with
                           none open it records nothing and says so
  wait ITEM --by WHO       the ball is with someone else (closes an open period first); moves the item in
                           todo.md to Waiting, and prints under `board` whether it did, or why not. On an item
                           already waiting on WHO it records nothing and says so, keeping since and nudges
  back ITEM                the ball is back with the user; returns the item from Waiting to the section the
                           wait took it from, and prints `board` the same way
  block ITEM --note WHY    blocked by something that is not a person (closes an open period first); on an item
                           already blocked for WHY it records nothing and says so, and with another WHY it
                           keeps since and takes the new note
  unblock ITEM             no longer blocked
  nudge ITEM               the user sent a nudge to whoever the item waits on
  done ITEM                finished (closes an open period first); moves the item, with its notes, from todo.md
                           to the Done section of <routine dir>/days/YYYY-MM-DD.md, and prints `board` the same
                           way. Run again on a done item still in todo.md, it moves the line and records nothing
  add ITEM                 record when an item was put on the board, for `later`; it records nothing else, so an
                           item with only this event is still `recorded: false`
  add --name NAME --section SECTION [--next T] [--from F] [--prio P] [--epic T] [--desc T] [--cx C] [--due DATE]
      [--pct P]            the same for a new local item, whose line it writes first, at the end of the section, with
                           the next local id; it raises the `next id:` marker in the same edit, writes one when
                           there is none, and prints the line. Without --from, `from: to-confirm`
  later [--days N]         one row per item in todo.md's Later section: its last event of any kind, the calendar
                           days since, and `stale` from N days on (default 30); an item with no event says `no date`
  status [ITEM]            state, and for waiting items the nudge step to propose; an ITEM with no event
                           is idle, with `recorded: false`
  move ITEM SECTION [--top | --before ID | --after ID]
                           move the item in todo.md, with the notes indented under it, to now, next, waiting,
                           or later; at the end of the section unless a place is given
  next ITEM TEXT           set the `next:` field of the item's line in todo.md
  workdays FROM [TO]       working days after FROM up to and including TO (default: today)
  limits [--p1 ID ...]     count todo.md against routine.limits; --p1 names tracker items that are P1
  overview [--due ID=DATE ...]
                           one row per item in the sections routine.overview names, with whether it needs the
                           user and why, sorted for the overview table; --due gives a tracker item's live due date

Working days come from routine.calendar (workdays and a holidays file, one YYYY-MM-DD per line, '#' for
comments). Nudge steps come from routine.nudge, working days since the wait began (default 2, 4, 6).

An overview row needs the user (action: true) when any of these holds, each named in `why`: the item is active or
idle in Now, or in Waiting with no wait running (`your-turn`), blocked (`blocked`), waiting with a nudge step due
(the step's name), active since an earlier day (`still-open`: no stop closed it, usually because the day's end did
not run), past its due date (`late`), or due within routine.overview.due_soon working days (`due-soon`, default 2).
An idle item outside Now with none of these needs nothing yet. `status` marks an item active since an earlier day
with `stale: true`: earlier on the clock of the `start` event, as the working days of a wait are, and in this
machine's time zone, so neither a routine run in UTC nor the end of summer time makes today's item stale.
"""

import argparse
import contextlib
import errno
from datetime import date, datetime, timedelta
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import time

try:
    import fcntl
except ImportError:  # no flock on this system: edits to todo.md are not serialised
    fcntl = None

DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
STEPS = ["nudge", "nudge-again", "escalate"]
VERBS = ["start", "stop", "wait", "back", "block", "unblock", "nudge", "done", "add"]
CLOSES_PERIOD = {"wait", "block", "done"}
SECTIONS = ["Now", "Next", "Waiting", "Later"]
FIELDS = ["name", "prio", "epic", "desc", "next", "from", "cx", "due", "pct"]  # a local item's, in line order
MARKER = re.compile(r"^\ufeff?<!-- jsmd todo · next id: (?P<prefix>[A-Z]{1,5})-(?P<number>\d+) -->\s*$")
VALUES = {"prio": (r"P[1-4]", "P1 to P4"), "cx": (r"S|M|L|XL", "S, M, L, or XL"), "pct": (r"~?(\d{1,2}|100)", "40 or ~40"),
          "from": (r"team|personal|other-team|to-confirm", "team, personal, other-team, or to-confirm"),
          "due": (r"\d{4}-\d{2}-\d{2}", "a YYYY-MM-DD date")}
DEFAULT_LIMITS = {"now": 3, "p1": 1, "from": {"other-team": 3}}
DEFAULT_OVERVIEW = {"sections": ["now", "next", "waiting"], "due_soon": 2}
LOCK_WAIT = 5  # seconds an edit waits for another todo.py before it refuses
LOCK_UNSUPPORTED = {errno.ENOSYS, errno.EOPNOTSUPP, errno.EINVAL}  # flock is missing here, not failing now


class Refused(Exception):
    """An event that would make the record wrong; nothing was written."""


def load_config_module():
    spec = importlib.util.spec_from_file_location("jsmd_config", Path(__file__).with_name("config.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def routine_settings(config_file: Path | None) -> dict:
    config = load_config_module()
    try:
        path = config.settings_path(config_file)
    except config.Refused as error:
        raise Refused(str(error)) from None
    data, errors = config.load(path)
    if errors:
        raise Refused(f"settings at {path} are invalid; run config.py check")
    return (data or {}).get("routine", {})


def routine_dir(given: Path | None, settings: dict, refused: type[Exception] = Refused) -> Path:
    """The routine directory: --dir, else routine.dir, one of which is there."""
    path, name = (given, "--dir") if given else (settings["dir"], "routine.dir")
    return load_config_module().home_path(path, name, refused)


class Calendar:
    def __init__(self, settings: dict):
        calendar = settings.get("calendar", {})
        self.workdays = {DAYS.index(day) for day in calendar.get("workdays", DAYS[:5])}
        self.holidays = set()
        if calendar.get("holidays"):
            path = load_config_module().home_path(calendar["holidays"], "routine.calendar.holidays", Refused)
            if not path.is_file():
                raise Refused(f"holidays file not found: {path}")
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                line = line.split("#", 1)[0].strip()
                if not line:
                    continue
                try:
                    self.holidays.add(date.fromisoformat(line))
                except ValueError:
                    raise Refused(f"{path}:{number}: not a YYYY-MM-DD date: {line!r}") from None

    def is_workday(self, day: date) -> bool:
        return day.weekday() in self.workdays and day not in self.holidays

    def between(self, start: date, end: date) -> int:
        """Working days after start, up to and including end."""
        return sum(self.is_workday(start + timedelta(days=n)) for n in range(1, (end - start).days + 1))


def read_events(path: Path) -> list[dict]:
    if not path.exists():
        return []
    events = []
    for number, line in enumerate(path.read_text(encoding="utf-8").split("\n"), 1):
        if not line.strip():
            continue
        try:
            event = json.loads(line)
            stamp = datetime.fromisoformat(event["ts"])
            event["_ts"] = stamp if stamp.tzinfo else stamp.astimezone()
            if event["event"] not in VERBS or not event.get("item"):
                raise ValueError("unknown event or missing item")
        except (ValueError, KeyError, TypeError) as error:
            raise Refused(f"{path}:{number}: bad event line ({error})") from None
        events.append(event)
    return events


def replay(events: list[dict]) -> dict:
    """Fold events into one state per item."""
    items = {}
    for event in events:
        if event["event"] == "add":  # only dates the item for `later`: an item with nothing else stays unrecorded
            continue
        item = items.setdefault(event["item"], {
            "state": "idle", "open_since": None, "wait": None, "block": None,
        })
        kind, ts = event["event"], event["_ts"]
        item["last"] = kind
        if kind in CLOSES_PERIOD | {"stop"}:
            item["open_since"] = None
        if kind == "start":
            item["open_since"] = ts
            item["state"] = "active"
        elif kind == "stop":
            if item["state"] == "active":
                item["state"] = "idle"
        elif kind == "wait" and item["state"] == "waiting" and item["wait"]["by"] == event.get("by"):
            pass  # the same wait again (a log written before it was skipped live): keeps since and nudges
        elif kind == "wait":  # a wait while already waiting (who it waits on changed) keeps the first origin
            origin = event.get("from") or (item.get("came_from") if item["state"] == "waiting" else None)
            item.update(state="waiting", wait={"by": event.get("by"), "since": ts, "nudges": 0}, came_from=origin)
        elif kind == "back":
            item.update(state="idle", wait=None)
        elif kind == "block":  # a block while blocked keeps since and takes the new note
            since = item["block"]["since"] if item["state"] == "blocked" else ts
            item.update(state="blocked", block={"note": event.get("note"), "since": since})
        elif kind == "unblock":
            item.update(state="idle", block=None)
        elif kind == "nudge" and item["wait"]:
            item["wait"]["nudges"] += 1
        elif kind == "done":
            item.update(state="done", wait=None, block=None, done_at=ts)
    return items


def later(board: Path, events: list[dict], now: datetime, days: int) -> list[dict]:
    """One row per item in todo.md's Later section: its last event of any kind, `add` included, the calendar days
    from it to now, and `stale` from `days` on; an item with no event has no date."""
    last = {}
    for event in events:
        if event["item"] not in last or event["_ts"] > last[event["item"]]:
            last[event["item"]] = event["_ts"]
    rows = []
    for entry in parse_todo(board)["Later"]:
        stamp = last.get(entry["id"])
        if stamp is None:
            rows.append({"item": entry["id"], "last_event": None, "why": "no date"})
            continue
        age = (now.date() - stamp.astimezone(now.tzinfo).date()).days
        rows.append({"item": entry["id"], "last_event": stamp.isoformat(), "days": age, "stale": age >= days})
    return rows


def check(verb: str, item_id: str, item: dict | None) -> None:
    """Refuse events that contradict the current state, so a repeated command does not double-count."""
    state = item["state"] if item else "idle"
    if verb == "start" and item and item["open_since"]:
        raise Refused(f"{item_id} already started at {item['open_since'].isoformat()}")
    if verb in ("back", "nudge") and state != "waiting":
        raise Refused(f"{item_id} is not waiting (state: {state})")
    if verb == "unblock" and state != "blocked":
        raise Refused(f"{item_id} is not blocked (state: {state})")
    if verb == "done" and state == "done":
        raise Refused(f"{item_id} is already done")


def append(path: Path, records: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as log:
        cut = log.tell() and (log.seek(-1, os.SEEK_END), log.read(1))[1] != b"\n"
    with path.open("a", encoding="utf-8") as handle:
        handle.write("\n" if cut and records else "")  # a last line written by hand may have no end
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def describe(item_id: str, item: dict, now: datetime, calendar: Calendar, steps: list[int]) -> dict:
    out = {"item": item_id, "state": item["state"]}
    if item["open_since"]:
        out["open_since"] = item["open_since"].isoformat()
        since = item["open_since"]
        if (now.astimezone(since.tzinfo).date() > since.date()
                and now.astimezone().date() > since.astimezone().date()):
            out["stale"] = True  # an earlier day on its own clock and on this machine's zone: the end did not run
    if item["state"] == "waiting":
        wait = item["wait"]
        days = calendar.between(wait["since"].date(), now.date())
        due = sum(days >= limit for limit in steps)
        done = wait["nudges"]
        propose = STEPS[done] if due > done and done < len(STEPS) else "none"
        out["waiting"] = {"by": wait["by"], "since": wait["since"].isoformat(), "workdays": days,
                          "nudges_done": done, "step_due": due, "propose": propose}
    if item["state"] == "blocked":
        block = item["block"]
        out["blocked"] = {"note": block["note"], "since": block["since"].isoformat(),
                          "workdays": calendar.between(block["since"].date(), now.date())}
    return out


def state_of(item_id: str, items: dict, now: datetime, calendar: Calendar, steps: list[int]) -> dict:
    """An item with no event is idle, and `recorded: false` says nothing was ever recorded for that id (which may
    also be an id that is on no board)."""
    if item_id not in items:
        return {"item": item_id, "state": "idle", "recorded": False}
    return describe(item_id, items[item_id], now, calendar, steps)


def read_board(path: Path) -> str:
    """todo.md's text exactly as stored: no newline translation, so an edit can write the same bytes back."""
    try:
        return path.read_bytes().decode("utf-8")
    except UnicodeDecodeError as error:
        raise Refused(f"{path} is not valid UTF-8 (byte {error.start}); fix the file first") from None
    except OSError as error:
        raise Refused(f"cannot read {path}: {error.strerror}") from None


def split_lines(text: str) -> list[str]:
    """The text as lines that each keep their own ending (`\n`, `\r\n`, or a lone `\r`), so joining them gives
    the same bytes back. Nothing else ends a line: not a form feed, not a Unicode line separator."""
    return re.findall(r"[^\r\n]*(?:\r\n|\n|\r)|[^\r\n]+", text)


def headings(lines: list[str]) -> list[int | None]:
    """Each line's heading level, else None. A heading is ATX at the start of the line: one to six `#`, a space or
    tab, then text. A bare `#`, or `#` followed only by spaces, is no heading. Code fences are not tracked: a fence
    that never closes would swallow the rest of the board. A line such as `# setup` at the start of a line inside
    a fence is read as a heading; indent it, as notes are."""
    return [len(m.group(1)) if (m := re.match(r"^(#{1,6})[ \t]+\S", raw.rstrip("\r\n"))) else None
            for raw in lines]


def blocks_of(lines: list[str]) -> dict[str, dict]:
    """Where each section sits: its heading's index and its items as [start, end) line ranges, in file order.
    - A section is one of the four `## Name` headings. It ends at the next `#` or `##` heading, whatever its
      text, so a line under `## Next (this week)` or `# Archive` belongs to no section; a deeper heading
      (`### Group`) is inside the section. Headings are read as `headings` says.
    - An item is its `- ` line and what belongs to it: the lines right under it that start no new item or
      heading, and after a blank line, the indented ones (a paragraph or list of notes)."""
    found, current, block, gap = {}, None, None, False
    levels = headings(lines)
    for index, raw in enumerate(lines):
        line = raw.rstrip("\r\n")
        level = levels[index]
        if level is not None and level <= 2:
            named = re.match(r"^## (\w+)\s*$", line)
            current = named.group(1) if named and named.group(1) in SECTIONS else None
            if current:
                found.setdefault(current, {"heading": index, "items": []})
            block = None
        elif level is not None:
            block = None
        elif current and line.startswith("- "):
            block, gap = [index, index + 1], False
            found[current]["items"].append(block)
        elif block is not None and not line.strip():
            gap = True  # a blank line belongs to the item only if an indented line follows it
        elif block is not None and (line[:1] in (" ", "\t") or not gap):
            block[1], gap = index + 1, False
        else:
            block = None
    return found


def parse_todo(path: Path) -> dict[str, list[dict]]:
    """Return each section's items as {id, fields} from todo.md's ' · '-separated lines."""
    sections = {name: [] for name in SECTIONS}
    lines = split_lines(read_board(path))
    for name, part in blocks_of(lines).items():
        for start, _ in part["items"]:
            sections[name].append(item_entry(lines[start]))
    return sections


def item_entry(line: str) -> dict:
    """An item's `- ` line as {id, fields}, with `url` when the id is a link."""
    parts = [piece.strip() for piece in line.rstrip("\r\n")[2:].split(" · ")]
    link = re.match(r"^\[([^\]]+)\](?:\(([^)]*)\))?", parts[0])
    fields = dict(piece.split(": ", 1) for piece in parts[1:] if ": " in piece)
    entry = {"id": link.group(1) if link else parts[0], "fields": fields}
    if link and link.group(2):
        entry["url"] = link.group(2)
    return entry


def parse_done(path: Path) -> list[dict]:
    """The items `done` filed under a day file's `## Done`, as parse_todo gives them."""
    lines, inside, found = split_lines(read_board(path)), False, []
    for line, level in zip(lines, headings(lines)):
        if level in (1, 2):
            inside = bool(re.match(r"^## Done\s*$", line.rstrip("\r\n")))
        elif inside and line.startswith("- "):
            found.append(item_entry(line))
    return found


def line_id(line: str) -> str:
    first = line.rstrip("\r\n")[2:].split(" · ")[0].strip()
    link = re.match(r"^\[([^\]]+)\]", first)
    return link.group(1) if link else first


def find_block(lines: list[str], item_id: str) -> tuple[str, list[int]]:
    """The section and [start, end) range of an item listed exactly once."""
    hits = [(name, block) for name, part in blocks_of(lines).items() for block in part["items"]
            if line_id(lines[block[0]]) == item_id]
    if not hits:
        raise Refused(f"{item_id} is not listed in todo.md")
    if len(hits) > 1:
        raise Refused(f"{item_id} is listed {len(hits)} times in todo.md (lines "
                      f"{', '.join(str(block[0] + 1) for _, block in hits)}); fix that by hand first")
    return hits[0]


@contextlib.contextmanager
def events_lock(path: Path):
    """Hold `.events.lock` beside the log while a verb reads it, decides, and appends, so two sessions never both
    record what only one of them may. Released before the board is edited: the board has a lock of its own."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with board_lock(path.resolve(), ".events.lock", "the log"):
        yield


@contextlib.contextmanager
def board_lock(target: Path, name: str = ".todo.lock", what: str = "the board"):
    """Hold `.todo.lock` beside the real board file, so every path to one board (a link to it, or the file
    itself) takes the same lock. Waits LOCK_WAIT seconds for another todo.py, then refuses: a process stuck
    with the lock must not hang every other session. Where the system cannot lock at all, the edit goes on
    without one, as it does where Python has no `fcntl`."""
    try:
        handle = target.with_name(name).open("a")
    except OSError as error:
        raise Refused(f"cannot lock {what} in {target.parent} ({error.strerror}); {what} was not "
                      "changed") from None
    with handle:
        if fcntl is not None:
            deadline = time.monotonic() + LOCK_WAIT
            while True:
                try:
                    fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() >= deadline:
                        raise Refused(f"another todo.py has held {what}'s lock for {LOCK_WAIT} s; {what} "
                                      "was not changed") from None
                    time.sleep(0.05)
                except OSError as error:
                    if error.errno not in LOCK_UNSUPPORTED:
                        raise Refused(f"cannot lock {what} ({error.strerror}); {what} was not changed") from None
                    break  # this filesystem has no flock: go on without one, as without fcntl
        yield


def edit(path: Path, change, commit=None):
    """Run change(lines) on todo.md's lines and write the result back; return what change returned.
    - Under the lock, and replaced with one rename, so a reader never sees half a file.
    - A board that is a symbolic link stays one: the file it points to is the one replaced. The file keeps its
      permissions. Refused: a board the user cannot write to, and one with a hard link, which a rename would
      leave pointing at the old text.
    - Bytes outside the changed lines are kept: each line's own ending, a missing final newline, every other line.
    - A write by something that does not take the lock (an edit by hand) before the last check is seen and the
      change is made again on the new text; after three such tries it is refused. The last check is right before
      the rename: a write in the instant between the two is lost, as no lock can stop a writer that takes none.
    - An edit that changes nothing writes nothing. A draft left by an edit that was killed is removed.
    - `commit(result)`, when given, runs under the lock right before the rename, and again on each try made
      again, so it must be safe to repeat. When it refuses, the board is not changed."""
    if not path.is_file():
        raise Refused(f"todo file not found: {path}")
    target = path.resolve()
    if not os.access(target, os.W_OK):
        raise Refused(f"{path} is read-only; the board was not changed")
    if target.stat().st_nlink > 1:
        raise Refused(f"{path} has a hard link: replacing it would leave the other name with the old text. "
                      "Use a symbolic link instead; the board was not changed")
    with board_lock(target):
        for stale in target.parent.glob(".todo.*.tmp"):  # only a holder of this lock writes drafts
            with contextlib.suppress(OSError):
                stale.unlink()
        for _ in range(3):
            before = read_board(target)
            lines = split_lines(before)
            open_end = bool(lines) and not lines[-1].endswith(("\n", "\r"))
            if open_end:  # no final newline: close the last line while editing, reopen it after
                endings = [line[len(line.rstrip("\r\n")):] for line in lines[:-1]]
                lines[-1] += max(set(endings), key=endings.count) if endings else "\n"
            result = change(lines)
            if open_end and lines:
                lines[-1] = lines[-1].rstrip("\r\n")
            after = "".join(lines)
            if after == before:
                return result
            try:
                number, name = tempfile.mkstemp(dir=target.parent, prefix=".todo.", suffix=".tmp")
            except OSError as error:
                raise Refused(f"cannot write beside {path} ({error.strerror}); the board was not changed") from None
            draft = Path(name)
            try:
                with open(number, "wb") as handle:
                    handle.write(after.encode("utf-8"))
                    handle.flush()
                    os.fsync(handle.fileno())
                shutil.copymode(target, draft)
                if read_board(target) != before:
                    continue
                if commit is not None:
                    commit(result)
                    if read_board(target) != before:  # written by hand while the commit ran: redo it all
                        continue
                os.replace(draft, target)
                return result
            except OSError as error:
                raise Refused(f"cannot write {path} ({error.strerror}); the board was not changed") from None
            finally:
                with contextlib.suppress(OSError):
                    draft.unlink()
        raise Refused("todo.md kept changing while it was being edited; the board was not changed")


def end_of_section(lines: list[str], part: dict, others: list) -> int:
    """Where an item goes to be the last of a section: after its last item, or, with none, after the text that opens
    the section, which would otherwise be read as the item's notes."""
    if others:
        return others[-1][1]
    levels = headings(lines)
    end = next((n for n in range(part["heading"] + 1, len(lines)) if levels[n] in (1, 2)), len(lines))
    while end > part["heading"] + 1 and not lines[end - 1].strip():
        end -= 1
    return end


def section_named(name: str) -> str:
    for section in SECTIONS:
        if section.lower() == name.lower():
            return section
    raise Refused(f"{name!r} is not a section; use one of {', '.join(s.lower() for s in SECTIONS)}")


def move(path: Path, item_id: str, section: str, top: bool = False, before: str | None = None,
         after: str | None = None, still=None, only_from: str | None = None) -> dict:
    """Move one item, with the notes indented under it, to a section of todo.md; nothing else changes.
    `still()`, when given, runs under the lock and refuses the move when it returns a reason. With `only_from`,
    a line in another section stays where it is (`moved: false`, with `why`)."""
    section, anchor = section_named(section), before or after
    if anchor == item_id:
        raise Refused(f"{item_id} cannot be placed before or after itself")

    def change(lines: list[str]) -> dict:
        reason = still() if still else None
        if reason:
            raise Refused(reason)
        parts = blocks_of(lines)
        came_from, (start, end) = find_block(lines, item_id)
        if only_from and came_from != only_from:  # nothing to move: say so before any other check
            return {"item": item_id, "from": came_from.lower(), "section": came_from.lower(), "moved": False,
                    "why": f"the line is not under {only_from}"}
        if section not in parts:
            raise Refused(f"todo.md has no `## {section}` section")
        blocks = parts[section]["items"]
        here = next((n for n, block in enumerate(blocks) if block[0] == start), None)
        others = [block for block in blocks if block[0] != start]
        if anchor:
            place, spot = find_block(lines, anchor)
            if place != section:
                raise Refused(f"{anchor} is not in {section.lower()}")
            at = blocks.index(spot)
            settled = here is not None and here == (at - 1 if before else at + 1)
            dest = spot[0] if before else spot[1]
        elif top:
            settled, dest = here == 0, others[0][0] if others else end_of_section(lines, parts[section], [])
        else:
            settled = here is not None and here == len(blocks) - 1
            dest = end_of_section(lines, parts[section], others)
        if not settled:
            block = lines[start:end]
            if dest >= end:
                lines[dest:dest] = block
                del lines[start:end]
            else:
                del lines[start:end]
                lines[dest:dest] = block
        order = [line_id(lines[block[0]]) for block in blocks_of(lines)[section]["items"]]
        return {"item": item_id, "from": came_from.lower(), "section": section.lower(),
                "position": order.index(item_id) + 1, "moved": not settled}

    return edit(path, change)


def set_next(path: Path, item_id: str, text: str) -> dict:
    text = text.strip()
    if len(text.splitlines()) != 1:  # splitlines also breaks at form feeds and the Unicode line separators
        raise Refused("next takes one line of text")
    if " · " in text or text.startswith("·") or text.endswith("·"):
        raise Refused("the text cannot hold ' · ', or start or end with '·': it separates the fields of the line")

    def change(lines: list[str]) -> dict:
        _, (start, _) = find_block(lines, item_id)
        content = lines[start].rstrip("\r\n")
        ending = lines[start][len(content):]
        parts = content.split(" · ")
        was = None
        for position, field in enumerate(parts):
            if position and (field.strip() == "next:" or field.strip().startswith("next: ")):
                was, parts[position] = field.strip()[len("next:"):].strip(), f"next: {text}"
                break
        else:
            origin = [position for position, field in enumerate(parts)
                      if position and field.strip().startswith("from: ")]
            parts.insert(origin[0] if origin else len(parts), f"next: {text}")
        lines[start] = " · ".join(parts) + ending
        return {"item": item_id, "next": text, "was": was, "changed": was != text}

    return edit(path, change)


class DayChanged(Exception):
    """The day file is no longer the text a `done` built its new text from."""


def write_whole(path: Path, text: str, mode_from: Path, expected: str | None = None) -> None:
    """Replace or create a file with one rename. A link stays a link (the file it points to is replaced); an
    existing file keeps its permissions, a new one takes those of `mode_from`. Refused: a file the user cannot
    write to, and one with a hard link. With `expected`, the file is read again right before the rename and
    DayChanged is raised, with nothing written, when it no longer holds that text (no file holds "")."""
    target = path.resolve()
    if target.exists():
        if not os.access(target, os.W_OK):
            raise Refused(f"{path} is read-only")
        if target.stat().st_nlink > 1:
            raise Refused(f"{path} has a hard link: replacing it would leave the other name with the old text")
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        number, name = tempfile.mkstemp(dir=target.parent, prefix=".day.", suffix=".tmp")
    except OSError as error:
        raise Refused(f"cannot write beside {path} ({error.strerror})") from None
    draft = Path(name)
    try:
        with open(number, "wb") as handle:
            handle.write(text.encode("utf-8"))
            handle.flush()
            os.fsync(handle.fileno())
        shutil.copymode(target if target.exists() else mode_from, draft)
        if expected is not None and (read_board(target) if target.exists() else "") != expected:
            raise DayChanged
        os.replace(draft, target)
    except OSError as error:
        raise Refused(f"cannot write {path} ({error.strerror})") from None
    finally:
        with contextlib.suppress(OSError):
            draft.unlink()


def with_done(day_text: str, day: date, block: list[str]) -> str:
    """The day file's text with the item's lines added at the end of its `## Done` section.
    - No file yet: `# <day>`, a blank line, and `## Done`. No `## Done` section: one is added before `## End`
      when there is one (the template's order), else at the end.
    - The lines take the day file's own line ending. A missing final newline stays missing, unless the lines go
      after the last line.
    - An item whose lines are all already in the section, in a row, is not added again: that is `done` run once
      more after a board that could not follow, or the same edit tried again. The same first line with other
      notes (an item done, put back, and done again) is added again, so no note is lost."""
    lines = split_lines(day_text)
    endings = [line[len(line.rstrip("\r\n")):] for line in lines if line.endswith(("\n", "\r"))]
    eol = max(set(endings), key=endings.count) if endings else "\n"
    block = [line.rstrip("\r\n") + eol for line in block]
    if not lines:
        return "".join([f"# {day.isoformat()}{eol}", eol, f"## Done{eol}", *block])
    open_end = not lines[-1].endswith(("\n", "\r"))
    if open_end:
        lines[-1] += eol
    bare = [line.rstrip("\r\n") for line in lines]
    heads = [n for n, level in enumerate(headings(lines)) if level in (1, 2)]
    done = next((n for n in heads if re.match(r"^## Done\s*$", bare[n])), None)
    if done is None:
        end = next((n for n in heads if re.match(r"^## End\s*$", bare[n])), None)
        if end is None:
            lines += ([eol] if bare[-1].strip() else []) + [f"## Done{eol}"] + block
            return "".join(lines)
        lines[end:end] = [f"## Done{eol}", *block, eol]
    else:
        stop = next((n for n in heads if n > done), len(lines))
        wanted, section = [line.rstrip("\r\n") for line in block], bare[done + 1:stop]
        if wanted and any(section[n:n + len(wanted)] == wanted for n in range(len(section) - len(wanted) + 1)):
            return day_text
        last = stop
        while last > done + 1 and not bare[last - 1].strip():
            last -= 1
        lines[last:last] = block
    if open_end and lines[-1] == bare[-1] + eol:  # the old last line is still last: give its open end back
        lines[-1] = bare[-1]
    return "".join(lines)


def finish(path: Path, item_id: str, day_file: Path, day: date) -> dict:
    """After a `done` event: take the item and its notes out of todo.md and add them to the day file's Done
    section, under the board's lock. The day file is written first, right before the board's rename: if the
    rename then fails, the item is in both files, never in neither."""
    def change(lines: list[str]) -> dict:
        section, (start, end) = find_block(lines, item_id)
        block = lines[start:end]
        while block and not block[-1].strip():
            block.pop()
        del lines[start:end]
        return {"section": section.lower(), "block": block}

    first: dict = {}  # the day file before this run wrote it ("text"), and what this run wrote ("wrote")

    def commit(result: dict) -> None:
        """Write the day file, safe to repeat. A redo after this run already wrote it starts again from the file
        as it was, so a note changed on the board since is filed once. An edit by hand to the day file before
        this run wrote it is kept: the file is read again right before the rename, and the text is built again
        on a change. One made after it, with a redo to come, is refused rather than guessed at: the item stays
        on the board, and the reason says to check the day file."""
        for stale in day_file.resolve().parent.glob(".day.*.tmp"):  # only a holder of the board's lock writes these
            with contextlib.suppress(OSError):
                stale.unlink()
        for _ in range(3):
            try:
                current = read_board(day_file) if day_file.exists() else ""
            except Refused as error:
                raise Refused(f"{error}; the board was not changed") from None
            if current == first.get("wrote"):
                base = first["text"]
            elif "wrote" in first:
                raise Refused(f"{day_file} was edited while done wrote it, and todo.md changed too: {item_id} is "
                              "still on the board and may also be in the day file. Check its Done, then run done "
                              "again")
            else:
                base = current
            text = with_done(base, day, result["block"])
            try:
                write_whole(day_file, text, path.resolve(), expected=current)
            except DayChanged:
                continue
            first.update(text=base, wrote=text)
            return
        raise Refused(f"{day_file} kept changing while done wrote it; the board was not changed")

    result = edit(path, change, commit)
    return {"moved": True, "from": result["section"], "to": str(day_file)}


def one_field(key: str, value: str) -> str:
    value = value.strip()
    if not value:
        raise Refused(f"{key} is empty")
    if len(value.splitlines()) != 1:
        raise Refused(f"{key} takes one line of text")
    if " · " in value or value.startswith("·") or value.endswith("·"):
        raise Refused(f"{key} cannot hold ' · ', or start or end with '·': it separates the fields of the line")
    return value


def new_item(args, path: Path, settings: dict, record) -> dict | None:
    """For `add --name`: write a local item's line at the end of its section, with the next local id, and raise the
    marker, in one edit under the board's lock. The number is the marker's, or one past the highest ever used (the
    board, the day files, the log) when the marker is missing or fell behind. `record(id)` appends the event, right
    before the board is replaced: a run stopped between the two skips a number, and never leaves an item undated or
    twice. None for `add ITEM`, whose line the caller wrote; else sets args.item and returns the section and line."""
    given = [key for key in ("section", *FIELDS[1:]) if getattr(args, key) is not None]
    if args.name is None:
        if given:
            raise Refused(f"--{given[0]} goes only with --name, which writes the line of a new local item")
        if args.item is None:
            raise Refused("give the id of a line already in todo.md, or --name and --section for a new local item")
        return None
    if args.item is not None:
        raise Refused(f"a new local item takes its id from the marker: drop {args.item}, or drop --name when its line "
                      "is already in todo.md")
    if args.section is None:
        raise Refused("--name needs --section: now, next, waiting, or later")
    section = section_named(args.section)
    values = {key: one_field(key, getattr(args, key)) for key in FIELDS if getattr(args, key) is not None}
    values.setdefault("from", "to-confirm")
    if "pct" in values:
        values["pct"] = values["pct"].removesuffix("%")
    for key, (pattern, shape) in VALUES.items():
        if key in values and not re.fullmatch(pattern, values[key]):
            raise Refused(f"{key} takes {shape}, not {values[key]!r}")
    if "due" in values:
        parse_due("the new item", values["due"])
    created = not path.exists()
    try:
        path.touch()
    except OSError as error:
        raise Refused(f"cannot create {path} ({error.strerror})") from None
    recorded = []

    def change(lines: list[str]) -> dict:
        if not "".join(lines).strip():  # a board with nothing yet
            lines[:] = [f"## {name}\n" for name in SECTIONS]
        parts = blocks_of(lines)
        if section not in parts:
            raise Refused(f"todo.md has no `## {section}` section")
        top = min(part["heading"] for part in parts.values())  # the marker is above the sections, on line 1 or not
        place, marker = next(((n, found) for n in range(top) if (found := MARKER.match(lines[n]))), (0, None))
        prefix = settings.get("todo", {}).get("local_prefix") or (marker["prefix"] if marker else "L")
        first = int(marker["number"]) if marker and marker["prefix"] == prefix else 1
        used = [line_id(line) for line in lines if line.startswith("- ")]
        used += [entry["id"] for day in sorted((path.parent / "days").glob("*.md")) for entry in parse_done(day)]
        used += [event["item"] for event in read_events(path.parent / "events.jsonl") if event["item"] not in recorded]
        numbers = [int(found[1]) for item in used if (found := re.fullmatch(rf"{prefix}-(\d+)", item))]
        number = max([first] + [n + 1 for n in numbers])
        width = max(3, len(marker["number"]) if marker else 3)
        item_id, following = f"{prefix}-{number:0{width}d}", f"{prefix}-{number + 1:0{width}d}"
        heading = lines[parts[section]["heading"]]
        ending = heading[len(heading.rstrip("\r\n")):]
        line = " · ".join([f"- {item_id}", *(f"{key}: {values[key]}" for key in FIELDS if key in values)])
        at = end_of_section(lines, parts[section], parts[section]["items"])
        lines[at:at] = [line + ending]
        if marker:
            lines[place] = lines[place][:marker.start("prefix")] + following + lines[place][marker.end("number"):]
        else:
            lines[0:0] = [f"<!-- jsmd todo · next id: {following} -->{ending}"]
        return {"id": item_id, "section": section.lower(), "line": line}

    def commit(result: dict) -> None:
        if result["id"] not in recorded:  # the edit may be tried again, and with another id
            record(result["id"])
            recorded.append(result["id"])

    try:
        written = edit(path, change, commit)
    except Exception:
        if created and not path.stat().st_size:
            path.unlink()
        raise
    args.item = written.pop("id")
    return written


def section_on_board(path: Path, item_id: str) -> str | None:
    """The section the item's line is in now, lower case; None when the board cannot say."""
    try:
        return find_block(split_lines(read_board(path)), item_id)[0].lower()
    except Refused:
        return None


def follow(path: Path, item_id: str, section: str | None, events: Path, waiting: bool,
           only_from: str | None = None) -> dict:
    """After a `wait` or `back` event: move the line to where the event puts it. The event is already recorded,
    so a board that cannot follow it is reported under `why`, never raised: a failure here must not look like a
    failed command, or the retry records the event twice. Under the lock, the move happens only while the item
    is still waiting (`wait`) or no longer waiting (`back`): a `back` recorded while this `wait` waited for the
    lock would otherwise leave the line under Waiting with no wait running."""
    recorded = "The event is recorded: do not run the command again; place the line with `move`"
    if section is None:
        return {"moved": False, "why": f"no section is recorded for this wait. {recorded}"}

    def still() -> str | None:
        state = (replay(read_events(events)).get(item_id) or {}).get("state")
        if (state == "waiting") != waiting:
            return f"a later event left {item_id} {state}; the line stays where it is"
        return None

    try:
        moved = move(path, item_id, section, still=still, only_from=only_from)
    except Refused as error:
        return {"moved": False, "why": f"{error}. {recorded}"}
    except Exception as error:  # the record is written; the board is the lesser half
        return {"moved": False, "why": f"{error.__class__.__name__}: {error}. {recorded}"}
    if "why" in moved:
        return {"moved": False, "why": moved["why"]}
    return {"moved": moved["moved"], "section": moved["section"], "from": moved["from"]}


def done_day(items: dict, item_id: str, now: datetime) -> date:
    """The day of the recorded `done`: a `done` run again after midnight, to move a line the board could not
    take, files it under the day the item was done, not the day of the retry."""
    done_at = (items.get(item_id) or {}).get("done_at")
    return done_at.date() if done_at else now.date()  # the event's own offset: the day where it was done


def file_done(path: Path, item_id: str, day_file: Path, day: date) -> dict:
    """`follow` for `done`: the event is recorded, so a board that cannot follow is reported, never raised."""
    again = "The event is recorded: once the cause is fixed, run done again; it moves the line and records nothing"
    if not path.is_file():
        return {"moved": False, "why": f"todo file not found: {path}; nothing to move"}
    try:
        find_block(split_lines(read_board(path)), item_id)
    except Refused as error:
        if "is not listed" in str(error):
            return {"moved": False, "why": f"{error}; nothing to move"}
        return {"moved": False, "why": f"{error}. {again}"}
    try:
        return finish(path, item_id, day_file, day)
    except Refused as error:
        return {"moved": False, "why": f"{error}. {again}"}
    except Exception as error:  # the record is written; the board is the lesser half
        return {"moved": False, "why": f"{error.__class__.__name__}: {error}. {again}"}


def limits(path: Path, settings: dict, p1_ids: list[str]) -> dict:
    if not path.is_file():
        raise Refused(f"todo file not found: {path}")
    rules = {**DEFAULT_LIMITS, **settings.get("limits", {})}
    sections = parse_todo(path)
    now_items = sections["Now"]
    open_items = [item for name in ("Now", "Next", "Waiting") for item in sections[name]]
    counts = {
        "now": len(now_items),
        "p1": sum(item["fields"].get("prio") == "P1" or item["id"] in p1_ids for item in now_items),
    }
    result = {key: {"count": counts[key], "limit": rules[key]} for key in ("now", "p1")}
    result["from"] = {}
    for origin, limit in rules.get("from", {}).items():
        count = sum(item["fields"].get("from", "to-confirm") == origin for item in open_items)
        result["from"][origin] = {"count": count, "limit": limit}
    over = [f"{key}: {value['count']} > {value['limit']}"
            for key, value in result.items() if key != "from" and value["count"] > value["limit"]]
    over += [f"from {origin}: {value['count']} > {value['limit']}"
             for origin, value in result["from"].items() if value["count"] > value["limit"]]
    result["over"] = over
    return result


def parse_due(item_id: str, text: str) -> date:
    found = re.match(r"^\d{4}-\d{2}-\d{2}", text.strip())
    try:
        return date.fromisoformat(found.group(0)) if found else date.fromisoformat(text)
    except ValueError:
        raise Refused(f"{item_id}: due is not a YYYY-MM-DD date: {text!r}") from None


def overview(path: Path, settings: dict, items: dict, now: datetime, calendar: Calendar, steps: list[int],
             dues: dict[str, str]) -> dict:
    """One row per listed item: state, next, due, and whether it needs the user, in the table's order."""
    if not path.is_file():
        raise Refused(f"todo file not found: {path}")
    rules = {**DEFAULT_OVERVIEW, **settings.get("overview", {})}
    today, sections = now.date(), parse_todo(path)
    rows, done_but_listed = [], []
    for section in SECTIONS:
        if section.lower() not in rules["sections"]:
            continue
        for position, entry in enumerate(sections[section]):
            item_id = entry["id"]
            state = (describe(item_id, items[item_id], now, calendar, steps) if item_id in items
                     else {"item": item_id, "state": "idle"})
            if state["state"] == "done":
                done_but_listed.append(item_id)
                continue
            row = {**state, "section": section.lower(), "next": entry["fields"].get("next")}
            if "url" in entry:
                row["url"] = entry["url"]
            why = []
            if state["state"] in ("active", "idle") and section in ("Now", "Waiting"):
                why.append("your-turn")
            elif state["state"] == "blocked":
                why.append("blocked")
            elif state.get("waiting", {}).get("propose", "none") != "none":
                why.append(state["waiting"]["propose"])
            if state.get("stale"):
                why.append("still-open")
            due_text = dues.get(item_id) or entry["fields"].get("due")
            due = parse_due(item_id, due_text) if due_text else None
            if due:
                left = calendar.between(today, due) if due >= today else -calendar.between(due, today)
                row.update(due=due.isoformat(), due_workdays=left, late=due < today)
                if due < today:
                    why.append("late")
                elif left <= rules["due_soon"]:
                    why.append("due-soon")
            row.update(action=bool(why), why=why)
            rows.append((not why, due is None, due or today, SECTIONS.index(section), position, row))
    rows.sort(key=lambda key: key[:5])
    result = {"rows": [key[5] for key in rows],
              "count": {"rows": len(rows), "action": sum(not key[0] for key in rows),
                        "late": sum(key[5].get("late", False) for key in rows)}}
    if done_but_listed:
        result["done_but_listed"] = done_but_listed
    return result


VERB_HELP = {"add": "date a new item in events.jsonl; with --name, first write its line with the next local id"}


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
    parser.add_argument("--now", help="ISO 8601 time to act at, instead of the clock (for tests and backfill)")
    commands = parser.add_subparsers(dest="command", required=True)
    for verb in VERBS:
        about = VERB_HELP.get(verb, f"record a {verb} event")
        sub = commands.add_parser(verb, help=about, description=about)
        sub.add_argument("item", nargs="?" if verb in ("stop", "add") else None)
        if verb == "add":
            sub.add_argument("--section", help="now, next, waiting, or later; with --name")
            for key in FIELDS:
                sub.add_argument(f"--{key}", help=f"the {key} field of a new local item"
                                 + (", which takes the next local id" if key == "name" else ""))
        if verb == "wait":
            sub.add_argument("--by", required=True, help="who the item waits on")
        sub.add_argument("--note", required=verb == "block",
                         help="what blocks it" if verb == "block" else "optional note")
    status = commands.add_parser("status", help="state of one or every open item")
    status.add_argument("item", nargs="?")
    status.add_argument("--all", action="store_true", help="include done items")
    workdays = commands.add_parser("workdays", help="count working days")
    workdays.add_argument("start", type=date.fromisoformat)
    workdays.add_argument("end", type=date.fromisoformat, nargs="?")
    limit = commands.add_parser("limits", help="check todo.md against routine.limits")
    limit.add_argument("--p1", nargs="*", default=[], help="tracker ids that are P1")
    mover = commands.add_parser("move", help="move an item's line in todo.md to a section")
    mover.add_argument("item")
    mover.add_argument("section", help="now, next, waiting, or later")
    place = mover.add_mutually_exclusive_group()
    place.add_argument("--top", action="store_true", help="first in the section (default: last)")
    place.add_argument("--before", metavar="ID", help="right before this item of the section")
    place.add_argument("--after", metavar="ID", help="right after this item of the section")
    setter = commands.add_parser("next", help="set the next: field of an item's line in todo.md")
    setter.add_argument("item")
    setter.add_argument("text")
    aging = commands.add_parser("later", help="each Later item's last event and whether it is untouched for --days")
    aging.add_argument("--days", type=int, default=30, help="calendar days that make an item stale (default 30)")
    view = commands.add_parser("overview", help="rows for the overview table, with what needs the user")
    view.add_argument("--due", nargs="*", action="extend", default=[], metavar="ID=DATE",
                      help="a tracker item's live due date, which wins over todo.md")
    args = parser.parse_args(argv)

    try:
        settings = routine_settings(args.config)
        now = datetime.fromisoformat(args.now) if args.now else datetime.now().astimezone()
        if now.tzinfo is None:
            now = now.astimezone()
        calendar = Calendar(settings)
        if args.command == "workdays":
            print(json.dumps({"workdays": calendar.between(args.start, args.end or now.date())}))
            return 0
        if not (args.dir or settings.get("dir")):
            raise Refused("no routine directory: pass --dir or set routine.dir (see modes/routine.md Setup)")
        root = routine_dir(args.dir, settings)
        if args.command == "limits":
            print(json.dumps(limits(root / "todo.md", settings, args.p1), separators=(",", ":"), ensure_ascii=False))
            return 0
        if args.command == "move":
            print(json.dumps(move(root / "todo.md", args.item, args.section, args.top, args.before, args.after),
                             separators=(",", ":"), ensure_ascii=False))
            return 0
        if args.command == "next":
            print(json.dumps(set_next(root / "todo.md", args.item, args.text),
                             separators=(",", ":"), ensure_ascii=False))
            return 0
        path = root / "events.jsonl"
        items = replay(read_events(path))
        steps = settings.get("nudge", [2, 4, 6])
        if args.command == "later":
            print(json.dumps(later(root / "todo.md", read_events(path), now, args.days), separators=(",", ":"),
                             ensure_ascii=False))
            return 0
        if args.command == "overview":
            dues = {}
            for pair in args.due:
                item_id, sep, value = pair.partition("=")
                if not (sep and item_id and value):
                    raise Refused(f"--due takes ID=YYYY-MM-DD: {pair!r}")
                dues[item_id] = parse_due(item_id, value).isoformat()
            print(json.dumps(overview(root / "todo.md", settings, items, now, calendar, steps, dues),
                             separators=(",", ":"), ensure_ascii=False))
            return 0
        if args.command in VERBS:
            stamped = {"ts": now.isoformat(timespec="seconds")}
            with events_lock(path):
                fresh = new_item(args, root / "todo.md", settings, lambda item_id: append(path, [
                    {**stamped, "item": item_id, "event": "add", **({"note": args.note} if args.note else {})}
                ])) if args.command == "add" else None
                items = replay(read_events(path))  # again, now that nobody else can append
                targets = [args.item] if args.item else [i for i, item in items.items() if item["open_since"]]
                records, notes, todo_file = [], {}, root / "todo.md"
                for item_id in targets:
                    if not item_id or any(c.isspace() for c in item_id):
                        raise Refused(f"item id must be non-empty and have no spaces: {item_id!r}")
                    if fresh:
                        notes[item_id] = {"note": "add recorded", **fresh}
                        continue
                    if args.command == "stop" and not (item_id in items and items[item_id]["open_since"]):
                        notes[item_id] = {"note": "no open work period; nothing recorded"}
                        continue
                    if args.command == "start" and item_id in items and items[item_id]["open_since"]:
                        notes[item_id] = {"note": "already active; nothing recorded"}
                        continue
                    current = items.get(item_id)
                    if (args.command == "wait" and current and current["state"] == "waiting"
                            and current["wait"]["by"] == args.by):
                        notes[item_id] = {"note": f"already waiting on {args.by}; nothing recorded"}
                        continue
                    if (args.command == "block" and current and current["state"] == "blocked"
                            and current["block"]["note"] == args.note):
                        notes[item_id] = {"note": "already blocked for that reason; nothing recorded"}
                        continue
                    if (args.command == "done" and item_id in items and items[item_id]["state"] == "done"
                            and section_on_board(todo_file, item_id) is not None):
                        notes[item_id] = {"note": "already done; nothing recorded"}
                        continue
                    check(args.command, item_id, items.get(item_id))
                    record = {**stamped, "item": item_id, "event": args.command}
                    for key in ("by", "note"):
                        if getattr(args, key, None):
                            record[key] = getattr(args, key)
                    here = section_on_board(todo_file, item_id) if args.command == "wait" else None
                    if here not in (None, "waiting"):
                        record["from"] = here
                    elif here and current and current["last"] == "back" and current.get("came_from"):
                        record["from"] = current["came_from"]  # that `back` has not moved the line yet, or could not
                    records.append(record)
                    if args.command == "add":
                        notes[item_id] = {"note": "add recorded"}
                append(path, records)
            items = replay(read_events(path))
            if args.command == "wait":  # a line already under Waiting stays where it is in the section
                stays = {"moved": False, "section": "waiting", "from": "waiting", "why": "already under Waiting"}
                notes = {item_id: {**notes.get(item_id, {}), "board": (
                    stays if section_on_board(todo_file, item_id) == "waiting" else
                    follow(todo_file, item_id, "Waiting", path, True))} for item_id in targets}
            elif args.command == "done":
                notes = {item_id: {**notes.get(item_id, {}), "board": file_done(
                    todo_file, item_id, root / "days" / f"{done_day(items, item_id, now).isoformat()}.md",
                    done_day(items, item_id, now))} for item_id in targets}
            elif args.command == "back":
                notes = {item_id: {"board": follow(todo_file, item_id, items[item_id].get("came_from"), path, False,
                                                   only_from="Waiting")} for item_id in targets}
            print(json.dumps([{**state_of(i, items, now, calendar, steps), **notes.get(i, {})} for i in targets],
                             separators=(",", ":"), ensure_ascii=False))
            return 0
        chosen = [args.item] if args.item else [
            i for i, item in items.items() if args.all or item["state"] != "done"]
        print(json.dumps([state_of(i, items, now, calendar, steps) for i in chosen],
                         separators=(",", ":"), ensure_ascii=False))
        return 0
    except Refused as error:
        print(f"refused: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
