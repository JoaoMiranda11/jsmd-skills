# Review levels

The levels `review` offers in `## 1` step 4.

| Level | Adds |
|---|---|
| 1 Minimal | Read the diff once: obvious bugs, every criterion covered |
| 2 Light | Documented standards; run the tests the diff touches |
| 3 Standard | Read at the pinned sha with callers and tests; boundary questions; a failure scenario per finding |
| 4 Strict | Runs twice, out of order, concurrently; duplicated rules in other layers or repos; cost and performance of the changed paths; a rollback step that works |
| 5 Maximum | The panel (`## panel`): reviewers in roles with fresh context, and a refuter for each finding; full suite and benchmarks; re-review after fixes |
