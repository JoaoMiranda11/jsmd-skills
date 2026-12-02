# grill

Produces a plan with no open questions; in `grill docs`, also writes settled terms to GLOSSARY.md and qualifying decisions as ADRs.

## Steps

1. Detect the variant:
   - Plain `grill`: stays in conversation, writes no files, and may cover any topic, even non-software.
   - `grill docs`: inside a repo, writes files as it goes.
2. Start a decision tree with the user's topic at the root.
3. Before asking, check code, docs, and GLOSSARY.md for an existing answer.
   - If found, state the answer and move on.
   - Facts are yours to find; decisions are the user's.
4. Ask exactly one frontier question per message, or the whole frontier when the `questions` conduct setting is
   `rounds`.
   - A frontier question is one whose prerequisites are already answered. Never ask one that depends on an answer
     not yet given.
   - Give the recommended answer and one reason so the user can say yes.
   - In rounds, number the questions. A bare yes accepts every recommendation; an answer by number settles only
     that question, and the rest stay open. The answers make the next round's frontier.
5. Record each answer as decided, deferred, or open risk.
   - A reply that skips open questions without answering them ("go ahead", moving on to the next step) decides
     nothing: record their recommendations as `assumed (not asked)` and list them in the plan to confirm. A yes
     to a round's numbered message is the bare yes of step 4.
   - Accept "don't know" as an answer.
   - Never insist on an answer.
6. If conversation cannot settle a question, such as "which layout reads better?", say so and propose a throwaway prototype instead of guessing.
7. In `grill docs`, when a term is settled, write it to GLOSSARY.md:
   - Term, one-line definition, and aliases to avoid.
8. In `grill docs`, write an ADR from templates/adr.md only when the decision is all three:
   - Hard to reverse, surprising without context, and a real trade-off.
   - Otherwise leave the decision in the conversation.

## Stop when

- The frontier is empty: every branch is decided, deferred by the user, recorded as a risk, or listed as
  `assumed (not asked)` for the user to confirm.
- In `grill docs`: settled terms are written to GLOSSARY.md and qualifying decisions are written as ADRs.

## Pitfalls

- If the user answers "agree" many times in a row, pause and ask them to restate the plan in their own words; passivity produces a plan nobody decided.
- If the question count keeps growing, the scope is too big. Propose `wayfind` and stop.

Next: `spec` in the same conversation, or `implement` if the plan fits one session.
