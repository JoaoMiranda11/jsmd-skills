# routine

Produces the day's plan (`start`), the day's record (`end`), and a standup text (`standup`). Run as
`/jsmd routine start|end [YYYY-MM-DD]|standup`.

## Setup

1. Read the settings with `scripts/config.py get routine`. If they are missing, build the `routine` object with
   the user from `templates/config.example.json` and `config.schema.json`, write it with
   `scripts/config.py set routine '<json>'`, run `scripts/config.py check`, then continue.
2. The settings name the routine directory (`dir`, required) and the sources. The directory holds `todo.md`,
   `days/YYYY-MM-DD.md` (from `templates/day.md`), and `weeks/YYYY-Www.md` (from `templates/week.md`). It is
   personal: never inside a project repo.
3. Read each source the way its kind says:
   - `gh`: `gh search issues --assignee=@me --state=open`, `gh search prs --review-requested=@me --state=open`,
     `gh search prs --author=@me --state=open` (then `gh pr checks` on each).
   - `mcp`: call the named MCP server's tools for items assigned to the user.
   - `command`: run the configured command and read its output.
   - `paste`: ask the user to paste that source's open items, or to say "none today".
   - `calendar`: today's events from the named connector.
   Record each source's result as `ok (N items)`, `empty`, or `unavailable: <reason>`. Never treat unavailable as
   empty.

`start` and `end` change `todo.md` and record events, so read `modes/todo.md` too: its tracker rule and verbs apply
here.

## start

1. Read the last file in `days/`: its carry-over and its first action for today. With no file there yet (the
   first run), start from `todo.md` alone and say there is no carry-over. Read `todo.md` and run
   `scripts/todo.py status`.
   An item with `stale: true` is still active from an earlier day: that day's `end` did not run. List those in one
   line and offer `todo.py stop <item>` for each; stop them only on the user's yes, one item per call (a bare
   `stop` would also close what was started today).
   Before listing again an entry of that day file that only the user can do (a first action, a carry-over, a
   tracker fix), check where its effect would land: drop it when done, and show one you cannot read as
   `not checked`, never as pending. State the time of that read.
2. Read every source (Setup step 3). List as proposed drops, for step 5, the `todo.md` items whose tracker says done and
   those whose change is already on its base branch (a merged PR or commit that names the id, even one a bot or a
   colleague made); remove none yet. For each of the user's open PRs in a repo cloned here, fetch its head and run the
   checks of `modes/pr.md` step 1 (Pre-flight) on it, against the PR's own base and with that head in place of `HEAD`,
   without writing a body; list its blockers, and a PR with no clone as not checked. Call a PR ready to merge only with
   the approvals it needs, no change requests, no conflicts, and passing checks on its current head commit; otherwise
   list it as `fix first: <step>`.
3. Propose **Now** within `todo.py limits` (default three items, one P1), ordered by: a deadline or a promise to
   someone today → work that blocks someone else (reviews requested, people waiting) → work already in progress
   (finish before starting) → tracker priority → fit with the free time between today's meetings. One line per
   item says why. Above Now, list each step `todo.py status` proposes for a waiting item: it takes two minutes.
   Under their own heading, outside `todo.py limits` and outside Now, list each repo's open blockers: for each repo
   in `routine.repos` (a parent dir scanned one level deep), run `scripts/config.py backlog --cwd <repo>`; where
   `files.actions` is `state: ours`, list the open items of that file's Blocking section under the repo's name.
   Show a repo whose command exits non-zero as `unavailable: <reason>`, never as empty. They stay in this reply:
   never write them to the day file.
   Last, when no `weeks/` file covers this week (normally its first working day, `routine.calendar.workdays`),
   run `## week`.
4. Tag each Now item `you` (needs the user: decisions, meetings, review of judgement) or `agent` (has a clear
   finish line and can run without the user).
5. Wait for the user to confirm or reorder, and to accept the proposed drops. Then write the start section of
   today's day file (above its `## Done` when a `done` already made the file) and update `todo.md`, dropping only
   the items the user accepted: run `todo.py done` for each, so the line moves to the day file.
6. End with the first action, doable in under two minutes.

## week

Runs from `start` step 3, with the sources and meetings step 2 read; a rerun the same week finds the file and
plans nothing.
1. Per item of `todo.md` meant for this week, fill `templates/week.md`: the outcome by the week's end, the days it
   needs around the calendar's meetings, and what it waits on; then the week's meetings and risks.
2. Show it, wait for the user's edits, then write `weeks/YYYY-Www.md` and return to the step that called it.

## end

`end` takes a date (default today), so a day left open can be closed later. Below, `<date>` is that date; its day
file is `days/<date>.md`.
1. Clear active items: when `<date>` is the machine's own date, `scripts/todo.py stop`; for an earlier one,
   `todo.py stop <item>`, one item per call, only for each item `todo.py status` marks `stale: true` whose `open_since`
   is on `<date>` or before: what started later keeps running. Then `scripts/metrics.py day <date>` for the clock and
   the minutes per item.
   - When it refuses or finds no transcripts (another harness), close the day anyway and write in the end section
     that metrics were unavailable, with the reason.
2. Collect what happened that day, with evidence. Below, `<day>` is `<date>T00:00:00<offset>..<date>T23:59:59<offset>`,
   with the machine's offset on that date (`date -d <date> +%:z`): GitHub reads a bare date in UTC.
   - Commits, per repo in the config: `git log --since="<date> 00:00:00" --until="<date> 23:59:59"
     --author="$(git config user.email)" --oneline`.
   - The user's PRs: `gh search prs --author=@me --created=<day>`, then `--author=@me --merged-at=<day>`.
   - PRs they reviewed: `gh search prs --reviewed-by=@me --updated=">=<date>T00:00:00<offset>" --limit 1000`, keeping
     one only when `gh pr view <url> --json reviews` has a review of theirs whose `submittedAt`, a UTC time, falls
     within `<day>`; a list that comes back full is incomplete, so say so.
   - Tracker transitions where a source exposes them.
3. Compare with the plan, with the day file's `## Done` (what `todo.py done` moved there) for what finished: each
   Now item `done` (link the evidence), `partial`, or `not started` (blocked,
   interrupted, or reprioritized, and by what).
4. List tracker fixes the user should make (the tracker rule). Apply none.
5. Update `todo.md`: carry-over into Now or Next. For anything now waiting or blocked, run the `todo` verb.
6. Show the end section and wait for the user to confirm it, unless they already told you to write it. Then write it,
   headed `## End` as in `templates/day.md`, into the day file (created with its `# <date>` heading if missing): the
   clock, done with minutes, carry-over, blockers, and tomorrow's first action in one line, and, when `lead end` runs
   it, one `Sessions:` line per session.
   When a `weeks/` file covers <date>, add the day's line to its Progress; on the week's last working day, add a
   one-line summary.

## standup

Any time of day. Read the clock first, and today's meetings from the `calendar` source, else ask the user for them.
Cover what happened since the last day file, today's plan, and blockers, with only tracker ids and the user's own
words: no commit hash, branch, or path. Mark what is already past (a meeting that has happened, a deadline gone) as
such, never as still to come. When the user pastes or names the board's columns, order the items by those columns,
left to right, with one short spoken line per item. Work not on the board comes after, then the plan and the questions
for the meeting. With no order given, group by topic; a standing preference belongs in a `conduct.rules` entry.

## Stop when

`standup`: the text is shown. `start` and `end`: the user has confirmed the plan or the record, and the files are
written. The day file stays under 30 lines.

Next: none.
