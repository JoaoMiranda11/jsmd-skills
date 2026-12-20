# Implement prototype

How `implement prototype <idea>` builds a new idea far enough to judge it: the riskiest part first, scored, then a
first version with its extras behind seams. It ends on a verdict and a report, not a PR.

## Scope

- A new project (an empty folder, or one that holds only the brief) or a branch in an existing repo. Never the
  default branch, never production code paths of a running service, and no PR. To keep what it built, the user goes
  on with `grill`, then `spec`.
- Never run this inside a `go-on` worker: a worker brief that asks for it reports `state=needs-user`.
- Steps 1 to 3 of `implement` do not run: a prototype is judged by its verdict, not by a review level. Name the branch
  as step 6 says, with `--type prototype`.
- While this runs, `lean` is suspended for what this template builds: the extras below are the task. Say so in one
  line when `lean` is on. Shared rule 11 still holds for anything outside the prototype.

## Frame

Write five lines, show them, and wait once:

1. The moment: one sentence for what makes someone want this.
2. The riskiest assumption: the one that, if false, makes the idea not worth finishing. With several, take the one
   cheapest to test and most expensive to be wrong about.
3. The one thing that must not break, in one sentence: "if X is wrong, nobody uses it".
4. At most three assumptions you took, each cheap to undo.
5. The stack: the one the user or the repo names; otherwise the simplest that runs here, with few, well-known
   dependencies.

Ask only when two readings of the idea would build different things. A choice of taste is never a question: § Build
builds both.

## Core

1. Build the smallest slice that tests the riskiest assumption: the real stack, a real data shape or a believable
   fixture, no accounts, no settings. A slice that needs more than about 90 minutes is too big: cut it.
2. Run it, and score it 0 to 2 on each test, with what you saw:
   - First use: 0 nothing happens unprompted; 1 something works; 2 the moment lands within a minute.
   - Shown: 0 you would not show it; 1 fine; 2 you would send its screen or output to the requester as it is.
   - Next day: 0 no reason to come back; 1 a vague one; 2 a concrete one.
3. Act on the total. 5 or 6: go to § Build. 3 or 4: one pivot on the weakest test, then score again. 0 to 2: pivot.
   A pivot changes the idea, the mechanic, or the approach, never the polish. At most two pivots; after them, skip
   to § Report with the verdict `needs work`, its reason, and the one change most likely to fix it.

## Build

1. The pure core first: rules, math, and data model as functions of state, with no screen, clock, or network. Then
   the moment, then the rest.
2. Every feature outside the moment sits behind one seam: a folder or a flag with one import line, and features do
   not import each other. Cut-test each one: turn it off, start the project, and see the moment still work. Record
   what deleting it takes.
3. At a fork of taste (layout, palette, interaction, output format), build both behind a switch, make the better one
   the default, and record how to flip it. A fork that changes data or behaviour is not taste: take the reading the
   frame states, or ask.
4. List what the requester will likely ask next, ranked by how likely and by how much more it costs to add later.
   Build at most the top two, behind seams as in item 2; list the rest.
5. Commit at each working step, with messages in the style `implement` step 10 describes.

## Must not break

Write a test for the one thing on its pure functions: cases with a known right answer, and rules that hold for every
input. See it fail as `templates/implement-reference.md` § Seen failing says. When it fails on the real code, fix the
cause in the code, never the test, and keep its output from before and after.

## Report

- Verdict (`go`, `fine`, or `needs work`), the score of each test, and what you saw.
- How to run it: one command, and two to four steps that reach the moment.
- Each seam with what deleting it takes, each switch with its default, and the next asks not built.
- The must-not-break check: its command, its failing run on the planted defect, and its passing run.
- That no `review` ran, and the checks you skipped (shared rule 9).

## Stop when

- The report is delivered with a verdict, or two pivots left it at `needs work` and the report says so with the one
  change most likely to fix it.
