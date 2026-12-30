#!/usr/bin/env python3
__doc__ = """Deterministic checks for messages sent in the user's name: circles, review sampling, the decision log, and a
PreToolUse hook that guards the tools that send or draft messages.

Circles, from most closed to most open: me, team, org, external. A fact may go to a place whose circle is the same
as the fact's or more closed. Places are classified in comms.places of the settings, first matching glob wins.

Commands (all print JSON except guard, which prints hook output or nothing):
  circle PLACE                      the circle of PLACE, or null when no rule in comms.places matches; several
                                    recipients in PLACE (split on , ; and line breaks outside quotes and <>)
                                    give the most open circle, null when any is unclassified, and `parts`
  check --dest PLACE [--dest-circle CIRCLE] [--fact CIRCLE ...]
                                    whether facts of these circles may go to PLACE (repeat --fact); with no
                                    --fact, nothing to check; --dest-circle gives the recipients no rule in
                                    comms.places classifies a circle for this message only (the saved ones keep
                                    theirs, the most open wins)
  sample                            whether this message falls in the 1-in-N review sample (comms.review_every)
  log --audience A --place P ...    append the outcome of one message to the decision log (never its text)
  wrong --audience A --place P --reviewer V
                                    append a line, to comms-wrong.jsonl beside the log and never to the log
                                    itself, saying a message already logged was found wrong afterwards; V is
                                    the step 8 verdict it had (`skipped` when no reviewer ran); no text
  stats [--since YYYY-MM-DD]        decisions, reasons, reviewer misses, and messages found wrong, per audience,
                                    from the log and the file of `wrong` lines, for `comms retro`; approvals
                                    under a conduct rule are counted apart (`approved_by_conduct_rule`) and left
                                    out of `approved_unchanged`
  approved --tool TOOL              note that the user approved the message in this call's arguments (JSON on
                                    stdin, the same ones the tool will get), for the guard
  guard                             read a PreToolUse hook event on stdin and deny, ask, or stay silent

The log is comms.log from the settings, else ${XDG_STATE_HOME:-~/.local/state}/jsmd/comms.jsonl. The `wrong`
lines go to a file of their own: the log's path with `-wrong` before the suffix (comms-wrong.jsonl), so a reader
of the log older than this version never meets a line it does not know. `stats` also counts a `kind: wrong` line
found in the log itself, where 0.6.0 wrote them.

With comms.guard.approved_within (minutes) set, the guard also asks about a draft or send that no `approved`
call noted within that time: a message written outside the comms mode, or changed after the user approved it.
A note is a time and a digest of the whole call, never its text or who it goes to. Notes are in
comms-approved.jsonl beside the log (in the default folder when comms.log is relative), readable by the user
only; each new note drops the ones older than a day, and one older than the window is never honoured.
"""

import argparse
from collections import Counter
from datetime import date, datetime, timedelta
from fnmatch import fnmatchcase
import contextlib
import errno
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import random
import re
import stat
import sys
import time

CIRCLES = ["me", "team", "org", "external"]
VERDICTS = ["skipped", "approved", "approved-with-notes", "blocked"]
DECISIONS = ["approved", "edited", "refused"]
OUTPUTS = ["draft", "sent", "none"]
RULE_REASON = "conduct rule"  # the --reason of an approval made under a conduct rule (comms.md step 9)
NOTES_TAIL = 65536  # bytes of the approvals file the guard reads: a day of notes is far smaller
NOTES_KEPT = timedelta(days=1)
NOTES_AHEAD = timedelta(minutes=5)  # how far ahead a note written while `approved` waited for the lock can be
LOCK_UNSUPPORTED = {errno.ENOSYS, errno.EOPNOTSUPP, errno.EINVAL}  # flock is missing here, not failing now
LOCK_WAIT = 5  # seconds `approved` waits for another holder of the notes' lock before it refuses
LONGEST_WINDOW = 1440  # minutes; a larger approved_within is read as this
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
NUMBER = re.compile(r"\d(?:[ .-]?\d){10,}")


class Refused(Exception):
    """Input that would make the answer or the record wrong."""


def load_config_module():
    spec = importlib.util.spec_from_file_location("jsmd_config", Path(__file__).with_name("config.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def comms_settings(config_file: Path | None) -> dict:
    config = load_config_module()
    try:
        path = config.settings_path(config_file)
    except config.Refused as error:
        raise Refused(str(error)) from None
    data, errors = config.load(path)
    if errors:
        raise Refused(f"settings at {path} are invalid; run config.py check")
    return (data or {}).get("comms", {})


def split_places(entry: str) -> list[str]:
    """The recipients in one string: split on `,`, `;`, and line breaks, except inside double quotes or `<…>`,
    so `"Silva, Ana" <ana@example.test>` stays one recipient."""
    parts, current, quoted, angled, escaped = [], "", False, False, False
    for char in entry:
        if escaped:
            escaped = False
        elif char == "\\" and quoted:
            escaped = True
        elif char == '"' and not angled:
            quoted = not quoted
        elif char == "<" and not quoted:
            angled = True
        elif char == ">" and not quoted:
            angled = False
        if char in ",;\r\n" and not quoted and not angled:
            parts.append(current)
            current = ""
        else:
            current += char
    parts.append(current)
    return [part.strip() for part in parts if part.strip()]


def one_circle(place: str, settings: dict) -> dict:
    """The first rule matching the recipient: for `Name <address>`, the address alone, since the display name is
    free text that a channel glob such as `D*` could match."""
    addresses = re.findall(r"<([^<>]+)>", place)  # the last one: a quoted name may hold `<…>`, a comment may follow
    candidate = addresses[-1].strip() if addresses else place
    for rule in settings.get("places", []):
        if fnmatchcase(candidate, rule["match"]):
            return {"place": place, "circle": rule["circle"], "match": rule["match"]}
    return {"place": place, "circle": None, "match": None}


def circle_of(place: str, settings: dict) -> dict:
    """One recipient's circle; for several in one string, the most open one, and null when any is unclassified,
    with each recipient's own result under `parts`."""
    parts = split_places(place)
    if len(parts) <= 1:
        return one_circle(parts[0] if parts else place, settings)
    found = [one_circle(part, settings) for part in parts]
    circles = [entry["circle"] for entry in found]
    circle = None if None in circles else max(circles, key=CIRCLES.index)
    return {"place": place, "circle": circle, "match": None, "parts": found}


def with_one_off_circle(dest: dict, circle: str) -> dict:
    """The place's circle when the user gave one for this message only: each unclassified recipient takes it, a
    saved rule keeps its own, and the most open wins, as in circle_of. Marked `one_off`, since no rule backs it."""
    parts = [dict(part, circle=part["circle"] or circle) for part in dest.get("parts", [])]
    circles = [part["circle"] for part in parts] or [circle]
    result = dict(dest, circle=max(circles, key=CIRCLES.index), one_off=True)
    if parts:
        result["parts"] = parts
    return result


def log_path(settings: dict, override: Path | None) -> Path:
    path, name = (override, "--log") if override else (settings.get("log"), "comms.log")
    if path:
        return load_config_module().home_path(path, name, Refused)
    base = os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state"
    return Path(base) / "jsmd" / "comms.jsonl"


def record_problem(record, wrong: bool) -> str | None:
    """Why `stats` cannot count a log line, or None. A `wrong` line carries no decision."""
    if not isinstance(record, dict):
        return "not an object"
    keys = ["ts", "audience", "reviewer"]
    if not (wrong or record.get("kind") == "wrong"):
        keys.append("decision")
    for key in keys:
        if not isinstance(record.get(key), str):
            return f"no text in {key!r}"
    if not isinstance(record.get("reason", ""), str):
        return "'reason' is not text"
    try:
        datetime.fromisoformat(record["ts"])
    except ValueError:
        return "'ts' is not an ISO 8601 time"
    return None


def read_log(path: Path, wrong: bool = False) -> list[dict]:
    """The lines of the log, or with `wrong` of the file of `wrong` lines beside it."""
    if not path.exists():
        return []
    records = []
    for number, line in enumerate(path.read_text(encoding="utf-8").split("\n"), 1):
        if line.strip():
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError as error:
                raise Refused(f"{path}:{number}: bad log line ({error})") from None
            if problem := record_problem(records[-1], wrong):
                raise Refused(f"{path}:{number}: bad log line ({problem})")
    return records


def wrong_path(path: Path) -> Path:
    """The file of `wrong` lines beside a log: comms.jsonl -> comms-wrong.jsonl."""
    return path.with_name(f"{path.stem}-wrong{path.suffix}")


def found_wrong(wrongs: list[dict], records: list[dict]) -> dict:
    """Messages found wrong after they went out: how many, how many had a reviewer verdict, and for each audience
    out of how many logged messages."""
    sent = Counter(r["audience"] for r in records)
    return {
        "count": len(wrongs),
        "reviewer_ran": sum(r["reviewer"] != "skipped" for r in wrongs),
        "by_audience": {a: {"count": n, "of": sent[a],
                            "reviewer_ran": sum(r["reviewer"] != "skipped" for r in wrongs if r["audience"] == a)}
                        for a, n in Counter(r["audience"] for r in wrongs).most_common()},
    }


def stats(records: list[dict], since: date | None, side: list[dict] = ()) -> dict:
    """`side` is the file of `wrong` lines; a `wrong` line in `records` (written by 0.6.0) counts the same."""
    if since:
        records = [r for r in records if datetime.fromisoformat(r["ts"]).date() >= since]
        side = [r for r in side if datetime.fromisoformat(r["ts"]).date() >= since]
    wrongs = [*side, *(r for r in records if r.get("kind") == "wrong")]
    records = [r for r in records if r.get("kind") != "wrong"]
    decisions = Counter(r["decision"] for r in records)
    by_rule = sum(r["decision"] == "approved" and r.get("reason") == RULE_REASON for r in records)
    decided = len(records) - by_rule  # messages the user decided; a conduct rule's approval was not theirs
    reasons = {d: Counter(r["reason"] for r in records if r["decision"] == d and r.get("reason"))
               for d in ("edited", "refused")}
    reviewed = [r for r in records if r["reviewer"] != "skipped"]
    missed = [r for r in reviewed if r["reviewer"] != "blocked" and r["decision"] != "approved"]
    return {
        "messages": len(records),
        "decisions": dict(decisions),
        "approved_by_conduct_rule": by_rule,
        "user_decided": decided,
        "approved_unchanged": round((decisions["approved"] - by_rule) / decided, 2) if decided else None,
        "reasons": {d: [{"reason": k, "count": v} for k, v in c.most_common()] for d, c in reasons.items()},
        "reviewed": len(reviewed),
        "reviewer_passed_user_changed": len(missed),
        "by_audience": dict(Counter(r["audience"] for r in records)),
        "found_wrong": found_wrong(wrongs, records),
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


def place_fields(spec: dict) -> list[str]:
    return spec["place"] if isinstance(spec["place"], list) else [spec["place"]]


def destinations(spec: dict, tool_input: dict) -> tuple[list[str], list[str], list[str]]:
    """Where a call sends: the places it names, the destination fields that could not be read, and the `hidden`
    fields it sets."""
    places, unreadable = [], []
    for field in place_fields(spec):
        value = tool_input.get(field)
        for entry in value if isinstance(value, list) else [] if value is None else [value]:
            if isinstance(entry, str):
                places.extend(split_places(entry))
            elif field not in unreadable:
                unreadable.append(field)
    hidden = [field for field in spec.get("hidden", []) if tool_input.get(field)]
    return places, unreadable, hidden


def routing_fields(spec: dict) -> set[str]:
    return {*place_fields(spec), *spec.get("hidden", []), spec.get("thread", "")}


def as_javascript(value):
    """The value as it reaches the hook. The harness hands the hook a call it serialised in JavaScript, where every
    number is a double: `10.0` arrives as `10`, and an integer past 2**53 loses digits. `approved` reads the
    session's own JSON, so both sides go through this before the digest."""
    if isinstance(value, dict):
        return {key: as_javascript(item) for key, item in value.items()}
    if isinstance(value, list):
        return [as_javascript(item) for item in value]
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return value
    if isinstance(value, int) and abs(value) <= 2 ** 53:
        return value
    try:
        number = float(value)
    except OverflowError:
        return None  # JSON.stringify writes Infinity as null
    if number != number or number in (float("inf"), float("-inf")):
        return None
    return int(number) if number.is_integer() and abs(number) <= 2 ** 53 else number


def message_key(tool: str, spec: dict, tool_input: dict) -> str:
    """A digest of one call: the tool, who it goes to, field by field (hidden recipients too), its thread, and every
    other argument as it is, text, numbers, and switches alike, lists in their order. The same call gives the same key
    whatever the order of its fields, the order or spelling (list or `a, b`) of the recipients in a field, or
    the space and line breaks at the end of a top-level string; any other difference gives another key.
    Recipients are a set: a duplicate, `;` for `,`, or two addresses in one list item give the key of the same
    recipients written out, as the guard classifies them the same way. Built with one `json.dumps`, so a huge
    call costs what it cost before, and escaped to ASCII, so no character can fail to encode."""
    def recipients(value):
        entries = value if isinstance(value, list) else [] if value is None else [value]
        if not all(isinstance(entry, str) for entry in entries):
            return value  # not a list of addresses: kept as it is, so any change to it is another message
        return sorted({place for entry in entries for place in split_places(entry)})
    tool_input = as_javascript(tool_input)
    routing = routing_fields(spec)
    to = {field: found for field in place_fields(spec) if (found := recipients(tool_input.get(field)))}
    hidden = {field: recipients(tool_input[field]) for field in spec.get("hidden", []) if tool_input.get(field)}
    route = {name: tool_input[name] for name in routing - set(place_fields(spec)) - set(hidden)
             if tool_input.get(name)}
    rest = {name: value.rstrip(" \t\r\n") if isinstance(value, str) else value for name, value in tool_input.items()
            if name not in routing and value is not None and value != ""}
    whole = json.dumps({"tool": tool, "to": to, "hidden": hidden, "route": route, "rest": rest}, ensure_ascii=True,
                       sort_keys=True, default=str)
    return hashlib.sha256(whole.encode("ascii")).hexdigest()


def approvals_path(settings: dict) -> Path:
    """comms-approved.jsonl beside the log. A relative comms.log would put it wherever the command happens to
    run, and the guard, run from another folder, would read another file: then it goes to the default folder."""
    path = log_path(settings, None)
    if not path.is_absolute():
        path = log_path({}, None)
    return path.with_name("comms-approved.jsonl")


def window_of(settings: dict) -> int | None:
    """guard.approved_within in minutes, capped at a day; None when it is not set."""
    minutes = settings.get("guard", {}).get("approved_within")
    return min(minutes, LONGEST_WINDOW) if minutes else None


SAFE_OPEN = getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_CLOEXEC", 0)


def owned_file(fd: int) -> bool:
    """A regular file of this user that no one else can write to. A pipe, a device, a link, or a file someone
    else could have written holds no note the guard may trust."""
    info = os.fstat(fd)
    if not stat.S_ISREG(info.st_mode):
        return False
    if hasattr(os, "getuid") and (info.st_uid != os.getuid() or info.st_mode & 0o022):
        return False
    return True


def read_notes(path: Path) -> list[tuple[datetime, str]]:
    """The notes at the end of the approvals file. Only the last NOTES_TAIL bytes are read, and a line that
    cannot be read (cut, not JSON, not UTF-8, absurdly nested) counts for nothing: a damaged or huge file can
    only make the guard ask, never fail or run long. A file that is a link, a pipe, a device, or one the user
    does not own alone holds no notes: it is never followed, waited on, or read. Links in the folders above it
    are followed, as for any other path."""
    try:
        fd = os.open(path, os.O_RDONLY | SAFE_OPEN)
    except OSError:
        return []
    try:
        if not owned_file(fd):
            return []
        size = os.lseek(fd, 0, os.SEEK_END)
        os.lseek(fd, max(size - NOTES_TAIL, 0), os.SEEK_SET)
        chunks, left = [], NOTES_TAIL
        while left > 0:
            chunk = os.read(fd, left)
            if not chunk:
                break
            chunks.append(chunk)
            left -= len(chunk)
        tail = b"".join(chunks).decode("utf-8", errors="replace")
    except OSError:
        return []
    finally:
        os.close(fd)
    notes = []
    for line in tail.split("\n"):
        try:
            record = json.loads(line)
            stamp = datetime.fromisoformat(record["ts"])
            notes.append((stamp if stamp.tzinfo else stamp.astimezone(), str(record["key"])))
        except Exception:  # noqa: BLE001 - any unreadable line is skipped, RecursionError included
            continue
    return notes


def is_approved(settings: dict, key: str, minutes: int, now: datetime) -> bool:
    window = timedelta(minutes=minutes)
    return any(noted == key and timedelta(0) <= now - stamp <= window
               for stamp, noted in read_notes(approvals_path(settings)))


def note_approval(settings: dict, key: str, now: datetime) -> Path:
    """Append the note and drop the ones older than a day, in one replace of a file only the user can read."""
    path = approvals_path(settings)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        lock_fd = os.open(path.with_name(path.name + ".lock"), os.O_WRONLY | os.O_CREAT | SAFE_OPEN, 0o600)
        if not stat.S_ISREG(os.fstat(lock_fd).st_mode):  # its content is never read: a regular file is enough
            os.close(lock_fd)
            raise OSError(f"{path.name}.lock is not a regular file")
        with os.fdopen(lock_fd, "w") as lock:
            with contextlib.suppress(ImportError):
                import fcntl
                for _ in range(round(LOCK_WAIT / 0.1)):  # then refuse: never wait for ever on another holder
                    try:
                        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                        break
                    except BlockingIOError:
                        time.sleep(0.1)
                    except OSError as error:
                        if error.errno not in LOCK_UNSUPPORTED:
                            raise
                        break  # this filesystem has no flock: write unlocked, as without fcntl
                else:
                    raise OSError(f"{path.name}.lock is held by another process")
            # a note a little ahead of `now` was written by another `approved` while this one waited: the guard
            # ignores it until its time; one further ahead came from a clock that jumped, and goes
            kept = [(stamp, noted) for stamp, noted in read_notes(path) if -NOTES_AHEAD <= now - stamp <= NOTES_KEPT]
            kept.append((now.replace(microsecond=0), key))
            draft = path.with_name(f".{path.name}.{os.getpid()}.tmp")
            try:
                with contextlib.suppress(FileNotFoundError):
                    draft.unlink()  # a draft left by a killed run, or a link put there: never written through
                flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
                with open(os.open(draft, flags, 0o600), "w", encoding="utf-8") as out:
                    for stamp, noted in kept:
                        out.write(json.dumps({"ts": stamp.isoformat(), "key": noted}) + "\n")
                os.replace(draft, path)
            finally:
                with contextlib.suppress(OSError):
                    draft.unlink()
    except OSError as error:
        raise Refused(f"cannot note the approval in {path}: {error.strerror or error}") from None
    return path


def approve(settings: dict, tool: str, tool_input, now: datetime) -> dict:
    """Note the call for the guard. Where there is nothing to note, say so with `noted: false` and exit 0, so
    the comms mode can run this before every delivery: the setting is off, or the guard does not check the tool.
    Refuse only a call the guard would check and this cannot stand for."""
    minutes = window_of(settings)
    if minutes is None:
        with contextlib.suppress(OSError):  # the setting was turned off: its notes go with it
            approvals_path(settings).unlink()
        return {"noted": False, "why": "comms.guard.approved_within is not set: the guard asks for no approval"}
    spec = settings.get("guard", {}).get("tools", {}).get(tool)
    if not spec:
        return {"noted": False, "why": f"tool {tool!r} is not under comms.guard.tools: the guard does not check "
                                       "its calls. Use the tool's exact name, as the hook sees it"}
    if not isinstance(tool_input, dict):
        raise Refused("stdin must hold the call's arguments as one JSON object")
    places, unreadable, hidden = destinations(spec, tool_input)
    if unreadable:
        raise Refused(f"expected a string or list of strings in field {unreadable[0]!r}")
    if not places and not hidden:
        raise Refused(f"no destination in field {spec['place']!r}")
    unknown = [place for place in places if circle_of(place, settings)["circle"] is None]
    if unknown:
        raise Refused(f"place {', '.join(map(repr, unknown))} is not classified in comms.places")
    path = note_approval(settings, message_key(tool, spec, tool_input), now)
    return {"noted": True, "places": places, "minutes": minutes, "file": str(path)}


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
    places, unreadable, hidden = destinations(spec, tool_input)
    circles = {p: one_circle(p, settings)["circle"] for p in places}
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
    routing = routing_fields(spec)
    text = "\n".join(strings({k: v for k, v in tool_input.items() if k not in routing}))
    reasons += content_warnings(text, circle, settings.get("internal_terms", []))
    minutes = window_of(settings)
    if minutes and not is_approved(settings, message_key(event.get("tool_name", ""), spec, tool_input), minutes,
                                   now or datetime.now().astimezone()):
        reasons.append(f"no approval is noted for this text to {place} in the last {minutes} minutes: it may not "
                       "have come through the comms mode, or it changed after the user approved it; run /jsmd "
                       f"comms for it, or confirm it by hand (notes read from {approvals_path(settings)})")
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
        }}))
    return 0


def main(argv: list[str] | None = None) -> int:
    # UTF-8 in any locale, as config.py prints: a legacy code page stopped a print after the write, and misread the
    # event the guard reads
    if sys.stdin:  # None when it is closed
        sys.stdin.reconfigure(encoding="utf-8")
    if sys.stdout:  # None when it is closed; stderr keeps the locale's encoding, as in config.py
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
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
    check.add_argument("--dest-circle", choices=CIRCLES,
                       help="circle of the recipients no saved rule classifies, for this message only")
    check.add_argument("--fact", action="append", default=[], choices=CIRCLES,
                       help="circle of one fact's source; repeat per fact; none for a message with no facts")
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
    wrong = commands.add_parser("wrong", help="note that a message already logged was found wrong afterwards")
    wrong.add_argument("--log", type=Path, help="log file (default: comms.log, else the XDG state dir)")
    wrong.add_argument("--audience", required=True)
    wrong.add_argument("--place", required=True)
    wrong.add_argument("--reviewer", required=True, choices=VERDICTS,
                       help="the step 8 verdict the message had; skipped when no reviewer ran")
    stats_cmd = commands.add_parser("stats", help="summarise the log for comms retro")
    stats_cmd.add_argument("--log", type=Path, help="log file (default: comms.log, else the XDG state dir)")
    stats_cmd.add_argument("--since", type=date.fromisoformat)
    approved = commands.add_parser("approved", help="note that the user approved the message of a call")
    approved.add_argument("--tool", required=True, help="the tool's exact name, as under comms.guard.tools")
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
            if dest["circle"] is None and args.dest_circle:
                dest = with_one_off_circle(dest, args.dest_circle)
            if not args.fact:
                result = {"dest": dest, "allowed": True, "too_closed": [], "note": "nothing to check"}
            elif dest["circle"] is None:
                unknown = [part["place"] for part in dest.get("parts", [dest]) if part["circle"] is None]
                raise Refused(f"place {', '.join(map(repr, unknown))} is not classified in comms.places; ask the user "
                              "for its circle")
            else:
                limit = CIRCLES.index(dest["circle"])
                above = sorted({fact for fact in args.fact if CIRCLES.index(fact) < limit}, key=CIRCLES.index)
                result = {"dest": dest, "allowed": not above, "too_closed": above}
        elif args.command == "approved":
            try:
                tool_input = json.loads(sys.stdin.read() or "null")
            except json.JSONDecodeError as error:
                raise Refused(f"stdin is not JSON ({error.msg}); pass the call's arguments as one object") from None
            except UnicodeDecodeError as error:
                raise Refused(f"stdin is not UTF-8 ({error.reason} at byte {error.start}); pass the call's arguments "
                              "as UTF-8") from None
            result = approve(settings, args.tool, tool_input, datetime.now().astimezone())
        elif args.command == "sample":
            every = settings.get("review_every", 5)
            result = {"review": every <= 1 or random.Random(args.seed).randrange(every) == 0, "every": every}
        elif args.command in ("log", "wrong"):
            record = {"ts": datetime.now().astimezone().isoformat(timespec="seconds")}
            if args.command == "wrong":
                record["kind"] = "wrong"
                fields = ("audience", "place", "reviewer")
            else:
                if args.decision != "approved" and not args.reason:
                    raise Refused(f"--reason is required when the decision is {args.decision}")
                fields = ("audience", "place", "circle", "reviewer", "decision", "reason", "output")
            record.update({k: getattr(args, k) for k in fields if getattr(args, k)})
            path = log_path(settings, args.log)
            if args.command == "wrong":
                path = wrong_path(path)  # never the log: an older `stats` reads a decision on every line of it
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
            result = record
        else:
            path = log_path(settings, args.log)
            result = stats(read_log(path), args.since, read_log(wrong_path(path), wrong=True))
    except Refused as error:
        print(f"refused: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, separators=(",", ":"), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
