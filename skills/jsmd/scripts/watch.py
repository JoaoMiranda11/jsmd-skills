#!/usr/bin/env python3
__doc__ = """Keep the numbers of a rollout watch: the plan, each round's colours, when the next round is due, and whether
the watch is done. The agent reads the sources; this script decides colours and times.

A watch lives in <dir>/<slug>/ (default dir: ${XDG_STATE_HOME:-~/.local/state}/jsmd/watch):
  plan.json     the plan, written once by `start`
  rounds.jsonl  one line per round, append-only
  closed.json   written by `close`; no round is accepted after it

Plan file given to `start` (JSON):
  {"change": "<link>", "rollback": "<who decides and how; never run by the agent>",
   "rollback_to": {"audience": "dev", "place": "#team-ops", "circle": "team"},
   "sources": [{"name": "errors", "kind": "command", "how": "<how to read it>", "metric": "<what number>"},
               {"name": "conversion", "kind": "mcp", "how": "<how to read it>", "metric": "<what number>"}],
   "thresholds": {"errors": {"green_below": 1, "red_above": 3}, "conversion": {"green_above": 20, "red_below": 15}},
   "baseline": {"errors": 0.4},
   "rounds": ["+15m", "+1h", "+4h", "+1d"],
   "done_when": "all-green"}

A source's `kind` is mcp, command, or paste; `done_when` is all-green, no-red, or last-green.

`rollback_to` is where a red round's message to whoever `rollback` names goes: the `comms` audience, the place, and
`circle` (me, team, org, or external) only when no rule in comms.places gives the place's circle. Leave the key out
when the user decides the rollback.

Colours: green, yellow, red; a source with no value or no threshold is unknown. The round's overall colour is the
worst source, with unknown counted as yellow.

Commands (all print JSON):
  start SLUG --plan FILE              validate the plan and open the watch; refuses an existing slug
  round SLUG --value NAME=NUMBER ...  record a round; sources without a value are unknown
  next SLUG                           when the next round is due: a time, "now" if overdue, or null when done
  status SLUG                         plan, rounds, and next
  close SLUG                          check done_when against the rounds and close the watch
  list                                open watches
"""

import argparse
from datetime import datetime, timedelta
import json
import math
import os
from pathlib import Path
import re
import sys

COLOURS = ["green", "yellow", "red"]
CIRCLES = ["me", "team", "org", "external"]  # as in comms.py
DONE_WHEN = ["all-green", "no-red", "last-green"]
OFFSET = re.compile(r"^\+(\d+)([mhd])$")
UNITS = {"m": "minutes", "h": "hours", "d": "days"}


class Refused(Exception):
    """Input that would make the record wrong; nothing was written."""


def default_dir() -> Path:
    base = os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state"
    return Path(base) / "jsmd" / "watch"


def offset(text: str) -> timedelta:
    match = OFFSET.fullmatch(text)
    if not match:
        raise Refused(f"round offset {text!r} must look like +15m, +1h, or +1d")
    return timedelta(**{UNITS[match.group(2)]: int(match.group(1))})


def is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def check_rollback_to(to) -> list[str]:
    if not isinstance(to, dict) or not all(isinstance(to.get(k), str) and to[k].strip() for k in ("audience", "place")):
        return ["rollback_to: needs audience and place, as text; leave it out when the user decides"]
    errors = [f"rollback_to/{key}: unknown field" for key in to if key not in ("audience", "place", "circle")]
    if "circle" in to and to["circle"] not in CIRCLES:
        errors.append(f"rollback_to/circle: one of {', '.join(CIRCLES)}")
    return errors


def check_plan(plan: dict) -> list[str]:
    errors = []
    for key in ("change", "rollback"):
        if not isinstance(plan.get(key), str) or not plan.get(key):
            errors.append(f"{key}: required text")
    if "rollback_to" in plan:
        errors += check_rollback_to(plan["rollback_to"])
    sources = plan.get("sources")
    if not isinstance(sources, list) or not sources:
        errors.append("sources: at least one")
        sources = []
    names = []
    for index, source in enumerate(sources):
        if not isinstance(source, dict) or not source.get("name"):
            errors.append(f"sources/{index}: needs a name")
            continue
        names.append(source["name"])
        if source.get("kind") not in ("mcp", "command", "paste"):
            errors.append(f"sources/{index}: kind must be mcp, command, or paste")
        for key in ("how", "metric"):
            if not source.get(key):
                errors.append(f"sources/{index}: needs {key}")
    if len(set(names)) != len(names):
        errors.append("sources: names must be unique")
    for key in ("thresholds", "baseline"):  # each round reads them as objects
        if not isinstance(plan.get(key, {}), dict):
            errors.append(f"{key}: an object keyed by source name; leave it out when there is none")
    for name, rule in (plan.get("thresholds") if isinstance(plan.get("thresholds"), dict) else {}).items():
        if name not in names:
            errors.append(f"thresholds/{name}: no such source")
        elif not isinstance(rule, dict):
            errors.append(f"thresholds/{name}: numbers as green_below+red_above or green_above+red_below")
        elif set(rule) == {"green_below", "red_above"} and all(map(is_number, rule.values())):
            if rule["green_below"] > rule["red_above"]:
                errors.append(f"thresholds/{name}: green_below must not exceed red_above")
        elif set(rule) == {"green_above", "red_below"} and all(map(is_number, rule.values())):
            if rule["green_above"] < rule["red_below"]:
                errors.append(f"thresholds/{name}: green_above must not be under red_below")
        else:
            errors.append(f"thresholds/{name}: numbers as green_below+red_above or green_above+red_below")
    for name, value in (plan.get("baseline") if isinstance(plan.get("baseline"), dict) else {}).items():
        if name not in names or not is_number(value):
            errors.append(f"baseline/{name}: a number for a known source")
    rounds = plan.get("rounds")
    if not isinstance(rounds, list) or not rounds:
        errors.append("rounds: at least one offset")
    else:
        try:
            spans = [offset(r) for r in rounds]
            if spans != sorted(spans):
                errors.append("rounds: offsets must be in increasing order")
        except Refused as error:
            errors.append(f"rounds: {error}")
    if plan.get("done_when") not in DONE_WHEN:
        errors.append(f"done_when: one of {', '.join(DONE_WHEN)}")
    return errors


def colour(value, rule: dict | None) -> str:
    if value is None or not rule:
        return "unknown"
    if "green_below" in rule:
        return "green" if value < rule["green_below"] else "red" if value > rule["red_above"] else "yellow"
    return "green" if value > rule["green_above"] else "red" if value < rule["red_below"] else "yellow"


def overall(colours: list[str]) -> str:
    return max(("yellow" if c == "unknown" else c for c in colours), key=COLOURS.index)


class Watch:
    def __init__(self, root: Path, slug: str):
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", slug):
            raise Refused(f"slug {slug!r} must be lowercase letters, digits, and hyphens")
        self.slug, self.dir = slug, root / slug

    def plan(self) -> dict:
        path = self.dir / "plan.json"
        if not path.is_file():
            raise Refused(f"no watch {self.slug!r} (start it first)")
        return json.loads(path.read_text(encoding="utf-8"))

    def rounds(self) -> list[dict]:
        path = self.dir / "rounds.jsonl"
        if not path.exists():
            return []
        return [json.loads(line) for line in path.read_text(encoding="utf-8").split("\n") if line.strip()]

    def closed(self) -> dict | None:
        path = self.dir / "closed.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None

    def next_due(self, now: datetime):
        plan, rounds = self.plan(), self.rounds()
        if self.closed():
            return None
        filled = filled_slots(plan, rounds)
        if filled >= len(plan["rounds"]):
            return None
        due = started_at(plan) + offset(plan["rounds"][filled])
        return "now" if due <= now else due.isoformat(timespec="minutes")


def started_at(plan: dict) -> datetime:
    """The start floored to the minute, the precision `next` prints due times with."""
    return datetime.fromisoformat(plan["started"]).replace(second=0, microsecond=0)


def filled_slots(plan: dict, rounds: list[dict]) -> int:
    """How many planned rounds are done. Each recorded round fills the next planned round already due at its
    time; a round taken before that is an extra re-read and fills none. A late round fills one, never several."""
    started = started_at(plan)
    filled = 0
    for line in rounds:
        if filled < len(plan["rounds"]) and datetime.fromisoformat(line["ts"]) >= started + offset(plan["rounds"][filled]):
            filled += 1
    return filled


def start(watch: Watch, plan_file: Path, now: datetime) -> dict:
    if (watch.dir / "plan.json").exists():
        raise Refused(f"watch {watch.slug!r} already exists; use status, or pick another slug")
    try:
        plan = json.loads(plan_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise Refused(f"cannot read plan {plan_file}: {error}") from None
    errors = check_plan(plan) if isinstance(plan, dict) else ["plan must be a JSON object"]
    if errors:
        raise Refused("invalid plan: " + "; ".join(errors))
    plan["started"] = now.replace(second=0, microsecond=0).isoformat(timespec="seconds")
    watch.dir.mkdir(parents=True)
    (watch.dir / "plan.json").write_text(json.dumps(plan, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return {"slug": watch.slug, "started": plan["started"], "next": watch.next_due(now)}


def record(watch: Watch, values: list[str], now: datetime) -> dict:
    plan = watch.plan()
    if watch.closed():
        raise Refused(f"watch {watch.slug!r} is closed")
    names = [s["name"] for s in plan["sources"]]
    given = {}
    for item in values:
        name, _, number = item.partition("=")
        if name not in names:
            raise Refused(f"unknown source {name!r} (plan has: {', '.join(names)})")
        try:
            given[name] = float(number)
        except ValueError:
            given[name] = None
        if given[name] is None or not math.isfinite(given[name]):
            raise Refused(f"value for {name} must be a finite number, got {number!r}")
    sources = {}
    for name in names:
        value = given.get(name)
        entry = {"value": value, "colour": colour(value, plan.get("thresholds", {}).get(name))}
        base = plan.get("baseline", {}).get(name)
        if value is not None and base is not None:
            entry["delta"] = round(value - base, 6)
        sources[name] = entry
    line = {"ts": now.isoformat(timespec="seconds"), "overall": overall([s["colour"] for s in sources.values()]),
            "sources": sources}
    with (watch.dir / "rounds.jsonl").open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(line, ensure_ascii=False) + "\n")
    return {**line, "round": len(watch.rounds()), "next": watch.next_due(now)}


def verdict(plan: dict, rounds: list[dict]) -> tuple[bool, str]:
    planned, filled = len(plan["rounds"]), filled_slots(plan, rounds)
    if filled < planned:
        return False, f"{filled} of {planned} planned rounds done"
    colours = [r["overall"] for r in rounds]
    rule = plan["done_when"]
    if rule == "all-green" and any(c != "green" for c in colours):
        return False, f"all-green: {sum(c != 'green' for c in colours)} round(s) not green"
    if rule == "no-red" and "red" in colours:
        return False, f"no-red: {colours.count('red')} red round(s)"
    if rule == "last-green" and colours[-1] != "green":
        return False, f"last-green: the last round is {colours[-1]}"
    return True, f"{rule} holds over {len(rounds)} rounds"


def main(argv: list[str] | None = None) -> int:
    # UTF-8 in any locale, as config.py prints: a legacy code page stopped a print after the write
    if sys.stdout:  # None when it is closed; stderr keeps the locale's encoding, as in config.py
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(
        description=__doc__.split("\n\n")[0],
        epilog=__doc__.split("\n\n", 1)[1], formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--dir", type=Path, help=f"watch directory (default: {default_dir()})".replace("%", "%%"))
    parser.add_argument("--now", help="ISO 8601 time to act at, instead of the clock (for tests)")
    commands = parser.add_subparsers(dest="command", required=True)
    start_cmd = commands.add_parser("start", help="open a watch from a plan file")
    start_cmd.add_argument("slug")
    start_cmd.add_argument("--plan", type=Path, required=True)
    round_cmd = commands.add_parser("round", help="record one round")
    round_cmd.add_argument("slug")
    round_cmd.add_argument("--value", action="append", default=[], metavar="NAME=NUMBER")
    for name in ("next", "status", "close"):
        commands.add_parser(name, help=f"{name} of a watch").add_argument("slug")
    commands.add_parser("list", help="open watches")
    args = parser.parse_args(argv)

    try:
        now = datetime.fromisoformat(args.now) if args.now else datetime.now().astimezone()
        now = now if now.tzinfo else now.astimezone()
        try:
            root = (args.dir or default_dir()).expanduser()
        except (RuntimeError, UnicodeError):  # `~user` with no such user; UnicodeError: a name no user can have
            name = "--dir" if args.dir else "XDG_STATE_HOME"
            raise Refused(f"{name}: no home folder for {str(args.dir or default_dir())!r}") from None
        if args.command == "list":
            slugs = sorted(path.parent.name for path in root.glob("*/plan.json"))
            result = [s for s in slugs if not (root / s / "closed.json").exists()]
        else:
            watch = Watch(root, args.slug)
            if args.command == "start":
                result = start(watch, args.plan, now)
            elif args.command == "round":
                result = record(watch, args.value, now)
            elif args.command == "next":
                watch.plan()
                result = {"slug": watch.slug, "next": watch.next_due(now)}
            elif args.command == "status":
                result = {"slug": watch.slug, "plan": watch.plan(), "rounds": watch.rounds(),
                          "closed": watch.closed(), "next": watch.next_due(now)}
            else:
                plan, rounds = watch.plan(), watch.rounds()
                if watch.closed():
                    raise Refused(f"watch {watch.slug!r} is already closed")
                met, reason = verdict(plan, rounds)
                result = {"slug": watch.slug, "done_when": plan["done_when"], "met": met, "reason": reason,
                          "rounds": len(rounds), "colours": [r["overall"] for r in rounds],
                          "closed": now.isoformat(timespec="seconds")}
                (watch.dir / "closed.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    except Refused as error:
        print(f"refused: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, separators=(",", ":"), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
