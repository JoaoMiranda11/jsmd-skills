While the roles mod is on, a mode that picks who does a piece of work takes it from the role map, read with
`scripts/roles.py` from the roles mod's folder: who runs at each stage of a risk level, with which model, effort,
and prompt. Run `roles.py check` once per session before the first use; on an error, show it and work as if the mod
were off.

- **Level.** Rate the class as `modes/implement.md` step 1 does, then `roles.py list --class <class>` gives the
  level and its stages; a `critical` item with two or more axes high is `roles.py list --level 5`. Wherever a mode
  shows the class, show the level beside it. In a `go-on` run, record each row's level right after `start` with
  `go_on.py note <run> --item <id> --text "level <n>"`; after a resume take it from `status`, never rate it again.
- **Model and effort.** In `go-on start` step 2 and `lead start` step 3, a row's model and effort are the ones `list`
  prints for the role of the `build` stage; `source` says whether each came from the map or from `dispatch.<class>`.
  A null one is your pick, as that step says. The user still confirms them in the table. A `go-on` row always gets
  a `judge`, since without one no reviewer runs: when the user names none, write "meets the item's criteria under
  the repository's rules".
- **Worker briefs stay as they are.** A `go-on` worker keeps the brief and the description `dispatch` writes, and
  a `lead` session the brief of `lead start` step 5: the map gives them their model and effort only. A role's
  prompt is for an agent nobody answers, which neither of them is.
- **`go-on` reviewers.** In Loop step 3, start one reviewer for each role `list` prints for the level's `review`
  stage: the `text_only` roles when every file the attempt's diff changes is `.md` or `.rst`, else `roles`. Each one
  is fresh and read-only. Send it what `templates/go-on-review.md` gives a reviewer, without that template's reply
  lines, then the `prompt` of `roles.py brief <role> --level <n> --item <item id> --stage review [--text-only]
  --var diff=<base>..<sha> --var ...`, and start it with that call's `description`, `model`, and `effort`.
  - It replies in the role's JSON only. Its `verdict` is `pass` or `fail`; `--sha` is the `<sha>` you gave in `diff`.
  - Write to the one findings file every entry of the fields that say what failed (`findings` and
    `criteria_failed` in the shipped map), each line starting with its role.
  - Record one verdict, and only once every reviewer of the attempt has replied (start a lost one again): `--fail`
    when any of them fails, `--by` the roles joined with `+`.
- **Panel.** For a `review` stage with `panel: true`, before the verdict a fresh subagent, never you, runs
  `templates/review-panel.md` on the same `<base>..<sha>`, with the description `panel: <item id>`. The findings it
  keeps join the findings file under `panel`; a `critical` or `high` one fails the verdict. A question it leaves for
  the user is asked with `ask --item <id>` while the attempt is still `judging`, and the verdict waits for the answer.
- **Gates.** `go-on` runs a level's `build` and `review` stages. A gate after `review` whose `who` is `user` holds
  the verdict, since a passed item merges with no further stop: when every reviewer passed, record nothing yet and
  ask with `ask --kind confirmation --item <id>`, showing the attempt and the reviewers' verdicts. Record `verdict
  --pass` only on the user's yes; on a no, `--fail` with the user's reason as the findings. A `judging` attempt with
  that ask open waits for it: start no reviewer for it again, after a resume included. A gate after another stage
  does not run in `go-on` or `lead`:
  list those gates under the table at `go-on start` step 4 and `lead start` step 4, so the user sees what the level
  asks that the run will not do.
- **Review rounds.** `go-on` has one `review_rounds` per run: at start step 4 it is the highest among the levels of
  the plan's rows, unless `go_on.limits` sets it; say which level it came from. Past the last round `go_on.py` asks
  the user, whatever the map says; when the level's `after_last_round` is `stop`, recommend dropping the item in
  that question.
- **Variables.** `brief` refuses a prompt variable it was not given. `request_source` is where the ask and its
  sources are (a ticket link, a spec path, the user's message saved to a file), never the text itself; `rules` is
  the paths of the repository's rule files, or `none` when it has none. Outside git, `diff` is the artifact paths
  and the receipt that `templates/go-on-review.md` names.
- A map of the user's own: `mods.roles.settings.map` names it; prompt paths in it resolve from its folder.
