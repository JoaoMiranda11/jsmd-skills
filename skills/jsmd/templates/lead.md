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

## Report line

What each session sends with `lead.reply` on every blocker, question, and finish, and when it resumes after the user
answered it directly (`state=working`), as one line:

```text
STATUS <id> state=<working|blocked|needs-user|done|failed> done=<what> blocker=<what|none> next=<milestone> ask=<question|none> links=<PR, branch, check, file of each text result>
```
