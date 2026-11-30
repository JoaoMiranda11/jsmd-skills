# semantic-router
https://github.com/aurelio-labs/semantic-router @ 0b08fd7 · Licence: MIT

Semantic Router is a decision layer over LLM routes with calibrated scores.

## Taken

- Give the router an explicit no-route result. Include out-of-scope examples, test with the threshold applied, and record abstention when no route reaches it.
  `semantic_router/routers/base.py:154–184`, `semantic_router/routers/base.py:223–253`, `semantic_router/schema.py:43–76` → router (`SKILL.md`)

- Re-evaluate confidence when the catalog changes. Recalibrate with labeled examples after adding or removing routes; reclassify removed-route examples as out-of-scope and signal fallback to raw scores when data is missing.
  `semantic_router/routers/base.py:258–306` → router (`SKILL.md`)

## Avoided

- Do not average scores from different origins and read the result as a probability. `Merge` uses a weighted average even when some routers return raw scores; the result is only calibrated when all members are calibrated.
  `semantic_router/routers/base.py:135–145`, `semantic_router/routers/compose.py:143–145`, `semantic_router/routers/compose.py:161–186` → router (`SKILL.md`)
