# gstack
https://github.com/garrytan/gstack @ 5611d0e · Licence: MIT.
A set of skills for planning, reviewing, and shipping code. Read for its review skill; the idea under Taken was
written from scratch.

## Taken
- Each hunk that loosens a test or check is asked whether it silences the failure the check was added for;
  without a stated reason it is a finding, and keeping it is the person's call, never automatic.
  `review/SKILL.md:109,121` → `templates/review-levels.md` § Loosened checks, `mods/roles/prompts/reviewer.md`
  step 2
