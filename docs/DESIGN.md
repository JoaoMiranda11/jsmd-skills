# Design

## One skill, many modes

`SKILL.md` is a router: a table of modes, the rules they share, and where artifacts live. Each mode is a file the
agent reads only when it runs that mode, or when the mode that runs sends it there.

- **Why one skill.** The shared rules (cite, verify, do not repeat side effects, do not copy) are written once instead
  of in every skill. Installing one folder gets the whole loop, so there are no missing dependencies between skills.
- **Cost.** Only the description (about 1,000 characters) is in context at the start of a conversation. The router
  body loads when the skill is invoked, and a mode file only when that mode, or one that points to it, runs. Templates
  and scripts load only when a mode points to them. A part of the router or of a mode that only some cases need sits
  in a template, and the condition that sends the agent there stays behind.
- **Three tiers.** Without an explicit `/jsmd <mode>`, modes that only read and answer start by themselves, after
  one line saying which mode was taken. Modes that write files, settings, or the course of the conversation are
  asked first in one line, and a plain yes runs them with no retyping (`conduct.offer: suggest` turns that back
  into a suggestion). Modes that start agents that change things, spend a run's budget, or reach people outside
  never start unasked (`brief` and `investigate` start one that only reads): on a request to execute, the reply ends
  with one question offering four options (type the mode, do it without the mode, delegate it to another agent, or
  cancel), and nothing is written before the answer; any other request gets a one-line suggestion.
  `conduct.start` lifts a built-in mode to the first tier. A mode's own ending still names the next mode as a fact,
  never as an offer: the ask belongs to the user's next request, not to the end of finished work.
- **Trade-off.** One description has to cover every trigger, so automatic routing is coarser than with separate
  skills. To be exact, the user can name the mode: `/jsmd <mode>`. When two modes fit, the router asks instead of
  guessing.
- **The description decides whether the skill loads at all.** Evals showed a router rule cannot fix what happens
  before the router is read. The description therefore opens with its trigger branches, says to prefer `review` over
  a generic code-review skill (a bundled one took diff reviews otherwise), and keeps the mode argument for the
  user: the agent loads the skill with no argument, because a mode it passed itself read as the user's choice.
- **A mode ends on its result.** The next mode lives in the file's `Next:` line, for the agent; no step offers it
  to the user. A closing "want me to run X?" made finished work read as unfinished, so the router, `focus`, and
  every mode keep the reply ending on what was done.

## Settings and the always-on part

Everything personal sits in one JSON file outside the repos, checked by `config.py` against
`config.schema.json` (stdlib only, so the validator covers just the keywords the schema uses; a test keeps the two
in step). A mode reads only its section: `routine` reads `routine`, `comms` reads `voice` and `audiences`,
`implement` reads `git`. The `config` mode writes through `config.py set`, which refuses any change that would
leave the file invalid, so a typo in a hand-edited key cannot switch every setting off at the next session start.

`reply` is the one section that must act before any mode runs, and a skill's body loads only when invoked. So a
session-start hook runs `config.py session`, which prints the reply settings and, for each of `focus` and `lean`
that is on, the Steps and Pitfalls of its mode file (measured: about 3,500 characters for `focus` and 2,700 for
`lean`, roughly 880 and 680 tokens at four characters a token) per session, read from the mode file so the
rules have one source. `lean` rides on the same hook because most code is written outside `implement`, where a
rule loaded only with that mode would never apply.
The hook prints nothing without settings and never fails a session.

## Extensions

Workplace-specific modes and rules sit in folders outside this repo, listed under `extensions`. The router runs
`config.py modes`, which prints the routing rows and `rules.md` of each extension active in the current directory.

- **Modes are never overridden; document templates may be.** A mode name has one owner: `check` refuses a name
  already taken by a built-in or an earlier extension. To adjust a built-in mode, an extension writes a rule in
  `rules.md`, and a shared rule wins over it. A team's own format for a spec, ticket, ADR, handoff, PR body,
  guide, or week plan goes in `overrides/`: those skeletons carry layout, not behaviour. So does a security-review
  checklist, which holds the team's own stack and issues under the same section letters. The rest stay fixed,
  because a script parses them (`todo.md`, `backlog.md`) or they hold a guard (the reviewer card's JSON, the brief
  gatherer's limits, the investigator's lock). Each template has at most one replacement, so the result never
  depends on load order.
- **Scoped.** `only_in` keeps an extension's modes and rules out of unrelated projects. A linked worktree is
  matched as the same folder in its main checkout, since worktrees usually sit outside the repo's folder.
- **Asked, not started.** Extension modes often touch real systems, so the router never starts an extension mode
  unasked: a request to execute gets the never-unasked tier's four-option question, any other a suggestion.
- **Never blocks.** A broken extension is skipped with a one-line warning; the built-in modes keep working.

## Mods

A mode that is useful to many people but changes how other modes write (where a plan or a handoff lands, say)
ships in `skills/jsmd/mods/` and stays off until the user names it under `mods`. A mod has the shape of an
extension and goes through the same loader, so the same rules hold: one owner per mode name, `only_in`, never
started unasked (the four-option question on a request to execute, else a suggestion), skipped with a warning when
broken. Mods load before extensions, so an extension cannot take a
mod's mode name. Its settings live in the mod's entry and are checked against the mod's own
`settings.schema.json`, so the main schema does not grow with every mod.

## Rigor sized to risk

`implement` rates the same five axes `review` uses and turns them into a class (`trivial`, `standard`,
`critical`), so building and reviewing never disagree on how risky a change is. The class decides which modes must
have run first; the review level comes from the same ratings and the size of the diff, so a small change to
sensitive code is not reviewed like a large one. The class also picks the recommended model and effort from
`dispatch` in the settings, and the agent waits when that names another model than the session's or the change is
`critical`: model names go stale, and the cost is the user's call. Otherwise it shows the recommendation and goes on.

`implement` reviews before it commits, so `review` accepts a working tree as its target: it diffs against the base
and reports `working tree, not pinned` instead of a sha. The base is the one the `git` settings name, else the
remote's default branch, so a repo that branches from `develop` is not reviewed against everything unreleased.

## Shared rules and where they come from

| Rule | Came from |
|---|---|
| Cite `path:line@sha`; mark `(inferred)` and `(to confirm)` | Onboarding guides written for large production codebases; langextract offsets |
| Code beats docs; report drift with both sides | The same guides, where docs, wikis and agent files had drifted |
| Read the ref that runs | The same guides: the working tree is not production |
| Done means verified | ralph (a marker in the output is not proof), langflow (an empty error list from a failed check), a review of a private team's operations skills (a green dry run taken as proof, an empty or rate-limited answer counted as zero) |
| Check before repeating a side effect | llama-agents, langgraph, n8n idempotency keys |
| Point, do not copy | mattpocock/skills handoff and implement-spec |
| The user decides | mattpocock/skills grilling, triage, retro |
| Owners and dates need a source | The author's own work agent, where a guessed owner or a promised date in a draft was the costliest slip |
| Do not fix outside the task in passing | The same agent: silent side fixes hid scope changes from review |
| Agents read agents in a fixed shape | The same agent: subagent prose read by another step was misparsed |
| Change live systems from a plan file | The same review of operations skills: an edit wider than its preview, a protection left off after a failed step, a first match taken from an ambiguous selector |

## Left out on purpose

- **A catalogue or loader for many skills** (openskills, voltagent): one skill does not need one.
- **Embedding routers** (semantic-router): the mode table plus "ask when two fit" is enough.
- **A model judging contradictions on every memory write** (graphiti): `memory` checks only notes on the same
  subject, and ids come from the procedure, not the model (mem0).
- **Telemetry on by default** (mem0, cognee): nothing here phones home.
- **Fuzzy citation matching** (kotaemon): `find_quote.py` refuses instead of guessing.
- **Executing user-supplied code by design** (langflow).

## Delivery ends with the requester

The main chain is `grill → spec → tickets → implement → pr → watch → validate → retro`. Merging and
deploying do not finish an item: `watch` checks the rollout against thresholds agreed before it, and `validate`
asks the requester to accept or reject each criterion, through `comms`, with the wait kept by `todo.py`. Silence
never counts as acceptance. When a ticket names an environment for acceptance, such as staging, `validate` runs
there before the merge.

## Versions

`CHANGELOG.md` is the one place a version's notes are written. Each user-visible change adds its line under
`Unreleased` in the same commit, because a commit is the only moment the agent still knows why it made the change.
A release renames that section and tags `vX.Y.Z` on `main`; the tag runs `release.yml`, which copies the section
into the GitHub Release. The release is derived, never edited by hand, so the two cannot disagree. The docs site
reads the same file: its build check fails when the version badge or the Changelog page lags behind it.

## Evals

`evals/` holds cases for testing the skill against a baseline without it: routing (including near-misses that must
not trigger), the review level each change should get, and shared rules inside modes that do not repeat them. It
sits outside `skills/jsmd/`, so it never reaches an agent's context.

- **Runner.** `evals/run.py` builds a small synthetic repo (an order service with a deployed ref, tickets, a stale
  doc, a meeting transcript, and a fake tracker), with dates relative to today, and runs every case twice in
  headless Claude Code: with this checkout's skill and without it.
- **Isolation.** Both arms skip user settings, hooks, CLAUDE.md, MCP servers, saved memory, and bundled skills, and
  run with an empty HOME of their own, so the only difference is the skill. That stops an arm from finding the
  installed skill under `~`, not from reading it by path: `report` lists every base arm whose tool calls name the
  skill or this checkout, for a person to check in the transcript. `--bundled` keeps the bundled skills to test
  routing against them.
- **Grading.** A judge model grades both arms under random labels, one verdict per expectation, quoting the
  transcript. A check only one branch of the fixture reaches gets its own case, or it fails for the wrong reason.
- **Limits.** A case is one turn unless it lists `followups`, so expectations about later steps need them. Extension
  modes cannot be in the description, so without `/jsmd` they are reached only when the skill loads for another
  reason.

## Scripts

- `quiet_run.py` keeps failures, their context and the tail, and falls back to raw output when compacting would not
  shrink it or would drop a signal line (the never-worse guard, from rtk). A failing run with no line that can
  explain the failure (TAP `not ok` counts; a warning, a count of zero errors, or a file named `error.c` does not)
  prints raw up to `--raw-cap` lines, then compacts with a warning. The header names the raw log only when the
  command failed or lines were left out: otherwise everything is already on screen.
- Scripts print JSON with no indentation, since an agent reads it; the JSON files they write stay indented.
- `todo.py` keeps item state as append-only events and computes every number the `todo`, `overview`, and `routine` modes
  show: working days (weekdays and a holidays file kept outside the repo), the nudge step to propose
  (one step at a time, never skipping), limits, and which overview rows need the user and in what order. It records
  no event that would double-count: a second `start` of an active item records nothing and says so, and an event
  that contradicts the state is refused. It is also the one writer of single items in `todo.md` (`move`, `next`,
  and the line that follows a `wait`, a `back`, or a `done`, which takes it to the day file): several sessions
  share one board that has no history, so an edit holds a lock, replaces the file with one rename, keeps every
  byte outside the item it moves, and refuses a board it cannot read or write whole. A `wait` or `back` moves the
  line only while the item is still in the state its event left, and `done` reads the day file again right before
  its rename, so a hand edit there is kept. The event is written before the board is
  touched and a board that cannot follow is reported, not raised: a failed command would be run again and
  record the event twice.
- `lead.py` owns the `lead` ledger because a model editing a markdown table by hand added cells and rows: it keys
  each row by the session's name (never a launcher's address), replaces only the cells it is given, stamps the
  last contact itself, and refuses a row it cannot read whole instead of repairing it. It writes through
  `todo.py`'s `edit`, so the lock, the single rename, and the refusals are the board's, not a second copy.
- `comms.py` holds what `comms` must not judge by eye: the circle of a place (first matching glob in the settings,
  never a guess), whether a fact may go there, the 1-in-N review sample, and a log of decisions without message
  text. Its `guard` command is a PreToolUse hook: it denies unclassified places, asks before any direct send, and
  asks on sensitive-looking content, naming the kind of data without quoting it. Every recipient is a place of
  its own: a tool may list several destination fields (to, cc, bcc), a field with several addresses is split,
  and one it cannot read is asked about, never dropped. A tool can also send to people the call does not name
  (reply-all, an existing draft); the settings list those fields as `hidden`, and when one is set the guard asks
  and judges the content as external. On its own error, or with no guarded tool in the settings, it asks; it never
  lets a call through silently. The guard sees only the call, so a message written with no card, check, or review
  looked the same to it as one that had them. The mode runs `comms.py approved` on the call's arguments after the
  user's approval, before every delivery; with `comms.guard.approved_within` set it leaves a note, and the guard
  asks about a call with no matching note. The note is a digest of the whole call, recipients field by field and
  every other argument as it is: a note per place would cover every later message to that place, one made at the
  circle check would miss a fact the user released, and one of the text alone would pass the same text with
  another switch set. Notes hold no text and no recipient, a new one drops those older than a day, and only the
  file's tail is read, so a damaged or huge file can only make the guard ask. It is a setting because it adds a
  question to every message written outside the mode. A session can still run `approved` on its own text: the
  note says the mode's last step ran, not that the user saw the text.
- `deployed.py` makes shared rule 3 mechanical: it reads only at the sha of each repo's deployed ref and prints
  every line as `path:line@sha`. Its `lock` command is a hook declared inside the investigator subagent's own
  definition, so it applies only while that subagent runs: with Bash as its only tool and every command but
  `deployed.py`'s reads denied (no pipes, chains, redirects, substitution, or anything the shell would expand;
  only single quotes make those characters literal), it cannot reach the working tree.
  The ref can move while an investigation runs, so the caller fetches once, takes the sha from `ref`, and every
  read carries it as `--sha` (a commit in the ref's history, or it is refused). Under the lock a read without
  `--sha` and any `--fetch` are denied: one answer cites one commit.
- `watch.py` fixes a rollout watch's thresholds and baseline before the first round, so each round's colour is
  arithmetic, not an impression. A source with no number is `unknown` and counts as yellow, never green. It
  computes the next round's time from the plan, which keeps scheduling one-shot, and checks the end condition on
  close.
- `go_on.py` is what lets `go-on` run without the user: the plan is frozen at `start`, and a task becomes done
  only inside `check`, which runs the plan's own command on an attached worker's work and writes the receipt
  (exit code, sha, worker, log). The work must be committed in the work tree attached to the attempt, on a
  commit that builds on the one the claim recorded: the run branch's tip, so a task sees the tasks it follows.
  A done task's dependents, the final check, and the end of the run wait until `merged` shows its sha in the run
  branch, so a merge lost to a crash or a conflict cannot be skipped. There is no `done` verb, so neither a worker nor
  the manager can declare one. A retry after a failure must say what changed, a reviewer cannot be the attempt's worker,
  and three failed attempts in a row stop the run until the user resumes it, the breaker from ralph-claude-code; an
  attempt lost for reasons outside the work is released instead, which neither counts nor trips it. Budget counts only
  minutes with a worker running and no question open on its task, so a night waiting on an answer does not use it up. As
  in Symphony, the state is rebuilt from disk: a manager that crashed between `claim` and `attach` finds the attempt
  with no worker and looks for it before dispatching again, and a torn last line from a crash mid-write is dropped.
- `metrics.py` measures time from what ran, not from marks the user may forget: consecutive messages of a
  session within an idle gap form an active period, the clock is their union across sessions, and per-item time
  sums each session separately. A session's item comes from its branch, then its first message. Nothing is
  indexed or stored; costs appear only with prices the user sets, since a built-in price table goes stale.
- `estimate.py` dates an item from the team's delivery history: p50 and p85 working days to ready and to
  production, over items of the same size and type, falling back to looser matches when fewer than eight fit.
  Below eight rows in all it refuses: a date measured from a handful of items looks precise and is not.
- `drift.py` matches the commits that reached each repo's deployed ref against the globs each doc lists under
  `## Source of truth`. The matching is deterministic, so the same week gives the same list; only the proposed
  wording goes through the model, and the user accepts each edit. A doc without that section links only by its
  name in a commit subject, and is reported as weak.
- `find_quote.py` finds a quote verbatim, computing line numbers on the original text (notebooklm-lite stored
  offsets taken before `.strip()`), and refuses when the quote is missing, ambiguous, or too short.
- `aimem.py` keeps `memory` notes in an ai-memory server when the settings opt in, over its MCP tools, with the
  same ids and rules as `.memory/` files. Rules become server preconditions: `create_only` refuses a duplicate id
  and `expected_page_id` refuses an update over someone else's change. `depends_on` is ai-memory's own
  `source_files`, and `check` turns a changed dependency into `stale` feedback that its lint lists; a commit
  missing from the checkout is `unknown` and records nothing. The note and a `jsmd/INDEX.md` line go in one atomic
  batch, since ai-memory's search ranks and cuts results and cannot list every note. With the server down it
  writes nothing, so notes never split across two stores.
