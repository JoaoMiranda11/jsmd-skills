# agent-orchestrator
https://github.com/OrchestratorInc/agent-orchestrator @ 86e46e5 · Licence: Apache-2.0; package/product manifests and WakeLights/Codewhale/MiMo notices MIT; tray icon ISC with Feather MIT notice; DM Sans OFL-1.1; Docker Agent/Stakpak/Mastra notices Apache-2.0.
Agent orchestrator with review prompts, handoff notes, and lifecycle reactions over tracked state.

## Taken
- Review against the fixed delivered SHA: read the diff, callers, and tests from that commit instead of following the implementer's moving checkout. `backend/internal/review/prompt.go:25-45` → `review`
- Revalidate earlier findings on each new review commit and drop items that were fixed or refuted before publishing comments against the read SHA. `backend/internal/review/prompt.go:96-108` → `review`
- Build handoff by utility under space pressure: keep the latest turn as anchor, cut inherited conversation first, then older turns, part of the artifact list, and earlier recent turns; say where to find the full conversation. `backend/pkg/handoffnote/handoffnote.go:107-116,132-179` → `handoff`
- When CI and review alert at the same time, combine the notices into a single update and record which alerts were delivered so a partial failure leaves only the missing ones pending. `backend/internal/lifecycle/reactions.go:158-168` → `implement graph`, since removed; no mode uses it now

## Avoided
- Do not rely on alert deduplication as the only cycle limit: CI reaction uses `maxAttempts: 0` and includes the log in the signature, so a different log can reopen the reaction without a cap. `backend/internal/lifecycle/reactions.go:198-205,848-854,1062-1068`

## Not checked
- `private/ao-cloud` submodule and non-default branches/history were not inspected.
