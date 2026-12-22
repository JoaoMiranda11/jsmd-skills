# grill

Produces a plan with no open questions; in `grill docs`, also writes settled terms to GLOSSARY.md and qualifying
decisions as ADRs; in `grill challenge`, a map of how an idea meets the user's reference files instead of a plan.

## Steps

1. Detect the variant:
   - Plain `grill`: stays in conversation, writes no files, and may cover any topic, even non-software.
   - `grill docs`: inside a repo, writes files as it goes.
   - `grill challenge <files>`: tests an idea against reference files; follow step 9 instead of steps 2 to 8.
   - Constraints given with the topic, in any variant: pins (a choice already made), boundaries (out of scope),
     and conditions (if X, then Y). A constraint never widens scope. When one conflicts with another constraint
     or with a fact you find, say so at once and ask which wins.
2. Start a decision tree with the user's topic at the root.
   - From a `brainstorm` output, in chat or a note: its goal and constraints are pinned, its axes are the first
     branches, its option ids are the candidates, and each `assumption` of the bundle taken is an open question.
   - With two or more routes on the table (brainstorm bundles, or routes the user names), compare them first, one
     line per route: its impediments (what could stop or slow it), a chance of success as a % range, and a
     one-line reason.
   - Put a source right after each chance (a past run, a doc, a measurement; code cited per shared rule 1) or
     `(inferred)`, never in a footnote; never a bare figure.
   - When a route is cut into ordered slices, the most uncertain slice goes first as a spike, before what depends
     on it, and the verification harness and a recorded run of the current checks come before the work.
   - Recommend exactly one route in one line, naming the chance and the impediments weighed; if a route with a
     higher chance is not the one recommended, say why. Then wait for the user's word.
   - With a route taken (a brainstorm bundle or one the user names), ask which of its parts stay as the baseline.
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
5. Record each answer as decided, deferred, or open risk, and tag each decision with its origin: `asked`,
   `pinned "<the user's words>"` (read from the request or a constraint, not asked), `found <path:line@sha>`, or
   `assumed (not asked)`. List the pinned ones at the end for the user to reread.
   - A reply that skips open questions without answering them ("go ahead", moving on to the next step) decides
     nothing: record their recommendations as `assumed (not asked)` and list them in the plan to confirm. A yes
     to a round's numbered message is the bare yes of step 4.
   - Accept "don't know" as an answer.
   - Never insist on an answer.
6. If conversation cannot settle a question, such as "which layout reads better?", say so and propose a throwaway
   prototype instead of guessing.
7. In `grill docs`, when a term is settled, write it to GLOSSARY.md:
   - Term, one-line definition, and aliases to avoid.
8. In `grill docs`, write an ADR from templates/adr.md only when the decision is all three:
   - Hard to reverse, surprising without context, and a real trade-off.
   - Otherwise leave the decision in the conversation.
9. In `grill challenge <files>`:
   - Read the files the user names, such as principles, goals, or ADRs. With none named, ask for them.
   - Each question names one item from a file, by its heading or id, and asks how the idea serves or strains it.
     Give no recommended answer and no verdict: this variant tests the idea, it does not settle it.
   - Rotate the angle: the goal the idea claims to serve, a tension with another item, the opportunity cost, a
     blind spot. Never two questions in a row from one angle.
   - One question per message, even with `questions: rounds`: each one presses on the last answer.
   - Touch at least one item from every file; stop at about eight questions.
   - Close with the map: each item touched, how the idea serves or strains it, and the points left unresolved.
     Write no files.

## Stop when

- The frontier is empty: every branch is decided, deferred by the user, recorded as a risk, or listed as
  `assumed (not asked)` for the user to confirm.
- In `grill docs`: settled terms are written to GLOSSARY.md and qualifying decisions are written as ADRs.
- In `grill challenge`: every file has an item touched and the map is delivered.

## Pitfalls

- If the user answers "agree" many times in a row, pause and ask them to restate the plan in their own words; passivity
  produces a plan nobody decided.
- After a vague answer, ask once more for the concrete case before changing angle or branch.
- In `grill challenge`, a question any idea passes ("does it fit our values?") tests nothing: name the item and
  the trade-off.
- If the question count keeps growing, the scope is too big. Propose `wayfind` and stop.

Next: `spec` in the same conversation, or `implement` if the plan fits one session; in `grill challenge`,
none.
