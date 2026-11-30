# pr

Produces the body of a pull request. Does not create branches, push, or open the PR.

## Steps

1. Check whether the branch was reviewed (a `review` in this conversation or a review on its PR). If not, write the
   body anyway, open Evidence with `Not reviewed yet.`, and suggest `/jsmd review` in one line after it.
2. If the repo has a pull request template (for example `.github/pull_request_template.md`), fill it and fit the
   three sections below inside it. Otherwise use `templates/pr.md`.
3. **Summary**: the smallest visual that makes the point. Pick one: call tree, file tree, short pseudo-code,
   trimmed diff, or a diagram if the host renders it. A reader should get the change without opening the diff.
4. **Evidence**: before and after. The test that failed and now passes, the command with its output, or a
   screenshot path with how it was taken. "Tests are green" alone is not evidence.
5. **Merge danger**:
   - One-way or two-way door, and why. Label this as the author's view and invite the reviewer to challenge it.
   - Blast radius: who and what breaks if it is wrong.
   - What to watch after deploy, and the rollback step.
6. If the diff is too big to review, say so in the body and propose how to split it.

## Stop when

The body has Summary, Evidence, and Merge danger in that order, and reads without the diff.

Next: `watch` once it is deployed, or `validate` first when the ticket names an environment for acceptance before
the merge.
