#!/usr/bin/env python3
"""Deterministic checks for messages sent in the user's name: circles, review sampling, the decision log, and a
PreToolUse hook that guards the tools that send or draft messages.

Circles, from most closed to most open: me, team, org, external. A fact may go to a place whose circle is the same
as the fact's or more closed. Places are classified in comms.places of the settings, first matching glob wins.

Commands (all print JSON except guard, which prints hook output or nothing):
  circle PLACE                      the circle of PLACE, or null when no rule in comms.places matches
  check --dest PLACE --fact CIRCLE  whether facts of these circles may go to PLACE (repeat --fact); with
                                    comms.guard.checked_within set, a check that allows is noted for the guard
  sample                            whether this message falls in the 1-in-N review sample (comms.review_every)
  log --audience A --place P ...    append the outcome of one message to the decision log (never its text)
  stats [--since YYYY-MM-DD]        decisions, reasons, and reviewer misses from the log, for `comms retro`
  guard                             read a PreToolUse hook event on stdin and deny, ask, or stay silent

The log is comms.log from the settings, else ${XDG_STATE_HOME:-~/.local/state}/jsmd/comms.jsonl.

With comms.guard.checked_within (minutes) set, the guard also asks about a draft or send to a place that no
`check` allowed within that time: the text did not come through the comms mode. The checks are noted, place and
time only, in comms-checks.jsonl beside the log. The note is per machine, not per session.
"""

import argparse
from collections import Counter
from datetime import date, datetime, timedelta
from fnmatch import fnmatchcase
import importlib.util
import json
import os
from pathlib import Path
import random
import re
import sys

CIRCLES = ["me", "team", "org", "external"]
VERDICTS = ["skipped", "approved", "approved-with-notes", "blocked"]
DECISIONS = ["approved", "edited", "refused"]
OUTPUTS = ["draft", "sent", "none"]
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
NUMBER = re.compile(r"\d(?:[ .-]?\d){10,}")


class Refused(Exception):
    """Input that would make the answer or the record wrong."""


def comms_settings(config_file: Path | None) -> dict:
    spec = importlib.util.spec_from_file_location("jsmd_config", Path(__file__).with_name("config.py"))
    config = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(config)
    path = (config_file or config.default_path()).expanduser()
    data, errors = config.load(path)
    if errors:
        raise Refused(f"settings at {path} are invalid; run config.py check")
    return (data or {}).get("comms", {})


def circle_of(place: str, settings: dict) -> dict:
    for rule in settings.get("places", []):
        if fnmatchcase(place, rule["match"]):
            return {"place": place, "circle": rule["circle"], "match": rule["match"]}
    return {"place": place, "circle": None, "match": None}


def log_path(settings: dict, override: Path | None) -> Path:
    if override:
        return override.expanduser()
    if settings.get("log"):
        return Path(settings["log"]).expanduser()
    base = os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state"
    return Path(base) / "jsmd" / "comms.jsonl"


def checks_path(settings: dict) -> Path:
    return log_path(settings, None).with_name("comms-checks.jsonl")


def note_check(settings: dict, place: str, now: datetime) -> None:
    """Remember that `check` allowed this place, for the guard. Only with guard.checked_within set."""
    if not settings.get("guard", {}).get("checked_within"):
        return
    path = checks_path(settings)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps({"ts": now.isoformat(timespec="seconds"), "dest": place}, ensure_ascii=False) + "\n")


def same_place(checked: str, place: str) -> bool:
    """A check of a thread (`<channel>/<thread>`) covers a call that names the channel, and the other way round."""
    return checked == place or checked.split("/")[0] == place or place.split("/")[0] == checked


def unchecked(settings: dict, places: list[str], now: datetime) -> list[str]:
    """The places no `check` allowed within guard.checked_within minutes. A line that cannot be read counts for
    nothing, so a damaged file makes the guard ask, never stay silent."""
    window = timedelta(minutes=settings["guard"]["checked_within"])
    recent = []
    path = checks_path(settings)
    for line in path.read_text(encoding="utf-8").split("\n") if path.exists() else []:
        try:
            record = json.loads(line)
            stamp = datetime.fromisoformat(record["ts"])
            if timedelta(0) <= now - (stamp if stamp.tzinfo else stamp.astimezone()) <= window:
                recent.append(str(record["dest"]))
        except (ValueError, KeyError, TypeError):
            continue
    return [place for place in places if not any(same_place(checked, place) for checked in recent)]


def read_log(path: Path) -> list[dict]:
    if not path.exists():
        return []
    records = []
    for number, line in enumerate(path.read_text(encoding="utf-8").split("\n"), 1):
        if line.strip():
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError as error:
                raise Refused(f"{path}:{number}: bad log line ({error})") from None
    return records


def stats(records: list[dict], since: date | None) -> dict:
    if since:
        records = [r for r in records if datetime.fromisoformat(r["ts"]).date() >= since]
    decisions = Counter(r["decision"] for r in records)
    reasons = {d: Counter(r["reason"] for r in records if r["decision"] == d and r.get("reason"))
               for d in ("edited", "refused")}
    reviewed = [r for r in records if r["reviewer"] != "skipped"]
    missed = [r for r in reviewed if r["reviewer"] != "blocked" and r["decision"] != "approved"]
    return {
        "messages": len(records),
        "decisions": dict(decisions),
        "approved_unchanged": round(decisions["approved"] / len(records), 2) if records else None,
        "reasons": {d: [{"reason": k, "count": v} for k, v in c.most_common()] for d, c in reasons.items()},
        "reviewed": len(reviewed),
        "reviewer_passed_user_changed": len(missed),
        "by_audience": dict(Counter(r["audience"] for r in records)),
    }


def luhn(digits: str) -> bool:
    total = 0
    for index, char in enumerate(reversed(digits)):
        value = int(char) * (2 if index % 2 else 1)
        total += value - 9 if value > 9 else value
    return total % 10 == 0


def strings(value):
    """Every string inside value, at any depth."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from strings(item)


def content_warnings(text: str, circle: str, terms: list[str]) -> list[str]:
    """Name what looks sensitive without quoting it."""
    warnings = []
    if EMAIL.search(text):
        warnings.append("the text has an e-mail address")
    for match in NUMBER.finditer(text):
        digits = re.sub(r"\D", "", match.group())
        if 13 <= len(digits) <= 19 and luhn(digits):
            warnings.append("the text has a number that passes the card checksum")
            break
    else:
        if NUMBER.search(text):
            warnings.append("the text has a long number (11+ digits): a document or account id?")
    if circle == "external":
        for term in terms:
            if re.search(rf"(?<!\w){re.escape(term)}(?!\w)", text, re.IGNORECASE):
                warnings.append(f"internal term {term!r} going to an external place")
    return warnings


def guard(event: dict, settings: dict, now: datetime | None = None) -> tuple[str, str] | None:
    """Return (decision, reason) for a guarded tool, or None to leave the call to the normal permission flow."""
    tools = settings.get("guard", {}).get("tools", {})
    if not tools:
        return "ask", ("the hook is installed but comms.guard.tools lists no tool (settings missing or empty); "
                       "check this call by hand")
    spec = tools.get(event.get("tool_name", ""))
    if not spec:
        return None
    tool_input = event.get("tool_input") or {}
    fields = spec["place"] if isinstance(spec["place"], list) else [spec["place"]]
    places, unreadable = [], []
    for field in fields:
        value = tool_input.get(field)
        for entry in value if isinstance(value, list) else [] if value is None else [value]:
            if isinstance(entry, str):
                places.extend(place for part in re.split(r"[,;\r\n]", entry) if (place := part.strip()))
            elif field not in unreadable:
                unreadable.append(field)
    hidden = [field for field in spec.get("hidden", []) if tool_input.get(field)]
    circles = {p: circle_of(p, settings)["circle"] for p in places}
    unknown = [p for p, c in circles.items() if c is None]
    if unknown:  # a deny outranks every ask below
        return "deny", (f"place {', '.join(map(repr, unknown))} is not classified in comms.places; classify it "
                        f"first (/jsmd comms asks for the circle and saves it), then retry")
    reasons = [f"expected a string or list of strings in field {field!r}; check where this goes"
               for field in unreadable]
    reasons += [f"field {field!r} sends to recipients this call does not list; check who receives it"
                for field in hidden]
    if not places and not hidden:
        return "ask", "; ".join(reasons) or f"no destination in field {spec['place']!r}; check where this goes"
    # Recipients the call does not list may be anyone: judge the content as if they were external.
    circle = "external" if hidden else max(circles.values(), key=CIRCLES.index)
    place = ", ".join(places) or "recipients the call does not list"
    if spec["kind"] == "send":
        reasons.append(f"this sends now, in the user's name, to {place} ({circle})")
    elif circle == "external" and spec.get("thread") and not tool_input.get(spec["thread"]):
        reasons.append(f"draft at the root of external place {place}, not in a thread")
    minutes = settings.get("guard", {}).get("checked_within")
    if minutes:
        missed = unchecked(settings, places, now or datetime.now().astimezone())
        if missed or hidden:
            where = ", ".join(missed) or "recipients the call does not list"
            reasons.append(f"no `comms.py check` allowed {where} in the last {minutes} minutes, so this text did not "
                           "come through the comms mode (card, circles, self-check, review): run /jsmd comms for it, "
                           "or confirm it by hand")
    routing = {*fields, *spec.get("hidden", []), spec.get("thread", "")}
    text = "\n".join(strings({k: v for k, v in tool_input.items() if k not in routing}))
    reasons += content_warnings(text, circle, settings.get("internal_terms", []))
    return ("ask", "; ".join(reasons)) if reasons else None


def command_guard(config_file: Path | None) -> int:
    try:
        event = json.loads(sys.stdin.read() or "{}")
        settings = comms_settings(config_file)
        result = guard(event, settings)
    except Exception as error:  # a guard that fails must not let the call through silently
        result = ("ask", f"guard error ({error.__class__.__name__}: {error}); check the message by hand")
    if result:
        decision, reason = result
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse", "permissionDecision": decision,
            "permissionDecisionReason": f"jsmd comms guard: {reason}",
        }}, ensure_ascii=False))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__.split("\n\n")[0],
        epilog=__doc__.split("\n\n", 1)[1], formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--config", type=Path, help="settings file (default: config.py's path)")
    commands = parser.add_subparsers(dest="command", required=True)
    circle = commands.add_parser("circle", help="the circle of a place")
    circle.add_argument("place")
    check = commands.add_parser("check", help="may facts of these circles go to a place?")
    check.add_argument("--dest", required=True, help="the place the message goes to")
    check.add_argument("--fact", action="append", required=True, choices=CIRCLES,
                       help="circle of one fact's source; repeat per fact")
    sample = commands.add_parser("sample", help="is this message in the review sample?")
    sample.add_argument("--seed", type=int, help="fixed seed, for tests")
    log = commands.add_parser("log", help="append one message's outcome to the log")
    log.add_argument("--log", type=Path, help="log file (default: comms.log, else the XDG state dir)")
    log.add_argument("--audience", required=True)
    log.add_argument("--place", required=True)
    log.add_argument("--circle", required=True, choices=CIRCLES)
    log.add_argument("--reviewer", required=True, choices=VERDICTS)
    log.add_argument("--decision", required=True, choices=DECISIONS)
    log.add_argument("--reason", help="required when the decision is edited or refused")
    log.add_argument("--output", required=True, choices=OUTPUTS)
    stat = commands.add_parser("stats", help="summarise the log for comms retro")
    stat.add_argument("--log", type=Path, help="log file (default: comms.log, else the XDG state dir)")
    stat.add_argument("--since", type=date.fromisoformat)
    commands.add_parser("guard", help="PreToolUse hook: read the event on stdin")
    args = parser.parse_args(argv)

    if args.command == "guard":
        return command_guard(args.config)
    try:
        settings = comms_settings(args.config)
        if args.command == "circle":
            result = circle_of(args.place, settings)
        elif args.command == "check":
            dest = circle_of(args.dest, settings)
            if dest["circle"] is None:
                raise Refused(f"place {args.dest!r} is not classified in comms.places; ask the user for its circle")
            limit = CIRCLES.index(dest["circle"])
            above = sorted({fact for fact in args.fact if CIRCLES.index(fact) < limit}, key=CIRCLES.index)
            result = {"dest": dest, "allowed": not above, "too_closed": above}
            if not above:
                note_check(settings, args.dest, datetime.now().astimezone())
        elif args.command == "sample":
            every = settings.get("review_every", 5)
            result = {"review": every <= 1 or random.Random(args.seed).randrange(every) == 0, "every": every}
        elif args.command == "log":
            if args.decision != "approved" and not args.reason:
                raise Refused(f"--reason is required when the decision is {args.decision}")
            record = {"ts": datetime.now().astimezone().isoformat(timespec="seconds")}
            record.update({k: getattr(args, k) for k in
                           ("audience", "place", "circle", "reviewer", "decision", "reason", "output")
                           if getattr(args, k)})
            path = log_path(settings, args.log)
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
            result = record
        else:
            result = stats(read_log(log_path(settings, args.log)), args.since)
    except Refused as error:
        print(f"refused: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
