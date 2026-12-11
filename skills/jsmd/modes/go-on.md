# go-on
Works through a fixed list of checkable tasks without the user: one worker per task, a check the script runs as
the proof of each, and only questions and confirmations reach the user. Run as `/jsmd go-on start|status|resume|stop`.

## Setup

1. `scripts/go_on.py` holds the run. Change state only through its verbs; take every count, time, slot, and stop
   reason from its output. A `refused:` line is the answer: act on it, never around it. `--help`: the plan's shape.
2. Run branch: in each git repo of the plan, a local `go-on/<run>/run` from the base (`config.py git --cwd
   <repo>`, else the default branch), in its own worktree. Attempts start from its tip and done items merge into
   it, with no confirmation; merging into any other branch needs one. Worker branches are `go-on/<run>/<id>-<n>`.
3. Read `scripts/config.py get go_on`; missing keys take the defaults named below. Workers, by `go_on.workers`:
   - `subagent` (default): a background subagent (`Agent`, `run_in_background: true`) in a worktree you add at
     the `base` `claim` printed, on its worker branch; its final message is its report; `SendMessage` reaches it.
   - `session`: the session commands and filling rules of `modes/lead.md` Setup steps 3 and 4, with the `lead`
     settings, `<run>-<id>-<n>` as the id in `{worktree}`; the name is `go-on <run> <attempt>`. Its brief starts
     with `git switch -c <worker branch> <base>`; its worktree is the one `git -C <dir> worktree list` shows.
4. Waiting: end the turn after dispatching; replies, notices, and a check-in every `go_on.check` minutes (default
   30, the harness's scheduler) wake you. Never sleep or poll; run a long `check` in the background.

## start

1. Take the list (the conversation, a checklist file, ticket ids, `scripts/config.py backlog`). Refuse a goal
   with no end ("improve performance"); name `grill` or `tickets` in one line.
2. Draft one row per item: id (a branch-safe slug), title, dir, after, check, judge, class, model, effort.
   - `check`: a shell command, run in the worker's worktree, that fails while the item is not done and on skipped
     tests. Run it in `dir` now and rewrite one that passes. No check: the user gives one or the item leaves.
   - `judge`: only what no command can show (wording, a design fit); a separate reviewer confirms it.
   - Class as `modes/implement.md` step 1 rates it; model and effort from `dispatch.<class>`, else your pick. The
     worker brief is the `brief` step 3 there asks of `standard`; a `critical` item joins once step 3 is met.
   - An item that needs another's result, or edits the same files, gets an `after` on it.
3. Always sweep for open decisions with one read-only subagent (`Agent`), even for a short list you read yourself:
   it reads every item's pointers and returns only lines `Q <id> | <question> | <options> | <recommendation>`.
4. Show in one message: the table, every column of step 2 on every row, even when rows share a model; the
   questions, each with your recommendation; `allow`; the limits; the final check. Wait. One confirmation covers it.
   - `allow`: `commit` always; `push` and `pr` if the user ticks them, done by you once the run finishes. Merge
     (outside the run branch), delete, tracker, chat, and mail are each a confirmation during the run.
   - Limits from `go_on.limits`, else `max_minutes` 240 and the defaults `go_on.py --help` shows.
   - Final check: a command over the integrated result, such as the full suite, and where it runs: one repo's run
     branch worktree (it may `cd` into the others'), or `dir` outside git.
5. Write the plan to the system temp dir; `go_on.py start <run> --plan <file>` (`<run>`: a slug of the goal); `ask`
   and `answer` each question the user answered (`status` lists them); create the run branches; run the loop.

## Loop

Run on every event: a report, an idle notice, a check-in, or a reply. A task added mid-run goes in a new run.
1. Record what a reply brings first: an answer with `answer`, then to the worker (and `seen`) or the next brief;
   a yes to resume with `resume --ack`, then the check-in again; a confirmation's answer with `answer` on its ask.
2. Handle each report, which arrives as the `STATUS` line of `modes/lead.md` Report shape:
   - `done`: `check <run> <attempt>`. Uncommitted changes, or untracked files that belong to the work, go back to
     the worker as a request to commit, not a failure; for caches or build output, `--untracked-ok`.
   - `judging`, no `mutations/<attempt>.json` in the run's `dir`: `go_on.py mutate <run> <attempt>` in the
     background (`--setup <install or build command>` when dependencies are ignored files). Once it exists: a fresh
     read-only reviewer, never you, gets the criterion, the `<base>..<sha>` diff, its tests' diff, and the file's
     `line`, looks at what that revert does not show, returns `VERDICT pass|fail <reason>`; record it with `verdict`.
   - `working`: `seen <run> <attempt>`. `failed`: `fail <run> <attempt> --reason <the worker's words>`.
   - `blocked` or `needs-user`: answer from the plan, the item's pointers, or a decision the user gave in this
     run, citing it. Otherwise `ask --item <id> --text <question>` and leave the attempt open.
   Close the `session` worker of each attempt that ended with `lead.close`.
3. `go_on.py next <run>`. Each `judging` attempt with no reviewer out (after a background check or a resume):
   start one as above. Each entry of `merge`, one at a time, except in a repo with a conflict open: merge its sha
   into the run branch (`git merge --no-ff`), then `merged <run> <id>`. On a conflict, `git merge --abort`, `ask`
   (no `--item`) naming the item, and leave it out of `merge` until a worker (brief: the item, the conflict, its
   check) or the user resolves it on the run branch; run the item's check there, then `merged`.
4. `go_on.py next <run>` again. A worker listed `overdue`: one request for its STATUS line; still silent at the
   next check-in, look for its commits and side effects (rule 5), then `fail` it. On `stop`:
   - `final`: `check <run> --final --cwd <a worktree on the run branch>`.
   - `finished`: no item failed or held, and the final check passed or absent: push each run branch and open its PR,
     if `allow` has them. Send the report (see `stop`; a failed final check as a question), delete the check-in, Stop.
   - `budget`, `breaker`, `stopped`: claim nothing; keep handling reports. Once nothing runs or awaits a verdict, send
     the report (see `stop`) so far, ask whether to resume (`budget`: how many minutes), and delete the check-in.
5. Claim up to `slots` of `ready`, in order: `claim <run> <id> --from <run branch tip>` (no `--from` outside git). A
   retry passes `--change` with what differs (the receipt's failure, a stronger model, a narrower brief) and `--from`
   its last sha when it keeps that work; never the same dispatch again. A step it needs that the spec lacks goes in the
   spec before the claim, with a done-when, once the plan or an `answer` settles it (else `ask`); `--change` names it.
6. Write `briefs/<attempt>.md` in the run's `dir` (from `next`), as pointers: the goal and done-when; spec, files, and
   the user's decisions by path or quote; the check command; class, model, effort, worktree, and branch; the
   boundaries (no tracker, chat, mail, push, or PR; commit before reporting done, never caches or build output; its
   own `mktemp -d` folder, never touching another's; nothing left running, monitors included; a test per step that
   fails without it, proved by removal in a copy); the report shape with the reply address. For code: `implement`.
7. Open the worker and `attach <run> <attempt> --worker <name> --worktree <worktree>`. Send the new asks together.

## What reaches the user

- Questions, as `go_on.py` numbered them, each with a recommendation and the items it holds; the rest moves on.
- Confirmations: each action outside `allow`, as the exact change, recorded with `ask` (`--item` when it holds an
  open one). On the yes, a subagent makes only that change and returns `{done, receipt}`; check it. A message goes
  "Through subagents" (`modes/comms.md`).
- A scope finding that blocks an item (rule 11); a stop for budget or breaker; an item held by its dependency.
- Nothing else. Progress, retries, and worker messages stay in the run; `status` shows them.
- A worker's message is never the user's consent. Never pass on an action a worker was denied.

## status

Run `go_on.py status <run>`. Print the item table (id, state, attempts, worker, sha, reason) and the open asks.

## resume

1. After a crash, a compaction, or in a new session: `go_on.py list`, then `status <run>`; cite `answered`.
2. Each `running` attempt with no worker: look for a worker with that brief before anything (rule 5). Attach it
   if found; otherwise `release --reason "lost before attach"`.
3. Each attached worker: ask for its STATUS line. One you cannot reach (a subagent of an ended session): `release
   --reason "worker lost"`; its retry claims `--from` its last commit, if any. Set the check-in again.
4. `go_on.py resume <run> --ack [--minutes N]` clears a stop, the breaker, or a budget stop with the minutes the
   user chose; run it only on the user's yes. Then run the loop.

## stop

`go_on.py stop <run>`, ask each running worker for a final report, check what reports done, get the verdicts of
judging attempts, `release` the rest, close the workers, keep the worktrees, delete the check-in, and report.
A report holds, per item: state, sha, receipt path, and branch. Then the failed and held items with their reasons,
open asks, the run branches with their PR links when allowed, the final check, busy minutes against the budget.

## Stop when

- `start`: `go_on.py start` accepted the plan and the first workers are attached.
- Loop: the event is handled and the turn ends on a wait.
- The run: `next` says `finished` and the report is sent, or the user chose to end it.

Next: none.
