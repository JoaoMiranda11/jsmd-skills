# The `build` stage

`team.md` step 3 runs this for each `build` round.

One worktree and branch for the item, kept across rounds. With `git` set (`config.py git --cwd
<repo>`), the branch and its base are the ones `config.py branch --cwd <repo> --type <type> --id <item>
--title <title>` prints. Without `git`, or for `branch: null`, the branch is `team/<item>`; without `git`, or for
`base: null`, the base is the default branch's tip. Make it with `git worktree add`.
Before the role starts, write `stages/build.json` (`repo`, `worktree`, `branch`, `base`); after its
reply add `sha`, the branch's tip. `workdir` is the worktree; `diff` is `<base>..<sha>`. A text-only item
whose diff changes a file that is not `.md` or `.rst`: `roles.py relevel <item> --code` before `review`.
