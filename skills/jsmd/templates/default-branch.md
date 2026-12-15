# Default branch

How `implement` step 6 finds the base when the settings give none, and brings a new worktree to its base.

## Default branch

Start from the tip of the local default branch:

1. Get `<name>` from `git symbolic-ref --short refs/remotes/<remote>/HEAD` (strip the remote prefix; `<remote>` is
   the branch's upstream remote, else `origin`). When that ref is missing, take `<name>` from
   `ref: refs/heads/<name>` in `git ls-remote --symref <remote> HEAD`.
2. Start from `refs/heads/<name>` only when it exists locally (`git show-ref --verify --quiet refs/heads/<name>`),
   whichever path gave `<name>`; otherwise ask.
3. Only when `git rev-list --count <remote-default>..<local-default>` is above 0 (`<remote-default>` is
   `refs/remotes/<remote>/<name>`, `<local-default>` is `refs/heads/<name>`), warn that the PR will carry those
   commits unless they are pushed first. When that count cannot be read, ask.

## Worktree base

Before the first edit in a worktree made for this run (HEAD detached or on the branch step 6 named):

1. Resolve `<base-sha>` with `git rev-parse <base>`. `<base>` is the base step 6 starts from; for a `go-on` worker
   it is the `base` its brief names, never the default branch.
2. When `git merge-base --is-ancestor <base-sha> HEAD` holds, there is nothing to do.
3. When `git merge-base --is-ancestor HEAD <base-sha>` holds, fast-forward with
   `git merge --ff-only --no-overwrite-ignore <base-sha>`.
4. When neither holds, or git refuses, stop and ask.

A harness-made worktree may start from the remote's tip, so run this check.
