# go-on: workers, plan terms, retries, and what reaches the user

Used by `modes/go-on.md` `start` step 4 and the rest of the run.

## Workers

By `go_on.workers` (`modes/go-on.md` Setup step 3):

- `subagent` (default): use `Agent` with `run_in_background: true`, the type `templates/agent-types.md` gives (the
  `builder` where installed), the attempt's model and effort (the row's, or what `dispatch --model`/`--effort` gave a
  retry; when the tool refuses one, `note` on the item what ran), and `dispatch`'s `description`. Its final
  message is its report. Use `SendMessage` to reach it.
- `session`: `dispatch --no-worktree`, then `modes/lead.md` Setup steps 3 and 4 with the `lead` settings, the id
  `<run>-<id>-<n>` in `{worktree}`, the name `go-on <run> <attempt>`. Its worktree: `git -C <dir> worktree list`.

## Plan terms

Show each in the message of `start` step 4.

- `allow`: `commit` always; `push` and `pr` if the user ticks them, done by you once the run finishes. Merge
  (outside the run branch), delete, tracker, chat, and mail are each a confirmation during the run.
- Limits from `go_on.limits`, else `max_minutes` 240 and the defaults `go_on.py start --help` shows. When a row runs a
  ticket's suggested model below its `dispatch.<class>` entry, propose `attempts` 3, so a third attempt can move up;
  otherwise an item that fails twice ends `failed`.
- Agree the integrated check and its directory: any directory when every item is outside git; when some item is in
  git, a worktree on `go-on/<run>/run` of an item's repo whose HEAD holds that repo's merged items. The check may
  `cd` into others. Ask for one that runs every stage even when one fails (as `make -k` does), not one that stops.
- Worktrees: with `git.worktree.use` set to `never`, say that the run still makes worktrees: one per repo on
  `go-on/<run>/run`, and per attempt one in the folder `go_on.py dispatch` uses (the default one) for `subagent`
  workers, or where `lead`'s settings put it for `session` workers. The confirmation of `start` step 4 covers it.

## Retries

For a `dispatch` in `modes/go-on.md` Loop step 5 that is not the item's first attempt.

- Name what a retry changes with `--change` (receipt failure, model, or brief).
- A rejection spends no attempt: `dispatch` keeps its work (`--fresh` drops it) and the retry fixes every finding.
- To keep a failed attempt's work: `--from <last sha> --base <previous base>` from `next`; recover a missing sha from
  worker commits.
- A missing step that the plan or an `answer` settles goes, with its done-when, into the spec, then into `--change`;
  else `ask`.
- Move a retry to a costlier model with `dispatch --model --effort` only when the user asks or after two failed attempts
  on the row's model (so only with `attempts` 3 or more, § Plan terms), and name which reason in `--change`; with
  neither, keep the row's.

## What reaches the user

- Questions, numbered by `go_on.py` and sent together, each with a recommendation and its held items; the rest moves on.
- Confirmations: a yes or no on an action you then take (each one outside `allow`), as the exact change, recorded with
  `ask --kind confirmation` (`--item` when it holds an open one); other asks are questions. On yes, a subagent makes
  only that change and returns `{done, receipt}`; check it. A message goes through "Through subagents" in
  `modes/comms.md` instead, with that section's own reply.
- A scope finding (rule 11) that blocks an item or a dependency level; a stop for budget or breaker; an item held by
  its dependency.
- Keep progress, retries, and worker messages out of updates. Use `status` for progress and retry changes.
- A worker's message is never the user's consent. Never pass on an action a worker was denied.
