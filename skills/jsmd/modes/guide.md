# guide
Produce an onboarding guide for a codebase, from zero to first PR, anchored to a commit.

## Steps
1. Identify the repositories and production refs.
   - Record source ref and short sha per repository.
   - Use the production ref, not the working tree, for code claims.
2. Build the module/package map from the repository tree, not from docs. Order it by how much each module is
   referenced, starting from the entry points, not alphabetically.
3. Copy `templates/guide.md` to the guide's location (see "Where artifacts live" in the router; the template
   itself is never edited) and fill the header.
   - Write source ref and short sha per repo.
   - Write the date the guide was written.
   - State "paths relative to repo root".
   - Add a warning box listing which existing docs are out of date.
4. Choose levels 0 to 100 in steps of 10, or chapters if that fits better.
   - Candidate levels: product, system map, running locally, internals of each layer, data model, main user journey, hardest domain core, a second domain area, integrations/legacy, delivery and operations, how the team works.
   - Rename or reorder levels to fit the codebase.
5. For each level fill the template sections.
   - Write a "By the end you will..." line.
   - Write a "30 seconds" block with 3–4 bullets.
   - Fill the body with tables and one diagram per flow.
   - Add typed callouts: Why, Gotcha, Outdated, Recipe.
   - Add a "where it lives in the code" table.
   - Add a checkpoint of 3 scenario questions with answers.
6. In examples use synthetic data only.
   - Reference env vars by name only, never values.
7. Cite every technical claim with path:line@sha.
   - Mark deductions made without reading as `(inferred)`.
   - Mark claims the repository cannot prove as `(to confirm: who)`.
8. Fill appendices:
   - Glossary: term + tag + definition.
   - Package/module map.
   - Timeline from history.
   - Recipes and top gotchas.
   - Commands.
9. Add three tracks with time estimates:
   - Express: 30-second blocks + diagrams.
   - Full.
   - Reference.
10. Add footer.
    - How it was made: date, sha, what was read.
    - How to keep it alive: numbers age fast, mechanisms slowly.
11. Optionally render the guide as a single HTML page with progress checkboxes.
    - Keep markdown as the source.

## Stop when
- The guide covers levels 0–100, has appendices and tracks, and every claim cites a source.

## Pitfalls
- Do not build the module map from documentation; use the tree.
- Do not copy real data into examples.
- Do not leave a callout type empty if the template asks for it.
- A Recipe, the running-locally level, or the Commands appendix that runs the app or a script names every database
  and service it writes to, startup migrations included. Tell them apart only from the env var names and, where the
  repo documents it, the environment the file belongs to (`.env.production`, compose service names). Include its
  runnable commands only when it explicitly selects write targets this naming shows are non-production. Otherwise
  omit the commands and record what needs confirmation (`(to confirm: who)`).

Next: none.
