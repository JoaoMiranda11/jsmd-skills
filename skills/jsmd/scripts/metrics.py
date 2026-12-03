#!/usr/bin/env python3
"""Measure where time and tokens went, from what actually ran: Claude Code session transcripts. Nothing is marked
by hand and nothing is stored; every run reads the transcripts again.

Active time: consecutive messages of one session (the user's, the agent's, and its subagents') no more than
metrics.idle_minutes apart (default 10) form an active period; longer gaps are idle and do not count.
  clock      the union of every session's periods: wall-clock time, parallel sessions counted once
  agent      every session's periods summed: above the clock when sessions ran in parallel
  per item   each session's periods summed into its item: agent time, parallel sessions each counted

A session's item is the first metrics.id_pattern match (default [A-Z][A-Z0-9]*-\\d+, case-insensitive) in its git
branch, else in what the user typed to open the session: the arguments of up to five opening slash commands that
start a skill (`/skill start ABC-12`), then the first plain message; otherwise it is unassigned and grouped by
project. Clock groups are the item's `from` in the routine's todo.md, else `unknown` for an item, else
`project:<dir name>`.

Commands (all print JSON):
  day [YYYY-MM-DD]       one day (default today)
  range FROM TO          FROM to TO inclusive, with the clock per day
  item ID                every session of one item, all time

Settings (`metrics` in config.json): idle_minutes, id_pattern, projects (path prefixes a session's cwd must start
with; absent: all), prices (per model, USD per million tokens: input, output, cache_read, cache_write; absent: tokens
only), transcripts (default ~/.claude/projects). Rework comes from the routine's events.jsonl: items started again
after `done`, and sessions on an item after its `done`.
"""

import argparse
import contextlib
from collections import defaultdict
from datetime import date, datetime, time, timedelta
import importlib.util
import json
from pathlib import Path
import re
import sys

DEFAULT_PATTERN = r"[A-Z][A-Z0-9]*-\d+"
TOKEN_KEYS = {"input_tokens": "input", "output_tokens": "output",
              "cache_read_input_tokens": "cache_read", "cache_creation_input_tokens": "cache_write"}


class Refused(Exception):
    """Input this script cannot measure; nothing was read."""


def load_sibling(name: str):
    spec = importlib.util.spec_from_file_location(f"jsmd_{name}", Path(__file__).with_name(f"{name}.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def settings(config_file: Path | None) -> dict:
    config = load_sibling("config")
    path = (config_file or config.default_path()).expanduser()
    data, errors = config.load(path)
    if errors:
        raise Refused(f"settings at {path} are invalid; run config.py check")
    return data or {}


def first_text(message: dict) -> str:
    content = message.get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        for block in content:
            if isinstance(block, dict) and block.get("type") == "text":
                return block.get("text", "")
    return ""


OPENING_COMMANDS = 5  # skill commands read before the first plain message; more than that is not an opening


def command_args(text: str) -> str | None:
    """The arguments of a slash command, which arrives wrapped in tags; None for any other message. Only a
    message that opens with the tags is a command: one that quotes them further in is typed text. Found by
    position, never by a pattern that could backtrack over a long message."""
    head = text.lstrip()
    if not head.startswith(("<command-name>", "<command-message>")):
        return None
    start = head.find("<command-args>")
    if start < 0:
        return ""
    end = head.find("</command-args>", start)
    return head[start + len("<command-args>"):end if end >= 0 else len(head)].strip()


class Session:
    def __init__(self, sid: str):
        self.id, self.cwd, self.branches = sid, None, []
        self.said: list[str] = []  # what the user typed to open the session; see first_message
        self.opened = False  # True once a plain typed message was read: nothing after it is the opening
        self.command: str | None = None  # a slash command's arguments, until the next entry says what it was
        self.stamps: list[datetime] = []  # inside the window asked for
        self.all_stamps: list[datetime] = []  # every stamp, so a period that crosses the window edge is not lost
        self.window: tuple[datetime | None, datetime | None] = (None, None)
        self.usage: dict[str, dict] = {}  # message id -> {"model", tokens}

    def read(self, path: Path, main: bool, start: datetime | None, end: datetime | None):
        self.window = (start, end)
        with path.open(encoding="utf-8", errors="replace") as handle:
            for line in handle:
                try:
                    entry = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if (main and entry.get("type") == "system" and entry.get("subtype") == "local_command"
                        and str(entry.get("content", "")).lstrip().startswith("<local-command-")):
                    self.command = None  # the harness answered that command itself, in an entry of its own
                if entry.get("type") not in ("user", "assistant") or not entry.get("timestamp"):
                    continue
                stamp = datetime.fromisoformat(entry["timestamp"].replace("Z", "+00:00")).astimezone()
                if main:
                    self.cwd = self.cwd or entry.get("cwd")
                    branch = entry.get("gitBranch")
                    if branch and branch not in self.branches:
                        self.branches.append(branch)
                    if not self.opened:
                        self.first_message(entry)
                self.all_stamps.append(stamp)
                if (start and stamp < start) or (end and stamp >= end):
                    continue
                self.stamps.append(stamp)
                message = entry.get("message") or {}
                if entry["type"] == "assistant" and isinstance(message.get("usage"), dict):
                    key = message.get("id") or entry.get("uuid")
                    tokens = {name: message["usage"].get(raw) or 0 for raw, name in TOKEN_KEYS.items()}
                    self.usage[key] = {"model": message.get("model", "unknown"), **tokens}

    def first_message(self, entry: dict) -> None:
        """Collect in `said` what the user typed to open the session: the arguments of each slash command that
        starts a skill (`/skill start ABC-12` is how a lead opens a session for an item), up to and including the
        first plain message. A command's name is never kept: only its arguments are the user's words.
        A command the harness runs itself, such as one that sets the model, is answered by an output block right
        after it and says nothing about the item, whatever its arguments look like; a command with no arguments
        says nothing either."""
        text = first_text(entry.get("message") or {})
        if self.command is not None:
            if not text.lstrip().startswith("<local-command-"):
                self.said.append(self.command[:500])
            self.command = None
        if entry["type"] != "user" or entry.get("isMeta") or entry.get("toolUseResult"):
            return
        args = command_args(text)
        if args is None:
            if text and not text.startswith("<"):
                self.said.append(text[:500])
                self.opened = True
        elif args and len(self.said) < OPENING_COMMANDS:
            self.command = args

    def item(self, pattern: re.Pattern) -> str | None:
        ending = [self.command[:500]] if self.command and not self.opened else []  # it ended at the command
        for text in [*self.branches, *self.said, *ending]:
            match = pattern.search(text)
            if match:
                return match.group().upper()
        return None

    def periods(self, idle: timedelta) -> list[tuple[datetime, datetime]]:
        stamps, spans = sorted(self.all_stamps), []
        for a, b in zip(stamps, stamps[1:]):
            if b - a <= idle:
                if spans and spans[-1][1] >= a:
                    spans[-1] = (spans[-1][0], b)
                else:
                    spans.append((a, b))
        start, end = self.window
        clipped = [(max(a, start) if start else a, min(b, end) if end else b) for a, b in spans]
        return [(a, b) for a, b in clipped if b > a]


def union(spans: list[tuple[datetime, datetime]]) -> list[tuple[datetime, datetime]]:
    merged = []
    for a, b in sorted(spans):
        if merged and a <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], b))
        else:
            merged.append((a, b))
    return merged


def minutes(spans) -> int:
    return round(sum((b - a).total_seconds() for a, b in spans) / 60)


def load_sessions(root: Path, start: datetime | None, end: datetime | None, projects: list[str],
                  needle: str | None = None) -> list[Session]:
    if not root.is_dir():
        raise Refused(f"no transcripts at {root}")
    since = start.timestamp() if start else 0
    sessions = {}
    files = [(p, True, p.stem) for p in root.glob("*/*.jsonl")]
    files += [(p, False, p.parent.parent.name) for p in root.glob("*/*/subagents/*.jsonl")]
    for path, main, sid in sorted(files, key=lambda f: not f[1]):
        if path.stat().st_mtime < since:
            continue
        if needle and main and needle not in path.read_text(encoding="utf-8", errors="replace").lower():
            continue
        if not main and sid not in sessions:
            continue
        session = sessions.setdefault(sid, Session(sid))
        session.read(path, main, start, end)
    prefixes = [str(Path(p).expanduser()) for p in projects]
    kept = []
    for session in sessions.values():
        if not session.stamps or not session.cwd:
            continue
        if prefixes and not any(session.cwd == p or session.cwd.startswith(p.rstrip("/") + "/") for p in prefixes):
            continue
        kept.append(session)
    return kept


def tokens_of(sessions: list[Session], prices: dict) -> dict:
    total = defaultdict(int)
    cost, priced = 0.0, True
    for session in sessions:
        for usage in session.usage.values():
            for name in TOKEN_KEYS.values():
                total[name] += usage[name]
            price = prices.get(usage["model"])
            if price:
                cost += sum(usage[name] * price.get(name, 0) for name in TOKEN_KEYS.values()) / 1_000_000
            else:
                priced = False
    out = {name: total[name] for name in TOKEN_KEYS.values()}
    if prices:
        out["usd"] = round(cost, 2)
        if not priced:
            out["usd_note"] = "some models have no price in metrics.prices; usd counts only the priced ones"
    return out


def read_events(routine_dir: Path | None) -> list[dict]:
    path = routine_dir / "events.jsonl" if routine_dir else None
    if not path or not path.exists():
        return []
    events = []
    for line in path.read_text(encoding="utf-8").split("\n"):
        try:
            event = json.loads(line)
            event["_ts"] = datetime.fromisoformat(event["ts"]).astimezone()
            events.append(event)
        except (ValueError, KeyError):
            continue
    return events


def origins(routine_dir: Path | None):
    """Each item's `from`, as a function of the item and the day worked on it. `todo.py done` moves an item to
    `## Done` in that day's file, so the first file on or after the day that lists it gives its group then; an
    item not done since that day takes todo.md's. A file that is not a regular one, or cannot be read, gives
    nothing."""
    if not routine_dir:
        return lambda item, day: "unknown"
    todo = load_sibling("todo")
    done = defaultdict(list)
    days = routine_dir / "days"
    for path in sorted(days.glob("*.md")) if days.is_dir() else []:
        try:
            filed = date.fromisoformat(path.stem)
        except ValueError:
            continue
        if not path.is_file():  # a pipe or a device would block the read
            continue
        with contextlib.suppress(todo.Refused, OSError):
            for entry in todo.parse_done(path):
                done[entry["id"].upper()].append((filed, entry["fields"].get("from", "to-confirm")))
    board = {}
    if (routine_dir / "todo.md").is_file():
        board = {item["id"].upper(): item["fields"].get("from", "to-confirm")
                 for items in todo.parse_todo(routine_dir / "todo.md").values() for item in items}

    def origin(item: str, day: date) -> str:
        later = [group for filed, group in done.get(item, []) if filed >= day]
        if later:
            return later[0]
        if item in board:
            return board[item]
        return done[item][-1][1] if done.get(item) else "unknown"

    return origin


def rework(events: list[dict], by_item: dict[str, list[Session]]) -> list[dict]:
    done_at, reopened = {}, defaultdict(int)
    for event in events:
        item = event["item"].upper()
        if event["event"] == "done":
            done_at[item] = event["_ts"]
        elif event["event"] == "start" and item in done_at:
            reopened[item] += 1
    out = []
    for item in sorted(by_item):
        after = [s.id for s in by_item.get(item, []) if item in done_at and max(s.stamps) > done_at[item]]
        if reopened.get(item) or after:
            out.append({"item": item, "reopened": reopened.get(item, 0), "sessions_after_done": after})
    return out


def report(sessions: list[Session], cfg: dict, routine_dir: Path | None) -> dict:
    metrics = cfg.get("metrics", {})
    idle = timedelta(minutes=metrics.get("idle_minutes", 10))
    pattern = re.compile(metrics.get("id_pattern", DEFAULT_PATTERN), re.IGNORECASE)
    prices = metrics.get("prices", {})
    origin = origins(routine_dir)
    by_item, unassigned = defaultdict(list), defaultdict(list)
    all_spans, group_spans = [], defaultdict(list)
    for session in sessions:
        spans = session.periods(idle)
        all_spans += spans
        item = session.item(pattern)
        if item:
            by_item[item].append(session)
            group_spans[origin(item, min(session.stamps).date())] += spans
        else:
            project = Path(session.cwd).name
            unassigned[project].append(session)
            group_spans[f"project:{project}"] += spans
    clock = minutes(union(all_spans))
    groups = {name: minutes(union(spans)) for name, spans in sorted(group_spans.items())}

    def row(key: str, items: list[Session], label: str) -> dict:
        return {label: key, "minutes": sum(minutes(s.periods(idle)) for s in items),
                "sessions": len(items), "tokens": tokens_of(items, prices)}

    items = sorted((row(k, v, "item") for k, v in by_item.items()), key=lambda r: -r["minutes"])
    loose = sorted((row(k, v, "project") for k, v in unassigned.items()), key=lambda r: -r["minutes"])
    return {
        "clock_minutes": clock,
        "agent_minutes": sum(r["minutes"] for r in items + loose),
        "groups": groups,
        "overlap_minutes": sum(groups.values()) - clock,
        "items": items,
        "unassigned": loose,
        "tokens": tokens_of(sessions, prices),
        "rework": rework(read_events(routine_dir), by_item),
    }


def day_bounds(day: date) -> tuple[datetime, datetime]:
    start = datetime.combine(day, time()).astimezone()
    return start, datetime.combine(day + timedelta(days=1), time()).astimezone()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__.split("\n\n")[0],
        epilog=__doc__.split("\n\n", 1)[1], formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--config", type=Path, help="settings file (default: config.py's path)")
    parser.add_argument("--transcripts", type=Path, help="transcripts root (default: metrics.transcripts)")
    commands = parser.add_subparsers(dest="command", required=True)
    day = commands.add_parser("day", help="one day")
    day.add_argument("date", type=date.fromisoformat, nargs="?")
    span = commands.add_parser("range", help="several days")
    span.add_argument("start", type=date.fromisoformat)
    span.add_argument("end", type=date.fromisoformat)
    item = commands.add_parser("item", help="every session of one item")
    item.add_argument("id")
    args = parser.parse_args(argv)

    try:
        cfg = settings(args.config)
        metrics = cfg.get("metrics", {})
        root = (args.transcripts or Path(metrics.get("transcripts", "~/.claude/projects"))).expanduser()
        routine = cfg.get("routine", {}).get("dir")
        routine_dir = Path(routine).expanduser() if routine else None
        projects = metrics.get("projects", [])
        if args.command == "day":
            chosen = args.date or date.today()
            start, end = day_bounds(chosen)
            result = {"date": chosen.isoformat(), **report(load_sessions(root, start, end, projects), cfg, routine_dir)}
        elif args.command == "range":
            if args.end < args.start:
                raise Refused("TO is before FROM")
            start, end = day_bounds(args.start)[0], day_bounds(args.end)[1]
            sessions = load_sessions(root, start, end, projects)
            result = {"from": args.start.isoformat(), "to": args.end.isoformat(),
                      **report(sessions, cfg, routine_dir), "days": {}}
            idle = timedelta(minutes=metrics.get("idle_minutes", 10))
            spans = union([p for s in sessions for p in s.periods(idle)])
            current = args.start
            while current <= args.end:
                lo, hi = day_bounds(current)
                clipped = [(max(a, lo), min(b, hi)) for a, b in spans if b > lo and a < hi]
                result["days"][current.isoformat()] = minutes(clipped)
                current += timedelta(days=1)
        else:
            wanted = args.id.upper()
            pattern = re.compile(metrics.get("id_pattern", DEFAULT_PATTERN), re.IGNORECASE)
            sessions = [s for s in load_sessions(root, None, None, projects, needle=wanted.lower())
                        if s.item(pattern) == wanted]
            idle = timedelta(minutes=metrics.get("idle_minutes", 10))
            rows = [{"session": s.id, "start": min(s.stamps).isoformat(timespec="minutes"),
                     "end": max(s.stamps).isoformat(timespec="minutes"), "minutes": minutes(s.periods(idle)),
                     "branch": next((b for b in s.branches if wanted.lower() in b.lower()), None),
                     "tokens": tokens_of([s], metrics.get("prices", {}))}
                    for s in sorted(sessions, key=lambda s: min(s.stamps))]
            result = {"item": wanted, "minutes": sum(r["minutes"] for r in rows), "sessions": rows,
                      "tokens": tokens_of(sessions, metrics.get("prices", {})),
                      "rework": rework(read_events(routine_dir), {wanted: sessions})}
    except Refused as error:
        print(f"refused: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
