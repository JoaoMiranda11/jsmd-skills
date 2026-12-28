# Review levels

The axes `review` rates in `## 1` step 2, the level step 3 recommends, and the loosened checks of `## 2` step 3. The
level table, the boundary questions, and the threat model are in `templates/review-depth.md`.

## Level

The level comes from the axis ratings and the size of the diff, never from the ratings alone. Size leaves out
lockfiles, vendored code, generated or binary assets, and test files: `small` is at most 50 changed lines in at most 3
files, `large` is over 400 changed lines or over 10 files, and anything between is `medium`. Uncommitted work counts
the lines of its untracked files too. When only a class is known (`implement`), read `trivial` as all low, `standard`
as any medium, and `critical` as one high, or as two or more when that many axes were rated high.

| Axis ratings | small | medium | large |
|---|---|---|---|
| All low | 1 | 1 | 2 |
| Any medium, none high | 2 | 3 | 3 |
| One high | 4 | 4 | 4 |
| Two or more high | 4 | 5 | 5 |

Size never switches off the security-review step: it runs at levels 4 and 5, and at any level when Criticality is
medium or high.

## Loosened checks

At every level, find each hunk that makes a test or check weaker: a threshold or tolerance widened, a case or
assertion removed, an expected value replaced by what the code now returns, a test skipped or marked expected to
fail, a lint rule or CI step turned off or made non-blocking.

- Ask whether it silences the failure the check was written to catch. Read the reason in the diff, its commit
  messages, or the PR's description.
- No reason stated there: a finding at that line, naming what the check caught before.
- A reason stated: one line asking the user to confirm it. Never accept it yourself.

## Axes

Rate each axis by what the changed lines do, never by where the file lives:

- `low`: nothing a user, a caller, or a stored record can tell apart. The wording of a message, a comment, or a log
  line; a rename of a name nothing outside the diff reads; a test.
- `medium`: behaviour changes, with limited reach, and a revert undoes it.
- `high`: a named effect that is wide or lasting. The lines change what the code checks, grants, charges, deletes,
  keeps, sends outside, exposes, or locks, for most users or past what a revert undoes. Which data a log line or a
  message carries counts as exposing; its wording does not.
- A dependency or runtime bump is rated by what the dependency does; a renamed column, public field, or environment
  variable by who reads it.

Criticality is rated on two questions, in this order:

1. Do the changed lines decide, handle, or reach something its row below names, or match a security row of
   `templates/security-review.md`'s "The diff touches" table? No: `low`, however much behaviour changes; the other
   axes carry that. Read that table (down to section A) only when the row below does not already answer and the
   lines touch an outside boundary, integration, browser code, config, log, or other security surface. In doubt, yes.
2. Yes: the scale above. A behaviour change there is `medium` at least, however small the diff.

An axis rated medium or high carries one line of evidence naming that effect; `low` needs none.

| Axis | Question | High risk looks like |
|---|---|---|
| Impact | Who is affected by this change? | All users, paying customers, other teams or jobs that read the data, external partners |
| Reversibility | If it breaks, can we undo it fast without lasting damage? | Data migration, messages or payments sent, public contract changed |
| Criticality | Is the changed code sensitive? | Auth, payments, personal data, infra, concurrency core, or security — such as a secret, a permission, a new way in, a security or abuse control (rate limit, client IP, CORS, CSP, allowlist, lockout, or bypass), a new or changed dependency or runtime, outside input that reaches a query, a command, a file path, a template, a parser, an outbound call, or a redirect, or browser HTML, a script, or a cross-window message |
| Relevance | Does the change make sense and add value? | Unclear purpose, duplicates something, nobody asked for it |
| Cost | Does it add running cost or slow anything down? A speed number cited for it: check it with `templates/number-check.md` | Hot path, new paid calls, N+1 queries, larger payloads |
