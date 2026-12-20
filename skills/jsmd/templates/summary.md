# Round summary

## Format
One block per objective. A line goes only under the objective it serves.

```markdown
## Objective
<one line: the objective, in the user's words>
Original: <path | URL | unavailable>

## Facts
- <what holds and what ran: command and result, path, PR, ticket> · <status>

## Decisions
- <what was chosen, as a pointer> · <status>

## Open
- <the open choice or the next action> · <status>
- Tried and failed: <approach, why> | none
```

`Original:` points to the round's text and never copies it. `Tried and failed` is always the last bullet of Open.
`compact` adds `- Cut: <N> older Facts lines` just before it when it had to cut. Those two bullets and `Original:`
carry no status.

## Statuses
Every other bullet ends ` · <status>`, one of: `merged #N`, `open PR #N`, `in flight <branch>`,
`verified uncommitted`, `reverted #N`, `planned`. Use `n/a` only for a line that describes no execution. Any other
status, or none, is a defect.

A store's own status (memory's `status: active | revoked`) is a different field and is never written here.

## What memory stores
Only for a line `memory` stores as a note; `compact` keeps its short-lived lines (where the work stopped, the next
action, the `Cut:` count).
- It holds for months, changes what an agent does, and points to something that ran (command and result, path, PR,
  ticket).
- No shas, versions or counts as line content; point by PR, branch or path. The rule covers summary lines only: a
  store's metadata (memory's `depends_on` with `path@sha`) is untouched.

## Example
Two differently worded inputs for one objective.

> Our goal is that the export stops timing out. I raised the timeout to 60 in `app/export.py`,
> `pytest tests/test_export.py` passed, and PR 12 is open. We agreed to keep the paged export. Still to do: decide
> the page size. Chunking the query alone did not help.

> Goal: export stops timing out. Branch `fix-export` has the 60 s timeout in `app/export.py`; the export tests pass
> (`pytest tests/test_export.py`). PR 12 is open. Paged export stays. Page size is undecided. Chunking the query
> alone did not help.

Each gives its own summary, with the same shape and the same statuses in the same order:

```markdown
## Objective
The export stops timing out
Original: unavailable

## Facts
- Timeout is 60 in `app/export.py`; `pytest tests/test_export.py` passed · open PR #12

## Decisions
- Keep the paged export · n/a

## Open
- Decide the page size · planned
- Tried and failed: chunking the query alone, it did not help
```

```markdown
## Objective
Export stops timing out
Original: unavailable

## Facts
- Branch `fix-export` sets the 60 s timeout in `app/export.py`; the export tests passed · open PR #12

## Decisions
- Paged export stays · n/a

## Open
- Page size is undecided · planned
- Tried and failed: chunking the query alone, it did not help
```
