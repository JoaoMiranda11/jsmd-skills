# pr

Produces the body of a pull request. Does not create branches, push, or open the PR.

## Steps

1. Pre-flight: check the branch against its base before writing. The base is the open PR's own base when there
   is one (its remote and branch, such as `upstream/release` for a PR from a fork), else the `base` that
   `scripts/config.py git` prints, else the remote's default branch. Fetch first and compare with the remote's
   copy (`<remote>/<base>`), never a local branch.
   - Commits not pushed, and whether the remote branch diverged (a rebase that will need a force push).
   - Conflicts: `git merge-tree --write-tree <remote>/<base> HEAD` (git 2.38 or later; otherwise say conflicts were
     not checked).
   - Files the base changed since the merge base that the branch changes too.
   - Sequence-numbered files, such as migrations: a number the base already uses, or one below the base's highest.
   - Report each problem above the body as a blocker, and write the body only when the user says to go on.
2. Check whether the branch was reviewed (a `review` in this conversation or a review on its PR). If not, write the
   body anyway and open Evidence with `Not reviewed yet.`
3. Look for other open PRs for the same item: by its id, and by the files the branch changes, bots' PRs included.
   For each, compare both against the item's criteria, not their size: what each has more or less, and whether
   they collide. Recommend one and wait; closing a PR or telling its author is the user's call.
4. If the repo has a pull request template (for example `.github/pull_request_template.md`), fill it and fit the
   three sections below inside it. Otherwise use `templates/pr.md`.
5. **Summary**: the smallest visual that makes the point. Pick one: call tree, file tree, short pseudo-code,
   trimmed diff, or a diagram if the host renders it. A reader should get the change without opening the diff.
6. **Evidence**: before and after. The test that failed and now passes, the command with its output, or a
   screenshot path with how it was taken. "Tests are green" alone is not evidence.
7. **Merge danger**:
   - One-way or two-way door, and why. Label this as the author's view and invite the reviewer to challenge it.
   - Blast radius: who and what breaks if it is wrong.
   - What to watch after deploy, and the rollback step.
8. If the diff is too big to review, say so in the body and propose how to split it.

## Stop when

The body has Summary, Evidence, and Merge danger in that order, and reads without the diff.

Next: `watch` once it is deployed, or `validate` first when the ticket names an environment for acceptance before
the merge.
