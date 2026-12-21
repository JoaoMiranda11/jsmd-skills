# pstack
https://github.com/backnotprop/pstack @ 1f97edc · Licence: MIT.
About sixty skills and principle files for agent-assisted engineering, with a guide on planning, verifying, and
unattended runs. Most of its practices were already in jsmd; the ideas under Taken were written from scratch.

## Taken
- A reviewer's defect is kept only when a command shows it, and the checker reruns that command before accepting
  it. `skills/interrogate/SKILL.md:23` → `templates/review-panel.md` (proof `run` or `trace`, the refuter's
  rerun)
- Name the one fact the change is safe because of, how far it was proven, and look where a symbol search stops.
  `skills/blast-radius/SKILL.md:35,43` → `templates/review-report.md` § Safety, levels 4 and 5
- After failed fixes that share an assumption, state it and test it before another fix.
  `skills/principle-attack-the-premise/SKILL.md:3` → `investigate` step 9, `templates/go-on-brief.md`
- A new check must be seen failing on the real mistake it came from; an unenforced rule broken again gets a check.
  `skills/correct/SKILL.md:3,30` → `retro` steps 4 and 6
- A plan is tested by probing code, not by argument. `docs/guide/04-design.md:5,67` → `mods/roles/prompts/plan_reviewer.md`
  (`ran:` or `cited:` evidence, probes in its own folder)
- A test must keep passing when only internals change. `skills/principle-test-behavior-not-implementation/SKILL.md:3`
  → `mods/roles/prompts/reviewer.md` step 2
- Name the right and wrong end states, reproduce twice with a reset, and show the symptom on the base and not on
  the fix. `automations/benny/skills/reproduce-and-fix-issues/SKILL.md:177-182,222` → `investigate` steps 8 and 9
- A guard at the symptom is a fix only when the state it handles should exist.
  `skills/principle-fix-root-causes/SKILL.md:12` → `investigate` step 9
- Order slices riskiest unknown first, with the scaffold and verification before the features.
  `skills/figure-it-out/SKILL.md:27` → `grill` step 2 (the most uncertain slice as a spike)
- Each thread of a status brief carries exactly one tag from a closed set; one without a tag is not done.
  `skills/recall/SKILL.md:35` → `templates/summary.md` § Statuses, used by `compact`, `memory` and `retro`
- One fresh reader, on another model when there is one, checks a run's notes against what happened before the
  report is sent. `skills/show-me-your-work/SKILL.md:67` → `templates/go-on-report.md` § Audit, `go-on`,
  `orchestrate go`
- A performance number is checked from alternated runs before anyone acts on it or reports it, and ends in one
  verdict. `skills/benchmark-checklist/SKILL.md:25,31` → `templates/number-check.md`
- A costlier model is earned by the user's word or by two failed runs of the same brief, never by difficulty alone,
  and the reason is named. `skills/poteto-mode/SKILL.md:94` → `go-on` Loop step 5 (`templates/go-on-terms.md`
  § Retries), `implement`

## Avoided
- Never blocking on the human: shared rule 7 keeps the user's decisions. `skills/principle-never-block-on-the-human/`
- Widening a task in passing (`skills/sharpen/`): shared rule 11 routes findings outside the task.
- Prose-style, code-comment, language-specific, UI, video, and persona skills: no change to what a mode does.
- Harness setup and overnight-run guides tied to one editor or cloud product: `go-on` keeps its own contract.

## For later
Board item: competing plans scored by a rubric fixed before fan-out (`skills/arena/`).
