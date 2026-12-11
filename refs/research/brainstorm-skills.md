# Divergent ideation: references for `brainstorm`

Research date 2026-12-06. Scope: open skills and methods that make an agent widen the options before it judges
them. Codex searched the web; each repository's licence, file path, and status were then checked through the
GitHub API, and the files below were read. Citations use `repo@commit path:lines` or a heading. The mode's shape
(axes confirmed first, 3 to 5 options each, one radical, pros, cons, hours, 2 to 3 bundles, no recommendation)
was the user's request; these references sharpened it.

## Taken

- **Every idea before any judgement.** adhd splits a strict diverge phase from a later critic phase and keeps the
  critic out of the first (`adhd@2323530 skills/adhd/SKILL.md:49-58`). `brainstorm` writes every idea on every axis
  before it adds pros, cons, or hours, so an early cost does not steer the later ideas.
- **A radical option names the premise it drops.** adhd's frame for removing the assumption everyone treats as
  fixed (`skills/adhd/SKILL.md:131`) and compound-engineering's assumption-breaking frame
  (`compound-engineering-plugin@bea80fc skills/ce-ideate/references/divergent-ideation.md:55`). In `brainstorm`
  the radical option's idea states the premise and what replaces it, and it may never break a boundary.
- **Count mechanisms, refill thin axes.** compound-engineering dedupes, counts ideas per axis, and sends a
  recovery pass at an empty axis (`divergent-ideation.md:96`). `brainstorm` counts two options that work the same
  way as one and refills a short axis through another lens.
- **Hand on the context, not just the list.** compound-engineering passes a focused seed with the idea's basis so
  the next skill does not re-derive it (`skills/ce-ideate/references/post-ideation-workflow.md:105-113`). The
  template carries the goal, the constraints, and the unsettled assumptions, which `grill` pins or asks about.
- **A second pass on one axis.** Claude-Code-Workflow loops on the user's feedback, with a "diverge" answer that
  reruns the analysis from a new angle
  (`Claude-Code-Workflow@07491b0 .codex/skills/brainstorm-with-file/SKILL.md:91-103`). `brainstorm` redoes only the axis the user calls
  predictable and rebuilds the bundles that use it.
- **Bundles are compatible configurations.** General Morphological Analysis (Ritchey) builds solutions from one
  value per independent parameter and drops the pairs that cannot coexist. `brainstorm` leaves out incompatible
  pairings and marks an unsettled one as an assumption. The paper's host refused the connection on 2026-12-06, so
  its text and licence were not read here: idea only, from the method as commonly described.

## Avoided

- Scoring, clustering by score, and deepening the top three (adhd `SKILL.md:86-100`; compound-engineering's
  adversarial filtering in `post-ideation-workflow.md`, Phase 3): a verdict inside the mode is what `grill` is for.
- Parallel subagents per frame (adhd `SKILL.md:60-74`; compound-engineering's fleet): cost and latency before the
  user can steer; the lens idea is kept without the fan-out.
- Up to six feedback rounds and a running file rewritten each round (Claude-Code-Workflow): `brainstorm` stays in
  chat and writes a note only when asked.
- Not used, redundant with the above: BMAD-METHOD `bmad-brainstorming` (GitHub reports no SPDX licence; the
  LICENSE file starts as MIT with an added notice), pm-claude-skills `brainstorming` (MIT),
  mehdiforoozandeh/skills `dialectic-brainstorming` (MIT), ui-iids/claude-skills `/brainstorm` (GPL-3.0).
- obra/superpowers `brainstorming` (already in this folder): it discovers intent and recommends an approach, the
  opposite of this mode.
