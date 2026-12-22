# orchestrate

Opens the day and takes each item to delivery in this one chat, with the role map's agents, coming back to the
user only for decisions. Run as `/jsmd orchestrate` (the day), `/jsmd orchestrate <item>` (one item),
`/jsmd orchestrate go <item> ...` (a list, run through with no stop but the needed ones), `/jsmd orchestrate auto`
(the day, run on its own; it calls the user only in the plan, refine, and review boxes, or for an `auth` pause),
`/jsmd orchestrate status` and `/jsmd orchestrate stop` (that run's state, or stop it without losing it),
`/jsmd orchestrate end` (close the day), `/jsmd orchestrate config` (create or change a profile), or
`/jsmd orchestrate who [level]` (who is on the team). `--profile <name>` picks one. The `lead.call` name opens the
day here, or `auto` under `lead.call_mode: auto`, while this mod is on and `roles.py check` passes (router).

It is `modes/routine.md` for the day, as `modes/lead.md` `start` uses it, and `templates/team.md` (this mod's folder)
for each item. Read them from disk at the start of every run that opens or ends the day or takes an item (`go` and
`auto` included) and follow them, but for the differences below; nothing else of theirs is restated or changed here.
`who`, `status`, `stop`, and `config` need none of them: read only what their own section names; with a stage under
way, `stop` reads `templates/team.md` `<item>` to record its reply.

## Differences

| From | There | Here |
|---|---|---|
| `lead` | One agent session per task, opened with `lead.open` and followed through a ledger | No session and no ledger: each item runs in this chat as `templates/team.md` `<item>` says |
| `team.md` | At a gate, what the stages since the last gate produced is shown by path, in six lines | At the gate `next` marks `alignment: true`, an alignment page is written first (step 3), whatever the profile; a level with no alignment gate (1-2 in the shipped map, or a profile whose stops drop it) has no page |
| `team.md` | Each push and pull request waits for its own yes | The same with `alignment_covers_pr` off, as in the `default` profile; with it on, as `roles.py list` shows it, the yes to the page covers the ones it lists (step 4) |
| `team.md` | A `stopped` item waits for the user, and `roles.py resume <item>` runs on their word | Under `go`, a `schema` stop is `go result <item> failed` at once, with no wait and no resume; only a `limit` stop or an `auth` pause waits for the user (`templates/orchestrate-go.md` step 5's table) |
| `go` | A level 1-2 item has no alignment page, so its push and PR each wait for their own yes | Under `auto` with `alignment_covers_pr` on, the yes to the day table covers a light item's (no alignment gate and no `ship` stage; levels 1-2 in the shipped map) push and PR to the targets its row showed (`templates/orchestrate-auto.md` step 5); off, each waits for its own yes. Items park into the review box |

## Profile

Before step 1 or `go`: `--profile <name>` when given, else `roles.py profile pick --cwd <dir>`. A `pick` takes it.
With no pick, when `choices` holds a name besides `default`, ask which, listing them, and go on with the answer;
else go on with `default`. Say the profile in the first line, and each `broken` one pick left out with its errors.
Pass `--profile <name>` to `roles.py start` and `list`; an item already started keeps the profile its state records,
which every other command, `brief` included, reads by itself. `parallel` and `max_parallel` come from `list`.

## Steps

1. With no item: `modes/lead.md` `start` steps 1 and 2, then `modes/routine.md` `start` step 5, showing, in place of
   that mode's step 4 tags, one table of the day's items in order, each with its class and level, and waiting for
   one confirmation of the order and the drops. Then take the items in that order, each as steps 2 to 4. With an
   item: steps 2 to 4 for it.
2. Run the item as `templates/team.md` `<item>` says; when it starts, `/jsmd todo start` for it, as `lead start` step 6
   does. When an item waits for the user (a gate, a question, exhausted rounds), say so with its id and ask, in the same
   message, whether to wait or to go on with the next item; go on unasked only when it waits on something outside the
   chat (a release, a review by someone else). Every question and every yes names its item: a reply that could be for
   two items is asked again in one line.
3. At a gate that `next` reports with `alignment: true`, before asking:
   - `roles.py align <item>`, with the JSON object `templates/alignment-input.md` (this mod's folder) describes on
     stdin, filled as it says.
   - Give the user the page's path, say in two sentences what you understood the item to be, and repeat the
     `covers` lines `align` printed. Wait.
   - Only a yes to the page passes the gate: a reply that says yes, approves, or says to go ahead, about this item
     and nothing else. A reply that changes something is not one: write the change to `stages/decisions.md`, write the
     page again, and ask again. A no is `templates/team.md`'s.
4. At the gate after `ship`, follow `templates/delivery.md` (this mod's folder).
5. Read-only checks may be scheduled while an item waits (a pull request, a pipeline, a thread, the signals after
   a release): each writes what it found to the item's `stages/` and never sends, posts, or changes anything.
   Delete an item's checks when it is `finished` or `dropped`, and all of them at `end`.
6. `end`: `modes/routine.md` `end`; then one line per item neither `finished` nor `dropped`: what it waits on.

## go <item> ...

Follow `templates/orchestrate-go.md` (this mod's folder).

## auto

Follow `templates/orchestrate-auto.md` (this mod's folder).

## status

Follow `templates/orchestrate-auto.md` `## status` (this mod's folder).

## stop

Follow `templates/orchestrate-auto.md` `## stop` (this mod's folder).

## config

Follow `templates/orchestrate-config.md` (this mod's folder).

## who [level]

`roles.py list [--level <n>]`, printed as one table per level: stage, plain name (`display`), role, model · effort
(with `source` when it is `dispatch`), then one line each for the review lenses (the `review` stage's roles, its
text-only roles, the panel), the gates, and the review rounds with what follows the last one. Read it from the
script each time; this file holds no copy. `## Profile` does not run for `who`: with `--profile <name>`, pass it to
`list` and name the profile above the tables; without it, print the map as it is.

## Stop when

- The day: every item is `finished`, `dropped`, or waiting on the user or on something outside, its state in a line.
- One item: as `templates/team.md` says. `end`: the day file is written and the checks are deleted.
- `auto`: the turn ends with the run closed or open as the template's step 11 says. `status`: shown, nothing
  changed. `stop`: the run is closed, or waits with what stays open said.
- `go`: the report is sent. `config`: the profile is written and `roles.py check` passes, the old value is back,
  or the user stopped.
- `who`: the table is printed.

## Pitfalls

- A second copy of `lead`, `routine`, or `team.md` kept here drifts: this file changes only when a row of the table
  does.
- The page is for the user to understand before saying yes, not a record: what happened is in `pipeline.json`.

Next: none.
