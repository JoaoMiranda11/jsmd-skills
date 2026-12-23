# `orchestrate go`

`orchestrate` `## go <item> ...` runs this: a list of items, run through with no stop but the needed
ones. A bare step number is one of this file's.

## Steps

1. Runs of other chats go on beside this one: never wait on, close, or ask about them. `roles.py go show` first;
   this chat's run is the one whose id it holds, or whose items are the ones asked: resume it (`go transcript --run
   <id>` first, so the audit reads this chat too; `go resume` when `waiting`; an item with a state goes on with `next`,
   never `start`). Else show one table (item, class, level,
   profile, and whether `list` marks a gate `alignment`), leaving out in one line items in another open run; on one
   yes, `roles.py go open --profile <name> <item> ...`. Pass its id as `--run <id>` to every other `go` verb. The
   run calls the user only as steps 2 and 3 say, each such message with `go wait` and each question in it as
   `go ask <item> --box <plan before build, else review> --text <question> --run <id>`; its answer with
   `go answer <n> --text <reply> --run <id>`, then `go resume`.
2. Phase one, up to the alignment: `roles.py start` each item and run it as `modes/orchestrate.md` step 2 does, until
   `next` reports the gate marked `alignment: true`; write its page (`modes/orchestrate.md` step 3). An item with no
   such gate goes straight to phase two. A question `templates/team.md` step 4 sends at once holds only its item, before
   `done` for that stage; so does a gate with `who` `user` the profile keeps before the alignment, and a gate after
   `refine` that `templates/refine.md` takes to the user; an `auth` pause or a `limit` stop, once
   `done ... --fail --kind` recorded it as `templates/team.md` says, holds only its item too. When every item has its
   page or holds, send one message: each page's path, its two sentences and its `covers`, then the held questions,
   gates, and stops, numbered per item. An item goes on as soon as it has its own answer; a change is handled as
   `modes/orchestrate.md` step 3 says, and that page waits again alone.
3. Phase two, to the delivery: run each item with its yes, or with no alignment gate, through every stage, passing a
   gate the profile's `stops` leave to the user only on their word, and its `watch` and `close` once the user passes
   the gate after `ship`. Call the user, with every item waiting at that moment in one message, only for a gate with
   `who` `user` the profile keeps, a gate after `refine` that `templates/refine.md` takes to the user, a question
   `templates/team.md` step 4 sends, exhausted rounds, a watch `templates/team.md` takes to the user, a failing test or
   check, an `auth` pause or a `limit` stop, or `modes/orchestrate.md` step 4's delivery. Everything else goes on.
4. Run `max_parallel` items at once when `parallel` is true and `git.worktree.use` is not `never`, each in its own
   worktree; else one by one. Before each `build`, while fewer builds run than that cap, run `roles.py go overlap
   <item> --run <id> --cwd <repo>` (its `--dir`; `--request <path>` if not `stages/request.md`): on `build: true`
   start it, and on `parallel: false` start no other build until it ends; on `build: false` show its `line` as it is,
   go on with the other items, and ask again once a build is done or an item ends.
5. A stage failed with `--kind`, and an item `next` reports `stopped`, go by the table below; one that stops on another
   failure (rounds exhausted, a failing test or check) gets `go result <item> failed`; one that reaches the delivery,
   `go result <item> ok`; one the user drops (`templates/refine.md` step 3), `go result <item> dropped`. Read `go show`
   after each: a `stop` ends the run, saying why. When `stop` is set or no item can go on without the user, draft the
   report: per item, where its change is (branch, pull request, or none), what it waits on, and the stages run; after a
   `stop`, the draft asks whether to close it. Run this skill's `templates/go-on-report.md` § Audit over the run's
   items and that draft, then send it, ending with that section's closing block or failure line. A run whose items are
   all finished, failed, or dropped ends with `go close`; one with a `stop`, on the user's word.

   | Class | Here | The user |
   |---|---|---|
   | `schema` | The role runs again; at `stopped` (its second strike), `go result <item> failed`, not resumed | Told in the report |
   | `limit` | The stage runs again once `wait_until` is past; at `stopped` (the third), `go wait`, never `go result <item> failed` | Called at `stopped`; on their word `roles.py resume <item>` and `go resume` |
   | `auth` | `go wait`, never `go result <item> failed` | Called as steps 2 and 3 say; on their word `roles.py resume <item>` and `go resume` |
   | `base-moved` | Goes on unasked from the stage `next` names (`plan`, or `build`), never `go result <item> failed` | Asked again at the alignment gate, when the level has one |
