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
