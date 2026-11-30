# langflow
https://github.com/langflow-ai/langflow @ 21381e5 · Licence: MIT; `src/langflow-stepflow` Apache-2.0; docs ColorModeToggle CSS has Facebook third-party notice MIT.
Flow-building and execution system with graph validation and checkpointing.

## Taken
- Validate the graph before credentials or execution: check structure, components, port types, and required inputs; return errors with the affected node and report missing credentials as an execution prerequisite. `src/backend/base/langflow/agentic/services/flow_static_validation.py:1-10,79-108` → shared rule 4
- In checkpoints, distinguish legitimate `null` from a serialization-discarded opaque value, and mark which derived output must be rebuilt before continuing. `src/lfx/src/lfx/graph/checkpoint/schema.py:122-139` → `memory`
- For incomplete built objects, discard the whole incomplete object and let the flow reconstruct it instead of carrying partial state. `src/lfx/src/lfx/graph/checkpoint/builder.py:22-32` → `memory`

## Avoided
- Do not declare that all components passed validation when the catalog failed: the supplemental check returns an empty error list if the registry is empty or unavailable. `src/backend/base/langflow/agentic/services/flow_static_validation.py:38-65,102-108`
