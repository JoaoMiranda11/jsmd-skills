# wayfind

Produces a map of decisions for an effort too big for one session; never production code.

## Steps

1. Run an opening grill against the proposed effort to find fog.
   - If no fog emerges, stop and skip the map: route to `spec`.
2. Choose a slug and map location. Default to `<specs>/<slug>/map.md` (the router's Where artifacts live) or a tracker
   issue.
3. Create the map with four sections:
   - `Destination`: one epic-sized outcome.
   - `Decided`: one line plus link per decision.
   - `Fog`: things not yet specified.
   - `Out of scope`.
4. Treat the map as an index. Each decision lives in its own decision ticket; the map links to it.
5. For each item in Fog, apply the test: "Can I phrase the question precisely now?"
   - Yes: draft a decision ticket.
   - No: leave it in Fog.
   Show the map and the drafted tickets, one line each, and create them only on the user's yes.
6. Use these ticket types:
   - `grill`: default; human in the loop.
   - `prototype`: human picks between variants; the agent never picks and closes it.
   - `research`: agent alone; answer with the `cite` rules.
   - `task`: manual action that unblocks a decision.
7. Work one ticket at a time.
   - Claim the ticket before working.
   - Record the decision in the ticket.
   - Link the closed ticket from the map.
8. As Fog clears, move resolved items from Fog into decision tickets.
9. Before resuming any parallel or later session, re-read the map first. Do not repeat answered questions.

## Stop when

- Fog is empty.
- Every decision ticket is closed.

## Pitfalls

- Writing production code inside the map. A `task` ticket is a manual unblock, not a build ticket.
- Maps over about 15 open tickets become waterfall. Cut the destination before continuing.
- Parallel sessions repeat answered questions. Re-read the map first.

Next: `spec` from the map.
