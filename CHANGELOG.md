# Changelog

Versions follow [SemVer](https://semver.org). While the version is 0.x, a minor release may change how a mode
behaves. Each release is tagged `vX.Y.Z` on `main`, and the tag publishes a
[GitHub Release](https://github.com/JoaoMiranda11/jsmd-skills/releases) with the same notes.

## Unreleased

- `metrics session <id>`: one session step by step, from its transcript: seconds and tokens by what each reply did and
  the mode file it had open, before, during, and after the edits; the skill files read and read again; and each
  subagent's role, model, tokens, and seconds. It prints no text of the session.
- `metrics`: a reply written across midnight, or across `--from` or `--to`, counts its tokens once, in the window where
  it began, not in both.
- `go-on` starts its subagent workers as `builder`, and the `roles` mod starts each role as `reader`, or `builder` when
  the role writes, where those agent types are installed: a smaller context at the start. Work that needs a tool the
  type lacks (a browser, an MCP server) runs in a general subagent, as does every brief where they are not installed.
- `go-on`: the worker's brief gives the skill's folder, so a worker with no Skill tool follows
  `implement` from its files.
- `builder` may run a server or a background job while it works, and leaves none running when it replies; it names a
  check it could not run. `reader` may suggest a change where its brief asks. Copy both to `~/.claude/agents/` again.
- Less is loaded at every start: `SKILL.md` went from about 5,300 tokens to 4,800 (four characters each). What comes
  after a mode ends, how the `lead.call` name picks a mode, reading production or a remote branch, and proving a write
  after a dry run moved to `templates/router-cases.md` and `templates/shared-rules.md`, read when the case comes up.
- `roles`: the thread index rules load only when `comms` works on one thread, not in every mode.
- Scripts print their JSON on one line, with no indentation. The files they write keep their layout.
- `quiet_run.py` prints the path of the raw log only when the command failed or lines were left out.
- The repo is a Claude Code plugin and its own marketplace: the skill, called `/jsmd:jsmd`, and both session hooks
  install and update with `claude plugin`. Users of the settings.json hooks who install it should remove them.
- README: Codex installs into `~/.agents/skills`, and says how to get the skill loaded now that Codex leaves
  descriptions out of its first list (from the Codex documentation, not tested).
- `comms.py stats` and `go_on.py` (`status`, `next`, `list`) refuse a malformed line of their log, naming the file
  and line, instead of ending in a traceback.
- `roles`: the alignment input and the `situate` brief state the 400-character limit of each line, which was
  refused without having been told.
- `roles`: a note after a path in a plan's files, such as `(new)`, no longer lets another item build on the same path,
  and a `../` in the reason of a ticket's line no longer makes the item wait for every other build.
- `go-on` off POSIX (Windows): a check that leaves a process running ends when its shell does, not at the time limit.
- `quiet_run.py` prints UTF-8 under any code page, so a command whose output holds a character outside it no longer
  ends in a traceback.
- `implement` reads less for a simple change: what only some cases need in the router, `implement`, and the review
  levels moved to six templates, read when the case comes up (a mod or extension, a ticket, a worktree, a `go-on`
  worker, a conduct rule, a change outside git, a review past the light one).
- `review panel` at level 5 starts the roles the diff calls for (`dev` and `qa` always, the others by its size, what
  it touches, and a high Reversibility or Cost) and names the ones left out, which hold back no verdict; run alone it
  still starts all six. Each reviewer and refuter call names a model, never dearer than the session's, and an effort.
  Refuters are fewer: none with no candidate, one for up to three candidates, else one per file and three at most.
  After fixes no role starts again: one refuter rechecks the earlier findings and reads the fix.
- `review` and `implement` rate an axis by what the changed lines do, not by the file they are in: wording, comments,
  private renames, and tests are low; `high` needs a wide or lasting effect. Evidence is given only for an axis not
  rated low. Test files no longer count in the size of a diff.
- `implement` waits before building only for a `critical` change, a spike, a `dispatch` model other than the
  session's, something its class requires that is missing, or an open choice that changes what is built; `implement
  revise` waits as before. A request that states a result a check can show, or a tracker item, is enough for a
  `standard` change. It rates the change again as built, and waits before the commit when the class rose. At review
  levels 1 and 2 it runs a short review of its own diff. Its report below level 4 fits in ten lines besides the
  lines its steps ask for, and it writes no notes or summary file of its own.
- `review` and `implement`: the review level comes from the axis ratings and the size of the diff. A small diff (at
  most 50 changed lines in 3 files) with a medium axis and none high gets level 2, and one with two or more high axes
  gets level 4 in place of the panel; a large diff with every axis low gets level 2. One high axis stays at level 4
  whatever the size. `implement` takes the size from the diff as built.
- `implement`: a bug fix whose failure is seen, heard, or felt and leaves no value a test in the repo can read can
  finish on a written reproduction: the scene, how a broken and a correct run end, and a capture before and after the
  fix, with a `No test` line that says which values were looked at and why none shows the failure. Any other bug still
  needs its failing test first; a test that is only hard to write is no exception. No fix is written until a run, or
  you, has shown the bug, a fix only you can judge is reported as not confirmed, and a `go-on` worker stops with
  `needs-user` instead of going on without a test.
- `implement`: the final report opens with what was built and the check; class, level, and size take one line,
  and the axis ratings are not repeated.
- `review`: before running the tests or code of someone else's PR, it tells you each command and the checkout it runs
  in. A PR's verdict is `merge` only when the review ran whole: a check of the level that did not run, or a panel
  role that failed or gave no answer, holds it at `merge with caveats` at best and is named on the verdict line. A
  test or check the diff loosens (a widened threshold, a removed case, a skip) with no stated reason is a finding, in
  `review` and in the roles mod's reviewer.
- Two subagent definitions join `investigator.md` in `templates/agents/`: `reader` (Bash and Read) and `builder`
  (Bash, Read, Edit, Write). The review panel starts its roles and refuters as `reader` where it is installed, so
  they begin with a smaller context; elsewhere they run as before. The README installs all three with one command.
- The optional `gamedev` mod adds `playtest`, `perf` and game checks in `review` from level 3.
- `orchestrate`: levels 4 and 5 run a `refine` stage between `scope` and `plan`. A refiner checks, with cited evidence,
  that the item makes sense, serves its stated motivation, fits the project, leaves nothing ambiguous that would change
  the plan, and has what planning needs; it answers `ready`, `ask`, `blocked` or `not-fit`, and the item stops for you
  only when it is not ready or a question `situate` or `scope` left open needs your answer (level 5's yes to the
  criteria moves from after `scope` to after `refine`). The product questions `situate` and `scope` leave open wait for
  that stop, so you are asked once, and the plan and its reviewer get the refiner's constraints. `overview` lists an
  item waiting at that stop. `roles.py drop` and `go result dropped` close an item you decide not to do (an older
  `roles.py` refuses that item's state and every go run while one open run holds a `dropped` result: close those runs
  with this version before going back). Where two gates follow one stage, `gate --by user` names the one it passes with
  `--who`. An item already built does not run a stage before `build` that comes ahead of a stage it already ran, such as
  `refine` for an item started before this version.
- `go-on`: `go_on.py` now holds the dependency level gate itself. An item stays `waiting` while a lower level has no
  result note, and `ask --level <n>`, for a blocking drift or an off-shape check, holds every item until you answer it.
  `claim` and `dispatch` refuse a held item, and `note` refuses a level's result note before that level is closed.
- `go-on` and `orchestrate go`: the run records the managing session's transcript (`go_on.py start`, `resume`, and
  `transcript`; `roles.py go open` and `go transcript`), found in Claude Code from the session id or given with
  `--transcript`/`--path`. The report's audit reads it from `status` or `go show`, so `transcript: unavailable` appears
  only when no recorded file is usable.
- Router: a request to execute whose mode never starts unasked (`go-on`, `lead`, `comms`, `watch`, `validate`,
  `support`, a mod or extension mode) ends the reply with one question of four options: type the mode with its
  arguments, do it without the mode, delegate it to another agent, or cancel. Nothing is written before the answer, and
  a plain yes picks the first. Any other request, and `conduct.offer: suggest`, keeps the one-line suggestion.
- `support`: the request goes on your list at once, in Now with its origin and next step, instead of stopping to ask
  which section, and a request already on it is not added twice.
- `watch`: the plan takes `rollback_to`, the audience and place that reach whoever decides the rollback, settled at
  `start`; a red round drafts the message to them in the same reply. Without it, a red round asks you for the decision
  when it is yours, else shows what the message would say and asks where it goes.
- `comms`: with no `channel` for the audience, the place decides the message's shape before you are asked.
- `metrics`: `metrics.py` prints the clock, the agent time, each group, and each day of a range as h:mm too, and
  `parallel_minutes`, the time two or more sessions ran at once. The mode says sessions ran in parallel only when that
  is above zero, never because minutes rounded per session add up to more than the clock. With `--from` and `--to`, a
  session active across the whole window with no message in it now counts.
- `config.py modes` prints a `Deployed:` line, with the name and ref, in a repo listed under `deployed`, so every mode
  knows to read production through `deployed.py`. `investigate` resolves that ref before it reads configuration, and
  `support` reads the repo's configuration at it too.
- Router: a failure someone else reported goes by the result asked for (an answer to them is `support`, sorting issues
  is `triage`, a cause with no requester is `investigate`), and a request that mixes plain work with a part asking for a
  mode's output is routed by that part. `write` keeps to agent-facing text: specs go to `spec`, tickets to `tickets`,
  and a new doc for people to `guide` (onboarding) or plain work, in `drift` too.
- The skill's description names what to load it for instead of listing the mode names.
- `focus`: the checks a reply skipped come before its result, so the reply still ends on the answer; `lean` and
  `minutes` do the same while `focus` is on.
- `implement revise` drafts a reply for a comment that asks for no change too, a bot's included, and each draft carries
  the line that says an AI agent wrote it; with nothing to fix it goes straight to the drafts and pushes nothing.
  `implement` with no ticket says it skipped the comparison with `Touches`.
- `go-on` and `lead` send an approved message as `comms` says, reply shape included, not as a tracker change.
- A mode that starts by itself is announced as the command it stands for, verb and arguments included
  (`/jsmd todo stop T-001`). A count, a list, or a lookup names a skipped check only when it could change the
  answer, and a question about this checkout's files is answered from the working tree, not the deployed ref.
- The skill's description now claims PR bodies and skill writing over other skills, not only code review, and names a
  command with noisy output, so `quiet` is offered for one.
- Less is loaded before it is needed: the router no longer lists each script, the roles mod's rules for `go-on` reviews
  and its part of `overview` load only in those modes, `orchestrate who` reads no procedure, `review` reads the security
  checklist's table and then every section that matches, and `go_on.py start --help` prints the plan file's shape,
  whose example is now a valid plan.
- `roles` at level 5 or with `start --candidates` scores competing plans on a hidden rubric fixed before planning.
- `taskdocs`: `start` and `resume` say where the tracker is read: the source in `routine.sources` that matches the id.
- Router: a decided plan that spans sessions and has no spec or tickets yet goes to `spec`, also when you ask to start
  its first phase.
- `routine standup`: names no commit hash, branch, or path, only tracker ids and your own words.
- `review`: the report is now the last step, after the checks the level adds; with the level given it shows only the
  Criticality rating; a required check the diff broke is always `do not merge`; and a panel on uncommitted work tells
  the refuter which files to read.
- `routine end`: finds the reviews you did on other people's PRs, counts only what happened on the day it closes, leaves
  running what you started after that day, and no longer offers a standup text at the end.
- `overview`: with no `routine` settings it says so and stops, in place of writing them.
- `backlog`: with `track: local` it hides its own files one by one, never the whole folder.
- `todo wait`: an item already under Waiting comes back with the reason it did not move.
- `pr`: asks before it records a "paste the new body" action in the repo's backlog.
- `estimate`: one sentence per date, each with its own sample size.
- `cite`: a doc that may lag the code is checked before the answer is written, and the code's quotes are located too.
- `minutes`: open questions carry their quote. `brief`: an item on your board with no work yet reads `todo not started`.
- `orchestrate`: with `git` settings that give no branch name or no base, the build stage uses `team/<item>` and the
  default branch's tip.
- Session start: the `focus` and `lean` rules no longer point at the router, which is not loaded then, and the `lean`
  and routing parts have their own headings.
- `todo add`: `todo.py add --name <name> --section <section>` writes a local item's line with the next id and raises
  the marker in one step, so two sessions never take the same id; and two `start`s at once record one. An item moved
  to an empty section goes after the text that opens it, and a second `wait` keeps the section to go back to while the
  line is still in Waiting.
- `go-on`: `go_on.py` holds an item with a `condition:` note until that condition is noted as met; `next` lists what to
  test under `conditions`, and `claim` and `dispatch` refuse the item until then. `go-on resume` shows
  the run's state and asks before it starts workers again.
- `memory`: with `.memory/` files, `aimem.py add` now writes the note and its index line.
- `watch.py --help`: the example plan is one that `start` accepts.
- Scripts: they run under `python3 -OO` or `PYTHONOPTIMIZE=2`, which strips the text their `--help` is built from.
- `backlog move`: an item that waited on the demoted one stays blocked, by the idea's new id, so `pick` does not offer
  it before you decide; `refine` puts the ids that replace the idea there, and dropping it asks what the item waits on
  now. `backlog done` with `track: local` always says the deletion cannot be undone, `review` asks about a branch that
  may have no commit yet, and the tracker is read from its source in `routine.sources` in place of being called
  unreachable.
- `comms retro`: waits for your answer on which messages proved wrong before it counts and proposes. It says how to save
  each change without losing the entries already there, and no longer offers to save a check for the reviewer brief,
  which has no setting.
- `go-on stop`: releases a worker that cannot be reached, and the report says when its work tree holds work that was
  never committed. The report of a run now ends on its audit; when that has entries, it names the model that did it.
- `go-on status`: says in a few words what each item is, beside its id.
- `lead status`: an agent session the ledger has as working and that has ended is shown as `ended`. `lead end` puts the
  final reports in the ledger before it closes the day from it.
- `routine end`: shows the end section and waits for your confirmation before it writes it, unless you already told it
  to write.
- `metrics`: a transcript line that cannot be read, or a subagent's meta file nested too deep, no longer stops the
  report; the line is left out and counted in `skipped_lines`. A path with a `~user` that does not exist is refused by
  its setting's name; `drift` names the settings file so, and an entry of `drift.docs` by its path.
- Settings file: when `--config` (`--file` in `config.py`), `JSMD_CONFIG` or `XDG_CONFIG_HOME` names a `~user` that
  does not exist, every script refuses in one line that says which of them gave the path, in place of a traceback. The
  session start and a mode say it and go on without the settings; `/jsmd` alone says it in place of the command table.
  `go-on` now reads the settings when `XDG_CONFIG_HOME` starts with `~`: it placed the work tree as if there were none.
- Other paths with the `~user` of a user that does not exist are refused in one line too, by the name of the option or
  the setting: `--dir`, `--cwd`, `--log`, `--history`, `routine.dir`, `routine.calendar.holidays`, `comms.log`,
  `estimate.history.file`, and the folder of `taskdocs`. `drift` and `deployed.py` name the `ref` or `dir` that holds
  half of a surrogate pair.
- Settings file: one that cannot be read (a folder you cannot enter, a file in place of a folder, a name too long) is
  an error that names the file, in every script. It was a traceback up to Python 3.12, and on 3.14 the scripts went on
  without your settings and did not say so. The `roles` and `taskdocs` mods no longer take an invalid file for no
  settings when its path, or an unknown key in it, holds the words "not set" or "no settings file". For such a file
  `config.py get`, `git`, `branch`, `backlog` and `artifacts` exit 4 (it was 1).
- Output that is not UTF-8 (`PYTHONIOENCODING` or the locale): the session start, a mode, `/jsmd` alone and the
  `roles` and `taskdocs` mods no longer stop at a character it does not hold, or at an accent in what `config.py` tells
  them. What `config.py` and the mods' scripts write to stdout is UTF-8 in any locale. A path with an accent still needs
  a locale that takes it.
- Names that are not UTF-8: a settings file in such a folder no longer stops `config.py`, nor such a file
  `find_quote.py`. The byte is printed as `\udcXX`. `deployed.py show` prints such a file, and `grep` gives its name in
  that form, which `show`, `grep`, and `log` take back; a name that holds `\udcXX` as written has its backslash doubled.
- `taskdocs start`: only what the ticket labels as acceptance criteria or "done when" becomes one, no longer the rest
  of its description. When it states none, the section stays empty and an open question says so.
- `drift`: a doc whose file name is not UTF-8 no longer stops the report, in a folder or in a repo at a ref, nor does
  one whose name holds a carriage return, nor an output that is not UTF-8: the JSON is UTF-8 in any locale. A commit
  that touches a file with a control character in its name, or has one in its subject, no longer stops it either.
- `implement`: before `review`, a change in what the code does when it runs is run as its user would, on a copy of the
  data, and the agent tries to break it: odd input, the same action twice, a stop halfway. It uses the repo's own
  `verify` skill when there is one, and the report says what ran and what it showed, or that nothing could run. A
  `trivial` change gets one run; a diff of only docs, tests, or comments, none. `implement revise` does it for its
  fixes. It never stands in for the `review`, which a `trivial` change gets too.
- `review`: `PRODUCT.md` and `DESIGN.md` count as standards, and `security-review` reads the repo's threat model, at
  the comparison branch's tip: a risk the model accepts gets one line instead of a finding, a branch that edits the
  model is still judged by the old one, and a `SECURITY.md` that only says how to report a vulnerability is not a
  model.
- `go-on`: a check ends when its command does. One that leaves a server running no longer waits for the attempt's time
  limit and fails work that passed; what it left running is killed, as before.
- `go-on`: a run whose last item ends over the time limit, or trips the breaker, goes on to the final check, when no
  item failed, and to `finished`, in place of asking for more minutes with nothing left to run.
- `orchestrate go`: two items that touch the same file no longer build at once when its path has a space. A path in
  backticks is read whole, and so is one in a plan's files, but for words after its extension. A `Touches` line with a
  space and no backticks is read up to the first space. Wherever words were dropped, or a colon cut a plan's entry or
  a reason that itself names a path, the path is compared as a prefix, shown with a `*`: it waits for every path that
  starts with it.
- `quiet`: a failing run keeps the values of a failed Go, Jest, or Rust assertion, every missing symbol of a link, and
  the line of a crash, a timeout, or an npm or make error. A value alone is not taken for the reason, since a run that
  passed logs such lines too: the test runner's own failure line is. A warning, `0 errors`, or a file named `error.c`
  no longer passes for the reason of a failure: with nothing else recognised, the output is raw or carries the
  warning. A clock time such as `12:30:01` is no longer read as a file and line, so a long run that passed may keep
  fewer lines.
- README: the install commands create the skills folder when it is missing, and there are commands for Windows.
- `drift`: a commit written before the period and merged in it is reported. The ref's tip at the start of the period
  is taken to be the last commit on its first-parent line dated before the period, and every commit after it counts.
  A fast-forward or a reset to commits dated before the period, or a ref created at one, is still not seen. In a
  shallow clone, whose tip at the start may lie past its depth, only the commits dated in the period count, as before;
  a start on or before 1970-01-02, or more `--days` than the calendar holds, takes the whole history.
- Scripts: `todo`, `comms`, `lead`, `watch`, `estimate`, `metrics`, `aimem`, `deployed`, and `find_quote` print UTF-8
  under any code page, so `todo add` no longer writes the item and then stops. `comms guard`, `comms approved`, and
  `deployed lock` read stdin as UTF-8 under any code page: an internal term with an accent is no longer missed, and
  input that is not UTF-8 is refused (`approved`), asks (`guard`), or is denied (`lock`).
- `config`: `set` and `unset` given a link to a settings file read, lock, and replace that file, so the link survives;
  the `.bak` stays beside the path as given. A link that cannot be followed to an existing file, or that was moved to
  another file while they waited for the lock, is refused. They keep half of a surrogate pair the file already holds.
  `branch` checks a name with git in its `--cwd`, else at the root. Every command works from a folder deleted after the
  shell entered it, `branch` and `git` with `--cwd` included, but one that needs the folder, which says so; there an
  `only_in` of `.` matches no folder. An extension's `dir` or `git.worktree.dir` of a `~user` that does not exist is
  refused by its key, and such an `only_in` matches no folder instead of dropping every extension.
- `deployed`: `show` counts lines by line feeds only, as `grep` and git do; a lone CR, one that ends a file included,
  prints as `\r`, so every line keeps its `path:line@sha` prefix; `grep` no longer stops on such a line or on a file
  name with a line break, reads git's plain output where `color.grep` is set to always, and when it finds nothing
  names the files in UTF-16, which git grep matches as bytes, not as text.
- `find_quote` reads a UTF-16 file by its byte order mark; `estimate` reads a history with one, as a spreadsheet saves
  it; `watch start` refuses `thresholds` or `baseline` that is not an object; and `taskdocs` keeps each epic's id in its
  folder, so an item of epic `combat` is no longer filed in `combat-ai`; an older epic is told by the `Epic:` of its
  items, else by the whole heading of its `epic.md`, so an id may hold `: `.
- `roles.py gate --by <role>` reads that role's last saved reply (recorded in save order under its stage and role by
  `reply`, verified unchanged on disk, so a `reopen` or a map change cannot hand it another reply) and is refused
  unless that role declares `verdict` and its verdict is `pass`: an item the refiner found not ready no longer goes on
  to the plan by a wrong flag. `--by user --who <role>` passes it on your word, and is now the only way for a role that
  gives no verdict or saved no reply. A map where two distinct `(stage, role)` pairs share the reply file name
  `<stage>-<role>.json` is refused by `check` and by every command that reads it. An item already in progress has no
  record of the replies it saved: pass its gate with `--by user`, or save the reply again. Once a new reply is saved,
  an older `roles.py` refuses the item.
- `go-on`: `skip` drops a done item only when git shows its commit is not in the run branch or the branch does not
  exist, as when its merge conflicts, so the run can go on and finish. `start`, `claim`, and `dispatch` refuse an
  item's folder that does not exist, and a repository git cannot read (another owner, a work tree whose repository is
  gone) with git's own message, where both were taken as outside git; a run whose folder is made by a worker needs it
  created first. The worker's brief names the folder the check runs in when it is below the top of the repository.
  `git worktree add` may take 600 seconds, or `attempt_minutes` when longer, in place of 120 seconds, in `dispatch`
  and in `mutate`.
- `comms`: a message to an `org` place that holds an ask, or a claim that something does not exist, is not recorded,
  or is not sent, always gets the independent review, no longer only a sample.

## 0.13.0 (2026-12-21)

The modes now hand off to each other where the flow analysis found gaps: every `Next:` line names a mode that
picks the work up, `validate` runs before the merge, and `/jsmd` alone prints the command table (`help` is now
`support`). `go-on` checks each finished level against the goal, audits its report with a fresh reviewer, and
holds a ticket until its deploy condition is confirmed; `tickets` splits work down to leaves a smaller model can
build, and a new number check guards performance claims. In the `roles` mod, `team` folds into `orchestrate`,
every review runs a reviewer with the plan beside the one with no context, `/jsmd orchestrate auto` runs the day
on its own, calling you only in three batched boxes, a call name opens `orchestrate`, and `overview` lists what
waits on you in open runs.

- `validate` run before the merge now ends with `Next:` the merge, then `watch`, and leaves the item open until
  the merge lands; `watch close` then marks it done, and `watch` sends on to `validate` only when the requester
  has not accepted yet, or to `retro` for a hard item already accepted.
- `triage` writes `.out-of-scope/` only after the user's yes, and a new last step names the tracker write of the
  confirmed category and state before the `ready-for-agent` brief, or a `wontfix` reason, is posted.
- `remote` mod: when the router would end the reply on a question or a suggested mode, that line goes on the
  `Pending` line, so the State/Done/Pending/Where block stays the last thing in the reply.
- The router's chain sentence reads `implement → pr`, matching `implement`'s `Next:`, since its step 7 already
  runs `review`.
- `watch` ends with two next modes, `validate` and `retro`, so the router's table decides; the closing message
  is no longer named there.
- Shared rule 7 names the verdict with notes next to the external place as a message a conduct rule never
  covers, as `comms` and `config` already do.
- `/jsmd routine todo ...` is no longer an alias in `routine` and `todo`; the router still runs `todo` for it and
  says in one line that the name is `/jsmd todo`.
- `review` `## 2` step 9 names the step that covers each check a level adds (run twice, out of order and
  concurrently, the rollback step, duplicated rules, cost and performance, full suite and benchmarks, re-review)
  and the tests the diff touches (those it adds or changes and those covering the changed code), yours or someone
  else's, all run before the report; the rollback runs in a disposable copy or is reported as skipped.
- `grill challenge` ends with `Next: none` and `implement` no longer sends a spike to `pr`, so neither names a mode
  it excludes; the router treats a none inside a `Next:` condition as none.
- `go-on start` no longer tells the worker to run a ticket's Check in step 2: it shows the Check, and runs it only
  after the user confirms the plan in step 4; one that already passes is rewritten and confirmed again before
  `go_on.py start` writes the plan, and without that yes the user gives a check or the item leaves.
- `go-on` asks a worker that reports `done` with uncommitted work for the commit first and only then runs `check`,
  so the check no longer fails on "commit first".
- `go-on` Loop step 2 no longer tells a reviewer's reply to be a `VERDICT` line when the `roles` mod is on: the reply
  is the role's JSON and `verdict` is called once.
- `grill`: with two or more routes on the table, it first compares them, each with its impediments and a chance of
  success as a % range with a reason and a source or `(inferred)`; a route cut into slices puts the most uncertain
  one first as a spike, after the verification harness and a run of the current checks; it recommends one route and
  waits for the user.
- `compact`, `retro`, and `memory` when it records a round, end on one summary per objective from
  `templates/summary.md` (Objective, Facts, Decisions, Open; a status per line from a closed set, a Tried and
  failed line, a pointer to the original text); `compact`'s Continue/Keep/Dropped/Next block is gone, and `memory`
  still stores one note per fact but shows a `planned` line without storing it.
- `/jsmd` alone and `/jsmd help` print the command table (`config.py commands`): every mode and its verbs, grouped
  by moment of the work, how each starts with your conduct settings applied, and the active mod and extension
  modes. An extension mode can name its group in an optional fourth `Group` cell of its `modes.md`, else it shows
  under Your modes; the README holds the same table with the defaults. A mod or extension can no longer take the
  name `help`.
- The mode `help` is now `support`: run `/jsmd support <id or link>` or `/jsmd support queue`. `/jsmd help <id>`
  no longer runs it, and `conduct.start` takes `support` instead of `help` (`config.py check` names the new mode, and
  `config.py set conduct.start` can fix the old value). The settings key `help`, which feeds `support queue`, keeps
  its name. An extension or mod mode named `support` now clashes with the built-in mode and is skipped: rename it.
- `go-on` compares each finished dependency level (items at the same `after` depth) with the goal and the items'
  criteria through one cheap read-only subagent before starting the next level; a blocking drift reaches you as a
  scope finding (a related one as a confirmation), and the last level is left to the final check.
- Before the report of a `go-on` run (finished or stopped), a fresh read-only subagent, on another model when the
  harness offers one, checks the run's notes against its receipts, reviews, and transcript. The report ends with
  `Attention (reviewed by <model>)` and its flags, or `no flags`, and says the audit failed and the report is
  incomplete when it could not run.
- `roles` mod: `orchestrate go` runs the same audit before its step 5 report, over each item's notes, stage
  replies, findings, and delivery.
- New `templates/number-check.md`: a performance number gets a claim, answers from runs (alternated pairs, error
  count, physical limit), and one verdict (`faster`, `slower`, `no measurable difference`, `inconclusive`) before
  anyone acts on it; `pr` (Evidence), `watch` and the Cost axis of `review` point at it.
- `roles` mod: `team` is no longer a command; `/jsmd orchestrate <item>` runs one item and `/jsmd orchestrate who
  [level]` replaces `team who`; `/jsmd team` answers with the new command and starts nothing. The `default` profile
  with `alignment_covers_pr` off keeps each push and pull request on its own yes, as `team` did, but writes the
  alignment page at a level's alignment gate (none at levels 1-2): `team`'s gate with no page is gone.
- `roles` mod: the `review` stage, at every level, and the review panel run a reviewer given the item's plan,
  decisions, and notes beside the fresh one, which gets only the request, the criteria, the change, and the rules;
  both verdicts are kept, and the stage passes only when both pass. `roles.py done review` now needs a saved reply
  from every role of the stage, and `reply` refuses a verdict other than `pass` or `fail` from any role whose
  returns hold one (`plan_reviewer` and the roles of a map of your own included).
- `roles` mod: on a yes to widen the scope, the stage's saved replies are set aside as `.replaced.json`, so an old
  pass never counts after a new reply is refused; a role's second refusal is recorded only after the other roles'
  replies are saved; a criterion you change at a gate reaches both reviewers through `stages/criteria.md`; and a
  `go-on` reviewer's request is `request/<item id>.md` in the run's folder, written from the item's row.
- `roles` mod: a message opening with `lead.call` opens `orchestrate` while the mod is on and its role map
  passes `roles.py check`, or `orchestrate auto` with the new `lead.call_mode: auto`. The router says which;
  `config.py modes` prints the route as a `Call:` line, its `roles.py check` naming the settings file whenever
  `JSMD_CONFIG` is set or the file is not the usual one, and the session hook announces it; with the mod off or a
  failing map, the call opens `lead`.
- `roles` mod: `roles.py status --read-only` computes an item's state without locking or writing it.
- `overview` lists, below the board table, what waits on you in open runs: `go-on` questions and confirmations with
  their item and run, and, with the `roles` mod on, `orchestrate go` questions with their run and box and the gates,
  `auth` or `limit` pauses, and parked items that wait on you; `taskdocs.py where --read-only` finds an item's folder
  without creating it. `orchestrate go` records each question it sends with `go ask`, so `overview` lists it. With the
  `roles` mod on, `tickets`'s `Next:`, `backlog pick`, and the main chain in `SKILL.md` name `orchestrate go` beside
  `implement`.
- `review` takes a level that the step calling it names (`implement` step 7, `implement revise`, a `go-on`
  worker) as the pick and goes on in the same reply, so `implement` reaches the commit instead of stopping at the
  level table.
- `roles` mod: before a push at the gate after `ship` (the per-item steps of `orchestrate`) and the push an
  alignment page covers (`alignment_covers_pr`), `orchestrate` checks that the item's worktree is on the recorded
  branch and commit, then has a read-only subagent run `pr` step 1 against the page's base, or `pr`'s own when the
  page covers only the push. A conflict, a sequence-number clash, a diverged remote branch, a merged PR that
  already does the item, or an open question pushes nothing until the user's word. `pr`'s later steps stay out.
- `implement graph` is removed: run a ticket graph with `go-on start` on the tickets folder (`go_on.py plan
  --tickets <dir>`). Typing `implement graph` no longer runs a graph; `implement` points to `go-on`.
- `tickets` splits a spec into a tree down to leaves a smaller model can build alone (one session, one `Check:`,
  no design choice left), each with a suggested `Model:` and `Effort:`; the ticket template gains `Parent:`,
  `Model:`, and `Effort:`. `go-on start` on the tickets folder runs leaves in parallel and each parent after its
  children, and shows a ticket's suggestion (the new `suggestions` of `go_on.py plan --tickets`) beside the row's
  model; it moves a retry to a costlier model (the new `go_on.py dispatch --model/--effort`, which needs
  `--change`) only on the user's ask or after two failed attempts, naming which. `implement` shows the suggestion
  and follows the same rule.
- `go-on` holds a ticket whose blocker reads `deployed to <env>` until each such line is confirmed by a read-only
  command, as `implement graph` did; when none confirms it, you are asked once (met, wait, skip, or stop), and a
  wait is tested again at each check-in without asking again. A ready item behind a held one no longer waits for
  its slot, and a `related` drift confirmation holds no dispatch; when it is all that holds the run's end, you are
  asked it again and told so. No dependency level is checked twice, whether your answer on it is open or given,
  and none is checked after a stop; neither the end of a run nor `stop` sends the report, pushes, or opens a PR
  while a level check is out. The report offers a failed item's rerun as a new `go-on start` holding only it. The
  audit, in `go-on` and `orchestrate go`, also reads the drafted report and flags its unbacked claims. With
  `git.worktree.use` `never`, the plan names the worktrees `go-on` still makes.
- `roles` mod: `roles.py go add <item> --run ID` puts an item in an open run. `go open --max-minutes N` gives a
  run its own limit over `go_on.limits.max_minutes`, and `go show` prints `limit` with its value and where it came
  from; `go extend [--minutes N] [--reset-breaker]` goes on past a limit in the same run, its asks and parked
  items kept. `go ask [<item>] --box plan|refine|review --text` (the item need not be in the run yet; none for a
  question about the whole run) and `go answer N --text` keep numbered questions, which `go show` lists.
  `go result <item> parked --reason TEXT` sets an item aside without counting it for the breaker: `go overlap`
  neither holds another build on it nor lets it build until `go unpark <item>` puts it back to work.
  `roles.py run-id <id> --repo DIR` gives a repository's TODO item an id no other checkout shares, the same from
  any of its worktrees. A run file written
  before `asks` and `parked` reads as having none, and no `go` verb writes a record its next read would refuse.
- `roles` mod: `/jsmd orchestrate auto` runs the day on its own (`templates/orchestrate-auto.md`). It opens with
  one table of the day's items (class, level, `done when`, and for each light item, one with no alignment gate
  and no `ship` stage, the branch, remote and base the yes covers) and one yes, opens its run with
  `go open --max-minutes 600`, and pulls ready items from `todo.md` and the repository's `TODO.md`
  (`templates/orchestrate-auto-queue.md`), each repository item under its `run-id` and each ticket once, reading
  the queue again as each item ends or parks and asking about a new item once. With nothing left to run it opens
  no run. It calls the user only in three batched boxes, plan, refine, and review, or for an `auth` pause, and
  waits only when no item can go on; a failing item is parked and comes back through `reopen` and `go unpark`.
  Light items get their push and pull request under `alignment_covers_pr`, only to the targets shown. At its
  limit it asks whether to go on, `go extend` on a yes, and stops, open, with no check-in on a no.
  `/jsmd orchestrate status` shows the run and `/jsmd orchestrate stop` stops it, keeping what still waits on the
  user open. Merge, deploy, tracker, and messages stay the user's.

## 0.12.0 (2026-12-18)

The `roles` pipeline checks itself between stages. Every role's reply is checked and saved by `roles.py reply`,
with a `scope_check` that stops the stage on a blocking finding; `situate` labels each answer, and
`roles.py confidence` holds the gate while an unknown is open; a failed stage names its class, so a bad reply, a
rate limit, a login, or a moved base each get their own handling; and `orchestrate go` never builds two items that
touch the same file at once. Lessons from pstack sharpen `review`, `investigate`, `retro`, and the `roles` reviewers:
findings are proven by rerunning a command, and levels 4 and 5 name the fact the change is safe because of.

- Lessons from pstack:
  - `review panel`: each defect carries its proof (`run` with a command, or `trace`), and a refuter reruns the
    command before the finding holds.
  - `review` at levels 4 and 5 adds a `Safety rests on` line above the findings: the fact the change needs, how far
    it was proven, and data followed past the code; an `unproven` fact in a change rated high is a `high` finding.
  - `investigate` names how a correct and a broken run end and reproduces twice; looks for what wrote a bad value
    before guarding against it; after two failed fixes tests what both took for granted (so does a `go-on` worker on
    a retry); and counts a fix only when the repro fails on the base and passes on the fix.
  - `retro` runs a proposed check on the moment it came from in a scratch copy and drops it if it passes there; a
    rule broken before with nothing enforcing it gets a check and ranks first.
  - `roles`: the plan reviewer may probe code in its own scratch folder and backs each flaw with `ran:` or
    `cited:` evidence; the reviewer blocks on new tests tied to internals.
- `roles` mod: every role's brief asks for `scope_check`: `in_scope`, and what the role met outside the item, each
  finding classed `blocking`, `related`, or `unrelated`. The new `roles.py reply` checks a role's reply and saves
  it under `stages/`, refusing one without a well-formed `scope_check` (`--check` only checks, for `go-on`
  reviewers). A blocking finding stops the stage until you say whether to widen the scope.
- `roles` mod: from level 4, `situate` labels every answer `verified`, `inferred`, or `unknown`, and the plan says
  which answers each step rests on (`rests_on`). The new `roles.py confidence` checks each quote with
  `find_quote.py` and holds the alignment gate and build while an `unknown`, or an `inferred` answer the plan rests
  on, is open, until you answer or clear it or `situate` runs again; the inferred answers left go on the alignment
  page.
- `roles` mod: `roles.py done --fail --kind` takes a failure class on any stage: `schema` runs the role again and
  stops the item on its second bad reply, `limit` waits (`--wait`, 60 s by default) and stops on the third try,
  `auth` pauses until the new `roles.py resume`, and `base-moved` goes back to the plan (or to build where the
  level has none). None spends a review round; `next` reports an item stopped by `schema`, `auth`, or a third
  `limit` as `stopped`, and one waiting on a `limit` as `run` with `wait_until`. `orchestrate go` calls you only
  for an `auth` pause or an exhausted `limit`.
- `roles` mod: `orchestrate go` no longer builds two items at once when their plans or `## Touches` name the same
  file, or a folder holding it: the second waits, and one line names both items and the files. The new
  `roles.py go overlap` decides at each build start, and the plan role now returns `files` as a list of paths,
  which `roles.py reply` checks.

## 0.11.0 (2026-12-15)

Seams between the modes, and planning that works the same whatever model runs it. A spec puts its open questions
right after the decisions, a ticket lists the files it touches, and `implement` explains each file it touched but
did not list. `implement revise <PR>` answers a PR's review comments and failing checks with drafted replies. The
state scripts close their shapes and lock their writes, and `orchestrate go` runs beside another chat's run. The
evals also run under Codex. Upgrade note: `todo add` now writes an `add` event, and an older `todo.py` refuses an
events.jsonl that holds one, so update every checkout that reads the same board.

### Added

- `routine start` lists, under their own heading and outside Now and its limits, the open items of the Blocking
  section of REQUIRE-ACTIONS in each repo of `routine.repos` that has a backlog, and shows a repo it cannot read as
  unavailable. They stay in the plan reply and are not written to the day file.
- `comms.py check --dest-circle <circle>` takes the circle the user gave for a place they chose not to save, for
  that message only: unclassified recipients take it, saved rules keep theirs, and the most open wins; the output is
  marked `one_off`. `check` with no `--fact` answers `allowed` with the note "nothing to check". `comms` step 4 uses
  both, and says the send guard still refuses such a place, so it goes out as the code block unless the user saves
  the rule.
- `todo.py later` lists each Later item with its last event, and `todo review` flags those untouched for 30
  calendar days, instead of guessing; items with no event are listed as `no date`. `todo add` runs the new
  `todo.py add <id>` to date the item, so events.jsonl gains the `add` event: an older `todo.py` refuses an
  events.jsonl that holds one, which stops every `todo` verb, `status`, and `overview` on that board.
- `quiet_run.py --raw-cap <lines>` (default 200): a command that fails with no line `quiet_run.py` recognises as a
  failure prints its raw output up to that many lines; past that it compacts with a warning on the second line, and
  `quiet` opens the full output before naming a cause.
- `implement revise <PR>` triages an open GitHub PR's review comments and failing checks against its spec, fixes
  them on the PR's branch with verified output, and drafts the replies without posting; it pushes only after a
  yes, and never inside a `go-on` worker.

### Changed

- `validate`, `help`, and `minutes` now run the `todo` verbs `wait`, `back`, and `done` instead of calling `todo.py`
  directly, so they relay `moved: false`, ask Now or Next after a `back`, and check limits as the `todo` mode does.
- `routine`, `focus always`, `lean always`, and `comms` (`learn` and a new place rule) now write settings with
  `config.py set`, which validates the whole file and keeps a backup, instead of editing the settings file by hand.
- `routine start` only tags each Now item `you` or `agent`: it no longer offers to dispatch agents or recommends a
  model and effort for them, and `routine end` no longer collects their results. Use `lead` to run agent sessions.
- The week plan moves from `lead` to `routine`: `routine start` plans the week once, after the day's sources and
  Now, when no `weeks/` file covers this week, in a new `## week` section, and `routine end` adds the day's line to
  the week's Progress. `lead start` gets the week from `routine start` and `lead end` no longer writes it, so a
  `routine` user without `lead` gets the week too.
- `lead end` settles each session (close, keep, or handoff) before it runs `routine end`, so the day file records
  each one on a `Sessions:` line, then deletes the check-in.
- `implement` accepts a ticket file as `tickets` writes it, or a plan file (`<ticket-stem>.plan.md` beside the
  ticket), in place of a `brief`; a `critical` ticket file keeps its plan in that file instead of a tracker comment.
  It shows class, axes, and the recommended model and effort in one message and waits once, names level 5 only with
  two or more high axes, and its `Next:` is `pr`, since step 7 already runs `review`.
- `implement graph` names and creates the integration branch before the first worker, through `config.py branch`
  with the user's pattern, else `implement/<graph>/run`; it checks the branch tip before each merge, and never
  starts a worker without a worktree path.
- `implement` creates no second worktree when the session already runs in a linked one (its git dir differs from the
  common git dir), even with `worktree_use: always`; it still names and renames the branch there, except inside a
  `go-on` worker.
- `investigate` proposes a mitigation that needs no deploy right after writing the symptom, before collecting ids
  and hunting the cause, when users are affected.
- `review` asks a failure scenario only of a defect, and only from level 3; at levels 1 and 2 a defect carries its
  line and what goes wrong. A Standards or Spec finding is kept at any level with the rule or criterion it breaks,
  in the report, in security-review, and in the panel's briefs.
- `review` runs the tests of someone else's PR in a detached worktree at the pinned sha, checked with `rev-parse
  HEAD` and removed after, and its `Next:` names `pr` only when the PR is yours.
- `backlog move` of a TODO item to IDEAS lists each item it blocked as "blocker demoted to <I-id>, decide", never as
  ready.
- `focus` prints a mode's full table or collection whole (`todo`'s tables, the review findings), and gives a time
  estimate only when the reply proposes work that takes time, never a date.
- Planning works the same whatever model runs it: a spec puts Open questions right after Decisions, adds Risks
  only for a concrete risk with its consequence and where to check it, and gives every edge found a destination; a
  ticket lists the files it touches under `## Touches` and its criteria must fail on the base for the reason they
  state; `implement` reads the touched files before rating the class and, before `review`, explains each file it
  touched but did not list, or listed but did not touch.
- `todo add` takes a local id from a `next id:` marker on the first line of `todo.md` and raises it in the same
  write, so an id closed with `done` is never given again; a board without the marker gets one as its first line,
  one past the highest id in `todo.md` and the day files.
- `config.py set` and `unset` of a key under `mods` or `extensions` refuse a result `check` would refuse, an
  unknown mod or an extension that cannot be loaded, and write nothing. Only a problem the edit adds is refused:
  an entry already broken does not block another edit or its own `unset`, and `check` still reports it.

### Fixed

- `todo.py wait` on an item already waiting on the same person, and `block` on one already blocked for the same
  reason, record nothing and say so, keeping since, working days and nudges; a `block` with a new reason keeps
  since and shows the new note. A repeated wait already in events.jsonl is read the same way.
- `taskdocs.py` keeps each item's exact id in a `.id` file of its folder (an older folder is known by its
  `scope.md` heading), so two ids that give the same folder name, such as `part/a#3` and `part-a-3`, never share
  it: `init` of the second refuses naming the clash, and `log`, `plan` and `where` never reach the other's folder.
  An id that starts another's, such as `ABC-1` beside `ABC-1-2`, finds its own folder.
- `metrics.py` counts a session run in a linked worktree of a repo under `metrics.projects`, also when the
  worktree lives outside that folder, as `implement` makes it. `routine end` closes the day when `metrics.py day`
  refuses or finds no transcripts, and records the metrics as unavailable with the reason.
- `drift.py` reports in `unparsed` each Source of truth bullet that is not one glob (a glob with a space), which
  used to look like a section with no bullets, and `drift` offers to rewrite it.
- `drift.py` gives, in `git`, the repo path, ref and path of every doc it names that was read from a
  `{repo, ref, dir}` entry; `drift` reads and cites such a doc from `git show` and hands its edits to the user as a
  diff, never writing a path that is not on disk.
- An extension whose `modes.md` or `rules.md` is not UTF-8 is skipped alone: `config.py modes` names the file in a
  `jsmd extension skipped:` line and keeps the other extensions and the conduct settings, and `check` reports it.
- A settings file whose `metrics.id_pattern` is not a valid regex is now refused by `config.py check` and `set`,
  naming the key, so `metrics.py` stops with `refused:` instead of a traceback. Such a file worked before, outside
  `metrics.py`; fix the pattern.
- A `reply.language`, commit language, or audience language tag may now hold one-letter subtags, as in
  `de-DE-u-co-phonebk`.
- `watch.py` floors a watch's start to the minute, so a round recorded at the time `next` printed fills that round
  instead of counting as an early re-read.
- `quiet_run.py` keeps a TAP `not ok` line as a failure.
- `lead` names briefs and handoffs `lead/briefs/<worktree>.md` and `lead/handoffs/<worktree>.md`, with the session's
  `{worktree}` slug, so an item id holding `/` or `#` no longer makes a nested or broken path.
- `comms` names the fields its scripts print: it asks for a circle when the `circle` field of `comms.py circle` is
  null, and reviews a sampled message when the `review` field of `comms.py sample` is true.
- `taskdocs` mod: a scope that cites only a file inside an older folder no longer settles the folder; `where`
  lists the folder as `new` until the scope cites the folder's own path, and `start` says to cite it that way.
- `taskdocs.py init` gives up after 30 s when another init holds the lock, exits 1 and says how long it
  waited; where the filesystem cannot lock, it goes on without a lock.
- `taskdocs.py init` now locks on Windows too, with `msvcrt`, so inits started together lose no row of
  `epic.md`.
- `roles` mod: `orchestrate go` runs beside another chat's run. `roles.py go` keeps several open runs, each with an
  id (`go open` prints it, the other verbs take `--run <id>`), and refuses only an item already in an open run. A
  run left open by another chat is no longer resumed or asked about. A `go.json` from 0.10.0 is read as one of the
  open runs.

## 0.10.0 (2026-12-15)

Profiles for the `roles` mod, and two new verbs of `orchestrate`. `orchestrate config` asks a fixed list of
questions and saves a named profile: models per stage group, standing guidance for every role, where the run stops
for you, review rounds, the plan review, what the alignment yes covers, and parallel items. A profile bound to a
folder is taken there without asking. `orchestrate go` takes a list of items to delivery in two phases, with one
message for every alignment page, and calls you only when needed.

### Added

- `roles` mod: `orchestrate go` and `orchestrate config`, and profiles. `/jsmd orchestrate go <item> ...` takes a
  list through in two phases: every item up to its alignment page, then one message with every page and question,
  one yes per item; then the approved items to delivery, calling you only for a gate your profile keeps, a decision,
  exhausted rounds, a failure, or the delivery, and a report at the end. The run is recorded by `roles.py go`, so it
  resumes after a lost session, and stops past `go_on.limits.max_minutes` of work (waits on you not counted) or
  after `go_on.limits.breaker` failed items in a row. `/jsmd orchestrate config` asks a fixed list of questions,
  each with options and a free answer, checks the profile with `roles.py profile try` before saving it under
  `mods.roles.settings.profiles`, and puts the old one back if `roles.py check` then fails. A profile sets models
  per stage group, standing guidance added to every role's brief, where the run stops for you, review rounds, the
  plan review on or off, whether the page's yes covers the push and the pull request, and items in parallel (on by
  default, at most 3). It holds only what differs from the map. A profile whose `only_in` holds the current folder,
  or the main checkout of a linked worktree, is taken without asking (the deepest folder wins); else `orchestrate`
  offers `default` and the profiles, and goes straight on when only `default` exists. `roles.py profile list | show
  | pick | try` and `--profile`. An item keeps the name of the profile it started with; the profile's content is
  read at every call, so an edit reaches items already running, and an alignment page not yet approved is forgotten
  when its profile changes. A profile that `roles.py check` refuses stops only the items that use it, and `pick`
  leaves it out. `team` passes `--dir` to `brief` too, so an item kept in a taskdocs folder gets its profile's
  models and guidance.

## 0.9.0 (2026-12-14)

Routing in three tiers, so most modes no longer need `/jsmd <mode>` typed. Modes that read and answer start by
themselves; modes that write files or change the conversation's course are asked in one line and run on a plain
yes; modes that start agents, spend a run's budget, or reach people outside are still only suggested.
`conduct.offer: suggest` keeps the old behaviour. No new mode.

### Changed

- Routing: a plain request now starts a mode as its tier says, so most modes no longer need `/jsmd <mode>` typed.
  Starts by itself, saying in one line which mode it took: `review`, `investigate`, `cite`, `pr`, `brief`, as before,
  and now `explain`, `minutes`, `estimate`, `metrics`, and `drift`, whose own steps ask before any write. Asks first:
  every other built-in mode is offered in one line with its arguments, and a plain yes as your next message runs it,
  with no retyping; any other answer is read as a new request. Never unasked: `go-on`, `lead`, `comms`, `watch`,
  `validate`, `help`, and every mod or extension mode, which start agents, spend a run's budget, or reach people
  outside, are still only suggested, and a yes to that suggestion is not a start. A word like "tickets" in a request
  names no mode; a brief from another agent and a message sent while a mode runs start nothing. `conduct.start` still
  lifts any built-in mode to the first tier; the new `conduct.offer: suggest` keeps the old behaviour for the second.
  With a settings file, the session-start hook adds one line telling the agent to load the skill for a request it
  covers, unless `conduct.offer` is `suggest`. The skill's description now also loads it for a reply you could not
  follow and a date to estimate, so those modes start without the hook.

## 0.8.0 (2026-12-14)

One new mod, `roles`, off by default: a map of who runs each stage of an item at each risk level, with the role
prompts, the gates where you say yes, and the review rounds. Two modes come with it: `team` takes one item through
the stages of its level with one fresh subagent per role, and `orchestrate` opens the day and runs each item that
way in one chat, with an alignment page before your yes and a plan review before you see the plan. The mod also
keeps an index of the chat threads you write in, so a second draft reads only the new replies. While on, `go-on`
and `lead` take the worker's model and effort from the map, and `go-on` its reviewers. Nothing changes with the mod
off, but for one line of `go-on`. 38 modes, plus the mod's two.

### Added

- `roles` mod (off by default): a map of who runs each stage of an item at each risk level, with the role's model,
  effort, prompt, reply fields, and what it may write, plus the gates, the review rounds, and what follows the last
  one. `roles.py check` lists every error in the map, `list` prints a level or a class's stages with each model's
  source (the map or `dispatch.<class>`), and `brief` prints a role's prompt for an item, refusing a missing, empty,
  or unused variable instead of guessing. Every prompt takes where the request and its sources are, not a tracker
  issue. While on, `go-on` and `lead` take the worker's model and effort from the map, and `go-on` its reviewers: one
  per role of the level's review stage, one verdict for all of them, and the review panel where the level asks for it.
  In `go-on` a gate after `review` holds that item's merge for your yes; the other gates are listed and not run, and
  the run takes the highest review rounds among its levels. `mods.roles.settings.map` names a map of your own.

- `roles` mod: a thread index, `threads.py get | put | list | drop`. For each chat thread you write in, it keeps the
  link, when the thread was last read whole, the points you already made or asked there, and what is pending and from
  whom: an index, never the messages' text, in a folder used for nothing else (`threads_dir`, mode 0700, files 0600,
  file names hashed). While a record is fresh (`threads_max_age`, 240 minutes by default), `comms` reads only the
  replies that came after it before drafting, instead of the whole thread again, and still reads in the thread any
  fact, date, owner, or commitment the message states. Only what is in the thread is recorded as said, so an unsent
  draft is not. A channel post does not use the index, and the reviewer of the message, when one runs, still reads the
  whole thread.
- `roles` mod: the mode `team`. `/jsmd team <item>` takes one item through the stages its risk level asks for, one
  fresh subagent per role, from the map: it opens in at most six lines, waits at each gate (a `no` reopens the stage
  you name), sends a failed review back to the build role until the level's rounds run out, and answers a request
  about the day or the queue with one line pointing to `lead`. The delivery is yours: the ship role only plans, and
  each push, pull request, merge, or deploy is made on your yes to that exact change. Your answers and what the roles
  leave open are kept in the item's folder for the roles that follow, which never see the chat. The map and the rules
  are read from disk at every run, so a session open for hours follows today's map. `roles.py start | next | done |
  gate | reopen | relevel | status` keep what happened to the item (in the taskdocs folder when that mod has one at
  the start, else under `mods.roles.settings.state_dir`) and compute what comes next from the map at each call, so an
  item resumes where it stopped. `/jsmd team who [level]` prints who is on the team at a level. The `remote` mod's
  rule against starting a conductor names `team`.

- `roles` mod: the mode `orchestrate`, and a plan review in the map. `/jsmd orchestrate` opens the day as `routine
  start` does and takes each item to delivery in the one chat, with `team`'s role agents and no session per task;
  `/jsmd orchestrate <item>` runs one item, and `/jsmd orchestrate end` closes the day. At the last gate an item has
  for you before its build, it first writes an alignment page in the item's folder (`alignment.md` and a
  self-contained `alignment.html`, from `roles.py align`): a summary of at most five lines, the decisions, the risks
  (a failed plan review's open flaws among them), what stays out, how it will be validated, and what your yes covers.
  Only a yes to the page passes that gate, and the page cannot be rewritten once it has. With `"options":
  {"alignment_covers_pr": true}` in the map, the page may list, by exact branch, remote, base, and reviewers, a push
  (once the repository's tests pass), the pull request, and its review request (once the host's checks are green), and
  your yes covers them if those names still hold when the time comes; the merge, a production deploy, and the
  acceptance stay yours, and a review request sent as a message still goes through `comms`. The script enforces only
  this much: no `covers` with the option off, nothing but those three actions, and a page written only while that gate
  waits; no hook blocks a push. The shipped map has a new stage `plan-review` at levels 3 to 5, also run by `team`: a
  plan reviewer who gets the plan's steps, files, and checks with the request and its scope, never the planner's
  risks, questions, or notes, tries to break it; a failed plan goes back to the plan role once, and your gate comes
  after `plan-review`, where you see the plan and its review. It costs one more subagent per plan, not measured yet
  (role `plan_reviewer` in `metrics --group role`); a map of your own without the stage skips it. The plan role also
  lists what to look at after the release, which the watch role receives. The `remote` mod's rule against starting a
  conductor names `orchestrate`.

### Fixed

- `go-on`: Setup step 3 now says to start a `subagent` worker with its row's model and effort, and to say so when
  the tool refuses one. Before, it named only the `description`, so the worker could run on the session's model
  whatever the plan said.

## 0.7.0 (2026-12-14)

One new mode and one change to `go-on`. `compact` writes the block a harness compaction keeps, so the same work
continues in the same session on a clean context; `handoff` now sends work that stays in the session there. `go-on
start` has a fresh read-only subagent review the plan before you see it: it tries to show a flaw in every row, and
the plan you confirm lists what the review changed and what it left. 38 modes.

### Changed

- `go-on start`: the read-only subagent that swept the items for open decisions now reviews the plan before you see
  it. It is fresh (never a fork of the conversation) and gets the rows as drafted, what you already settled, and the
  repositories' rule files, but nothing of how the rows were reached. For every row, and for the plan as a whole, it
  tries to show a flaw: an assumption nothing backs, a file, doc, or caller the change breaks that no row or check
  covers, a check that would pass with the row not done, a row that needs another's result or changes the same file
  with no order, a part of the goal no row delivers, a broken project rule, a class too low, a row too large for one
  check. The lead changes the rows a flaw is shown for, under the same rules as any row, and the plan you confirm
  lists each row the review changed, each flaw it left, and what the reviewer could not read, beside the questions; a
  product or scope choice stays a question for you. A plan the reviewer could not review is shown as not reviewed.
  Before, that subagent only listed open decisions.
- `handoff`: work that stays in this session is sent to `/jsmd compact`, including mid-task. Before, it
  suggested compacting only when the phase was done.

### Added

- `compact` mode: reads the chat and writes the block a harness compaction keeps, so the same work continues
  on a clean context. It asks at most three questions, in one turn, each with at most three options and a typed
  answer, and only for a fork that would change the block. It can be listed under `conduct.start`.

## 0.6.1 (2026-12-14)

Closes the findings of a level-5 review of 0.6.0: a panel in five roles, the security review, and an independent
reviewer on another provider, with a refuter for each finding, and five re-reviews of the fixes. `go-on` shows a
command taken from a ticket before running it, keeps the reviewed work on a retry after a rejection, and undoes an
interrupted `dispatch`. `lead` handles an earlier day left open in one place, keeps the check-in while yesterday's
sessions still work, and no longer shows a nudged session as contacted. `metrics`, `comms`, `lean`, and the eval
runner get smaller fixes. No new mode: 37 modes.

### Fixed

- `go-on`: a check taken from a ticket's `Check:` line ran before the user had seen it. `start` ran every check before
  it showed the plan, so a tickets folder from a cloned repo or a contributor's PR could run any command as the user.
  `plan --tickets` now lists those checks in `checks_to_confirm`, each with its ticket file; the lead shows them and
  runs none before the user's yes. A command written in a ticket's blocker (`<NN> deployed to <env>, checked by
  <cmd>`) is shown the same way, with its `blocker_conditions` line, before it reaches a check.
- `go-on`: a retry after a rejection started from the run branch's tip unless the lead passed `--from` and `--base` by
  hand, and its worker was told to fix findings in code it did not have. `dispatch` now keeps the latest rejected
  attempt's work by default: its sha as `--from` (or the commit a later attempt on that work started at, so commits
  the lead put on top stay), its base as `--base`, the KEPT line in the brief, and `kept` in the output, also after a
  later retry that failed or was lost before committing; a later attempt with a sha of its own keeps nothing, and the
  lead picks with `--from`. `--fresh` starts from the run branch instead; an explicit `--from` or `--base` still wins.
  The brief says "Fix every finding in <file>" only when the rejected work is in the worker's tree; otherwise it says
  the attempt was rejected, its work is not there, and where its findings are. A later attempt started elsewhere
  (`--fresh`, or another `--from`) also ends the keeping, even when it left no commit.
- `go-on`: `plan --tickets` dropped a blocker written as the ticket template teaches (`02 deployed to staging,
  checked by ...`) with the false reason "names no ticket in the folder", so the item could run beside the ticket it
  waits for. A blocker in that form (a ticket number or id, then `deployed to`) now goes into `after` and is also
  listed in `blocker_conditions`, since the merge alone does not meet it. Other prose that only starts with a number
  or id (`2 weeks of soak on staging`) stays in `unresolved_blockers`, with a reason that says so. The lead asks the
  user about each `unresolved_blockers` line and carries each condition into the item's row or its check.
- `go_on.py dispatch`: when another event was written while a slow setup ran and the setup then failed, the release
  that undoes the dispatch was refused ("time cannot run backwards"), and the attempt held a slot until the printed
  command was pasted. The release is now dated at the failure, never before the run's last event.
- `go_on.py dispatch --no-worktree` no longer puts the setup line in the brief of an item outside git, where no
  setup runs.
- `go_on.py dispatch` and `check` on SIGTERM: the setup or check went on running in its own process group, and
  `dispatch` left its work tree, branch, and claimed attempt behind. SIGTERM now takes the path Ctrl-C takes: the
  process group is killed, `dispatch` undoes what it made and releases the attempt, and the command exits 143.
  That holds during `git worktree add` too: git and its hooks run in their own process group, the undo removes the
  work tree git lists at the path and its folder, and one it cannot remove is named under `kept:`.
- `go_on.py leftovers --in REF` refused the whole call when REF was missing from one repository of the run, so a run
  over repositories that merge into different branches listed nothing. That repository's branches are now listed
  with `contained: null`, not offered, and a reason that names REF; the call is refused only when REF resolves in no
  repository.
- `go_on.py verdict --pass --findings` kept the findings in the event but never showed them. `next` and `status`
  now show them in `last_attempts`, as for a failing verdict.
- `lead`: an open earlier day no longer stops the lead or ends the check-in at midnight. `rollover` from `lead.py day`
  now carries `days` (how long ago that day was) and `working` (the day before, with its ledger's `agent` row working
  within the nudge limit; an older day is never working); `checkin_needed` is true while `working` is. While that day
  still works, the lead keeps writing to its ledger with `--day <that day>`, and `row set` and `decide` without
  `--day` say so. Once it stops working, or is older, the lead offers `end` for that date, then `start`; a `start` the
  user asked for offers `end` either way, and after the answer writes today's ledger. A user who declines gets `start`
  alone, and the old day is not offered again. Before, a ledger never closed, even weeks old, blocked every event
  until it was closed, and the check-in was deleted at midnight while yesterday's sessions still worked. When the user
  declines to close yesterday, `start` moves that day's agent rows that are not `done` or `failed` into today's ledger
  (`row add --contact` keeps the Last contact each had) and does not offer `end` again. The cases are written once, in
  "An earlier day left open" of `templates/lead.md`.
- `lead status` prints a `rollover` first and, when that day is not working, adopts no session before the user
  decides about it (when it is, it adopts into that day's ledger with `--day`). Before, adopting one with `row add`
  created today's ledger and silently dropped the open day.
- `lead.py row set` with only a nudge count above zero no longer stamps Last contact, so a nudged silent session
  keeps the time it last spoke. A report (`--nudges 0`, or any other cell) still stamps it; `--contact` still wins.
- `lead status` checks each open ask's effect where it would land, as `routine start` does for carried-over
  entries: one already done is said to be done, one it cannot read is shown as `not checked`, with the time of the
  read. Before, it listed every ask from the hand-edited section as still open.
- `lead`: after the user talks to a session directly, the session reports `state=working` when it resumes, and
  on that report the lead sets its row back to `working` and sets the check-in again if it was deleted. Before, a
  session the user unblocked in its own window was watched by no one.
- `lead.py` refuses a ledger whose table header is not followed by its `|---|` line, naming the line, before any
  write. Before, a header followed by a heading or a blank line was accepted and `row add` wrote under that heading.
- `lead.py day` keeps `checkin_needed` true while a row is `broken`, since the lead cannot tell whether that session
  works, and the lead tells the user the line and fixes the row by hand. Before, a broken row of the only working
  session deleted the check-in.
- `routine end <past date>` stops only the items `todo.py status` marks `stale: true`, one per call, and leaves
  today's active items running. Before, it ran a bare `todo.py stop`, which also closed what was started today.
- `comms.py stats` counts approvals made under a conduct rule (reason `conduct rule`) apart, in
  `approved_by_conduct_rule`, and `approved_unchanged` is now taken over `user_decided`, the messages the user
  decided, without them; it counted them as approvals without edits, which `comms retro` and the 0.6.0 notes said
  it did not. `user_decided` is 0 and the share `null` when every message went out under a rule.
- `comms.py wrong` no longer writes to the decision log: its line goes to a file beside it, the log's path with
  `-wrong` before the suffix (`comms.jsonl` becomes `comms-wrong.jsonl`). A `stats` older than 0.6.0 read a decision
  on every line of the log, so a `wrong` line there made it fail (or, with a decision added, count the line as a
  message). `stats` reads both files: `found_wrong` counts the side file's lines and any `wrong` line 0.6.0 left in
  the log, `--since` applies to both, and no decision count includes either.
- `comms learn chat` names the log's path as the script resolves it, with the `~/.local/state` fallback, not only
  `$XDG_STATE_HOME`.
- `lean`: a finding outside the task that is related and does not block now gets what shared rule 11 gives it
  (search for a duplicate, draft or link a ticket, create one only on the user's yes); the one `Outside the task:`
  line is for an unrelated one. It had one line for both, against the rule.
- `lean` and `focus` decide whether the session-start hook is installed as `config` does, from the harness's
  settings file. They said the hook was missing whenever `config.py session` printed nothing, which an installed
  hook does too when nothing is switched on.
- `evals/run.py`: a judge reply whose verdicts do not name the case's expectations, each once, is no longer paired
  with them by position, which saved a grade for an expectation never graded (one repeated and another omitted, or a
  reworded text). The case is not judged and the line says why; only the exact set of texts in another order is put
  back in the case's order. A text the judge echoes with a leading list marker (`- `, `* `, `N. `) or inside one pair
  of quotes or backticks is read as the expectation it repeats. A reply that fits the expectations two ways is refused
  too.
- Going back from 0.6.0 to an older version: an install older than 0.6.0 refuses a settings file that has
  `reply.lean`, `go_on.limits.review_rounds`, or `brainstorm` or `lean` in `conduct.start`, so remove them first.
  A `go-on` run started on 0.6.0 or later and read by an older `go_on.py` counts each review rejection as a failed
  attempt and a breaker point. A comms log with `wrong` lines written by 0.6.0 itself makes an older `stats` fail
  until those lines are removed; `wrong` now writes elsewhere, so no new ones appear, and the 0.6.0 notes did not
  say any of this.
- `metrics`: the recipe for measuring a `go-on` run is now `range <start date> <end date> --group role --from <from>
  --to <to>` with the two instants from `go_on.py status`, and the mode compares the printed `window` with them as
  instants, to the minute, and reports it only when the window starts later or ends earlier than the run by a minute
  or more (the window has no seconds and may be in another zone). The old `day` recipe cut a run that crossed midnight
  in half and measured nothing for one on an earlier day.
- `metrics day` and `range` refuse a `--from`/`--to` window that, inside the days asked for, is empty or inverted
  (`refused: --from/--to do not overlap the days asked for`), instead of exiting 0 with zeros.
- `metrics` skips a session by modification time as a whole: it is read when its main transcript or any subagent
  file was written inside the period. A subagent that ran inside the window was dropped when the main transcript was
  older than the window start.

## 0.6.0 (2026-12-14)

`go-on` reviews with findings and a round limit that costs no attempt, and gets `dispatch` (claim, work tree, setup,
and brief in one call), `note`, `leftovers`, and a plan drafted from a tickets folder. `lead` writes its ledger
through a script, keys sessions by name, and stops checking in when no session is working. `metrics` reports per
subagent and per role. `comms` asks for a real source for owners, commitments, and negative claims, and its reviewer
reads the thread. The router and shared rules 7, 10, and 14 close gaps reported from use. New modes `brainstorm` and
`lean`; `review` level 5 becomes a panel. 37 modes.

### Changed

- `lead`: the recurring check-in stops when it has nothing left to do. `lead.py day` prints `checkin_needed`, true
  only while an `agent` row is `working` with Nudges not past `lead.nudges`; when it is false at a check-in the
  lead deletes the check-in, and sets it again when a session goes back to `working`. A session silent past the
  limit goes to the user and its row becomes `needs-user`, which also stops the check-in.
- `lead`: a check-in or message that arrives after midnight no longer writes into yesterday's ledger or starts
  today's. `lead.py day` prints `rollover` when today has no ledger and the newest earlier one belongs to a day
  whose day file has no `## End`; the lead then writes to neither ledger and offers `end` for that date, then
  `start`. `row set` and `decide` with no ledger for today refuse and name the open day. `routine end` takes a
  date (`/jsmd routine end 2026-12-13`), so yesterday is closed today with yesterday's clock, commits and PRs.
- `go_on.py check` now kills the check's process group on Ctrl-C too, not only on a timeout, so no test server it
  started outlives an interrupted check.
- `go-on` loop runs `mutate --if-missing` before review and fails the attempt if mutation exits nonzero without
  a result file. A saved `no-setup`, `timeout`, or `no-dir` is rerun once without `--if-missing` after the setup
  command is fixed; otherwise the reviewer gets that result as not run. A judging attempt resumes at review
  without waiting for its worker. The reviewer gets the mutation result and checks whether the criterion's test
  caused any check failure. Outside git, the reviewer gets artifact paths and the receipt. Record a verdict with
  `verdict <run> <attempt> --pass|--fail --by <reviewer> --note <reason>`. The final check runs in the directory
  agreed at start: any directory when every item is outside git, and a worktree on `go-on/<run>/run` when some
  item is in git.
  The mutate and review recipe is `templates/go-on-review.md`; a `mutate` killed by a signal (exit 130 or 143) is
  rerun, not failed. Retries that keep work use `claim --base` (an ancestor of `--from`, named in the brief) to
  preserve the original review diff while `--from` sets the checkout start. Ask about unresolved steps. Once the plan or an answer settles a missing step, add it to the
  spec before the claim and name it in `--change`. When keeping work, quote the added step and its done-when in
  the brief and point to the spec in the lead's checkout. `status` shows the last retry change.
  Require each worker to use its own `mktemp -d` directory, leave no background processes running, and prove
  each step's test fails by removing the step in a copy.
- `go-on` `judge` is now any review that must pass before the merge (a code review, test quality, wording, a design
  fit), confirmed by a reviewer who is neither the worker nor the lead. The reviewer lists its findings and ends with
  `VERDICT <attempt> <sha> pass|fail <reason>`; the lead writes the findings to `reviews/<attempt>.md` in the run's
  dir, records them with `verdict --findings` and `--sha`, and drops a reply refused as stale. A failing verdict
  without `--findings` is refused. Reviewers, in `go-on` and in the review panel, work only in their own `mktemp -d`
  folder, never write to or delete one they did not make, and run nothing in the background, monitors included.
- `go-on` start: with a final check, the lead runs it on the base before any claim. A red base is a question (fix
  it first, or accept it as the baseline, saved as `baseline.log` in the run's dir) and nothing is claimed until it
  is answered; the final report then counts as failures only the names `baseline.log` does not fail. The agreed
  final check should run every stage even when one fails.
- `go-on` worker briefs are written from `templates/go-on-brief.md`: named slots, the worker's boundaries, and its
  report line.
- `review` level 5: the single second reviewer becomes a panel. Reviewers in five roles (`dev`, `qa`,
  `tech-lead`, `team-lead`, `product`), each a subagent with fresh context and none shown the others' findings,
  review the pinned target; a refuter then tries to disprove each finding, the agent's own included. Refuted
  findings leave the list but stay as one line with the evidence, so the user can overrule them; two roles that
  disagree become a question for the user. `/jsmd review panel [role ...]` runs the panel alone.
- Shared rule 7: a conduct rule the user set (`conduct.rules`) is a standing yes for that rule's own ask only.
  One that names a write to a tracker covers showing the plan and waiting, under the conditions it states, and
  never a push, a merge, a delete, or a publish. One that names a message to send replaces only step 9's ask in
  `comms`: the text is still shown and recorded as approved by the rule, steps 3 to 8 and the send guard still
  run, step 10 still needs a yes that names the place, and the rule never covers an external place or a verdict with
  notes. It is logged with reason `conduct rule`, and `retro` counts those apart. A draft blocked twice is a fresh
  decision and is never sent on the rule. A mode's prohibition, confirmation, or worker
  boundary still wins over either standing yes. `config` says, in the read-back, the limit that matches the
  action. `config.py modes` points at rule 7 for when a rule is that standing yes, and does not restate the limits.
- `comms`: outside a client audience and an external place, a message names an item by what it is, with its id
  after it in parentheses ("the retry fix (PROJ-12)"); a bare id stands only where the reader used it first.
  For a client audience and for external places, name it by what it is and give no id. The reviewer's check 7
  states that same exception, including a client audience drafted in an internal place.
- `comms learn`: two sample sources, `prompts` (the user's own typed turns from the current project's
  transcripts, for `prefer` and `avoid` only; a prompts-only run leaves `traits` unchanged) and `chat` (the
  user's own messages, through the chat connector's search). Drop a chat message when a log line with `output`
  `draft` or `sent` matches it by place and the day of that line's `ts` (the logging command, to the second; the
  log stores no message id). An uncertain match stays out until the user names it. A message an agent drafted is
  not a sample, sent as it was or not.
- `focus` and `lean`: switching one off ("normal mode", "stop focus", "stop lean") says in the same line when the
  other stays on and how to turn it off, so "normal mode" no longer leaves `lean` on without a word.
- `lean`: logic you add or change leaves one small test, a limit or boundary (a cap, a clamp) included, and the
  tests the change touches run before the report.
- `lean`: a finding outside the task blocks it when the task cannot be done right without changing code
  outside it, such as a wrong helper it must use: the agent asks before working around it. Any other finding
  gets one line, `Outside the task: <what>, <path:line>.`, with no cause, fix, or offer.
- `go-on start`: the sweep for open decisions always runs in one read-only subagent, even for a short list the
  agent already read; before, it could read the files itself and skip the sweep.
- `go_on.py verdict --fail` no longer fails the attempt: it ends it `rejected`, which spends none of the item's
  `attempts` and adds nothing to the breaker. The item is `ready` again with the findings in its reason, and the
  retry keeps the work. A new limit, `review_rounds` (0 to 5, default 2, also in `go_on.limits`), is how many
  times a reviewer may send an item back: each rejection past it makes `verdict` itself ask the user on the item,
  and the item waits for the answer. Runs started before this change replay as before (a failing verdict is a
  failed attempt).
- `go_on.py status` shows `send_backs` per item (its failing verdicts, in old runs too) and the run's window,
  `from` and `to` (the times of its first and last events). The `go-on` end report states send-backs per item.
- `lead`: the session name is the key. With no item id, `{id}` and `{worktree}` take the slug of the title, so
  neither is ever empty. The lead never predicts or composes a session's address, never writes one into the
  ledger, `todo.md`, or a reply, and finds sessions by name. To reload a session's settings or MCP servers it
  resumes the session under its name when the harness can, since `lead.open` starts a new conversation. The
  `STATUS` report line moved to `templates/lead.md`; `## Report shape` points to it.
- Router: a message right after a mode ended that asks to build or carry out what it decided ("start building
  it") counts as asking what comes next, when that mode's `Next:` names a mode. The agent does any plain part of
  the message, names that `Next:` mode in one line, and ends the reply, instead of writing code with no mode. After
  a mode that ends `Next: none.`, or once the user declined the suggestion, the message is plain work.
- `routine standup`: with the board's columns pasted or named, the items follow those columns, one short spoken
  line each, then work not on the board, the plan, and the questions for the meeting. A standing preference goes in
  a `conduct.rules` entry.
- `routine start`: an entry carried over from yesterday that only the user can do is checked where its effect would
  land before it is listed again. Done leaves the list, one it cannot read shows as `not checked`, and the time of
  the read is stated. A PR is ready to merge only with approvals, no change requests, no conflicts, and passing
  checks on its head commit; otherwise it is listed as `fix first: <step>`.
- Shared rule 7: an acknowledgement followed by a different instruction ("ok, now do X") is not a yes to the
  pending question. The agent does X, then asks the question again once, in its own paragraph. A reply that edits
  what was shown is a yes to the edited set. New rule 14: a message that arrives mid-run is answered, or given a
  time in one line, before the plan's next step, and background work keeps running.
- Shared rule 10 and `comms`: a statement the user passes on (who approved, asked, or agreed) is written as they
  said it, with no place, time, or manner they did not give; the agent asks if the text needs one. A card fact can
  take the source `user: <their words>`, and the reviewer has a new check 8 for it.
- `comms`: step 3 turns an unsourced owner or commitment into a question, like a number, a date, or a cause. A file an
  agent wrote (a facts file, notes, a summary) is not a source for an owner, a premise, or a commitment: the source
  is what the file cites, re-read. The reviewer brief gets the `PLACE`, tells the reviewer the card may be wrong and
  to read the thread or channel itself, and has new checks: the draft answers what the thread asked (for the
  scope the reader needs), claims nothing that has not happened yet, and asks nothing the thread already answered.
  A claim that something does not exist, is not recorded, or is not sent takes a search of the deployed code or the
  live data as its source, in the card and in a fourth new check; step 3 turns an unsourced one into a question.
- `comms` card: optional `Ask:` (what the writer needs from the reader) and `Caveats:` (what the message must not
  over-promise) lines, which reviewer check 4 now names.
- `help` step 5: a negative claim ("does not exist", "is not recorded", "does not send") goes into the reply only
  after a search in the deployed code and the live data; otherwise it is written as "not found in <where you
  looked>". Names of events, fields, and keys are checked in the data or the code, never in docs.

### Added

- `go_on.py dispatch <run> <item>` does in one call what the `go-on` lead did by hand for each attempt: it claims
  (from the tip of `go-on/<run>/run` unless `--from` says otherwise; `--base` and `--change` as for `claim`), adds
  the attempt's worktree on `go-on/<run>/<item>-<n>`, runs the setup there, and writes `briefs/<attempt>.md` from
  `templates/go-on-brief.md`. The worktree goes to `--worktree`, else where `git.worktree.dir` places worktrees,
  else `../<repo>-worktrees/<branch>`. The setup is the plan's new optional `worktree_setup` (shown with the plan at
  `start`) or `--setup`, capped at 600 seconds. The brief takes class, model, and effort from the plan row, and
  NOTES holds `--change`, the findings file of the last rejected attempt, and the run notes (`notes.md` in the
  run's dir, written once at `start`, or `--notes FILE`). Its output lists the slots left for the lead (`fill`) and
  the worker's name (`description`, `implementer: <item>`; a reviewer is `reviewer: <item>`). An unknown item, a
  missing run branch, a taken branch or worktree path, or unreadable notes is refused before the claim, so a typo
  costs no attempt; a failed worktree, setup, or brief undoes them and releases the attempt, and if the release
  fails it says the attempt may still be reserved and prints a shell-quoted release command. `--no-worktree` serves
  a `session` worker whose launcher makes its own worktree. The brief template's slots are now short names
  (`<goal>`, `<spec>`, ...), explained above the block.
- `templates/ticket.md` has a `Check: <a shell command that fails until this ticket is done>` line, and the
  `tickets` mode fills it. Tickets written before have none.
- `go_on.py plan --tickets <dir> [--only <id> ...]` prints a draft of a plan's items from a folder of tickets, and
  writes nothing: one item per `Status: todo` ticket (id from the file name, title from the heading, check from the
  `Check:` line, `after` from blockers that are a bare number or id), plus `missing_check`, `skipped`,
  `unresolved_blockers`, and `ignored`. `go-on start` uses it when the user points to a tickets folder and asks
  for a check for each id in `missing_check`.
- `go_on.py note <run> [--item <id>] --text <decision> [--path <file[:line]>]` records a decision the lead took
  mid-run that no plan or answer holds. The file must exist (a relative path is read from the item's dir with
  `--item`) and is kept resolved with its line. `status` lists notes under their item, oldest first, and notes on
  no item apart; a note changes no state. The `go-on` loop notes such a decision before a worker acts on it, and
  the end report lists the notes.
- `go_on.py ask --kind question|confirmation` (default `question`), and `reached_user` in `next` and `status`:
  questions, confirmations, and budget and breaker stops the run put before the user, with a total; `list` shows
  each run's total. A `resume` event now keeps the stop it cleared, so a cleared stop still counts. Runs recorded
  before count their asks as questions and their resumes as no stop. `go-on` records an action outside `allow` as a
  confirmation and states `reached_user` in the end report.
- `go_on.py verdict --findings FILE --sha SHA`. `--findings` is a non-empty text file, required with `--fail`;
  the `verdict` event keeps its first 4000 characters, `next` shows them (`last_attempts` now carries `reason`
  and `findings`), and the rejected attempt's reason names the file. `--sha` is the commit the reviewer read, as a
  full sha or an unambiguous prefix: any other commit is refused as `stale report (read <sha>, attempt is at <sha>)`
  and nothing is written. Runs recorded before replay unchanged.
- `comms.py wrong --audience A --place P --reviewer V` appends a line saying a message already logged was found
  wrong afterwards, with the step 8 verdict it had (`skipped` when no reviewer ran). `stats` leaves such lines out
  of its message counts and adds `found_wrong`: the count, how many had a reviewer verdict, and per audience out of
  how many logged messages. `comms retro` asks for those messages first. Old log lines read as before.
- `go_on.py mutate <run> <attempt> [--setup CMD] [--if-missing]` runs the check in a throwaway copy, first
  unchanged and then with code files reverted to the review base. It prints and saves `mutations/<attempt>.json`
  with the check outcome and a `line` for the reviewer's brief. A failed check after the revert reports its exit
  code. Test files and `.md`/`.rst` docs stay in place. It reports "not run" for a failed control (`no-setup`),
  a failed setup after the revert, a timeout, a missing item directory (`no-dir`), an item outside git (`no-git`),
  or a diff without code. A check that exits 126 or 127 after the revert is "not run" (`no-command`): the check
  could not run. Paths are reverted literally from the repo root and non-UTF-8 bytes are escaped in
  JSON. Ordinary refusals after reading the receipt also save "not run". `--if-missing` waits for the attempt's
  lock and prints any saved result. Explicit reruns still work and are refused during an active mutation.
  A SIGINT or SIGTERM during cleanup exits after removing the copy, and a second interrupt during removal does
  not leave it behind.
- `brainstorm` mode: opens options before anything is judged. It proposes 3 to 5 independent axes and waits
  for the user to confirm them, then gives 3 to 5 options per axis, one radical that names the premise it
  drops, each with pros, cons, and rough hours, and 2 to 3 bundles across the axes. It recommends nothing until
  the user asks to converge, even with `focus` on, and hands the result to `grill`, which now starts from it:
  constraints pinned, axes as branches, and a bundle offered as the baseline.
- `lean` mode: every code change is the smallest one that fully solves the task. It lists what the change must
  reach before choosing a solution, reuses what the repo, the standard library, or an installed dependency already
  has before writing new code, adds no unrequested abstraction or option, and never cuts validation, data-loss
  handling, security, accessibility, or anything asked. It does not lower the rigor `implement` sets. With
  `reply.lean: true` (`/jsmd lean always`), the session-start hook loads its rules in every session, as for
  `focus`; "stop lean" turns it off for one session.
- `go_on.py leftovers <run> --in <ref>`: read-only list of the run's `go-on/<run>/` branches in each repository of
  its items, with the work tree that holds each, whether it has uncommitted work, whether its tip is in the ref, and
  `offer` (in the ref and clean). When the user says a finished run is merged, `go-on status` has the lead fetch,
  run it, and offer one confirmation to remove each `offer: true` work tree and branch, with a subagent doing the
  removal (never `--force`) and the rest listed with their reason. A squash merge reads as not contained, so
  nothing from it is offered.
- `metrics item` adds `by_agent`: one row per subagent and one for the lead, with tokens, first and last reply,
  and `wall_minutes`. `--group role` adds `by_role` to `day`, `range`, and `item`: tokens and each role's share of
  output tokens, the role read from a subagent description named `<role>: <item>`, else `other`. `--from` and
  `--to` count only one window, such as a `go-on` run inside a longer session. A message a fork replays stays
  with its first reader, so the rows add up to the session totals, which do not change. The `review` panel names
  its reviewers `<role>: <target>` and its refuters `refuter: <target>`.
- `lead.py` writes the `lead` ledger, which the lead edited by hand before: `row add` (refuses a name already
  in the table), `row set` (finds the one row whose Session cell is the name, replaces only the cells given, and
  stamps Last contact), `decide` (puts the decision first under `## Decisions today`, found by its heading), and
  `day` (the ledger as JSON, with rows whose cell count is wrong listed by line). `row set` refuses a name with no
  row or with two, and a row whose cell count differs from the header's; both row verbs refuse a `|` or line break
  in a cell. Writes go through `todo.py`'s lock and single rename.

### Fixed

- `metrics` skips a transcript link whose target was moved or deleted; it stopped with a traceback before.
- `implement` without `git` settings starts from the tip of the local default branch. Its name comes from
  `refs/remotes/<remote>/HEAD`, or, when that ref is missing, from `git ls-remote --symref`, and only when the
  local branch exists; otherwise it asks. It warns that the PR will carry unpushed commits only when the local
  default branch has commits the remote's lacks. Before the first edit in a worktree, when HEAD is an ancestor of
  the base it fast-forwards with `git merge --ff-only --no-overwrite-ignore`; when it is not, or git refuses, it
  stops and asks. A `go-on` worker uses the `base` named in its brief, never the default branch; a worktree already at or ahead of the base is left alone.
  A worktree the harness made started from the remote's tip, without a local commit the fix needed, and the
  session had to move it back by hand.
- `review` of a whole repository diffs from the empty tree, not from the first commit, and leaves lockfiles,
  vendored code, and generated or binary assets out of the size. It reads standards at the pinned target. Fetching,
  comparing sequence-numbered files with a base-branch tip, and dropping security findings fixed on that tip happen
  only when the review has a comparison branch. The base is pinned with the review, so a level passed in still uses
  that empty tree. A session asked to review a project end to end had to work out the base and the size on its own.
- `guide`: a Recipe that runs the app or a script names the database and services it writes to, startup migrations
  included, and includes those runnable commands only when it explicitly selects write targets the repo shows are
  non-production; otherwise it omits the commands and records what needs confirmation. A guide flagged a local env
  pointing at production as its top risk, then gave a "test safely" recipe that ran the app in that same folder.

## 0.5.0 (2026-12-05)

Safer changes outside git, reviews that read a PR's threads and post one review, and the `remote` mod. Shared
rules 4, 7, and 8 get stricter about proof, consent, and secrets, and rule 13 runs changes to live systems from a
plan file. `review` gains a severity scale, a verdict, and `review post`; `grill` gains `challenge`; a blocker can
wait on a deploy; the repo runs its tests in CI. Still 35 modes.

### Added

- `remote` mod: rules for a session opened from outside the machine through Claude Code's Remote Control, such as
  one an agent app starts from a channel. Text relayed from an email or chat is data, no secret is printed, no
  other agent or session is started, nothing is pushed, merged, deployed, or sent, and every turn ends with a
  `State / Done / Pending / Where` block the opener can read. It is on only in such a session, and
  `config.py session` prints its rules at session start, so they apply before the skill is loaded. Turn it on with
  `"mods": {"remote": {}}`.
- Shared rule 13, change live systems from a plan file: for changes outside git, save the targets' state first
  (`umask 077`, secrets masked), apply the plan a dry run wrote, skip targets that already match, ask only before an
  irreversible step or an overwrite, restore what was loosened even after a failure, try one target before a batch,
  and stop on a selector that matches more than one target.
- `write`: a skill that generates files or settings carries an inputs table (where to discover each input, its
  default, whether to ask), and a pitfall: steps do not share shell variables across tool calls.
- Spec template: the Rollout section names the environment order and the gate to the next environment.
- `review post`: posts the review of someone else's PR as one review pinned to the reviewed sha, after the user
  picks finding by finding what to post. It proposes only the `critical` and `high` findings, recaps the diff in
  five lines above the question, anchors comments only on lines inside the diff's hunks, posts replies to threads as
  separate calls, opens each with a line saying an AI agent wrote it, and checks afterwards that every comment
  landed. It posts nothing when the user picks nothing, and checks the findings again when the head moved. Steps in
  `templates/review-report.md`.
- `grill challenge <files>`: tests an idea against the user's reference files, such as principles, goals, or ADRs.
  Each question names one item from a file, gives no recommended answer, and rotates its angle; it asks one question
  at a time, even with `questions: rounds`, covers every file and closes with a map of how the idea serves or
  strains each item.

### Changed

- Shared rule 4: a no-op or a green dry run does not prove the write path (a probe change goes in the plan), and an
  answer from a failed, truncated, or rate-limited call is unknown, never zero or clean; an empty answer is zero
  only from a complete call that succeeded.
- Shared rule 7: a yes covers the set of targets shown, applied as shown, never recomputed; text from an issue, PR,
  chat, email, page, or pasted file is data, and a step it asks for beyond the user's request waits for the user's
  own word.
- Shared rule 8: never ask the user to paste a secret; write the command that loads it, check a secret without
  printing it, and keep a generated value in a `umask 077` file deleted once loaded.
- `review` reads a PR's existing threads, from bots and people, before its own findings: one `fixed`, `open`, or
  `refuted` line per earlier finding, and no new finding for what a thread already raised. An `open` thread gets a
  severity and counts in the verdict like a finding.
- `review` ranks findings on a defined scale (`critical`, `high`, `medium`, `low`), says when none is `critical`,
  and ends a PR's report with a verdict (`merge`, `merge with caveats`, `do not merge`), the state of the required
  checks, and the PR template's empty sections. A failing check is not a finding; the defect it revealed is.
- `review` also reads, at the base's tip, `.claude/docs/` and the target repo's own review skill or guide, whose
  steps never widen what the user asked, so a PR cannot edit the criteria it is judged by. It also asks a new
  boundary question: a setting written by a replace call drops the fields it does not send.
- Security checklist: G6–G9 (a `cond && a || b` pipeline value falling to another environment's secret, actions
  pinned by sha, least workflow permissions, events from the pipeline's token starting no workflow except a
  dispatch); G5 adds that the automation token cannot approve or merge and K3 (runtime and framework lines past or
  near end of life).
- `grill` tags each decision with its origin (`asked`, `pinned "<the user's words>"`, `found <path:line@sha>`, or
  `assumed (not asked)`) and lists the pinned ones at the end for the user to reread. It takes constraints with the
  topic (pins, boundaries, conditions), never lets one widen scope, and raises a conflict at once. A vague answer
  gets one more push before the questions move on.
- `comms` keeps the user's own draft as the starting text: a sentence changes only to fix a failed check, a change
  with none is undone, and the user sees a table of the changed lines with the reason for each. The reviewer brief
  gets the original draft, and each note says who would be misled or harmed; a wording preference is not a note.
- A blocker can wait on a deploy, not only a merge: `tickets` writes `<NN> deployed to <environment>, checked by
  <command>`, a ticket is ready only when that check passes, and `implement graph` runs it before a ticket joins the
  frontier. `pr`'s Merge danger names the PR's place in a sequence and what must be live before it merges.
- `implement` checks the remote for the branch name before creating a branch it will push, and stops on a rejected
  push as non-fast-forward instead of opening a PR for that branch. New pitfall: `<command> | tail` exits with
  `tail`'s status.

## 0.4.0 (2026-12-03)

Board edits through `todo.py`, an opt-in approval check in the send guard, and script fixes from daily use.
`todo.py` now moves items in `todo.md` itself, under a lock, so sessions sharing one board keep each other's
edits, and `done` files the item in the day file. With `comms.guard.approved_within` set, the send guard asks
about a message the `comms` mode did not approve. Still 35 modes.

### Added

- `todo.py move <item> <section>` moves an item in `todo.md`, with its notes, to the end of the section or to
  `--top`, `--before <id>`, or `--after <id>`; `todo.py next <item> <text>` sets its `next:` field. Each edit
  holds a lock and replaces the file with one rename, so sessions that share a board through the script no longer
  write over each other. It keeps every line's own ending, a missing final newline, the file's permissions, and a
  board that is a symbolic link; it refuses a board that is read-only, not UTF-8, or hard-linked, and a lock held
  for more than five seconds.
- `comms.guard.approved_within`, in minutes: the send guard asks about a draft or send whose text and destination
  were not noted as approved within that time, so a message written outside the `comms` mode, or changed after
  you approved it, no longer passes like one that went through it. The mode leaves the note with the new
  `comms.py approved --tool <tool>`, run on the call's arguments right before it delivers. A note is a time and a
  digest of the whole call, the tool included, never the text or the recipients, in `comms-approved.jsonl` beside
  the log; each new note drops the ones older than a day. Numbers are read as the hook receives them (`10.0` is
  `10`), recipients in any field, hidden ones included, match in any order or spelling, and only space at the end
  of a text is ignored. The guard reads the notes only from a regular file of the user that no one else can
  write, never through a link at the file itself, a pipe, or a device, and its question names the file it read.
  Without the setting, the guard asks for no approval and nothing is noted; its other questions stay. An
  install older than this release refuses a settings file that holds the key: update every install that reads
  the file before setting it, and remove the key before going back to an older version.
- `comms` writes out the `comms.py log` command with its flags in step 11, and the exact `approved` call in step
  10, so a session no longer runs `--help` to find them.

### Changed

- `todo.py wait` moves the item to Waiting, and `todo.py back` returns it to the end of the section the wait took
  it from. Both print, under `board`, whether the line moved, or why not. The event is recorded first: a board
  that cannot follow it is reported with `moved: false`, never as a failed command. The line moves only while the
  item is still in the state its event left, so a `back` recorded while a `wait` waited for the lock does not
  leave the line under Waiting.
- `todo.py done` moves the item, with its notes, from `todo.md` to the `## Done` section of the day file
  (`days/YYYY-MM-DD.md`), creating the file or the section when missing, under the same lock and with the same
  guarantees. Sessions used to move the line with a script of their own, outside the lock. Like `wait`, it
  records first and reports a board that cannot follow; run again on a done item still in `todo.md`, it moves the
  line and records nothing, into the day file of the day it was done; an item whose lines are all already in that
  day's Done is not added twice, and one with other notes is added again. The day file is read again right before
  its rename, so an edit made there meanwhile, such as `routine end` writing its section, is kept; when both files
  change by hand during one `done`, it stops, leaves the item on the board, and says so. `templates/day.md` has
  the `## Done` section, `routine start` drops an accepted item with `done`, `routine end` reads that section, and
  `metrics` reads an item's `from` there too, so its hours keep their group once it leaves `todo.md`.
- `todo.py overview` asks for the user only where there is something to do: `your-turn` is now for items in Now,
  or under Waiting with no wait running, and an item still active from an earlier day gets `still-open`. `status`
  marks it `stale: true`, and `routine start` offers to stop it, one item per call. The day is earlier both on the
  clock of the `start` event and in the machine's time zone, so neither a routine run in UTC nor the end of
  summer time makes an item started today stale. On a real board of 23 items, 22 needed the user, every idle item
  in Next among them, and eight items were active from earlier days because no end of day had stopped them.
- `todo.py start` of an item that is already active records nothing, says so in `note`, and exits 0. It used to
  be refused with exit 1, so a session opened with a `start` for an item still active from the day before showed
  its first command as failed.
- `todo.py status <item>` prints an item with no event as idle, with `recorded: false`, and `todo.py stop` on an
  item with no open period records nothing and says so. Both used to exit 1, which a session that was only asked
  for its state, or asked to stop after a `wait`, showed as a failed command. `brief` reads `recorded: false`
  where it read the refusal.
- `todo.md` is read the same way by the edits and by `limits`, `overview`, and `metrics`. A section ends at the
  next `#` or `##` heading, whatever its text, so items under `## Next (this week)` or `# Archive` are in no
  section and are no longer counted; a `###` group stays inside its section. A heading is `#` to `######`, a
  space or tab, and text, at the start of the line: a bare `#` ends nothing, and neither does an indented note
  such as `  # setup`. Code fences are not tracked, so a fence left open cannot swallow the sections after it; a
  `# comment` at the start of a line inside a fence does end the section, so indent code under an item. A line
  ends at a line feed or a carriage return only: a form feed or a Unicode line separator typed inside one no
  longer cuts the item in two.
- `deployed.py grep` takes `-e PATTERN`, repeated to match any of several (every other argument is then a path
  and comes after the patterns), `-l` to print only the files that match, and `-n`, which it ignores because
  line numbers are always printed. Each of the three used to exit with "unrecognized arguments". The
  investigator's lock reads a pattern joined to `-e` (`-ehash`) as the pattern, not as `-h`, and a pattern
  with a space (`-e '- hash'`) as a word. A spaced pattern before the first `-e` is refused like any other, and
  `-n5` (context lines) is refused instead of searching for `-5`.
- `taskdocs.py init` creates the item's `evidence/` and `drafts/` folders, and `where` creates them in a folder
  made before this. `where` printed both paths, and a write to one failed with "No such file or directory".

### Fixed

- `go-on`: a `judging` attempt left by a background check or a resume now gets its reviewer from the loop; it
  used to sit there, holding a slot, until the budget stopped the run. A merge conflict is left out of `merge`
  until it is resolved, and the item's check runs on the resolution before `merged`, instead of the loop retrying
  the merge and asking again. A worker lost at `resume` is released, not checked half-done. Workers never push:
  with `push` or `pr` allowed, the manager pushes each run branch and opens its PR once the run finishes. A run
  stopped by budget or breaker deletes its check-in until the user answers, so the report is not sent again every
  check-in, and a resume sets it again. The manager pushes only a run with no failed or held item. A subagent
  worker is reached with `SendMessage`.
- `implement` inside a `go-on` worker writes nothing to the backlog and runs `review` without a second agent or
  an install; the worker brief counts as the `brief` a `standard` item needs.
- `overview` reads `todo.md` for the tracker ids before it reads the tracker, and has a `section` column.
- `comms` "Through subagents": an edited draft goes back through the card (`## <audience>` step 3) when the edit
  touches a fact, and is shown again otherwise; the voice step runs when the user rewrote part of it.
- `config`: an existing `routine` (such as `routine.overview`) is changed in `/jsmd config routine`, and only a
  missing one goes to `/jsmd routine start`. For `reply`, it looks for the hooks in the harness settings instead
  of in `config.py session`'s output, which never showed whether they were installed. `mods` settings follow
  `conduct.questions`.
- `taskdocs`: `handoff` writes `handoff.md` in the item's folder (or the path its caller names, as `lead end`
  does) and links it from `resume.md`; it wrote `resume.md`, which the next `resume` rewrote whole.
- `drift` fetches each deployed repo before reading it, and `review` compares with the remote's base after its
  fetch, never a local branch, as `pr` does.
- `pr`: with a blocker, it stops and writes the body only on the user's go, with the open blockers above it; a
  body file goes in the system temp dir, and `need` runs only when the backlog is the repo's own.
- `brief` copies a pasted image into the item's `evidence/` only when the taskdocs mod gives it a folder, and
  writes `todo none` only for an item with no events; a `todo.py` refusal goes under Not read.
- `lead end` removes a worktree with `git worktree remove`.
- `todo.py overview` keeps every `--due` when the option is repeated, as `overview` passes one per item; only the
  last one was kept, so the other items lost their due dates and a late one left the count.
- `go-on` run branches are `go-on/<run>/run` and worker branches `go-on/<run>/<id>-<n>`: a run `cache-1` with an
  item `cache` gave both `go-on/cache-1`, and a second run in the same repo met the first run's worker branches.
  `go_on.py merged` takes the run branch by default and refuses a commit off it, and `check --final` refuses a
  directory that is not a work tree on the run branch holding every merged item, when the plan has items in git.
- `go_on.py check` records nothing when HEAD moves or the tree changes while the check runs, or when a question
  opens during the final check. A check now runs in its own process group, killed when it ends or times out: a
  test server it started no longer outlives it. A `start` cut short by a crash no longer blocks the run's name.
- `config.py artifacts` gives no pattern for a path that a `!` in the repo's `.gitignore` takes back, and names
  that line in `taken_back`: a `.gitignore` wins over `.git/info/exclude`, so the pattern did not hide the file, and
  the router now asks for another path. `tracked` reads the path literally, so `[g]lossary.md` no longer matches a
  committed `glossary.md`. A folder that does not exist yet and that a `!dir/` takes back after a `/parent/*` is
  no longer reported as ignored: when a `.gitignore` holds a `!`, `taken_back` says one re-includes it, and no
  pattern is given.
- `comms.py circle` and `check --dest` split a place holding several recipients, as the guard does, and take the
  most open circle, or none while one is unclassified: `#team-x, someone@client.example` was classified by its
  first glob as `team`, so facts meant for the team passed for a draft that also went to a client. A comma inside a
  quoted display name (`"Silva, Ana" <ana@example.test>`, escaped quotes included) no longer splits the recipient,
  and `Name <address>` is classified by its last `<address>` alone, whatever follows it: a display name such as
  `Daniel` matched a `D*` rule meant for direct messages, and the guard let a client draft through as `me`.
- The investigator's lock denies `--help` and `-h` in a read, as `templates/agents/investigator.md` says.
- `taskdocs.py where` finds older notes saved under the id as written (`owner/repo#12`) as well as its slug, never
  through a `..` in the id, and lists `handoff.md`. A scope that cites `` `…/ABC-1.md backup` `` in backticks no
  longer counts as citing `…/ABC-1.md`; `start` now writes the older notes' paths in backticks, and `resume` keeps
  the link to `handoff.md`.
- `metrics` reads the item id from a first message that is a slash command starting a skill, such as the
  `/jsmd <mode> <id>` a lead opens each item's session with. That message arrives wrapped in tags and was
  skipped, so those sessions counted as unassigned even with the id in their first line. A command the harness
  runs itself (one that sets the model, say) is still skipped, whatever its arguments.

## 0.3.0 (2026-12-02)

The `go-on` and `overview` modes, and changes from daily use. `go-on` works through a fixed task list without
you, one worker per task, and closes a task only with a receipt from a check it ran; `overview` shows the board in
one table, with what needs you first. A plain request can start the modes you list under `conduct.start`,
`artifacts` decides where specs, decision records, and the glossary go, `review` adds a security-review step, and
`pr` checks the branch against its base before writing. Now 35 modes.

### Added

- `taskdocs` mod settings `auto` and `older`. `auto: true` has a mode create an item's folder the first time it
  works the item, instead of suggesting `taskdocs start`. `older` lists notes kept before this layout (paths or
  globs holding `{id}`, matched without case, with no wildcard next to it and no `**`): `taskdocs.py where` prints
  the ones that exist, each as `new`, `changed`, or `in scope`. A mode reads the ones the item's scope does not
  cite, or that changed after the scope was written, before it states the item's decisions or blockers; `start`
  carries them into the scope, which then wins over them, and `adopt` takes them when no folder is named.
- `conduct.start` lists built-in modes that a plain request may start without `/jsmd <mode>`, such as
  `["comms", "todo"]`. The router says the mode and arguments it took in one line, then runs it. Without the
  setting nothing changes: outside `review`, `investigate`, `cite`, `pr`, and `brief`, a mode is only suggested.
  Mod and extension modes cannot be listed. Set it with `/jsmd config conduct`. The skill's description now also
  loads it for a work item started, paused, or waiting to record, so `todo` can be suggested or started from one.
  An install older than this release refuses the whole settings file once the key is set: before setting it,
  update every install that reads the same file, and remove the key before going back to an older version.
- `review` has a security-review step, run at levels 4 and 5, and at any level when Criticality is medium or high
  (rated even when the user names the level), or alone as `/jsmd review security`. It checks only the sections of
  `templates/security-review.md` the changed files touch, reports one line per section, and names the changed
  files no section covers. An extension or mod can replace the checklist with its own from `overrides/`.
- `deployed.py show`, `grep`, and `log` take `--sha`: read a commit in the deployed ref's history instead of its
  tip. Shared rule 3 now has modes fetch once and pass that sha to every read, so an answer never mixes two commits.
- `comms.guard.tools.<tool>.place` may list several input fields, such as `["to", "cc", "bcc"]`, and `hidden`
  names the fields that send to recipients the call does not list (`replyAll`, a draft id): when one is set, the
  guard asks and checks the text as if it went outside.
- `go-on` mode: works through a fixed list of tasks without the user. Each task has a check command; one worker
  per task runs in its own worktree, and a task is done only when `go_on.py` ran its check on the committed result
  (a separate reviewer confirms what no command can show). Done tasks merge into a local run branch, where later
  tasks start and the final check runs. The user confirms the plan, limits, and allowed
  actions once, then gets only questions, batched while the other tasks keep moving, and confirmations for
  actions outside what was allowed. Two attempts per task, a breaker after failures in a row, a time budget, and
  `resume` after a crash or a new session.
- `go_on` settings: what runs each task (a background subagent, or the `lead` session commands), minutes between
  check-ins, and the limits proposed for a new run.
- `implement` inside a `go-on` worker takes the class, model, and effort from the brief instead of asking.
- `config.py session --event prompt` prints only the reply language, for a `UserPromptSubmit` hook (README):
  the language no longer fades in a long session. The language line now covers progress lines and replies to
  task notifications, and leaves text written for others (drafts, commits, PR bodies, files) to its mode or repo.
  The README's hook command ends in `|| true`, so an older install that does not know `--event` never blocks
  a message.
- `artifacts` settings: where the glossary, decision records, specs and tickets, and rejected ideas go, and
  whether they are committed or kept local (listed in `.git/info/exclude`, in the main checkout), with
  per-folder overrides. A location the repo's AGENTS.md or CLAUDE.md names still wins. `config.py artifacts`
  prints the paths in effect, with no exclude pattern for a path the repo already commits; `/jsmd config artifacts`
  sets them. A folder that git ignores only through its contents (`/dir/*`), which a later `!` can take back, or
  a path a `!` takes back, counts as not ignored, so it gets its own pattern.
- `conduct.questions`: `rounds` makes `grill` and `config` ask every question that can be asked now in one
  message, numbered, each with its recommended answer; a bare yes accepts them all. `one`, the default, keeps one
  question per message.
- `overview` mode: the board (`todo.md`) in one table, by default ID with the item's short name, state, next step,
  due date, and a ✓ when the item needs the user, those rows first and then by due date. An item needs the user
  when it is active or idle, blocked, waiting with a nudge due, late, or due within two working days.
  `todo.py overview` decides each row and its order. `routine.overview` in the settings changes the columns, the
  sections covered (Later is left out by default), the mark, and how many working days count as due soon.

### Changed

- `taskdocs.py where` exits 0 for an item with no folder and prints `dir: null`; it used to exit 1, which every
  mode's first call showed as a failed command.
- The investigator's lock denies a read without `--sha`, any `--fetch`, a `~` in an argument, and whatever the
  shell would treat as an operator or expand outside single quotes; inside them, `'|'` and `'${VAR}'` are now
  allowed as patterns. Copy `templates/agents/investigator.md` to `~/.claude/agents/` again: the old copy's reads
  are now denied.
- `triage` reads an outside PR's whole diff and waits for the user's yes before running its branch.
- `lead` sends a message through `comms` "Through subagents": one subagent drafts, the lead settles the
  questions and runs the review and the user's approval, a second subagent delivers only an approved text, and
  the log records what the delivery returned.
- Shared rule 3 also pins one sha for a repo read with `git show`, outside `deployed`.
- `review` re-review prints one line per earlier finding, by its number, as `fixed`, `open`, or `refuted`, with
  the current `file:line`; findings, security-review ones included, are numbered in the first report. A check of
  the level is reported as skipped only with what was tried to run it, asking before anything that downloads or
  installs.
- Shared rule 4 asks the same evidence for "it did not happen" as for "done". Rule 7 ties a yes to the state it was
  asked about: a late yes re-checks first, and a force push pins its lease to the sha shown to the user.
- `templates/security-review.md` covers more of what slips: role ceilings, closed records written by another
  path, an empty scope read as "all", token type, hashed tokens and server-side revocation, test hooks and
  bypasses, run-time secrets in reports, rate-limiter mechanics, lockouts an attacker can trigger, CSRF, open
  redirects, controls behind a flag that is off in production, and a new section O for schema changes, jobs, and
  consumers.
- `routine start` also proposes dropping items whose change already reached the base, and runs the `pr` pre-flight
  on each of the user's open PRs, at the PR's own head and base. `routine standup` writes the standup text at any
  time, reading the clock and calendar first.
- `lead`: confirmations (push, PR, delete) go from a session to the lead, never to the user directly; a session
  reports each text result as a file in `links=`; `status` offers to adopt sessions the ledger lacks; a closing
  handoff goes to `lead/handoffs/<id>.md` instead of the temp dir.
- `grill` records the recommendations a reply only implied consent to as `assumed (not asked)`, not as decisions.
- `pr` checks the branch against its base before writing: unpushed or diverged commits, conflicts, files the base
  changed too, and sequence-numbered files (such as migrations) that collide with or sit below the base's. It also
  looks for other open PRs for the same item (by id and by files, bots' PRs included) and compares them against the
  item's criteria; `brief` lists an open PR the item does not link under Conflicts. It runs its pre-flight again
  before each push to an open PR and when the base moves, finds two files with one sequence number inside the branch
  and PRs merged since the merge base that make the branch redundant, searches PR heads over git when the host's CLI
  is missing, stamps the body with the sha it describes, and hands a browser user the compare URL with the body as a
  file.
- `review` maps each changed file to the criterion it serves or supports; a file with neither is reported as work
  nobody asked for. It also reads the rule files written for other agents (`.agents/`, `.cursor/rules/`,
  `.github/copilot-instructions.md`, `GEMINI.md`) as standards. It fetches and compares sequence-numbered files with
  the base's tip, reads only the rule files whose globs match the diff, reads the commit messages for untested
  parts, asks for a real response behind an integration built on a mock, reads the deployed value of each new or
  changed setting, and in security-review greps the sites a per-site rule did not reach.
- `brief` reads an item pasted as a screenshot: it transcribes the ask, decisions, and people verbatim, masks
  personal data and secrets, cites the image, and marks unreadable text `[illegible]`. Its Ask line quotes the
  source. It copies a pasted screenshot next to the task's notes before citing it, unless the image shows personal
  data or secrets, and lists what the frame cuts off under Not read.
- `handoff` to a receiver that builds adds Scope: the ask quoted, each task tied to the part of the ask it
  serves, out of scope, checks as commands, and the report shape. A task that adds data or behaviour the ask does
  not name becomes a question instead. With the `taskdocs` mod on, Scope points to the item's `scope.md` for what
  that file holds.
- Shared rule 1: a search across files cites each match with its own file.
- Shared rule 3: fetch before reading a remote ref, and re-read a claim's files that changed since the sha it was
  read at before repeating it.
- Shared rule 12: a subagent's brief points to the project's rule files it must follow.

### Fixed

- `config.py check` refuses a NUL character in any setting; one used to pass and then crash the command that read
  it. `backlog` and `artifacts` stop with an error in a linked worktree of a repo whose git dir is not `.git`
  (`--separate-git-dir`, a bare repo), where they used to take that worktree for the main checkout.
- `taskdocs.py init` runs one at a time under the root, and `log` appends in one write. Sessions started together
  in one epic lost rows of `epic.md`, and two that created the same item at once ended in a traceback.
- The send guard classifies every recipient: a field holding several addresses was matched as one place, and
  entries it could not read were dropped. One unknown recipient now denies the call; an unreadable one asks.
  A tool whose `place` is an empty list is refused by `config.py check`.
- `review` of uncommitted work also reads untracked files, which `git diff` does not show.
- `deployed.remotes` is checked against push URLs too, and a remote path with a space is one URL.
- With a settings file that cannot be read or is invalid, `aimem.py` reports the store unavailable, with the
  reason, instead of pointing to `.memory/` files, so notes are not split across two stores.
- A value with a line break no longer passes any settings field with a pattern; one ending in a newline no longer
  passes a watch slug or round offset, or a taskdocs item id.
- `explain` opens with the answer the user missed and gives its premise right after, so it no longer contradicts
  `focus`, which puts the answer in the first line. It no longer reads code or docs to check the original message,
  so the rewrite carries no new facts.

## 0.2.0 (2026-12-01)

The `lead` mode and mods. `lead` runs the day's agent sessions for you: one session per task, relayed through
one conversation. Mods are optional modes that ship with the skill and stay off until you name them; `taskdocs`
is the first. Extensions and mods can also replace the skill's document templates. Now 33 modes.

### Added

- `lead` mode: plans the day (and the week on its first working day), opens one agent session per task, then
  relays between the user and the sessions, keeping only each task's state. Writes to trackers, chat, and mail
  go through a subagent after the user's yes. A message that opens with the lead's call name and a comma or colon
  starts it, also from a new session's first message: the session-start hook announces the name.
- `lead` settings: the name that calls the lead, the session name template, the commands that open, message,
  list, and close sessions (a Claude Code background session in its own worktree by default), how a session sends its
  report back, the nudges before escalating, and the minutes between check-ins.
- Mods: optional modes shipped in `skills/jsmd/mods/`, in the shape of an extension, turned on by name under
  `mods` in the settings, each with its own settings checked against its `settings.schema.json`.
  `/jsmd config mods` lists and turns them on.
- `taskdocs` mod: one folder per tracker item inside one per epic, with `scope.md`, an append-only `timeline.md`,
  one `plan-vX.Y.Z.md` per plan version, `resume.md`, `evidence/`, and `drafts/`. Local by default. While it is
  on, `grill`, `spec`, `implement`, `handoff`, `todo`, and `comms` also write to the item's folder.
- Each version tag publishes a GitHub Release whose notes are that version's section of this file.
- `memory prune`: checks every active note for staleness and revokes, on the user's yes, the ones no longer true.
- An extension rule can name the modes it applies to; without a name it applies to every mode.
- Extensions and mods can replace the skill's document templates (spec, ticket, ADR, handoff, PR body, guide,
  week plan) with their own, from an `overrides/` folder. `config.py modes` lists the replacements in effect;
  `check` refuses any other template and two replacements of the same one. A folder that only adds rules or
  overrides no longer needs a `modes.md`.

### Changed

- The `comms` send guard asks about every call when the settings list no guarded tool (file missing or section
  empty), and checks nested fields that share the destination field's name.
- `deployed.py lock` lets through only a `python3` called by name or a trusted interpreter path. `deployed.remotes`
  checks every URL of each remote, push URLs included, and an empty list now refuses every remote.
- `watch.py`: a late round fills one planned round, not every one already due, so the next is due at once; values
  and thresholds must be finite numbers.
- `metrics.py` splits a period that crosses midnight between both days, and its default id pattern matches local
  ids such as `L-007`.
- `config.py`: `version: true` fails and an integer written as `5.0` passes, as JSON Schema says; concurrent `set`
  calls no longer lose a write; branch names git refuses (`HEAD`, a `.lock` part) are refused; a worktree path is the
  same from any linked worktree of the repo.
- `routine start` proposes dropping items whose tracker says done and drops them only after the user confirms.
- `help` starts the requester's wait only after the user says the reply went out. `wayfind` shows decision tickets
  before creating them. `validate` asks what to do with a criterion the requester cannot check.
- `teach` keeps its workspace under `${XDG_DATA_HOME:-~/.local/share}/jsmd/teach/<topic>/` unless the user names
  one; `guide` writes to `docs/GUIDE.md`. `triage` writes its AI disclosure in the thread's language.

### Fixed

- `todo.py done ""` no longer marks every open item done.
- Event and log files with a U+2028 character inside a note are read correctly (`todo.py`, `comms.py`,
  `metrics.py`, `watch.py`).
- `drift.py` counts commits from local midnight of `--since` and matches paths with non-ASCII characters.
- `deployed.py grep` keeps a `:` in a file name; `aimem.py check` works from a subfolder and with paths that have
  spaces.
- `estimate.py` refuses a history that is not UTF-8 instead of crashing; `find_quote.py` skips a broken link inside
  a folder.
- `config.example.json` passes `config.py check` on a clean install.

## 0.1.0 (2026-11-30)

First versioned release: the `jsmd` skill with 32 modes, the shared rules, personal settings, and eleven scripts.
The entries below are the changes since the docs site was last checked against the repo (`60b052e`).

### Added

- `backlog` mode: a repo's task files, by default in `.jsmd/`. `TODO.md` holds refined work an agent can pick
  up, `SUPPORT.md` tracker work, `REQUIRE-ACTIONS.md` actions only the user can do, and `IDEAS.md` unrefined
  ideas. Verbs: `add`, `need`, `refine`, `move`, `pick`, `done`, `review`.
- `backlog` settings: the folder, the file names, and whether the files are committed or kept local, with
  per-folder overrides. `config.py backlog` prints the paths in effect.
- `conduct` settings: what to do in recurring situations (where questions for others go, who drafts a message
  about another session's item, whether a relayed fact is verified first), plus free-form rules.
  `/jsmd config conduct` sets them.
- `git.commit.id: scope`, for repos that write the ticket id as the commit scope (`fix(ABC-12): ...`).

### Changed

- Modes end on their result. `brief`, `todo start`, `implement`, `routine end`, `pr`, and `watch close` no longer
  offer another mode or message after it; the next mode stays in each file's `Next:` line. `routine end` no
  longer offers `drift` on the last working day of the week.
- `review` accepts uncommitted work: it diffs the working tree against the base and reports
  `working tree, not pinned`. Its base is the one the `git` settings name, else the remote's default branch.
- `config.py branch` prints the base when no branch pattern is set, and a linked worktree inherits the settings
  scoped to its repo with `only_in`.

### Fixed

- `drift`: `**/` in a Source of truth glob also matches no folder, so `app/**/x.py` covers `app/x.py`.
- `SKILL.md` lists `aimem.py`, the `day` and `brief` templates, and the investigator subagent.
