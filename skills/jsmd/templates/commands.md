`Starts`: `itself` (the agent starts it and says so), `asks` (one line, then it runs on a yes), `you` (only when typed). The table shows the defaults; `/jsmd` prints it with your conduct settings applied.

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
| | `/jsmd playtest` | A session script and a decision per game build from player observations (mod `gamedev`) | you |
| | `/jsmd perf` | A game performance capture, budgets per system and a comparison across builds (mod `gamedev`) | you |
| | `/jsmd review [1-5]` · `review panel` · `review security` · `review post` | Findings on a diff at a rigor level; `panel` adds role reviewers and refuters; `post` puts it on someone else's PR | itself |
| | `/jsmd pr` | The PR body; an unreviewed branch is marked as such | itself |
| | `/jsmd lean` · `lean always` | Every code change is the smallest one that solves the task | asks |
| **Run without me** | `/jsmd orchestrate` · `<item>` · `go <item> ...` · `auto` · `status` · `stop` · `end` · `config` · `who [level]` | Items taken to delivery by role agents, from one item to the whole day; `auto` runs the day on its own; `who` prints the role map (mod `roles`) | you |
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
| | `/jsmd metrics [day, range, item, or session]` | Where time and tokens went, read from session transcripts | itself |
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
| | `/jsmd write` | A skill, AGENTS.md, CLAUDE.md, or prompt, created or edited | asks |
| | `/jsmd quiet` | A noisy command's output as a compact summary | asks |
| **Set up** | `/jsmd config` · `config <section>` · `config git` | Personal settings, one section at a time | asks |
| | `/jsmd focus` · `focus always` | Every reply shaped for action | asks |
| | `/jsmd` · `/jsmd help` | This table | you |
