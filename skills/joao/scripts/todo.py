#!/usr/bin/env python3
"""Record and read the state of personal todo items, and compute the numbers the agent must not guess.

Events are appended to <routine dir>/events.jsonl, one JSON object per line:
  {"ts": "2026-11-30T10:00:00-03:00", "item": "L-001", "event": "start", "by": "...", "note": "..."}
The file is append-only: a mistake is corrected by a new event, never by editing a line. This script never
edits todo.md; it only reads it for `limits`.

Commands (all print JSON):
  start ITEM               open a work period; refuses if one is already open
  stop [ITEM]              close the open period of ITEM, or of every item without ITEM
  wait ITEM --by WHO       the ball is with someone else (closes an open period first)
  back ITEM                the ball is back with the user
  block ITEM --note WHY    blocked by something that is not a person (closes an open period first)
  unblock ITEM             no longer blocked
  nudge ITEM               the user sent a nudge to whoever the item waits on
  done ITEM                finished (closes an open period first)
  status [ITEM]            state, time spent, and for waiting items the nudge step to propose
  today                    minutes worked today per item
  workdays FROM [TO]       working days after FROM up to and including TO (default: today)
  limits [--p1 ID ...]     count todo.md against routine.limits; --p1 names tracker items that are P1

Working days come from routine.calendar (workdays and a holidays file, one YYYY-MM-DD per line, '#' for
comments). Nudge steps come from routine.nudge, working days since the wait began (default 2, 4, 6).
"""

import argparse
from datetime import date, datetime, timedelta
import importlib.util
import json
from pathlib import Path
import re
import sys

DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
STEPS = ["nudge", "nudge-again", "escalate"]
VERBS = ["start", "stop", "wait", "back", "block", "unblock", "nudge", "done"]
CLOSES_PERIOD = {"wait", "block", "done"}
SECTIONS = ["Now", "Next", "Waiting", "Later"]
DEFAULT_LIMITS = {"now": 3, "p1": 1, "from": {"other-team": 3}}


class Refused(Exception):
    """An event that would make the record wrong; nothing was written."""


def load_config_module():
    spec = importlib.util.spec_from_file_location("joao_config", Path(__file__).with_name("config.py"))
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
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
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
            "state": "idle", "open_since": None, "periods": [], "wait": None, "block": None,
        })
        kind, ts = event["event"], event["_ts"]
        if kind in CLOSES_PERIOD | {"stop"} and item["open_since"]:
            item["periods"].append((item["open_since"], ts))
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
    if verb == "stop" and not (item and item["open_since"]):
        raise Refused(f"{item_id} has no open work period")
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


def minutes(periods, open_since, now: datetime, since: datetime | None = None) -> int:
    total = 0.0
    for start, end in [*periods, *([(open_since, now)] if open_since else [])]:
        if since:
            start = max(start, since)
        total += max((end - start).total_seconds(), 0)
    return round(total / 60)


def describe(item_id: str, item: dict, now: datetime, calendar: Calendar, steps: list[int]) -> dict:
    out = {"item": item_id, "state": item["state"], "minutes": minutes(item["periods"], item["open_since"], now)}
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


def parse_todo(path: Path) -> dict[str, list[dict]]:
    """Return each section's items as {id, fields} from todo.md's ' · '-separated lines."""
    sections, current = {name: [] for name in SECTIONS}, None
    for line in path.read_text(encoding="utf-8").splitlines():
        heading = re.match(r"^## (\w+)\s*$", line)
        if heading:
            current = heading.group(1) if heading.group(1) in sections else None
        elif current and line.startswith("- "):
            parts = [part.strip() for part in line[2:].split(" · ")]
            link = re.match(r"^\[([^\]]+)\]", parts[0])
            fields = dict(part.split(": ", 1) for part in parts[1:] if ": " in part)
            sections[current].append({"id": link.group(1) if link else parts[0], "fields": fields})
    return sections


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
    commands.add_parser("today", help="minutes worked today per item")
    workdays = commands.add_parser("workdays", help="count working days")
    workdays.add_argument("start", type=date.fromisoformat)
    workdays.add_argument("end", type=date.fromisoformat, nargs="?")
    limit = commands.add_parser("limits", help="check todo.md against routine.limits")
    limit.add_argument("--p1", nargs="*", default=[], help="tracker ids that are P1")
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
        path = root / "events.jsonl"
        items = replay(read_events(path))
        steps = settings.get("nudge", [2, 4, 6])
        if args.command in VERBS:
            targets = [args.item] if args.item else [i for i, item in items.items() if item["open_since"]]
            records = []
            for item_id in targets:
                if not item_id or any(c.isspace() for c in item_id):
                    raise Refused(f"item id must be non-empty and have no spaces: {item_id!r}")
                check(args.command, item_id, items.get(item_id))
                record = {"ts": now.isoformat(timespec="seconds"), "item": item_id, "event": args.command}
                for key in ("by", "note"):
                    if getattr(args, key, None):
                        record[key] = getattr(args, key)
                records.append(record)
            append(path, records)
            items = replay(read_events(path))
            print(json.dumps([describe(i, items[i], now, calendar, steps) for i in targets],
                             indent=2, ensure_ascii=False))
            return 0
        if args.command == "status":
            if args.item and args.item not in items:
                raise Refused(f"no events for {args.item}")
            chosen = [args.item] if args.item else [
                i for i, item in items.items() if args.all or item["state"] != "done"]
            print(json.dumps([describe(i, items[i], now, calendar, steps) for i in chosen],
                             indent=2, ensure_ascii=False))
            return 0
        midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
        today = {i: minutes(item["periods"], item["open_since"], now, since=midnight) for i, item in items.items()}
        print(json.dumps({i: m for i, m in today.items() if m}, indent=2, ensure_ascii=False))
        return 0
    except Refused as error:
        print(f"refused: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
