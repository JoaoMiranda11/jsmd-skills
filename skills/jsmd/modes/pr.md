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
   - Sequence-numbered files, such as migrations: a number the base already uses, one below the base's highest, or
     two files with one number inside the branch.
   - PRs merged into the base since the merge base that touch the same item or files: is this branch still needed,
     whole or in part?
   - With a problem, report the blockers and stop; write the body once the user says to go on, with the
     blockers still open listed above it.
   - Run this step again before each push to a branch with an open PR, and whenever its base moves.
2. Check whether the branch was reviewed (a `review` in this conversation or a review on its PR). If not, write the
   body anyway and open Evidence with `Not reviewed yet.`
3. Look for other open PRs for the same item: by its id, and by the files the branch changes, bots' PRs included.
   For each, compare both against the item's criteria, not their size: what each has more or less, and whether
   they collide. Recommend one and wait; closing a PR or telling its author is the user's call.
   - Without the host's CLI, fetch the PR heads (on GitHub, `+refs/pull/*/head:refs/remotes/origin/pr/*`) and
     search their commit messages and files. Whether each is open, its reviews, and its checks go under "not read".
4. If the repo has a pull request template (for example `.github/pull_request_template.md`), fill it and fit the
   three sections below inside it. Otherwise use `templates/pr.md`.
5. **Summary**: the smallest visual that makes the point. Pick one: call tree, file tree, short pseudo-code,
   trimmed diff, or a diagram if the host renders it. A reader should get the change without opening the diff.
6. **Evidence**: before and after. The test that failed and now passes, the command with its output, or a
   screenshot path with how it was taken. "Tests are green" alone is not evidence.
   A performance number goes through `templates/number-check.md`: state its verdict, and do not claim an
   `inconclusive` one.
7. **Merge danger**:
   - One-way or two-way door, and why. Label this as the author's view and invite the reviewer to challenge it.
   - Blast radius: who and what breaks if it is wrong.
   - Order, when the PR is one of a sequence: its place in it, and what must be merged, deployed, or synced
     first, as the tickets' `deployed to` blockers say.
   - What to watch after deploy, and the rollback step.
8. If the diff is too big to review, say so in the body and propose how to split it.
9. End the body with `Describes <short sha>` on a line of its own, below any template and above any footer the repo
   or harness requires, such as an attribution line. When the branch moves past that sha, the body is stale: write
   it again and say what changed. Keep the body to about one screen; move detail into a `<details>` block.
10. When the user opens PRs in a browser, give the host's compare URL with the title filled in, and the body as a
    file in the system temp dir, never in the repo: a long body in the URL gets cut. When `scripts/config.py
    backlog` shows a file as `ours`, ask in one line whether to record pasting an updated body into an open PR with
    `need` (`modes/backlog.md`); with `conduct.offer: suggest`, name `/jsmd backlog need`
    instead; do it without asking only when `conduct.start` lists `backlog`.

## Stop when

The body has Summary, Evidence, and Merge danger in that order, and reads without the diff.

Next: `watch` once it is deployed, or `validate` first when the ticket names an environment for acceptance before
the merge.
