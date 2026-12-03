# overview

Shows the user's board (`todo.md`) as one table, with the items that need the user first. Read-only.

## Steps

1. Read the settings with `scripts/config.py get routine`. If they are missing, run the Setup of `modes/routine.md`
   first. `routine.overview` holds the columns, sections, mark, and `due_soon`; each one missing takes its default.
2. Read `todo.md` in the routine directory for its tracker ids, then each tracker item's live fields: due date,
   plus title and any other column the settings ask for that the tracker owns (`## The tracker rule` in
   `modes/todo.md`). Local items take their fields from `todo.md`.
3. Run `scripts/todo.py overview --due <id>=<YYYY-MM-DD> ...`, one `--due` per tracker item that has a due date.
   - Keep its row order; never sort, filter, or judge `action` yourself.
   - When it prints `refused:`, relay the reason and stop.
4. Show one table, one row per `rows` entry.
   - Columns: `routine.overview.columns`, else ID, State, Next step, Due, Action. Headers in the reply language.
   - ID: the id, linked to `url` when the row has one. When `name` is not a column, follow it with the name cut
     to about 30 characters (the tracker's title, or the `name` field for a local item).
   - State: `active`, `idle`, `waiting <by> · <workdays> working days`, or `blocked: <note>`, in the reply
     language.
   - Next step: the row's `next`.
   - Due: the date in the user's format, then `(late)` when `late`, else `(<due_workdays> days)` when it is 5 or
     less; `—` without a due date.
   - Action: `routine.overview.action_mark` (default `✓`) when `action` is true, else `—`.
   - Section: the row's `section` (now, next, waiting, later), in the reply language.
   - Other columns as the Fields table in `templates/todo.md` says. An empty cell is `—`.
5. Below the table, one line from `count`: how many need the user out of how many, and how many are late.
6. When the output has `done_but_listed`, name those items in one line: they are done but still in `todo.md`.

## Stop when

The user has seen the table and the count line.

## Pitfalls

- A `why` such as `nudge` or `blocked` is a reason, not an instruction: do not send or record anything here.
- `still-open` means the item is active since an earlier day: the fix is a `todo stop`, offered by `routine start`.
- Never change `todo.md` or `events.jsonl` here. Changes go through the `todo` verbs.

Next: none.
