# anthropic-skills
https://github.com/anthropics/skills @ e4bb5d9 · Licence: Apache-2.0 for skills/skill-creator only; no root licence (idea only elsewhere)

Only `skills/skill-creator` was used. It turns skill drafting into an eval loop with baseline runs, grading, benchmarking, and description optimization.

## Taken
- Use progressive disclosure: keep `SKILL.md` under roughly 500 lines and move heavy references, scripts, and assets into bundled directories that are read only when needed. `skills/skill-creator/SKILL.md, Progressive Disclosure` → `write`
- Spawn with-skill and baseline/old-skill runs together, grade assertions with cited evidence, aggregate pass rate, time, and tokens, and put outputs in front of a human before iterating. `skills/skill-creator/SKILL.md, Running and evaluating test cases` → `write`
- Critique assertions while grading; a pass on a superficial or always-passing assertion is false confidence. `skills/skill-creator/agents/grader.md, Critique the Evals` → `write`
- Optimize descriptions with should-trigger and should-not-trigger queries, evaluate trigger rates, and select the description by held-out validation performance. `skills/skill-creator/SKILL.md, Description Optimization` → `write`

## Avoided
- Do not force objective assertions onto subjective qualities; evaluate those through human review. `skills/skill-creator/SKILL.md, Step 2: While runs are in progress, draft assertions`
- Do not revise a skill from aggregate scores alone without reading transcripts for repeated or wasted work. `skills/skill-creator/SKILL.md, Improving the skill`
