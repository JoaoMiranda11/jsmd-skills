# Review levels

The axes `review` rates in `## 1` step 2, and the levels it offers in step 4.

## Levels

| Level | Adds |
|---|---|
| 1 Minimal | Read the diff once: obvious bugs, every criterion covered |
| 2 Light | Documented standards; run the tests the diff touches |
| 3 Standard | Read callers and tests; boundary questions; a failure scenario per defect |
| 4 Strict | Runs twice, out of order, concurrently; duplicated rules in other layers or repos; cost and performance of the changed paths; a rollback step that works |
| 5 Maximum | The panel (`## panel`): reviewers in roles, one given the item's context, and a refuter for each finding; full suite and benchmarks; re-review after fixes |

## Axes

Rate each axis low, medium, or high risk, with one line of evidence:

| Axis | Question | High risk looks like |
|---|---|---|
| Impact | Who is affected by this change? | All users, paying customers, other teams or jobs that read the data, external partners |
| Reversibility | If it breaks, can we undo it fast without lasting damage? | Data migration, messages or payments sent, public contract changed |
| Criticality | Is the changed code sensitive? | Auth, payments, personal data, security, concurrency core, infra |
| Relevance | Does the change make sense and add value? | Unclear purpose, duplicates something, nobody asked for it |
| Cost | Does it add running cost or slow anything down? A speed number cited for it: check it with `templates/number-check.md` | Hot path, new paid calls, N+1 queries, larger payloads |
