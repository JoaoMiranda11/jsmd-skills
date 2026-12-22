# todo

Keeps the user's personal priority list (`todo.md`) and each item's state (`events.jsonl`) on top of the team's
trackers. Run as `/jsmd todo [verb] [args]`.

## Setup

1. Read the settings with `scripts/config.py get routine`. If they are missing, run the Setup of `modes/routine.md`
   first.
2. Both files sit in the routine directory. `todo.md` follows `templates/todo.md`. `events.jsonl` is written only
   by `scripts/todo.py`.
   - Change `todo.md` through `todo.py move` and `todo.py next` (and `done`, which takes the item to the day
     file): each changes one item under a lock, so sessions
     that share the board keep each other's edits. Edit the file yourself only for what they do not cover: a new
     item, a removed one, a field other than `next`.
   - An item is its `- ` line plus its notes: the lines right under it, and indented lines after a blank one. A
     section runs to the next `#` or `##` heading; `###` groups stay inside it. Keep the four headings as
     `## Now`, `## Next`, `## Waiting`, `## Later`, with nothing after the name.
     Indent code under an item: a `# comment` at the start of a line ends the section, even inside a fence.
3. Take every age, working-day count, nudge step, and limit from `todo.py` output, and time worked from
   `scripts/metrics.py`. Never compute one yourself. `start` and `stop` only mark which item is active.
4. Map the user's words in any language to a verb by meaning, never by a fixed word list: "kicking off" →
   `start`, "en attente" → `wait`, "minha vez" → `back`, "erledigt" → `done`.

## The tracker rule

- The tracker owns status, assignee, and every field it has.
- `todo.md` owns order, personal items, origin (`from`), and the fields the tracker lacks.
- A tracker item in `todo.md` is its linked id plus the fields the tracker has no slot for (always `next` and
  `from`). Read its title, priority, epic, due date, and estimate live.
- Never change a tracker. When it disagrees with reality (PR merged, ticket still "In progress"), list the fix for
  the user to apply.

## Verbs

Each verb runs `todo.py <verb>`. When it prints `refused:`, relay the reason and do not retry. A `start` of an
item that is already active records nothing and says so in `note`: the item stays active since its `open_since`.
So does a `wait` on the same person or a `block` for the same reason, keeping since and nudges.

| Verb | Runs | Then |
|---|---|---|
| `start <item>` | `todo.py start` | `todo.py move <item> now` if it is elsewhere; check limits |
| `stop [item]` | `todo.py stop`, every active item without an item | Nothing else: time comes from `metrics` |
| `wait <item> <who>` | `todo.py wait --by` | Nothing else: it moves the item to Waiting. Relay a `board` with `moved: false` and its `why`; the event is recorded either way, so never run it again |
| `back <item>` | `todo.py back` | It returns the item to the end of the section the wait took it from (not to its old place: use `move` for that); check limits when that is Now. On `moved: false`, ask Now or Next, then `todo.py move` |
| `move <item> <section>` | `todo.py move`, with `--top`, `--before <id>`, or `--after <id>` for a place | Check limits when the section is Now |
| `next <item> <text>` | `todo.py next` | Nothing else |
| `block <item> <why>` | `todo.py block --note` | Leave it in place, marked blocked in the table |
| `unblock <item>` | `todo.py unblock` | Nothing else |
| `nudge <item>` | `todo.py nudge`, only after the user says the nudge went out | Nothing else |
| `done <item>` | `todo.py done` | Nothing else: it moves the item, with its notes, to the Done section of the day file of the day it was done. Relay a `board` with `moved: false` and its `why`. For a tracker item, remind the user to close it there |

## Show (no verb)

1. Run `todo.py status` and `todo.py limits --p1 <tracker ids whose live priority is P1>`.
2. Show Now, Next, Waiting, Later, each as a table with every item.
   - Columns: `routine.todo.columns` from the settings, else ID, Priority, Epic, Name, Description, Next action,
     Complexity, Due, %. Fill them as the Fields table in `templates/todo.md` says; an empty cell is `—`.
   - The ID links to the tracker. A `~` before the % marks an estimate.
   - Waiting rows add who and the working days waited. Blocked rows add the note.
3. Below the tables, list each line of `over` from `limits`, and each waiting item whose `propose` is not `none`.

## add <text or id>

When another mode sends you here with some of these values, use them and ask only for what is missing.

1. Ask which section.
2. Ask `from` in one line, offering `team`, `personal`, `other-team`. With no answer, write `to-confirm`.
3. With a tracker id, store only the fields the tracker lacks.
4. Without one, give the item the local id the `next id:` marker on the first line of `todo.md` holds, and raise
   the marker in the same write. No marker: write it as the first line of `todo.md`, one past the highest id with
   `routine.todo.local_prefix` (default `L`) in `todo.md` and the day files' `## Done`. Then ask for the name,
   `next`, and, in one line, the optional fields.
5. Once the line is written, run `todo.py add <id>`: it dates the item for `review`.
6. Run `todo.py limits`. When anything is over, ask which item moves out. Move nothing yourself.

## review

1. Run `todo.py status`.
2. For each waiting item whose `propose` is not `none`, offer that step:
   - `nudge` and `nudge-again`: a short message for the person it waits on, through `comms`.
   - `escalate`: ask the user who to escalate to.
3. Run `todo.py later`. Flag each `stale` row (drop?), list the `no date` rows as such, and flag items whose
   `from` is `to-confirm` (ask the user). `move` records no event, so an item moved into Later is dated by its last
   event from before the move: check when it moved before proposing to drop a flagged item.
4. Change nothing without the user's yes.

## Stop when

The verb's event is written and `todo.md` matches it, or the user has seen the tables and the flags.

## Pitfalls

- An item missing from `events.jsonl` is idle, not an error: `status <item>` prints it as idle with
  `recorded: false`, and `stop` on an item with no open period records nothing and says so.
- `todo.py` refuses a board it cannot read as UTF-8, one that is read-only or has a hard link, and a lock held
  for more than a few seconds. Relay the reason; never fall back to editing the file yourself.
- A `done` that could not move the line says why under `board`. Once the cause is fixed, run `done` again: on a
  done item still in `todo.md` it moves the line, to the day it was done, and records nothing. Never move it by
  hand.
- The lock binds only `todo.py`. Edit `todo.md` by hand only for what the verbs do not cover, and not while a
  verb runs: a hand edit made in the instant before its rename is lost.
- The script records what happened; it does not send anything. Record `nudge` only after the message went out.
- A wrong event is fixed by a new event, such as `back` after a mistaken `wait`. Never edit `events.jsonl`.

Next: usually none. To plan the day from this list, `routine start`.
