# metrics

Shows where time and tokens went, measured from the session transcripts rather than from anything marked by
hand: the user's clock, time and tokens per item, sessions with no item, and rework. Run as
`/jsmd metrics [day [YYYY-MM-DD] | range FROM TO | item ID]`.

## Steps

1. Run `scripts/metrics.py` with the command the user asked for; with none, `day` for today.
   - Take every number from its output. Never add, convert, or estimate one yourself.
   - On `refused:`, relay the reason.
   - For today, say the clock stops at the last message written so far; this session counts too.
2. Show, for `day` and `range`:
   - The clock in hours and minutes, and for `range` one line per day. When `agent_minutes` is above the clock,
     show both and say sessions ran in parallel.
   - The groups: each item origin (`team`, `personal`, `other-team`, `to-confirm`, `unknown`) or project, with
     minutes. When `overlap_minutes` is above zero, say that parallel sessions count in each group they touch,
     so the groups add up to more than the clock.
   - Items as a table: item, minutes (agent time), sessions, output tokens, and `usd` when present.
   - Unassigned sessions by project, then rework.
3. Show, for `item`: one row per session (start, minutes, branch, tokens), the totals, and rework.
4. Point out at most three things the numbers show, each tied to a row:
   - An item whose agent time is far above its clock share: parallel sessions on it.
   - Much unassigned time: suggest naming branches or first messages with the item id.
   - Rework on an item: link the sessions after `done`.
5. When `usd_note` appears, say which cost is partial and that prices go in `metrics.prices`. Never fill in a
   price from memory.

## Stop when

The tables are shown with the script's numbers, and each pointed-out thing names its row.

## Pitfalls

- Time here is time something ran in a session: reading a document, a meeting, or thinking away from the
  terminal is not in it. Say so when the user compares it with a working day.
- A session with no item id in its branch or first message lands under its project, not under an item, even when
  the work was for one. Do not move it by guessing.
- Transcripts from other harnesses are not read. A day worked mostly elsewhere shows little here.

Next: usually none. To plan from it, `routine start`.
