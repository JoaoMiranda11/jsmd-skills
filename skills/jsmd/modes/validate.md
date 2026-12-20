# validate

Produces the requester's verdict on each acceptance criterion of a delivered item, asked for through `comms` and
recorded in `todo`, so the item closes on their word rather than on the merge. Run as `/jsmd validate <id or link>`.

## Steps

1. Find the requester and the criteria.
   - Read the item through the source in `scripts/config.py get routine.sources` that matches its id. Without
     one, ask the user to paste it.
   - Requester: the tracker's reporter, or the request the item links to, cited with its link (shared rule 10).
     Without either, ask the user; never pick someone from the team.
   - Criteria: the ticket's or spec's acceptance list (`Done when`, acceptance criteria), each kept word for word.
     Without a list, write the criteria the delivery meets as a proposal, and get the user's yes before any of it
     reaches the requester.
2. Pick where it is checked.
   - The environment the ticket or spec names for acceptance, such as staging before the merge.
   - Otherwise production, after `watch` closed or showed no red round. When an open watch has a red round, stop:
     validation waits for the watch.
3. Build one row per criterion:
   - How the requester checks it: a screen, steps, or data, with synthetic data only (shared rule 8).
   - Where: environment, build or version, and flag state.
   - The evidence already in hand, with its link: the PR's Evidence, a watch round, a test.
   - A criterion the requester cannot check in that environment goes to the user before anything is drafted:
     the user picks another environment for it, or leaves it out of the request with the reason written in the
     table. Never drop it silently.
4. Draft the request through `comms`, with the requester's audience.
   - The item, where to check, the table, and one ask: accept or reject each criterion, and say what they saw
     when they reject.
   - Ask for an answer by a date only when the user gives the date (shared rule 10).
   - `comms` delivers a draft; sending stays with the user.
5. Once the user says it went out, run the `todo` mode's `wait <id> <requester>` verb and set the item's `next` to
   `validation: waiting on <requester>`. Nudges follow `todo.py status`, as in the `todo` mode.
6. Read the answer where it was asked. Record each criterion as accepted, rejected (with what they saw), or
   unanswered.
   - An answer that names no criterion ("looks good") accepts only the criteria it can be read against. Ask once
     about the rest.
7. Close or loop.
   - Every criterion accepted after the merge: run the `todo` mode's `done <id>` verb, link the answer, and show
     the plan to move the tracker item to done. Apply it only on the user's yes (shared rule 7).
   - Every criterion accepted before the merge: run the `todo` mode's `back <id>` verb so nudges stop, link the
     answer, and set `next` to `accepted; merge, then watch`; do not run `done`. `watch close` runs it, without
     asking the requester again.
   - A rejection the code causes is a bug: draft a ticket after a duplicate search (shared rule 11), then
     `implement`. Validate again afterwards, asking only about the rejected criteria.
   - A rejection that asks for something no criterion said is new scope: note it and propose `grill` or `spec`
     for it. The item may still close on the criteria it met, if the user agrees.
   - When the answer puts the ball back with the user, run the `todo` mode's `back <id>` verb.

## Stop when

- The request is drafted, and once sent the item waits on the requester; or
- every criterion has the requester's verdict, and the item is done with the answer linked (when accepted before
  the merge: the answer is linked and `next` is `accepted; merge, then watch`), or each rejection has a ticket or
  a proposed `grill`/`spec`.

## Pitfalls

- Merged, deployed, or green in `watch` is not accepted. Only the requester's answer is.
- Silence is not acceptance: an unanswered request follows the nudge steps and never closes by timeout.
- When the requester wants to check with real customer data or real money, point to a safe way or ask the user;
  write no such steps yourself.
- A second round asks only about the rejected criteria. Asking about all of them again reads as starting over.

Next: when every criterion was accepted before the merge, the merge, then `watch` once it is deployed. A rejection
follows step 7. When the acceptance ran after the merge, `retro` if the item was hard; otherwise none.
