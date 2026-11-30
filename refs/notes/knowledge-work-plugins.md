# knowledge-work-plugins
https://github.com/anthropics/knowledge-work-plugins @ 5e504ae · Licence: Apache-2.0

Anthropic's plugins for knowledge work. Only the `productivity` plugin was read (skills `start`, `update`,
`task-management`).

## Taken
- A personal list split into active, waiting, and later, with "since <date>" on waiting items so the agent can say how
  long something has waited. `productivity/skills/task-management/SKILL.md`, Conventions → `routine`
- Triage of stale items (past due, active for weeks) offered to the user, never applied silently.
  `productivity/skills/update/SKILL.md`, Triage Stale Items → `routine`

## Avoided
- Copying tracker tasks into the local file and matching them back by fuzzy title. Titles drift and status ends up in
  two places; `routine` keeps only the id and reads status live. `productivity/skills/update/SKILL.md`, Sync Tasks
  from External Sources
