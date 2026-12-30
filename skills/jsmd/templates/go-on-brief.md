# go-on: worker brief

Used by `modes/go-on.md` Loop step 5. `go_on.py dispatch` fills the block into `briefs/<attempt>.md` in the run's
`dir` and lists under `fill` the slots it left. Fill each one in that file: a path or a quote, never a pasted file;
`none` when a slot has nothing. By hand, fill every `<slot>` and drop each `<only for ...>` line that does not apply.
- `<goal>`: the item's goal. `<done when>`: its done-when, verbatim.
- `<spec>`: the spec, ticket, and files, by path in the lead's checkout.
- `<decisions>`: the user's decisions that bind this item, by path or quote.
- `<kept>`: for a retry that keeps work, what is already committed, and the added step with its done-when.
- `<check folder>`: `your worktree`, or, when the item's dir is below the top of its repository, that folder in it.
- `<skill>`: the skill's folder, as an absolute path; `dispatch` fills it.
- `<reply>`: for a `session` worker, the `lead.reply` command; a subagent replies in its final message.

```text
<only for a session worker in git: First run `git switch -c <branch> <start>`.>
<only for a session worker with a setup: Then run `<setup>` in your worktree.>
You are the worker of go-on run <run>, attempt <attempt>. The lead reads only your report.

ITEM:      <item id>: <title>
GOAL:      <goal> · DONE WHEN: <done when>
SPEC:      <spec>
DECISIONS: <decisions>
REPO:      <repo> · WORKTREE: <worktree> · BRANCH: <branch>
BASE:      <base>
<only for a retry that keeps work: KEPT:      <kept>>
CHECK:     <check>; the lead runs it in <check folder> after you report done.
CLASS:     <class> · MODEL: <model> · EFFORT: <effort>
NOTES:     <notes>
When the item changes code, work as `/jsmd implement` says for a go-on worker. With no Skill tool, or no jsmd skill in
it, read `<skill>/SKILL.md` and follow it as if that command had been typed; the paths it and its files name
(`modes/`, `templates/`, `scripts/`) are under `<skill>/`.

Boundaries:
- No tracker, chat, mail, push, or PR.
- Commit before reporting done. Never commit caches or build output.
- Make your own temporary folder with `mktemp -d` and use only it; never write to or delete one you did not make.
- Leave nothing running when you report: no server, background job, or monitor.
- For each step, a test that fails without it: prove it by removing the step in a copy and running the test.
- When your notes say an earlier attempt failed this check, or this attempt keeps an earlier one's work, list what
  the failed attempts took for granted and test that before changing code; report it in `done=` (a session worker
  sends `state=working` first).

Report on every blocker, question, and finish, to <reply>, as one line:
STATUS <attempt> state=<working|blocked|needs-user|done|failed> done=<what> blocker=<what|none> next=<milestone>
ask=<question|none> links=<branch, commits, check output, file of each text result>
```
