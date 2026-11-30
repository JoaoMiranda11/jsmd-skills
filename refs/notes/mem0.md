# mem0
https://github.com/mem0ai/mem0 @ a330119 · Licence: Apache-2.0; n8n-nodes-mem0 is MIT; Teachability helper declares Apache-2.0 with AutoGen-derived parts MIT.

Mem0 is a memory layer for AI assistants that stores observations and session history.

## Taken

- Fix scope from explicit identity parameters at operation input. The store derives user, agent, and run identity from own parameters and removes those fields from free metadata; do the same when editing and test missing parameters.
  `mem0/memory/main.py:139–162,360–397,2065–2079` → `memory`

- Test collisions between identity combinations. Short history uses a composite ordered key with escaped delimiters; include a test where one ID contains characters that look like another field and confirm persisted keys after the fix.
  `mem0/memory/main.py:407–419,918–926`, `tests/memory/test_session_scope.py:28–75` → `memory`

- Let code own identity generation while the model only adds text. Keep observation date explicit and avoid model-decided mutation verbs.
  → `memory`

- Store observations with time and degree-based amortization; new evidence may change confidence but not identity.
  → `memory`

## Avoided

- Do not run the main update, history write, and reference maintenance as successive calls with no intermediate recovery. The synchronous path updates the vector before history and entity links, so a later failure can leave partial state.
  `mem0/memory/main.py:2087–2114` → `memory`
