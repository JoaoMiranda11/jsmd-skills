# llama-agents
https://github.com/run-llama/llama-agents @ 76ed8b6 · Licence: MIT.
Workflow runtime with a pure reducer over an event journal and explicit retry/reconciliation rules.

## Taken
- Preserve retry evidence before sleeping: record first attempt time, policy verdict, and chosen delay; on resume, use that record to preserve the original deadline even if retry policy changed. `packages/llama-index-workflows/src/workflows/runtime/control_loop/runner.py:296-351` → `implement`
- If retry policy itself fails, record that failure as a decision to stop instead of continuing without a policy. `packages/llama-index-workflows/src/workflows/runtime/control_loop/reduce.py:1004-1036` → `implement`
- Before repeating interrupted work, check the destination or receipt for external actions; broker deduplication covers its own deliveries, but not side effects outside the broker. `packages/llama-index-workflows/src/workflows/runtime/control_loop/reduce.py:395-415,557-584` → `implement`

## Avoided
- Do not apply current policy to an old execution without explicit uncertainty: fallback recalculates retry with the available policy, and policy parameters may have changed even when jitter seed is stable. `packages/llama-index-workflows/src/workflows/runtime/control_loop/reduce.py:1012-1029`
