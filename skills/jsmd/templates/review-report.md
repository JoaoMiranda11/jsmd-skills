# Review report

What `review` adds to its report: the order of its lines and the findings' format, the severity scale for every
review, the safety line at levels 4 and 5, and for a pull request the earlier threads, the verdict, and how to post
the review.

## Findings

The level, the size when `## 1` took it, and the axis ratings of `## 2` step 9 share one line, with evidence only for
an axis not rated low. Called from `implement` step 7, leave the ratings out unless that step changed them. After that
line and the pinned sha:

1. At levels 4 and 5 the `Safety rests on` line (§ Safety).
2. The findings by severity, security-review ones included, numbered from 1, one line each: `file:line` · severity ·
   defect in one sentence · scenario (level 3+ defect), what goes wrong (level 1-2 defect), or the rule or criterion
   broken. If you wrote the diff, say so.
3. The security-review result.
4. For a PR, the verdict (§ Verdict).

## Severity

| Level | Use when | Merge |
|---|---|---|
| `critical` | On a path users reach: a wrong result, data lost or exposed, or a contract others call broken | Blocks it |
| `high` | A wrong result on a rarer path, or a criterion of the spec missing or wrong | Fixed first, unless the user accepts it with a reason |
| `medium` | Limited reach, or a cheap workaround exists | May go to a follow-up ticket |
| `low` | A documented standard broken, with no wrong result yet | Never holds it alone |

When no finding is `critical`, say so in one line above the list. This scale rates findings; it is not the risk
class `implement` gives a ticket.

## Safety

At levels 4 and 5, one line above the findings: `Safety rests on: <fact> · <rung> · <proof>`. The fact is the single
claim the change needs to be safe (a caller never passes null, no other reader parses this column). The rung says
how you know it: `asserted` (stated, not checked), `cited` (a `path:line`), `traced` (every step read), `ran` (a
script you ran against the real code), or `reproduced` (seen in the running system). The proof is that citation,
script, or output; below `ran`, keep it and add `unproven`. Follow the data out of the code as well: serialized
payloads, database fields, config flags, readers in other languages. An `unproven` fact in a change rated high on
any axis is also a finding of severity `high`.

## Threads

1. Read every thread of the PR, from bots and people, with all pages:
   - `gh api graphql` on `pullRequest.reviewThreads` with `isResolved`, `isOutdated`, `path`, `line` and
     `originalLine` (`line` is null on an outdated thread), and `comments`, following `pageInfo.endCursor` until
     `hasNextPage` is false, for the threads and for each thread's comments;
   - the review bodies (`gh api --paginate repos/<owner>/<repo>/pulls/<n>/reviews`) and the conversation comments
     (`gh api --paginate repos/<owner>/<repo>/issues/<n>/comments`).
2. Number each defect a thread raises `T1`, `T2`, in the order they were opened; a review body or comment that
   raises two defects gets two numbers.
3. Check each at the pinned sha and print one line, as `## Re-review` does: `T<n>` · `fixed`, `open`, or
   `refuted` · current `file:line` · for an `open` one, its severity on the scale above. Resolved does not mean
   fixed. When the author replied, say whether the reply holds.
4. A candidate of yours that a thread already raised is not a new finding: point to the thread (`see T3`). An
   `open` thread counts in the verdict at its severity, like a finding.

## Re-review

One line per earlier finding, in the earlier report's numbering, never grouped by theme: number · `fixed`, `open`,
or `refuted` · current `file:line` (for `fixed`, the line of the fix). The count of lines equals the count of
earlier findings. Findings the fix diff introduces come after, numbered on from the last.

## Verdict

One line after the findings, for a PR only. A finding here includes each `open` thread, at its severity:

- `merge`: no `critical` or `high` finding, every required check passes, and the review ran whole: every check of
  the chosen level ran, none reported skipped, and at level 5 or in `review`'s `## panel` every role answered.
- `merge with caveats`: no `critical` finding, no required check failing because of the diff, and each `high` finding
  accepted by the user with a reason; list them, and each failing or pending check, with what clears it. A `high`
  finding not accepted makes it `do not merge`. A review that did not run whole is at best this verdict: name on
  the verdict line each check of the level that did not run and each panel role that failed or gave no answer (the
  ones `templates/review-panel.md` step 7 lists last), never only below it.
- `do not merge`: a `critical` finding, or a required check failing because of the diff.

Under it: the state of each required check (`gh pr checks <n> --required`), a check failing for a reason outside
the diff (flaky, infra) named as such, and each section of the PR's template left empty.

## Post

For someone else's PR, after the report.

1. Propose posting only the `critical` and `high` findings; name by number the `medium` and `low` ones left out.
2. Right above the question, recap in at most five lines what the diff does, read from the diff, not from the PR's
   description.
3. Ask per finding: post, drop, or reply to a thread (`T<n>`). Show each comment as it will be posted. The plan is
   the one rule 7 asks for. When the user picks nothing, post nothing and say so.
4. Anchor each comment with `line` and `side: RIGHT` on a line inside a hunk of the PR's diff, checked in
   `git diff <base>...<sha>` (or the `patch` of `gh api repos/<owner>/<repo>/pulls/<n>/files`): a line outside
   every hunk makes the API refuse the whole review. A finding with no such line goes in the review's body.
5. Before posting, compare the PR's head with the pinned sha. If it moved, stop: say so, pin the new head, check
   each finding again at the new head, starting from what `git diff <old sha> <new sha>` changed (a fix may sit in
   a caller), and check the anchors again.
6. Post one review: `gh api repos/<owner>/<repo>/pulls/<n>/reviews` with `commit_id` set to the pinned sha, the
   new comments, and `event: COMMENT` unless the user picks another. A review cannot hold replies: post each reply
   to a thread of review comments on its own, to `.../pulls/<n>/comments/<first comment id>/replies`. A defect
   raised in a review body or a conversation comment has no reply endpoint: answer it in the review's body, with
   its `T<n>` and link. The body and every comment start with one line saying an AI agent wrote it, in the
   thread's language (`Written by an AI agent.` in English).
7. After posting, list the review's comments (`gh api --paginate .../reviews/<id>/comments`) and each reply's
   thread, and match each to the plan. Report each one missing or on another line, with its link.
