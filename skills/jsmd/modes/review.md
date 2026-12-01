# review

Produces findings on a diff, ranked by severity, at a rigor level from 1 (minimal) to 5 (maximum) that the user
picks.

## 1. Pick the level

If the user already gave one (`/jsmd review 4`), use it. Otherwise:

1. Read only the changed file list, the diff size, and the ticket or spec.
2. Rate each axis low, medium, or high risk, with one line of evidence:

   | Axis | Question | High risk looks like |
   |---|---|---|
   | Impact | Who is affected by this change? | All users, paying customers, other teams or jobs that read the data, external partners |
   | Reversibility | If it breaks, can we undo it fast without lasting damage? | Data migration, messages or payments sent, public contract changed |
   | Criticality | Is the changed code sensitive? | Auth, payments, personal data, security, concurrency core, infra |
   | Relevance | Does the change make sense and add value? | Unclear purpose, duplicates something, nobody asked for it |
   | Cost | Does it add running cost or slow anything down? | Hot path, new paid calls, N+1 queries, larger payloads |

3. Recommend exactly the level this rule gives: all low → 1; any medium → 3; any high → 4; two or more high → 5.
   Never adjust the recommendation yourself: a reason to go higher or lower is a separate line under the table,
   for the user to weigh. Doubtful relevance also goes
   at the top of the report as a question: should this ship at all?
4. Show this table with the recommended level marked and the axis ratings above it, and end the reply there. The
   review starts once the user picks.

   | Level | Adds |
   |---|---|
   | 1 Minimal | Read the diff once: obvious bugs, every criterion covered |
   | 2 Light | Documented standards; run the tests the diff touches |
   | 3 Standard | Read at the pinned sha with callers and tests; boundary questions; a failure scenario per finding |
   | 4 Strict | Runs twice, out of order, concurrently; duplicated rules in other layers or repos; cost and performance of the changed paths; a rollback step that works |
   | 5 Maximum | A second reviewer with fresh context (another agent or model) told to break it; full suite and benchmarks; security pass on sensitive paths; re-review after fixes |

Each level includes everything above it.

## 2. Review

1. Pin the target: record the sha under review and its base (`git merge-base <base-branch> <sha>`). The base
   branch is the `base` that `scripts/config.py git` prints, else the remote's default branch. Read at that sha
   (`git diff <base> <sha>`, `git show <sha>:<path>`), even if the branch moves.
   - Uncommitted work has no sha: review `git diff <base>` of the working tree, and report it as
     `working tree, not pinned`.
2. Collect what the chosen level needs: standards (AGENTS.md, CLAUDE.md, lint config, contributing docs, review-criteria files such as `REVIEW.md`), the
   spec's criteria, and from level 3, callers and tests.
3. Keep Standards findings (a documented rule broken, with its location) apart from Spec findings (a criterion
   missing or wrong, or work nobody asked for).
4. Boundary questions (level 3+): casing, null versus absent, unknown fields dropped silently, wrapped errors
   changing the status code, types written by hand on the other side.
5. Keep a candidate only if you can write its failure scenario: starting state or input → action → wrong result.
6. Report: the level and the axis ratings, the pinned sha, then findings by severity as `file:line` · defect in one
   sentence · scenario. If you wrote the diff, say so.

## Re-review

Diff the old sha against the new one. Mark every earlier finding fixed, still open, or refuted, with its current
location.

## Stop when

Every check of the chosen level is done or reported as skipped, and every finding has a location and a scenario.

Next: `pr`.
