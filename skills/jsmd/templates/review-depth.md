# Review depth

What `modes/review.md` reads and `implement`'s light review does not: the levels `## 1` step 4 offers, the boundary
questions of `## 2` step 4, and the threat model `## security-review` step 1 reads.

## Levels

| Level | Adds |
|---|---|
| 1 Minimal | Read the diff once: obvious bugs, every criterion covered |
| 2 Light | Documented standards; run the tests the diff touches |
| 3 Standard | Read callers and tests; boundary questions; a failure scenario per defect |
| 4 Strict | Runs twice, out of order, concurrently; duplicated rules in other layers or repos; cost and performance of the changed paths; a rollback step that works |
| 5 Maximum | The panel (`## panel`): reviewers in roles, one given the item's context, as many as the diff calls for, and refuters for the findings; full suite and benchmarks; re-review after fixes |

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
