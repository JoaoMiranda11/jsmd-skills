# ralph
https://github.com/snarktank/ralph @ 6c53cb0 · Licence: MIT

Ralph is an agent wrapper that splits work into verifiable stories.

## Taken

- Form session-sized units ordered by dependencies. Each story must have a checkable result, and acceptance includes the verification that matches the change.
  `skills/ralph/SKILL.md:110–145`, `prompt.md:76–92` → `tickets`

- Record each round and consolidate reusable patterns. After verifying a unit, store story ID, files changed, and the discovery; put recurring conventions in a block read first by the next agent.
  `prompt.md:5–29`, `prompt.md:33–48` → `handoff`

## Avoided

- Do not accept a free completion marker in agent text as proof of delivery. The wrapper suppresses subprocess errors and returns success when it finds the sequence in combined output without checking PRD or tests.
  `ralph.sh:90–103` → `implement`
