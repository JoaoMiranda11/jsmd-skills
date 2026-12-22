# brief

Produces one screen of context on a task: the ask, its state, decisions, open questions, people, recent events,
and conflicts, each fact with its source and the time it was read. Run as `/jsmd brief <id>`.

## Steps

1. Resolve the id.
   - An id from the user, the conversation, or `todo.md`. Without one, ask in one line.
   - Read the sources from `scripts/config.py get routine.sources`. Without settings, use `gh` when the id looks
     like `owner/repo#N`, else ask the user to paste the item.
   - A screenshot or photo of the item counts as pasted: transcribe verbatim the text that carries the ask,
     decisions, and people, and cite the image's path, or `screenshot pasted <HH:MM>` without one. Mask personal
     data and secrets in it as shared rule 8 says. Write text you cannot read as `[illegible]`; never fill it in.
   - A pasted image with a path lives in a temp folder: copy it into the item's `evidence/` when the taskdocs mod
     gives the item a folder, else cite the temp path and say it may vanish. An image with personal data or
     secrets is never copied: keep only the masked transcription and say so. Put what the frame
     cuts off (more replies than it shows, collapsed text, the part below) under Not read, and ask for it only
     when it could change the reading.
2. Start one subagent (the Agent tool or the harness's equivalent) with the gatherer brief from `templates/brief.md`,
   filled with the sources and how to call each. Your own next tool call is that start, not a read.
   - Its reply must be the screen and nothing else (shared rule 12). A reply in another shape is rerun once,
     then gathered here.
   - Without subagents, follow the same brief yourself.
3. Keep the limits in the brief: two hops from the item, ten documents, no code.
4. Add the item's personal state: run `scripts/todo.py status <id>`. `recorded: false` means no work state:
   write `todo not started` when `todo.md` in the routine directory lists the id, else `todo none`. A refusal (settings
   invalid or missing) goes under Not read.
5. Check the screen before showing it:
   - Every fact has a source and a read time as `HH:MM` (today) or `YYYY-MM-DD HH:MM`.
   - Every person has a source, or is `(to confirm: owner)` (shared rule 10).
   - Every source that failed is under Not read, with its reason.
   - Nothing past the limits slipped in, and no code was read.
6. Show the screen as it is, with nothing after it.

## Stop when

The screen is shown, and every gap is under Open, Conflicts, or Not read.

## Pitfalls

- A tracker status is a claim, not a fact about the code: a ticket "In review" with its PR merged goes under
  Conflicts.
- Read times matter most for chat: a decision from last week's thread may have been reversed since. Prefer the
  newest message, and keep the older one under Conflicts when they differ.
- Do not refresh by editing the old screen. Run the brief again; it is cheap.

Next: `grill` if Open is long, `investigate` if the item is a failure with no known cause, else `implement`.
