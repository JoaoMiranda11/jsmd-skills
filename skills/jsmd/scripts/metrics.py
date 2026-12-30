#!/usr/bin/env python3
__doc__ = """Measure where time and tokens went, from what actually ran: Claude Code session transcripts. Nothing is marked
by hand and nothing is stored; every run reads the transcripts again.

Active time: consecutive messages of one session (the user's, the agent's, and its subagents') no more than
metrics.idle_minutes apart (default 10) form an active period; longer gaps are idle and do not count.
  clock      the union of every session's periods: wall-clock time, parallel sessions counted once
  agent      every session's periods summed: above the clock when sessions ran in parallel
  parallel   the time two or more sessions ran at once, from the periods before any rounding; agent minutes can pass
             the clock by rounding alone, so only this says that sessions ran in parallel
  per item   each session's periods summed into its item: agent time, parallel sessions each counted

A session's item is the first metrics.id_pattern match (default [A-Z][A-Z0-9]*-\\d+, case-insensitive) in its git
branch, else in what the user typed to open the session: the arguments of up to five opening slash commands that
start a skill (`/skill start ABC-12`), then the first plain message; otherwise it is unassigned and grouped by
project. Clock groups are the item's `from` in the routine's todo.md, else `unknown` for an item, else
`project:<dir name>`.

Commands (all print JSON):
  day [YYYY-MM-DD]       one day (default today)
  range FROM TO          FROM to TO inclusive, with the clock per day
                         (both print the clock, the agent time, and each group in minutes and, to show, as h:mm:
                         clock, agent, groups_clock, and days_clock in range)
  item ID                every session of one item, all time, with `by_agent`: one row per subagent that replied,
                         plus `lead` for the main transcript (tokens, first and last reply, wall_minutes = last - first)
Options of every command:
  --from DT --to DT      count only what happened from DT up to DT (ISO 8601; no offset means local time), to
                         measure one run inside a longer session; on day and range, within the days asked for,
                         and a window with nothing inside them is refused; the output then has `window`, the
                         bounds used
  --group role           add `by_role`: tokens and output_pct (share of output tokens) per role

Subagents are read from <transcripts>/<project>/<session>/subagents/agent-<id>.jsonl; from the sibling
agent-<id>.meta.json only `description` and `agentType` are read. The role is the description's text before its
first colon, trimmed and lower-cased, when that is one word of up to 24 letters, digits, `_` or `-` starting with a
letter (`reviewer: T3` is `reviewer`); any other description, or none, is `other`. The main transcript is `lead`.
A session is read whole or not at all: it is skipped only when its main transcript and every subagent file were
last written before the period starts, so a subagent still running is never dropped. A message id read twice (a
fork replays its parent's messages) belongs to its first reader: the main transcript, then the subagent files in
path order. Session totals count each id once, as before.
A line that is not a JSON object, has no readable time, or has a field of another type than the harness writes is left
out of every number; `skipped_lines`, printed when there is one, counts them in the transcripts read, whatever the day.

Settings (`metrics` in config.json): idle_minutes, id_pattern, projects (path prefixes a session's cwd must start
with, or a linked worktree of a repo under one; absent: all), prices (per model, USD per million tokens: input, output, cache_read, cache_write; absent: tokens
only), transcripts (default ~/.claude/projects). Rework comes from the routine's events.jsonl: items started again
after `done`, and sessions on an item after its `done`.
"""

import argparse
import contextlib
import functools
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


def home(path: str | Path, name: str) -> Path:
    """The path with its `~` resolved; refused by the setting's name when `~user` is nobody."""
    try:
        return Path(path).expanduser()
    except (RuntimeError, UnicodeError):  # UnicodeError: a name no user can have
        raise Refused(f"{name}: no home folder for {path}") from None


def settings(config_file: Path | None) -> dict:
    config = load_sibling("config")
    try:
        path = config.settings_path(config_file)
    except config.Refused as error:
        raise Refused(str(error)) from None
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
                return block.get("text") or ""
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


MOST_TOKENS = 10 ** 12  # of one kind in one reply: above it, or below zero, the count is damaged


def are(kinds: tuple[type, ...], *values) -> bool:
    """Every value is absent or of one of these types; `true` is no number."""
    return all(value is None or type(value) in kinds for value in values)


def time_of(entry: dict) -> datetime | None:
    """When a transcript line was written, or None when that, or a field this script reads, is not what the harness
    writes: such a line enters no number (`skipped_lines`)."""
    if not (are((dict,), entry.get("message"))
            and are((str,), *(entry.get(key) for key in ("timestamp", "cwd", "gitBranch", "uuid")))):
        return None
    message = entry.get("message") or {}
    content, usage = message.get("content"), message.get("usage")
    if not (are((str, list), content) and are((dict,), usage) and are((str,), message.get("id"), message.get("model"))):
        return None
    counts = [usage.get(raw) for raw in TOKEN_KEYS] if usage else []
    if not (are((int,), *counts) and all(0 <= (count or 0) <= MOST_TOKENS for count in counts)):
        return None
    if isinstance(content, list) and not are((str,), *(block.get("text") for block in content
                                                       if isinstance(block, dict) and block.get("type") == "text")):
        return None
    try:
        return datetime.fromisoformat((entry.get("timestamp") or "").replace("Z", "+00:00")).astimezone()
    except (ValueError, OverflowError):
        return None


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
        self.owner: dict[str, str | None] = {}  # message id -> the agent that read it first; None is the lead
        self.agents: dict[str, dict] = {}  # agent id -> {"description", "type"} from its meta file
        self.replies: dict[str | None, list[datetime]] = defaultdict(list)  # stamps of each reader's own replies
        self.skipped = 0  # lines that enter no number: see time_of

    def read(self, path: Path, main: bool, start: datetime | None, end: datetime | None, agent: str | None = None):
        self.window = (start, end)
        with path.open("rb") as handle:
            for line in handle:
                if not line.strip():
                    continue
                try:
                    entry = json.loads(line.decode("utf-8"))
                except (ValueError, RecursionError):  # not UTF-8, not JSON, a number too long, or nested too deep
                    entry = None
                if not isinstance(entry, dict):
                    self.skipped += 1
                    continue
                if (main and entry.get("type") == "system" and entry.get("subtype") == "local_command"
                        and str(entry.get("content", "")).lstrip().startswith("<local-command-")):
                    self.command = None  # the harness answered that command itself, in an entry of its own
                if entry.get("type") not in ("user", "assistant"):
                    continue
                stamp = time_of(entry)
                if stamp is None:
                    self.skipped += 1
                    continue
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
                    self.usage[key] = {"model": message.get("model") or "unknown", **tokens}
                    if self.owner.setdefault(key, agent) == agent:
                        self.replies[agent].append(stamp)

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


def seconds(spans) -> float:
    return sum((b - a).total_seconds() for a, b in spans)


def minutes(spans) -> int:
    return round(seconds(spans) / 60)


def hours(total: int) -> str:
    """Minutes as h:mm, so the agent shows a clock without converting one."""
    return f"{total // 60}:{total % 60:02d}"


def parallel(span_lists: list[list[tuple[datetime, datetime]]]) -> list[tuple[datetime, datetime]]:
    """The spans in which two or more sessions ran, given each session's own periods (which never overlap)."""
    # at one instant an end comes before a start, so sessions that only touch are not parallel
    edges = sorted(edge for spans in span_lists for a, b in spans for edge in ((a, 1), (b, -1)))
    out, running, since = [], 0, None
    for when, step in edges:
        running += step
        if running == 2 and step == 1:
            since = when
        elif running == 1 and step == -1:
            out.append((since, when))
    return out


ROLE = re.compile(r"[A-Za-z][\w-]{0,23}")


def agent_label(path: Path) -> dict:
    """What the harness wrote beside a subagent's transcript: its description (cut to 80 characters) and type,
    never message content. A missing or unreadable file, or a field that is not a string, gives None."""
    meta = path.with_name(path.stem + ".meta.json")
    try:
        data = json.loads(meta.read_text(encoding="utf-8")) if meta.is_file() else {}
    except (OSError, ValueError, RecursionError):
        data = {}
    data = data if isinstance(data, dict) else {}
    description, kind = data.get("description"), data.get("agentType")
    description = " ".join(description.split())[:80] if isinstance(description, str) else ""
    return {"description": description or None, "type": kind if isinstance(kind, str) else None}


def role_of(description: str | None) -> str:
    head = description.split(":", 1)[0].strip() if description and ":" in description else ""
    return head.lower() if ROLE.fullmatch(head) else "other"


def load_sessions(root: Path, start: datetime | None, end: datetime | None, projects: list[str],
                  idle: timedelta, needle: str | None = None) -> tuple[list[Session], int]:
    """The sessions to count, and how many lines were skipped in every transcript read to find them."""
    if not root.is_dir():
        raise Refused(f"no transcripts at {root}")
    since = start.timestamp() if start else 0
    files = [(p, True, p.stem) for p in root.glob("*/*.jsonl")]
    files += [(p, False, p.parent.parent.name) for p in root.glob("*/*/subagents/*.jsonl")]
    # by session; mains first, in the order found, then subagents in path order, so the first reader of an id is fixed
    found: dict[str, list[tuple[Path, bool, float]]] = {}
    for path, main, sid in sorted(files, key=lambda f: (not f[1], "" if f[1] else str(f[0]))):
        try:
            found.setdefault(sid, []).append((path, main, path.stat().st_mtime))
        except OSError:  # a link to a transcript that was moved or deleted
            continue
    sessions = {}
    for sid, parts in found.items():
        # a session is read whole or not at all: its subagents' files may be newer than its main transcript
        if not parts[0][1] or max(mtime for _, _, mtime in parts) < since:
            continue
        if needle and needle not in parts[0][0].read_text(encoding="utf-8", errors="replace").lower():
            continue
        session = sessions[sid] = Session(sid)
        for path, main, _ in parts:
            agent = None
            if not main:
                agent = path.stem.removeprefix("agent-")
                session.agents[agent] = agent_label(path)
            session.read(path, main, start, end, agent)
    prefixes = [str(home(p, "metrics.projects")) for p in projects]
    kept = []
    for session in sessions.values():
        if not session.stamps:  # active across the window with no message in it: it counts from edge to edge
            session.stamps = [edge for span in session.periods(idle) for edge in span]
        if not session.stamps or not session.cwd:
            continue
        if prefixes and not in_projects(session.cwd, prefixes):
            continue
        kept.append(session)
    return kept, sum(session.skipped for session in sessions.values())


@functools.lru_cache(maxsize=None)
def config_module():
    return load_sibling("config")


def in_projects(cwd: str, prefixes: list[str]) -> bool:
    """cwd starts with a prefix, or is in a linked worktree whose main checkout does (config.places resolves it; a
    cwd that is gone or not in git keeps the plain test)."""
    def under(path: str, prefixes: list[str]) -> bool:
        return any(path == p or path.startswith(p.rstrip("/") + "/") for p in prefixes)

    if under(cwd, prefixes) or not Path(cwd).is_dir():
        return under(cwd, prefixes)
    resolved = [str(Path(p).resolve()) for p in prefixes]
    return any(under(str(place), resolved) for place in places_of(cwd)[1:])


@functools.lru_cache(maxsize=None)
def places_of(cwd: str) -> tuple:
    """config.places for a cwd, once per cwd: it runs git, and a day holds many sessions in the same folder."""
    return tuple(config_module().places(Path(cwd)))


def tokens_of(sessions: list[Session], prices: dict) -> dict:
    return sum_tokens([usage for session in sessions for usage in session.usage.values()], prices)


def sum_tokens(usages: list[dict], prices: dict) -> dict:
    total = defaultdict(int)
    cost, priced = 0.0, True
    for usage in usages:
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


def stamp(when: datetime | None) -> str | None:
    return when.isoformat(timespec="minutes") if when else None


def by_agent(sessions: list[Session], prices: dict) -> list[dict]:
    """The lead (every main transcript), then one row per subagent that owns a reply, by its first reply.
    The rows add up to the sessions' tokens."""
    lead, lead_stamps, rows = [], [], []
    for session in sessions:
        owned = defaultdict(list)
        for key, usage in session.usage.items():
            owned[session.owner[key]].append(usage)
        lead += owned.pop(None, [])
        lead_stamps += session.replies[None]
        for agent, usages in owned.items():
            rows.append(reader_row(agent, session.agents[agent], usages, session.replies[agent], prices))
    head = reader_row("lead", {"description": None, "type": None}, lead, lead_stamps, prices)
    return [head, *sorted(rows, key=lambda r: (r["first"] or "", r["agent"]))]


def reader_row(agent: str, label: dict, usages: list[dict], stamps: list[datetime], prices: dict) -> dict:
    models = defaultdict(int)
    for usage in usages:
        models[usage["model"]] += usage["output"]
    first, last = (min(stamps), max(stamps)) if stamps else (None, None)
    return {"agent": agent, "role": "lead" if agent == "lead" else role_of(label["description"]), **label,
            "model": max(models, key=models.get) if models else None, "turns": len(usages),
            "tokens": sum_tokens(usages, prices), "first": stamp(first), "last": stamp(last),
            "wall_minutes": round((last - first).total_seconds() / 60) if stamps else 0}


def by_role(sessions: list[Session], prices: dict) -> list[dict]:
    """Tokens per role, with each role's share of output tokens; the rows add up to the sessions' tokens."""
    usages, agents, stamps = defaultdict(list), defaultdict(set), defaultdict(list)
    for session in sessions:
        role = {agent: role_of(label["description"]) for agent, label in session.agents.items()}
        for key, usage in session.usage.items():
            agent = session.owner[key]
            usages[role.get(agent, "lead")].append(usage)
            if agent is not None:
                agents[role[agent]].add((session.id, agent))
        for agent, replies in session.replies.items():
            stamps[role.get(agent, "lead")] += replies
    total = sum(usage["output"] for rows in usages.values() for usage in rows)
    rows = []
    for name, rows_of in usages.items():
        tokens = sum_tokens(rows_of, prices)
        rows.append({"role": name, "agents": len(agents[name]), "turns": len(rows_of), "tokens": tokens,
                     "output_pct": round(100 * tokens["output"] / total, 1) if total else 0.0,
                     "first": stamp(min(stamps[name], default=None)), "last": stamp(max(stamps[name], default=None))})
    return sorted(rows, key=lambda r: (-r["tokens"]["output"], r["role"]))


def read_events(routine_dir: Path | None) -> list[dict]:
    path = routine_dir / "events.jsonl" if routine_dir else None
    if not path or not path.exists():
        return []
    events = []
    for line in path.read_text(encoding="utf-8", errors="replace").split("\n"):
        try:
            event = json.loads(line)
            event.update(_ts=datetime.fromisoformat(event["ts"]).astimezone(), item=event["item"].upper())
            events.append({"event": None, **event})
        except (ValueError, KeyError, TypeError, AttributeError, OverflowError, RecursionError):
            continue
    return events


def origins(routine_dir: Path | None) -> dict[str, str]:
    """Each item's `from`: in todo.md, else in the last day file whose `## Done` lists it, where `todo.py done`
    moves an item. It is the item's group now: an item whose `from` changed moves all its hours, past ones too.
    A day file that is not a regular one, or cannot be read, gives nothing."""
    if not routine_dir:
        return {}
    todo = load_sibling("todo")
    found = {}
    days = routine_dir / "days"
    for path in sorted(days.glob("*.md")) if days.is_dir() else []:
        if not path.is_file():  # a pipe or a device would block the read
            continue
        with contextlib.suppress(todo.Refused, OSError):
            found.update({entry["id"].upper(): entry["fields"].get("from", "to-confirm")
                          for entry in todo.parse_done(path)})
    if (routine_dir / "todo.md").is_file():
        found.update({item["id"].upper(): item["fields"].get("from", "to-confirm")
                      for items in todo.parse_todo(routine_dir / "todo.md").values() for item in items})
    return found


def rework(events: list[dict], by_item: dict[str, list[Session]]) -> list[dict]:
    done_at, reopened = {}, defaultdict(int)
    for event in events:
        item = event["item"]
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
        all_spans.append(spans)
        item = session.item(pattern)
        if item:
            by_item[item].append(session)
            group_spans[origin.get(item, "unknown")] += spans
        else:
            project = Path(session.cwd).name
            unassigned[project].append(session)
            group_spans[f"project:{project}"] += spans
    once = union([span for spans in all_spans for span in spans])
    clock = minutes(once)
    by_group = {name: union(spans) for name, spans in sorted(group_spans.items())}
    groups = {name: minutes(spans) for name, spans in by_group.items()}

    def row(key: str, items: list[Session], label: str) -> dict:
        spans = [s.periods(idle) for s in items]
        return {label: key, "minutes": sum(map(minutes, spans)), "parallel_minutes": minutes(parallel(spans)),
                "sessions": len(items), "tokens": tokens_of(items, prices)}

    items = sorted((row(k, v, "item") for k, v in by_item.items()), key=lambda r: -r["minutes"])
    loose = sorted((row(k, v, "project") for k, v in unassigned.items()), key=lambda r: -r["minutes"])
    agent = sum(r["minutes"] for r in items + loose)
    return {
        "clock_minutes": clock,
        "clock": hours(clock),
        "agent_minutes": agent,
        "agent": hours(agent),
        "parallel_minutes": minutes(parallel(all_spans)),
        "groups": groups,
        "groups_clock": {name: hours(total) for name, total in groups.items()},
        "overlap_minutes": round((seconds([s for spans in by_group.values() for s in spans]) - seconds(once)) / 60),
        "items": items,
        "unassigned": loose,
        "tokens": tokens_of(sessions, prices),
        "rework": rework(read_events(routine_dir), by_item),
    }


def day_bounds(day: date) -> tuple[datetime, datetime]:
    start = datetime.combine(day, time()).astimezone()
    return start, datetime.combine(day + timedelta(days=1), time()).astimezone()


def moment(text: str) -> datetime:
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone()
    except ValueError:
        raise argparse.ArgumentTypeError(f"not an ISO 8601 date and time: {text}") from None


def narrow(start: datetime | None, end: datetime | None, args) -> tuple[datetime | None, datetime | None]:
    """The window asked for, inside the days asked for."""
    if args.since:
        start = max(start, args.since) if start else args.since
    if args.until:
        end = min(end, args.until) if end else args.until
    return start, end


def overlaps(start: datetime, end: datetime, first: date, last: date) -> None:
    """Refuse a window that, once inside the days asked for, is empty or inverted."""
    if start >= end:
        raise Refused(f"--from/--to do not overlap the days asked for ({first.isoformat()} to {last.isoformat()})")


def main(argv: list[str] | None = None) -> int:
    # UTF-8 in any locale, as config.py prints: a legacy code page stopped a print after the write
    if sys.stdout:  # None when it is closed; stderr keeps the locale's encoding, as in config.py
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(
        description=__doc__.split("\n\n")[0],
        epilog=__doc__.split("\n\n", 1)[1], formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--config", type=Path, help="settings file (default: config.py's path)")
    parser.add_argument("--transcripts", type=Path, help="transcripts root (default: metrics.transcripts)")
    options = argparse.ArgumentParser(add_help=False)
    options.add_argument("--from", dest="since", type=moment, metavar="DT", help="count from DT (ISO 8601)")
    options.add_argument("--to", dest="until", type=moment, metavar="DT", help="count up to DT (ISO 8601)")
    options.add_argument("--group", choices=["role"], help="add by_role: tokens and output share per role")
    commands = parser.add_subparsers(dest="command", required=True)
    day = commands.add_parser("day", help="one day", parents=[options])
    day.add_argument("date", type=date.fromisoformat, nargs="?")
    span = commands.add_parser("range", help="several days", parents=[options])
    span.add_argument("start", type=date.fromisoformat)
    span.add_argument("end", type=date.fromisoformat)
    item = commands.add_parser("item", help="every session of one item", parents=[options])
    item.add_argument("id")
    args = parser.parse_args(argv)

    try:
        if args.since and args.until and args.since >= args.until:
            raise Refused("--to is not after --from")
        cfg = settings(args.config)
        metrics = cfg.get("metrics", {})
        prices = metrics.get("prices", {})
        root = (home(args.transcripts, "--transcripts") if args.transcripts
                else home(metrics.get("transcripts", "~/.claude/projects"), "metrics.transcripts"))
        routine = cfg.get("routine", {}).get("dir")
        routine_dir = home(routine, "routine.dir") if routine else None
        projects = metrics.get("projects", [])
        idle = timedelta(minutes=metrics.get("idle_minutes", 10))
        if args.command == "day":
            chosen = args.date or date.today()
            start, end = narrow(*day_bounds(chosen), args)
            overlaps(start, end, chosen, chosen)
            sessions, skipped = load_sessions(root, start, end, projects, idle)
            result = {"date": chosen.isoformat(), **report(sessions, cfg, routine_dir)}
        elif args.command == "range":
            if args.end < args.start:
                raise Refused("TO is before FROM")
            start, end = narrow(day_bounds(args.start)[0], day_bounds(args.end)[1], args)
            overlaps(start, end, args.start, args.end)
            sessions, skipped = load_sessions(root, start, end, projects, idle)
            result = {"from": args.start.isoformat(), "to": args.end.isoformat(),
                      **report(sessions, cfg, routine_dir), "days": {}}
            spans = union([p for s in sessions for p in s.periods(idle)])
            current = args.start
            while current <= args.end:
                lo, hi = day_bounds(current)
                clipped = [(max(a, lo), min(b, hi)) for a, b in spans if b > lo and a < hi]
                result["days"][current.isoformat()] = minutes(clipped)
                current += timedelta(days=1)
            result["days_clock"] = {day: hours(total) for day, total in result["days"].items()}
        else:
            wanted = args.id.upper()
            pattern = re.compile(metrics.get("id_pattern", DEFAULT_PATTERN), re.IGNORECASE)
            start, end = narrow(None, None, args)
            sessions, skipped = load_sessions(root, start, end, projects, idle, needle=wanted.lower())
            sessions = [s for s in sessions if s.item(pattern) == wanted]
            rows = [{"session": s.id, "start": min(s.stamps).isoformat(timespec="minutes"),
                     "end": max(s.stamps).isoformat(timespec="minutes"), "minutes": minutes(s.periods(idle)),
                     "branch": next((b for b in s.branches if wanted.lower() in b.lower()), None),
                     "tokens": tokens_of([s], metrics.get("prices", {}))}
                    for s in sorted(sessions, key=lambda s: min(s.stamps))]
            result = {"item": wanted, "minutes": sum(r["minutes"] for r in rows), "sessions": rows,
                      "tokens": tokens_of(sessions, prices),
                      "rework": rework(read_events(routine_dir), {wanted: sessions}),
                      "by_agent": by_agent(sessions, prices)}
        if args.group == "role":
            result["by_role"] = by_role(sessions, prices)
        if skipped:
            result["skipped_lines"] = skipped
        if args.since or args.until:
            result["window"] = {"from": stamp(start), "to": stamp(end)}
    except Refused as error:
        print(f"refused: {error}", file=sys.stderr)
        return 1
    shown = json.dumps(result, separators=(",", ":"), ensure_ascii=False)
    # half an emoji, left by a cut text, is no UTF-8: write it as JSON escapes it, `\ud83d`, which reads back the same
    print(shown.encode("utf-8", "backslashreplace").decode("utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
