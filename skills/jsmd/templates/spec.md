# Spec: <slug or short title>

## Problem
<one or two lines: the user need and the cost of not meeting it>

## Decisions
- <decision; link to source: conversation, ADR, code path@sha, or GLOSSARY term>

## Contract
<delete this whole section if no service or front/back boundary is involved>
- <field: type; who produces it; who consumes it; compatibility for old consumers>
- <sequence diagram for each integration: actor, action, response>

## Seams
- <behaviour: where it will be tested; prefer an existing seam, or the highest seam that works>

## Out of scope
- <explicit non-goal>

## Open questions
- <question; who can decide it>

## Rollout
- <feature flag, migration, env var per environment, or backfill>
- <environment order and the gate to the next: a dry run in every environment, then one at a time with a real
  deploy observed before moving on; production in a change of its own>
