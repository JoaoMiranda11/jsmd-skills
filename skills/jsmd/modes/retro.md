# retro

Produces a ranked list of fixes to the environment, not the code. Applies only the ones the user picks.

## Steps

1. Read the session: this conversation, or the log the user points to.
2. List the moments where the agent stalled, guessed, redid work, or was corrected. Each candidate must point to
   one moment (a quote, a command, a turn). A candidate you cannot trace is generic advice: drop it.
3. Route each fix by its kind:

   | Kind | Fix goes to |
   |---|---|
   | A mechanical rule was broken | A check: lint, type, test, hook, CI |
   | Judgement was wrong | The review standards |
   | The agent could not find something | A pointer in AGENTS.md |
   | Knowledge was missing | Docs or GLOSSARY.md |
   | A tool misbehaved | The tool |

4. Before proposing a check, look for an existing one. If it exists but is not wired in, the fix is to wire it.
   Draft a new or wired check in a `mktemp -d` copy and run it on the moment it came from (that commit, input, or
   command); drop it if it passes there. The repo stays untouched until the user picks.
5. Prefer a check to a new line in AGENTS.md or CLAUDE.md. Before proposing any text for an agent-facing file,
   read `modes/write.md`.
6. Audit rules added by earlier retros: one that fired on good code, or never fired, is a candidate for removal.
   For each moment from step 2 that broke a rule of AGENTS.md or CLAUDE.md, name what enforces that rule: a check,
   a test, or nothing. A rule already broken before (a past retro, a memory note) with nothing enforcing it gets a
   check, not new wording, and ranks first.
7. Rank by how often the failure happens, what it costs, and how cheap the fix is. Show the list and wait.

## Stop when

The user has chosen, and only the chosen fixes are applied.

Next: `write`, when a chosen fix is text for a skill, AGENTS.md, or CLAUDE.md.
