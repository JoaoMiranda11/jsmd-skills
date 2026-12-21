# overview

Shows the user's board (`todo.md`) as one table, with the items that need the user first, then what waits on the user in
open `go-on` and `roles` runs. Read-only.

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
7. Below that, list what waits on the user in open runs, under a heading of its own; with no entry, no heading and
   nothing else. One line per entry: the item, what it is, the box, and the text when there is one.
   - `go-on`, always: `scripts/go_on.py list`, then `go_on.py status <run>` for each run with no `error` whose
     `stop` is neither `finished` nor `final`. Each of its `asks` is one entry: the `item`, its `kind` (question or
     confirmation), the run name as the box, the `text`. An ask whose `item` is null belongs to the run: the item
     cell is the run name. Never list `answered`.
   - When the roles mod is on (`SKILL.md`, after the main chain): `mods/roles/scripts/roles.py go show`. In each run,
     each ask whose `answer` is null is one entry: its `item` (the run id when null), question, box `<run id> · <box>`,
     its `text`. Then, for each item of the run whose `results` entry is absent or `ok`, `parked` ones included, run
     `roles.py status <item> --read-only`; when it answers `started: false` and the taskdocs mod is on
     (`config.py modes` prints its row), run `taskdocs.py where <item> --read-only` and, when its `dir` is not null, ask
     again with `--dir <that dir>`. When `next.action` is `gate` and its `who` is `user`, or its `after` is `refine`
     and, in the folder of its `file`, the highest-`<n>` `stages/<n>-refine-refine.json` has a `readiness` other
     than `ready`, `stages/notes.md` holds back for refine something `stages/decisions.md` does not settle, or
     `plan` and `build` are done and `stages/decisions.md` holds no answer to reopening `plan`, one entry: the item,
     `gate after <after>` (plus `(alignment)` when `alignment` is true), box `<run id>`; when it is `stopped` with
     `class` `auth` or `limit`, one entry: the item, `<class> pause at <stage>`, box `<run id>`. Each item in the
     run's `parked` is one entry: the item, `parked: <its reason>`, box `<run id> · review`. An item with an open ask
     in that run gets the gate, pause, or park on that ask's line, and a parked item its gate or pause on the park's
     line, never a second line of its own. A run's `waiting` is not an
     entry.
   - A command that exits non-zero, or a `list` entry with `error`, is one line, `<command>: <first line of its
     error>`; the table stays as it is.

## Stop when

The user has seen the table and the count line, and the list of what waits on them, when it has entries.

## Pitfalls

- A `why` such as `nudge` or `blocked` is a reason, not an instruction: do not send or record anything here.
- `still-open` means the item is active since an earlier day: the fix is a `todo stop`, offered by `routine start`.
- Never change `todo.md` or `events.jsonl` here. Changes go through the `todo` verbs.
- Never answer, pass, resume, or close a question or gate here: that is `orchestrate`'s, `go-on`'s, and
  `roles.py gate`'s or `resume`'s. Run `roles.py status` here only with `--read-only`.

Next: none.
