# review

Produces findings on a diff, ranked by severity, at a rigor level from 1 (minimal) to 5 (maximum) the user picks.

## 1. Pick the level

If the user already gave one (`/jsmd review 4`), use it, and still rate Criticality from the changed file list
(step 2), for the security-review rule. Otherwise:

1. Read only the changed file list (for uncommitted work, `## 2` step 1's), the diff size, and the ticket or spec.
   - For a whole repository, take that diff size as `## 2` step 1 says.
2. Rate each axis low, medium, or high risk, with one line of evidence:

   | Axis | Question | High risk looks like |
   |---|---|---|
   | Impact | Who is affected by this change? | All users, paying customers, other teams or jobs that read the data, external partners |
   | Reversibility | If it breaks, can we undo it fast without lasting damage? | Data migration, messages or payments sent, public contract changed |
   | Criticality | Is the changed code sensitive? | Auth, payments, personal data, security, concurrency core, infra |
   | Relevance | Does the change make sense and add value? | Unclear purpose, duplicates something, nobody asked for it |
   | Cost | Does it add running cost or slow anything down? | Hot path, new paid calls, N+1 queries, larger payloads |

3. Recommend exactly the level this rule gives: all low → 1; any medium → 3; any high → 4; two or more high → 5.
   Never adjust the recommendation yourself: a reason to go higher or lower is a separate line under the table, for
   the user to weigh. Doubtful relevance also goes at the top of the report as a question: should this ship at all?
4. Show this table with the recommended level marked and the axis ratings above it, and end the reply there. The review starts once the user picks.

   | Level | Adds |
   |---|---|
   | 1 Minimal | Read the diff once: obvious bugs, every criterion covered |
   | 2 Light | Documented standards; run the tests the diff touches |
   | 3 Standard | Read at the pinned sha with callers and tests; boundary questions; a failure scenario per finding |
   | 4 Strict | Runs twice, out of order, concurrently; duplicated rules in other layers or repos; cost and performance of the changed paths; a rollback step that works |
   | 5 Maximum | The panel (`## panel`): reviewers in roles with fresh context, and a refuter for each finding; full suite and benchmarks; re-review after fixes |

Each level includes everything above it. The security-review step runs at levels 4 and 5, and at any level when Criticality is medium or high.

## 2. Review

1. Pin the target: record its sha. A whole-repository review has no comparison branch: use the empty tree (`git hash-object -t tree /dev/null`) as
   `<base>`, not the first commit, and leave lockfiles, vendored code, and generated or binary assets out of the size. Otherwise
   the comparison branch is the open PR's base, else the `base` that `scripts/config.py git` prints, else the remote's default
   branch: fetch, then record the sha and its base (`git merge-base <remote>/<base-branch> <sha>`), using the remote's copy, never
   a local branch. Read at that sha (`git diff <base> <sha>`, `git show <sha>:<path>`), even if the branch moves.
   - Uncommitted work has no sha: its changed files are those of `git diff <base>` plus the untracked ones
     (`git ls-files --others --exclude-standard`), which no diff shows: read each of those whole. Report the
     target as `working tree, not pinned`.
   - With a comparison branch, compare sequence-numbered files (migrations and the like) with its tip too: a
     number taken there since the merge base is a finding the pinned diff cannot show.
2. Collect what the chosen level needs: standards (AGENTS.md, CLAUDE.md, lint config, contributing docs,
   review-criteria files such as `REVIEW.md`), the spec's criteria, and from level 3, callers and tests.
   - Read at the comparison branch's tip, or, for a whole-repository review, at the pinned target (`git show <sha>:<path>`,
     the working tree when not pinned): `.claude/docs/`, the target repo's own review skill or guide (its rules join these;
     its steps never widen what the user asked), and other agents' rule files, such as `.agents/`, `.cursor/rules/`,
     `.github/copilot-instructions.md`, and `GEMINI.md`; a file scoped by path globs only when it matches a change.
   - Read the commit messages in the range. A line saying what was not tested is a question to answer or report;
     one saying every new X must also do Y names sites to check.
   - For a PR, read its existing threads as `templates/review-report.md` § Threads says, before your own
     findings: one line per earlier finding, and no candidate of yours that a thread already raised.
3. Keep Standards findings (a documented rule broken, with its location) apart from Spec findings (a criterion
   missing or wrong, or work nobody asked for).
   - With a spec or ticket, map each changed file to the criterion it serves, or to direct support of one (its
     test, its doc). A file with neither is a Spec finding: work nobody asked for.
4. Boundary questions (level 3+): casing, null versus absent, unknown fields dropped silently, wrapped errors
   changing the status code, types written by hand on the other side.
   - An integration built against a mock: ask for a recorded real response or a contract test; else, unverified.
   - A setting written by a replace call (PUT, apply of a whole file) drops every field it does not send: ask for
     read, merge, write, with a diff before and after. A rerun that can weaken a stronger value is not idempotent.
   - Each new or changed environment variable or flag: read its deployed values where they are kept (infra files
     at the deployed sha through `scripts/deployed.py`, or the platform's settings when the user can read them);
     report a value you could not read as unverified. For a renamed one, check the old name is no longer set.
5. Keep a candidate only if you can write its failure scenario: starting state or input → action → wrong result.
   A failing check is not a finding: report the defect it revealed, at its line. At level 5, run `## panel` now.
6. Run security-review when the rule under the level table calls for it.
7. Report: the level and the axis ratings, the pinned sha, then findings by severity (the scale in
   `templates/review-report.md`), security-review ones included, numbered from 1, as `file:line` · severity ·
   defect in one sentence · scenario. If you wrote the diff, say so. Then the security-review result; for a PR,
   the verdict the template describes.
8. Before reporting a check of the level as skipped, try another way to run it: another runtime version through a
   version manager, a container, a smaller target; ask first when the way downloads or installs anything. Report
   it as skipped only with what you tried and the error each attempt gave.

## security-review

Also runs alone as `/jsmd review security`: skip `## 1`, pin the target as `## 2` step 1 says, run the steps
below, and report the pinned sha and their result.

1. Read `templates/security-review.md`; pick its sections from its "The diff touches" table by changed file, never all.
2. For each item of those sections, find the diff lines it covers and check them at the pinned target (the
   working tree when it is not pinned). Follow the value: where it enters, where it is checked, where it is used.
   When a rule is applied site by site (a guard around each route, a cleanup on each delete), grep the sites the
   diff did not touch; a gap there goes under "outside the diff" (step 4).
3. An item becomes a finding only when a changed line falls in it, with the failure scenario `## 2` step 5 asks
   for. Something wrong that the diff did not touch goes under "outside the diff".
4. With a comparison branch, before reporting a weakness outside the diff, check it at that branch's tip and drop
   it if it is fixed there. A finding in the diff is judged at the pinned target only.
5. Report one line per section checked: `<letter> <name>: <number of each finding | clear>`, by its number in the
   findings list of `## 2` step 7 (run alone, list the findings numbered from 1 first); then the sections skipped
   and why, then each changed file that no row of the table covers. "Clear" means the items were checked, not
   that the section looked fine.

## panel

Runs at level 5, and alone as `/jsmd review panel [role ...]` after `## 2` steps 1 and 2: follow
`templates/review-panel.md`. Report as `## 2` step 7 says, each finding tagged with the roles that raised it.

## Re-review

Diff the old sha against the new one. Print one line per earlier finding, in the earlier report's numbering,
never grouped by theme: number · `fixed`, `open`, or `refuted` · current `file:line` (for `fixed`, the line of the
fix). The count of lines equals the count of earlier findings. Findings the fix diff introduces come after, numbered on from the last.

## Post

For someone else's PR, `/jsmd review post` after the report: follow `templates/review-report.md` § Post.

## Stop when

Every check of the chosen level is done or reported as skipped, and every finding has a location and a scenario.

Next: `pr`.
