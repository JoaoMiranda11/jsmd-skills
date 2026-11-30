# agentskills
https://github.com/agentskills/agentskills @ 83021e2 · Licence: Apache-2.0

Agentskills documents eval-driven skill improvement and description trigger testing within the agentskills specification.

## Taken
- Store test cases in `evals/evals.json` with realistic prompts, expected outputs, input files, and later objective assertions, and run each prompt with and without the skill. `docs/skill-creation/evaluating-skills.mdx, Designing test cases` → `write`
- Grade assertions pass/fail with concrete evidence and no partial credit, and review the assertions for always-pass or surface-only checks. `docs/skill-creation/evaluating-skills.mdx, Grading principles` → `write`
- Test descriptions with trigger queries, run each query multiple times for a trigger rate, use near-miss negatives, and split train/validation to pick the best description. `docs/skill-creation/optimizing-descriptions.mdx, Designing trigger eval queries` → `write`
- Analyze evaluation patterns: remove non-discriminating assertions, investigate pass-rate deltas, and read transcripts for wasted work or repeated scripts worth bundling. `docs/skill-creation/evaluating-skills.mdx, Analyzing patterns` → `write`

## Avoided
- Do not use obviously irrelevant negative trigger queries; valuable negatives share keywords with the skill but need a different capability. `docs/skill-creation/optimizing-descriptions.mdx, Should-not-trigger queries`
