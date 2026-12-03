# mattpocock-skills
https://github.com/mattpocock/skills @ 6f7f783 · Licence: MIT.
Matt Pocock's coding-agent skills covering planning, implementation, delivery, and meta-writing for agents.

## Taken
- Grill by building a decision tree, asking only the frontier in numbered rounds with recommended answers, and using subagents for facts while the user decides. → `grill`
- Plan large uncertain work as a map of decision tickets, keep the map as an index not a depot, and work through the frontier instead of the whole map at once. → `wayfind`
- Convert a mature plan into vertical tracer-bullet tickets with blockers and acceptance criteria, then publish ready-for-agent work. → `tickets`
- For large implementation, fan out subagents on ticket branches, merge into an integration branch, and run code review after the merged result. → `implement`
- For triage, verify the claim before interviewing, then apply a clear state machine such as ready-for-agent, ready-for-human, needs-info, or wontfix. → `triage`
- In PR writing, choose the leanest visual summary and show evidence before/after plus merge danger; use Summary, Evidence, Merge Danger. → `pr`
- In handoff, reference existing artifacts instead of duplicating them, include suggested skills, and redact sensitive data. → `handoff`
- Retrospective should inspect navigation, automated checks, access to information, and agent instructions, then recommend environment improvements. → `retro`
- When writing for agents, use context pointers, progressive disclosure, leading words, and completion criteria; avoid duplicating content across files. → `write`
- Teach in a workspace by setting a mission, identifying the learner's zone of proximal development, and producing lessons with reusable assets. → `teach`
- If the last message was not understood, re-explain with simplified technical English and the shared glossary. → `explain`

## How `retro` differs from the source's `/retro`
The source ships `retro` as a skill of its own (`skills/engineering/retro/SKILL.md`; the copy read on 2026-12-03
sets `disable-model-invocation`, so only the user starts it). It can be installed beside jsmd; then `/retro` runs
it and `/jsmd retro` runs the mode. Both read a session and propose changes to the agent's environment, not to the
code. The mode was written from scratch and adds:
- Evidence per candidate: each one points to a moment in the session (a quote, a command, a turn); one that
  cannot is dropped as generic advice.
- A routing table from the kind of failure to where its fix goes (a check, the review standards, a pointer in
  AGENTS.md, docs or the glossary, the tool itself), and a search for an existing check before proposing one.
- An audit of rules earlier retros added: one that fired on good code, or never fired, is a candidate to remove.
- A ranking by frequency, cost, and how cheap the fix is; only the fixes the user picks are applied, and text for
  an agent-facing file goes through `write`.
- Left out: the source's categories (tool economy, no-op instructions, information access, and the rest) as a
  checklist to walk; a candidate from any of them goes where the routing table sends it.

## Avoided
- Avoid thin wrappers that call another skill without adding behavior, such as `grill-me`.
- Avoid implicit external dependencies: `domain-modeling`, `tdd`, `code-review`, `research`, and `prototype` are called but not included in the repository.
- Avoid assuming a particular tracker or setup command; the skills refer to `/setup-matt-pocock-skills`, labels, worktrees, and branches without a config in the repo.

## Not checked
- External skill contents and tracker setup were not present in the analyzed repository.
