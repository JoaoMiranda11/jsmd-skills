# openskills
https://github.com/numman-ali/openskills @ 57d933a · Licence: Apache-2.0

OpenSkills is a CLI for discovering, installing, and updating agent skills.

## Taken

- Maintain a regenerable skill index in a delimited AGENTS.md section and update that section during synchronization.
  `src/utils/agents-md.ts:20–50`, `src/utils/agents-md.ts:64–92` → router (`SKILL.md`)

- Report the skill root when opening a skill body so references, scripts, and assets resolve in the correct package.
  `src/commands/read.ts:37–46` → router (`SKILL.md`)

- Record origin before updating an installed skill. Save source type, URL or local path, and subdirectory; also store the inspected commit for later verification.
  `src/utils/skill-metadata.ts:4–15`, `src/commands/update.ts:85–111` → router (`SKILL.md`)

## Avoided

- Do not copy third-party skills recursively by following symlinks. The installer checks the destination and copies with `dereference: true` on local and Git routes.
  `src/commands/install.ts:255–263`, `src/commands/install.ts:305–312` → router (`SKILL.md`)
