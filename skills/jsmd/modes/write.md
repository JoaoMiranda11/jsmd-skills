# write
Produce or review an agent-facing document: skill, AGENTS.md, CLAUDE.md, spec, ticket, or prompt.

## Steps
1. Identify whether the task is creating, editing, or reviewing.
   - Editing a skill: first run one prompt where the agent fails without the change, then confirm it passes with it.
2. For every line in the document, run the no-op test.
   - Remove the line.
   - If the agent's behaviour would not change, delete it permanently.
3. Budget two costs before adding text.
   - Context cost: what is always loaded.
   - Reader memory cost: what the reader must remember exists.
4. Keep always-loaded files small.
   - Move branch-specific detail behind a pointer read on demand.
5. Review for these five symptoms.
   - Duplication: the same rule appears in more than one place.
   - Sediment: the text protects against a problem that no longer exists.
   - Sprawl: too much detail is loaded before it is needed.
   - No-ops: lines with no behavioural effect.
   - Loose premises: claims nobody verified are shown as facts.
6. For a skill description, write the trigger in the user's words.
   - Match the form to the failure: a prohibition when the agent skips a rule, a recipe when the output has the wrong shape.
   - State what the skill does.
   - State when to use it.
7. Generalize when the source material is a single run.
   - Say explicitly what was generalized.
8. Do not answer "shorten" by cutting behaviour.
   - Name the exact lines to delete.
   - State why each line does not change behaviour.
9. Put mechanical rules in checks: lint, hooks, CI, not prose.
10. For a skill that generates files or settings, write an inputs table: each input, where to discover it, its
    default, and whether to ask when it is missing.
    - The skill asks only for what it cannot discover, and marks each inferred value in its output for review.
11. Before editing, show the diff and one reason per change.
    - Wait for user approval before applying.

## Stop when
- The document or review is complete and the user has approved any edit.

## Pitfalls
- Do not recast a mechanical rule as prose an agent must remember.
- Do not replace a broad rule with examples from one run.
- Do not assume the steps of a skill share shell variables across tool calls: a value a later step needs goes to a file, or
  the steps go into one script.

Next: none.
