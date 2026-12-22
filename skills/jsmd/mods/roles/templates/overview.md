# Overview: what waits in orchestrate runs

Used by `modes/overview.md` step 7 while the roles mod is on. Every command here is read-only.

- Run `mods/roles/scripts/roles.py go show`. In each run, each ask whose `answer` is null is one entry: its `item`
  (the run id when null), question, box `<run id> · <box>`, its `text`.
- Then, for each item of the run whose `results` entry is absent or `ok`, `parked` ones included, run `roles.py
  status <item> --read-only`; when it answers `started: false` and the taskdocs mod is on (`config.py modes` prints
  its row), run `taskdocs.py where <item> --read-only` and, when its `dir` is not null, ask again with `--dir <that
  dir>`.
- When `next.action` is `gate` and its `who` is `user`, or its `after` is `refine` and, in the folder of its `file`,
  the highest-`<n>` `stages/<n>-refine-refine.json` has a `readiness` other than `ready`, `stages/notes.md` holds
  back for refine something `stages/decisions.md` does not settle, or `plan` and `build` are done and
  `stages/decisions.md` holds no answer to reopening `plan`, one entry: the item, `gate after <after>` (plus
  `(alignment)` when `alignment` is true), box `<run id>`; when it is `stopped` with `class` `auth` or `limit`, one
  entry: the item, `<class> pause at <stage>`, box `<run id>`.
- Each item in the run's `parked` is one entry: the item, `parked: <its reason>`, box `<run id> · review`. An item
  with an open ask in that run gets the gate, pause, or park on that ask's line, and a parked item its gate or pause
  on the park's line, never a second line of its own.
- A run's `waiting` is not an entry.
