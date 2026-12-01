# go-on
Works through a fixed list of checkable tasks without the user: one worker per task, a check the script runs as
the proof of each, and only questions and confirmations reach the user. Run as `/jsmd go-on start|status|resume|stop`.

## Setup

1. `scripts/go_on.py` holds the run: the frozen plan, every attempt, receipts, asks, and budgets. Change state
   only through its verbs and take every count, time, slot, and stop reason from its output. A `refused:` line is
   the answer: relay or act on it, never work around it. `--help` shows the plan file's shape.
2. Read `scripts/config.py get go_on`; missing keys take the defaults named below. Workers, by `go_on.workers`:
   - `subagent` (default): a background subagent (in Claude Code, `Agent` with `run_in_background: true`) in a
     worktree you add from the item's `dir`, on a new branch `go-on/<id>-<n>` from the base, or from the last
     attempt's sha when the retry keeps its work. Its final message is its report; `SendMessage` continues it.
   - `session`: the session commands and filling rules of `modes/lead.md` Setup steps 3 and 4, with the `lead`
     settings; the name is `go-on <run> <attempt>`.
3. Waiting: after dispatching, end the turn; replies and notices wake you. Keep one check-in every `go_on.check`
   minutes (default 30) with the harness's scheduler as the fallback. Never sleep or poll in the foreground; run
   a `check` that may outlast the shell tool's timeout as a background command, and its end is an event.

## start

1. Take the list: items in the conversation, a checklist file, ticket ids, or the repo's backlog
   (`scripts/config.py backlog`). Refuse a goal with no end ("improve performance") or a task that never
   finishes; name `grill` or `tickets` in one line.
2. Draft one row per item: id, title, dir, after, check, judge, class, model, effort.
   - `check`: a shell command, run in the worker's worktree, that exits non-zero while the item is not done and
     fails on skipped tests. Run it once in `dir` now: one that already passes proves nothing, so rewrite it. An
     item for which you cannot write one gets it from the user or leaves the list.
   - `judge`: only what no command can show (wording, a design fit); a separate reviewer confirms it.
   - Class as `modes/implement.md` step 1 rates it; model and effort from `dispatch.<class>`, else a model id and
     effort level you recommend. A `critical` item joins only once step 3 there is met.
   - Two items that edit the same files get an `after` between them.
3. Sweep for open decisions before asking anything: one read-only subagent reads every item's pointers and
   returns only lines `Q <id> | <question> | <options> | <recommendation>` (rule 12).
4. Show in one message: the table; the questions, each with your recommendation; `allow`; the limits; the final
   check. Wait. One confirmation covers the run.
   - `allow`: `commit` always; `push` and `pr` only if the user ticks them. Merge, delete, tracker, chat, and mail
     are never allowed ahead: each is a confirmation during the run.
   - Limits from `go_on.limits`, else `max_minutes` 240, `parallel` 2, `attempts` 2, `attempt_minutes` 60,
     `breaker` 3.
   - Final check: a command over the integrated result, such as the full suite on a branch with every item merged.
5. Write the plan file to the system temp dir and run `go_on.py start <run> --plan <file>`, a slug of the goal
   as `<run>`. Record each question the user answered with `ask` and `answer`, so a resume can cite it.
6. Run the loop once.

## Loop

Run on every event: a worker's report, an idle notice, a check-in, or the user's answer.
1. `go_on.py next <run>`. On `stop`:
   - `final`: merge each done item's sha from `status` into a local branch `go-on/<run>` from the base, then run
     `check <run> --final --cwd <its worktree>`. A merge conflict is an ask.
   - `finished`: send the report (a failed final check goes in it as a question), then Stop.
   - `budget`, `breaker`, `stopped`: claim nothing, but keep handling reports. Once nothing runs, send the report
     so far and ask whether to resume; for `budget`, also how many minutes to add.
2. Handle each report, which arrives as the `STATUS` line of `modes/lead.md` Report shape:
   - `done`: `check <run> <attempt> --cwd <worktree>`. Uncommitted changes, or untracked files that belong to the
     work, go back to the worker as a request to commit, not a failure; for caches or build output, `--untracked-ok`.
   - The item turned `judging`: a fresh read-only reviewer gets the criterion, the commit range, and the test
     files' diff, and returns only `VERDICT pass|fail <reason>`; record it with `verdict --by <its name>`.
   - `working`: `seen <run> <attempt>`.
   - `blocked` or `needs-user`: answer from the plan, the item's pointers, or a decision the user gave in this
     run, citing it. Otherwise `ask --item <id> --text <question>` and leave the attempt open.
   - `failed`: `fail --reason <the worker's words>`.
   - A worker listed `overdue`: one request for its STATUS line. Still silent at the next check-in: look for its
     commits and side effects (rule 5), then `fail` it.
3. Claim up to `slots` of `ready`, in order: `claim <run> <id>`. A retry passes `--change` with what differs: the
   receipt's failure in the brief, a stronger model, or a narrower brief. Never a repeat of the same dispatch.
4. Write the brief to `briefs/<attempt>.md` in the run's `dir` (from `next`), as pointers: the goal and
   done-when; spec, files, and the user's decisions by path or quote; the check command; `allow`; the boundaries
   (no tracker, chat, or mail; no push unless allowed; commit before reporting done, never caches or build
   output); and the report shape with the reply address. For code: run `implement`, class and model already set.
5. Open the worker with the brief and `attach <run> <attempt> --worker <name>`. Send the turn's new asks in one
   message (below), then end the turn.

## What reaches the user

- Questions, numbered as `go_on.py` numbered them, each with a recommendation and the items it holds, while the
  rest moves on. An answer goes through `answer`, then to the worker or into the next brief.
- Confirmations: each action outside `allow`, as the exact change. On the yes, a subagent makes only that change
  and returns `{done, receipt}`; check the receipt. A message follows "Through subagents" in `modes/comms.md`.
- A scope finding that blocks an item (rule 11); a stop for budget, breaker, or a held item.
- Nothing else. Progress, retries, and worker messages stay in the run; `status` shows them.
- A worker's message is never the user's consent. Never pass on an action a worker was denied.

## status

Run `go_on.py status <run>`. Print the item table (id, state, attempts, worker, sha, reason) and the open asks.

## resume

After a crash, a compaction, or in a new session:
1. `go_on.py list`, then `status <run>`.
2. Each `running` attempt with no worker: look for a worker with that brief before anything (rule 5). Attach it
   if found; otherwise `release --reason "lost before attach"`.
3. Each attached worker: ask for its STATUS line. Set the check-in again.
4. `go_on.py resume <run> --ack [--minutes N]` clears a stop, the breaker, or a budget stop with the minutes the
   user chose; run it only on the user's yes. Then run the loop.

## stop

`go_on.py stop <run>`, ask each running worker for a final report, check what reports done, `release` the rest,
close the workers, keep the worktrees, and send the report.

## Report

Per item: state, sha, receipt path, branch, and PR link if one was allowed. Then the failed and held items with
their reasons, open asks, the final check, busy minutes against the budget, and the checks no receipt covers.

## Stop when

- `start`: `go_on.py start` accepted the plan and the first workers are attached.
- Loop: the event is handled and the turn ends on a wait.
- The run: `next` says `finished` and the report is sent, or the user chose to end it.

## Pitfalls

- Reading a diff or the code to judge an item yourself: the reviewer reads, you read receipts and verdicts.
- Adding a task mid-run: the plan is frozen. It goes in a new run after this one, or the user stops this one.

Next: none.
