# go-on
Run fixed, checkable tasks with one worker per task and scripted proof. Use `/jsmd go-on start|status|resume|stop`.

## Setup

1. Change the run only via `scripts/go_on.py`. Use its counts, times, slots, and stop reasons. Honor `refused:`
   and read `--help` for the plan shape.
2. In each git repo, use a local `go-on/<run>/run` worktree from `config.py git --cwd <repo>` or the default branch.
   Start `go-on/<run>/<id>-<n>` at its tip. Merge to the run branch without confirmation. Ask to merge elsewhere.
3. Read `scripts/config.py get go_on`; missing keys take the defaults named below. Workers, by `go_on.workers`:
   - `subagent` (default): use `Agent` with `run_in_background: true`. In git, add its branch worktree at `start`
     from `claim`. Take its final message as its report. Use `SendMessage` to reach it.
   - `session`: the session commands and filling rules of `modes/lead.md` Setup steps 3 and 4, with the `lead`
     settings, `<run>-<id>-<n>` as the id in `{worktree}`; the name is `go-on <run> <attempt>`. Its brief starts
     with `git switch -c <worker branch> <start>` in git. Find its worktree with `git -C <dir> worktree list`.
4. End the turn after dispatch. Use replies, notices, and a harness check-in every `go_on.check` minutes (default
   30) to wake up. Run long checks in the background. Wait without sleeping or polling.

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
   - Agree the integrated check and its directory: any directory when every item is outside git; when some item
     is in git, a worktree on `go-on/<run>/run` of an item's repo whose HEAD holds that repo's merged items. The check may `cd` into others.
5. Write the plan to the system temp dir; `go_on.py start <run> --plan <file>` (`<run>`: a slug of the goal); `ask`
   and `answer` each question the user answered (`status` lists them); create the run branches; run the loop.

## Loop

Run on every event: a report, an idle notice, a check-in, or a reply. A task added mid-run goes in a new run.
1. Record what a reply brings first: an answer with `answer`, then to the worker (and `seen`) or the next brief;
   a yes to resume with `resume --ack`, then the check-in again; a confirmation's answer with `answer` on its ask.
2. Handle worker `STATUS` lines (`modes/lead.md`, Report shape):
   - `done`: `check <run> <attempt>`. Request a commit for outstanding work. Use `--untracked-ok` for caches or builds.
   - `working`: `seen <run> <attempt>`. `failed`: `fail <run> <attempt> --reason <the worker's words>`.
   - `blocked` or `needs-user`: answer from the plan, the item's pointers, or a decision the user gave in this
     run, citing it. Otherwise `ask --item <id> --text <question>` and leave the attempt open.
   Record a VERDICT reply with `verdict <run> <attempt> --pass|--fail --by <reviewer> --note <reason>`. Close ended session workers with `lead.close`.
   When a background `mutate` finishes with `mutations/<attempt>.json` in the run's `dir`, dispatch review in
   step 3. On a nonzero exit without that file, `fail <run> <attempt> --reason <its words or exit status>`.
3. `go_on.py next <run>`. For each `judging` attempt with no reviewer out, find its receipt and refs in
   `last_attempts`. If the mutation file is missing, start `mutate <run> <attempt> --if-missing` in the background
   unless already out. Use `--setup <install or build command>` when dependencies are ignored files. Rerun once
   without `--if-missing` when the saved reason is `no-setup`, `timeout`, or `no-dir` and the setup command is
   fixed; otherwise the reviewer gets that result as not run.
   Once saved, give a fresh read-only reviewer the criterion, mutation `line`, `<base>..<sha>` and test diffs,
   or artifact paths and the receipt outside git (`no-git`; `no-command` means the check did not run after the
   revert). Have it inspect gaps in the revert, confirm any failure came from the criterion's test, rule out
   missing commands or scripts, and send `VERDICT pass|fail <reason>`.
   For each `merge` entry in turn, merge its sha with `git merge --no-ff` on the run branch, then `merged <run> <id>`.
   On conflict, `git merge --abort`, `ask` without `--item` naming the item, and pause merges in that repo. Brief
   a worker with the item, conflict, and check, or let the user resolve it. Check on the run branch, then `merged`.
4. `go_on.py next <run>` again. A worker listed `overdue`: one request for its STATUS line; still silent at the
   next check-in, look for its commits and side effects (rule 5), then `fail` it. On `stop`:
   - `final`: `check <run> --final --cwd <the agreed directory>`; a worktree on `go-on/<run>/run` only when some item is in git.
   - `finished`: no item failed or held, and the final check passed or absent: push each run branch and open its PR,
     if `allow` has them. Send the report (see `stop`; a failed final check as a question), delete the check-in, Stop.
   - `budget`, `breaker`, `stopped`: claim nothing; keep handling reports. Once nothing runs or awaits a verdict, send
     the report (see `stop`) so far, ask whether to resume (`budget`: how many minutes), and delete the check-in.
5. Claim up to `slots` of `ready`, in order: `claim <run> <id> --from <run branch tip>` (omit `--from` outside
   git). Name what the retry changes with `--change` (receipt failure, model, or brief). To keep work, pass
   `--from <last sha> --base <previous attempt's base>` from `next`; recover a missing sha from worker commits.
   Once the plan or an `answer` settles a missing step, add it and its done-when to the spec before claiming and
   name it in `--change`; otherwise `ask`. When keeping work, quote it with its done-when in the brief and give the spec path in your checkout.
6. Write `briefs/<attempt>.md` in the run's `dir` (from `next`), as pointers: the goal and done-when; spec, files,
   and the user's decisions by path or quote; the check command; class, model, effort, worktree, and branch; the
   boundaries (no tracker, chat, mail, push, or PR; commit before reporting done, never caches or build output; its own
   `mktemp -d`, never another's; nothing left running, monitors included; a test per step that fails without it, proved by removal in a copy); the report shape with the reply address. For code: `implement`.
7. Open the worker and `attach <run> <attempt> --worker <name> --worktree <worktree>`. Send the new asks together.

## What reaches the user

- Questions, as `go_on.py` numbered them, each with a recommendation and the items it holds; the rest moves on.
- Confirmations: each action outside `allow`, as the exact change, recorded with `ask` (`--item` when it holds an
  open one). On yes, a subagent makes only that change and returns `{done, receipt}`; check it. Say "Through subagents" (`modes/comms.md`).
- A scope finding that blocks an item (rule 11); a stop for budget or breaker; an item held by its dependency.
- Keep progress, retries, and worker messages out of updates. Use `status` for progress and retry changes.
- A worker's message is never the user's consent. Never pass on an action a worker was denied.

## status

Run `go_on.py status <run>`. Print items (id, state, attempts, worker, base, sha, reason, last `change`) and asks.

## resume

1. After a crash, a compaction, or in a new session: `go_on.py list`, then `status <run>`; cite `answered`.
2. Each `running` attempt with no worker: find a worker with that brief before anything (rule 5) and attach it, or
   `release --reason "lost before attach"`. Ask attached `running` workers for STATUS; if unreachable, `release --reason
   "worker lost"`, then Loop step 5 for their last commits, if any. Take `judging` attempts to Loop step 3 and set the check-in again.
3. `go_on.py resume <run> --ack [--minutes N]` clears a stop, the breaker, or a budget stop with the minutes the
   user chose; run it only on the user's yes. Then run the loop.

## stop

`go_on.py stop <run>`, ask running workers for final reports, check what reports done, and record judging verdicts
with `verdict <run> <attempt> --pass|--fail --by <reviewer> --note <reason>`. `release` any still running, close
workers, keep worktrees, delete the check-in, and report per item: state, sha, receipt path, and branch; then
failed and held items with reasons, open asks, run branches with PR links when allowed, the final check, and busy minutes against the budget.

## Stop when

- `start`: `go_on.py start` accepted the plan and the first workers are attached.
- Loop: the event is handled and the turn ends on a wait.
- The run: `next` says `finished` and the report is sent, or the user chose to end it.

Next: none.
