# todo

Lives at `<routine dir>/todo.md`. Sections in this order; file order inside a section is the user's priority order.

## Now
## Next
## Waiting
## Later

## Item lines

One line per item, fields as `key: value` separated by ` · `. Omit a field that has no value.

Tracker item (the tracker owns its name, description, priority, epic, due date, and estimate; store a field here
only when the tracker has no such field):
`- [ABC-123](url) · next: <action> · cx: M · pct: ~40`

Local item (no tracker; the id comes from the routine's local prefix, numbered up, never reused):
`- L-007 · name: <short name> · prio: P2 · epic: <epic> · desc: <one line> · next: <action> · cx: S · due: 2026-12-05 · pct: ~10`

Waiting items add `waiting: <who> since <YYYY-MM-DD>`. A local item later filed in a tracker swaps its id for the
tracker link and drops the fields the tracker now owns.

## Fields

| Column | Key | Value |
|---|---|---|
| ID | id | tracker id linked to its URL, else the local id |
| Priority | prio | the tracker's value as it names it; local items `P1` (highest) to `P4` |
| Epic | epic | the tracker's epic or parent; local items free text |
| Name | name | the tracker's title; local items a short name |
| Description | desc | first line of the tracker's description, cut to about 80 characters |
| Next action | next | one concrete step, always kept here, never in the tracker |
| Complexity | cx | the tracker's estimate when it has one (points, as is), else `S`, `M`, `L`, `XL` |
| Due | due | `YYYY-MM-DD`; append `(late)` when past |
| % | pct | measured (subtasks or checklist done out of total) as `40%`; estimated as `~40%` |
