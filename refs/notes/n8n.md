# n8n
https://github.com/n8n-io/n8n @ 38e96d4 · Licence: Sustainable Use 1.0 (idea only); .ee sources under n8n Enterprise License; third-party notices include MIT, ISC, Apache-2.0, OFL-1.1.

n8n is a workflow automation platform.

## Taken
Idea only: no code or text from this repository is used.

- Preserve operation identity when retrying an idempotent POST. Reuse the same key and request; distinguish recoverable success, request in progress, and key reuse with different content.
  `packages/cli/src/public-api/idempotency-key.service.ts:16–49`, `packages/cli/src/idempotency/idempotency.middleware.ts:69–83` → `implement`

- Invalidate test evidence together with the changed dependency. Clean run data from the changed node and returned children, check auxiliary subnodes, and discard results outside the partial slice.
  `packages/core/src/execution-engine/partial-execution-utils/clean-run-data.ts:12–48` → `implement`

- Keep model calls as tool-call requests validated by the harness; the model proposes `{tool, args}`, and code validates against the catalog.
  → `implement`

- Pin outputs when testing part of a workflow so that a routine can run without network or keys.
  → `implement`

## Avoided

- Do not treat a `500` as proof that a POST can be repeated safely. The described handler writes before failing and admits that repeating the same key can create another resource.
  `packages/cli/docs/adr/ADR-20261005-replay-the-first-public-api-response-for-an-idempotency-key.md:21–31`, `packages/cli/docs/adr/ADR-20261005-replay-the-first-public-api-response-for-an-idempotency-key.md:70–83` → `implement`
