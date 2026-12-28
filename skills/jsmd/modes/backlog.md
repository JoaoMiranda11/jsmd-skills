# backlog

Keeps a repo's task files: refined work an agent can pick up (`TODO.md`), tracker work (`SUPPORT.md`), actions only
the user can do (`REQUIRE-ACTIONS.md`), and unrefined ideas (`IDEAS.md`). Run as `/jsmd backlog [verb] [args]`.

## Setup

1. Run `scripts/config.py backlog`. It prints the folder, `track`, the `exclude` file, and each file's path,
   `state`, and `ignored`. The names may differ from the defaults; use the printed paths.
2. A file whose `state` is `other` belongs to something else. Never write it, exclude it, or move it. Say which
   path and recommend `/jsmd config backlog` to move the folder or rename the file. Stop for that file.
3. Create a `missing` file only when a verb writes to it, as the top of `templates/backlog.md` says.
4. When a verb writes and `track` is `null`, ask: `commit` or `local`.
   - Recommend `local` when `git log -200 --no-merges --format=%an` shows more than one person, or the verb
     files a tracker id; else `commit`.
   - Record the answer for this repo: read `config.py get backlog` (start from `{}` when it is not set), add
     `{"only_in": [<root>], "track": <answer>}` to `overrides`, show the section, and on the user's yes write it
     with `config.py set backlog '<json>'`.
5. With `track: local`, add to the printed `exclude` file the printed `pattern` of each path whose `ignored` is `false`
   and whose `state` is not `other`, never a line for the folder: it would also hide what is not ours there. Never
   edit `.gitignore`. A line of it that `taken_back` names keeps the file in git whatever `exclude` says: before
   writing that file, show the line and ask for another folder (`/jsmd config backlog`).
6. With `track: commit`, never commit the files; end each verb that wrote with the changed paths, uncommitted.

## Verbs

The verbs, and what each does, are in the table of `templates/backlog.md` § Verbs; read it first. A `routine` source is
the entry of `scripts/config.py get routine.sources` that matches the id: look there before saying that none reaches
the tracker.

## Show

1. REQUIRE-ACTIONS: each Blocking action in full (`why`, `how`, `unblocks`), then the count of Other.
2. TODO and SUPPORT: the first five items of each that are neither blocked nor taken, then how many of each file
   are blocked and how many taken.
3. IDEAS: the count, and the oldest `added` date.
4. Flag each `blocked` or `unblocks` id that exists in no file, and ask "merged or abandoned?" for each `taken`
   branch missing from `git branch -a`.

## add

1. Classify, in this order:
   - A tracker id or link → SUPPORT, with id, link, `name`, and `next`. When no `routine` source reaches the
     tracker, use the template's form for that case and say the tracker was not read.
   - Something only the user can do (a secret, a payment, an account, an approval, a device, a decision) → `need`.
   - Passes the ready check in `templates/backlog.md` with what the user gave → TODO.
   - Otherwise → IDEAS, with today as `added`; say `refine <id>` finishes it. Never invent `accept` or `next`.
2. When it is unclear whether an agent or only the user can do it, ask in one line.
3. Append the line at the end of the file, or of the section the user names. Show the line and its file.

## need

1. Every id in `for` must exist in TODO or SUPPORT. For one that does not, ask in one line whether to `add` it
   first, before writing anything. An item that lands in IDEAS cannot be blocked: write the action under Other and
   name the idea in `why`.
2. Fill `how` with what the user needs to act without asking back. Look in the repo first: deploy config, CI,
   README. When it is not there, ask in one line before writing.
3. Write the block under Blocking when `for` names items, else under Other.
4. Add the new `A-` id to `blocked` on each item it names.
5. Tell the user in one line: the action and what waits on it.

## refine

1. Read the idea. Ask only what the ready check is missing, all in one message.
2. Small enough for one session, with every answer in: write a TODO item (`name`, `accept`, `next`), delete the
   idea, write the new `T-` id where a `blocked` names the idea, and show the changes.
3. Larger, or still undecided: leave it in IDEAS and name the mode it needs, `grill` when undecided, `spec` when
   decided. Once `tickets` writes the tickets, file one TODO line per ticket (`name`, `ticket`, `next`), then delete the
   idea, writing the ids of the lines that replace it where a `blocked` names it.

## move

1. Only on the user's word. Reorder within a file or section, or move a TODO item to IDEAS. A `taken` item
   moves only after the user confirms its branch is dropped.
2. A demoted item gets a new `I-` id and today as `added`; the idea's line is its `name`, then its `ticket` or
   `accept`. Remove its old id from every `blocked` and `unblocks`. In each `blocked` that had it, write the `I-`
   id in its place, so that `pick` skips the item, and list the item as "blocker demoted to <I-id>, decide", never
   as ready. An action left with no `unblocks` moves to Other.
3. IDEAS to TODO is `refine`, never `move`. A SUPPORT item leaves only through `done`.

## pick

1. Take the first item that is neither blocked nor taken in the file the user named. Without one, show the first
   of TODO and of SUPPORT, recommend neither, and ask which.
2. Show its `next`, ticket or `accept`, and for SUPPORT the tracker status (`(not read)` with no `routine` source).
3. Picking does not start it. When the user says to start, write `taken:` with the branch name `implement` will
   use (its step 6); when no pattern gives one, ask the name in one line. The work is then `implement`'s.
   With the roles mod on (`templates/router-cases.md` § Roles mod), the user may carry it on with
   `orchestrate go <run id>` instead, `<run id>` being what `roles.py run-id <id> --repo <repository root>` prints.

## done

1. Delete the line or block. With `track: local`, say the deletion cannot be undone.
2. Remove the id from every `blocked` and `unblocks`, and list the items that are now ready. An action left with
   no `unblocks` moves to Other.
3. SUPPORT item: remind the user to close it in the tracker. A ticket file stays as it is unless the user asks.

## review

1. IDEAS older than 90 days: one table; per idea the user says keep (`added` becomes today), drop, or refine. A dropped
   idea leaves every `blocked` too: ask what each item there waits on now.
2. SUPPORT: read each item's tracker status when a `routine` source reaches it. Propose `done` for finished ones.
3. TODO: propose `done` for a `taken` item when its branch is in `git branch -a --merged <base>`, or when the
   branch is gone and `git log <base> --grep <id>` finds the id (squash merges); otherwise ask. `<base>` is
   `config.py git`'s base, else the remote's default branch. A branch whose tip is in `git rev-list --first-parent
   <base>` may have no commit of its own yet: ask.
4. REQUIRE-ACTIONS older than 7 days: list them with what still waits on each.
5. Change nothing without the user's yes.

## Stop when

The verb's change is written and shown, or the user has seen the state and the flags.

## Pitfalls

- Agents in other worktrees write the same files. Re-read a file right before writing it, and raise its marker
  in that same write.
- This mode never writes the routine's personal `todo.md`, nor any tracker.

Next: none.
