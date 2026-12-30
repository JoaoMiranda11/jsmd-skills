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
  session ID             one session (its transcript's file name), step by step: see Steps of a session
Options of every command:
  --from DT --to DT      count only what happened from DT up to DT (ISO 8601; no offset means local time), to
                         measure one run inside a longer session; on day and range, within the days asked for,
                         and a window with nothing inside them is refused; the output then has `window`, the
                         bounds used. A reply's tokens count once, in the window that holds its first line
  --group role           add `by_role`: tokens and output_pct (share of output tokens) per role

Steps of a session (`session ID`). Counts, times, tool kinds, and skill file names only: no description, no path
outside a skill's folder, no text. A transcript does not name its steps, so a step is what the main transcript shows:
  kind          the tools a reply called: skill (a Skill call, or Read of a skill file), read (Read, Grep, Glob), edit
                (Edit, Write), shell, agent, ask, other, text (no call); calls of different kinds in one reply are
                joined (`edit+shell`), since its tokens cannot be split. `wait:user` is time before a message the user
                sent, `wait:background` before a background task's notice, `wait:other` before any other line that is
                no tool's result: a compaction's summary, the harness's own, or one that opens with an unknown tag
  mode          the last `modes/<mode>.md` of a skill the main transcript opened with Read in an earlier reply; null
                before the first. It stays until another is opened, and one opened before --from still holds
  phase         before_first_edit, first_to_last_edit, or after_last_edit, by the replies with an edit call; no_edit
                without one. A file written by a shell command is no edit here
  seconds       the time between two lines goes to what the later one is: a reply's own line (reply_seconds: writing,
                thinking, retries), its tool's result (tool_seconds: the tool, a permission prompt, a subagent waited
                for), or a wait. With --from or --to, time that crosses an edge is cut there, so a step may show
                seconds and no reply: that reply's first line is outside. Every second counts once, idle ones too:
                the rows add up to `seconds`, up to rounding. `seconds` is the main transcript's: 0, with no step, in
                a window where only a subagent ran
  seconds_pct   the share of `seconds`; output_pct, here, is the share of the main transcript's output tokens, without
                the subagents', while in by_role it is the share of all of them
  tokens        the usage of the main transcript's replies; the rows and `agents` add up to `tokens`. A skill file's
                own weight is not told apart: it is in the cache counts of every later reply
  timeline      consecutive replies of one phase, mode, and kind, in order; by_step and by_phase sum the same replies
  skill_files   per file and reader (`lead` or an agent id): reads (Read calls that did not fail), rereads (the same
                reader and the same offset and limit again, the first one before --from included), in_shell (shell
                commands that name it: they may not have read it, and a relative path is missed). A skill's folder is
                the one its load message names, any `.claude/skills/<name>/`, or a `skills/<name>/` outside the folder
                the session runs in
  skill_loads   per skill, how often its text was loaded in the main transcript, by a Skill call or a typed command
  agent_calls   Agent calls made, and those whose result was an error; `agents` has one row per subagent that
                replied. Its seconds run from the line before its first reply to its last reply, cut at --from and
                --to, and overlap the main transcript's. One that ran in the window with no reply begun in it has 0
                turns and no model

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
from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta
import importlib.util
import itertools
import json
from pathlib import Path
import posixpath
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


SKILL_LOADED = "Base directory for this skill:"  # how the harness opens the message that carries a skill's text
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


def plain(path: str) -> str:
    """The path with `/` alone and its `.` and `..` resolved by the text, never on the disk."""
    path = posixpath.normpath(path.replace("\\", "/"))
    return path[1:] if path.startswith("//") else path


def loaded_folder(entry: dict) -> str | None:
    """The folder a skill was loaded from, when this line is the harness's message that carries the skill's text."""
    text = first_text(entry.get("message") or {}).lstrip() if entry.get("isMeta") else ""
    if not text.startswith(SKILL_LOADED):
        return None
    folder = text[len(SKILL_LOADED):].split("\n", 1)[0].strip()
    folder = plain(folder) if folder else ""
    return folder if "/" in folder else None


class Session:
    def __init__(self, sid: str, detail: bool = False):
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
        self.began: dict[str, datetime] = {}  # message id -> its first line: a reply is in the window that holds it
        self.reader: dict[str, str | None] = {}  # message id -> who read it first, in the window or not
        self.skipped = 0  # lines that enter no number: see time_of
        self.detail = detail  # collect what `session` needs, below
        self.lines: dict[str | None, list[tuple[datetime, str, str | None]]] = defaultdict(list)  # see note
        self.calls: dict[str, dict] = {}  # tool call id -> its reader, reply, tool, time, and input
        self.failed: set[str] = set()  # ids of the calls whose result was an error
        self.loads: list[str] = []  # the folder of each skill the main transcript loaded
        self.folders: set[str] = set()  # every skill folder named, before the window too: it tells what a path is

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
                folder = loaded_folder(entry) if self.detail else None
                if folder:
                    self.folders.add(folder)
                message = entry.get("message") or {}
                key = message.get("id") or entry.get("uuid")
                if entry["type"] == "assistant":
                    self.began.setdefault(key, stamp)
                    self.reader.setdefault(key, agent)
                if self.detail:  # lines outside the window too: the time between two lines may cross its edge
                    self.note(entry, message, stamp, agent)
                inside = self.holds(stamp)
                if inside:
                    self.stamps.append(stamp)
                    if folder and main:
                        self.loads.append(folder)
                if (entry["type"] == "assistant" and isinstance(message.get("usage"), dict)
                        and self.holds(self.began[key])):
                    tokens = {name: message["usage"].get(raw) or 0 for raw, name in TOKEN_KEYS.items()}
                    self.usage[key] = {"model": message.get("model") or "unknown", **tokens}
                    if self.owner.setdefault(key, agent) == agent and inside:
                        self.replies[agent].append(stamp)

    def holds(self, when: datetime) -> bool:
        start, end = self.window
        return (not start or when >= start) and (not end or when < end)

    def clip(self, when: datetime) -> datetime:
        """The moment itself, or the edge of the window it is beyond."""
        start, end = self.window
        when = max(when, start) if start else when
        return min(when, end) if end else when

    def note(self, entry: dict, message: dict, when: datetime, agent: str | None) -> None:
        """Keep what a line is: `reply` with its message id, `tool` with its call's id, or what a wait before it was
        for. A block that is not what the harness writes is passed over; its line still counts."""
        blocks = [b for b in message.get("content") or [] if isinstance(b, dict)] \
            if isinstance(message.get("content"), list) else []
        if entry["type"] == "assistant":
            key = message.get("id") or entry.get("uuid")
            self.lines[agent].append((when, "reply", key))
            for block in blocks:
                call, name, given = block.get("id"), block.get("name"), block.get("input")
                if block.get("type") == "tool_use" and isinstance(call, str) and isinstance(name, str):
                    self.calls.setdefault(call, {"reader": agent, "reply": key, "tool": name, "when": when,
                                                 "input": given if isinstance(given, dict) else {}})
            return
        results = [b for b in blocks if b.get("type") == "tool_result" and isinstance(b.get("tool_use_id"), str)]
        self.failed.update(b["tool_use_id"] for b in results if b.get("is_error") is True)
        text = first_text(message).lstrip()
        if results:
            self.lines[agent].append((when, "tool", results[0]["tool_use_id"]))
        elif text.startswith("<task-notification"):
            self.lines[agent].append((when, "background", None))
        elif entry.get("isCompactSummary"):
            self.lines[agent].append((when, "other", None))
        elif entry.get("isMeta") or text.startswith("<local-command-"):
            self.lines[agent].append((when, "meta", None))
        else:
            typed = not text.startswith("<") or text.startswith(("<command-", "<bash-input>"))
            self.lines[agent].append((when, "user" if typed else "other", None))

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
                  idle: timedelta, needle: str | None = None, only: str | None = None) -> tuple[list[Session], int]:
    """The sessions to count, and how many lines were skipped in every transcript read to find them. `only` reads the
    session of that id, in detail."""
    if not root.is_dir():
        raise Refused(f"no transcripts at {root}")
    since = start.timestamp() if start else 0
    files = [(p, True, p.stem) for p in root.glob("*/*.jsonl")]
    files += [(p, False, p.parent.parent.name) for p in root.glob("*/*/subagents/*.jsonl")]
    if only is not None:
        files = [f for f in files if f[2] == only]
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
        session = sessions[sid] = Session(sid, detail=only is not None)
        for path, main, _ in parts:
            agent = None
            if not main:
                agent = path.stem.removeprefix("agent-")
                session.agents[agent] = agent_label(path)
            session.read(path, main, start, end, agent)
    prefixes = [str(home(p, "metrics.projects")) for p in projects]
    kept = []
    for session in sessions.values():
        if not session.stamps and session.detail:  # one step, of the lead or of a subagent, may cover the whole window
            for lines in session.lines.values():
                times = [session.clip(when) for when, _, _ in lines]
                if times and min(times) < max(times):
                    session.stamps += [min(times), max(times)]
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


KINDS = {"Skill": "skill", "Read": "read", "Grep": "read", "Glob": "read", "Edit": "edit", "MultiEdit": "edit",
         "Write": "edit", "NotebookEdit": "edit", "Bash": "shell", "PowerShell": "shell", "Agent": "agent",
         "Task": "agent", "AskUserQuestion": "ask", "ExitPlanMode": "ask"}
MODE_FILE = re.compile(r"(?:.*/)?modes/([^/]+)\.md")


def skill_file(path: object, session: Session) -> str | None:
    """`<skill>/<path in its folder>` for a file of a skill, else None. A `skills` folder of the project the session
    works in is its code, not a skill, unless it is `.claude/skills` or a skill was loaded from it."""
    if not isinstance(path, str):
        return None
    path = plain(path)  # first: `kit/../../notes.md` is no file of `kit`
    for folder in session.folders:
        if path.startswith(folder + "/"):
            return f"{folder.rsplit('/', 1)[1]}/{path[len(folder) + 1:]}"
    before, found, rest = ("/" + path).rpartition("/skills/")
    cwd = plain(session.cwd or "/").rstrip("/") + "/"
    outside = re.match(r"/|~|[A-Za-z]:/", path) and not path.startswith(cwd)
    return rest if found and "/" in rest.strip("/") and (outside or before.endswith("/.claude")) else None


def named_in(command: object, session: Session) -> set[str]:
    """The skill files a shell command names. Only a plain path with an extension: nothing else of it is printed."""
    words = re.split(r"[\s\"'`;|&<>()=]+", command) if isinstance(command, str) else []
    files = {skill_file(word, session) for word in words}
    return {f for f in files if f and re.fullmatch(r"[\w./-]+", f) and re.search(r"\w\.\w+$", f)}


def session_steps(session: Session, prices: dict) -> dict:
    """The main transcript's replies and waits, summed by step and by phase, and in order. See the help."""
    kinds, opened = defaultdict(set), {}
    for call, made in session.calls.items():
        if made["reader"] is None:
            kind = KINDS.get(made["tool"], "other")
            file = skill_file(made["input"].get("file_path"), session) if made["tool"] == "Read" else None
            kinds[made["reply"]].add("skill" if file else kind)
            mode = MODE_FILE.fullmatch(file) if file and call not in session.failed else None
            if mode:
                opened[made["reply"]] = mode[1]

    units, of_reply, before = [], {}, None
    owner = None  # the reply whose tool result the line before was: a meta line right after it is part of it
    lines = sorted(session.lines[None], key=lambda line: line[0])
    for when, what, key in lines:
        gap = (session.clip(when) - session.clip(before)).total_seconds() if before else 0.0
        before = when
        if what == "reply":
            if key not in of_reply:
                usage = session.usage.get(key)
                of_reply[key] = {"kind": "+".join(sorted(kinds[key])) or "text", "reply": key, "write": 0.0,
                                 "tool": 0.0, "counts": session.holds(session.began[key]),
                                 "usages": [usage] if usage else []}
                units.append(of_reply[key])
            of_reply[key]["write"] += gap
            owner = None
            continue
        if what != "meta":
            made = session.calls.get(key) if what == "tool" else None
            owner = of_reply.get(made["reply"]) if made else None
        if owner:
            owner["tool"] += gap
        elif gap:
            units.append({"kind": f"wait:{what if what in ('user', 'background') else 'other'}", "reply": None,
                          "write": 0.0, "tool": 0.0, "counts": False, "wait": gap, "usages": []})

    mode = None
    for unit in units:
        unit["mode"] = mode
        mode = opened.get(unit["reply"], mode)
    units = [u for u in units if u["counts"] or u["write"] or u["tool"] or u.get("wait")]  # what the window holds
    edits = [n for n, unit in enumerate(units) if "edit" in unit["kind"].split("+")]
    for n, unit in enumerate(units):
        unit["phase"] = ("no_edit" if not edits else "before_first_edit" if n < edits[0]
                         else "after_last_edit" if n > edits[-1] else "first_to_last_edit")
    first, last = session.clip(lines[0][0]), session.clip(lines[-1][0])
    whole = (last - first).total_seconds()
    output = sum(usage["output"] for unit in units for usage in unit["usages"])

    def row(names: tuple[str, ...], group: list[dict], share: bool = True) -> dict:
        write, tool = (sum(unit[name] for unit in group) for name in ("write", "tool"))
        spent = write + tool + sum(unit.get("wait", 0.0) for unit in group)
        tokens = sum_tokens([usage for unit in group for usage in unit["usages"]], prices)
        shares = {"seconds_pct": round(100 * spent / whole, 1) if whole else 0.0,
                  "output_pct": round(100 * tokens["output"] / output, 1) if output else 0.0} if share else {}
        return {**{name: group[0][name] for name in names}, "replies": sum(unit["counts"] for unit in group),
                "seconds": round(spent, 1), "reply_seconds": round(write, 1), "tool_seconds": round(tool, 1),
                "tokens": tokens, **shares}

    def grouped(*names: str) -> list[dict]:
        groups = defaultdict(list)
        for unit in units:
            groups[tuple(unit[name] for name in names)].append(unit)
        return [row(names, group) for group in groups.values()]

    step = ("phase", "mode", "kind")
    return {"start": stamp(first), "end": stamp(last), "seconds": round(whole, 1),
            "by_step": grouped("mode", "kind"), "by_phase": grouped("phase"),
            "timeline": [row(step, list(group), share=False)
                         for _, group in itertools.groupby(units, key=lambda unit: [unit[name] for name in step])]}


def skill_files(session: Session) -> list[dict]:
    rows, seen = {}, set()

    def count(file: str, reader: str | None, name: str) -> None:
        key = (file, reader or "lead")
        rows.setdefault(key, {"file": file, "reader": key[1], "reads": 0, "rereads": 0, "in_shell": 0})[name] += 1

    for call, made in session.calls.items():
        given, reader, inside = made["input"], made["reader"], session.holds(made["when"])
        if inside and KINDS.get(made["tool"]) == "shell":
            for file in named_in(given.get("command"), session):
                count(file, reader, "in_shell")
        file = skill_file(given.get("file_path"), session) if made["tool"] == "Read" else None
        if file and call not in session.failed:
            if inside:
                count(file, reader, "reads")
            part = (file, reader, repr(given.get("offset")), repr(given.get("limit")))
            if inside and part in seen:
                count(file, reader, "rereads")
            seen.add(part)
    return sorted(rows.values(), key=lambda r: (r["reader"] != "lead", r["reader"], r["file"]))


def session_agents(session: Session, prices: dict) -> list[dict]:
    """by_agent's rows for the subagents, without the description (it can hold a task's words), in seconds; also one
    for a subagent that ran in the window with no reply begun in it. Each one's whole span is found first, then cut to
    the window, so windows side by side add up."""
    replied = {row["agent"]: row for row in by_agent([session], prices)[1:]}
    rows = []
    for agent, label in session.agents.items():
        lines = session.lines[agent]
        own = [when for when, what, key in lines if what == "reply" and session.reader[key] == agent]
        if not own:
            continue
        first = min(own)
        start = max((when for when, what, key in lines if when <= first
                     and not (what == "reply" and session.reader[key] == agent)), default=first)
        spent = (session.clip(max(own)) - session.clip(start)).total_seconds()
        if agent in replied or spent:
            row = replied.get(agent) or reader_row(agent, label, [], [], prices)
            rows.append((start, agent, {**{name: row[name] for name in ("agent", "role", "type", "model", "turns",
                                                                         "tokens")}, "seconds": round(spent, 1)}))
    return [row for _, _, row in sorted(rows, key=lambda r: r[:2])]


def session_report(session: Session, prices: dict) -> dict:
    loads = Counter(folder.rsplit("/", 1)[1] for folder in session.loads)
    agent_calls = [call for call, made in session.calls.items()
                   if KINDS.get(made["tool"]) == "agent" and session.holds(made["when"])]
    return {"session": session.id, "tokens": tokens_of([session], prices), **session_steps(session, prices),
            "skill_loads": dict(sorted(loads.items())), "skill_files": skill_files(session),
            "agent_calls": {"made": len(agent_calls), "failed": sum(call in session.failed for call in agent_calls)},
            "agents": session_agents(session, prices)}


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
    one = commands.add_parser("session", help="one session, step by step", parents=[options])
    one.add_argument("id")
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
        elif args.command == "session":
            start, end = narrow(None, None, args)
            sessions, skipped = load_sessions(root, start, end, projects, idle, only=args.id)
            if not sessions:
                raise Refused(f"no session {args.id} to measure: no transcript of that name, none of its messages in "
                              "--from/--to, or a folder outside metrics.projects")
            result = session_report(sessions[0], prices)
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
