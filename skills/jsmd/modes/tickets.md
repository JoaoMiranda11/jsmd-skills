# tickets

Produces numbered tickets using templates/ticket.md with blocking edges, only after the user approves the list.

## Steps

1. Read the spec or agreed plan. Map every requirement and decision to at least one ticket; list any left uncovered.
2. Identify vertical slices:
   - Each ticket crosses every layer it needs.
   - Each ticket can be demonstrated alone.
3. Test each proposed ticket with: "What can I demonstrate when this is done?"
   - An empty answer means a horizontal slice.
   - Reslice into vertical slices.
4. Draft numbered tickets using templates/ticket.md.
5. Write acceptance criteria as reproducible observations:
   - Starting state, actor, action, visible result.
   - Include an invalid input or boundary when it changes the verdict.
6. Verify each criterion against the current base commit:
   - Each criterion must fail there.
   - If it already passes, remove or replace it.
   - Fill `Check:` with one shell command in the form of the `check` rule in `modes/go-on.md` `start` step 2.
7. Add blocking edges:
   - Use `Blocked by` lists for tickets that must merge first.
   - When merging is not enough, write what must be live: `<NN> deployed to <environment>, checked by <command>`.
     A resource an earlier deploy phase applies that needs one a later phase creates stalls the deploy: ship the
     later one first, as its own ticket and blocker.
   - Add an edge when two tickets touch the same shared file, such as a registry, catalogue, migration numbering, or generated code, even without a logical dependency.
8. Order the list:
   - Pre-factoring first.
   - Wide refactors as expand, migrate in batches, contract.
9. Show the numbered list with titles and edges.
   - Ask the user to approve or change it before writing anything.
   - If the list is long for the size of the change, say so and propose merging tickets.
10. After approval, write the tickets to the tracker or to the project's default ticket location.
    - Use the tracker's native blocking links when available.
    - Otherwise use the `Blocked by` line in each file.
    - When `scripts/config.py backlog` shows the TODO file as `ours`, add one line per ticket file there, as
      `refine` in `modes/backlog.md` says.
11. Treat a ticket as ready only when every blocker is merged, every edge that names a deploy has its check
    passing, and its criteria are written.
    - List order does not decide what can start.

## Stop when

- The user approved the numbered list.
- Ticket files or tracker issues are written with acceptance criteria and blocking edges.

Next: `implement`.
