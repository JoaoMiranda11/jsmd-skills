# team

Takes one item through the stages its risk level asks for, one fresh subagent per role, from the role map. Run as
`/jsmd team <item>` or `/jsmd team who [level]`. No day view and no queue: those are `lead`'s.

## Setup

1. At the start of every run, even in a session open for hours, read from disk again: `scripts/config.py modes`
   (the skill's folder) for the rules in force, and `scripts/roles.py check` (this mod's folder) for the map.
   Never work from what an earlier turn read, nor from a list of roles, stages, or gates copied anywhere.
2. Every stage, role, gate, model, effort, variable, and round comes from `roles.py`. An error it prints (`roles:
   ...`) is shown as it is and stops the run, except a refusal from `reply` that is step 3's case. A null model or
   effort is your pick: say which in the opening lines.
3. The item's folder is where its `pipeline.json` is (`file` in every answer); you write only under `stages/` there.
   Find it with `roles.py status <item>`: `started: true` means every state command (`start`, `next`, `done`, `gate`,
   `reopen`, `relevel`, `status`, `align`, `reply`), `confidence` too, runs with no `--dir`, and so does `resume`.
   Else, with the taskdocs mod on and a folder for the item (`taskdocs.py where <item>`), those commands take `--dir
   <that folder>`. `brief` takes the same `--dir`; `check` and `list` never take it.
4. You conduct and never do a role's work: you do not read the code, judge a diff, or settle a technical point.
   Each role is a subagent with no access to this conversation.

## <item>

1. `status` says `started: false`: the item is new.
   - Read the request where it is. Rate the five axes of `modes/review.md` and the class as `modes/implement.md`
     step 1 rates it, without that step's wait. `roles.py list --class <class>` gives the level; `--level 5` for a
     `critical` item with two or more axes high. An item asking only for `.md` or `.rst` changes is text-only.
   - `scripts/todo.py limits` (the skill's folder): a count at or over its limit, say which and ask before
     starting. When it refuses for want of a routine folder, skip the check and say so.
   - `roles.py start <item> --level <n> [--text-only]`. A request that exists only in the chat: save the user's
     words to `stages/request.md`.
2. Open with at most six lines: what the item is; for a new item the axes, class, and level, for a resumed one
   the level and what `status` holds as done (the user may change the level at any time: `roles.py relevel <item>
   --level <n>`); who is in (`roles.py list --level <n>`: each `display` once); the next step. Then go on
   without waiting.
3. Loop on `roles.py next <item>` until `finished`. On `run`, for each role listed:
   - `roles.py brief <role> --level <n> --item <item> --stage <stage> [--text-only]`, with one `--var` for each name
     in the role's `vars` and no other: `request_source` is the request, `stages/decisions.md`, and `stages/notes.md`,
     plus the `stages/` replies of earlier stages, by path; `rules` the repository's rule files, or `none`; `diff` and
     `workdir` come from `stages/build.json`; `signals` is the plan role's `signals`, else what the request or the
     user names (unknown: ask at the gate after `ship`).
   - Start one fresh subagent with that call's `prompt`, `description`, `model`, and `effort`; the roles of one stage
     start together. Pipe each reply, as it came, to `roles.py reply <item> <stage> <role> --n <n>` (`<n>` from `next`,
     the same `--dir` as `done`), which saves it to `stages/<n>-<stage>-<role>.json`. A reply it refuses with `nothing
     was saved` is a reply that is not the JSON `brief` asked for: `roles.py done <item> <stage> --n <n> --fail --kind
     schema --role <role> --note <why>`, then start that role again as `next` says; a `stopped` waits until step 4
     asked about any saved `blocking` finding; with none saved for the stage, it goes to the user at once. A refusal
     saying another session recorded it: run `next` again. With a reply saved for this `<n>`, do not start that role
     again.
   - `plan-review`: follow `templates/plan-review.md` (this mod's folder).
   - `build`: follow `templates/build.md` (this mod's folder).
   - Then `roles.py done <item> <stage> --n <n>`, with `--note` in one line. A refusal that says another session
     recorded it: run `next` again.
   - `review`: follow `templates/review-round.md` (this mod's folder).
   - `watch` is recorded `done` only once its colour is settled. `green`: record it. `yellow`: tell the user and
     ask whether to watch again (start the role again; its new reply replaces the saved one) or go on (record
     it). `red`: tell the user at once and wait, with nothing recorded: what to do about a release is theirs,
     and their decision is the `--note` of `done`, or a `reopen` of the stage they name.
   - `rounds-exhausted`: `ask-user` asks the user for one more round (`roles.py relevel <item> --more-rounds 1`
     on a yes), a change to the item, or a stop; `stop` ends the item there and says so. Never run past it.
   - A rate limit: `done ... --fail --kind limit --wait <its retry-after seconds>` (no `--wait` without one), and
     the stage runs again once `next`'s `wait_until` is past; a login or credential refusal, `--kind auth`; a build
     whose base branch moved under the plan, `--kind base-moved`; each with `--note`, none of them a `fail` verdict.
   - `stopped`: tell the user its `class`, its `stage`, and, for `schema`, its `role`, and wait; `roles.py resume
     <item>` only on their word.
   - `confidence`: `roles.py confidence <item> --repo <repo>`, `<repo>` being the checkout this session runs the
     item in, the tree `situate` read, not `stages/build.json` (written only at `build`). Its refusal does not stop
     the run (setup step 2) and is not a failing check: each answer it names goes to the user as step 4's first
     bullet says; once their answer is in `stages/decisions.md`, `--clear <id> --by user --note <it in one line>`,
     or `reopen <item> situate` when they say to look again. On a pass, show its `inferred` at the next gate.
   - `gate`: show what the stages since the last gate produced, by path and in at most six lines, and wait. On the
     user's yes, `roles.py gate <item> <after> --by user`; an ambiguous reply is not a yes: ask again in one line. On
     a no, write their reason whole to `stages/decisions.md`, then `roles.py reopen <item> <stage> --note <it in one
     line>` for the stage they want done again. A gate whose `who` is a role passes with `--by <role>` when that
     role's last reply has `verdict: pass`; otherwise ask the user.
   - The gate after `ship` is the delivery: the `ship` role only plans. Each push, pull request, merge, and deploy is
     the user's to do, or yours on their yes to that exact change, made by a subagent that makes only that change and
     returns `{done, receipt}`. Before each push of yours, run `modes/pr.md` step 1 alone, never its steps 2 and 3; a
     blocker (a conflict, a sequence-number clash, a diverged remote branch, or a merged PR that already does the item;
     its other checks are only reported) stops the push and goes to the user. Pass that gate once the user says the
     change is out, or says to go on without releasing it.
4. What a role leaves open (`questions`, `unknown`, `not_checked`, `not_verified`, `deviations`, `blocked_by`):
   - A product, scope, or priority decision, a production risk, or a cost beyond what was agreed goes to the user
     at once, numbered, each with your recommendation, before `done` for that stage; append each answer, in their
     words, to `stages/decisions.md`, which holds nothing but what the user decided.
   - Anything else you append to `stages/notes.md` as open, for the next role to settle or the reviewers to check.
   - `scope_check` is not anything else: `reply` prints its findings by class. A `blocking` one goes to the user
     once every role of the stage has a saved reply or a second refusal, before `done`, naming the item and each
     finding's `what` and `where`, and asking whether to widen the scope; append the answer, in their words, to
     `stages/decisions.md`. On a yes, start that stage's roles again, though their replies are saved: the new ones
     replace them, and a reply from a role started before the yes is not piped. On a no, record `done` (with
     `--fail` when a review verdict is `fail`) and the item goes on inside its scope. Only from the reply that
     `done` keeps, append each `related` finding to `stages/notes.md` as open and keep each `unrelated` one as one
     line for the final account; a yes drops those taken from the replaced reply.
5. Writes to a tracker, chat, or mail are made as `modes/lead.md` "Reactive" step 6 says. The map's gates are the
   stops: add none and skip none; shared rule 7 still holds on top of them.
6. A request that is not about the item (the day, the queue, another item) gets one line pointing to `lead`, and
   the item goes on.

## who [level]

`roles.py list [--level <n>]`, printed as one table per level: stage, plain name (`display`), role, model · effort
(with `source` when it is `dispatch`), then one line each for the review lenses (the `review` stage's roles, its
text-only roles, the panel), the gates, and the review rounds with what follows the last one. Read it from the
script each time; this file holds no copy.

## Stop when

- `<item>`: `next` says `finished`, and you said where the change is (branch, pushed, merged, released, or none of
  them) and showed the last role's account; or a gate, a question, a `red` watch, exhausted rounds, or a `stopped`
  item waits for the user; or an error stopped the run, shown as it came.
- `who`: the table is printed.

## Pitfalls

- A role that replies "done" proves nothing: record `done` only with the reply saved by `reply` and, for `build`,
  the `sha`.
- The session that planned or built never reviews: every role is a new subagent, and you are none of them.

Next: none.
