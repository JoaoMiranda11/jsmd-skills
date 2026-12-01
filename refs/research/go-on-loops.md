# Unattended task loops: references for `go-on`

Research date 2026-12-01. Scope: how an agent can work through a list of tasks without the user, and still stop,
resume, and prove each task done. Citations use `repo@commit path:lines`. Licences come from each clone's LICENSE
file at that commit. Two other models (Codex, Gemini through agy) drafted a design each, without seeing the other's
or these notes; their ideas are marked "draft A" and "draft B" below.

## Taken

- **No verb marks a task done; only a check run by the script does.** ralph-claude-code's exit gate counts the
  model's own completion signals (`ralph-claude-code@17739ae ralph_loop.sh:1001-1113`), and its README promises a
  dual gate that one code path skips (`ralph_loop.sh:1058-1063`). `go_on.py` has no `done` verb: `check` runs the
  plan's command in the worker's committed tree and writes the receipt. Draft B proposed the script-enforced
  transition.
- **Refuse an uncommitted tree before checking.** In ralph, uncommitted files count as progress on every loop, so
  a dirty tree looks like permanent progress (`ralph_loop.sh:2376-2410`). `check` refuses uncommitted changes to
  tracked files, names untracked ones, and needs a commit newer than the claim; the receipt records the sha, so it
  names exactly what passed. Draft A tied every result to the attempt id and the sha.
- **Every failure feeds the breaker.** ralph's breaker opens after 3 loops with no progress or 5 with errors
  (`lib/circuit_breaker.sh:22-27,264-297`), but hard failures (non-zero exit, API error) return before the breaker
  records them (`ralph_loop.sh:2322-2345`). In `go_on.py`, a failed check, a failed verdict, and `fail` all count,
  and the breaker stays open until the user says resume.
- **Wipe nothing on restart, rebuild everything from disk.** Symphony keeps no database: restart recovery comes from
  the tracker and the filesystem (`symphony@be10a1b SPEC.md:57-58`), and one authority checks `claimed` and
  `running` before any launch (`SPEC.md:645-650,727-728`). `go_on.py` replays `events.jsonl`, and `claim` refuses an
  item that already has a live attempt.
- **Write the intent before launching.** Draft A: a crash between opening a worker and saving its id gives two
  workers for one task. `claim` comes before the worker opens and `attach` after, so `resume` finds an attempt
  with no worker and looks for it before dispatching again.
- **A silent worker is overdue after a fixed time.** Symphony kills a worker with no event for
  `stall_timeout_ms` (`SPEC.md:820-829`). `go-on` asks the overdue worker once, then checks for its effects before
  failing it (shared rule 5), since a kill can lose finished work.
- **Ask everything up front.** Draft B: one read-only sweep over every task's pointers before the run turns several
  mid-run pauses into one batch. Questions that still come up mid-run are batched and the other tasks keep moving
  (draft A).
- **A retry must change something.** Symphony retries with backoff and no cap on sessions per issue
  (`SPEC.md:798-799`); ralph retries a hard failure every 30 s, bounded only by calls per hour. `claim` refuses a second
  attempt without `--change`, and a task has at most three.
- **Budget the busy time, not the wall clock.** Not from a reference: a run waiting overnight on one answer would
  otherwise spend its budget idle.

## Avoided

- ralph's headless rule "choose the conservative default" when the agent has a question (`ralph_loop.sh:1289-1296`):
  `go-on` answers only from the plan or the user's words, and asks otherwise.
- Symphony's auto-approval of commands and file changes in its example high-trust policy (`SPEC.md:1079-1080`):
  actions outside `allow` are confirmations.
- Claude Code's `/goal` as the loop's judge: its evaluator is a small model that reads the conversation and does not
  run commands (code.claude.com/docs/en/goal, read 2026-12-01).

## Seen, not studied

Claude Task Master (PyPI `claude-task-master`), MH4GF/tq, JHostalek/junior, bgill55/daedalus: task queues or loops
around Claude Code, found by web search and read at README level only.

## Not checked

- ralph-claude-code: `ralph_loop.sh` past line 3240 and most of `lib/` (read by a delegate, citations spot-checked).
- Symphony's Elixir implementation; only `SPEC.md` was read.
