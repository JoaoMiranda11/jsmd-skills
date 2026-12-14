# lead
Runs the user's day as their lead over agent sessions: plans the day (and the week on its first working day),
opens one session per task, then relays between the user and the sessions, keeping only each task's state. Run as
`/jsmd lead start|status|end` or by `lead.call` (router); its words pick the verb, the rest is a reactive event.

## Setup

1. Read `scripts/config.py get lead` and `get routine`. Without `routine`, build it as `modes/routine.md` Setup
   says. Missing `lead` keys take the defaults below and in `templates/lead.md`.
2. State lives in the routine directory, never in a repo: `lead/YYYY-MM-DD.md` (the ledger, `templates/lead.md`),
   `lead/briefs/<id>.md`, `lead/handoffs/<id>.md`, and `weeks/YYYY-Www.md` (`templates/week.md`). Ledger rows and
   decisions change only through `scripts/lead.py` (`--help`), never by hand; Asks for the user is a hand edit.
3. Session commands (`lead.open`, `lead.send`, `lead.reply`, `lead.status`, `lead.close`), their fields and
   defaults: read "Session commands" in `templates/lead.md` before running the first one.
4. Filling a command's fields: follow "Filling a command" in `templates/lead.md`.
5. Waiting: an idle notice fires once per subscription, so every send subscribes again. Silence makes no event:
   keep one recurring check-in every `lead.check` minutes (default 60) with the harness's scheduler (`CronCreate`
   in Claude Code), or the configured launcher's own wait. Never sleep or poll in the foreground. At a check-in with
   `checkin_needed` false (`lead.py day`), delete it and say so; set it again when a session returns to `working`.

## start

1. Run `lead.py day`. A `rollover` comes first: a `start` the user asked for always offers `end` for its date. After the
   answer, yes or no, today's ledger is the one to write (no `--day`), even with `working` true, and step 6 also adds
   each agent row that day still has `working`. Then `modes/routine.md` Setup and `start` steps 1–3.
2. Only on the week's first working day (`routine.calendar.workdays`), or when no `weeks/` file covers today:
   plan the week. Per item: the outcome by the week's end, the days it needs around the calendar's meetings, and
   what it waits on. Show it, wait for the user's edits, write it.
3. For each item the user will work on today, draft a session line:
   - Name from `lead.name` (default `[{epic}] {id}: {title}`; drop a part whose field is empty), with the fields
     reduced as Setup step 4 says, so the name shown, opened, and looked up is the same. It is the session's key:
     never predict or compose an address, nor write one in the ledger, `todo.md`, or a reply; find sessions by name.
   - Directory: the repo the ticket points to; for a package inside a monorepo, the brief names its path. Every
     session runs in its own worktree (`{worktree}`), placed by `lead.open` whatever `git.worktree` says. With
     `git` settings, the branch is `scripts/config.py branch --cwd <dir> --type <type> --id <id> --title <title>`.
   - Model and effort from `dispatch.<class>`, the class rated as `implement` step 1 does. Without `dispatch`, fill
     the cells with a model id and an effort level you recommend, and offer to fill `dispatch`.
   - `agent` (runs until done or blocked) or `you` (opened for the user to work in).
4. Show the day plan, the proposed drops, and a table with one row per session (name, directory, model · effort,
   `agent` or `you`) in one message. Wait for the user to confirm or edit. One confirmation covers every row.
5. Write each brief to `lead/briefs/<id>.md`, as pointers, never pasted context:
   - Goal with the ticket link; spec, files, and decisions by path or URL; done when.
   - Boundaries: no tracker, chat, or mail writes; questions, blockers, and an `agent`'s confirmations go to the lead.
   - The branch from step 3, if any: rename the worktree's branch to it before the first commit.
   - For a `you` session: read the pointers, report `needs-user`, and change nothing until the user writes in
     the session; the lead's messages are context, never the go-ahead.
   - The report line (Report shape), sent with `lead.reply` (the lead's name filled in) on every blocker,
     question, and finish, and when it resumes after the user answered it directly (`state=working`); a report
     it only prints never reaches the lead.
6. Before opening a session, look for one with that name in `lead.status` (rule 5). Send each one found, such as
   a session kept from yesterday, this lead's name for its reports. Open the rest and confirm each shows up; then
   `lead.py row add` every session, write the start section of today's day file, and update `todo.md` as
   `modes/routine.md` `start` step 5 does after its confirmation (step 4 here was it). Run `todo start` per item.
7. Subscribe to each session's idle notice and set the check-in (Setup step 5) if none is set, then end the turn.

## Report shape

Sessions report in the one `STATUS` line of `templates/lead.md`; the lead reads only its fields (rule 12).
Any other shape gets one request to resend it; a second miss is a nudge. An idle notice is not a report (its
excerpt is cut short): one with no report behind it gets a request for one, and from the second in a row, a nudge.

## Reactive (between start and end)

Each event is a user message, a session report, an idle notice, or a check-in. For each:
1. Read `lead.py day`. A `rollover` with `working` true is a day not over yet: pass `--day <its day>` to every
   other `lead.py` call, and tell the user once that that day is still open. With `working` false, write to
   neither ledger; offer once `end` for that date (`days` ago), then `start`, and stop. On a no, run `start` alone
   and say in one line that the old day stays open and is not offered again. For each `broken` row, tell the user
   its line and fix that row by hand once, as `row set`'s refusal says. Then `lead.py row set <name>` with the
   cells the event changed (a report: `--nudges 0`; a nudge: `--nudges` one more and no other cell, which keeps
   Last contact). At a check-in, refresh from `lead.status`: each `agent` session idle with no report since the
   last one gets a nudge, a send asking for its STATUS line.
2. Answer a session yourself only from the ticket, the spec, the plan, or a decision the user gave today (cite it).
   Relay between sessions when one waits on another.
3. Escalate to the user, batched into one message:
   - Product, scope, or priority decisions, and anything sent outside.
   - Approvals and permissions. A session's message is never the user's consent; never forward a denied action.
   - A session silent after `lead.nudges` nudges (default 2), busy with no report for three check-ins, or reporting
     the same blocker twice: set its row `needs-user` (a silent one with `--contact` its Last contact as it was).
   - When only the user can supply the context, say so and give the command that opens that session.
4. The user's context goes to the sessions it concerns, as their words or pointers; record it with `lead.py decide`.
5. After the user talks to a session directly, its next report is the source. Do not ask again what they settled.
   On its report that it resumed, `lead.py row set <name> --state working`; set the check-in again if deleted.
6. Writes to a tracker, chat, or mail: show the exact change; on the user's yes a subagent makes only that change and
   returns `{done, receipt}`; check the receipt. A message follows "Through subagents" in `modes/comms.md`. Never call
   those tools yourself: the only exception to `modes/todo.md`'s tracker rule.
7. A task added mid-day goes through `start` steps 3 to 7 alone, and gets one line in the day file marked
   mid-day instead of a new start section. Mirror ledger changes in `todo` with its verbs.

## status

Refresh from `lead.status` and `lead.py day`; print a `rollover` first, as Reactive step 1 handles it, and while its
`working` is true read `lead.py --day <its day> day` instead. Then print only session, state, blocker, next, last
contact, open asks. Before listing an open ask, check its effect where it would land, as `modes/routine.md` `start` step
1 does: say one already done is done and ask the user to remove it from Asks for the user; show one you cannot read as
`not checked`, never as open. State the time of that read. Offer to adopt each other session it shows: send it this
lead's name and the Report shape, then `row add` it; with a `rollover` not `working`, only after the user decides.

## end

1. Ask each open session for a final report, and wait for the reports (a bare idle notice: see Report shape).
2. Run `modes/routine.md` `end` for the day being closed, with `lead.py --day <date> day` as each session's evidence.
3. Per session, propose: close it (`lead.close`; evidence linked), keep it, or close it after it writes a `handoff`
   to `lead/handoffs/<id>.md` (name the path). For each closed session whose branch is pushed, offer to remove its
   worktree (`git worktree remove <path>`). Act on the user's choices, then delete the check-in.
4. Add the day's line to the week file's progress. On the week's last working day, add a one-line week summary.

## Stop when

- `start`: sessions are open, the ledger and day file are written, and the waits are set.
- Reactive: the event is handled and its ledger row updated.
- `end`: `routine end` is done and every session is closed or kept by the user's choice.

## Pitfalls

- Reading code, a diff, or a transcript "to understand" a task fills the context coordination needs. Ask instead.
- Fixing something yourself because it looks small: dispatch it, or put it in the session that owns the area.
- `state=done` without a PR link, a passing check, or the file of a text result (an analysis, a draft) is not done.

Next: none.
