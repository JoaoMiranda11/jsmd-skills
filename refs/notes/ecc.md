# ecc
https://github.com/affaan-m/ECC @ 88e768f · Licence: MIT.
A large catalog of agent commands, skills, hooks, and workflows. Read for its review flow; the ideas under Taken
were written from scratch.

## Taken
- A review in which a dimension failed to run is marked incomplete and never comes out as a clean approval.
  `workflows/orch-review.workflow.js:26-31` → `templates/review-report.md` § Verdict (`merge` needs a review that
  ran whole; what did not run goes on the verdict line)

## Avoided
- Its code review runs the project's typecheck, lint, test, and build commands with no word on what they will
  execute. `commands/code-review.md:138-171` → `modes/review.md` `## 2` step 1 names each command and its path
  before running someone else's code
