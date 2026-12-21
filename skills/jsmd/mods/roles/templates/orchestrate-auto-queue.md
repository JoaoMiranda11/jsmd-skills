# `orchestrate auto` queue

Step 3 of `templates/orchestrate-auto.md` (this folder) reads the queue by these rules. A bare step number is
one of that file's.

- Repository `TODO.md` (`scripts/config.py backlog`): an item passing `## Ready` of `templates/backlog.md` (the
  skill's folder), leaving out one whose `blocked` names an item not finished and one with `taken` set; its
  `done when` is its ticket's criteria or its `accept`.
- Routine `todo.md`: a tracker item is ready when its source's `show` gives criteria and the line has `next`; a
  local item when it has `desc` and `next`, its `done when` written from them for the day table, so the yes
  confirms it. Leave out an item `scripts/todo.py status` reports `blocked` or `waiting`, and any line under
  `## Waiting`.
- Ids: a repository `TODO.md` item runs under the id `roles.py run-id <its id> --repo <repository root>` prints,
  in every `roles.py` call and box, so two checkouts never share a state; the day table shows both, and `taken:`
  and its own files keep its id. A routine `todo.md` item keeps its id. A routine item whose link, ticket, or
  tracker key names a repository item, or the same tracker key as another, is that item: take it once, from the
  repository file.
- State read: `roles.py status <id> --read-only`; when it answers `started: false` and the taskdocs mod is on,
  `taskdocs.py where <id> --read-only` and, when its `dir` is not null, the same status with `--dir <that dir>`.
- In both: leave out an item in another open run `go show` lists, an item whose state read is `finished`, and each id
  already in this run's `items`; take each id once across the two files; say each one left out in one line. An item
  failing its test goes to the refine box with what it lacks, and is not run.
- Read the queue again each time an item ends or parks. A new ready item after the yes goes to the plan box,
  batched, with its row and `go ask <item> --box plan` (the item need not be in the run yet), unless the run
  already asked about it: open, ask nothing more; answered no, leave it out for this run. On its own yes
  `go add <item> --run <id>`, then as step 2 (`start` only with no state,
  `done when`, `taken`, `stages/covers.json`); never under the morning yes.
