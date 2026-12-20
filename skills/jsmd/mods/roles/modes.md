# roles mod

| Mode | Use when | Not when |
|---|---|---|
| `orchestrate` | Open the day and take each item to delivery in one chat, with the role map's agents, coming back only for decisions; with an alignment page before the yes; `go` runs a list through, `config` saves a profile, `who [level]` prints who is on the team | Each push and pull request on its own yes, as the old `team` command had: the `default` profile with `alignment_covers_pr` off; it still writes the alignment page at a level's alignment gate (none at levels 1-2), so `team`'s gate with no page is gone. Agent sessions you follow through the day: `lead`. A fixed list of tasks with checks: `go-on` |
