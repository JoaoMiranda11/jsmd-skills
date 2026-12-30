# metrics

Shows where time and tokens went, measured from the session transcripts rather than from anything marked by
hand: the user's clock, time and tokens per item, subagent, and role, sessions with no item, and rework. Run as
`/jsmd metrics [day [YYYY-MM-DD] | range FROM TO | item ID | session ID] [--group role] [--from DT --to DT]`.

## Steps

1. Run `scripts/metrics.py` with the command the user asked for; with none, `day` for today.
   - Take every number from its output. Never add, convert, or estimate one yourself: no total row it does not print.
   - On `refused:`, relay the reason.
   - For today, say the clock stops at the last message written so far; this session counts too.
   - Add `--group role` when the user asks what each role (lead, implementer, reviewer) cost, and `--from` and
     `--to` (ISO 8601) to measure one run inside a longer session.
   - For a multi-item `go-on` run, take `from` and `to` from `go_on.py status`, then use
     `range <local date of from> <local date of to> --group role --from <from> --to <to>`, never `item`: its
     workers are subagents of the lead's session, which has no item, so `item <id>` does not find them. Compare
     the printed `window` with `from` and `to` as instants, to the minute (the window has no seconds and may be in
     another zone), and say so only when it starts later or ends earlier than the run by a minute or more.
2. Show, for `day` and `range`:
   - The clock as `clock` prints it (h:mm), and for `range` one line per day from `days_clock`. When
     `agent_minutes` is above the clock, show `agent` beside it; say sessions ran in parallel only when
     `parallel_minutes` is above zero, since rounding alone can put the agent time above the clock.
   - The groups: each item origin (`team`, `personal`, `other-team`, `to-confirm`, `unknown`) or project, with its
     time from `groups_clock`. When `overlap_minutes` is above zero, say that parallel sessions count in each group
     they touch, so the groups can add up to more than the clock.
   - Items as a table: item, minutes (agent time), sessions, output tokens, and `usd` when present.
   - Unassigned sessions by project, then rework.
   - With `by_role`: role, agents, output tokens, and `output_pct`.
3. Show, for `item`: one row per session (start, minutes, branch, tokens), one row per `by_agent` entry (role,
   description, output tokens, `wall_minutes`), the totals, and rework.
4. Show, for `session` (one session step by step; the id is its transcript's file name):
   - `by_step`: mode, kind, replies, seconds, `seconds_pct`, output tokens, `output_pct`; then `by_phase` the same way.
     Show `timeline` only when the user asks for the order. Say that `output_pct` here is a share of the main
     transcript's output, without the subagents'.
   - `skill_loads`, and `skill_files` with reads, rereads, and `in_shell`, which counts commands that name the file,
     not reads. When a `modes/` file has `in_shell` for `lead`, say that `mode` may be wrong: only Read sets it.
   - `agents`: role, type, model, output tokens, seconds. Their seconds overlap the steps'. When `agent_calls.made`
     is not the number of rows, say so.
   - Say what a step is: the tools a reply called, under the last mode file opened. Never rename a row to
     "classifying", "reviewing", or "reporting": a transcript does not mark those, and `text` holds all three.
5. Point out at most three things the numbers show, each tied to a row:
   - An item with `parallel_minutes` above zero: sessions ran on it at the same time.
   - Much unassigned time: suggest naming branches or first messages with the item id.
   - Rework on an item: link the sessions after `done`.
6. When `usd_note` appears, say which cost is partial and that prices go in `metrics.prices`. Never fill in a
   price from memory. When `skipped_lines` appears, say that this many transcript lines could not be read and are in
   no number.

## Stop when

The tables are shown with the script's numbers, and each pointed-out thing names its row.

## Pitfalls

- Time here is time something ran in a session: reading a document, a meeting, or thinking away from the
  terminal is not in it. Say so when the user compares it with a working day.
- A session with no item id in its branch or first message lands under its project, not under an item, even when
  the work was for one. Do not move it by guessing.
- Transcripts from other harnesses are not read. A day worked mostly elsewhere shows little here.
- A role comes from a subagent description named `<role>: <item>`; any other description, or a harness that
  writes none, shows as `other`. `wall_minutes` runs from first to last reply, idle time included.

Next: usually none. To plan from it, `routine start`.
