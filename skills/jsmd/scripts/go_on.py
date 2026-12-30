#!/usr/bin/env python3
__doc__ = """Hold the state of a go-on run: a frozen list of tasks that a manager agent works through with worker agents.
The manager never writes these files. It calls this script, and no task becomes done without a check this
script ran itself.

A run lives in <dir>/<run>/ (default dir: ${XDG_STATE_HOME:-~/.local/state}/jsmd/go-on):
  plan.json      the normalized plan, written once by `start`
  events.jsonl   append-only, one JSON object per line; every state is a replay of it. A torn last line (no
                 newline, not JSON: a crash during an append) is ignored and cut off before the next append; a
                 bad line anywhere else is refused
  receipts/      <attempt>.json and <attempt>.log written by `check` (final.json and final.log for the final
                 check), and <attempt>.running, the lock that lets one check of an attempt run at a time
  mutations/     <attempt>.json written by `mutate`
  briefs/        <attempt>.md written by `dispatch`
  notes.md       the run notes, the manager's to write

Plan file given to `start` (JSON):
  {"goal": "one line",
   "items": [{"id": "T0", "title": "...", "dir": "/abs/repo", "check": "<shell command>"},
             {"id": "T1", "title": "...", "dir": "/abs/repo", "check": "<shell command>", "after": ["T0"],
              "judge": "<optional criterion a separate reviewer confirms>",
              "class": "...", "model": "...", "effort": "..."}],
   "allow": ["commit", "push", "pr"],
   "limits": {"max_minutes": 240, "parallel": 2, "attempts": 2, "attempt_minutes": 60, "breaker": 3,
              "review_rounds": 2},
   "final_check": "<optional shell command run once on the integrated result>",
   "worktree_setup": "<optional shell command `dispatch` runs in each new work tree: install, build>"}
Only goal, items (each with id, title, dir, check) and limits.max_minutes are required. A dir must exist, and git must
be able to read the repository it is in, if any. One worktree_setup serves every repository of the plan; it can branch
on $PWD.

An attempt is one worker dispatch, named <item>@<n>; it is running, judging, passed, failed, rejected, or released. Item
states: ready, running, judging (check passed, a reviewer must confirm), done, failed (no attempts left), skipped,
held (a dependency failed, was skipped, or is held), needs-user (an open ask), waiting (dependencies not done yet,
or a dependency level gate: an open `ask --level`, or a lower dependency level with no result note on no item,
`dependency level <n> on track|drift noted|checked by the user|merged nothing at ...`). An item's dependency level is
0 with no `after`, else 1 + the highest level among its `after` items.

Commands (all print JSON; a refusal prints "refused: <reason>" on stderr, records no event, leaves no receipt,
and exits 1):
  start RUN --plan FILE [--transcript FILE]
                                         validate the plan and open the run; records the managing session's
                                         transcript: FILE, else Claude Code's, found by the exact
                                         CLAUDE_CODE_SESSION_ID under $CLAUDE_CONFIG_DIR (default ~/.claude)/projects
  next RUN                               what to do now, including last_attempts (by item, with review bases)
  claim RUN ITEM [--from SHA] [--base COMMIT] [--change TEXT]
                                         open the next attempt of a ready item at --from (default: HEAD of the
                                         item's dir), with --base for the review diff (default: the start commit).
                                         Both commits are null outside git; a retry after a failed or rejected
                                         attempt needs --change
  dispatch RUN ITEM [--from REF] [--base REF | --fresh] [--change TEXT] [--worktree DIR | --no-worktree]
           [--setup CMD] [--notes FILE] [--model M] [--effort E]
                                         claim (--from defaults to the tip of go-on/RUN/run, or keeps the work of
                                         a rejected attempt), add the attempt's work tree and branch, run the
                                         setup, and write its brief, in one call; it does not attach or start
                                         the worker. See Dispatch
  attach RUN ATTEMPT --worker NAME [--worktree DIR]
                                         record the worker running an attempt and the work tree it commits in
                                         (required in git: the top of a work tree of the item's repo; outside
                                         git it is the item's dir); an attempt is attached once
  seen RUN ATTEMPT                       record that the worker of a running attempt reported state=working
  check RUN ATTEMPT [--cwd DIR]          run the item's check in the attached work tree and keep a receipt (see
                                         Checks); a --cwd that is not that work tree is refused
  check RUN --final --cwd DIR            run final_check once every item is done or skipped, every done item
                                         merged, and no question open; when items are in git, DIR is a work tree
                                         on go-on/RUN/run holding every merged item; it may run again, the last
                                         result counts
  mutate RUN ATTEMPT [--setup CMD] [--if-missing]
                                         after a passing check: revert the diff's code files (not tests, not .md or
                                         .rst) to the attempt's base in a throwaway copy and run the check there;
                                         --if-missing waits for the lock and prints an existing result. See Mutation
  verdict RUN ATTEMPT (--pass | --fail) --by NAME [--note TEXT] [--findings FILE] [--sha SHA]
                                         a reviewer decides a judged attempt; the attempt needs an attached worker
                                         and NAME must differ from it (ignoring case and outer spaces). --findings
                                         (required with --fail) is a non-empty text file; the event keeps its first
                                         4000 characters, `next` and `status` show them in last_attempts after a
                                         pass or a fail, and a rejected attempt's reason names the file (see
                                         Attempts). --sha is the
                                         commit the reviewer read (7 to 64 hex digits, resolved by git, so a prefix
                                         must name one commit); unless it is the attempt's sha the report is stale
                                         and refused. --sha needs an item in git
  fail RUN ATTEMPT --reason TEXT         give up on a running or judging attempt
  release RUN ATTEMPT --reason TEXT      end a running or judging attempt without failing it: the worker was lost
                                         before attach, the user stopped the run, or the manager closed the worker
  merged RUN ITEM [--into REF]           record that a done item's sha is in the run branch go-on/RUN/run of its
                                         repo (REF: a commit on that branch, default its tip); until then its
                                         dependents wait and the run neither reaches final nor finishes (`next`
                                         lists such items under `merge`)
  ask RUN [--item ID] --text TEXT [--kind question|confirmation] [--level N]
                                         record a question for the user (an item's only while it is open);
                                         confirmation: a yes or no on an action the manager then takes; --level
                                         (no --item): a dependency level's blocking drift or off-shape check, and
                                         no item is ready until it is answered
  answer RUN Q --text TEXT               record the user's answer
  note RUN [--item ID] --text TEXT [--path FILE[:LINE]]
                                         record a decision the manager took mid-run; FILE must exist (a relative
                                         one is read from the item's dir with --item, else from the current dir)
                                         and is kept resolved, with its :LINE. A note changes no state,
                                         except a dependency level's result note on no item, which opens the
                                         levels above it and is refused until that level is closed (each item
                                         done and merged, failed, skipped, or held)
  skip RUN ITEM [--reason TEXT]          drop an item; its dependents become held. A done item can be dropped while
                                         its sha is not in the run branch, as when its merge conflicts
  stop RUN [--reason TEXT]               refuse claims until resume
  resume RUN --ack [--minutes N] [--transcript FILE]
                                         clear a stop, reset the breaker, add N minutes to the budget; the event
                                         keeps the stop it cleared; records this session's transcript as start
                                         does, when it is not recorded yet
  transcript RUN [--path FILE]           record the managing session's transcript (found as start does); refused
                                         when none is found; {path, recorded: false} when it is already recorded
  status RUN                             next, plus from and to (the first and last event's time), one entry per
                                         item with its send_backs (failing verdicts), last change, and notes, the
                                         answered questions, the notes on no item, and transcripts: [{at, path,
                                         exists}], the managing sessions' transcripts, oldest first
  list                                   every run: name, goal, stop, reached_user total (or error for a run that
                                         cannot be read)
  leftovers RUN --in REF                 read-only: every branch go-on/RUN/* in each repository of the run's items
                                         that is in git, with its work tree, whether that has uncommitted work,
                                         whether the tip is an ancestor of REF, and offer (contained and clean);
                                         writes nothing; a squash merge reads as not contained, the safe side. In
                                         a repository where REF is no commit, contained is null and nothing is
                                         offered; refused only when REF resolves in none
  plan --tickets DIR [--only ID ...]     read-only, no run: print a draft of the plan's items from the ticket
                                         files in DIR (see Tickets); --only keeps the named ids and refuses one
                                         that matches no ticket

Tickets: `plan` reads each *.md file of DIR (no subfolders, no hidden files) in name order, in the shape of
templates/ticket.md, and prints {items, missing_check, checks_to_confirm, skipped, unresolved_blockers,
blocker_conditions, ignored, suggestions}. Only lines at the left edge outside ``` fences count. A ticket is a file
with a `# ` heading and a `Status:` line; any other .md file goes to ignored with the reason. id is the file stem
with each run of characters an id may not hold turned into '-' (accents dropped, ends trimmed); two files with one
id, or the id final, are refused. title is the heading less a leading `Ticket <NN>:`. Only `Status: todo` (any case,
spaces folded) makes an item; any other status, or a second `Status:` line, is skipped with the reason. check is the
text of the one `Check:` line, less one pair of backticks around the whole of it; no such line, two of them, an empty
one, or the template's <placeholder> give null and list the id in missing_check (the item stays, so `after` does not
dangle). Every check taken from a ticket is listed in checks_to_confirm as {id, file}: a command nobody in the run
wrote, for the user to see before anything runs it. A bullet (`- ` or `* `) under `## Blocked by` is a blocker. It
names a ticket only as a bare `NN` or `#NN` (the number of the heading `Ticket <NN>:`; 7 equals 07) or as an id or
file stem, either as the whole bullet or as the first word (less a trailing , ; : or .) of the template's form
`<NN> deployed to <env>, ...`, where `deployed to` follows that word. A blocker that names an item becomes `after`;
one that names a ticket with `Status: done` is dropped; a `deployed to` one also goes to blocker_conditions as
{blocker, ticket, reason}, since the merge alone does not meet the rest of the line. Every other blocker goes to
unresolved_blockers as {blocker, reason}: it names no ticket (or does not start with one), several, the ticket
itself, a ticket not done, or an item left out by --only, or it is other prose whose first word looks like a ticket
(a number, #NN, or an id) but is not the `deployed to` form (`2 weeks of soak`), so the user is asked. Items hold id,
title, check, and after only: dir, judge, class, model, and effort are for the manager to add; no check is taken
from prose. suggestions maps an item's id to {model, effort} from its one `Model:` and `Effort:` line each (none,
empty, a <placeholder>, or two lines give null; an item with both null is left out): for the manager to show
beside the row's model and effort, never a row value.

Checks: when the item's dir is in a git work tree, the attached work tree must still be one of the same repository,
with no uncommitted changes to tracked files, and its HEAD must descend from the attempt's start commit;
the receipt keeps that sha and the worker. Untracked files anywhere in the work
tree are refused, by name, unless --untracked-ok says they are caches or build output; the receipt lists them. A dir
below the top of its repository runs the check at the same place in the work tree. When the item's dir is outside
git, the check runs in that dir and sha is null. The final check runs in DIR: on the run branch when items are in
git, in any dir when none is; uncommitted tracked changes are refused there too, and sha is kept when DIR is in git.
While a check runs, a second check of the same attempt (or of final) is refused. The check runs in its own process
group and ends when its shell does; what it left running is killed then, on a time out, and when this script gets
Ctrl-C or SIGTERM. Nothing is written when HEAD moved
or the tree changed while the check ran, when the attempt stopped running, or when the final check is no longer due
(a question opened meanwhile).

Dispatch: before the claim, writing nothing, it refuses an unknown item, notes it cannot read, --fresh with --from or
--base, and for an item in git a missing run branch, a branch go-on/RUN/<item>-<n> that exists, and a work tree path
that exists (an empty folder aside) or git lists. When the item's latest rejected attempt was rejected at a sha, no
later attempt that was not released has a sha of its own, every later attempt (released ones too) started from that
sha or from a commit that holds it (a later --fresh, or a --from without it, ends the keeping), and neither --from,
--base, nor --fresh is given, the retry keeps that work: --from is that sha, or the commit the latest of those later
attempts started at, and --base that attempt's base (refused if the commit is gone), and the output's kept names the
attempt (else null); --fresh starts from the run branch's tip instead. Then it claims as `claim` does and runs `git
worktree add -b <branch> <path> <start>`. <path> is --worktree, else git.worktree.dir of the settings in effect in the
item's dir when git.worktree.use is not never, else ../{repo}-worktrees/{branch}; both from the main checkout,
{branch} with '/' as '-'. --setup, else the plan's worktree_setup, runs at the top of the new work tree, killed with
its process group after 600 seconds. The brief is templates/go-on-brief.md filled into briefs/<attempt>.md: class,
model, and effort from the plan row, model and effort from --model and --effort when given (this attempt only, the
row stays; refused before the claim when empty or without --change, which says why); NOTES holds --change, then, after a
rejection, "Fix every finding in <file>" of the last rejected attempt when its work is in the new tree (the start
commit descends from it, or the item is outside git), else that the attempt was rejected, its work is not in this
tree, and where its findings are, then the run notes (--notes FILE, else notes.md in the run's dir); KEPT is there
when --from or --base was given or work was kept. It prints attempt, item, base, start, branch, worktree, setup (the
command run, or null), brief, fill (the <slots> left for the manager), description (`implementer: <item>`, the
worker's name), and kept. If the work tree, the setup, or the brief fails, or a SIGTERM or Ctrl-C comes, it kills the
process group of the setup or of `git worktree add` (its hooks too), removes the work tree git lists at the path and
then the folder (from the moment the add started; one it cannot remove is named under kept:), deletes the branch
unless it holds a commit, releases the attempt (no attempt or breaker point spent) dated at the failure, or at the
run's last event if one was written meanwhile, and prints "failed: ..." and exits 1 (143 on SIGTERM); if that release
fails too, it says the attempt may still be reserved and prints, shell-quoted, the release command to run.
--no-worktree adds no work tree and, for an item in git, puts `git switch -c <branch> <start>` and the setup in the
brief. Outside git: no work tree, no branch, no setup. The `git worktree add` of dispatch, and of mutate, is killed
after 600 seconds or limits.attempt_minutes, whichever is longer.

Mutation: `mutate` reads sha and cwd from the attempt's passing receipt and base from its claim, and lists
`git diff --name-status --no-renames -z base sha`. Tests (a tests/ or test/ folder, test_*.py, conftest.py, *_test.py,
*_test.go, *_spec.rb, *.spec|test.ts|tsx|js|jsx|mjs|cjs, and the folders __tests__, spec, e2e, testdata,
__snapshots__, fixtures) and docs (paths ending .md or .rst) are not code; the rest is. No code:
caught null, reason "no-code", nothing runs. Otherwise, in a detached copy at sha: --setup (if any) and the check
run once as a control (failing: caught null, reason "no-setup", or "timeout"; an item dir with no tracked file
at sha, or none left after the revert: reason "no-dir"; an item outside git: reason "no-git"); the copy is reset and cleaned of ignored files
(a stale __pycache__ would run the new code); the code files go back to base (added ones are removed);
--setup and the check run again (PYTHONPYCACHEPREFIX is dropped from their environment). A failed check sets
caught true and reports the exit code. A failing --setup is caught null, reason "setup-mutated". A check that
times out is caught null, reason "timeout". A check that exits 126 or 127 after the revert is caught null,
reason "no-command" (it could not run). It prints and writes mutations/<attempt>.json with attempt, sha,
base, reverted, exit, caught, last_line, reason, and line (for the reviewer's brief). A refusal after the receipt
is read is saved too (caught null, reason "refused: ..."). A non-hex sha or base exits 2 without saving a result.
An explicit rerun without --if-missing is refused while a mutate of the attempt runs. The copy is removed even
on SIGINT or SIGTERM; a second interrupt during removal does not skip the remaining steps. A failure while
removing it is a warning on stderr.

Attempts: a failed attempt counts toward limits.attempts and adds one to the breaker; a passed one resets the
breaker unless it already tripped (only resume clears a tripped breaker); a released one does neither, and a retry
after it needs no --change unless an earlier attempt failed or was rejected. A failing verdict ends the attempt
rejected, which neither counts toward limits.attempts nor touches the breaker; the item is ready again with the
findings in its reason. Each rejection that takes the item's count past limits.review_rounds (0 to 5) also opens a
question on the item, in the same call, which holds it until answered. A run whose plan has no review_rounds
(started before it existed) replays a failing verdict as a failed attempt.

Time: a check's event is dated when the check ends. Busy minutes are the union of the attempts' intervals (claim to
end, or now), each minus the windows in which an ask on its item was open (from ask to answer). An attempt's quiet
minutes run from its latest claim, attach, seen, or answer to an ask on its item, minus open-ask time since then; it
is overdue when they exceed limits.attempt_minutes, and never while an ask on its item is open. Writing verbs refuse
a --now earlier than the last event; next, status, and list accept any --now.

Stop: stopped (until resume), breaker (limits.breaker failed attempts in a row), budget (busy minutes reached
max_minutes plus resumed minutes), final (every item done or skipped, every done item merged, no question open, and
the final check pending), finished (nothing left to do; final reports passed, failed, blocked, or none). With no
item left to run, neither breaker nor budget stops the run. An open ask on an item that is done, failed, skipped, or
held no longer holds the run; a run-level open ask holds both final and finished.

Reached the user: `next` counts what the run put before the user, as far as the manager recorded it: every ask by
kind, answered or not (an ask recorded before kinds existed is a question), and every budget or breaker stop: those
a resume cleared (each resume keeps the stop it cleared; one recorded before that counts no stop) and the current
one. The resume that answers a stop is not counted again. What the manager never recorded is not counted.
"""

import argparse
from contextlib import contextmanager
from datetime import datetime, timedelta
import importlib.util
import json
import locale
import os
from pathlib import Path
import re
import selectors
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unicodedata

try:
    import fcntl
except ImportError:
    fcntl = None

NAME = re.compile(r"[a-z0-9][a-z0-9-]*")
SESSION_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]*")
ITEM_ID = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9_-]|\.(?!\.))*")  # names a branch: no leading dot, no ".."
TOP_KEYS = ("goal", "items", "allow", "limits", "final_check", "worktree_setup")
ITEM_KEYS = ("id", "title", "dir", "check", "after", "judge", "class", "model", "effort")
ALLOW = ("commit", "push", "pr")
LIMITS = {  # key: (low, high or None, default or None when required)
    "max_minutes": (1, None, None), "parallel": (1, 8, 2), "attempts": (1, 3, 2),
    "attempt_minutes": (1, None, 60), "breaker": (1, 10, 3), "review_rounds": (0, 5, 2),
}
HEX = re.compile(r"[0-9a-f]{7,64}")
FINDINGS_MAX = 4000  # characters of a --findings file a verdict event keeps
TEST_PATH = re.compile(r"(^|/)(tests?|__tests__|spec|e2e|testdata|__snapshots__|fixtures)/|(^|/)(test_[^/]*|conftest)\.py$"
                       r"|_test\.(py|go)$|_spec\.rb$|\.(spec|test)\.(ts|tsx|js|jsx|mjs|cjs)$")
DOC_SUFFIXES = (".md", ".rst")
ASK_KINDS = ("question", "confirmation")
LEVEL_RESULT = re.compile(r"dependency level (\d+) (on track|drift noted|checked by the user|merged nothing) at \S")
LINE_SUFFIX = re.compile(r"(.+):(\d+)")
STATES = ("done", "failed", "skipped", "held", "ready", "running", "judging", "waiting", "needs-user")
TERMINAL = ("done", "skipped", "failed", "held")


class Refused(Exception):
    """A request that would make the record wrong; nothing was written."""
    code, label = 1, "refused"


class Failed(Refused):
    """A dispatch that failed after its claim; what it made is undone and the attempt released."""
    label = "failed"


class Forged(Refused):
    """A value that ends up in a git command line is not what it must be (exit 2)."""
    code = 2


def default_dir() -> Path:
    base = os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state"
    return Path(base) / "jsmd" / "go-on"


def stamp(moment: datetime) -> str:
    return moment.isoformat(timespec="seconds")


def is_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def is_text(value) -> bool:
    return isinstance(value, str) and value.strip() != ""


def find_cycle(graph: dict) -> list | None:
    marks, path = {}, []

    def visit(node):
        marks[node] = "open"
        path.append(node)
        for dep in graph[node]:
            if marks.get(dep) == "open":
                return path[path.index(dep):] + [dep]
            if dep not in marks:
                found = visit(dep)
                if found:
                    return found
        marks[node] = "closed"
        path.pop()
        return None

    for node in graph:
        if node not in marks:
            found = visit(node)
            if found:
                return found
    return None


def check_plan(plan) -> list[str]:
    if not isinstance(plan, dict):
        return ["the plan must be a JSON object"]
    errors = []
    extra = sorted(set(plan) - set(TOP_KEYS))
    if extra:
        errors.append(f"unknown top-level key(s): {', '.join(extra)}")
    if not is_text(plan.get("goal")):
        errors.append("goal: required one-line text")
    items = plan.get("items")
    if not isinstance(items, list) or not items:
        errors.append("items: at least one item")
        items = []
    ids, afters = [], {}
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            errors.append(f"item #{index + 1}: must be an object")
            continue
        label = item["id"] if is_text(item.get("id")) else f"#{index + 1}"
        extra = sorted(set(item) - set(ITEM_KEYS))
        if extra:
            errors.append(f"item {label}: unknown key(s): {', '.join(extra)}")
        iid = item.get("id")
        if not isinstance(iid, str) or not ITEM_ID.fullmatch(iid):
            errors.append(f"item {label}: id must be letters, digits, '.', '_', or '-', start with a letter or digit, "
                          f"and hold no '..': it names a branch (owner/repo#12 becomes owner-repo-12)")
        elif iid == "final":
            errors.append(f"item {label}: the id 'final' is reserved for the final check")
        elif iid in ids:
            errors.append(f"item {label}: duplicate id")
        else:
            ids.append(iid)
        for key in ("title", "dir", "check"):
            if not is_text(item.get(key)):
                why = ": a task without a check cannot be verified" if key == "check" else ""
                errors.append(f"item {label}: {key} is required{why}")
            elif key == "dir" and "\0" in item[key]:
                errors.append(f"item {label}: dir cannot hold a NUL character")
        for key in ("judge", "class", "model", "effort"):
            if item.get(key) is not None and not isinstance(item[key], str):
                errors.append(f"item {label}: {key} must be text")
        after = item.get("after")
        after = [] if after is None else after
        if not isinstance(after, list) or not all(isinstance(dep, str) for dep in after):
            errors.append(f"item {label}: after must be a list of ids")
        else:
            afters[label] = after
    for label, after in afters.items():
        for dep in after:
            if dep not in ids:
                errors.append(f"item {label}: after names unknown id {dep!r}")
    if not errors:
        cycle = find_cycle({item["id"]: item.get("after") or [] for item in items})
        if cycle:
            errors.append("dependency cycle: " + " -> ".join(cycle))
    allow = plan.get("allow", ["commit"])
    if not isinstance(allow, list) or any(entry not in ALLOW for entry in allow):
        errors.append("allow: only commit, push, pr")
    limits = plan.get("limits")
    if not isinstance(limits, dict):
        errors.append("limits: required, with at least max_minutes")
    else:
        extra = sorted(set(limits) - set(LIMITS))
        if extra:
            errors.append(f"limits: unknown key(s): {', '.join(extra)}")
        for key, (low, high, default) in LIMITS.items():
            if key not in limits and default is not None:
                continue
            value = limits.get(key)
            if not is_int(value) or value < low or (high is not None and value > high):
                wanted = f"an integer from {low} to {high}" if high else "a positive integer"
                errors.append(f"limits.{key}: {wanted}")
    if plan.get("final_check") is not None and not is_text(plan["final_check"]):
        errors.append("final_check: a shell command, or leave it out")
    if plan.get("worktree_setup") is not None and not is_text(plan["worktree_setup"]):
        errors.append("worktree_setup: a shell command, or leave it out")
    return errors


def normalize(plan: dict) -> dict:
    items = [{key: item.get(key) for key in ITEM_KEYS} for item in plan["items"]]
    for item in items:
        item["after"] = item["after"] or []
    limits = {key: plan["limits"].get(key, default) for key, (_, _, default) in LIMITS.items()}
    return {"goal": plan["goal"], "items": items, "allow": plan.get("allow", ["commit"]), "limits": limits,
            "final_check": plan.get("final_check"), "worktree_setup": plan.get("worktree_setup")}


def merge(spans: list[tuple]) -> list[tuple]:
    """Sorted, non-overlapping union of (begin, end) spans."""
    merged = []
    for begin, end in sorted(spans):
        if merged and begin <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((begin, end))
    return merged


def cut_out(begin, end, holes: list[tuple]) -> list[tuple]:
    """The parts of [begin, end] outside holes (sorted, non-overlapping, inside [begin, end])."""
    pieces, cursor = [], begin
    for low, high in holes:
        if low > cursor:
            pieces.append((cursor, low))
        cursor = max(cursor, high)
    if cursor < end:
        pieces.append((cursor, end))
    return pieces


def session_transcript(given: Path | None) -> str | None:
    """The managing session's transcript: --transcript/--path when given (it must exist), else Claude Code's, found by
    the exact CLAUDE_CODE_SESSION_ID under $CLAUDE_CONFIG_DIR (default ~/.claude)/projects; None when neither."""
    if given is not None:
        path = given.expanduser().resolve()
        if not path.is_file():
            raise Refused(f"{given}: no such file")
        return str(path)
    sid = os.environ.get("CLAUDE_CODE_SESSION_ID", "")
    if not SESSION_ID.fullmatch(sid):
        return None
    root = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude").expanduser() / "projects"
    found = [path for path in root.glob(f"*/{sid}.jsonl") if path.is_file()]
    return str(found[0].resolve()) if len(found) == 1 else None


class Run:
    def __init__(self, root: Path, name: str):
        if not NAME.fullmatch(name):
            raise Refused(f"run name {name!r} must be lowercase letters, digits, and hyphens")
        self.name, self.dir = name, root / name

    def plan(self) -> dict:
        path = self.dir / "plan.json"
        if not path.is_file():
            raise Refused(f"no run {self.name!r} (start it first)")
        try:
            plan = json.loads(path.read_text(encoding="utf-8"))
        except OSError as error:
            raise Refused(f"cannot read {path}: {error}") from None
        except ValueError as error:
            raise Refused(f"{path} is not valid JSON ({error}); repair it by hand") from None
        if not isinstance(plan, dict) or any(key not in plan for key in ("goal", "items", "limits")):
            raise Refused(f"{path} is not a go-on plan (needs goal, items, limits); repair it by hand")
        return plan

    def events(self) -> list[tuple[int, object]]:
        """Each event with its line number in events.jsonl."""
        path = self.dir / "events.jsonl"
        if not path.exists():
            return []
        lines = path.read_bytes().split(b"\n")
        torn = lines.pop()  # what follows the last newline: empty unless an append was cut short
        events = []
        for number, line in enumerate(lines, 1):
            if line.strip():
                try:
                    events.append((number, json.loads(line.decode("utf-8"))))
                except ValueError:
                    raise Refused(f"{path} line {number} is not JSON; repair it by hand") from None
        if torn.strip():
            try:
                events.append((len(lines) + 1, json.loads(torn.decode("utf-8"))))
            except ValueError:
                pass  # a crash during an append; the next append cuts it off
        return events

    def append(self, now: datetime, event: str, fields: dict) -> None:
        """Add one event; call it under the lock."""
        line = json.dumps({"at": stamp(now), "event": event, **fields}, ensure_ascii=False) + "\n"
        with (self.dir / "events.jsonl").open("a+b") as handle:
            handle.seek(0)
            data = handle.read()
            if data and not data.endswith(b"\n"):
                cut = data.rfind(b"\n") + 1
                try:
                    json.loads(data[cut:].decode("utf-8"))
                    handle.write(b"\n")
                except ValueError:
                    handle.truncate(cut)
            handle.write(line.encode("utf-8"))

    @contextmanager
    def lock(self):
        if fcntl is None:
            yield
            return
        with (self.dir / ".lock").open("a") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            yield

    def state(self, plan: dict, now: datetime) -> "State":
        return State(plan, self.events(), now, self.dir)


class State:
    """The run as its events left it, at time `now`."""

    def __init__(self, plan: dict, events: list[tuple[int, object]], now: datetime, where: Path | None = None):
        self.plan, self.now, self.limits, self.where = plan, now, plan["limits"], where
        self.review_rounds = self.limits.get("review_rounds")  # None: a plan from before rejected attempts
        self.items = {item["id"]: item for item in plan["items"]}
        self.attempts, self.tries = {}, {iid: [] for iid in self.items}
        self.send_backs = {iid: 0 for iid in self.items}  # failing verdicts, in old runs and new
        self.skips, self.asks, self.finals, self.merged = {}, {}, [], {}
        self.notes, self.cleared = [], []  # cleared: the stop each resume cleared (None when not recorded)
        self.transcripts = []  # the managing sessions' transcripts, oldest first
        self.stopped, self.breaker, self.extra, self.claims, self.first, self.last = None, 0, 0, 0, None, None
        self.tripped = False
        self.depth = {}
        self.conditioned = []  # items held only by a condition, in plan order
        for iid in self.items:
            self.level_of(iid)
        for number, event in events:
            try:
                self.apply(event)
            except (AttributeError, KeyError, TypeError, ValueError):
                path = where / "events.jsonl" if where else "events.jsonl"
                raise Refused(f"{path} line {number} is not a go-on event; repair it by hand") from None
        self.states = {}
        for iid in self.items:
            self.item_state(iid)

    def end(self, attempt: dict, state: str, at: datetime, reason: str | None = None) -> None:
        """Rejected and released attempts neither add to nor reset the breaker."""
        attempt.update(state=state, ended=at, reason=reason)
        if state == "failed":
            self.breaker += 1
            self.tripped = self.tripped or self.breaker >= self.limits["breaker"]
        elif state == "passed" and not self.tripped:
            self.breaker = 0

    def apply(self, event: dict) -> None:
        at, kind = datetime.fromisoformat(event["at"]), event["event"]
        text = {"ask": "text", "answer": "text", "note": "text", "transcript": "path"}.get(kind)
        if at.tzinfo is None or text and not isinstance(event[text], str):
            raise ValueError("a time with no offset, or no text")  # both would fail later, outside the replay
        self.first, self.last = self.first or at, at
        attempt = self.attempts.get(event.get("attempt"))
        if kind == "claim":
            base = event.get("base")
            attempt = {"attempt": event["attempt"], "item": event["item"], "n": event["n"], "state": "running",
                       "worker": None, "claimed": at, "contact": at, "ended": None, "reason": None,
                       "receipt": None, "sha": None, "base": base, "start": event.get("start", base),
                       "change": event.get("change"), "worktree": None, "findings": None}
            self.attempts[attempt["attempt"]] = attempt
            self.tries[event["item"]].append(attempt)
            self.claims += 1
        elif kind == "attach":
            attempt.update(worker=event["worker"], worktree=event.get("worktree"), contact=at)
        elif kind == "seen":
            attempt["contact"] = at
        elif kind == "check" and event["attempt"] == "final":
            self.finals.append(event["pass"])
        elif kind == "check":
            attempt.update(sha=event["sha"], receipt=event["receipt"])
            if not event["pass"]:
                self.end(attempt, "failed", at, f"check exit {event['exit']}")
            elif self.items[attempt["item"]].get("judge"):
                attempt["state"] = "judging"
            else:
                self.end(attempt, "passed", at)
        elif kind == "verdict":
            if event.get("findings"):  # a passing verdict may carry findings too
                attempt.update(findings=event["findings"], findings_file=event.get("findings_file"))
            if event["pass"]:
                self.end(attempt, "passed", at)
            else:
                reason = f"judge: {event.get('note') or 'failed'}"
                if event.get("findings"):
                    reason += f"; findings: {event.get('findings_file')}"
                self.send_backs[attempt["item"]] += 1
                self.end(attempt, "failed" if self.review_rounds is None else "rejected", at, reason)
        elif kind == "fail":
            self.end(attempt, "failed", at, event["reason"])
        elif kind == "release":
            self.end(attempt, "released", at, event["reason"])
        elif kind == "ask":
            if event.get("item") is not None:
                self.items[event["item"]]  # pending_asks reads its state after the replay
            self.asks[event["q"]] = {"q": event["q"], "item": event.get("item"), "text": event["text"],
                                     "kind": event.get("kind") or "question", "since": event["at"], "opened": at,
                                     "answer": None, "answered": None, "level": event.get("level")}
        elif kind == "answer":
            self.asks[event["q"]].update(answer=event["text"], answered=at)
        elif kind == "merged":
            self.merged[event["item"]] = event["into"]
        elif kind == "skip":
            self.skips[event["item"]] = event.get("reason")
        elif kind == "stop":
            self.stopped = event.get("reason") or "stopped"
        elif kind == "resume":
            self.stopped, self.breaker, self.tripped = None, 0, False
            self.extra += event.get("minutes") or 0
            self.cleared.append(event.get("was"))
        elif kind == "transcript":
            self.transcripts.append({"at": event["at"], "path": event["path"]})
        elif kind == "note":
            self.notes.append({"at": event["at"], "item": event.get("item"), "text": event["text"],
                               "path": event.get("path")})

    def level_of(self, iid: str) -> int:
        """An item's dependency level: 0 with no `after`, else 1 + the highest level among its `after` items."""
        if iid not in self.depth:
            after = self.items[iid]["after"]
            self.depth[iid] = 1 + max(self.level_of(dep) for dep in after) if after else 0
        return self.depth[iid]

    def checked_levels(self) -> set[int]:
        """Dependency levels with a result note on no item: on track, drift noted, checked by the user, merged
        nothing."""
        return {int(found.group(1)) for note in self.notes if note["item"] is None
                for found in [LEVEL_RESULT.match(note["text"])] if found}

    def open_items(self, level: int) -> list[str]:
        """The items of a dependency level that keep it from being closed: not done, failed, skipped, or held, or
        done in git and not merged into the run branch."""
        return [iid for iid, depth in self.depth.items() if depth == level
                and (self.states[iid][0] not in TERMINAL
                     or self.states[iid][0] == "done" and (self.passed(iid) or {}).get("sha")
                     and iid not in self.merged)]

    def gate(self, iid: str) -> str | None:
        """Why a ready item may not be dispatched yet: an open ask on a dependency level, a lower level with no result
        note, or a condition noted on it and not met. None when nothing holds it."""
        drift = next((q for q in self.open_asks() if q.get("level") is not None), None)
        if drift:
            return f"waiting for the user on {drift['q']} (dependency level {drift['level']})"
        checked = self.checked_levels()
        unchecked = [n for n in range(self.level_of(iid)) if n not in checked]
        if unchecked:
            return f"waiting for the dependency level {unchecked[0]} check"
        if self.unmet(iid):
            self.conditioned.append(iid)
            return f"waiting for a condition: {self.unmet(iid)[0]}"
        return None

    def noted(self, iid: str, prefix: str) -> list[str]:
        return [note["text"][len(prefix):].strip() for note in self.notes
                if note["item"] == iid and note["text"].startswith(prefix)]

    def unmet(self, iid: str) -> list[str]:
        """The lines of an item's `condition:` notes that no `condition met:` note on it repeats word for word."""
        met = self.noted(iid, "condition met:")
        return [line for line in dict.fromkeys(self.noted(iid, "condition:")) if line not in met]

    def open_asks(self, iid=False) -> list[dict]:
        return [q for q in self.asks.values() if q["answer"] is None and (iid is False or q["item"] == iid)]

    def pending_asks(self) -> list[dict]:
        """Open asks that still hold something: run-level ones, and those on items not yet terminal."""
        return [q for q in self.open_asks() if q["item"] is None or self.states[q["item"]][0] not in TERMINAL]

    def passed(self, iid: str) -> dict | None:
        return next((a for a in self.tries[iid] if a["state"] == "passed"), None)

    def unmerged(self) -> list[dict]:
        """Done items whose sha is not yet recorded in the run branch (items outside git have none to merge)."""
        found = []
        for iid in self.items:
            attempt = self.passed(iid)
            if attempt and attempt["sha"] and iid not in self.merged and iid not in self.skips:
                found.append({"item": iid, "sha": attempt["sha"], "dir": self.items[iid]["dir"]})
        return found

    def item_state(self, iid: str) -> tuple:
        if iid in self.states:
            return self.states[iid]
        tries = self.tries[iid]
        counted = [a for a in tries if a["state"] not in ("released", "rejected")]
        failures = [a["reason"] for a in tries if a["state"] in ("failed", "rejected")]
        last_failure = failures[-1] if failures else None
        live = [a["state"] for a in tries if a["state"] in ("running", "judging")]
        asks = self.open_asks(iid)
        if iid in self.skips:
            result = ("skipped", self.skips[iid] or "skipped")
        elif any(a["state"] == "passed" for a in tries):
            result = ("done", None)
        elif counted and counted[-1]["state"] == "failed" and len(counted) >= self.limits["attempts"]:
            result = ("failed", last_failure)
        elif live:
            result = (live[0], None)
        else:
            blocker = next((dep for dep in self.items[iid]["after"]
                            if self.item_state(dep)[0] in ("failed", "skipped", "held")), None)
            if blocker:
                result = ("held", f"held by {blocker} ({self.item_state(blocker)[0]})")
            elif all(self.item_state(dep)[0] == "done" for dep in self.items[iid]["after"]) and not asks:
                loose = [dep for dep in self.items[iid]["after"]
                         if (self.passed(dep) or {}).get("sha") and dep not in self.merged]
                gate = None if loose else self.gate(iid)
                result = (("waiting", f"waiting for {loose[0]} to be merged into the run branch") if loose
                          else ("waiting", gate) if gate else ("ready", last_failure))
            elif asks:
                result = ("needs-user", f"{asks[0]['q']}: {asks[0]['text']}")
            else:
                result = ("waiting", last_failure)
        self.states[iid] = result
        return result

    def live(self, state: str) -> list[dict]:
        return [a for a in self.attempts.values() if a["state"] == state]

    def ask_windows(self, iid: str, begin: datetime, end: datetime) -> list[tuple]:
        """The parts of [begin, end] during which an ask on item iid was open."""
        spans = []
        for q in self.asks.values():
            if q["item"] == iid:
                low, high = max(begin, q["opened"]), min(end, q["answered"] or self.now)
                if low < high:
                    spans.append((low, high))
        return merge(spans)

    def busy_minutes(self) -> float:
        pieces = []
        for attempt in self.attempts.values():
            begin = attempt["claimed"]
            end = max(begin, attempt["ended"] or self.now)
            pieces += cut_out(begin, end, self.ask_windows(attempt["item"], begin, end))
        return sum((high - low).total_seconds() for low, high in merge(pieces)) / 60

    def quiet_seconds(self, attempt: dict) -> float:
        answers = [q["answered"] for q in self.asks.values()
                   if q["item"] == attempt["item"] and q["answered"] and q["answered"] <= self.now]
        last = max([attempt["contact"], *answers])
        end = max(last, self.now)
        held = sum((high - low).total_seconds() for low, high in self.ask_windows(attempt["item"], last, end))
        return max(0.0, (end - last).total_seconds() - held)

    def budget(self) -> int:
        return self.limits["max_minutes"] + self.extra

    def final(self) -> str:
        if not self.plan.get("final_check"):
            return "none"
        if not self.finals:
            blocked = any(state in ("failed", "held") for state, _ in self.states.values())
            return "blocked" if blocked else "pending"
        return "passed" if self.finals[-1] else "failed"

    def stop(self) -> str | None:
        states = [state for state, _ in self.states.values()]
        if self.stopped:
            return "stopped"
        if all(s in TERMINAL for s in states):  # before the limits: with nothing left to run, no minutes are missing
            if self.pending_asks() or self.unmerged():
                return None
            return "final" if self.final() == "pending" else "finished"
        if self.tripped:
            return "breaker"
        if self.busy_minutes() >= self.budget():
            return "budget"
        return None

    def reached_user(self, stop: str | None) -> dict:
        """What the run put before the user, as recorded: asks by kind, and the budget and breaker stops."""
        kinds = [q["kind"] for q in self.asks.values()]
        stops = self.cleared + [stop]
        counts = {"questions": kinds.count("question"), "confirmations": kinds.count("confirmation"),
                  "budget_stops": stops.count("budget"), "breaker_stops": stops.count("breaker")}
        return {**counts, "total": sum(counts.values())}

    def next(self, name: str) -> dict:
        stop = self.stop()
        ready = [] if stop == "finished" else [iid for iid, (s, _) in self.states.items() if s == "ready"]
        running, judging, asks = self.live("running"), self.live("judging"), self.pending_asks()
        counts = {state: 0 for state in STATES}
        for state, _ in self.states.values():
            counts[state] += 1
        rows = []
        for attempt in running:
            seconds = max(0.0, (self.now - attempt["claimed"]).total_seconds())
            quiet = self.quiet_seconds(attempt)
            overdue = not self.open_asks(attempt["item"]) and quiet > self.limits["attempt_minutes"] * 60
            rows.append({"attempt": attempt["attempt"], "item": attempt["item"], "worker": attempt["worker"],
                         "minutes": int(seconds // 60), "quiet": int(quiet // 60), "overdue": overdue})
        last_attempts = {iid: {key: attempts[-1][key] for key in ("attempt", "base", "sha", "receipt", "reason", "findings")}
                         for iid, attempts in self.tries.items() if attempts}
        return {
            "run": name, "dir": str(self.where) if self.where else None, "goal": self.plan["goal"], "stop": stop,
            "pause": "waiting_user" if asks and not (ready or running or judging) else None,
            "ready": ready, "slots": max(0, self.limits["parallel"] - len(running) - len(judging)),
            "running": rows, "judging": [a["attempt"] for a in judging], "merge": self.unmerged(),
            "last_attempts": last_attempts,
            "conditions": [{"item": iid, "lines": self.unmet(iid),
                            "asked": [line for line in self.unmet(iid) if line in self.noted(iid, "condition wait:")]}
                           for iid in self.conditioned],
            "asks": [{"q": q["q"], "item": q["item"], "level": q.get("level"), "kind": q["kind"], "text": q["text"],
                      "since": q["since"]}
                     for q in asks],
            "counts": counts, "final": self.final(),
            "used": {"busy_minutes": int(self.busy_minutes()), "budget_minutes": self.budget(), "claims": self.claims,
                     "breaker": self.breaker, "breaker_max": self.limits["breaker"]},
            "reached_user": self.reached_user(stop),
        }

    def status(self, name: str) -> dict:
        rows = []
        for iid, (state, reason) in self.states.items():
            last = self.tries[iid][-1] if self.tries[iid] else {}
            row = {"id": iid, "title": self.items[iid]["title"], "state": state, "attempts": len(self.tries[iid]),
                   "attempt": last.get("attempt"), "worker": last.get("worker"), "receipt": last.get("receipt"),
                   "base": last.get("base"), "sha": last.get("sha"), "reason": reason,
                   "send_backs": self.send_backs[iid]}
            if last.get("change"):
                row["change"] = last["change"]
            notes = self.notes_on(iid)
            if notes:
                row["notes"] = notes
            rows.append(row)
        answered = [{"q": q["q"], "item": q["item"], "level": q.get("level"), "kind": q["kind"], "text": q["text"],
                     "answer": q["answer"]}
                    for q in self.asks.values() if q["answer"] is not None]
        window = {"from": stamp(self.first) if self.first else None, "to": stamp(self.last) if self.last else None}
        transcripts = [{**t, "exists": Path(t["path"]).is_file()} for t in self.transcripts]
        return {**self.next(name), **window, "items": rows, "answered": answered, "notes": self.notes_on(None),
                "transcripts": transcripts}

    def notes_on(self, iid: str | None) -> list[dict]:
        """The notes on item iid (None: on no item), oldest first."""
        return [{"at": n["at"], "text": n["text"], "path": n["path"]} for n in self.notes if n["item"] == iid]

    def attempt(self, attempt: str, *allowed: str) -> dict:
        found = self.attempts.get(attempt)
        if not found:
            raise Refused(f"no attempt {attempt!r} in this run")
        if found["state"] not in allowed:
            raise Refused(f"attempt {attempt} is {found['state']}, not {' or '.join(allowed)}")
        return found

    def item(self, iid: str) -> dict:
        if iid not in self.items:
            raise Refused(f"no item {iid!r} in the plan (items: {', '.join(self.items)})")
        return self.items[iid]

    def forward(self) -> None:
        """Refuse to write an event dated before the last one."""
        if self.last is not None and self.now < self.last:
            raise Refused(f"time cannot run backwards: --now {stamp(self.now)} is before the last event "
                          f"({stamp(self.last)})")


def git(cwd: Path, *args: str, env: dict | None = None):
    try:
        return subprocess.run(["git", *args], cwd=cwd, env=env, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return None


def in_work_tree(path: Path) -> bool:
    """Whether a folder is in a git work tree. It is outside git only when git says it is in no repository, or when git
    did not run and no folder above holds a .git; any other failure is refused with git's message."""
    inside = git(path, "rev-parse", "--is-inside-work-tree", env={**os.environ, "LC_ALL": "C"})  # git in English
    if inside is None:
        if any(os.path.lexists(folder / ".git") for folder in (path, *path.parents)):
            raise Refused(f"git did not run in {path}, which is in a repository")
        return False
    if inside.returncode == 0:
        return inside.stdout.strip() == "true"
    if any(line.lower().startswith("fatal: not a git repository (or any ") for line in inside.stderr.splitlines()):
        return False  # "not a git repository: <path>" is another case: a work tree whose repository is gone
    raise Refused(f"git cannot read the repository at {path}: {' '.join(inside.stderr.split())[:500]}")


def common_dir(path: Path) -> Path | None:
    """The repository shared by every work tree of it (the main .git directory)."""
    found = git(path, "rev-parse", "--path-format=absolute", "--git-common-dir")
    if found is None or found.returncode != 0:
        found = git(path, "rev-parse", "--git-common-dir")
    if found is None or found.returncode != 0 or not found.stdout.strip():
        return None
    return (path / found.stdout.strip().splitlines()[-1]).resolve()


def head_of(path: Path) -> str | None:
    head = git(path, "rev-parse", "HEAD")
    return head.stdout.strip() if head is not None and head.returncode == 0 else None


def top_of(path: Path) -> Path | None:
    top = git(path, "rev-parse", "--show-toplevel")
    return Path(top.stdout.strip()).resolve() if top is not None and top.returncode == 0 else None


def commit_of(path: Path, ref: str) -> str | None:
    found = git(path, "rev-parse", "--verify", "--quiet", "--end-of-options", f"{ref}^{{commit}}")
    return found.stdout.strip() if found is not None and found.returncode == 0 else None


def builds_on(path: Path, base: str, sha: str) -> bool:
    found = git(path, "merge-base", "--is-ancestor", base, sha)
    return found is not None and found.returncode == 0


def item_path(item: dict) -> Path:
    try:
        expanded = Path(item["dir"]).expanduser()
    except (RuntimeError, UnicodeError):  # `~user` with no such user; UnicodeError: a name no user can have
        raise Refused(f"item {item['id']}: no home folder for {item['dir']!r}") from None
    except ValueError as error:
        raise Refused(f"item {item['id']}: dir {item['dir']!r} cannot be used ({error})") from None
    try:
        return expanded.resolve()
    except (ValueError, OSError, RuntimeError) as error:  # Python < 3.13 raises RuntimeError on a symlink loop
        raise Refused(f"item {item['id']}: dir {item['dir']!r} cannot be used ({error})") from None


def item_dir(item: dict) -> tuple[Path, bool]:
    """The item's dir, resolved, and whether it is inside a git work tree. Refuses a folder that does not exist and a
    repository git cannot read."""
    path = item_path(item)
    try:
        exists = path.is_dir()
    except (ValueError, OSError) as error:
        raise Refused(f"item {item['id']}: dir {path} cannot be used ({error})") from None
    if not exists:
        raise Refused(f"item {item['id']}: dir {path} is not an existing folder")
    try:
        return path, in_work_tree(path)
    except Refused as error:
        raise Refused(f"item {item['id']}: {error}") from None


def homes_in_git(items) -> list[tuple[str, Path]]:
    """The id and dir of each item in git; one whose folder is gone since the start is left out."""
    found = [(item["id"], *item_dir(item)) for item in items if item_path(item).is_dir()]
    return [(iid, home) for iid, home, in_git in found if in_git]


def head_sha(cwd: Path) -> str | None:
    """The commit under test, or None outside git. Refuses uncommitted changes to tracked files."""
    if not in_work_tree(cwd):
        return None
    status = git(cwd, "status", "--porcelain", "--untracked-files=no")
    if status is None or status.returncode != 0:
        raise Refused(f"cannot read git status in {cwd}")
    if status.stdout.strip():
        raise Refused(f"uncommitted changes in {cwd}: commit first")
    return head_of(cwd)


def untracked(cwd: Path) -> list[str]:
    """Untracked, not ignored files in the whole work tree of cwd, at most 20, for the receipt."""
    found = (git(cwd, "ls-files", "--others", "--exclude-standard", "--full-name", "--", ":/")
             if in_work_tree(cwd) else None)
    if found is None or found.returncode != 0:
        return []
    return found.stdout.splitlines()[:20]


def attempt_sha(item: dict, attempt: dict, cwd: Path) -> str | None:
    """Refuse a --cwd that does not hold new committed work for the item; return the sha under test."""
    home, in_git = item_dir(item)
    if not in_git:
        if cwd != home:
            raise Refused(f"--cwd must be {home} for an item outside git")
        return None
    theirs = common_dir(home)
    if theirs is None or not in_work_tree(cwd) or common_dir(cwd) != theirs:
        raise Refused(f"--cwd {cwd} is not a work tree of {home}")
    sha = head_sha(cwd)
    if sha is None:
        raise Refused(f"no commit in {cwd}")
    start = attempt["start"]
    if start is not None and sha == start:
        raise Refused(f"no commit since the claim in {cwd}")
    if start is not None and not builds_on(cwd, start, sha):
        label = "base" if start == attempt["base"] else "checkout start"
        raise Refused(f"HEAD {sha[:12]} in {cwd} does not build on the attempt's {label} {start[:12]}")
    return sha


def place_in(item: dict, top: Path) -> Path:
    """Where the item's check runs inside a work tree: the item's dir, at the same place below the top."""
    home, in_git = item_dir(item)
    if not in_git:
        return home
    root = top_of(home)
    return top / home.relative_to(root) if root is not None else top


def worktree_for(item: dict, given: Path | None) -> str:
    """The work tree an attempt of the item commits in, checked at attach."""
    home, in_git = item_dir(item)
    if not in_git:
        if given is not None and given.expanduser().resolve() != home:
            raise Refused(f"--worktree must be {home} for an item outside git")
        return str(home)
    if given is None:
        raise Refused(f"--worktree is required: {home} is in git, and the check runs where the worker commits")
    path = given.expanduser().resolve()
    if not path.is_dir() or not in_work_tree(path) or common_dir(path) != common_dir(home):
        raise Refused(f"--worktree {path} is not a work tree of {home}")
    if top_of(path) != path:
        raise Refused(f"--worktree {path} is not the top of its work tree ({top_of(path)})")
    return str(path)


def end_group(process: subprocess.Popen) -> None:
    """Kill what the check left running: on POSIX its whole process group, elsewhere the shell."""
    try:
        if os.name == "posix":
            os.killpg(process.pid, signal.SIGKILL)
        else:
            process.kill()
    except OSError:
        pass  # already gone


def wait_files(process: subprocess.Popen, files: list, timeout: int) -> tuple:
    """collect() off POSIX: the check writes to files, so it ends when its shell does, whatever it left running."""
    try:
        code = process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        code = "timeout"
    end_group(process)
    process.wait()
    parts = []
    for file in files:
        file.close()
        # a handle of its own: what still runs shares the writer's position; and only what is there by now
        with open(file.name, "rb") as reader:
            parts.append(reader.read(os.fstat(reader.fileno()).st_size))
        try:
            os.unlink(file.name)
        except OSError:
            pass  # Windows keeps a file that a process still holds
    return code, parts


def collect(process: subprocess.Popen, timeout: int) -> tuple:
    """Wait for a check's shell on POSIX, reading its two pipes meanwhile; return its exit code (or "timeout") and
    what each pipe gave. The check ends when its shell does: once the group is dead the pipes close at once, and
    one that a process outside the group still holds is read for a second more, then closed."""
    pipes = [process.stdout.fileno(), process.stderr.fileno()]
    chunks: dict[int, list] = {fd: [] for fd in pipes}
    reading = set(pipes)
    for fd in pipes:
        os.set_blocking(fd, False)

    watch = selectors.DefaultSelector()  # not select(): it refuses a descriptor past 1023
    for fd in pipes:
        watch.register(fd, selectors.EVENT_READ)

    def pump(wait: float) -> None:
        if not reading:
            time.sleep(wait)
            return
        for key, _ in watch.select(wait):
            try:
                chunk = os.read(key.fd, 65536)
            except BlockingIOError:
                continue
            if chunk:
                chunks[key.fd].append(chunk)
            else:
                reading.discard(key.fd)
                watch.unregister(key.fd)

    limit = time.monotonic() + timeout
    code = None
    while process.poll() is None:
        left = limit - time.monotonic()
        if left <= 0:
            code = "timeout"
            break
        pump(min(left, 0.05))
    end_group(process)
    process.wait()
    last = time.monotonic() + 1
    while reading and time.monotonic() < last:
        pump(0.05)
    watch.close()
    process.stdout.close()
    process.stderr.close()
    return process.returncode if code is None else code, [b"".join(chunks[fd]) for fd in pipes]


def execute(cmd: str, cwd: Path, timeout: int, env: dict | None = None) -> tuple:
    """Run a check command; return its exit code (or "timeout"), its output, and the seconds it took. The check
    runs in its own process group, killed when it ends or times out, so no test server outlives it."""
    begun = time.monotonic()
    posix = os.name == "posix"
    # elsewhere files, not pipes: reading a pipe there waits for everything that holds it
    streams = [subprocess.PIPE if posix else tempfile.NamedTemporaryFile(delete=False) for _ in range(2)]
    process = subprocess.Popen(cmd, shell=True, cwd=cwd, env=env, stdout=streams[0], stderr=streams[1],
                               start_new_session=posix)
    try:
        if posix:
            code, parts = collect(process, timeout)  # it kills the group itself
        else:
            code, parts = wait_files(process, streams, timeout)
    except BaseException:  # Ctrl-C, SIGTERM turned into SystemExit: nothing the check started may outlive us
        end_group(process)
        raise
    seconds = time.monotonic() - begun
    encoding = locale.getpreferredencoding(False)
    text = "".join(part.decode(encoding, "replace").replace("\r\n", "\n").replace("\r", "\n") for part in parts)
    return code, text, seconds


class Terminate:
    """A SIGTERM handler that raises SystemExit(143), so the signal takes the path Ctrl-C takes through the
    `except BaseException` blocks: the command's process group is killed, and dispatch undoes what it made. While
    `holding`, a SIGTERM only is remembered (in `number`), so the cleanup it would cut short runs to its end."""

    def __init__(self):
        self.number, self.holding = None, False

    def __call__(self, number, _frame):
        first = self.number is None
        self.number = self.number or number
        if first and not self.holding:
            sys.exit(128 + number)


@contextmanager
def sigterm_as_exit():
    """Install a Terminate for SIGTERM and put the previous handler back on the way out."""
    guard = Terminate()
    try:
        previous = signal.signal(signal.SIGTERM, guard)
    except ValueError:  # not the main thread: signals cannot be handled here
        yield guard
        return
    try:
        yield guard
    finally:
        signal.signal(signal.SIGTERM, previous)


@contextmanager
def check_lock(run: Run, name: str, what: str = "check", *, wait: bool = False):
    """Let one check (or mutate) of an attempt (or of final) run at a time; the OS drops the lock if the process
    dies."""
    if fcntl is None:
        yield
        return
    receipts = run.dir / "receipts"
    receipts.mkdir(exist_ok=True)
    lock = f"{name}.running" if what == "check" else f"{name}.{what}.running"
    with (receipts / lock).open("a") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX if wait else fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise Refused(f"a {what} of {name} is already running") from None
        yield


def final_ready(state: State) -> None:
    if not state.plan.get("final_check"):
        raise Refused("the plan has no final_check")
    open_items = [iid for iid, (s, _) in state.states.items() if s not in ("done", "skipped")]
    if open_items:
        raise Refused(f"the final check needs every item done or skipped; not yet: {', '.join(open_items)}")
    loose = [entry["item"] for entry in state.unmerged()]
    if loose:
        raise Refused(f"the final check needs every done item merged into the run branch; not yet: {', '.join(loose)}")
    asks = [q["q"] for q in state.pending_asks()]
    if asks:
        raise Refused(f"the final check waits for the open questions: {', '.join(asks)}")


def run_branch(name: str) -> str:
    return f"go-on/{name}/run"


def final_place(name: str, state: State, cwd: Path) -> None:
    """Refuse a final check away from the integrated result: when the plan has items in git, DIR must be a work
    tree on the run branch of one of their repositories, holding every item merged there."""
    homes = homes_in_git(state.items.values())
    if not homes:
        return
    branch = run_branch(name)
    if not in_work_tree(cwd):
        raise Refused(f"--cwd {cwd} is outside git; the final check runs in a work tree on {branch}")
    current = git(cwd, "symbolic-ref", "--quiet", "--short", "HEAD")
    if current is None or current.returncode != 0 or current.stdout.strip() != branch:
        raise Refused(f"--cwd {cwd} is not on {branch}; the final check runs on the run branch")
    mine = common_dir(cwd)
    here = [iid for iid, home in homes if common_dir(home) == mine]
    if not here:
        raise Refused(f"--cwd {cwd} is not a work tree of any item's repository")
    head = head_of(cwd)
    missing = [iid for iid in here if iid in state.merged and not builds_on(cwd, state.merged[iid], head)]
    if missing:
        raise Refused(f"HEAD of {cwd} does not hold the merged work of {', '.join(missing)}")


def worktrees(cwd: Path) -> list[dict]:
    """The work trees of cwd's repository (path, branch ref or None, locked), the main one first."""
    listed = git(cwd, "worktree", "list", "--porcelain")
    if listed is None or listed.returncode != 0:
        raise Refused(f"cannot list the work trees of {cwd}")
    trees = []
    for line in listed.stdout.splitlines():
        if line.startswith("worktree "):
            trees.append({"path": line[len("worktree "):], "branch": None, "locked": False})
        elif trees and line.startswith("branch "):
            trees[-1]["branch"] = line[len("branch "):]
        elif trees and (line == "locked" or line.startswith("locked ")):
            trees[-1]["locked"] = True
    return trees


def leftovers(name: str, plan: dict, ref: str) -> dict:
    """Every go-on/<run>/ branch of each repository the run's items live in; reads only. A repository where REF
    does not resolve lists its branches as not offered; REF must resolve in at least one."""
    branches, seen, homes = [], set(), []
    for _, home in homes_in_git(plan["items"]):
        common = common_dir(home)
        if common is None or common in seen:
            continue
        seen.add(common)
        homes.append((home, commit_of(home, ref)))
    if homes and all(target is None for _, target in homes):
        where = ", ".join(str(home) for home, _ in homes)
        raise Refused(f"--in {ref!r} is not a commit in the repository of {where}")
    for home, target in homes:
        trees = worktrees(home)
        listed = git(home, "for-each-ref", "--format=%(refname) %(objectname)", f"refs/heads/go-on/{name}/")
        if listed is None or listed.returncode != 0:
            raise Refused(f"cannot list the branches of {home}")
        for line in listed.stdout.splitlines():
            full, tip = line.split(" ")
            tree = next((one for one in trees if one["branch"] == full), None)
            where = Path(tree["path"]) if tree else None
            dirty = None
            if where is not None and where.is_dir():
                status = git(where, "--no-optional-locks", "status", "--porcelain")
                if status is not None and status.returncode == 0:
                    dirty = bool(status.stdout.strip())
            contained = builds_on(home, tip, target) if target is not None else None
            if contained is None:
                reason = f"{ref} is not a commit in this repository"
            elif not contained:
                reason = f"not contained in {ref}"
            elif tree is not None and tree is trees[0]:
                reason = "checked out in the main work tree"
            elif tree is not None and where is not None and not where.is_dir():
                reason = "work tree missing on disk"
            elif tree is not None and dirty is None:
                reason = "cannot read the work tree's status"
            elif dirty:
                reason = "uncommitted changes in the work tree"
            elif tree is not None and tree["locked"]:
                reason = "work tree locked"
            else:
                reason = None
            branch = full[len("refs/heads/"):]
            branches.append({"repo": trees[0]["path"], "branch": branch,
                             "kind": "run" if branch == run_branch(name) else "attempt", "tip": tip,
                             "worktree": tree["path"] if tree else None, "dirty": dirty,
                             "contained": contained, "offer": reason is None, "reason": reason})
    return {"run": name, "in": ref, "branches": branches}


def check(run: Run, plan: dict, attempt: str | None, final: bool, cwd: Path | None, now: datetime,
          untracked_ok: bool = False, clock: bool = False) -> dict:
    """Run a check and keep its receipt; a SIGTERM kills the check's process group, as Ctrl-C does."""
    with sigterm_as_exit():
        return run_check(run, plan, attempt, final, cwd, now, untracked_ok, clock)


def run_check(run: Run, plan: dict, attempt: str | None, final: bool, cwd: Path | None, now: datetime,
              untracked_ok: bool, clock: bool) -> dict:
    if final == bool(attempt):
        raise Refused("check takes an ATTEMPT, or --final, not both or neither")
    timeout = plan["limits"]["attempt_minutes"] * 60
    name = "final" if final else attempt

    def still_allowed(state: State) -> None:
        if final:
            final_ready(state)
        elif state.attempt(attempt, "running")["worker"] is None:
            raise Refused(f"attach the worker of {attempt} first: a receipt names who did the work")

    with run.lock():
        state = run.state(plan, now)
        state.forward()
        still_allowed(state)
        found = None if final else state.attempts[attempt]
        item = None if final else state.items[found["item"]]
    if final and cwd is None:
        raise Refused("check --final needs --cwd: the work tree of the run branch")
    if not final:
        attached = Path(found["worktree"] or item_dir(item)[0])
        if cwd is not None and cwd.expanduser().resolve() != attached:
            raise Refused(f"--cwd {cwd.expanduser().resolve()} is not the work tree attached to {attempt} "
                          f"({attached})")
        cwd = attached
    cwd = cwd.expanduser().resolve()
    if not cwd.is_dir():
        raise Refused(f"--cwd {cwd} is not a directory")
    if final:
        final_place(run.name, state, cwd)
    top = cwd

    def tested() -> str | None:
        return head_sha(top) if final else attempt_sha(item, found, top)

    sha = tested()
    loose = untracked(cwd)
    if not final:
        cwd = place_in(item, cwd)
        if not cwd.is_dir():
            raise Refused(f"{cwd} does not exist in the work tree attached to {attempt}")
    if loose and not untracked_ok:
        raise Refused(f"untracked files in {cwd}: {', '.join(loose)}. Commit the ones that belong to the work; "
                      "if they are caches or build output, run the check again with --untracked-ok")
    cmd = plan["final_check"] if final else item["check"]
    with check_lock(run, name):
        with run.lock():
            still_allowed(run.state(plan, now))
        code, output, seconds = execute(cmd, cwd, timeout)
        try:
            after = tested()
        except Refused as error:
            raise Refused(f"the work tree changed while the check ran ({error}); the result was not recorded") \
                from None
        if after != sha:
            raise Refused(f"HEAD moved from {str(sha)[:12]} to {str(after)[:12]} while the check ran; the result "
                          "was not recorded")
        with run.lock():
            state = run.state(plan, now)
            if not final and state.attempts[attempt]["state"] != "running":
                raise Refused(f"attempt {attempt} stopped running while its check ran; the result was not recorded")
            if final:
                try:
                    final_ready(state)
                except Refused as error:
                    raise Refused(f"{error}, which changed while the check ran; the result was not recorded") \
                        from None
            ended = now + timedelta(seconds=seconds)
            at = ended if clock else now  # a fixed --now (tests) stays as given
            at = max(at, state.last) if state.last else at
            receipts = run.dir / "receipts"
            receipts.mkdir(exist_ok=True)
            log, path = receipts / f"{name}.log", receipts / f"{name}.json"
            receipt = {"attempt": name, "item": None if final else item["id"],
                       "worker": None if final else found["worker"], "cmd": cmd, "cwd": str(cwd),
                       "sha": sha, "exit": code, "pass": code == 0, "started": stamp(now),
                       "ended": stamp(ended), "log": str(log),
                       "untracked": loose}
            log.write_text(output, encoding="utf-8")
            path.write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            run.append(at, "check", {"attempt": name, "exit": code, "pass": code == 0, "sha": sha,
                                     "receipt": str(path)})
            state = run.state(plan, at)
    receipt["receipt"] = str(path)
    if final:
        return {**receipt, "final": state.final(), "stop": state.stop()}
    return {**receipt, "item_state": state.states[item["id"]][0]}


def last_line(output: str) -> str:
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    return lines[-1][:200] if lines else ""


def write_atomic(path: Path, text: str) -> None:
    """Write a file so a reader sees the old content or the new, never half."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, aside = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            out.write(text)
        os.replace(aside, path)
    except BaseException:
        Path(aside).unlink(missing_ok=True)
        raise


def checkout_seconds(plan: dict) -> int:
    """How long `git worktree add` may take: a large checkout, or one that downloads its files (Git LFS), is slow."""
    return max(SETUP_SECONDS, plan["limits"]["attempt_minutes"] * 60)


def git_text(cwd: Path, *args: str, group: bool = False, timeout: int = 120) -> str:
    """Stdout of a git command that must succeed; paths pass through undecoded bytes as surrogates. With `group`,
    git runs in its own process group, killed with the hooks it started on a timeout, Ctrl-C, or SIGTERM."""
    verb = next((arg for arg in args if not arg.startswith("-") and "=" not in arg), args[0])
    try:  # bytes: text mode turns a \r in a path into \n
        process = subprocess.Popen(["git", *args], cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   start_new_session=group and os.name == "posix")
    except OSError as error:
        raise Refused(f"git {verb} did not run: {error}") from None
    try:
        stdout, stderr = process.communicate(timeout=timeout)
    except BaseException as error:
        end_group(process) if group else process.kill()
        process.wait()  # not communicate: a hook left alive could hold the pipes open
        process.stdout.close()
        process.stderr.close()
        if isinstance(error, subprocess.TimeoutExpired):
            raise Refused(f"git {verb} had no end in {timeout} seconds") from None
        raise
    if process.returncode != 0:
        raise Refused(f"git {verb} failed: {os.fsdecode(stderr).strip()[-300:]}")
    return os.fsdecode(stdout)


def is_code(path: str) -> bool:
    """Tests and docs are not code. Only .md and .rst are docs: a docs/ folder can hold code, a .txt can be data."""
    return not TEST_PATH.search(path) and not path.lower().endswith(DOC_SUFFIXES)


def prepare_and_run(setup: str | None, cmd: str, cwd: Path, timeout: int) -> tuple:
    """--setup (if any), then the check, in cwd: (stage, exit code, last output line). Python bytecode under a
    PYTHONPYCACHEPREFIX lives outside the copy, so the clean would not reach it: the prefix is dropped."""
    env = {key: value for key, value in os.environ.items() if key != "PYTHONPYCACHEPREFIX"}
    if setup:
        code, output, _ = execute(setup, cwd, timeout, env)
        if code != 0:
            return "setup", code, last_line(output)
    code, output, _ = execute(cmd, cwd, timeout, env)
    return "check", code, last_line(output)


def mutation_line(result: dict) -> str:
    if result["reason"] == "no-command":
        return f"Mutation: the check could not run after the revert (exit {result['exit']})."
    if result["caught"] is None:
        return f"Mutation: not run ({result['reason']}); prove it yourself."
    count = f"Mutation: {len(result['reverted'])} code files reverted; "
    if result["caught"]:
        return f"{count}the check failed after the revert (exit {result['exit']})."
    return f"{count}the check passed: the tests do not catch the change; check it."


def remove_copy(repo: Path, parent: Path | None, copy: Path | None) -> None:
    """Take the throwaway work tree out. It never raises, so it cannot replace the exception or the result it runs
    after: each step runs whatever the one before did, and a failure is a warning on stderr. When `worktree remove`
    fails, a second one after the folder is gone drops just that entry (never `prune`: it would also drop the
    entries of other people's work trees whose folder is missing, an unmounted drive for one)."""
    def step(what: str, action) -> bool:
        try:
            action()
            return True
        except BaseException as error:  # a second Ctrl-C raises SystemExit or KeyboardInterrupt, not Exception
            print(f"warning: cleanup: {what}: {error}", file=sys.stderr)
            return False

    def remove() -> None:
        git_text(repo, "worktree", "remove", "--force", "--force", str(copy))

    removed = copy is None or step("git worktree remove", remove)
    if parent is not None:
        step("removing the temp folder", lambda: shutil.rmtree(parent))
    if not removed:
        step("git worktree remove, again", lambda: subprocess.run(
            ["git", "worktree", "remove", "--force", "--force", str(copy)], cwd=repo, capture_output=True,
            timeout=60, check=True))


def mutate(run: Run, plan: dict, attempt: str, setup: str | None, now: datetime, *, if_missing: bool = False) -> dict:
    state = run.state(plan, now)
    found = state.attempts.get(attempt)
    if not found:
        raise Refused(f"no attempt {attempt!r} in this run")
    item = state.items[found["item"]]
    with check_lock(run, attempt, "mutate", wait=if_missing):
        path = run.dir / "mutations" / f"{attempt}.json"
        if if_missing and path.exists():
            try:
                return json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError) as error:
                raise Refused(f"cannot read the mutation result for {attempt}: {error}") from None
        try:
            receipt = json.loads((run.dir / "receipts" / f"{attempt}.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raise Refused(f"no check receipt for {attempt}: run check first") from None
        if not isinstance(receipt, dict) or receipt.get("pass") is not True:
            raise Refused(f"the last check of {attempt} did not pass: mutate needs a passing check")
        try:
            result = revert_and_check(plan, attempt, item, found["base"], receipt, setup)
        except Forged:  # a tampered record is for the lead to look at, not a result
            raise
        except Refused as error:  # saved too: the loop then briefs the reviewer instead of starting mutate again
            result = {"attempt": attempt, "sha": receipt.get("sha"), "base": found["base"], "reverted": [],
                      "exit": None, "caught": None, "last_line": None, "reason": "refused: " + " ".join(str(error).split())[:290]}
            save_mutation(run, result)
            raise
        save_mutation(run, result)
        return result


def save_mutation(run: Run, result: dict) -> None:
    result["line"] = mutation_line(result)
    write_atomic(run.dir / "mutations" / f"{result['attempt']}.json",
                 json.dumps(result, indent=2, ensure_ascii=True) + "\n")


def revert_and_check(plan: dict, attempt: str, item: dict, base, receipt: dict, setup: str | None) -> dict:
    """The mutation itself: revert the code files of base..sha in a throwaway copy and run the check there."""
    sha, cwd = receipt.get("sha"), receipt.get("cwd")
    result = {"attempt": attempt, "sha": sha, "base": base, "reverted": [], "exit": None, "caught": None,
              "last_line": None, "reason": None}
    if sha is None and base is None:  # an item outside git: there is no base to revert to
        return {**result, "reason": "no-git"}
    for label, value in (("sha in the receipt", sha), ("base in the claim", base)):
        if not isinstance(value, str) or not HEX.fullmatch(value):
            raise Forged(f"{label} is not a hex commit id: {str(value)[:60]!r}")
    if not is_text(cwd) or not Path(cwd).is_dir():
        raise Refused(f"the work tree of the receipt is gone: {str(cwd)[:200]}")
    repo, timeout = Path(cwd), plan["limits"]["attempt_minutes"] * 60
    top = top_of(repo)
    if top is None:
        raise Refused(f"{repo} is not in a git work tree")
    # From the top and with diff.relative off, so every path is relative to the top, where they are reverted.
    fields = git_text(top, "-c", "diff.relative=false", "diff", "--name-status", "--no-renames", "-z", base,
                      sha).split("\0")
    changes = [(code, name) for code, name in zip(fields[0::2], fields[1::2]) if is_code(name)]
    if not changes:
        result["reason"] = "no-code"
    else:
        below = repo.relative_to(top)
        parent = copy = None
        cleaning = False
        terminated = None

        def terminate(number, _frame):
            nonlocal terminated, cleaning
            terminated = number
            if cleaning:
                return
            cleaning = True  # a second signal before the finally stores the flag stays deferred
            sys.exit(128 + number)

        previous = {}
        try:
            for sig in (signal.SIGTERM, signal.SIGINT):
                previous[sig] = signal.signal(sig, terminate)
            try:
                parent = Path(tempfile.mkdtemp(prefix="go-on-mutate-"))
                copy = parent / "copy"
                git_text(repo, "worktree", "add", "-q", "--detach", str(copy), sha, timeout=checkout_seconds(plan))
                where = copy / below
                stage, code, last = ("dir", None, None) if not where.is_dir() else \
                    prepare_and_run(setup, item["check"], where, timeout)  # control, still at sha
                if stage == "dir":  # the item's folder holds no tracked file at sha
                    result["reason"] = "no-dir"
                elif code != 0:
                    result.update(reason="timeout" if code == "timeout" else "no-setup", exit=code, last_line=last)
                else:
                    git_text(copy, "reset", "-q", "--hard", sha)
                    git_text(copy, "clean", "-ffdqx")  # -x: ignored bytecode of the control would run the new code
                    for status, name in changes:
                        if status == "A":  # literal: a [ or * in a path would match other files
                            git_text(copy, "--literal-pathspecs", "rm", "-q", "--", name)
                        else:
                            git_text(copy, "--literal-pathspecs", "checkout", base, "--", name)
                        result["reverted"].append(name)
                    stage, code, last = ("dir", None, None) if not where.is_dir() else \
                        prepare_and_run(setup, item["check"], where, timeout)  # the revert can take the folder away
                    result.update(exit=code, last_line=last)
                    if stage == "dir":
                        result["reason"] = "no-dir"
                    elif stage == "setup":
                        result["reason"] = "setup-mutated"
                    elif code == "timeout":
                        result["reason"] = "timeout"
                    elif code in (126, 127):
                        result["reason"] = "no-command"
                    else:
                        result["caught"] = code != 0
            finally:
                try:
                    cleaning = True
                    remove_copy(repo, parent, copy)
                except BaseException:
                    cleaning = True
                    remove_copy(repo, parent, copy)
        finally:
            for sig, handler in previous.items():
                signal.signal(sig, handler)
            if terminated is not None:
                sys.exit(128 + terminated)
    return result


def started(run: Run) -> bool:
    """A run exists once start wrote its plan or an event; an empty dir is what a crash during start leaves."""
    return run.dir.exists() and (not run.dir.is_dir() or any(run.dir.iterdir()))


def start(run: Run, plan_file: Path, now: datetime, transcript: Path | None = None) -> dict:
    if started(run):
        raise Refused(f"run {run.name!r} already exists; use status, or pick another name")
    session = session_transcript(transcript)
    try:
        plan = json.loads(plan_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise Refused(f"cannot read plan {plan_file}: {error}") from None
    errors = check_plan(plan)
    if errors:
        raise Refused("invalid plan: " + "; ".join(errors))
    plan = normalize(plan)
    lost = []
    for item in plan["items"]:
        try:
            item_dir(item)
        except Refused as error:
            lost.append(str(error))
    if lost:
        raise Refused("invalid plan: " + "; ".join(lost))
    # Write the run aside and rename it into place: a crash leaves at most a hidden temp dir, and of two starts
    # racing for one name, the second rename meets a non-empty dir and fails.
    run.dir.parent.mkdir(parents=True, exist_ok=True)
    aside = Run(run.dir.parent, run.name)
    aside.dir = Path(tempfile.mkdtemp(prefix=f".{run.name}.", dir=run.dir.parent))
    try:
        (aside.dir / "plan.json").write_text(json.dumps(plan, indent=2, ensure_ascii=False) + "\n",
                                             encoding="utf-8")
        aside.append(now, "start", {"run": run.name})
        if session:
            aside.append(now, "transcript", {"path": session})
        os.rename(aside.dir, run.dir)  # replaces an empty dir left by a crash, never a started run
    except OSError:
        shutil.rmtree(aside.dir, ignore_errors=True)
        raise Refused(f"run {run.name!r} already exists; use status, or pick another name") from None
    with run.lock():
        return run.state(plan, now).next(run.name)


def read_sha(item: dict, attempt: dict, given: str) -> str:
    """The full sha a reviewer says it read; refused unless it is the sha the judging attempt is at."""
    if attempt["sha"] is None:
        raise Refused(f"--sha needs an item in git; {attempt['attempt']} has no sha")
    if not HEX.fullmatch(given.strip().lower()):
        raise Refused(f"--sha {given[:80]!r} is not a commit id (7 to 64 hex digits)")
    home = item_dir(item)[0]
    sha = commit_of(home, given.strip().lower())
    if sha is None:
        raise Refused(f"--sha {given.strip()} is not one commit of the repository at {home} (unknown or ambiguous)")
    if sha != attempt["sha"]:
        raise Refused(f"stale report (read {given.strip()}, attempt is at {attempt['sha'][:12]})")
    return sha


def read_findings(path: Path | None) -> tuple[str, str]:
    """The path and text of a reviewer's findings, the text cut at FINDINGS_MAX characters."""
    if path is None:
        raise Refused("a failing verdict needs --findings FILE: the reviewer's findings, for the retry")
    path = path.expanduser().resolve()
    try:
        text = path.read_text(encoding="utf-8", errors="replace").strip()
    except OSError as error:
        raise Refused(f"cannot read --findings {path}: {error.strerror or error}") from None
    if not text:
        raise Refused(f"--findings {path} is empty: write the reviewer's findings in it")
    if len(text) > FINDINGS_MAX:
        text = text[:FINDINGS_MAX] + f" [cut at {FINDINGS_MAX} characters]"
    return str(path), text


def open_ask(run: Run, state: State, now: datetime, iid: str | None, text: str, kind: str = "question",
             level: int | None = None) -> dict:
    """Record one ask; call it from change(), under the lock, after state.forward(). Refuses before appending."""
    if kind not in ASK_KINDS:
        raise Refused(f"ask kind {kind!r} must be one of {', '.join(ASK_KINDS)}")
    if level is not None:
        if iid is not None:
            raise Refused("--level needs an ask without --item: it holds every item, not one")
        if level not in state.depth.values():
            raise Refused(f"no dependency level {level} in the plan (levels: 0 to {max(state.depth.values())})")
    if iid is not None:
        state.item(iid)
        if state.states[iid][0] in TERMINAL:
            raise Refused(f"item {iid} is {state.states[iid][0]}; ask without --item if the question still matters")
    q = f"Q{len(state.asks) + 1}"
    run.append(now, "ask", {"q": q, "item": iid, "text": text, "kind": kind,
                            **({"level": level} if level is not None else {})})
    return {"q": q}


def rejected(run: Run, plan: dict, now: datetime, found: dict, findings_file: str) -> dict:
    """After a failing verdict, under the same lock: past limits.review_rounds, ask the user on the item."""
    after, iid = run.state(plan, now), found["item"]
    result = {"attempt": found["attempt"], "state": after.attempts[found["attempt"]]["state"],
              "item_state": after.states[iid][0], "send_backs": after.send_backs[iid]}
    rounds = sum(a["state"] == "rejected" for a in after.tries[iid])
    if after.review_rounds is None or rounds <= after.review_rounds:
        return result
    text = (f"Review sent {iid} ({after.items[iid]['title']}) back {rounds} times, past review_rounds "
            f"{after.review_rounds}. Findings: {findings_file}. Allow one more round, change the item, or skip it?")
    try:
        asked = open_ask(run, after, now, iid, text)
    except (Refused, OSError) as error:
        raise Refused(f"the failing verdict on {found['attempt']} is recorded ({iid} is {after.states[iid][0]}), "
                      f"but the question past review_rounds is not ({error}): ask it with `ask --item {iid}`") \
            from None
    return {**result, "item_state": run.state(plan, now).states[iid][0], "ask": asked["q"]}


def note_path(given: str, item: dict | None) -> str:
    """An existing file named by a note, resolved (a relative one from the item's dir, else the current dir),
    with the :LINE it was given."""
    match = LINE_SUFFIX.fullmatch(given)
    name, line = (match.group(1), f":{match.group(2)}") if match else (given, "")
    path = Path(name).expanduser()
    if not path.is_absolute() and item is not None:
        path = Path(item["dir"]).expanduser() / path
    path = path.resolve()
    if not path.is_file():
        raise Refused(f"--path {given!r}: no file at {path}")
    return f"{path}{line}"


def nearest_dir(path: Path, iid: str) -> Path | None:
    """The nearest existing parent folder above path, or None."""
    for parent in path.parents:
        try:
            if parent.is_dir():
                return parent
        except OSError as error:
            raise Refused(f"item {iid}: dir {parent} cannot be used ({error})") from None
    return None


def skip_repo(home: Path, passed: dict, iid: str, sha: str, branch: str) -> tuple[Path, bool]:
    """A readable git work tree of the item's repository for droppable(), and whether it came from walking above a
    missing folder. Refuses unless an accessible git work tree is found."""
    try:
        exists = home.is_dir()
    except OSError as error:
        raise Refused(f"item {iid}: dir {home} cannot be used ({error})") from None
    if exists and in_work_tree(home):
        return home, False
    wt_error = None
    if passed.get("worktree"):
        try:
            wt = Path(passed["worktree"]).expanduser().resolve()
            wt_exists = wt.is_dir()
        except (ValueError, OSError, RuntimeError):
            wt, wt_exists = None, False
        if wt_exists:
            try:
                if in_work_tree(wt):
                    return wt, False
            except Refused as error:
                wt_error = error
    if not exists:
        parent = nearest_dir(home, iid)
        if parent is not None and in_work_tree(parent):
            return parent, True
    if wt_error is not None:
        raise wt_error
    raise Refused(f"cannot check whether {sha[:12]} of {iid} is in {branch}: {home} is not in an accessible git "
                  "repository")


def branch_absent(where: Path, branch: str, iid: str, sha: str) -> None:
    """Refuse when refs/heads/<branch> may still exist as a symbolic or unreadable loose ref after rev-parse gave 1."""
    ref = f"refs/heads/{branch}"
    sym = git(where, "symbolic-ref", "--quiet", ref)
    if sym is None or sym.returncode != 1:
        detail = f": {' '.join(sym.stderr.split())[:300]}" if sym is not None and sym.stderr.strip() else ""
        raise Refused(f"cannot check whether {sha[:12]} of {iid} is in {branch} at {where}{detail}")
    common = common_dir(where)
    if common is None:
        raise Refused(f"cannot check whether {sha[:12]} of {iid} is in {branch} at {where}")
    loose = common / "refs" / "heads" / Path(*branch.split("/"))
    try:
        present = loose.is_symlink() or (os.path.lexists(loose) and not loose.is_dir())
    except OSError as error:
        raise Refused(f"cannot check whether {sha[:12]} of {iid} is in {branch} at {where}: {error}") from None
    if present:
        raise Refused(f"cannot check whether {sha[:12]} of {iid} is in {branch} at {where}: ref {ref} is unreadable")


def droppable(name: str, state: State, iid: str) -> bool:
    """Whether a done item can still be skipped: git positively shows its commit is not in the run branch, or the
    run branch positively does not exist."""
    passed = state.passed(iid)
    sha = passed["sha"]
    if not sha or iid in state.merged:
        return False
    home = item_path(state.items[iid])
    branch = run_branch(name)
    where, from_parent = skip_repo(home, passed, iid, sha, branch)
    ref = f"refs/heads/{branch}"
    found = git(where, "rev-parse", "--verify", "--quiet", "--end-of-options", ref)
    if (found is None or found.returncode not in (0, 1)
            or (found.returncode == 0 and not HEX.fullmatch(found.stdout.strip()))):
        detail = f": {' '.join(found.stderr.split())[:300]}" if found is not None and found.stderr.strip() else ""
        raise Refused(f"cannot check whether {sha[:12]} of {iid} is in {branch} at {where}{detail}")
    if found.returncode == 1:
        branch_absent(where, branch, iid, sha)
        if from_parent and not any(commit_of(where, c) == c for c in (sha, passed.get("base"), passed.get("start"))
                                   if c):
            raise Refused(f"cannot check whether {sha[:12]} of {iid} is in {branch}: {where} does not hold the "
                          "item's commits")
        return True
    tip = found.stdout.strip()
    if tip == sha:
        raise Refused(f"item {iid} is done and {sha[:12]} is in {branch}: record it with merged, or take "
                      "it out of the branch first")
    anc = git(where, "merge-base", "--is-ancestor", sha, tip)
    if anc is None or anc.returncode not in (0, 1):
        detail = f": {' '.join(anc.stderr.split())[:300]}" if anc is not None and anc.stderr.strip() else ""
        raise Refused(f"cannot check whether {sha[:12]} of {iid} is in {branch} at {where}{detail}")
    if anc.returncode == 0:
        raise Refused(f"item {iid} is done and {sha[:12]} is in {branch}: record it with merged, or take "
                      "it out of the branch first")
    return True


def change(run: Run, plan: dict, args, now: datetime, *, catch_up: bool = False) -> dict:
    """Every verb that appends one event, decided under the lock. catch_up dates the event at the run's last event
    when `now` is earlier, instead of refusing it: for a release that undoes a dispatch which outlived other events."""
    with run.lock():
        state = run.state(plan, now)
        if catch_up and state.last is not None and now < state.last:
            now = state.last
            state = run.state(plan, now)
        state.forward()
        verb = args.command
        if verb == "claim":
            stop = state.stop()
            if stop in ("stopped", "breaker", "budget"):
                raise Refused(f"claims are refused while stop is {stop!r}; the user must confirm `resume --ack`")
            if stop == "finished":
                raise Refused("the run is finished")
            item = state.item(args.item)
            current, reason = state.states[args.item]
            if current != "ready":
                raise Refused(f"item {args.item} is {current}, not ready" + (f" ({reason})" if reason else ""))
            busy = len(state.live("running")) + len(state.live("judging"))
            if busy >= plan["limits"]["parallel"]:
                raise Refused(f"no free slot: {busy} attempt(s) running or judging, parallel is "
                              f"{plan['limits']['parallel']}")
            n = len(state.tries[args.item]) + 1
            if any(a["state"] in ("failed", "rejected") for a in state.tries[args.item]) and not is_text(args.change):
                raise Refused("a retry after a failed or rejected attempt must say what differs: pass --change")
            attempt = f"{args.item}@{n}"
            home, in_git = item_dir(item)
            if args.start is not None and not in_git:
                raise Refused(f"--from needs an item in git; {home} is not")
            if args.base is not None and not in_git:
                raise Refused(f"--base needs an item in git; {home} is not")
            start = commit_of(home, args.start) if args.start is not None else head_of(home) if in_git else None
            if args.start is not None and start is None:
                raise Refused(f"--from {args.start!r} is not a commit of the repository at {home}")
            base = commit_of(home, args.base) if args.base is not None else start
            if args.base is not None and base is None:
                raise Refused(f"--base {args.base!r} is not a commit of the repository at {home}")
            if args.base is not None and start is not None and not builds_on(home, base, start):
                raise Refused(f"--base {args.base!r} is not an ancestor of the start commit")
            run.append(now, "claim", {"attempt": attempt, "item": args.item, "n": n, "change": args.change,
                                      "base": base, "start": start})
            return {"attempt": attempt, "item": item, "base": base, "start": start}
        if verb == "attach":
            found = state.attempt(args.attempt, "running")
            if found["worker"] is not None:
                raise Refused(f"{args.attempt} is already attached to {found['worker']!r}")
            if not is_text(args.worker):
                raise Refused("--worker must name the worker")
            worktree = worktree_for(state.items[found["item"]], args.worktree)
            holder = next((a["attempt"] for a in state.attempts.values() if a["state"] in ("running", "judging")
                           and a["worktree"] == worktree and in_work_tree(Path(worktree))), None)
            if holder:
                raise Refused(f"{worktree} is the work tree of {holder}; give each attempt its own")
            run.append(now, "attach", {"attempt": args.attempt, "worker": args.worker, "worktree": worktree})
            return {"attempt": args.attempt, "worker": args.worker, "worktree": worktree}
        if verb == "seen":
            found = state.attempt(args.attempt, "running")
            run.append(now, "seen", {"attempt": args.attempt})
        elif verb == "verdict":
            found = state.attempt(args.attempt, "judging")
            if found["worker"] is None:
                raise Refused(f"attach the worker of {args.attempt} first, so a reviewer can be told apart from it")
            if not is_text(args.by):
                raise Refused("--by must name the reviewer")
            if args.by.strip().casefold() == found["worker"].strip().casefold():
                raise Refused(f"a worker cannot judge its own attempt ({args.by} ran {args.attempt})")
            fields = {"attempt": args.attempt, "pass": args.verdict, "by": args.by, "note": args.note}
            if args.sha is not None:
                fields["sha"] = read_sha(state.items[found["item"]], found, args.sha)
            if args.findings is not None or not args.verdict:
                fields["findings_file"], fields["findings"] = read_findings(args.findings)
            run.append(now, "verdict", fields)
            if not args.verdict:
                return rejected(run, plan, now, found, fields["findings_file"])
        elif verb == "fail":
            found = state.attempt(args.attempt, "running", "judging")
            run.append(now, "fail", {"attempt": args.attempt, "reason": args.reason})
        elif verb == "release":
            found = state.attempt(args.attempt, "running", "judging")
            run.append(now, "release", {"attempt": args.attempt, "reason": args.reason})
        elif verb == "ask":
            return open_ask(run, state, now, args.item, args.text, args.kind, args.level)
        elif verb == "note":
            item = state.item(args.item) if args.item is not None else None
            if not is_text(args.text):
                raise Refused("--text must say the decision")
            result = LEVEL_RESULT.match(args.text) if args.item is None else None
            if result:
                level = int(result.group(1))
                if level not in state.depth.values():
                    raise Refused(f"no dependency level {level} in the plan (levels: 0 to {max(state.depth.values())})")
                if state.open_items(level):
                    raise Refused(f"dependency level {level} is not closed yet ({', '.join(state.open_items(level))}): "
                                  "its result note opens the levels above it")
            path = note_path(args.path, item) if args.path is not None else None
            run.append(now, "note", {"item": args.item, "text": args.text, "path": path})
            return {"note": len(state.notes) + 1, "item": args.item, "path": path}
        elif verb == "answer":
            if args.q not in state.asks:
                raise Refused(f"no question {args.q!r} in this run")
            if state.asks[args.q]["answer"] is not None:
                raise Refused(f"{args.q} is already answered")
            run.append(now, "answer", {"q": args.q, "text": args.text})
            return {"q": args.q, "answered": True}
        elif verb == "merged":
            item = state.item(args.item)
            attempt = state.passed(args.item)
            if state.states[args.item][0] != "done" or attempt is None:
                raise Refused(f"item {args.item} is {state.states[args.item][0]}, not done")
            if not attempt["sha"]:
                raise Refused(f"item {args.item} is outside git: nothing to merge")
            home = item_dir(item)[0]
            branch = run_branch(run.name)
            tip = commit_of(home, f"refs/heads/{branch}")
            if tip is None:
                raise Refused(f"no branch {branch} in the repository at {home}: create the run branch first")
            ref = args.into or branch
            into = commit_of(home, ref)
            if into is None:
                raise Refused(f"{ref!r} is not a commit of the repository at {home}")
            if not builds_on(home, into, tip):
                raise Refused(f"{ref} ({into[:12]}) is not on {branch}: done items merge into the run branch")
            if not builds_on(home, attempt["sha"], into):
                raise Refused(f"{attempt['sha'][:12]} of {args.item} is not in {ref} ({into[:12]})")
            run.append(now, "merged", {"item": args.item, "into": into})
            return {"item": args.item, "into": into}
        elif verb == "skip":
            state.item(args.item)
            current = state.states[args.item][0]
            if current in ("running", "judging"):
                raise Refused(f"item {args.item} is {current}: fail or finish the attempt first")
            if current == "skipped" or current == "done" and not droppable(run.name, state, args.item):
                raise Refused(f"item {args.item} is already {current}")
            run.append(now, "skip", {"item": args.item, "reason": args.reason})
            return {"item": args.item, "state": "skipped"}
        elif verb == "stop":
            if state.stopped:
                raise Refused("the run is already stopped")
            run.append(now, "stop", {"reason": args.reason})
            return run.state(plan, now).next(run.name)
        elif verb == "resume":
            if args.minutes < 0:
                raise Refused("--minutes must not be negative")
            session = session_transcript(args.transcript)
            run.append(now, "resume", {"minutes": args.minutes, "was": state.stop()})
            if session and session not in [t["path"] for t in state.transcripts]:
                run.append(now, "transcript", {"path": session})
            return run.state(plan, now).next(run.name)
        elif verb == "transcript":
            session = session_transcript(args.path)
            if session is None:
                raise Refused("no transcript found for this session: pass --path, the path your harness gives for "
                              "its own transcript")
            if session in [t["path"] for t in state.transcripts]:
                return {"path": session, "recorded": False}
            run.append(now, "transcript", {"path": session})
            return {"path": session, "recorded": True}
        after = run.state(plan, now)
        return {"attempt": args.attempt, "state": after.attempts[args.attempt]["state"],
                "item_state": after.states[found["item"]][0]}


SKILL_DIR = Path(__file__).resolve().parent.parent
BRIEF_TEMPLATE = SKILL_DIR / "templates" / "go-on-brief.md"
SETUP_SECONDS = 600
LEAD_SLOTS = ("goal", "done when", "spec", "decisions", "kept", "reply")
SLOT = re.compile(r"<(run|attempt|item id|title|repo|worktree|branch|base|start|check|check folder|class|model|effort|"
                  r"notes|setup|skill|" + "|".join(LEAD_SLOTS) + r")>")
ONLY = re.compile(r"<only for ([^:]+): (.*)>")
CONDITIONS = ("a session worker in git", "a session worker with a setup", "a retry that keeps work")


def worktree_place(home: Path, branch: str) -> Path:
    """Where dispatch adds a work tree: git.worktree.dir of the settings in effect in home when git.worktree.use is
    not never, else config.py's default; both read from the main checkout."""
    spec = importlib.util.spec_from_file_location("jsmd_config", Path(__file__).with_name("config.py"))
    config = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(config)
    try:
        path = config.default_path()
    except config.Refused as error:
        raise Refused(str(error)) from None
    data, errors = config.load(path)
    if errors:
        raise Refused(f"the settings at {path} are invalid ({errors[0]}); run config.py check, or pass --worktree")
    worktree = config.git_habits(data["git"], home).get("worktree", {}) if data and "git" in data else {}
    pattern = worktree.get("dir") if worktree.get("use", "never") != "never" else None
    return Path(config.worktree_path(pattern or config.DEFAULT_WORKTREE_DIR, branch, home))


def brief_block() -> str:
    """The text block of templates/go-on-brief.md."""
    try:
        text = BRIEF_TEMPLATE.read_text(encoding="utf-8")
    except OSError as error:
        raise Refused(f"cannot read the brief template {BRIEF_TEMPLATE}: {error.strerror or error}") from None
    match = re.search(r"^```text\n(.*?)^```", text, re.MULTILINE | re.DOTALL)
    if not match:
        raise Refused(f"no ```text block in {BRIEF_TEMPLATE}")
    unknown = [found.group(1) for found in map(ONLY.fullmatch, match.group(1).splitlines())
               if found and found.group(1) not in CONDITIONS]
    if unknown:
        raise Refused(f"unknown condition {unknown[0]!r} in {BRIEF_TEMPLATE}")
    return match.group(1)


def fill_brief(block: str, values: dict, only: dict) -> tuple[str, list[str]]:
    """The block with every known slot filled; an <only for ...> line kept (unwrapped) or dropped by `only`. Returns
    the text and the slots left, as `<name>`, in order. Filled values are not searched for slots again."""
    lines, left = [], []

    def slot(match):
        name = match.group(1)
        if values.get(name) is not None:
            return values[name]
        if f"<{name}>" not in left:
            left.append(f"<{name}>")
        return match.group(0)

    for line in block.splitlines():
        found = ONLY.fullmatch(line)
        if found:
            if not only[found.group(1)]:
                continue
            line = found.group(2)
        lines.append(SLOT.sub(slot, line))
    return "\n".join(lines) + "\n", left


def check_folder(home: Path, in_git: bool) -> str:
    """Where the lead runs the item's check, in the brief's words: place_in's folder, named from the top of the
    worker's tree."""
    root = top_of(home) if in_git else None
    if root is None or home == root:
        return "your worktree"
    return f"the folder `{home.relative_to(root).as_posix()}` of your worktree, not at its top,"


def kept_attempt(state: State, iid: str, home: Path) -> dict | None:
    """The attempt whose work a retry keeps by default, with `from` and `base`, the commits the retry starts at and
    is reviewed against: the item's latest rejected attempt, when it was rejected at a sha, no later attempt has a
    sha of its own, and every later attempt started from that sha or from a commit that holds it. `from` and `base`
    are those of the latest of those later attempts (the lead may have put commits on top, or moved the base), else
    the rejected sha and its base. A later attempt that failed or was lost before any check recorded a sha does not
    hide the reviewed work; one started elsewhere (`--fresh`, or a `--from` without it) shows the lead left it, so
    nothing is kept."""
    later = []  # later attempts that recorded no sha, latest first
    for attempt in reversed(state.tries[iid]):
        if attempt["state"] == "rejected":
            sha = attempt["sha"]
            keeps = sha and all(a["start"] and (a["start"] == sha or builds_on(home, sha, a["start"])) for a in later)
            if not keeps:
                return None
            last = later[0] if later else {"start": sha, "base": attempt["base"]}
            return {**attempt, "from": last["start"], "base": last["base"]}
        if attempt["sha"] and attempt["state"] != "released":
            return None
        later.append(attempt)
    return None


def dispatch(run: Run, plan: dict, args, now: datetime, clock: bool = False) -> dict:
    """claim, git worktree add, the setup, and the brief, in one call; undone and released if a step after the
    claim fails, a SIGTERM included."""
    with sigterm_as_exit() as guard:
        return dispatch_steps(run, plan, args, now, clock, guard)


def dispatch_steps(run: Run, plan: dict, args, now: datetime, clock: bool, guard: Terminate) -> dict:
    state = run.state(plan, now)
    item = state.item(args.item)
    home, in_git = item_dir(item)
    n = len(state.tries[args.item]) + 1
    branch = start = path = kept = None
    base = args.base
    if args.worktree is not None and not in_git:
        raise Refused(f"--worktree needs an item in git; {home} is not")
    if args.fresh and (args.start is not None or args.base is not None):
        raise Refused(f"--fresh starts from the tip of {run_branch(run.name)}: drop --from and --base")
    moved = {key: getattr(args, key) for key in ("model", "effort") if getattr(args, key) is not None}
    if any(not is_text(value) for value in moved.values()):
        raise Refused("--model and --effort must not be empty")
    if moved and not is_text(args.change):
        raise Refused("--model and --effort change the attempt's model: pass --change saying why")
    if in_git:
        if commit_of(home, f"refs/heads/{run_branch(run.name)}") is None:
            raise Refused(f"no branch {run_branch(run.name)} in the repository at {home}: create the run branch "
                          "first")
        start = args.start if args.start is not None else f"refs/heads/{run_branch(run.name)}"
        if args.start is None and args.base is None and not args.fresh:
            kept = kept_attempt(state, args.item, home)
        if kept is not None:
            if commit_of(home, kept["from"]) is None:
                raise Refused(f"the reviewed work of {kept['attempt']} ({kept['from'][:12]}) is not in the repository "
                              f"at {home}: pass --from, or --fresh to start from the run branch")
            start, base = kept["from"], kept["base"]
        branch = f"go-on/{run.name}/{args.item}-{n}"
        if commit_of(home, f"refs/heads/{branch}") is not None:
            raise Refused(f"branch {branch} already exists in the repository at {home}; `leftovers` lists it")
        valid = git(home, "check-ref-format", "--branch", branch)
        if valid is None or valid.returncode != 0:
            raise Refused(f"{branch!r} is not a valid branch name")
        if not args.no_worktree:
            path = (args.worktree.expanduser().resolve() if args.worktree is not None
                    else worktree_place(home, branch))
            listed = [Path(tree["path"]).resolve() for tree in worktrees(home)]
            if path.exists() and (not path.is_dir() or any(path.iterdir())) or path in listed:
                raise Refused(f"the work tree path {path} is taken; pass another --worktree")
    notes_file = args.notes.expanduser().resolve() if args.notes is not None else run.dir / "notes.md"
    notes = None
    if args.notes is not None or notes_file.exists():
        try:
            notes = notes_file.read_text(encoding="utf-8").strip()
        except (OSError, UnicodeDecodeError) as error:
            raise Refused(f"cannot read the run notes {notes_file}: {getattr(error, 'strerror', None) or error}") \
                from None
    block = brief_block()
    setup = args.setup if args.setup is not None else plan.get("worktree_setup")
    if setup is not None and not is_text(setup):
        raise Refused("--setup must be a shell command")

    claim = argparse.Namespace(command="claim", item=args.item, change=args.change, start=start, base=base)
    claimed = change(run, plan, claim, now)
    attempt, start = claimed["attempt"], claimed["start"]
    made = {"worktree": False, "branch": False}
    stage, ran = "the work tree", None
    try:
        if attempt != f"{args.item}@{n}":  # the checks above were for another name
            raise Refused(f"another attempt of {args.item} was claimed meanwhile")
        if in_git:
            if commit_of(home, f"refs/heads/{branch}") is not None:
                raise Refused(f"branch {branch} already exists")
            if path is not None:
                # -b makes the branch first, and an interrupted add can leave both: the undo looks for them
                made["branch"] = made["worktree"] = True
                git_text(home, "worktree", "add", "-q", "-b", branch, str(path), start, group=True,
                         timeout=checkout_seconds(plan))
        if path is not None and setup is not None:
            stage, ran = "the setup", setup
            code, output, _ = execute(setup, path, SETUP_SECONDS)
            if code != 0:
                raise Refused(f"exit {code}: {last_line(output)}" if code != "timeout"
                              else f"no end in {SETUP_SECONDS} seconds")
        stage = "the brief"
        rejected = next((a for a in reversed(state.tries[args.item]) if a["state"] == "rejected"), None)
        findings = rejected.get("findings_file") if rejected else None
        # the rejected work is in the worker's tree: outside git, or the start commit descends from the rejected sha
        in_tree = not in_git or bool(rejected and rejected["sha"] and start
                                     and builds_on(home, rejected["sha"], start))
        parts = [f"This retry changes: {args.change}" if is_text(args.change) else None,
                 None if not findings else f"Fix every finding in {findings}." if in_tree else
                 f"{rejected['attempt']} was rejected, and its work is not in this tree; its findings are in "
                 f"{findings}.",
                 f"Run notes ({notes_file}):\n{notes}" if notes else None]
        session = bool(args.no_worktree)
        values = {"run": run.name, "attempt": attempt, "item id": args.item, "title": item["title"],
                  "repo": str(home), "branch": branch or "none", "base": claimed["base"] or "none",
                  "start": start or "none", "check": item["check"], "setup": setup,
                  "skill": str(SKILL_DIR),
                  "check folder": check_folder(home, in_git),
                  "worktree": str(path) if path else str(home) if not in_git else "the one your session opened",
                  "notes": "\n".join(part for part in parts if part) or "none",
                  "reply": None if session else "the lead, in your final message",
                  **{key: item.get(key) or "none" for key in ("class", "model", "effort")}, **moved}
        only = {"a session worker in git": session and in_git,
                "a session worker with a setup": session and in_git and setup is not None,
                "a retry that keeps work": args.start is not None or args.base is not None or kept is not None}
        text, left = fill_brief(block, values, only)
        brief = run.dir / "briefs" / f"{attempt}.md"
        write_atomic(brief, text)
    except BaseException as error:  # Ctrl-C and SIGTERM too: undo, say what is left, then exit as interrupted
        guard.holding = True  # a SIGTERM from here on waits for the undo
        expected = isinstance(error, (Refused, OSError))
        cause = "SIGTERM" if isinstance(error, SystemExit) and guard.number else type(error).__name__
        failed = undo_dispatch(run, plan, datetime.now().astimezone() if clock else now, attempt, home, path,
                               branch, start, made, f"{stage} failed ({error if expected else cause})")
        if expected and guard.number is None:
            raise failed from None
        print(f"{failed.label}: {failed}", file=sys.stderr)
        if expected:  # a SIGTERM came during the undo
            sys.exit(128 + guard.number)
        raise
    return {"attempt": attempt, "item": args.item, "base": claimed["base"], "start": start, "branch": branch,
            "worktree": str(path) if path else None, "setup": ran, "brief": str(brief), "fill": left,
            "description": f"implementer: {args.item}", "kept": kept["attempt"] if kept else None}


def listed_at(home: Path, path: Path) -> bool | None:
    """Whether git lists a work tree of home's repository at path; None when git cannot say."""
    try:
        return path in [Path(tree["path"]).resolve() for tree in worktrees(home)]
    except (Refused, OSError):
        return None


def undo_dispatch(run: Run, plan: dict, now: datetime, attempt: str, home: Path, path: Path | None,
                  branch: str | None, start: str | None, made: dict, what: str) -> "Failed":
    """Take out the work tree, the branch while it holds nothing new, and the attempt; return the Failed that says
    what is left. It raises nothing. The work tree counts as made once `git worktree add` started: whatever git lists
    at the path is removed, then the folder (empty or missing before the add). The release is dated `now`, the time
    of the failure, or the run's last event when one was written later while the dispatch ran."""
    left = []
    if made["worktree"] and path is not None:
        if listed_at(home, path) is not False:
            removed = git(home, "worktree", "remove", "--force", "--force", str(path))
            if (removed is None or removed.returncode != 0) and listed_at(home, path) is not False:
                left.append(f"the work tree {path}")
        if not left and path.exists():
            try:
                shutil.rmtree(path)
            except OSError:
                left.append(f"the folder {path}")
    if made["branch"] and branch is not None:
        tip = commit_of(home, f"refs/heads/{branch}")
        if tip is not None and tip == start:
            deleted = git(home, "branch", "-D", "--end-of-options", branch)
            if deleted is None or deleted.returncode != 0:
                left.append(f"the branch {branch}")
        elif tip is not None:
            left.append(f"the branch {branch} (it has commits)")
    kept = f"; kept: {', '.join(left)}" if left else ""
    reason = " ".join(f"dispatch: {what}".split())[:300]
    try:
        change(run, plan, argparse.Namespace(command="release", attempt=attempt, reason=reason), now, catch_up=True)
    except Exception as error:  # whatever stopped the release, the manager gets the command to paste
        command = shlex.join([sys.executable, str(Path(__file__).resolve()), "--dir", str(run.dir.parent),
                              "release", run.name, attempt, "--reason", reason])
        return Failed(f"dispatch of {attempt}: {what}{kept}. Releasing it failed too ({error}): the attempt may "
                      f"still be reserved. Release it with: {command}")
    return Failed(f"dispatch of {attempt}: {what}{kept}; the attempt was released (no attempt or breaker point "
                  "spent)")


TICKET_NUMBER = re.compile(r"Ticket\s+#?([^\s:]+)\s*:\s*(.*)", re.IGNORECASE)
DEPLOYED = re.compile(r"deployed\s+to\s", re.IGNORECASE)  # what follows the ticket in the template's blocker form


def ticket_lines(text: str) -> list[str]:
    """The lines of a ticket outside ``` fences."""
    lines, fenced = [], False
    for line in text.splitlines():
        if line.startswith("```"):
            fenced = not fenced
        elif not fenced:
            lines.append(line.rstrip())
    return lines


def read_ticket(text: str) -> dict | str:
    """Heading, status, check, and blockers of one ticket file as the template writes them; a reason (text) when
    the file is not a ticket. The check and status are as written: the rules on them are the plan's."""
    lines = ticket_lines(text)
    heading = next((line[2:].strip() for line in lines if line.startswith("# ")), None)
    if heading is None:
        return "no '# ' heading"
    match = TICKET_NUMBER.fullmatch(heading)
    number, title = (match[1], match[2].strip()) if match else (None, heading)
    status = [line[7:].strip() for line in lines if line.startswith("Status:")]
    if not status:
        return "no 'Status:' line"
    if not title:
        return "the heading has no title"
    blockers, inside = [], False
    for line in lines:
        if line.startswith("#"):
            inside = line.strip().lower() == "## blocked by"
        elif inside and line[:2] in ("- ", "* ") and line[2:].strip():
            blockers.append(line[2:].strip())
    checks = [line[6:].strip() for line in lines if line.startswith("Check:")]
    models = [line[6:].strip() for line in lines if line.startswith("Model:")]
    efforts = [line[7:].strip() for line in lines if line.startswith("Effort:")]
    return {"number": number, "title": title, "status": status, "check": checks, "blockers": blockers,
            "model": models, "effort": efforts}


def suggested(lines: list[str]) -> str | None:
    """The one value a ticket's `Model:` or `Effort:` lines hold, or None (none, empty, a <placeholder>, or two)."""
    if len(lines) != 1:
        return None
    text = lines[0]
    return None if not text or text.lower() == "none" or re.fullmatch(r"<[^<>]*>", text) else text


def ticket_suggestion(ticket: dict) -> dict | None:
    """{model, effort} a ticket suggests for its leaf, a missing one null; None when it suggests neither."""
    found = {key: suggested(ticket.get(key, [])) for key in ("model", "effort")}
    return found if any(found.values()) else None


def ticket_command(checks: list[str]) -> str | None:
    """The one command a ticket's `Check:` lines hold, or None."""
    if len(checks) != 1:
        return None
    text = checks[0]
    if len(text) > 2 and text[0] == text[-1] == "`" and "`" not in text[1:-1]:
        text = text[1:-1].strip()
    return None if not text or re.fullmatch(r"<[^<>]*>", text) else text


def named_tickets(tickets: list[dict], text: str) -> list[dict]:
    """The tickets `text` names: by id or file stem, or as a bare NN or #NN, the number of the heading."""
    hit = [t for t in tickets if text in (t["id"], t["stem"])]
    number = re.fullmatch(r"#?([0-9]+)", text)
    if not hit and number:
        hit = [t for t in tickets if (t["number"] or "").isdigit() and int(t["number"]) == int(number[1])]
    return hit


def draft_plan(folder: Path, only: list[str] | None) -> dict:
    """The items of a plan from the ticket files in `folder`; see Tickets in the module docstring."""
    if not folder.is_dir():
        raise Refused(f"{folder}: no such tickets folder")
    tickets, ignored = [], []
    for path in sorted(folder.glob("*.md")):
        if path.name.startswith(".") or not path.is_file():
            continue
        try:
            found = read_ticket(path.read_text(encoding="utf-8-sig"))
        except (OSError, UnicodeDecodeError):
            found = "not readable as UTF-8 text"
        ascii_stem = unicodedata.normalize("NFKD", path.stem).encode("ascii", "ignore").decode()
        name = re.sub(r"\.{2,}", ".", re.sub(r"[^A-Za-z0-9._-]+", "-", ascii_stem)).strip("-_.")
        if isinstance(found, dict) and not name:
            found = "the file name holds no letter or digit"
        if isinstance(found, str):
            ignored.append({"file": path.name, "reason": found})
        else:
            tickets.append({**found, "id": name, "stem": path.stem, "file": path.name})
    for one in tickets:
        twins = [other["file"] for other in tickets if other["id"] == one["id"]]
        if len(twins) > 1 or one["id"] == "final":
            raise Refused(f"id {one['id']!r} comes from {', '.join(twins)}: rename a file (final is reserved)")
    keep = {t["id"] for t in tickets}
    if only:
        picked = [pick for pick in only if not any(pick in (t["id"], t["stem"]) for t in tickets)]
        if picked:
            raise Refused(f"--only names no ticket: {', '.join(picked)}")
        keep = {t["id"] for t in tickets if t["id"] in only or t["stem"] in only}
    state = {t["id"]: " ".join(t["status"][0].lower().split()) if len(t["status"]) == 1 else None for t in tickets}
    todo = {t["id"] for t in tickets if state[t["id"]] == "todo"}
    items, missing, confirm, skipped, unresolved, conditions, suggestions = [], [], [], [], {}, {}, {}
    for one in (t for t in tickets if t["id"] in keep):
        iid = one["id"]
        if iid not in todo:
            skipped.append({"id": iid, "reason": f"Status: {state[iid] or '(empty)'}"
                            if state[iid] is not None else "more than one Status: line"})
            continue
        after = []
        for text in one["blockers"]:
            hit, more, why = named_tickets(tickets, text), False, None
            first, rest = (text.split(None, 1) + [""])[:2]
            first = first.rstrip(",;:.")
            if not hit and rest and DEPLOYED.match(rest):  # the template's `<NN> deployed to <env>, ...`
                hit, more = named_tickets(tickets, first), True
            elif not hit and rest and (named_tickets(tickets, first) or re.fullmatch(r"#?[0-9]+", first)):
                why = (f"starts with {first!r}, which looks like a ticket, but is not the form `<NN> deployed to "
                       "<env>, ...`")
            if why is not None or len(hit) != 1:
                why = why or (f"matches {', '.join(t['id'] for t in hit)}" if hit else
                              "does not start with a ticket number or id of the folder" if rest
                              else "names no ticket in the folder")
            elif hit[0]["id"] == iid:
                why = "is the ticket itself"
            elif state[hit[0]["id"]] == "done":
                if more:
                    conditions.setdefault(iid, []).append({
                        "blocker": text, "ticket": hit[0]["id"],
                        "reason": f"{hit[0]['id']} is done, and the line asks for more than its merge"})
                continue
            elif hit[0]["id"] not in todo:
                why = f"{hit[0]['id']} is Status: {state[hit[0]['id']]}, not done"
            elif hit[0]["id"] not in keep:
                why = f"{hit[0]['id']} is left out by --only"
            else:
                if hit[0]["id"] not in after:
                    after.append(hit[0]["id"])
                if more:
                    conditions.setdefault(iid, []).append({
                        "blocker": text, "ticket": hit[0]["id"],
                        "reason": f"in after; the merge of {hit[0]['id']} alone does not meet the rest of the line"})
                continue
            unresolved.setdefault(iid, []).append({"blocker": text, "reason": why})
        check = ticket_command(one["check"])
        if check is None:
            missing.append(iid)
        else:
            confirm.append({"id": iid, "file": one["file"]})
        items.append({"id": iid, "title": one["title"], "check": check, "after": after})
        if ticket_suggestion(one) is not None:
            suggestions[iid] = ticket_suggestion(one)
    return {"items": items, "missing_check": missing, "checks_to_confirm": confirm, "skipped": skipped,
            "unresolved_blockers": unresolved, "blocker_conditions": conditions, "ignored": ignored,
            "suggestions": suggestions}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__.split("\n\n")[0],
        epilog=__doc__.split("\n\n", 1)[1], formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--dir", type=Path, help=f"runs directory (default: {default_dir()})".replace("%", "%%"))
    parser.add_argument("--now", help="ISO 8601 time to act at, instead of the clock (for tests)")
    commands = parser.add_subparsers(dest="command", required=True)
    shape = __doc__[__doc__.index("Plan file given to `start`"):__doc__.index("\n\nCommands (")]
    sub = commands.add_parser("start", help="open a run from a plan file", epilog=shape,
                              formatter_class=argparse.RawDescriptionHelpFormatter)
    sub.add_argument("run")
    sub.add_argument("--plan", type=Path, required=True)
    sub.add_argument("--transcript", type=Path, metavar="FILE",
                     help="this session's transcript, when it is not found from CLAUDE_CODE_SESSION_ID")
    for name in ("next", "status"):
        commands.add_parser(name, help=f"{name} of a run").add_argument("run")
    sub = commands.add_parser("claim", help="open the next attempt of a ready item")
    sub.add_argument("run")
    sub.add_argument("item")
    sub.add_argument("--change", help="what this retry does differently (required from the second attempt)")
    sub.add_argument("--from", dest="start", metavar="SHA",
                     help="the commit the attempt starts from (default: HEAD of the item's dir)")
    sub.add_argument("--base", metavar="COMMIT", help="the base for the review diff (default: the start commit)")
    sub = commands.add_parser("dispatch", help="claim, add the work tree, run the setup, and write the brief")
    sub.add_argument("run")
    sub.add_argument("item")
    sub.add_argument("--change", help="what this retry does differently (required after a failed or rejected one)")
    sub.add_argument("--from", dest="start", metavar="REF",
                     help="the commit the attempt starts from (default: the tip of go-on/RUN/run in git, or the "
                          "sha of a rejected last attempt)")
    sub.add_argument("--base", metavar="REF", help="the base for the review diff (default: the start commit)")
    sub.add_argument("--fresh", action="store_true",
                     help="after a rejected attempt, start from the tip of go-on/RUN/run instead of keeping its work")
    place = sub.add_mutually_exclusive_group()
    place.add_argument("--worktree", type=Path, metavar="DIR", help="where to add the work tree (see Dispatch)")
    place.add_argument("--no-worktree", action="store_true",
                       help="a session worker whose launcher makes its own work tree: claim and brief only")
    sub.add_argument("--setup", metavar="CMD", help="a shell command run in the new work tree, instead of the plan's "
                                                    "worktree_setup")
    sub.add_argument("--notes", type=Path, metavar="FILE",
                     help="the run notes for NOTES in the brief (default: notes.md in the run's dir, if any)")
    sub.add_argument("--model", help="the model for this attempt's brief instead of the row's (needs --change)")
    sub.add_argument("--effort", help="the effort for this attempt's brief instead of the row's (needs --change)")
    sub = commands.add_parser("attach", help="record the worker of an attempt")
    sub.add_argument("run")
    sub.add_argument("attempt")
    sub.add_argument("--worker", required=True)
    sub.add_argument("--worktree", type=Path, help="the work tree the worker commits in (required in git)")
    sub = commands.add_parser("seen", help="record that the worker of a running attempt reported working")
    sub.add_argument("run")
    sub.add_argument("attempt")
    sub = commands.add_parser("check", help="run the item's check, or the final check, and keep a receipt")
    sub.add_argument("run")
    sub.add_argument("attempt", nargs="?")
    sub.add_argument("--final", action="store_true", help="run final_check instead of an attempt's check")
    sub.add_argument("--cwd", type=Path,
                     help="the run branch's work tree for --final; for an attempt, only the attached work tree")
    sub.add_argument("--untracked-ok", action="store_true",
                     help="the untracked files in DIR are caches or build output; list them in the receipt")
    sub = commands.add_parser("mutate", help="revert the code of a passed attempt in a copy and run its check")
    sub.add_argument("run")
    sub.add_argument("attempt")
    sub.add_argument("--setup", help="a shell command run before each check in the copy (install, build)")
    sub.add_argument("--if-missing", action="store_true", help="wait for the lock and print an existing result")
    sub = commands.add_parser("verdict", help="a reviewer decides a judged attempt")
    sub.add_argument("run")
    sub.add_argument("attempt")
    choice = sub.add_mutually_exclusive_group(required=True)
    choice.add_argument("--pass", dest="verdict", action="store_const", const=True)
    choice.add_argument("--fail", dest="verdict", action="store_const", const=False)
    sub.add_argument("--by", required=True, help="the reviewer; not the attempt's worker")
    sub.add_argument("--note")
    sub.add_argument("--findings", type=Path, metavar="FILE",
                     help=f"the reviewer's findings, a non-empty text file (required with --fail; the first "
                          f"{FINDINGS_MAX} characters are kept)")
    sub.add_argument("--sha", help="the commit the reviewer read; refused as a stale report unless it is the "
                                   "attempt's sha")
    sub = commands.add_parser("fail", help="give up on an attempt")
    sub.add_argument("run")
    sub.add_argument("attempt")
    sub.add_argument("--reason", required=True)
    sub = commands.add_parser("release", help="end an attempt without failing it")
    sub.add_argument("run")
    sub.add_argument("attempt")
    sub.add_argument("--reason", required=True)
    sub = commands.add_parser("merged", help="record that a done item is in the run branch")
    sub.add_argument("run")
    sub.add_argument("item")
    sub.add_argument("--into", help="a commit on the run branch that holds the item (default: the run branch)")
    sub = commands.add_parser("ask", help="record a question for the user")
    sub.add_argument("run")
    sub.add_argument("--item")
    sub.add_argument("--text", required=True)
    sub.add_argument("--kind", choices=ASK_KINDS, default="question",
                     help="confirmation: a yes or no on an action the manager then takes (default: %(default)s)")
    sub.add_argument("--level", type=int,
                     help="a dependency level's blocking drift or off-shape check: no item is ready until answered")
    sub = commands.add_parser("answer", help="record the user's answer")
    sub.add_argument("run")
    sub.add_argument("q")
    sub.add_argument("--text", required=True)
    sub = commands.add_parser("note", help="record a decision the manager took mid-run")
    sub.add_argument("run")
    sub.add_argument("--item")
    sub.add_argument("--text", required=True)
    sub.add_argument("--path", metavar="FILE[:LINE]",
                     help="an existing file the decision changed or rests on (relative: from the item's dir with "
                          "--item, else from the current dir)")
    sub = commands.add_parser("skip", help="drop an item")
    sub.add_argument("run")
    sub.add_argument("item")
    sub.add_argument("--reason")
    sub = commands.add_parser("stop", help="refuse claims until resume")
    sub.add_argument("run")
    sub.add_argument("--reason")
    sub = commands.add_parser("resume", help="clear a stop, reset the breaker, add budget")
    sub.add_argument("run")
    sub.add_argument("--ack", action="store_true", required=True, help="the user confirmed going on")
    sub.add_argument("--minutes", type=int, default=0, help="minutes to add to the budget")
    sub.add_argument("--transcript", type=Path, metavar="FILE",
                     help="this session's transcript, when it is not found from CLAUDE_CODE_SESSION_ID")
    sub = commands.add_parser("transcript", help="record the managing session's transcript for the report's audit")
    sub.add_argument("run")
    sub.add_argument("--path", type=Path, metavar="FILE",
                     help="the transcript file (default: found from CLAUDE_CODE_SESSION_ID)")
    commands.add_parser("list", help="every run")
    sub = commands.add_parser("plan", help="draft the plan's items from a folder of tickets (no run, writes nothing)")
    sub.add_argument("--tickets", type=Path, required=True, metavar="DIR", help="the folder of ticket files")
    sub.add_argument("--only", nargs="+", metavar="ID", help="keep these ticket ids (file stems also work)")
    sub = commands.add_parser("leftovers", help="list a run's branches and work trees, and which are safe to remove")
    sub.add_argument("run")
    sub.add_argument("--in", dest="into", required=True, metavar="REF",
                     help="the ref the tips must be in, e.g. origin/main after a fetch (required: no default branch "
                          "is guessed; a squash merge reads as not contained)")
    args = parser.parse_args(argv)

    try:
        try:
            now = datetime.fromisoformat(args.now) if args.now else datetime.now().astimezone()
        except ValueError:
            raise Refused(f"--now {args.now!r} is not an ISO 8601 time") from None
        now = now if now.tzinfo else now.astimezone()
        try:
            root = (args.dir or default_dir()).expanduser()
        except (RuntimeError, UnicodeError):  # `~user` with no such user; UnicodeError: a name no user can have
            name = "--dir" if args.dir else "XDG_STATE_HOME"
            raise Refused(f"{name}: no home folder for {str(args.dir or default_dir())!r}") from None
        if args.command == "plan":
            result = draft_plan(args.tickets.expanduser(), args.only)
        elif args.command == "list":
            result = []
            for path in sorted(root.glob("*/plan.json")):
                if NAME.fullmatch(path.parent.name):
                    run = Run(root, path.parent.name)
                    try:
                        plan = run.plan()
                        state = run.state(plan, now)
                        stop = state.stop()
                        result.append({"run": run.name, "goal": plan["goal"], "stop": stop,
                                       "reached_user": {"total": state.reached_user(stop)["total"]}})
                    except Refused as error:
                        result.append({"run": run.name, "error": str(error)})
        else:
            run = Run(root, args.run)
            if args.command == "start":
                result = start(run, args.plan, now, args.transcript)
            else:
                plan = run.plan()
                if args.command == "next":
                    result = run.state(plan, now).next(run.name)
                elif args.command == "status":
                    result = run.state(plan, now).status(run.name)
                elif args.command == "leftovers":
                    result = leftovers(run.name, plan, args.into)
                elif args.command == "mutate":
                    result = mutate(run, plan, args.attempt, args.setup, now, if_missing=args.if_missing)
                elif args.command == "dispatch":
                    result = dispatch(run, plan, args, now, clock=args.now is None)
                elif args.command == "check":
                    result = check(run, plan, args.attempt, args.final, args.cwd, now, args.untracked_ok,
                                   clock=args.now is None)
                else:
                    result = change(run, plan, args, now)
    except Refused as error:
        print(f"{error.label}: {error}", file=sys.stderr)
        return error.code
    print(json.dumps(result, separators=(",", ":"), ensure_ascii=args.command == "mutate"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
