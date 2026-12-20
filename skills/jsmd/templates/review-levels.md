# Review levels

The axes `review` rates in `## 1` step 2, the levels it offers in step 4, and the boundary questions of `## 2`
step 4.

## Levels

| Level | Adds |
|---|---|
| 1 Minimal | Read the diff once: obvious bugs, every criterion covered |
| 2 Light | Documented standards; run the tests the diff touches |
| 3 Standard | Read callers and tests; boundary questions; a failure scenario per defect |
| 4 Strict | Runs twice, out of order, concurrently; duplicated rules in other layers or repos; cost and performance of the changed paths; a rollback step that works |
| 5 Maximum | The panel (`## panel`): reviewers in roles with fresh context, and a refuter for each finding; full suite and benchmarks; re-review after fixes |

## Axes

Rate each axis low, medium, or high risk, with one line of evidence:

| Axis | Question | High risk looks like |
|---|---|---|
| Impact | Who is affected by this change? | All users, paying customers, other teams or jobs that read the data, external partners |
| Reversibility | If it breaks, can we undo it fast without lasting damage? | Data migration, messages or payments sent, public contract changed |
| Criticality | Is the changed code sensitive? | Auth, payments, personal data, security, concurrency core, infra |
| Relevance | Does the change make sense and add value? | Unclear purpose, duplicates something, nobody asked for it |
| Cost | Does it add running cost or slow anything down? | Hot path, new paid calls, N+1 queries, larger payloads |

## Boundary questions

From level 3, ask each of these of the diff:

- Casing, null versus absent, unknown fields dropped silently, wrapped errors changing the status code, types written
  by hand on the other side.
- At every limit the change sets or reads (a size, a count, a date, an amount, a rate), try the value just below,
  at, and just above it, and zero, a negative, and a fraction where the type allows. Judge each result against the
  rule the code itself applies, not only against the ticket's examples.
- The load: one caller running a script, or many users and processes at once, from the README, the deploy config,
  or the ticket. Judge races between a check and a write, a query per item, lists that only grow, and state kept per
  process against that load, and name it in the report.
- An integration built against a mock: ask for a recorded real response or a contract test; else, unverified.
- A setting written by a replace call (PUT, apply of a whole file) drops every field it does not send: ask for read,
  merge, write, with a diff before and after. A rerun that can weaken a stronger value is not idempotent.
- Each new or changed environment variable or flag: read its deployed values where they are kept (infra files at the
  deployed sha through `scripts/deployed.py`, or the platform's settings when the user can read them); report a value
  you could not read as unverified. For a renamed one, check the old name is no longer set.
