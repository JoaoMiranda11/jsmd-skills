# graphiti
https://github.com/getzep/graphiti @ 38eef1e · Licence: Apache-2.0; MCP server follows the same root license.
Graph-based memory service focused on ingestion phases and persistent resumable operations.

## Taken
- Close the change proposal before the first graph write: reconcile with intermediate changes and persist the final set so a crash resumes the saved plan without asking the model for another one. `graphiti_core/ingestion/phases.py:1606-1675` → `memory`
- Invalidate authority from stale executions: when an expired grant is recovered, increment the SQLite generation and reuse the saved proposal; confirm the current generation before registering progress. `graphiti_core/ingestion/sqlite_state_store.py:240-250,344-383,404-428` → `memory`

## Avoided
- Do not record an invalid date only in the debug log and continue with the previous or missing temporal edge limit; surface parsing failure where the fact is reviewed. `graphiti_core/utils/maintenance/temporal_edge_utils.py:74-96`
