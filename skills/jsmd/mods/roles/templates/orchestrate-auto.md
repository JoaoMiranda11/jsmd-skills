# `orchestrate auto`

`orchestrate`'s `## auto`, `## status` and `## stop` run this: the day, run on its own, calling the user only in
three boxes. Follow `templates/orchestrate-go.md` (this mod's folder) but for what follows; nothing else of it is
restated here. A bare step number is one of this file's.

## Steps

1. This chat's run. Only an id this chat holds (opened, or named by the user, in this chat) is this chat's run; with
   one, `go show --run <id>`, and under `auto` only, `go resume` when `waiting` and its items go on with `next`. With
   none held, never take a found run as this chat's unasked: `go show`, and under `auto` and `stop` list each open run
   whose `limit.from` is `run` (id, items, `opened_at`) and ask in the plan box whether one is this chat's or, under
   `auto`, whether to open a new day; the question goes in the reply, with no `go ask` (no run is held); change
   nothing before the answer. Under `status` with no id held, show those runs and change nothing. None found: under
   `auto`, open the day (step 2); under `status` and `stop`, say no auto run is open and change nothing. Never wait
   on, close, or ask about a run the user did not name as this chat's.
2. Open the day. The profile as `modes/orchestrate.md` `## Profile`; the order as its step 1 (`modes/lead.md`
   `start` steps 1 and 2, `modes/routine.md` `start` step 5); the queue of step 3; each item's class and level as
   `team.md` step 1 rates them. Show one table: item, class, level, `done when` (step 3), and, for each level 1-2
   item when `roles.py list --profile <name>` shows `alignment_covers_pr` on, the branch, remote and base its yes
   covers. Both last columns are required. The branch and base as `templates/build.md` computes them; the remote
   is the repository's only remote, or the base branch's configured remote; one that cannot be known is shown
   `unknown` and is not covered. Under the table, one line per item left out (step 3), and each
   `scripts/todo.py limits` count at or over its limit (the ask of `team.md` step 1, taken here). One yes covers
   the order, the drops and the limits; an edit is a yes to the edited set (rule 7). No item left to run (every one
   left out or sent to refine): open no run, send the boxes in the reply with no `go ask`, and end; a later `auto`
   opens the day. Else
   `roles.py go open --profile <name> --max-minutes 600 <item> ...`: N is 600 for every auto open, never left out,
   never `go_on.limits.max_minutes`. Then `roles.py start` each item with no state; an item with a state
   (`roles.py status <item>` prints one) goes on with `next`, never `start`. For each item write its `done when`,
   as the yes confirmed it, to `stages/decisions.md`; a repository TODO item gets `taken:` as `modes/backlog.md`
   `## pick` step 3 says; each level 1-2 item gets `stages/covers.json` with the targets its row showed, in the
   `covers` shape of `templates/alignment-input.md` (`push.branch`, `push.remote`, `pr.base`), an unknown key left
   out.
3. Queue, each source by its own test.
   - Repository `TODO.md` (`scripts/config.py backlog`): an item passing `## Ready` of `templates/backlog.md` (the
     skill's folder), leaving out one whose `blocked` names an item not finished and one with `taken` set; its
     `done when` is its ticket's criteria or its `accept`.
   - Routine `todo.md`: a tracker item is ready when its source's `show` gives criteria and the line has `next`; a
     local item when it has `desc` and `next`, its `done when` written from them for the day table, so the yes
     confirms it. Leave out an item `scripts/todo.py status` reports `blocked` or `waiting`, and any line under
     `## Waiting`.
   - Ids: a repository `TODO.md` item runs as `<repository folder name>-<its id>` in every `roles.py` call and box,
     so two repositories' `T-001` never share a state; the day table shows both, and `taken:` and its own files keep
     its id. A routine `todo.md` item keeps its id.
   - In both: leave out an item in another open run `go show` lists, an item whose `roles.py status --read-only` is
     `finished`, and each id already in this run's `items`; take each id once across the two files; say each one
     left out in one line. An item failing its test goes to the refine box with what it lacks, and is not run.
   - Read the queue again each time an item ends or parks. A new ready item after the yes goes to the plan box,
     batched, with its row and `go ask <item> --box plan` (the item need not be in the run yet); on its own yes
     `go add <item> --run <id>`, then as step 2 (`start` only with no state,
     `done when`, `taken`, `stages/covers.json`); never under the morning yes.
4. Three boxes, the only messages to the user besides step 8, each batching all that waits at that moment:
   - plan: the day table, runs to identify (step 1), new items with their rows, and alignment pages as
     `modes/orchestrate.md` step 3 writes them;
   - refine: items failing their ready test, `blocking` scope_check findings, and the product, scope, or priority
     questions `team.md` step 4 sends;
   - review: open PRs with the review stage's verdicts, parked items with their reasons, the delivery gate after
     `ship` of level 3 and up, a level 1-2 target unknown or changed, a run limit reached, and the merge, deploy,
     tracker update and messages the user still owes.
   Any other gate `next` stops at with `who` `user` (a level's own, as level 5's after `scope` and `review`, or one
   a profile adds) goes in the plan box when it comes before `build`, else in the review box; `roles.py gate` runs
   on the answer. Each question once a run is held (not step 1's, nor step 2's table) is
   `go ask <item> --box <box> --text <question> --run <id>`, with no `<item>` for one about the whole run (a limit),
   and its reply `go answer <n> --text <reply> --run <id>`. One wait covers the whole run: `go wait` only once no
   item can go on without the user (each waits on a box, a gate, or an `auth` pause, or is parked), and `go resume`
   as soon as one can; a box sent while other items still work starts no wait, and a `go wait` refused as already
   waiting means the wait is open. These replace the calls of `templates/orchestrate-go.md` steps 2 and 3.
5. Levels 1 and 2 have no gate, so no alignment page and no `ship`. With `alignment_covers_pr` on, at `finished`:
   compare `stages/covers.json` with `stages/build.json`'s `branch` and `base` and the branch's remote. All equal:
   run `templates/delivery.md`'s `push` and `pr` bullets as if `covers` listed exactly those two, with no `review`
   bullet, and put the PR in the review box. A key missing or a value changed: push nothing; the review box shows
   both values, and the push and PR wait for the user's own yes. With the option off, or at level 3 and up, the
   push and PR wait for the user's own yes; level 3 and up through `templates/delivery.md` at the gate after `ship`,
   unchanged.
6. Park, never `failed` (the breaker) and never a wait outside the boxes: rounds exhausted, a failing test or check,
   a push-preflight step 1 mismatch (branch or `HEAD` differs from `stages/build.json`) with both values as its
   reason, and a push-preflight blocker or question (its step 4) are each
   `go result <item> parked --reason <why> --run <id>`. The queue goes on; the reason shows in the review box.
7. Return from review, on the user's word naming the item, by its cause: `stopped`: `roles.py resume <item>`; rounds
   exhausted: `roles.py relevel <item> --more-rounds <n>`; a wrong level: `relevel --level`; a failing test or check, a
   preflight mismatch, or an asked change: `roles.py reopen <item> <stage> --note <why>` with the done stage the cause
   points to (`build` for the code, `scope` or `plan` for what to build); `reopen` takes only a done stage, and its
   refusal lists them. Then, only when `go show` lists the item in `parked`, `go unpark <item> --run <id>`, so the item
   counts as running again and its build asks `go overlap` again; a `stopped` item that was never parked needs only
   `roles.py resume <item>`.
8. Only an `auth` pause calls the user outside a box, waiting as step 4 says; `roles.py resume <item>`, and `go resume`
   when the run waits, on their word. `schema` and `limit` follow `templates/orchestrate-go.md` step 5's table
   unchanged, but a `limit` at `stopped` waits in the review box.
9. Run limit: when `go show`'s `stop` is `minutes` or `breaker`, start no stage, let those under way end, ask in the
   review box, with no `<item>`, whether to go on past which limit (600 minutes, or the breaker), and wait as step 4
   says. On a yes, `go extend --minutes 600 --run <id>` (with `--reset-breaker` for the breaker) and go on in the
   same run, its asks, parked items, and `taken` items kept; on a no, step 11's end.
10. Wake-up: end the turn. Wake on replies, notices, each item's `wait_until` or CI, and a harness check-in every
    `go_on.check` minutes (default 30; `CronCreate` in Claude Code, as `modes/lead.md` Setup step 5), its prompt
    naming the run id. Never sleep or poll.
11. End: with no ready item left and none running, send the review box when something waits, and the report of
    `templates/orchestrate-go.md` step 5. `go close` only when no ask has `answer` null, no item waits at a gate,
    none is parked, and every item is finished or failed; else the run stays open, the check-in stays, and the
    turn ends.
12. Never merge, deploy, write a tracker, or send a message (rule 7): the review box asks for them. Never call
    `go-on`.

## status

Step 1's run; change nothing. `go show --run <id>`, and `roles.py status <item> --read-only` for each item: one line per
item (its stage, and what it waits on: a gate, an open ask, a parked reason, a `wait_until`), then per box its open asks
with their `n`, the plan box also listing ready queue items not in the run.

## stop

Step 1's run; with none held, ask as step 1 says and change nothing. Start no new item or stage, let the stage
under way end and record its reply as `team.md` says, and delete the check-in. Then `go close` when step 11's
conditions hold; else `go wait` (unless already waiting) and leave the run open with its asks, gates, and parked
items, saying what stays open. Item states stay in `roles.py`: a later `auto` (step 1) or `orchestrate <item>`
resumes them with `next`, never `start`.

Next: none.
