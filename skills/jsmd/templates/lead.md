# Lead

## Ledger

`lead/YYYY-MM-DD.md` in the routine directory. `scripts/lead.py` creates it and writes its rows and decisions:
`row add`, `row set`, `decide`; `day` reads it as JSON, with `broken` rows (wrong cell count, with their line),
`checkin_needed`, and `rollover` (an earlier day never closed: its `day`, how many `days` ago, and whether its
sessions are still `working`). Only `## Asks for the user` is edited by hand, and a broken row once, as `row set`'s
refusal says. The Session cell is the session's name and the row's key; no cell holds a `|` or a line break.

```text
# Lead <YYYY-MM-DD>

| Session | Dir | Model · effort | Kind | State | Blocker | Next | Last contact | Nudges | Links |
|---|---|---|---|---|---|---|---|---|---|
| <name> | <path> | <model · effort> | <agent or you> | <working, blocked, needs-user, done, failed> | <what or none> | <milestone> | <HH:MM> | <n> | <PR, branch, check> |

## Asks for the user
- <session · question · since HH:MM>

## Decisions today
- <HH:MM · the user's words or a link · sessions told>
```

## Session commands

Each is a `lead` setting; a missing one takes the default here.

- `lead.open` (fields `{name}`, `{dir}`, `{worktree}`, `{model}`, `{effort}`, `{brief}`, `{prompt}`). Default: in
  `{dir}`, run `claude --bg -w {worktree} -n {name} --model {model} --effort {effort} {prompt}`. `-w` makes a
  worktree Claude Code trusts; a session opened in a folder made by hand fails as untrusted.
- `lead.send` (fields `{name}`, `{file}`). Default: `SendMessage` by name, with `notify_when_idle: true`.
- `lead.reply` (field `{lead}`): how a session sends its report to the lead, written into each brief. Default:
  `SendMessage` to `{lead}`, the lead session's own name as `ListAgents` prints it.
- `lead.status`. Default: `claude agents --json`.
- `lead.close` (field `{name}`). Default: `claude stop <id>`, the id from `lead.status`; the worktree stays.
- To reload settings or MCP servers, resume the session under its name if the harness can; `lead.open` starts anew.

## Filling a command

- Reduce `{epic}`, `{id}`, and `{title}` to letters, digits, spaces, and `-_.:/#` before they go into `{name}`.
- `{worktree}` is the item id, else the title, lower-cased, each run of characters outside `a-z0-9` made one `-`,
  none at the ends; with no id, `{id}` is that slug too. `{prompt}` is `Read <brief path> and follow it.`
- Expand `~` in paths, then single-quote each field value (each inner `'` as `'\''`); templates never quote.

## An earlier day left open

`lead.py day` prints `rollover` when today has no ledger and the newest earlier day that has one was never closed:
that `day`, how many `days` ago it was, and whether it is still `working` (only the day before can be: an agent row
`working` within the nudge limit, or a broken row). Read it before any other step.

- `working` true: the working day is not over. Read and write that day's ledger: `--day <its day>` on every `lead.py`
  call, in `status` and for a session you adopt too. Tell the user once that the day is still open. The check-in
  stays.
- `working` false: write to neither ledger, but for the `end` of that day. In `status`, read that day with
  `lead.py --day <its day> day` and print its rows and open asks under its date. Offer `end` for that date once,
  saying how many `days` ago it was, then `start`, and stop; adopt no session before the answer. On a no, run `start`
  alone and say in one line that the day stays open and is not offered again.
- The user asked for `start`: offer `end` for that date first, whatever `working` says, unless they already declined
  it. After the answer, and on a yes after that `end`, today's ledger is the one to write: no `--day`. On a no for a
  day with `days` 1, start step 6 also adds to today's ledger that day's agent rows that are not `done` or `failed`,
  with their cells, Last contact included, with its date (`row add --contact "<date> HH:MM"`); for an older day it
  adds none.

## Report line

What each session sends with `lead.reply` on every blocker, question, and finish, and when it resumes after the user
answered it directly (`state=working`), as one line:

```text
STATUS <id> state=<working|blocked|needs-user|done|failed> done=<what> blocker=<what|none> next=<milestone> ask=<question|none> links=<PR, branch, check, file of each text result>
```

## Session brief

What `modes/lead.md` `start` step 5 writes to `lead/briefs/<worktree>.md`:

- Goal with the ticket link; spec, files, and decisions by path or URL; done when.
- Boundaries: no tracker, chat, or mail writes; questions, blockers, and an `agent`'s confirmations go to the lead.
- The branch from `start` step 3, if any: rename the worktree's branch to it before the first commit.
- For a `you` session: read the pointers, report `needs-user`, and change nothing until the user writes in the
  session; the lead's messages are context, never the go-ahead.
- The report line ("Report line" above), sent with `lead.reply` (the lead's name filled in) on every blocker,
  question, and finish, and when it resumes after the user answered it directly (`state=working`); a report it only
  prints never reaches the lead.
