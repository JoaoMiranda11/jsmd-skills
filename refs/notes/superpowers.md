# superpowers
https://github.com/obra/superpowers @ 22f0b46 · Licence: MIT

Superpowers treats skill writing as test-driven documentation and adds explicit verification and debugging disciplines.

## Taken
- Run a baseline scenario without the skill before writing and a with-skill scenario after; record the baseline rationalizations before adding counters. `skills/writing-skills/SKILL.md, TDD Mapping for Skills` → `write`
- Match the form of guidance to the failure: prohibitions only for discipline failures, positive recipes for wrong-shape outputs, and avoid nuance clauses. `skills/writing-skills/SKILL.md, Match the Form to the Failure` → `write`
- Keep a skill description trigger-only: start with "Use when...", state symptoms, never summarize the workflow. `skills/writing-skills/SKILL.md, Writing SKILL.md` → `write`
- Require fresh verification output before completion claims: identify the command, run it, read the output, then claim. `skills/verification-before-completion/SKILL.md, The Gate Function` → `implement`
- In debugging, find root cause before fixing, reproduce consistently, gather evidence across component boundaries, and after three failed fixes question the architecture. `skills/systematic-debugging/SKILL.md, The Four Phases` → `investigate`

## Avoided
- Do not use a test that passed once as regression proof; run the red-green cycle so the test fails without the fix. `skills/verification-before-completion/SKILL.md, Key Patterns`
