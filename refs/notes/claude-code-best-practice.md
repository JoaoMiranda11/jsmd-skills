# claude-code-best-practice
https://github.com/shanraisshan/claude-code-best-practice @ f903610 · Licence: MIT.
A curated collection of Claude Code tips, reports, and sample workflows, most of them summaries of posts by the
tool's authors and by other users. It is a secondary source: each idea below names the primary it summarizes.

## Taken
- Rewind to before a failed attempt and ask again with what it taught, rather than correcting on top of it (Thariq,
  2026-04-16). `tips/claude-thariq-tips-16-apr-26.md:77,99` → `compact` step 4
- A plan reviewer adds its findings and never rewrites the plan's original phases.
  `development-workflows/cross-model-workflow/cross-model-workflow.md:26-28` → `mods/roles/prompts/plan.md` step 8
- Review in another context window, and by another model, catches what the builder misses (Boris Cherny,
  2026-03-10). `tips/claude-boris-2-tips-10-mar-26.md:32` → `mods/roles/rules.md` § Model and effort

## Avoided
- Tips on the user's own habits (terminal, voice, usage limits, settings, status line, hooks with sounds): they
  change no mode.
- "Do not railroad the model; give goals, not steps" (`tips/claude-thariq-tips-17-mar-26.md:160`): jsmd keeps
  numbered steps on purpose, because each one is a constraint its evals can check.
- Skill-writing tips already in `write`: no obvious lines, the description as a trigger, a folder with references,
  gotchas, mechanical rules as checks, setup through a settings file.
- The research, plan, and implement workflow and its agents: `grill`, `spec`, `tickets`, and `implement` cover it.
