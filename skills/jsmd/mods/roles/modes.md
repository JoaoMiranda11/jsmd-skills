# roles mod

| Mode | Use when | Not when |
|---|---|---|
| `orchestrate` | Open the day and take each item to delivery in one chat, with the role map's agents, coming back only for decisions; with an alignment page before the yes; `go` runs a list through, `auto` runs the day on its own with `status` and `stop`, `config` saves a profile, `who [level]` prints who is on the team; the `lead.call` name opens it while this mod is on and its map passes `roles.py check` (`auto` under `lead.call_mode: auto`) | Agent sessions you follow through the day: `lead`. A fixed list of tasks with checks: `go-on`. (Each push and pull request on its own yes, as the old `team` command had, is still `orchestrate`: the `default` profile with `alignment_covers_pr` off, which writes the alignment page at a level's alignment gate, none at levels 1-2.) |
