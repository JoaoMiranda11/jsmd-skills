# implement: cases

What `modes/implement.md` needs only in some cases: § Model in step 2, § Spike in step 4, the rest in step 6.

## Model

- Recommend the entry for the class from `scripts/config.py get dispatch.<class>`: model, effort, and notes
  such as harness flags.
- Show the ticket's `Model:` and `Effort:` beside it, when it has them; they never replace it on their own.

## Spike

No production code and no PR. The output is a short report: what was tried, what was learned,
options, and a recommendation. Its empty diff is no `Touches` deviation.

## Worktree

- When `git rev-parse --path-format=absolute --git-dir` differs from `git rev-parse --path-format=absolute
  --git-common-dir`, this session already runs in a linked worktree (a `lead` session's, a harness's): work there
  and create no worktree, even with `worktree_use: always`. Still name the branch and rename the current one to
  it, except inside a `go-on` worker, which keeps its branch.
- Before the first edit in a worktree made for this run, follow § Worktree base.

## Worktree base

Before the first edit in a worktree made for this run (HEAD detached or on the branch step 6 named):

1. Resolve `<base-sha>` with `git rev-parse <base>`. `<base>` is the base step 6 starts from; for a `go-on` worker
   it is the `base` its brief names, never the default branch.
2. When `git merge-base --is-ancestor <base-sha> HEAD` holds, there is nothing to do.
3. When `git merge-base --is-ancestor HEAD <base-sha>` holds, fast-forward with
   `git merge --ff-only --no-overwrite-ignore <base-sha>`.
4. When neither holds, or git refuses, stop and ask.

A harness-made worktree may start from the remote's tip, so run this check.
