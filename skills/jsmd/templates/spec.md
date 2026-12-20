# Spec: <slug or short title>

## Problem
<one or two lines: the user need and the cost of not meeting it>

## Decisions
- <decision; link to source: conversation, ADR, code path@sha, or GLOSSARY term>

## Open questions
- <question; who can decide it>

## Risks
<delete this whole section unless a concrete risk changes the contract, a test, or the rollout>
- <risk; its consequence; where to check it>

## Contract
<delete this whole section if no service or front/back boundary is involved>
- <field: type; who produces it; who consumes it; compatibility for old consumers>
- <sequence diagram for each integration: actor, action, response>

## Seams
- <behaviour: where it will be tested; prefer an existing seam, or the highest seam that works>
- <invariant, for logic with state: a fact that holds after every step and can be false; where it is tested>

## Out of scope
- <explicit non-goal>

## Rollout
- <feature flag, migration, env var per environment, or backfill>
- <environment order and the gate to the next, such as a real deploy observed before moving on>
