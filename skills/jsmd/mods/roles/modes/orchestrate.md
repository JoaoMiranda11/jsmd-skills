# orchestrate

Opens the day and takes each item to delivery in this one chat, with the role agents of `team`, coming back to the
user only for decisions. Run as `/jsmd orchestrate` (the day), `/jsmd orchestrate <item>` (one item), or
`/jsmd orchestrate end` (close the day).

It is `modes/routine.md` for the day, as `modes/lead.md` `start` uses it, and `team.md` (this folder) for each item.
Read them from disk at the start of every run and follow them, but for the differences below; nothing else of
theirs is restated or changed here.

## Differences

| From | There | Here |
|---|---|---|
| `lead` | One agent session per task, opened with `lead.open` and followed through a ledger | No session and no ledger: each item runs in this chat as `team <item>` |
| `team` | At a gate, what the stages since the last gate produced is shown by path, in six lines | At the gate `next` marks `alignment: true`, an alignment page is written first (step 3) |
| `team` | Each push and pull request waits for its own yes | With `alignment_covers_pr` on in the map, the yes to the page covers the ones it lists (step 4) |
| `team` | A request about the day or the queue gets one line pointing to `lead` | It is answered here, from `todo.md` and each item's `status` |

## Steps

1. With no item: `modes/lead.md` `start` steps 1 and 2, then `modes/routine.md` `start` step 5, showing in place of
   that mode's dispatch offer one table of the day's items in order, each with its class and level, and waiting for
   one confirmation of the order and the drops. Then take the items in that order, each as steps 2 to 4. With an
   item: steps 2 to 4 for it.
2. Run the item as `team.md` `<item>` says; when it starts, `/jsmd todo start` for it, as `lead start` step 6 does.
   When an item waits for the user (a gate, a question, exhausted rounds), say so with its id and ask, in the same
   message, whether to wait or to go on with the next item; go on unasked only when it waits on something outside
   the chat (a release, a review by someone else). Every question and every yes names its item: a reply that could
   be for two items is asked again in one line.
3. At a gate that `next` reports with `alignment: true`, before asking:
   - `roles.py align <item>`, with one JSON object on stdin: `{"summary": [at most five lines: what will be done and
     why], "decisions": [each one made, with who made it], "risks": [each with what guards it], "out": [what stays
     out], "validation": [how it will be checked, criterion by criterion], "covers": {...}}`. Every line comes from
     the saved replies of the stages, `stages/decisions.md`, and `stages/notes.md`; a section no stage has produced is
     left empty, never filled from memory. `risks` holds every flaw a failed plan review left open.
   - `covers` is what the yes allows with no further question. Leave it out unless `roles.py list` shows
     `alignment_covers_pr` on; then `{"push": {"branch": ..., "remote": ...}, "pr": {"base": ...}, "review":
     {"reviewers": [...]}}`, with the exact names: the branch and base of `team.md`'s `build` step, and reviewers
     only as the user or the repository's rule files name them. An unknown one leaves its key out.
   - Give the user the page's path, say in two sentences what you understood the item to be, and repeat the
     `covers` lines `align` printed. Wait.
   - Only a yes to the page passes the gate: a reply that says yes, approves, or says to go ahead, about this item
     and nothing else. A reply that changes something is not one: write the change to `stages/decisions.md`, write the
     page again, and ask again. A no is `team.md`'s.
4. At the gate after `ship`, read `roles.py status <item>` and `roles.py list` again. With `alignment_covers_pr` on
   now and `alignment.covers` in the status not empty, and the branch, remote, base, and reviewers still the ones
   it names (any of them changed: ask as `team.md` does), do in this order, each by a subagent that makes only
   that change and returns `{done, receipt}`, saved to `stages/delivery.json` and never done twice:
   - `push`, once the repository's own test command passes on the branch's tip, run in the worktree;
   - `pr`, right after the push, with a body in the shape of `templates/pr.md` (the skill's folder), written from
     the stages' replies and naming the review stage's verdicts;
   - `review`, once the checks the git host runs on the pull request have finished green. None listed right after
     it opens proves nothing: wait for them, and skip the wait only in a repository with no host checks at all.
   A failing test or check: do nothing further, and say which. Say what you did when it is done. A review request
   sent as a chat message or mail is never covered: it goes through `comms`. The merge, a production deploy, and
   the acceptance stay the user's: the gate still waits for their word. With the option off, or `covers` empty,
   the gate is `team.md`'s, unchanged.
5. Read-only checks may be scheduled while an item waits (a pull request, a pipeline, a thread, the signals after
   a release): each writes what it found to the item's `stages/` and never sends, posts, or changes anything.
   Delete an item's checks when it is `finished`, and all of them at `end`.
6. `end`: `modes/routine.md` `end`; then, for each item not `finished`, one line with what it waits on.

## Stop when

- The day: every item is `finished` or waits on the user or on something outside, each one's state said in a line.
- One item: as `team.md` says. `end`: the day file is written and the checks are deleted.

## Pitfalls

- A second copy of `lead`, `routine`, or `team` kept here drifts: this file changes only when a row of the table does.
- The page is for the user to understand before saying yes, not a record: what happened is in `pipeline.json`.

Next: none.
