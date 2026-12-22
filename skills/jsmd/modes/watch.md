# watch

Watches a change after it goes live: a plan fixed before the first round, rounds that read every source and get
their colours from `scripts/watch.py`, and a close that checks the plan's end condition. Never rolls back. Run as
`/jsmd watch start|round|status|close <slug>`.

## start

1. Build the plan with the user, in the shape `watch.py --help` prints:
   - `change`: the PR, release, or flag going live.
   - `sources`: each with how to read it and the one number to watch. Read the sources the user names, or the
     `routine.sources` and extension rules that fit.
   - `thresholds`: numbers for green and red per source, decided now. A source with no threshold can only be
     `unknown`; say so and ask whether that is acceptable.
   - `baseline`: read each source once now, before or right after the change, and record the values.
   - `rounds`: offsets such as `+15m`, `+1h`, `+4h`, `+1d`.
   - `rollback`: who decides and how, as text. Not something this mode runs.
   - `rollback_to`: the `comms` audience and the place that reach that person, asked now, so a red round can draft at
     once; leave the key out when the user decides. Run `comms.py circle <place>`; when it prints null, ask the user
     for the circle and offer the rule, as `modes/comms.md` `<audience>` step 2 does. Keep the answer as `circle` when
     they do not save the rule.
   - `done_when`: `all-green`, `no-red`, or `last-green`.
2. Show the plan and wait for the user's yes. That yes covers every planned round and its scheduling.
3. Write the plan to a file in the system temp dir and run `watch.py start <slug> --plan <file>`. On `refused:`,
   fix what it names and run it again.
4. Schedule the first round (see Scheduling).

## round

1. Read every source in the plan in parallel: one subagent per source when the harness can start them.
   - Each returns `{"source": ..., "value": <number or null>, "read_at": ..., "evidence": "<query link or
     command>"}` and nothing else (shared rule 12).
   - A source that fails returns `value: null`, with the reason in `evidence`.
2. Run `watch.py round <slug>` once, with one `--value <name>=<number>` per number read, the flag repeated in that
   one call. Leave out the nulls: they become `unknown`. One call is one round: never one call per number.
3. Show one line per source: colour, value, change from baseline, evidence. Then the overall colour and the
   recommendation:
   - green: carry on to the next planned round.
   - yellow: name the source that is not green; offer a re-read in 15 minutes.
   - red: read `modes/comms.md` and draft through it, for the audience and place in `rollback_to` (its `circle`, if
     any, as `--dest-circle`), a message asking whoever `rollback` names to decide on the rollback; show the draft in
     this reply. The decision is theirs. With no `rollback_to`: when the user is who decides, ask the user for the
     decision here, with no draft; else show what the message would say and ask for the audience and the place, and
     run `comms` once they answer.
4. On the last planned round, when the plan has a chat source, search it for mentions of the change and list
   them with links.
5. Schedule the next round.

## Scheduling

- Run `watch.py next <slug>`. `now` means overdue: run the round at once. `null` means no round is left: suggest
  `close`.
- With a one-shot scheduler in the harness, schedule `/jsmd watch round <slug>` at that time. One round at a time,
  never a repeating job.
- Without one, tell the user the time of the next round and stop.

## status

Run `watch.py status <slug>` (or `watch.py list` without a slug) and show the rounds as a table: time, overall,
one colour per source.

## close

1. Run `watch.py status <slug>`. When rounds are still planned, ask before closing early.
2. Run `watch.py close <slug>` and show `met`, the reason, and the colours in order.
3. Cancel any round still scheduled for this slug.
4. When the item's `next` records an acceptance before the merge (`accepted; merge, then watch`), run the `todo`
   mode's `done <id>` verb with the answer linked, and show the plan to move the tracker item to done. Apply it
   only on the user's yes (shared rule 7).

## Stop when

- `start`: the plan is written and the first round is scheduled or its time given.
- `round`: the round is recorded, the recommendation shown, and the next round scheduled or none is left.
- `close`: the watch is closed and nothing is left scheduled.

## Pitfalls

- A red round does not end the watch, and a green one does not end it early: the plan does.
- Never mark a source green from a screenshot, a feeling, or "no complaints". No number, no colour.
- A number read over a different window than the baseline's (5 minutes against 1 hour) is not comparable. Read
  both the same way, and keep the window in `how`.
- A claim that the change made something faster or slower goes through `templates/number-check.md`. Without five
  alternated pairs it is `inconclusive`: name the evidence missing. A matching window does not replace alternation.
- Rollback, flag changes, and deploys stay with the person the plan names, even when a tool could do them.

Next: `validate` when the item has a requester who has not accepted it yet; `retro` if the rollout
went badly, or if the item was accepted before the merge and was hard.
