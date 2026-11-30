# implement

Produces commits that satisfy a ticket's criteria; it does not reopen the plan.

## Steps

1. Restate in three lines what will be built and which seams test it.
   - If the input plan lives only in the conversation, say so.
   - Use the `brief` already in the conversation; without one, offer `/joao brief <id>` in one line.
2. Before committing in any variant, confirm the branch.
   - Never commit on the default branch without asking.
   - Create a branch if the user's rules require it.
3. For a single ticket:
   - Claim the ticket: assign it or mark it in progress in the tracker, or set `Status: in progress` in its file.
   - Test-first at the agreed seams: write one failing test, make it pass, then move to the next.
   - Run typecheck and lint.
   - Run the full relevant suite once at the end.
   - Run `review` on the diff.
   - Commit after review.
4. For `implement graph`:
   - Compute the frontier from the blocking edges: tickets whose blockers are all merged.
   - Run one worker per frontier ticket in its own git worktree.
   - Pass pointers to the worker: spec path, ticket path, notes. Do not paste summaries.
   - Each worker merges the integration branch tip before reporting so the merge fast-forwards.
   - Recompute the frontier after each merge.
   - Review once, at the end, on the integration branch. Do not review mid-run; it flags unbuilt tickets as failures and loops.
5. Use a commit message with a conventional summary.
   - Add decision trailers when useful: `Constraint:`, `Rejected:`, `Not-tested:`.
6. A worker reports done with the test command and its output.
   - Never report done with a marker string.
7. If a test is skipped inside a worktree, treat it as not run.
   - Examples: missing gitignored file, missing env var.

## Stop when

- Every criterion is shown passing.
- Do not close the ticket or tick criteria unless the user asks.

## Pitfalls

- Tests that pass from cache: force a rerun.
- A test server from another branch on the same port can give a false green: stop it or use another port.
- Generated code edited by hand: edit the source and regenerate.
- Env vars that make a test hit a real external service: override or disconnect them.

Next: `review`, then `pr`.
