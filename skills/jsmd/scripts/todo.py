#!/usr/bin/env python3
"""Record and read the state of personal todo items, and compute the numbers the agent must not guess. Time worked
is not measured here: metrics.py reads it from session transcripts. start and stop only mark which item is active.

Events are appended to <routine dir>/events.jsonl, one JSON object per line:
  {"ts": "2026-11-30T10:00:00-03:00", "item": "L-001", "event": "start", "by": "...", "note": "..."}
The file is append-only: a mistake is corrected by a new event, never by editing a line. In todo.md this script
changes one line at a time and nothing else: `move` and `next`, and `wait`, which moves the item to Waiting. Each
edit holds a lock and replaces the file in one step, so sessions that share a board do not lose each other's.

Commands (all print JSON):
  start ITEM               open a work period; refuses if one is already open
  stop [ITEM]              close the open period of ITEM, or of every item without ITEM; with none open it
                           records nothing and says so
  wait ITEM --by WHO       the ball is with someone else (closes an open period first); moves the item's line
                           in todo.md to Waiting, and prints under `board` whether it did
  back ITEM                the ball is back with the user
  block ITEM --note WHY    blocked by something that is not a person (closes an open period first)
  unblock ITEM             no longer blocked
  nudge ITEM               the user sent a nudge to whoever the item waits on
  done ITEM                finished (closes an open period first)
  status [ITEM]            state, and for waiting items the nudge step to propose; an item with no event
                           is idle
  move ITEM SECTION [--top | --before ID | --after ID]
                           move the item's line in todo.md to now, next, waiting, or later; at the end of the
                           section unless a place is given
  next ITEM TEXT           set the `next:` field of the item's line in todo.md
  workdays FROM [TO]       working days after FROM up to and including TO (default: today)
  limits [--p1 ID ...]     count todo.md against routine.limits; --p1 names tracker items that are P1
  overview [--due ID=DATE ...]
                           one row per item in the sections routine.overview names, with whether it needs the
                           user and why, sorted for the overview table; --due gives a tracker item's live due date

Working days come from routine.calendar (workdays and a holidays file, one YYYY-MM-DD per line, '#' for
comments). Nudge steps come from routine.nudge, working days since the wait began (default 2, 4, 6).

An overview row needs the user (action: true) when any of these holds, each named in `why`: the item is active or
idle (`your-turn`), blocked (`blocked`), waiting with a nudge step due (the step's name), past its due date
(`late`), or due within routine.overview.due_soon working days (`due-soon`, default 2).
"""

import argparse
import contextlib
from datetime import date, datetime, timedelta
import importlib.util
import json
import os
from pathlib import Path
import re
import sys

try:
    import fcntl
except ImportError:  # no flock on this system: edits to todo.md are not serialised
    fcntl = None

DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
STEPS = ["nudge", "nudge-again", "escalate"]
VERBS = ["start", "stop", "wait", "back", "block", "unblock", "nudge", "done"]
CLOSES_PERIOD = {"wait", "block", "done"}
SECTIONS = ["Now", "Next", "Waiting", "Later"]
DEFAULT_LIMITS = {"now": 3, "p1": 1, "from": {"other-team": 3}}
DEFAULT_OVERVIEW = {"sections": ["now", "next", "waiting"], "due_soon": 2}


class Refused(Exception):
    """An event that would make the record wrong; nothing was written."""


def load_config_module():
    spec = importlib.util.spec_from_file_location("jsmd_config", Path(__file__).with_name("config.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def routine_settings(config_file: Path | None) -> dict:
    config = load_config_module()
    path = (config_file or config.default_path()).expanduser()
    data, errors = config.load(path)
    if errors:
        raise Refused(f"settings at {path} are invalid; run config.py check")
    return (data or {}).get("routine", {})


class Calendar:
    def __init__(self, settings: dict):
        calendar = settings.get("calendar", {})
        self.workdays = {DAYS.index(day) for day in calendar.get("workdays", DAYS[:5])}
        self.holidays = set()
        if calendar.get("holidays"):
            path = Path(calendar["holidays"]).expanduser()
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
        item = items.setdefault(event["item"], {
            "state": "idle", "open_since": None, "wait": None, "block": None,
        })
        kind, ts = event["event"], event["_ts"]
        if kind in CLOSES_PERIOD | {"stop"}:
            item["open_since"] = None
        if kind == "start":
            item["open_since"] = ts
            item["state"] = "active"
        elif kind == "stop":
            if item["state"] == "active":
                item["state"] = "idle"
        elif kind == "wait":
            item.update(state="waiting", wait={"by": event.get("by"), "since": ts, "nudges": 0})
        elif kind == "back":
            item.update(state="idle", wait=None)
        elif kind == "block":
            item.update(state="blocked", block={"note": event.get("note"), "since": ts})
        elif kind == "unblock":
            item.update(state="idle", block=None)
        elif kind == "nudge" and item["wait"]:
            item["wait"]["nudges"] += 1
        elif kind == "done":
            item.update(state="done", wait=None, block=None)
    return items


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
    with path.open("a", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def describe(item_id: str, item: dict, now: datetime, calendar: Calendar, steps: list[int]) -> dict:
    out = {"item": item_id, "state": item["state"]}
    if item["open_since"]:
        out["open_since"] = item["open_since"].isoformat()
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
    """An item with no event yet is idle: it is on the board and nobody has recorded anything about it."""
    if item_id not in items:
        return {"item": item_id, "state": "idle"}
    return describe(item_id, items[item_id], now, calendar, steps)


def parse_todo(path: Path) -> dict[str, list[dict]]:
    """Return each section's items as {id, fields} from todo.md's ' · '-separated lines."""
    sections, current = {name: [] for name in SECTIONS}, None
    for line in path.read_text(encoding="utf-8").splitlines():
        heading = re.match(r"^## (\w+)\s*$", line)
        if heading:
            current = heading.group(1) if heading.group(1) in sections else None
        elif current and line.startswith("- "):
            parts = [part.strip() for part in line[2:].split(" · ")]
            link = re.match(r"^\[([^\]]+)\](?:\(([^)]*)\))?", parts[0])
            fields = dict(part.split(": ", 1) for part in parts[1:] if ": " in part)
            entry = {"id": link.group(1) if link else parts[0], "fields": fields}
            if link and link.group(2):
                entry["url"] = link.group(2)
            sections[current].append(entry)
    return sections


def line_id(line: str) -> str:
    first = line[2:].split(" · ")[0].strip()
    link = re.match(r"^\[([^\]]+)\]", first)
    return link.group(1) if link else first


def board(lines: list[str]) -> dict[str, dict]:
    """Where each section sits in todo.md: its heading's index and the indexes of its item lines."""
    found, current = {}, None
    for index, line in enumerate(lines):
        heading = re.match(r"^## (\w+)\s*$", line)
        if heading:
            current = heading.group(1) if heading.group(1) in SECTIONS else None
            if current:
                found[current] = {"heading": index, "items": []}
        elif current and line.startswith("- "):
            found[current]["items"].append(index)
    return found


def find_line(lines: list[str], item_id: str) -> int:
    hits = [index for part in board(lines).values() for index in part["items"] if line_id(lines[index]) == item_id]
    if not hits:
        raise Refused(f"{item_id} is not listed in todo.md")
    if len(hits) > 1:
        raise Refused(f"{item_id} is listed {len(hits)} times in todo.md (lines "
                      f"{', '.join(str(index + 1) for index in hits)}); fix that by hand first")
    return hits[0]


@contextlib.contextmanager
def editing(path: Path):
    """Read todo.md, let the caller change its lines, and write it back, all under one lock. The new text lands
    with one rename, so a reader never sees half a file and two sessions never write over each other."""
    if not path.is_file():
        raise Refused(f"todo file not found: {path}")
    with path.with_name(".todo.lock").open("a") as handle:
        if fcntl is not None:
            fcntl.flock(handle, fcntl.LOCK_EX)
        before = path.read_text(encoding="utf-8")
        lines = before.split("\n")
        yield lines
        after = "\n".join(lines)
        if after != before:
            draft = path.with_name(f".{path.name}.{os.getpid()}.tmp")
            draft.write_text(after, encoding="utf-8")
            os.replace(draft, path)


def section_named(name: str) -> str:
    for section in SECTIONS:
        if section.lower() == name.lower():
            return section
    raise Refused(f"{name!r} is not a section; use one of {', '.join(s.lower() for s in SECTIONS)}")


def move(path: Path, item_id: str, section: str, top: bool = False, before: str | None = None,
         after: str | None = None) -> dict:
    """Move one item's line to a section of todo.md; every other line stays as it was."""
    section = section_named(section)
    with editing(path) as lines:
        if section not in board(lines):
            raise Refused(f"todo.md has no `## {section}` section")
        source = find_line(lines, item_id)
        came_from = next(name for name, part in board(lines).items() if source in part["items"])
        anchor = before or after
        if anchor == item_id:
            raise Refused(f"{item_id} cannot be placed before or after itself")
        line = lines.pop(source)
        part = board(lines)[section]
        if anchor:
            spot = find_line(lines, anchor)
            if spot not in part["items"]:
                lines.insert(source, line)
                raise Refused(f"{anchor} is not in {section.lower()}")
            target = spot if before else spot + 1
        elif top or not part["items"]:
            target = part["items"][0] if part["items"] else part["heading"] + 1
        else:
            target = part["items"][-1] + 1
        lines.insert(target, line)
        order = [line_id(lines[index]) for index in board(lines)[section]["items"]]
    return {"item": item_id, "from": came_from.lower(), "section": section.lower(),
            "position": order.index(item_id) + 1, "moved": came_from != section or target != source}


def set_next(path: Path, item_id: str, text: str) -> dict:
    text = text.strip()
    if not text or "\n" in text or "\r" in text:
        raise Refused("next takes one line of text")
    if " · " in text:
        raise Refused("the text cannot hold ' · ': it separates the fields of the line")
    with editing(path) as lines:
        index = find_line(lines, item_id)
        parts = lines[index].split(" · ")
        was = None
        for position, field in enumerate(parts):
            if position and field.strip().startswith("next: "):
                was, parts[position] = field.strip()[len("next: "):], f"next: {text}"
                break
        else:
            origin = [position for position, field in enumerate(parts)
                      if position and field.strip().startswith("from: ")]
            parts.insert(origin[0] if origin else len(parts), f"next: {text}")
        lines[index] = " · ".join(parts)
    return {"item": item_id, "next": text, "was": was, "changed": was != text}


def to_waiting(path: Path, item_id: str) -> dict:
    """After a `wait` event: the line goes to Waiting. The event is already recorded, so a board that cannot
    follow it is reported, never refused."""
    try:
        moved = move(path, item_id, "Waiting")
    except Refused as error:
        return {"moved": False, "why": str(error)}
    return {"moved": moved["moved"], "section": moved["section"], "from": moved["from"]}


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
            if state["state"] in ("active", "idle"):
                why.append("your-turn")
            elif state["state"] == "blocked":
                why.append("blocked")
            elif state.get("waiting", {}).get("propose", "none") != "none":
                why.append(state["waiting"]["propose"])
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__.split("\n\n")[0],
        epilog=__doc__.split("\n\n", 1)[1], formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--config", type=Path, help="settings file (default: config.py's path)")
    parser.add_argument("--dir", type=Path, help="routine directory (default: routine.dir from the settings)")
    parser.add_argument("--now", help="ISO 8601 time to act at, instead of the clock (for tests and backfill)")
    commands = parser.add_subparsers(dest="command", required=True)
    for verb in VERBS:
        sub = commands.add_parser(verb, help=f"record a {verb} event")
        sub.add_argument("item", nargs="?" if verb == "stop" else None)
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
        root = (args.dir or Path(settings["dir"])).expanduser()
        if args.command == "limits":
            print(json.dumps(limits(root / "todo.md", settings, args.p1), indent=2, ensure_ascii=False))
            return 0
        if args.command == "move":
            print(json.dumps(move(root / "todo.md", args.item, args.section, args.top, args.before, args.after),
                             indent=2, ensure_ascii=False))
            return 0
        if args.command == "next":
            print(json.dumps(set_next(root / "todo.md", args.item, args.text), indent=2, ensure_ascii=False))
            return 0
        path = root / "events.jsonl"
        items = replay(read_events(path))
        steps = settings.get("nudge", [2, 4, 6])
        if args.command == "overview":
            dues = {}
            for pair in args.due:
                item_id, sep, value = pair.partition("=")
                if not (sep and item_id and value):
                    raise Refused(f"--due takes ID=YYYY-MM-DD: {pair!r}")
                dues[item_id] = parse_due(item_id, value).isoformat()
            print(json.dumps(overview(root / "todo.md", settings, items, now, calendar, steps, dues),
                             indent=2, ensure_ascii=False))
            return 0
        if args.command in VERBS:
            targets = [args.item] if args.item else [i for i, item in items.items() if item["open_since"]]
            records, notes = [], {}
            for item_id in targets:
                if not item_id or any(c.isspace() for c in item_id):
                    raise Refused(f"item id must be non-empty and have no spaces: {item_id!r}")
                if args.command == "stop" and not (item_id in items and items[item_id]["open_since"]):
                    notes[item_id] = {"note": "no open work period; nothing recorded"}
                    continue
                check(args.command, item_id, items.get(item_id))
                record = {"ts": now.isoformat(timespec="seconds"), "item": item_id, "event": args.command}
                for key in ("by", "note"):
                    if getattr(args, key, None):
                        record[key] = getattr(args, key)
                records.append(record)
            append(path, records)
            items = replay(read_events(path))
            if args.command == "wait" and (root / "todo.md").is_file():
                notes = {item_id: {"board": to_waiting(root / "todo.md", item_id)} for item_id in targets}
            print(json.dumps([{**state_of(i, items, now, calendar, steps), **notes.get(i, {})} for i in targets],
                             indent=2, ensure_ascii=False))
            return 0
        chosen = [args.item] if args.item else [
            i for i, item in items.items() if args.all or item["state"] != "done"]
        print(json.dumps([state_of(i, items, now, calendar, steps) for i in chosen], indent=2, ensure_ascii=False))
        return 0
    except Refused as error:
        print(f"refused: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
