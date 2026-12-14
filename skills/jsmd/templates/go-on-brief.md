# go-on: worker brief

Used by `modes/go-on.md` Loop step 6. Copy the block into `briefs/<attempt>.md` in the run's `dir` and fill every
`<slot>`: a path or a quote, never a pasted file; `none` when a slot has nothing. Drop each `<only ...>` line that
does not apply.

```text
<only for a `session` worker in git: First run `git switch -c <branch> <start>`.>
You are the worker of go-on run <run>, attempt <attempt>. The lead reads only your report.

ITEM:      <item id>: <title>
GOAL:      <the item's goal> · DONE WHEN: <the done-when, verbatim>
SPEC:      <spec, ticket, and files, by path in the lead's checkout>
DECISIONS: <the user's decisions that bind this item, by path or quote>
REPO:      <repo or dir> · WORKTREE: <worktree> · BRANCH: <branch>
BASE:      <the base `claim` printed; none outside git>
KEPT:      <only for a retry that keeps work: what is already committed, and the added step with its done-when>
CHECK:     <the item's check command>; the lead runs it in your worktree after you report done.
CLASS:     <class> · MODEL: <model> · EFFORT: <effort>
NOTES:     <what this retry changes and the findings it must fix, or anything else the lead must tell you>
<only for code: Work as `/jsmd implement` says for a go-on worker.>

Boundaries:
- No tracker, chat, mail, push, or PR.
- Commit before reporting done. Never commit caches or build output.
- Make your own temporary folder with `mktemp -d` and use only it; never write to or delete one you did not make.
- Leave nothing running when you report: no server, background job, or monitor.
- For each step, a test that fails without it: prove it by removing the step in a copy and running the test.

Report on every blocker, question, and finish, to <reply address: your final message, or the `lead.reply` command>,
as one line:
STATUS <attempt> state=<working|blocked|needs-user|done|failed> done=<what> blocker=<what|none> next=<milestone>
ask=<question|none> links=<branch, commits, check output, file of each text result>
```
