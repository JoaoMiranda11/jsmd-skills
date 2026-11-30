# voltagent
https://github.com/voltagent/voltagent @ e9fc599 · Licence: MIT; examples with LanceDB and Zapier MCP declare ISC

VoltAgent is an agent workspace with skill discovery and resource resolution.

## Taken

- Separate discovery, reading, and activation of skills. Show name, ID, and description in the catalog; open the body only on demand and say whether the agent consulted or activated it.
  `packages/core/src/workspace/skills/index.ts:980–1024`, `website/docs/workspaces/skills.md:144–155` → router (`SKILL.md`)

- Request each resource by name and function. Declare references, scripts, and assets; open only the support file needed for the current step and prefer explicitly declared paths.
  `packages/core/src/workspace/skills/index.ts:728–749`, `packages/core/src/workspace/skills/index.ts:1108–1140` → router (`SKILL.md`)

## Avoided

- Do not reuse the same discovery cache after changing the access context. The instance resolves and caches roots on first success; `discoverSkills({ refresh: true })` rediscovers without invalidating that resolution.
  `packages/core/src/workspace/skills/index.ts:557–585`, `packages/core/src/workspace/skills/index.ts:612–629` → router (`SKILL.md`)
