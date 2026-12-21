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
- **`go-on` reviewers.** In Loop step 3, start one reviewer for each role `list` prints for the level's `review` stage:
  the `text_only` roles when every file the attempt's diff changes is `.md` or `.rst`, else `roles`, and start them
  together. Each one is fresh and read-only. Send it what `templates/go-on-review.md` gives a reviewer, without that
  template's reply lines, then the `prompt` of `roles.py brief <role> --level <n> --item <item id> --stage review
  [--text-only] --var diff=<base>..<sha> --var ...`, and start it with that call's `description`, `model`, and `effort`.
  `reviewer`'s and `context_reviewer`'s `request_source` is `request/<item id>.md` in the run's `dir`: write it once,
  before the item's first reviewer starts, from its row in `plan.json` and the ticket or spec path the row or `notes.md`
  names, and never leave it empty; other roles keep what they got. `context_reviewer`'s `context` is
  `context/<item id>.md` in the run's `dir` and the run's `notes.md`: right before you start the attempt's reviewers,
  write that file from `go_on.py status <run>`, with the item's `notes` and each `answered` entry whose `item` is its
  id; write it again before any later start, so an answer or a note given meanwhile is in it.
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
  `templates/review-panel.md` on the same `<base>..<sha>`, with the description `panel: <item id>`, and it gets
  that context file and the run's `notes.md` as its CONTEXT. The findings it keeps join the findings file under
  `panel`; a `critical` or `high` one fails the verdict. A question it leaves for the user is asked with `ask --item
  <id>` while the attempt is still `judging`, and the verdict waits for the answer.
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
- **Threads.** The thread index (`scripts/threads.py`, this mod's folder) is for a message written in one thread.
  A channel post, or a place that is not one thread, does not use it: read as `comms` step 2 says.
  - `<place>` is the thread's permalink when the tool gives one, else its ids joined, channel first: `<channel
    id>/<thread id>`. Always that form, or the record is not found.
  - In `comms` step 2, run `threads.py get <place>` before reading the thread. `full-read`: read it whole, as that
    step says, then `threads.py put <place> --read full`, with one JSON object on stdin: `{"link": "<url>",
    "last_reply": "<id or time of the newest message, as text>", "said": ["<a point the user already made or asked
    there, one line>"], "pending": [{"what": "<what is still owed>", "from": "<who owes it>"}]}`.
  - `check-new-replies` stands for that step's whole read: read the replies after the record's `last_reply`, and
    after any new one `threads.py put <place> --read new` with its `last_reply`, what it adds to `said`, and
    `pending` restated. Run `get` again right before you write the text, whatever happened since step 2.
  - The record only says what not to repeat and what is still owed. A fact, a date, an owner, or a commitment the
    card takes from the thread you read in its own message there, an old one included (it may have been edited),
    and you cite that message, never the record.
  - Only what is in the thread goes in `said`: a draft's points enter at the next read, once the user's message is
    there. Never a message's words, a secret, an id, or a fact about a person. `pending` names who owes by the
    role they play in the thread ("the payments owner"), and by the handle the thread shows only when no role
    tells them apart.
  - A refusal or an error from `threads.py`: say it in one line, read the thread whole, and go on without the
    index. Refused for more than 50 points: read whole and restate `said` as fewer, broader points.
  - When `comms` runs through subagents, put this rule and the full path of `threads.py` in the brief of the one
    that runs steps 1 to 7; it makes the `get` and `put` calls. The reviewer of step 8, when one runs, still reads
    the thread whole itself.
