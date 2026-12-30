While the roles mod is on, a mode that picks who does a piece of work takes it from the role map, read with
`scripts/roles.py` from the roles mod's folder: who runs at each stage of a risk level, with which model, effort,
and prompt. Run `roles.py check` once per session before the first use; on an error, show it and work as if the mod
were off.

- **`team`.** It is no longer a mode: `/jsmd team <item>` or `/jsmd team who [level]` gets one line naming
  `/jsmd orchestrate <item>` or `/jsmd orchestrate who [level]`, and nothing starts.
- **Level.** Rate the class as `modes/implement.md` step 1 does, then `roles.py list --class <class>` gives the
  level and its stages; a `critical` item with two or more axes high is `roles.py list --level 5`. Wherever a mode
  shows the class, show the level beside it. In a `go-on` run, record each row's level right after `start` with
  `go_on.py note <run> --item <id> --text "level <n>"`; after a resume take it from `status`, never rate it again.
- **Model and effort.** In `go-on start` step 2 and `lead start` step 3, a row's model and effort are the ones `list`
  prints for the role of the `build` stage; `source` says whether each came from the map or from `dispatch.<class>`.
  A null one is your pick, as that step says. A ticket's `suggestions` entry is shown beside them; the user picks.
  The user still confirms them in the table. A `go-on` row always gets a `judge`, since without one no reviewer
  runs: when the user names none, write "meets the item's criteria under the repository's rules".
- **Worker briefs stay as they are.** A `go-on` worker keeps the brief and the description `dispatch` writes, and
  a `lead` session the brief of `lead start` step 5: the map gives them their model and effort only. A role's
  prompt is for an agent nobody answers, which neither of them is.
- **`go-on` reviews.** Before `go-on start` step 4 and Loop steps 1 to 3, after a resume or a compaction too, read
  `mods/roles/templates/go-on-reviews.md`: who reviews an attempt, the panel, the gate after `review`, and the review
  rounds.
- **Gates.** A gate after a stage other than `review` does not run in `go-on` or `lead`: list those gates under the table
  at `go-on start` step 4 and `lead start` step 4, so the user sees what the level asks that the run will not do.
- **Variables.** `brief` refuses a prompt variable it was not given. `request_source` is where the ask and its
  sources are (a ticket link, a spec path, the user's message saved to a file), never the text itself; `rules` is
  the paths of the repository's rule files, or `none` when it has none. Outside git, `diff` is the artifact paths
  and the receipt that `templates/go-on-review.md` (the skill's folder) names.
- A map of the user's own: `mods.roles.settings.map` names it; prompt paths in it resolve from its folder.
- **Threads.** Before `comms` step 2 reads a place that is one thread, or before you brief a subagent to run `comms`
  steps 1 to 7, read `mods/roles/templates/threads.md` and follow it. A channel post, or a place that is not one
  thread, does not use it: read as `comms` step 2 says.
