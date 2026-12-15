# roles mod

| Mode | Use when | Not when |
|---|---|---|
| `orchestrate` | Open the day and take each item to delivery in one chat, with `team`'s role agents, coming back only for decisions; with an alignment page before the yes; `go` runs a list through, `config` saves a profile | One item with no alignment page and each push on its own yes: `team`. Agent sessions you follow through the day: `lead`. A fixed list of tasks with checks: `go-on` |
| `team` | Take one item through the stages its risk level asks for, one subagent per role from the role map; `team who [level]` prints who is on the team | The day and its queue: `lead`. A fixed list of tasks with checks: `go-on`. One ticket you build yourself: `implement` |
