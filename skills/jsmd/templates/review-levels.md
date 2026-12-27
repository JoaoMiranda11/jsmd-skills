# Review levels

The axes `review` rates in `## 1` step 2, the level step 3 recommends, the levels it offers in step 4, the loosened
checks of `## 2` step 3, the boundary questions of `## 2` step 4, and the threat model `## security-review` step 1
reads.

## Levels

| Level | Adds |
|---|---|
| 1 Minimal | Read the diff once: obvious bugs, every criterion covered |
| 2 Light | Documented standards; run the tests the diff touches |
| 3 Standard | Read callers and tests; boundary questions; a failure scenario per defect |
| 4 Strict | Runs twice, out of order, concurrently; duplicated rules in other layers or repos; cost and performance of the changed paths; a rollback step that works |
| 5 Maximum | The panel (`## panel`): reviewers in roles, one given the item's context, as many as the diff calls for, and refuters for the findings; full suite and benchmarks; re-review after fixes |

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

## Boundary questions

From level 3, ask each one the diff reaches:

- Casing, null versus absent, unknown fields dropped silently, wrapped errors changing the status code, types
  written by hand on the other side.
- An integration built against a mock: ask for a recorded real response or a contract test; else, unverified.
- A setting written by a replace call (PUT, apply of a whole file) drops every field it does not send: ask for
  read, merge, write, with a diff before and after. A rerun that can weaken a stronger value is not idempotent.
- Each new or changed environment variable or flag: read its deployed values where they are kept (infra files at
  the deployed sha through `scripts/deployed.py`, or the platform's settings when the user can read them); report
  a value you could not read as unverified. For a renamed one, check the old name is no longer set.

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

An axis rated medium or high carries one line of evidence naming that effect; `low` needs none.

| Axis | Question | High risk looks like |
|---|---|---|
| Impact | Who is affected by this change? | All users, paying customers, other teams or jobs that read the data, external partners |
| Reversibility | If it breaks, can we undo it fast without lasting damage? | Data migration, messages or payments sent, public contract changed |
| Criticality | Is the changed code sensitive? | Auth, payments, personal data, security, concurrency core, infra |
| Relevance | Does the change make sense and add value? | Unclear purpose, duplicates something, nobody asked for it |
| Cost | Does it add running cost or slow anything down? A speed number cited for it: check it with `templates/number-check.md` | Hot path, new paid calls, N+1 queries, larger payloads |

## Threat model

A threat model says what the project defends against and which risks it accepts. Find it with `git ls-tree -r
--full-tree --name-only <sha> | grep -iE 'security|threat'`, or by the name AGENTS.md or CLAUDE.md gives it at that
sha. `<sha>` is the comparison branch's tip; in a whole-repository review, the pinned target, or, when it is not
pinned, search the working tree instead. A `SECURITY.md` that only says how to report a vulnerability is not one: judge
as without a model.

- Read it at that sha, never from the diff: a change is not judged by a model it loosens. A diff that adds or edits a
  model gets one line asking the user to confirm it.
- Check what it defends even when no row of the checklist's table matches.
- A candidate that falls wholly inside a risk it accepts is not a finding, not even a minor one: it stays out of the
  findings list and of any findings tool. Another actor, other data, or a wider reach than the accepted risk names
  keeps it a finding, and so does a doubt.
- It never lowers an axis rating or the review level.
- Before the section lines of step 5, write `Threat model: <path@sha | none>`, then one line per accepted candidate:
  `Accepted by <model path>:<line>: <file:line> · <the candidate>`.
