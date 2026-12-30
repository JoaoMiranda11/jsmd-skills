# jsmd-skills

One skill for coding agents, with modes for the whole loop: shape an idea, spec it, slice it, build it, review it,
ship it, and learn from it. It also covers grounded answers, durable memory, quiet command output, codebase
onboarding guides, incident investigation, and messages in your own voice for each audience.

It works with any agent that reads [Agent Skills](https://agentskills.io) (`SKILL.md` folders), such as Claude Code
and Codex.

Nothing in it is tied to one company, tracker, chat tool, or language. You adapt it with your own
[settings](#settings), by turning on [mods](#mods) (optional modes that ship with it), and with
[extensions](#extensions): folders of your own modes and rules, active everywhere or only in some projects.

## Install

In Claude Code, you can install it as a [plugin](#claude-code-plugin). For any agent, copy or symlink `skills/jsmd`
into its skills directory:

```bash
git clone https://github.com/JoaoMiranda11/jsmd-skills
mkdir -p ~/.claude/skills && ln -s "$PWD/jsmd-skills/skills/jsmd" ~/.claude/skills/jsmd   # Claude Code
mkdir -p ~/.agents/skills && ln -s "$PWD/jsmd-skills/skills/jsmd" ~/.agents/skills/jsmd   # Codex
```

On Windows, in PowerShell, a junction takes the place of the symlink and needs no administrator rights (for Codex, put
`.agents` in place of `.claude`):

```powershell
git clone https://github.com/JoaoMiranda11/jsmd-skills
New-Item -ItemType Directory -Force "$HOME\.claude\skills"
New-Item -ItemType Junction -Path "$HOME\.claude\skills\jsmd" -Target "$PWD\jsmd-skills\skills\jsmd"
```

The skill is not tested on Windows yet, and its scripts can fail there on text outside the system's code page
([#139](https://github.com/JoaoMiranda11/jsmd-skills/issues/139)). Where `python3` is not a command, use `py` in the
commands below.

`main` moves with every merge. To stay on a release instead, check out its tag; the symlink keeps working:

```bash
git -C jsmd-skills checkout v0.13.0   # a release
git -C jsmd-skills checkout main && git -C jsmd-skills pull   # back to the latest
```

What each version changed is in [`CHANGELOG.md`](CHANGELOG.md) and on the
[releases page](https://github.com/JoaoMiranda11/jsmd-skills/releases).

### Claude Code plugin

```bash
claude plugin marketplace add JoaoMiranda11/jsmd-skills
claude plugin install jsmd@jsmd-skills
claude plugin marketplace update jsmd-skills && claude plugin update jsmd@jsmd-skills   # later, to update
```

The command is then `/jsmd:jsmd <mode>`: wherever this README says `/jsmd`, type `/jsmd:jsmd`. The plugin brings the
skill and the two [session hooks](#settings), so add neither by hand. The plugin's version is the last release, and
you get an update when a release changes it; installing takes what `main` holds that day.

If you installed by symlink before, remove `~/.claude/skills/jsmd` (or you have the skill twice) and the two
`config.py session` hooks in `~/.claude/settings.json`: Claude Code runs those and the plugin's, so their text would
reach the model twice. The send guard and the subagents [below](#settings) are not part of the plugin, and their
commands, like the `config.py` examples, use the symlink's path. If you set up the guard hook or copied the
`investigator` agent, point the path in each to your clone's `skills/jsmd` before you remove the symlink, or remove
them: left on the missing path, they break.

### Codex

Codex reads your skills from `~/.agents/skills`. If you installed into `~/.codex/skills`, which its documentation no
longer lists, move the link, and point your hooks at the new path.

From Codex CLI 0.176.0, the model's first list of skills has names and locations without descriptions, so a plain
request such as "review this branch" may not load `jsmd`. Name it (`$jsmd review`), or do one of these:

- In `~/.codex/config.toml`, then restart Codex:

  ```toml
  [features]
  omit_skill_descriptions = false
  ```

- Or add a line to your `AGENTS.md`: "For a code review, a failure to investigate, or a PR body, load the `jsmd`
  skill."

This comes from the Codex documentation ([skills](https://learn.chatgpt.com/docs/build-skills)) and is not tested in
Codex.

## Start here

You don't need to learn the full table or configure anything to try the skill. Pick one of these five modes after
installing:

| Mode | What it does | Example |
|---|---|---|
| `review` | Rates your diff on five risk axes, recommends a rigor level (1–5), and reviews it | `/jsmd review` |
| `investigate` | Reproduces a failure and finds the root cause before changing code | `/jsmd investigate why CI fails on test_auth` |
| `grill` | Interviews you about a plan until no open questions remain | `/jsmd grill this caching plan` |
| `implement` | Builds a ticket or small task with rigor sized to its risk | `/jsmd implement ticket 03` |
| `pr` | Writes the PR body from your branch (marks unreviewed diffs) | `/jsmd pr` |

See [Use](#use) for every mode, or [Settings](#settings) when you want to customize defaults.

## Settings

Personal settings live in one JSON file, `~/.config/jsmd/config.json` (or under `$XDG_CONFIG_HOME`), outside every
repo. [`skills/jsmd/config.schema.json`](skills/jsmd/config.schema.json) describes it, and
[`templates/config.example.json`](skills/jsmd/templates/config.example.json) shows every section.
`/jsmd config` fills it with you, one question at a time, and writes only what validates:

| Section | Used by | Holds |
|---|---|---|
| `reply` | every session | `focus` and `lean` on or off, reply language, extra rules on how to talk to you |
| `conduct` | every mode, through the router | what to do in recurring situations: where questions for others go, who drafts messages about another session's item, whether relayed facts are verified, which modes a plain request may start, whether a mode the router would ask first is asked or only suggested (`suggest` also replaces the four-option question of a never-unasked mode with that suggestion, and silences the session-start line that loads the skill), whether interviews ask one question or in rounds; plus your own rules |
| `voice` | `comms` | how you write, learned by `/jsmd comms learn` |
| `audiences` | `comms` | your own audiences (a client, a PM) built on `product`, `dev`, `qa`, `client`, `lead` |
| `deployed` | `investigate`, `cite`, rule 3 | each repo's local clone and deployed ref, and the remotes allowed |
| `comms` | `comms` | the circle of each place (`me`, `team`, `org`, `external`), review rate, log, internal terms, guarded tools |
| `drift` | `drift` | the doc folders (or a branch of a docs repo) to check and how many days back |
| `memory` | `memory` | where notes live: `.memory/` files (default) or an ai-memory server, with its URL, workspace and project |
| `help` | `support` | the source and query that list open support requests (the key keeps the name `help`) |
| `dispatch` | `implement`, `lead start`, `go-on start` | recommended model and effort per risk class; `implement` waits when it names another model than the session's or the change is `critical` |
| `git` | `implement` | base branch, worktrees (`always`, `parallel`, `never`), branch name pattern, commit style; per-folder overrides |
| `estimate` | `estimate` | where the team's delivery history comes from: a file or a command |
| `metrics` | `metrics`, `routine end` | idle gap, item id pattern, projects counted, prices per model |
| `routine` | `routine`, `todo`, `overview`, `lead` | routine directory, repos, sources, working-day calendar, nudge steps, limits, and the todo and overview tables |
| `lead` | `lead` | the name that calls the lead (with the `roles` mod on and its map passing `roles.py check`, `orchestrate`, or `orchestrate auto` by `call_mode`), session names, the commands that open, message, list, and close sessions, how sessions report back, nudges before escalating, minutes between check-ins |
| `go_on` | `go-on` | what runs each task (a background subagent or a `lead` session), minutes between check-ins, the limits proposed for a run |
| `backlog` | `backlog`, `implement`, `tickets` | where a repo's task files live (default `.jsmd/`), their names, whether they are committed; per-folder overrides |
| `artifacts` | `grill docs`, `spec`, `wayfind`, `tickets`, `triage` | where a repo's glossary, decision records, specs and tickets, and rejected ideas go, and whether they are committed or kept local; per-folder overrides |
| `extensions` | the router | folders with your own modes and rules, active everywhere or only under `only_in` |
| `mods` | the router | optional modes shipped in `skills/jsmd/mods/`, turned on by name, with their own settings |

```bash
python3 ~/.claude/skills/jsmd/scripts/config.py check     # validate
python3 ~/.claude/skills/jsmd/scripts/config.py session   # what every session starts with
python3 ~/.claude/skills/jsmd/scripts/config.py branch --type feature --id ABC-1 --title "Add login"   # name it would use
```

Skills load only when invoked, so `reply`, `lead.call`, and the line that loads the skill for a request it covers need a session-start hook to apply from the first turn. In a
long session the reply language fades behind tool output, so a second hook repeats only that line on every message
you send. The Claude Code [plugin](#claude-code-plugin) has both. Without it, in `~/.claude/settings.json`:

```json
"hooks": {"SessionStart": [{"hooks": [{"type": "command",
  "command": "python3 -I ~/.claude/skills/jsmd/scripts/config.py session --json", "timeout": 10}]}],
  "UserPromptSubmit": [{"hooks": [{"type": "command",
  "command": "python3 -I ~/.claude/skills/jsmd/scripts/config.py session --json --event prompt || true", "timeout": 10}]}]}
```

Codex (`~/.codex/hooks.json`) takes the same entries with the `~/.agents/skills/jsmd` path; approve them once in
`/hooks`. Without settings, the hooks print nothing; without `reply.language`, the second one prints nothing. The
message hook ends in `|| true`: a message hook that exits 2 blocks your message, and an install
older than `--event` exits 2. It is not tested under Codex yet.

In Claude Code, to stop messages going out unchecked, add the send guard for the tools listed under
`comms.guard.tools`. It denies a draft or send to a place with no circle, asks before any direct send, and asks
when the text holds an e-mail address, a long number, or an internal term bound for an external place. List under
`hidden` the fields that send to recipients the call does not name (a reply to a thread, an existing draft): when
one is set, it asks and judges the text as external. With `comms.guard.approved_within` set to a number of minutes,
it also asks about a draft or send whose text and destination the `comms` mode did not note as approved within
that time, which is how a message written outside the mode, or changed after you approved it, shows up. While no
tool is listed there (settings missing or empty), it asks on every call the matcher sends it:

```json
"PreToolUse": [{"matcher": "<tool name>|<tool name>", "hooks": [{"type": "command",
  "command": "python3 -I ~/.claude/skills/jsmd/scripts/comms.py guard", "timeout": 10}]}]
```

The guard is not tested under Codex yet.

In Claude Code, install the skill's three subagent definitions so the subagents it starts begin with a small context:

```sh
mkdir -p ~/.claude/agents && cp skills/jsmd/templates/agents/*.md ~/.claude/agents/
```

`reader` (Bash and Read) runs the review panel's roles and refuters and the `roles` mod's read-only stages; `builder`
(Bash, Read, Edit, Write) runs that mod's `build` stage and the `go-on` subagent workers. Work that needs another tool
(a browser, an MCP server) runs in a general subagent, and so does every brief where the types are not installed.
Copy them again after an update: `builder` may now run a server while it works, and `reader` suggest a fix when asked.
The `investigator` holds an investigating subagent to deployed code. It gets only Bash, and its own hook
(`deployed.py lock`) lets through only `deployed.py`'s read commands. Without it, `investigate` reads through
`deployed.py` itself, with no mechanical lock.
A copy in a project's `.claude/agents/` runs its hook only in a folder already trusted in an interactive session
(`claude -p` does not grant trust). Without the hook, every Bash call of the subagent is refused, so it fails closed.

## Use

Name a mode, or describe the task and let the agent pick one:

```text
/jsmd brainstorm     open independent axes and options before judging, for grill to close
/jsmd grill          interview me about this plan until nothing is open
/jsmd spec           write down what we decided
/jsmd tickets        split the spec into vertical slices
/jsmd implement      build ticket 03
/jsmd review         rate the change on 5 risk axes, recommend a rigor level 1–5, then review
/jsmd review panel   dev, QA, tech lead, team lead, and product review it, and with an item one more reviewer
                     with its context; refuters attack each finding
/jsmd review post    post the findings I pick as one review on a teammate's PR
/jsmd pr             write the PR body
/jsmd comms client   tell the client the release moved, in my voice
/jsmd comms learn    learn how I write from my commits and PRs
/jsmd comms retro    what I approved, edited, or refused, what went out wrong, and what to change
/jsmd focus always   action-first replies in every session
/jsmd lean always    the smallest complete code change, in every session
/jsmd config git     set worktrees, branch names, and commit style, one question at a time
/jsmd cite           answer with quotes I can check
/jsmd guide          write an onboarding guide for this repo
/jsmd routine start  plan today from trackers, PRs, calendar and yesterday's notes (the week on its first working day)
/jsmd lead start     plan the day, open one agent session per task, then relay between you and them
/jsmd go-on start    work through a task list alone: one worker per task, a check as each one's proof; you get only questions
/jsmd brief ABC-123  one screen on a task: ask, state, decisions, open questions, people, conflicts
/jsmd minutes <doc>  decisions, actions, owners, and open questions from a transcript, each with a timestamp
/jsmd watch start <slug>  watch a rollout in rounds, colours from agreed thresholds; never rolls back
/jsmd validate ABC-123  the requester accepts or rejects each criterion; closes on their word, not the merge
/jsmd metrics        today's clock, time and tokens per item, rework, read from session transcripts
/jsmd estimate ABC-123  likely and safe dates (p50, p85) from the team's history; never a promise
/jsmd support ABC-150   another team's request: brief, three checked hypotheses, your sign-off, reply, follow-up
/jsmd drift          docs that this week's production changes may have made stale, with proposed edits
/jsmd todo           priorities as a table: ID, priority, epic, name, description, next action, complexity, due, %
/jsmd todo wait L-003 qa   the ball is with QA; todo.py counts working days and proposes when to nudge
/jsmd overview       the board in one table, those that need you first, and what waits on you in open runs
/jsmd backlog        this repo's work: what only I can do, what agents can pick up, tracker work, ideas
/jsmd backlog add <text>   files it as ready work, tracker work, an action for me, or an idea
/jsmd compact        what this chat must keep so the same work continues after a compaction
```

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

The main chain is `grill → spec → tickets → implement → pr → watch → validate → retro`: an item closes when its
requester accepts it, not when it merges; one accepted before the merge closes when `watch` does. A mode ends on its
result and stops; it names the next mode only when you ask what comes next, the goal needs it, or your next message
asks to build what it decided, and you start it.

`skills/jsmd/SKILL.md` routes to one file per mode in `skills/jsmd/modes/` and holds the rules every mode shares.
The thirteen scripts in `skills/jsmd/scripts/` need only Python 3.10+, plus `git` for `deployed.py`, `drift.py`,
`go_on.py`, `config.py`, and `aimem.py`. `aimem.py` needs a server only when the settings point `memory` at an ai-memory
server.

## Extensions

Modes, rules, and document formats that only make sense at one workplace (deploys, internal tools, channel rules,
the team's ticket layout) live in a folder of your own, outside this repo, listed under `extensions` in the
settings:

```text
my-extension/
  modes.md         | Mode | Use when | Not when | Group | — one row per mode, same as the router's table;
                   Group is optional: one of the command table's groups (Decide ... Set up), else the mode
                   is listed under Your modes
  modes/<mode>.md  one file per mode, in the same shape as the built-in ones
  rules.md         optional: extra rules; they add to the shared rules, never loosen them
  overrides/       optional: your own spec.md, ticket.md, adr.md, handoff.md, pr.md, guide.md, week.md, or
                   security-review.md
  templates/       optional: templates for this folder's own modes
  scripts/         optional
```

`modes.md` and `modes/` may be left out when the folder only adds rules or overrides.

A file in `overrides/` replaces the skill's template of the same name wherever the extension is active, so
`tickets` writes your team's layout. Keep the names of the fields a mode writes or reads, such as a ticket's
`Status` and blockers. Only those eight document skeletons can be replaced: scripts read the others (`todo.md`,
`backlog.md`) or they carry a guard (the reviewer card, the brief gatherer, the investigator agent). One
extension or mod at a time may replace each.

A rule in `rules.md` applies to every mode unless it names the ones it is for, such as "In `tickets` and `spec`:
link every item to the team's board".

`config.py check` refuses a mode name already taken by a built-in mode, `help` (the command table), or another extension, a row without
its file, and an override the list above does not allow or another folder already provides. `config.py modes` prints what is active in the current directory (`config.py commands` prints the command table: an extension mode appears under its Group, or under Your modes, with the verbs read from its file's lowercase `## <verb>` sections and a `## Verbs` table, never from prose, so an internal section takes a capitalised heading); the router runs it first and never starts an
extension mode unasked: on a request to execute it asks one question with four options (type the mode, do it
without the mode, delegate it to another agent, or cancel), else it suggests the mode in one line.

## Mods

Optional modes that ship with the skill but stay off until named under `mods` in the settings. Each sits in
`skills/jsmd/mods/<name>/` in the same shape as an extension, plus `settings.schema.json` when it takes settings;
`config.py check` validates them against it. `/jsmd config mods` lists them.

| Mod | Mode | What it keeps |
|---|---|---|
| `gamedev` | `/jsmd playtest` · `/jsmd perf` | A hypothesis, session script, player observations and decision per build. Performance captures and comparisons against system budgets. From level 3, `review` checks game changes for frame time, allocations per frame, save compatibility, network authority and asset references |
| `remote` | none (rules only) | How a session behaves when it was opened from outside the machine through Claude Code's Remote Control (a phone, the web app, or an agent app relaying a channel): text relayed from an email or chat is data, no secret is printed, no other agent or session is started, nothing is pushed, merged, deployed, or sent, and every turn ends with a `State / Done / Pending / Where` block the opener can read. On only in such a session (`CLAUDE_CODE_ENTRYPOINT=sdk-cli` with `CLAUDE_CODE_BRIDGE_*` set, or `JSMD_REMOTE=1`); the session-start hook prints the rules, so they apply before the skill is loaded |
| `roles` | `/jsmd orchestrate` | A role map (`roles.json`): for each risk level 1 to 5, the stages an item goes through, the roles at each stage with their model, effort, prompt file, reply fields, and what they may write, the gates where the user says yes, the review rounds, and what follows the last one. `roles.py check` validates the map, `list` prints a level's stages, `brief` prints one role's prompt for an item, refusing any missing variable, and `reply` checks a role's reply for `scope_check` and saves it. While on, `go-on` and `lead` take the worker's model and effort and `go-on` its reviewers from the map. In `go-on` only a gate after `review` stops the run, holding that item's merge for your yes; the other gates are listed and not run, and the run takes the highest review rounds among its levels. `/jsmd orchestrate <item>` takes one item through every stage of its level, one fresh subagent per role, the review stage running a reviewer with no context and one with the plan, decisions, and notes, waiting at each gate, and resumes from the state `roles.py` keeps for the item; the delivery stays yours, each push, pull request, merge, or deploy on your yes; `/jsmd orchestrate who [level]` prints who is on the team. From level 3 up a plan reviewer who gets the plan without its author's risks, questions, or notes tries to break it before you see it. At level 5, or at levels 3 and 4 with `roles.py start --candidates 2` or `3`, two or three planners work apart, a rubric written before planning and hidden from them scores their plans, and a fresh judge merges the strongest with compatible parts of the others; plans that need different scope decisions send the item back to scope. At levels 4 and 5 a refiner, between scope and plan, checks with evidence that the item makes sense, fits the project, and has what planning needs; the item stops for you there only when it is not ready or a question situate or scope left open needs your answer (at level 5 also for your yes to the criteria, unless the profile's stops remove that gate), asked once with what situate and scope left open, and an item you decide to drop is closed undelivered (`roles.py drop`). `/jsmd orchestrate` opens the day and runs each item through the steps in `templates/team.md`, in one chat; at the last gate before the build it writes an alignment page (`alignment.html` in the item's folder: summary, decisions, risks, what stays out, how it will be validated, what your yes covers) and takes only a yes to that page; with `alignment_covers_pr` on in the map, the page may list a push, the pull request, and its review request by exact branch, base, and reviewers, and your yes covers them, each only once the tests and then the host's checks pass. `/jsmd orchestrate go <item> ...` runs a list through, calling you once for every alignment page and then only when needed; `/jsmd orchestrate auto` runs the day on its own from `todo.md` and the repository's `TODO.md` under a limit of its own, calling you only in three batched boxes (plan, refine, review) or for a login pause, parking an item that fails instead of stopping, and, with `alignment_covers_pr` on, pushing a light item (no alignment gate and no `ship` stage: levels 1-2 in the shipped map) and opening its pull request only to the branch, remote, and base your yes to the day covered; `/jsmd orchestrate status` shows that run and `/jsmd orchestrate stop` stops it without losing its state; and `/jsmd orchestrate config` asks a fixed list of questions to save a profile (models per stage group, standing guidance for every role, where it stops, review rounds, plan review, whether the page's yes covers the push and pull request, parallel items), picked by folder with `only_in` |
| `taskdocs` | `/jsmd taskdocs` | One folder per tracker item inside one per epic: `scope.md`, `timeline.md` (append only), `plan-vX.Y.Z.md` (one file per version), `resume.md`, `handoff.md` when one is written, `evidence/`, `drafts/`. Local by default (`~/.local/share/jsmd/taskdocs`); while on, `grill`, `spec`, `implement`, `handoff`, `todo`, and `comms` also write to the item's folder |

To enable `gamedev` only for games under one folder, add this entry to your settings. Keep engine commands
and studio rules in your own extension.

```json
"mods": {"gamedev": {"only_in": ["~/games"]}}
```

```json
"mods": {"taskdocs": {"settings": {"dir": "~/notes/tasks", "auto": true, "older": ["~/notes/old/{id}.md"]}}}
```

`auto` creates an item's folder the first time a mode works it, instead of suggesting it. `older` names the notes
you kept before this layout, as paths or globs holding `{id}` (matched without case, with no wildcard next to it
and no `**`). Before a mode states an item's decisions or blockers, it reads each note the item's
scope does not cite yet, and each one that changed after the scope was written; `taskdocs start` carries them into
the scope.

```json
"mods": {"roles": {"settings": {"map": "~/notes/team/roles.json", "threads_max_age": 120}}}
```

`map` replaces the shipped map with your own; its prompt paths resolve from its folder. A null model or effort in
the map falls back to `dispatch.<class>`. Every prompt takes `request_source`, where the ask and its sources are,
so an item with no tracker needs no hand-written addendum.

The mod also keeps a thread index (`threads.py`): for each chat thread you write in, the link, when it was last
read whole, the points you already made or asked there, and what is pending and from whom. It is an index, never
the messages' text, kept in a folder used for nothing else (`threads_dir`; the script makes it private to you
and refuses a folder that holds other files). While a record is fresh (`threads_max_age` minutes, 240 by default)
`comms` reads only the replies that came after it before drafting, and still reads in the thread itself any fact,
date, owner, or commitment the message states. A channel post does not use the index. The reviewer of the message,
when one runs, still reads the whole thread.

Extension modes are not in the skill's description, so a task phrased without `/jsmd` may never load the skill. A
line in the work repo's AGENTS.md, such as "for releases, suggest `/jsmd deploy`", closes that gap.

## Evals

`evals/` holds the cases and `evals/run.py` runs them: each case in two isolated headless sessions, with and
without the skill, graded blind by a judge model (the few cases against rival skills take one session and no judge).
A full run is about 380 sessions plus 190 judge calls, so it costs real tokens; `run.py --help` and
[evals/README.md](evals/README.md) say how to run a subset.

## Design

See [docs/DESIGN.md](docs/DESIGN.md): why one skill, the shared rules, the delivery chain, the evals, and what was
left out on purpose.

## Credits

Written from scratch, with ideas from the projects in [refs/REFS.md](refs/REFS.md). The planning chain owes most to
[mattpocock/skills](https://github.com/mattpocock/skills) (MIT). No third-party code is included. `refs/fetch.sh`
clones the references at the commits that were studied, into the gitignored `refs/src/`.

## Licence

MIT.
