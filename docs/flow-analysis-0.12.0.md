# Flow analysis of 0.12.0

Read at `d54238a` (release 0.12.0) on 2026-12-18. The question was whether the modes connect into one development
flow that is practical to call, and what `orchestrate` lacks to run a whole day while calling the user only to
plan, refine, and review. This file records what was found, what the user decided, and the board items that carry
the work. It changes no mode.

Read in full: `SKILL.md`, `modes/go-on.md`, `lead.md`, `implement.md`, `routine.md`, `backlog.md`, the `roles` mod's
`orchestrate.md`, `team.md`, `rules.md`, `roles.json`, and its templates. Read in part: the other mode files, for
their purpose, verbs, and `Next:`. Not read line by line: `review`, `comms`, `watch`, `validate`, the role prompts.
No eval was run. The finding on levels 1 and 2 comes from reading `roles.json`, not from a run.

## Where the flow breaks

1. **Six doors run work, on three state stores.** `implement`, `implement graph`, `go-on`, `lead`, `team`, and
   `orchestrate` are told apart only by `Not when` cells that point at each other. Their state is in `go_on.py`,
   `lead.py`, and `roles.py`, which do not read one another. The day opens three ways: `routine start`,
   `lead start`, `orchestrate`.
2. **Planning does not lead into the run without the user.** `tickets` ends on `Next: implement`, and
   `backlog pick` hands the work to `implement`. No `Next:` names `team` or `orchestrate`, and the chain sentence in
   `SKILL.md` leaves the roles path out.
3. **`orchestrate` does not read the queue written for agents.** It takes its items from the personal `todo.md`.
   The repo's `TODO.md` is read only by `go-on start`. Step 1 of `orchestrate` also replaces `routine`'s `you` and
   `agent` tags with the class and level table, and that tag is what a run without the user needs.
4. **What waits on the user is in three places.** `go-on` numbers and keeps its questions (`ask`, `answer`),
   `lead` keeps a section edited by hand, and `orchestrate go` leaves them in the chat. `overview` sees none of
   them: `todo.py` reads neither `roles` nor `go-on` state.
5. **Seam defects from the 0.11.0 review are still open.** SKILLS-17 (a `review` called by `implement` ends the
   reply before the commit) is the worst; SKILLS-19 to SKILLS-30 are of the same kind.

## What `orchestrate go` lacks to run all day

1. **The list is closed.** `roles.py go` has `open`, `wait`, `resume`, `result`, `overlap`, `show`, and `close`; no
   verb adds an item, and nothing takes the next one when an item ends.
2. **The limit is four hours.** The run uses `go_on.limits.max_minutes` (240 by default) and stops on it.
3. **Nothing wakes the run.** `go-on` and `lead` keep a scheduled check-in; `orchestrate.md` and `team.md` name
   none, so a `wait_until` or a pipeline waits for the user's next message.
4. **Items at levels 1 and 2 end on a local branch.** Those levels have no gate and no `ship` stage, so no
   alignment page, no push, and no pull request: nothing for the user to review.
5. **A failure calls the user at once.** Exhausted review rounds and a failing test interrupt, where an all-day
   run should park the item and go on.

## Decided by the user (2026-12-18)

- `orchestrate auto` is built: three inboxes reach the user, in batches, and nothing else does. Plan: the day's
  order, then alignment pages. Refine: items that fail the ready check, and blocking scope findings. Review: open
  pull requests with their verdicts, and parked items with the reason.
- Under `auto`, an item at level 1 or 2 is pushed and gets a pull request under the profile's standing yes.
- Under `auto`, a failure parks the item and the queue goes on. Only an `auth` pause interrupts outside the inboxes.
- `go-on` stays a separate engine; no merge with `orchestrate` now.
- Merge, deploy, tracker writes, and messages stay the user's (shared rule 7).
- The command changes below.

## Commands: what changes

| Change | Why | Item |
|---|---|---|
| `implement graph` is removed; a ticket graph is `go-on start` with the tickets folder | Three ways ran tickets in parallel; this one has no state script, and it frees lines in a file at the cap | SKILLS-39 |
| `team <item>` leaves the command table; `orchestrate <item>` is the door, `team who` becomes `orchestrate who` | One pipeline had two commands; the difference is already a profile option | SKILLS-40 |
| The alias `/jsmd routine todo ...` is removed | Two names for one mode | SKILLS-41 |
| `help` is renamed `support` | `/jsmd help` reads as "list the commands" | SKILLS-42 |
| `/jsmd` with no argument, and `/jsmd help` after the rename, print the command table | No command lists the modes | SKILLS-43 |
| `orchestrate` gains `auto`, `status`, and `stop` | A run that lasts a day needs a way to be asked about and stopped | SKILLS-36 |

Considered and not done: merging `overview` into `todo`. SKILLS-37 gives `overview` a job of its own, the one
place that shows what waits on the user across `todo`, `roles`, and `go-on`. Every other mode keeps its name: each
produces a result no other mode does.

## Proposed command table

The target once the items above land. It replaces the example list and the group table in `README.md`, and is what
`/jsmd` prints (SKILLS-43). `Starts`: `itself` (the agent starts it and says so), `asks` (one line, then runs on a
yes), `you` (only when typed).

| When | Command | What you get | Starts |
|---|---|---|---|
| **Decide** | `/jsmd brainstorm` | Independent axes and options, before judging | asks |
| | `/jsmd grill` · `grill docs` · `grill challenge <files>` | A plan with no open questions; `docs` also writes glossary and decision records; `challenge` tests an idea against reference files | asks |
| | `/jsmd wayfind` | A map of decisions for an effort that spans sessions | asks |
| | `/jsmd spec` | One document recording what was decided | asks |
| | `/jsmd tickets` | The spec split into independent slices with blocking edges | asks |
| | `/jsmd brief <id>` | One screen on a task: ask, state, decisions, open questions, people | itself |
| | `/jsmd estimate <item>` | Likely and safe dates (p50, p85) from the team's history | itself |
| | `/jsmd triage` | A category and state for each issue or PR that came from outside | asks |
| **Build** | `/jsmd implement` · `implement revise <PR>` | Commits for one ticket, rigor sized to risk; `revise` answers a PR's comments and failing checks | asks |
| | `/jsmd investigate` | The cause of a failure, reproduced before any fix | itself |
| | `/jsmd review [1-5]` · `review panel` · `review security` · `review post` | Findings on a diff at a rigor level; `panel` adds role reviewers and refuters; `post` puts it on someone else's PR | itself |
| | `/jsmd pr` | The PR body; an unreviewed branch is marked as such | itself |
| | `/jsmd lean` · `lean always` | Every code change is the smallest one that solves the task | asks |
| **Run without me** | `/jsmd orchestrate` · `<item>` · `go <item> ...` · `auto` · `status` · `stop` · `end` · `config` · `who` | Items taken to delivery by role agents, from one item to the whole day (mod `roles`) | you |
| | `/jsmd go-on start` · `status` · `resume` · `stop` | A fixed list or a ticket graph, each task proven by a check | you |
| | `/jsmd lead start` · `status` · `end` | The day as agent sessions you can open and work in; the lead relays | you |
| **Deliver** | `/jsmd watch start` · `round` · `status` · `close <slug>` | A rollout watched in rounds against agreed thresholds; never rolls back | you |
| | `/jsmd validate <id>` | The requester's verdict on each acceptance criterion | you |
| | `/jsmd retro` | Ranked fixes to the environment after a hard session | asks |
| | `/jsmd drift [since <date>]` | Docs that production changes may have made stale, with proposed edits | itself |
| **The day and the queues** | `/jsmd routine start` · `end [date]` · `standup` | The day's plan, the day's record, a standup text | asks |
| | `/jsmd todo` · `add` · `start` · `stop` · `wait` · `back` · `move` · `next` · `block` · `unblock` · `nudge` · `done` · `review` | Personal priorities and each item's state | asks |
| | `/jsmd overview` | What waits on you, in one table | asks |
| | `/jsmd backlog` · `add` · `need` · `refine` · `move` · `pick` · `done` · `review` | A repo's task files: ready work, tracker work, actions only you can do, ideas | asks |
| | `/jsmd metrics [day \| range \| item]` | Where time and tokens went, read from session transcripts | itself |
| | `/jsmd taskdocs` · `show` · `start` · `log` · `scope` · `plan` · `resume` · `adopt <id>` | One folder per tracker item: scope, timeline, plan versions, resume (mod `taskdocs`) | you |
| **Keep context** | `/jsmd compact` | What this chat must keep to continue after a compaction | asks |
| | `/jsmd handoff` | One file that lets another agent or person continue | asks |
| | `/jsmd memory` | A fact stored for later sessions, or stored notes read or pruned | asks |
| **Talk to people** | `/jsmd comms <audience>` · `comms learn` · `comms retro` | A message in your voice; `learn` learns that voice; `retro` reviews what went out | you |
| | `/jsmd support <id>` · `support queue` | Another team's request answered, from intake to their confirmation | you |
| | `/jsmd minutes <transcript>` | Decisions, actions, and open questions, each with a timestamp | itself |
| **Read and learn** | `/jsmd cite` | An answer where every claim has a source you can open | itself |
| | `/jsmd explain` | A message you could not follow, rewritten | itself |
| | `/jsmd guide` | An onboarding guide for a codebase | asks |
| | `/jsmd teach` | A learning workspace that grows across sessions | asks |
| | `/jsmd write` | A skill, AGENTS.md, spec, ticket, or prompt, created or edited | asks |
| | `/jsmd quiet` | A noisy command's output as a compact summary | asks |
| **Set up** | `/jsmd config` · `config <section>` | Personal settings, one section at a time | asks |
| | `/jsmd focus` · `focus always` | Every reply shaped for action | asks |
| | `/jsmd` · `/jsmd help` | This table | you |

## Order of work

1. SKILLS-34: free lines in `orchestrate.md` (`## go` and `## config` move to templates); SKILLS-17 and SKILLS-25
   in the same batch.
2. SKILLS-35: `roles.py go` gets an open queue, its own limit, kept questions, and parked items.
3. SKILLS-36: the `auto`, `status`, and `stop` verbs.
4. SKILLS-37 and SKILLS-38: `overview` as the one inbox, `tickets` and `backlog pick` naming `orchestrate`, and
   `lead.call` opening `orchestrate` when the mod is on.
5. SKILLS-39 to SKILLS-43: the command changes, with SKILLS-42 before SKILLS-43.

A change to the README's mode table or examples needs the public doc site updated in the same sitting.
