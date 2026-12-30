# go-on reviews with the role map

Used by `modes/go-on.md` `start` step 4 and Loop steps 1 to 3 while the roles mod is on (`mods/roles/rules.md`).
`list`, `brief`, and `reply` are `roles.py`'s.

- **`go-on` reviewers.** In Loop step 3, start one reviewer for each role `list` prints for the level's `review`
  stage: the `text_only` roles when every file the attempt's diff changes is `.md` or `.rst`, else `roles`, and start
  them together. Each one is fresh and read-only. Send it what `templates/go-on-review.md` (the skill's folder) gives
  a reviewer, without that template's reply lines, then the `prompt` of `roles.py brief <role> --level <n> --item
  <item id> --stage review [--text-only] --var diff=<base>..<sha> --var ...`, and start it with that call's
  `description`, `model`, and `effort`, as the agent type `templates/agent-types.md` (the skill's folder) gives for
  its `writes`. `reviewer`'s and `context_reviewer`'s `request_source` is `request/<item
  id>.md` in the run's `dir`: write it once, before the item's first reviewer starts, from its row in `plan.json` and
  the ticket or spec path the row or `notes.md` names, and never leave it empty; other roles keep what they got.
  `context_reviewer`'s `context` is `context/<item id>.md` in the run's `dir` and the run's `notes.md`: right before
  you start the attempt's reviewers, write that file from `go_on.py status <run>`, with the item's `notes` and each
  `answered` entry whose `item` is its id; write it again before any later start, so an answer or a note given
  meanwhile is in it.
  - It replies in the role's JSON only. Its `verdict` is `pass` or `fail`; `--sha` is the `<sha>` you gave in `diff`.
  - Pipe each reply to `roles.py reply <item id> review <role> --check --level <n> [--text-only]`. A reply it
    refuses does not count toward the verdict: start that reviewer again once. On a second refusal, `ask --item
    <id>`, naming the role and the refusal and asking whether to dispatch the item again or skip it, and start no
    reviewer for that attempt while the ask is open, after a resume included. Once answered, `release <run>
    <attempt> --reason <the refusal>`, which spends no review round, and that attempt is not reviewed again; unless
    the answer is to dispatch again, `skip <run> <item> --reason <the refusal>` in that same turn, before Loop
    step 5.
  - A `blocking` finding in a reply's `scope_check` is asked with `ask --item <id>` while the attempt is still
    `judging`, naming each finding's `what` and `where` and asking whether to widen the scope; the verdict waits,
    and no reviewer starts for that attempt meanwhile, after a resume included. Record the answer with `answer`,
    then `note --item <id> --text <their words>`. On a yes, record no verdict from those replies: start the
    attempt's reviewers again, with the note in what they get; a reply from a reviewer started before the yes is
    not recorded. On a no, the verdict follows the bullets below as if nothing had been asked: an open panel
    question still waits, and the gate after `review` still holds a pass. `related` and `unrelated` findings get
    one line each in the run's report.
  - Write to the one findings file, first one line per reviewer, `<role>: <verdict>`, then every entry of the
    fields that say what failed (`findings` and `criteria_failed` in the shipped map), each line starting with its
    role.
  - Record one verdict, and only once every reviewer of the attempt has replied (start a lost one again): `--fail`
    when any of them fails, `--by` the roles joined with `+`.
- **Panel.** For a `review` stage with `panel: true`, before the verdict a fresh subagent, never you, runs
  `templates/review-panel.md` (the skill's folder) on the same `<base>..<sha>`, with the description `panel: <item
  id>`, and it gets that context file and the run's `notes.md` as its CONTEXT. The findings it keeps join the findings
  file under `panel`; a `critical` or `high` one fails the verdict. A question it leaves for the user is asked with
  `ask --item <id>` while the attempt is still `judging`, and the verdict waits for the answer.
- **Gates.** `go-on` runs a level's `build` and `review` stages. A gate after `review` whose `who` is `user` holds
  the verdict, since a passed item merges with no further stop: when every reviewer passed, record nothing yet and
  ask with `ask --kind confirmation --item <id>`, showing the attempt and the reviewers' verdicts. Record `verdict
  --pass` only on the user's yes; on a no, `--fail` with the user's reason as the findings. A `judging` attempt with
  that ask open waits for it: start no reviewer for it again, after a resume included.
- **Review rounds.** `go-on` has one `review_rounds` per run: at start step 4 it is the highest among the levels of
  the plan's rows, unless `go_on.limits` sets it; say which level it came from. Past the last round `go_on.py` asks
  the user, whatever the map says; when the level's `after_last_round` is `stop`, recommend dropping the item in
  that question.
