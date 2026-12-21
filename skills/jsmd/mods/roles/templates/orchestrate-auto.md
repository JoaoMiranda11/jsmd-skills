# `orchestrate auto`

`orchestrate`'s `## auto`, `## status` and `## stop` run this: the day, run on its own, calling the user only in
three boxes. Follow `templates/orchestrate-go.md` (this mod's folder) but for what follows; nothing else of it is
restated here. A bare step number is one of this file's.

## Steps

1. This chat's run. Only an id this chat holds (opened, or named by the user, in this chat) is this chat's run; with
   one, `go show --run <id>`, and under `auto` only: with its `stop` set, step 9 first; else its free items (step 4)
   go on with `next`, with `go resume` when `waiting` and one is free; an item with an open ask waits for its answer.
   With
   none held, never take a found run as this chat's unasked: `go show`, and under `auto` and `stop` list each open run
   whose `limit.from` is `run` (id, items, `opened_at`) and ask in the plan box whether one is this chat's or, under
   `auto`, whether to open a new day; the question goes in the reply, with no `go ask` (no run is held); change
   nothing before the answer. Under `status` with no id held, show those runs and change nothing. None found: under
   `auto`, open the day (step 2); under `status` and `stop`, say no auto run is open and change nothing. Never wait
   on, close, or ask about a run the user did not name as this chat's.
2. Open the day. The profile as `modes/orchestrate.md` `## Profile`; the order as its step 1 (`modes/lead.md` `start`
   steps 1 and 2, `modes/routine.md` `start` step 5); the queue of step 3; each item's class and level as `team.md` step
   1 rates them. Show one table: item, class, level, `done when` (step 3), and, for each light item (its level, in
   `roles.py list --profile <name>`, has no alignment gate and no `ship` stage: levels 1-2 in the shipped map) when that
   list shows `alignment_covers_pr` on, the branch, remote and base its yes covers. Both last columns are required. The
   branch and base as `templates/build.md` computes them; the remote is the repository's only remote, or the base
   branch's configured remote; one that cannot be known is shown `unknown` and is not covered. Under the table, one line
   per item left out (step 3), and each `scripts/todo.py limits` count at or over its limit (the ask of `team.md` step
   1, taken here). One yes covers the order, the drops and the limits; an edit is a yes to the edited set (rule 7). No
   item left to run (every one left out or sent to refine): open no run, send the boxes in the reply with no `go ask`,
   and end; a later `auto` opens the day. Else `roles.py go open --profile <name> --max-minutes 600 <item> ...`: N is
   600 for every auto open, never left out, never `go_on.limits.max_minutes`. Then `roles.py start` each item with no
   state; an item with a state (step 3's state read finds one) goes on with `next`, never `start`. For each item write
   its `done when`, as the yes confirmed it, to `stages/decisions.md`; a repository TODO item gets `taken:` as
   `modes/backlog.md` `## pick` step 3 says; with `alignment_covers_pr` on, each light item gets `stages/covers.json`
   with the targets its row showed, in the `covers` shape of `templates/alignment-input.md` (`push.branch`,
   `push.remote`, `pr.base`), an unknown key left out. For each item the yes dropped,
   `go ask <item> --box plan --text <its row>` and `go answer <n> --text no`, so step 3 leaves it out for this run.
3. Queue: each source by its own test, the ids, the state read, what is left out, and when to read it again, as
   `templates/orchestrate-auto-queue.md` (this mod's folder) says.
4. Three boxes, the only messages to the user besides step 8, each batching all that waits at that moment:
   - plan: the day table, runs to identify (step 1), new items with their rows, and alignment pages as
     `modes/orchestrate.md` step 3 writes them;
   - refine: items failing their ready test, `blocking` scope_check findings, the product, scope, or priority
     questions `team.md` step 4 sends, and each refine stage's ask (`templates/refine.md` steps 1 and 3), level 5's gate
     after `refine`, when the profile keeps it, in the same entry;
   - review: open PRs with the review stage's verdicts, parked items with their reasons, the delivery gate after
     `ship` of any other item, a light item's target unknown or changed, a light item's push and PR waiting for
     their own yes (step 5), a `watch` `yellow` or `red` (`team.md` step 3), a run limit reached, and the merge,
     deploy, tracker update and messages the user still owes.
   Any other gate `next` stops at with `who` `user` (a level's own, as level 5's after `review`, or one a profile adds)
   goes in the plan box when it comes before `build`, else in the review box; `roles.py gate` runs on the answer. Each
   question once a run is held (not step 1's, nor step 2's table) is
   `go ask <item> --box <box> --text <question> --run <id>`, with no `<item>` for one about the whole run (a limit), and
   its reply `go answer <n> --text <reply> --run <id>`. An item is free when the run has no `stop` and no open ask with
   no item, and the item has no open ask, is not parked, has no result, does not wait at a gate with `who` `user` or an
   `auth` pause or a `limit` stop, and its `next` is `run` (any `wait_until` past), `confidence`, or a gate whose `who`
   is a role, passed or asked as `templates/refine.md` says. One wait covers the whole run: `go wait` only once no item
   is free, and `go resume` as soon as one is; a box sent while other items still work starts no wait, and a `go wait`
   refused as already waiting means the wait is open. These replace the calls of `templates/orchestrate-go.md` steps 2
   and 3.
5. A light item has no alignment page and no `ship`. With `alignment_covers_pr` on, at `finished`:
   compare `stages/covers.json` with `stages/build.json`'s `branch` and `base` and the branch's remote. All equal:
   run `templates/delivery.md`'s `push` and `pr` bullets as if `covers` listed exactly those two, with no `review`
   bullet, and put the PR in the review box. A key missing or a value changed: push nothing; the review box shows
   both values, and the push and PR wait for the user's own yes; on it, write the values they confirmed to
   `stages/covers.json` before the push, so push-preflight reads them. With the option off the push and PR of a light
   item wait for the user's own yes in the review box, the targets they confirm written to `stages/covers.json` the
   same way; any other item's go through `templates/delivery.md` at its
   gate after `ship`, unchanged.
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
   unchanged, but a `limit` at `stopped` waits in the review box, with step 4's wait rule in place of the table's
   `go wait`.
9. Run limit: when `go show`'s `stop` is `minutes` or `breaker`, start no stage, let those under way end, ask in the
   review box, with no `<item>`, whether to go on past which limit (600 minutes, or the breaker), unless `go show`
   already holds an open ask with no item, and wait as step 4 says. On the reply, answer every open ask with no item; on
   a yes, `go extend --run <id>` with `--minutes 600` for the minutes and `--reset-breaker` for the breaker (both only
   when both were reached and the yes covers both), and go on in the same run, its asks, parked items, and `taken` items
   kept; on a no, `## stop`, which leaves the run open with no check-in until the user asks for `auto` again.
10. Wake-up: end the turn. Wake on replies, notices, each item's `wait_until` or CI, and a harness check-in every
    `go_on.check` minutes (default 30; `CronCreate` in Claude Code, as `modes/lead.md` Setup step 5), its prompt
    naming the run id. Never sleep or poll.
11. End: with no ready item left and none running, send the review box when something waits, and the report of
    `templates/orchestrate-go.md` step 5. `go close` only when no ask has `answer` null, no item waits at a gate, none
    is parked, and every item is finished, failed, or dropped; an open refine ask about an item not in the run does not
    count, and is answered `go answer <n> --text "left for a later day"` only just before that `go close`, never while
    the run stays open. Else the run stays open, the check-in stays, and the turn ends.
12. Never merge, deploy, write a tracker, or send a message (rule 7): the review box asks for them. Never call
    `go-on`.

## status

Step 1's run; change nothing. `go show --run <id>`, and step 3's state read for each item: one line per
item (its stage, and what it waits on: a gate, an open ask, a parked reason, a `wait_until`), then per box its open asks
with their `n`, the plan box also listing ready queue items not in the run.

## stop

Step 1's run; with none held, ask as step 1 says and change nothing. Start no new item or stage, let the stage
under way end and record its reply as `team.md` says, and delete the check-in. Then `go close` when step 11's
conditions hold; else `go wait` (unless already waiting) and leave the run open with its asks, gates, and parked
items, saying what stays open. Item states stay in `roles.py`: a later `auto` (step 1) or `orchestrate <item>`
resumes them with `next`, never `start`.

Next: none.
