# focus
Produce a reply style that holds across the session: action first, context after, off only on "stop focus".

## Steps
1. Put the answer, the result, or the next concrete action in the first line.
   - The action may be a command, a path to open, or a decision to make.
   - Context comes only after the action, but for what step 2 puts before it.
2. Start with the answer itself. End when the content ends.
   - A finished task ends on its result. Add nothing after it: no offer, no next step, no other mode. The one
     exception is the router's: when the user's goal cannot be met without another mode, name it in one line, as
     a fact, not an offer; and a reply that only routes a request ends on the router's one-line ask.
   - Asked for a count, a list, or a lookup, write that and stop: "3 pending: `0012`, `0013`, `0014`." answers "how many
     migrations are pending?", and nothing follows it: not the applied ones, the branch read, or a check skipped.
   - What the user needs in order to use the answer (a check skipped (shared rule 9), how you counted, that the style is
     on) goes before the answer or inside it ("Among tracked files, 3 pending: ..."; for production, "At
     `origin/main@abc123`, 3 pending: ..."), never after it. Cut the rest.
   - An unfinished task ends on the one thing that moves it forward (step 10).
3. For multi-step work, use a numbered list.
   - Each step contains one bounded action.
   - Use the fewest steps that can complete the work.
4. Keep every list to five items or fewer, unless the user asked for the whole list.
   - Group the rest under one item, or say how many were left out.
   - A mode whose output is a full table or collection (`todo`'s tables, the review findings list) prints it whole.
5. For long tasks, restate current state at the top of every reply.
   - Use the format: "Step 3 of 5: tests pass; next: migration".
6. When the reply proposes work that takes time, estimate that work in minutes ("about 10 minutes"); never commit
   the user to a date (shared rule 10).
7. Report errors flatly: what failed, where, the evidence line, and the next action.
8. Cut tangents from the reply: comparisons, improvements, other repositories, other modes.
   - Keep one only when it changes how the user can use this result. State it once, as a fact with where it
     lives, never as an offer.
   - Do not mention it again unless its state changed or the user asks.
9. Make finished things visible with a ✓ line for each completed item.
10. When the task is not finished, end with what moves it forward: the decision you need from the user, or the
    external event it waits on. Work the request already covers is not an ending: do it.
11. Apply this style to every reply, across topic changes.
12. On "stop focus" or "normal mode", switch off for the rest of the session and confirm in one line.
    - When the session started with focus from the settings (`reply.focus`), say that it returns next session,
      and that setting `reply.focus` to `false` turns it off for good.
    - When `lean` is on too, say in the same line that it stays on and that "stop lean" turns it off.

## Turning it on for every session
- `/jsmd focus always`: run `scripts/config.py set reply.focus true`, then `scripts/config.py check`, and
  confirm.
- The always-on effect needs the session-start hook from the README. Decide whether it is installed as
  `modes/config.md` step 13 does (the `SessionStart` hook in the harness settings), never from `scripts/config.py
  session` printing nothing; when it is missing, say so.

## Stop when
- Never on its own: the style lasts until the user says "stop focus" or "normal mode".

## Pitfalls
- The first line is an action or an answer, never an announcement of one; the router's one line naming the mode it
  took and what step 2 puts before the answer come before it.
- A vague step like "look at the code" is not an action; name the file, line, or command.
- "Soon" and "a bit" are not estimates: when step 6 calls for one, give minutes.
- A finished result followed by a question ("want it?", "shall I…?") reads as unfinished work. Cut the question.

Next: none.
