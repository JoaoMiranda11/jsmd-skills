# taskdocs

Keeps one folder per tracker item, inside one folder per epic: `scope.md`, `timeline.md`, `plan-vX.Y.Z.md`,
`resume.md`, `handoff.md` (from `handoff`), `evidence/`, `drafts/`, and `.id`, the item's exact id, so two ids
with one folder name never share it. Run as `/jsmd taskdocs [verb] [id]`.

## Setup

1. Every path comes from `scripts/taskdocs.py` (this mod's folder); never build one by hand. `where <id>` prints
   the item's folder and files (`dir: null`: no folder yet) and, under `older`, the notes kept before this layout,
   each with its `state`.
2. The root is local by default (`mods.taskdocs.settings.dir`). Never commit it, push it, or copy it into a repo
   unless the user names that place.
3. Write in the user's reply language; keep the templates' headings.

## Verbs

| Verb | Does |
|---|---|
| (none) | `taskdocs.py list`: each epic with its items and their last event |
| `show <id>` | The item's resume, its last five timeline lines, and its latest plan version |
| `start <id>` | Create the folder and fill the scope from the tracker |
| `log <id> <event>` | Add one line to the timeline |
| `scope <id>` | Update the scope from the conversation, a grill, or a spec |
| `plan <id> [major or minor or patch]` | Write the next plan version |
| `resume <id>` | Rewrite the resume and the item's row in `epic.md` |
| `adopt <id> [folder]` | Bring older notes into this layout: a folder, or the paths `where` lists under `older` |

## start

1. Read the item in the tracker, through the source in `config.py get routine.sources` (the skill's `scripts/`)
   that matches its id: title, link, and parent epic with its title. When no source reaches the tracker, ask the
   user for them in one line and say the tracker was not read.
2. Run `taskdocs.py init <id> --title <title> --link <url> [--epic <epic> --epic-title <title>]`. Without an
   epic, leave `--epic` out: the item goes under the `no_epic` folder.
3. Fill `scope.md` from the ticket: problem, goal, and the acceptance criteria it states, each with its source.
   Leave a section empty rather than guess; put each gap under Open questions with who can answer it.
   - A criterion is what the ticket labels as one (acceptance criteria, "done when"), in a field of its own or inside
     the description. The rest of the description is not one, a checklist with no such label included, even when it
     says when or how the work is done: it fills Problem and Goal. With none, leave Acceptance criteria empty and add
     the Open questions row "The ticket states no acceptance criteria: what are they?" with who can answer; when the
     tracker was not read, the row says that instead.
   - Read each path `where` lists under `older` as `new` or `changed`. Every decision and hold found there goes
     in Decisions with its date and `path:line`, the path in backticks as `where` prints it; what only the user can
     confirm still holds goes under Open questions. With nothing to carry, write one Decisions row that cites the
     paths read and the date, or update that row: the scope then counts as newer than the notes.
   - Cite an older folder by its own path: a file inside it does not settle the folder.
4. Fill the epic's Goal in `epic.md` when it is empty and the tracker states one.

## log

- One line per event: started, stopped, blocked and by whom, a decision, a plan version, a PR opened or merged,
  a deploy, a message sent. Run `taskdocs.py log <id> "<event>" --source <link or path>`; the script stamps the
  time. Never write a timestamp by hand and never edit an earlier line: a correction is a new line.

## scope

1. Acceptance criteria are observable and testable; write where each is checked.
2. A decision goes in the Decisions table with date, why, and source, and also as a timeline line.
3. A criterion dropped from scope moves to Out of scope with the date and why; never delete it.
4. An answered open question leaves its table and becomes a decision.

## plan

1. Read `where <id>`. The first plan is `v1.0.0`. For the next, pick the bump:
   - `major`: the approach changes (another design, another place in the code, another rollout).
   - `minor`: a step or a criterion is added or removed, or the scope changes.
   - `patch`: a correction that leaves the work the same (a name, an order, a wording).
   When the user named the bump, use it; when two fit, take the larger and say why in one line.
2. Run `taskdocs.py plan <id> --bump <bump>` and fill the file it created. "Changed from the previous version" says
   what changed and why, with the source; the first plan writes "first plan".
3. Never edit a plan once a newer version exists. Log `plan v<version>: <why>`.

## resume

1. Rewrite `resume.md` whole, for a person with two minutes: state, next step, what it waits on and on whom,
   what was done, what is left, links (tracker, PRs, latest plan, `handoff.md` when `where` lists it).
2. Build it from `scope.md`, the timeline, the latest plan, and the tracker read now, as `start` step 1 does; each
   state carries its source. A state seen only in the timeline is as of that line's time; say so.
3. Update the item's row in `epic.md`: state and date.

## Evidence and drafts

- Evidence (logs, queries, captures, scripts, outputs) goes in `evidence/` as `YYYY-MM-DD-<what>.<ext>`.
  Mask personal data and secrets before saving; a value that cannot be masked stays out, with a line saying where
  it is.
- Drafts of messages and tracker comments go in `drafts/<what>-v<n>.md`; a new version is a new file.

## adopt

1. List the old folder's files, or the `older` paths when no folder is given, and propose, in one table, where
   each goes: context or understanding → `scope.md`; state, status, or history → timeline lines with the date the
   file gives; a plan → a plan version, oldest first; a summary or handover → `resume.md`; anything else →
   `evidence/` or `drafts/`.
2. Wait for the user's yes. Copy, never move: the old folder stays as it was.
3. Run `start` first when the item has no folder. Log `adopted from <old folder>`, or `adopted from` and the
   `older` paths taken when no folder was given, then run `resume`.

## Stop when

- `list` and `show`: the output is shown. Any other verb: its file is written and its path shown, or the user stops:
  say what was left as it was.

## Pitfalls

- The folder is a record, not the source of truth: the tracker and the code win. When they disagree with
  `scope.md` or `resume.md`, say so and update the file from the source.

Next: `brief` to work the item, `handoff` to pass it on.
