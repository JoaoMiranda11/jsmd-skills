# orchestrate

Opens the day and takes each item to delivery in this one chat, with the role agents of `team`, coming back to the
user only for decisions. Run as `/jsmd orchestrate` (the day), `/jsmd orchestrate <item>` (one item),
`/jsmd orchestrate go <item> ...` (a list, run through with no stop but the needed ones), `/jsmd orchestrate end`
(close the day), or `/jsmd orchestrate config` (create or change a profile). `--profile <name>` picks one.

It is `modes/routine.md` for the day, as `modes/lead.md` `start` uses it, and `team.md` (this folder) for each item.
Read them from disk at the start of every run and follow them, but for the differences below; nothing else of
theirs is restated or changed here.

## Differences

| From | There | Here |
|---|---|---|
| `lead` | One agent session per task, opened with `lead.open` and followed through a ledger | No session and no ledger: each item runs in this chat as `team <item>` |
| `team` | At a gate, what the stages since the last gate produced is shown by path, in six lines | At the gate `next` marks `alignment: true`, an alignment page is written first (step 3) |
| `team` | Each push and pull request waits for its own yes | With `alignment_covers_pr` on as `roles.py list` shows it, the yes to the page covers the ones it lists (step 4) |
| `team` | A request about the day or the queue gets one line pointing to `lead` | It is answered here, from `todo.md` and each item's `status` |
| `team` | A `stopped` item waits for the user, and `roles.py resume <item>` runs on their word | Under `go`, a `schema` stop is `go result <item> failed` at once, with no wait and no resume; only a `limit` stop or an `auth` pause waits for the user (step 5's table) |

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
2. Run the item as `team.md` `<item>` says; when it starts, `/jsmd todo start` for it, as `lead start` step 6 does.
   When an item waits for the user (a gate, a question, exhausted rounds), say so with its id and ask, in the same
   message, whether to wait or to go on with the next item; go on unasked only when it waits on something outside
   the chat (a release, a review by someone else). Every question and every yes names its item: a reply that could
   be for two items is asked again in one line.
3. At a gate that `next` reports with `alignment: true`, before asking:
   - `roles.py align <item>`, with the JSON object `templates/alignment-input.md` (this mod's folder) describes on
     stdin, filled as it says.
   - Give the user the page's path, say in two sentences what you understood the item to be, and repeat the
     `covers` lines `align` printed. Wait.
   - Only a yes to the page passes the gate: a reply that says yes, approves, or says to go ahead, about this item
     and nothing else. A reply that changes something is not one: write the change to `stages/decisions.md`, write the
     page again, and ask again. A no is `team.md`'s.
4. At the gate after `ship`, follow `templates/delivery.md` (this mod's folder).
5. Read-only checks may be scheduled while an item waits (a pull request, a pipeline, a thread, the signals after
   a release): each writes what it found to the item's `stages/` and never sends, posts, or changes anything.
   Delete an item's checks when it is `finished`, and all of them at `end`.
6. `end`: `modes/routine.md` `end`; then, for each item not `finished`, one line with what it waits on.

## go <item> ...

1. Runs of other chats go on beside this one: never wait on, close, or ask about them. `roles.py go show` first;
   this chat's run is the one whose id it holds, or whose items are the ones asked: resume it (`go resume` when
   `waiting`; an item with a state goes on with `next`, never `start`). Else show one table (item, class, level,
   profile, and whether `list` marks a gate `alignment`), leaving out in one line items in another open run; on one
   yes, `roles.py go open --profile <name> <item> ...`. Pass its id as `--run <id>` to every other `go` verb. The
   run calls the user only as steps 2 and 3 say, each such message with `go wait`, its answer with `go resume`.
2. Phase one, up to the alignment: `roles.py start` each item and run it as step 2 does, until `next` reports the
   gate marked `alignment: true`; write its page (step 3). An item with no such gate goes straight to phase two. A
   question `team.md` step 4 sends at once, or a gate the profile keeps before the alignment, holds only its item,
   before `done` for that stage; an `auth` pause or a `limit` stop, once `done ... --fail --kind` recorded it as
   `team.md` says, holds only its item too. When every item has its page or holds, send one message: each page's
   path, its two sentences and its `covers`, then the held questions, gates, and stops, numbered per item. An item
   goes on as soon as it has its own answer; a change is handled as step 3 says, and that page waits again alone.
3. Phase two, to the delivery: run each item with its yes, or with no alignment gate, through every stage, passing a
   gate the profile's `stops` leave to the user only on their word, and its `watch` and `close` once the user passes
   the gate after `ship`. Call the user, with every item waiting at that moment in one message, only for a gate the
   profile keeps, a question `team.md` step 4 sends, exhausted rounds, a watch `team.md` takes to the user, a
   failing test or check, an `auth` pause or a `limit` stop, or step 4's delivery. Everything else goes on.
4. Run `max_parallel` items at once when `parallel` is true and `git.worktree.use` is not `never`, each in its own
   worktree; else one by one. Before each `build`, while fewer builds run than that cap, run `roles.py go overlap
   <item> --run <id> --cwd <repo>` (its `--dir`; `--request <path>` if not `stages/request.md`): on `build: true`
   start it, and on `parallel: false` start no other build until it ends; on `build: false` show its `line` as it is,
   go on with the other items, and ask again once a build is done or an item ends.
5. A stage failed with `--kind`, and an item `next` reports `stopped`, go by the table below; one that stops on
   another failure (rounds exhausted, a failing test or check) gets `go result <item> failed`; one that reaches the
   delivery, `go result <item> ok`. Read `go show` after each: a `stop` ends the run, saying why. When `stop` is
   set or no item can go on without the user, send the report: per item, where its change is (branch, pull
   request, or none), what it waits on, and the stages run. A run whose items are all finished or failed ends with
   `go close`; after a `stop`, ask whether to close it, and `go close` on the user's word.

   | Class | Here | The user |
   |---|---|---|
   | `schema` | The role runs again; at `stopped` (its second strike), `go result <item> failed`, not resumed | Told in the report |
   | `limit` | The stage runs again once `wait_until` is past; at `stopped` (the third), `go wait`, never `go result <item> failed` | Called at `stopped`; on their word `roles.py resume <item>` and `go resume` |
   | `auth` | `go wait`, never `go result <item> failed` | Called as steps 2 and 3 say; on their word `roles.py resume <item>` and `go resume` |
   | `base-moved` | Goes on unasked from the stage `next` names (`plan`, or `build`), never `go result <item> failed` | Asked again at the alignment gate, when the level has one |

## config

1. Ask `templates/profile-questions.md` (this mod's folder) in its order, one question per message, or in rounds
   when `conduct.questions` is `rounds`, each with its options and a free answer. A free answer to a closed
   question is taken as one of its options, or asked again. A profile stores only what differs from the map.
2. To change a profile, start from `roles.py profile show <name>` and ask only what the user wants changed; the
   profile written is the whole object, with its other keys kept.
3. `roles.py profile try <name>` with the profile on stdin. Not `ok`: say the errors and ask again the questions
   they touch. `ok`: show the profile as JSON and, per level, what its `levels` change from `roles.py list` without
   a profile; wait for a yes.
4. Write it with `scripts/config.py set mods.roles.settings.profiles.<name> '<json>'` (the skill's folder), then
   run `roles.py check`. It fails on this profile: put the old value back (`set` it, or `unset` a new profile)
   and say why; it fails only on others: keep this one and say which others to fix.

## Stop when

- The day: every item is `finished` or waits on the user or on something outside, each one's state said in a line.
- One item: as `team.md` says. `end`: the day file is written and the checks are deleted.
- `go`: the report is sent. `config`: the profile is written and `roles.py check` passes, the old value is back,
  or the user stopped.

## Pitfalls

- A second copy of `lead`, `routine`, or `team` kept here drifts: this file changes only when a row of the table does.
- The page is for the user to understand before saying yes, not a record: what happened is in `pipeline.json`.

Next: none.
