# Review report

What `review` adds to its report: the severity scale for every review, and for a pull request the earlier threads,
the verdict, and how to post the review.

## Severity

| Level | Use when | Merge |
|---|---|---|
| `critical` | On a path users reach: a wrong result, data lost or exposed, or a contract others call broken | Blocks it |
| `high` | A wrong result on a rarer path, or a criterion of the spec missing or wrong | Fixed first, unless the user accepts it with a reason |
| `medium` | Limited reach, or a cheap workaround exists | May go to a follow-up ticket |
| `low` | A documented standard broken, with no wrong result yet | Never holds it alone |

When no finding is `critical`, say so in one line above the list. This scale rates findings; it is not the risk
class `implement` gives a ticket.

## Threads

1. Read every thread of the PR, from bots and people, with all pages:
   - `gh api graphql` on `pullRequest.reviewThreads` with `isResolved`, `isOutdated`, `path`, `line` and
     `originalLine` (`line` is null on an outdated thread), and `comments`, following `pageInfo.endCursor` until
     `hasNextPage` is false, for the threads and for each thread's comments;
   - the review bodies (`gh api --paginate repos/<owner>/<repo>/pulls/<n>/reviews`) and the conversation comments
     (`gh api --paginate repos/<owner>/<repo>/issues/<n>/comments`).
2. Number the threads that raise a defect `T1`, `T2`, in the order they were opened.
3. Check each at the pinned sha and print one line, as `## Re-review` does: `T<n>` · `fixed`, `open`, or
   `refuted` · current `file:line`. Resolved does not mean fixed. When the author replied, say whether the reply
   holds.
4. A candidate of yours that a thread already raised is not a new finding: point to the thread (`see T3`).

## Verdict

One line after the findings, for a PR only:

- `merge`: no `critical` or `high` finding, and every required check passes.
- `merge with caveats`: no `critical` finding, and each `high` finding accepted by the user with a reason; list
  them, and each failing or pending check, with what clears it. A `high` finding not accepted makes it
  `do not merge`.
- `do not merge`: a `critical` finding, or a required check failing because of the diff.

Under it: the state of each required check (`gh pr checks <n>`), a check failing for a reason outside the diff
(flaky, infra) named as such, and each section of the PR's template left empty.

## Post

For someone else's PR, after the report.

1. Propose posting only the `critical` and `high` findings; name by number the `medium` and `low` ones left out.
2. Right above the question, recap in at most five lines what the diff does, read from the diff, not from the PR's
   description.
3. Ask per finding: post, drop, or reply to a thread (`T<n>`). Show each comment as it will be posted. The plan is
   the one rule 7 asks for.
4. Anchor each comment with `line` and `side: RIGHT` on a line inside a hunk of the PR's diff, checked in
   `git diff <base>...<sha>` (or the `patch` of `gh api repos/<owner>/<repo>/pulls/<n>/files`): a line outside
   every hunk makes the API refuse the whole review. A finding with no such line goes in the review's body.
5. Before posting, compare the PR's head with the pinned sha. If it moved, stop: say so, pin again, and check the
   anchors again.
6. Post one review: `gh api repos/<owner>/<repo>/pulls/<n>/reviews` with `commit_id` set to the pinned sha, the
   new comments, and `event: COMMENT` unless the user picks another. A review cannot hold replies: post each reply
   to a thread on its own, to `.../pulls/<n>/comments/<first comment id>/replies`. The body and every comment start with one line saying an AI agent wrote it, in the thread's language
   (`Written by an AI agent.` in English).
7. After posting, list the review's comments (`gh api --paginate .../reviews/<id>/comments`) and each reply's
   thread, and match each to the plan. Report each one missing or on another line, with its link.
