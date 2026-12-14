# Lead

## Ledger

`lead/YYYY-MM-DD.md` in the routine directory. `scripts/lead.py` creates it and writes its rows and decisions:
`row add`, `row set`, `decide`; `day` reads it as JSON, with `checkin_needed` and `rollover`. Only
`## Asks for the user` is edited by hand. The Session cell is the session's name and the row's key; no cell holds a
`|` or a line break.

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

## Report line

What each session sends with `lead.reply` on every blocker, question, and finish, as one line:

```text
STATUS <id> state=<working|blocked|needs-user|done|failed> done=<what> blocker=<what|none> next=<milestone> ask=<question|none> links=<PR, branch, check, file of each text result>
```
