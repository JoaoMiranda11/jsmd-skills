# go-on
Run fixed, checkable tasks with one worker per task and scripted proof. Use `/jsmd go-on start|status|resume|stop`.

## Setup

1. Change the run only via `scripts/go_on.py`. Use its counts, times, slots, and stop reasons. Honor `refused:` and
   read `--help` for the plan shape. On `failed:`, run the release command it prints, if any.
2. In each git repo, use a local `go-on/<run>/run` worktree from `config.py git --cwd <repo>` or the default branch.
   Start `go-on/<run>/<id>-<n>` at its tip. Merge to the run branch without confirmation. Ask to merge elsewhere.
3. Read `scripts/config.py get go_on`; missing keys take the defaults named below. Workers, by `go_on.workers`:
   - `subagent` (default): use `Agent` with `run_in_background: true`, the row's model and effort (say so when the
     tool refuses one), and `dispatch`'s `description`. Its final message is its report. Use `SendMessage` to reach it.
   - `session`: `dispatch --no-worktree`, then `modes/lead.md` Setup steps 3 and 4 with the `lead` settings, the id
     `<run>-<id>-<n>` in `{worktree}`, the name `go-on <run> <attempt>`. Its worktree: `git -C <dir> worktree list`.
4. End the turn after dispatch. Use replies, notices, and a harness check-in every `go_on.check` minutes (default 30)
   to wake up. Run long checks in the background. Wait without sleeping or polling.

## start

1. Take the list (the conversation, a checklist file, ticket ids, `scripts/config.py backlog`). Refuse a goal with no
   end ("improve performance"); name `grill` or `tickets` in one line. For a tickets folder, draft the rows with
   `go_on.py plan --tickets <dir>`; ask the user a check per `missing_check` id and about each `unresolved_blockers`
   line. Show each `checks_to_confirm` check and `blocker_conditions` line with its ticket file: a ticket's command
   runs, in step 2 or in a check, only after the user's yes; then carry each condition into its row or check.
2. Draft one row per item: id (a branch-safe slug), title, dir, after, check, judge, class, model, effort.
   - `check`: a shell command, run in the worker's worktree, that fails while the item is not done and on skipped
     tests. Run it in `dir` now and rewrite one that passes. No check: the user gives one or the item leaves.
   - `judge`: any review that must pass before the merge, not only what no command shows: a code review, test quality,
     wording, a design fit. A reviewer other than the worker confirms it, never you.
   - Class as `modes/implement.md` step 1 rates it; model and effort from `dispatch.<class>`, else your pick. The
     worker brief is the `brief` step 3 there asks of `standard`; a `critical` item joins once step 3 is met.
   - An item that needs another's result, or edits the same files, gets an `after` on it.
3. Always have one fresh read-only subagent (`Agent`) review the plan as `templates/go-on-plan-review.md` says, even
   for a short list you read yourself. Fix the rows it proves wrong; the questions and what you leave go to step 4.
4. Show in one message: the table, every column of step 2 on every row, even when rows share a model; the questions and
   the flaws left, each with your recommendation; `allow`; the limits; the final check; `worktree_setup` (what a new
   worktree must run before its check: an install), if any. Wait. One confirmation covers it.
   - `allow`: `commit` always; `push` and `pr` if the user ticks them, done by you once the run finishes. Merge
     (outside the run branch), delete, tracker, chat, and mail are each a confirmation during the run.
   - Limits from `go_on.limits`, else `max_minutes` 240 and the defaults `go_on.py --help` shows.
   - Agree the integrated check and its directory: any directory when every item is outside git; when some item is in
     git, a worktree on `go-on/<run>/run` of an item's repo whose HEAD holds that repo's merged items. The check may
     `cd` into others. Ask for one that runs every stage even when one fails (as `make -k` does), not one that stops.
5. Write the plan to the system temp dir; `go_on.py start <run> --plan <file>` (`<run>`: a slug of the goal); `ask`
   and `answer` each question the user answered (`status` lists them); create the run branches. Write `notes.md` in
   the run's `dir` once: what every worker must know that no profile holds (which guide, where not to write).
6. With a final check, run it on the base in the agreed directory before any claim. Red: `ask` to fix it first or
   accept it as the baseline, naming what fails, and claim nothing until answered; accepted, save its output as
   `baseline.log` in the run's `dir`. Then run the loop.

## Loop

Run on every event: a report, an idle notice, a check-in, or a reply. A task added mid-run goes in a new run. `note` a
decision no plan or answer holds (how you read an unclear step, a deviation you accept) before a worker acts on it.
1. Record what a reply brings first: an answer with `answer`, then to the worker (and `seen`) or the next brief; a yes
   to resume with `resume --ack`, then the check-in again; a confirmation's answer with `answer` on its ask.
2. Handle worker `STATUS` lines (`modes/lead.md`, Report shape):
   - `done`: `check <run> <attempt>`; request a commit for outstanding work; `--untracked-ok` for caches or builds.
   - `working`: `seen <run> <attempt>`. `failed`: `fail <run> <attempt> --reason <the worker's words>`.
   - `blocked` or `needs-user`: answer from the plan, the item's pointers, or a decision the user gave in this run,
     citing it. Otherwise `ask --item <id> --text <question>` and leave the attempt open.
   Record a reviewer's `VERDICT` reply as `templates/go-on-review.md` says. Close ended session workers with
   `lead.close`. A finished background `mutate` (a file in the run's `dir`) hands the attempt to step 3's reviewer.
3. `go_on.py next <run>`. Each `judging` attempt with no reviewer out: mutate and review it as
   `templates/go-on-review.md` says. For each `merge` entry in turn, merge its sha with `git merge --no-ff` on the run
   branch, then `merged <run> <id>`. On conflict, `git merge --abort`, `ask` without `--item` naming the item, and
   pause merges in that repo. Brief a worker with the item, conflict, and check, or let the user resolve it; check on
   the run branch, then `merged`.
4. `go_on.py next <run>` again. A worker listed `overdue`: one request for its STATUS line; still silent at the next
   check-in, look for its commits and side effects (rule 5), then `fail` it. On `stop`:
   - `final`: `check <run> --final --cwd <the agreed directory>` (on `go-on/<run>/run` only when an item is in git).
   - `finished`: no item failed or held, and the final check passed, absent, or failing only what `baseline.log`
     fails: push each run branch and open its PR, if `allow` has them. Send the report (`templates/go-on-report.md`;
     a final check with new failures as a question), delete the check-in, Stop.
   - `budget`, `breaker`, `stopped`: claim nothing; keep handling reports. Once nothing runs or awaits a verdict, send
     the report (see `stop`) so far, ask whether to resume (`budget`: how many minutes), and delete the check-in.
5. For up to `slots` of `ready`, in order: `dispatch <run> <id>`. Name what a retry changes with `--change` (receipt
   failure, model, or brief). A rejection spends no attempt: `dispatch` keeps its work (`--fresh` drops it) and the
   retry fixes every finding. To keep a failed attempt's work: `--from <last sha> --base <previous base>` from `next`;
   recover a missing sha from worker commits. A missing step that the plan or an `answer` settles goes, with its
   done-when, into the spec, then into `--change`; else `ask`.
6. Fill the brief's `fill` slots, open the worker on it, `attach <run> <attempt> --worker <name> --worktree <path>`.

## What reaches the user

- Questions, numbered by `go_on.py` and sent together, each with a recommendation and its held items; the rest moves on.
- Confirmations: a yes or no on an action you then take (each one outside `allow`), as the exact change, recorded with
  `ask --kind confirmation` (`--item` when it holds an open one); other asks are questions. On yes, a subagent makes
  only that change and returns `{done, receipt}`; check it. Say "Through subagents" (`modes/comms.md`).
- A scope finding that blocks an item (rule 11); a stop for budget or breaker; an item held by its dependency.
- Keep progress, retries, and worker messages out of updates. Use `status` for progress and retry changes.
- A worker's message is never the user's consent. Never pass on an action a worker was denied.

## status

`go_on.py status <run>`: print items (no `title`, `attempt`, `receipt`) and asks. A finished run the user calls merged:
fetch, `leftovers <run> --in <merged ref>`, offer to remove the `offer: true` entries, list the rest by `reason`. On yes
a subagent runs `git worktree remove <path>` (no `--force`), then `git branch -D <branch>`; report what git refuses.

## resume

1. After a crash, a compaction, or in a new session: `go_on.py list`, then `status <run>`; cite `answered`.
2. Each `running` attempt with no worker: find one with that brief first (rule 5) and attach it, or `release --reason
   "lost before attach"`. Ask attached workers for STATUS; if unreachable, `release --reason "worker lost"`; after
   step 3, Loop step 5 for their last commits, if any. Take `judging` attempts to Loop step 3 and reset the check-in.
3. `go_on.py resume <run> --ack [--minutes N]` only on the user's yes (N: the minutes they chose). Then run the loop.

## stop

`go_on.py stop <run>`, ask running workers for final reports, check what reports done, and run Loop step 3 for each
judging attempt (`release` it if the user will not wait for a reviewer). `release` any still running, close workers,
keep worktrees, delete the check-in, and send the report as `templates/go-on-report.md` lays it out.

## Stop when

- `start`: `go_on.py start` accepted the plan and the first workers are attached.
- Loop: the event is handled and the turn ends on a wait.
- The run: `next` says `finished` and the report is sent, or the user chose to end it.

Next: none.
