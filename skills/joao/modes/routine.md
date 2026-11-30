# routine

Produces the day's plan (`start`), the day's record (`end`), and a personal priority list (`todo`) that sits on top
of the team's trackers without competing with them. Run as `/joao routine start|end|todo [args]`.

## Setup

1. Read the settings with `scripts/config.py get routine`. If they are missing, build the `routine` object with
   the user from `templates/config.example.json` and `config.schema.json`, write it into the settings file
   (`scripts/config.py path`), run `scripts/config.py check`, then continue.
2. The settings name the routine directory (default `$HOME/.local/share/joao/routine`) and the sources. The directory
   holds `todo.md` and `days/YYYY-MM-DD.md` (from `templates/day.md`). It is personal: never inside a project repo.
3. Read each source the way its kind says:
   - `gh`: `gh search issues --assignee=@me --state=open`, `gh search prs --review-requested=@me --state=open`,
     `gh search prs --author=@me --state=open` (then `gh pr checks` on each).
   - `mcp`: call the named MCP server's tools for items assigned to the user.
   - `command`: run the configured command and read its output.
   - `paste`: ask the user to paste that source's open items, or to say "none today".
   - `calendar`: today's events from the named connector.
   Record each source's result as `ok (N items)`, `empty`, or `unavailable: <reason>`. Never treat unavailable as
   empty.

## The tracker rule

The tracker owns status, assignee, and every field it has. `todo.md` owns order, personal items, and the fields
the tracker lacks; its format is `templates/todo.md`.
- A tracker item in `todo.md` is its linked id plus the fields the tracker has no slot for (always `next`). Read
  its title, priority, epic, due date, and estimate live.
- Never change a tracker. When it disagrees with reality (PR merged, ticket still "In progress"), list the fix for
  the user to apply.

## start

1. Read the last file in `days/`: its carry-over and its first action for today. Read `todo.md`.
2. Read every source (Setup step 3). Drop from `todo.md` any item whose tracker says done; tell the user.
3. Propose **Now** with at most three items, ordered by: a deadline or a promise to someone today → work that
   blocks someone else (reviews requested, people waiting) → work already in progress (finish before starting) →
   tracker priority → fit with the free time between today's meetings. One line per item says why.
4. Tag each Now item `you` (needs the user: decisions, meetings, review of judgement) or `agent` (has a clear
   finish line and can run without the user). Offer to dispatch each `agent` item in the background, with a brief of
   pointers (ticket, spec, repo path). Dispatch only the ones the user approves.
5. Wait for the user to confirm or reorder. Then write the start section of today's day file and update `todo.md`.
6. End with the first action, doable in under two minutes.

## end

1. Collect what happened today, with evidence: per repo in the config,
   `git log --since=midnight --author="$(git config user.email)" --oneline`, plus PRs opened, merged, or reviewed
   today (`gh search prs --author=@me --updated=">=$(date +%F)"`), tracker transitions where a source exposes them, and the
   results of agents dispatched in `start`.
2. Compare with the plan: each Now item `done` (link the evidence), `partial`, or `not started` (blocked,
   interrupted, or reprioritized, and by what).
3. List tracker fixes the user should make (the tracker rule). Apply none.
4. Update `todo.md`: carry-over into Now or Next; anything waiting goes to Waiting with who and since when.
5. Write the end section: done, carry-over, blockers, and tomorrow's first action in one line.
6. Offer a standup text to paste (yesterday, today, blockers) using only tracker ids and the user's own words.

## todo

- No argument: show Now, Next, Waiting (with days waited), Later, each as a table with every item.
  - Columns: `routine.todo.columns` from the settings, else ID, Priority, Epic, Name, Description, Next action,
    Complexity, Due, %. Fill them as the Fields table in `templates/todo.md` says; an empty cell is `—`.
  - The ID links to the tracker. A `~` before the % marks an estimate.
- `add <text or id>`: ask which section; Now holds at most three, so a fourth means moving one out.
  - With a tracker id, store only the fields the tracker lacks.
  - Without one, give it the next local id (`routine.todo.local_prefix`, default `L`: `L-001`, `L-002`, ...),
    then ask for the name, `next`, and, in one line, the optional fields.
- `done <item>`: move it out of `todo.md` into today's day file. For a tracker item, remind the user to close it
  there.
- `review`: flag Waiting items older than five working days (nudge someone?) and Later items untouched for 30
  days (drop?). Change nothing without the user's yes.

## Stop when

The user has confirmed the plan or the record, and the files are written. The day file stays under 30 lines.
