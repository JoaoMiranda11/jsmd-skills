# routine

Produces the day's plan (`start`), the day's record (`end`), and a personal priority list (`todo`) that sits on top
of the team's trackers without competing with them. Run as `/joao routine start|end|todo [args]`.

## Setup

1. Read the config: `${XDG_CONFIG_HOME:-$HOME/.config}/joao/routine.md`. If it is missing, create it from
   `templates/routine-config.md` with the user, then continue.
2. The config names the routine directory (default `$HOME/.local/share/joao/routine`) and the sources. The directory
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

The tracker owns status, assignee, and estimates. `todo.md` owns only order and personal items.
- A tracker item in `todo.md` is a link to its id plus your own note: `- [ABC-123](url) note`. Never copy its title,
  status, or fields; read them live.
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

- No argument: show Now, Next, Waiting (with days waited), Later.
- `add <text or id>`: ask which section; Now holds at most three, so a fourth means moving one out.
- `done <item>`: move it out of `todo.md` into today's day file. For a tracker item, remind the user to close it
  there.
- `review`: flag Waiting items older than five working days (nudge someone?) and Later items untouched for 30
  days (drop?). Change nothing without the user's yes.

## Stop when

The user has confirmed the plan or the record, and the files are written. The day file stays under 30 lines.
