# spec

Produces one spec document using templates/spec.md that records decisions for a fresh session.

## Steps

1. Gather material from the conversation, code, GLOSSARY.md, and ADRs.
   - Do not interview.
   - Synthesize from these sources.
2. If a decision is missing, list it under Open questions.
   - After drafting, ask the user once for all open questions together.
3. Before writing prose, sketch the test seams.
   - For each behaviour, write one observable statement with MUST or SHALL, never "should", and where it is tested.
   - Prefer existing seams and the highest seam that works.
   - For logic with state (money, permissions, a workflow, a parser), also write the invariants: facts that hold
     after every step, each one able to be false ("refunded never exceeds paid"), each with its seam.
   - Confirm the seams with the user before continuing.
4. If the work crosses services or front/back, plan a Contract section.
   - Fields, types, who produces and consumes, compatibility for old consumers.
   - Add a sequence diagram for each integration.
5. Write the spec using templates/spec.md as the skeleton. Put it at `<specs>/<slug>/spec.md`, with `<specs>` from the router's Where artifacts live.
6. Use these sections:
   - Problem
   - Decisions, each with a link to its source
   - Open questions
   - Risks, only when a concrete risk changes the contract, a test, or the rollout, each with its consequence and
     where to check it; otherwise drop the section
   - Contract, if any
   - Seams
   - Out of scope
   - Rollout: flags, migrations, env vars per environment, backfill, environment order and the gate to the next
7. Before finishing, remove or move any statement the user did not decide and the code does not show.
   - Move such statements to Open questions.
   - Remove them if they do not belong.
   - Give every relevant edge you found a destination: a recorded decision, an Open questions line, or an Out of
     scope line; never drop one silently.
8. Keep the spec disposable after delivery.
   - Route anything that must last to GLOSSARY.md or an ADR.

## Stop when

- The spec has all required sections.
- Every statement is user-decided or code-shown.
- Seams are confirmed, and durable facts are routed to GLOSSARY.md or an ADR.

## Pitfalls

- Do not mark the spec "ready" for an autonomous agent. Tickets are the unit of work.

Next: `tickets` in the same conversation.
