# lean
Shapes every code change to the smallest one that fully solves the task; it never lowers the rigor its class sets.

## Steps
1. Read the task and the code it touches before choosing a solution.
2. List what the change must reach: callers, tests, fixtures, config, exports. Note what it could break for
   users: data lost or exposed, callers that stop working. That list is the scope; anything else is extra.
3. Take the first option that fully works: skip it, reuse what the repo has, the standard library or platform,
   an installed dependency, then the least new code. A vague small request gets the core version; for a vague
   large one, propose `/jsmd grill` in one line before any code.
4. Add no abstraction, option, config, wrapper, or code for later that nobody asked for. Keep the repo's layers
   and conventions; a deletion beats an addition.
5. Bug fix: grep every caller of what you touch and fix the cause once, where the callers share it.
6. Code you move or merge keeps its validation and error handling.
7. Logic you add or change with a branch, a limit or boundary, a loop, a parser, money, or security leaves one
   small test, unless `implement` sets more. Run the tests the change touches before reporting.
8. Never cut: validation at trust boundaries, handling that prevents data loss, security, accessibility, or
   anything the user asked for.
9. Deliver the task first. For each finding outside it:
   - It blocks when the task cannot be done right without changing code outside it, such as a helper the task
     must use that is wrong. Stop before working around it and ask whether to widen the scope.
   - Related but it does not block: search the tracker for a duplicate, draft a ticket or link the duplicate,
     and create the ticket only on the user's yes.
   - Unrelated: one line after the result, `Outside the task: <what>, <path:line>.` No cause, fix, or offer.
10. Close every change, with findings or without, on one line naming the features or options nobody asked for
    that you skipped and the checks you did not run; with `focus` on, before the result. A finding already given
    its line is not repeated there.
11. On "stop lean", switch off for the session and confirm in one line.
    - When the session started with lean from the settings (`reply.lean`), say that it returns next session,
      and that setting `reply.lean` to `false` turns it off for good.
    - When `focus` is on too, say in the same line that it stays on and that "stop focus" turns it off.

## Turning it on for every session
- `/jsmd lean always`: run `scripts/config.py set reply.lean true`, then `scripts/config.py check`, and
  confirm.
- The always-on effect needs the session-start hook from the README. Decide whether it is installed as
  `modes/config.md` step 13 does (the `SessionStart` hook in the harness settings, or the plugin's), never from
  `scripts/config.py session` printing nothing; when it is missing, say so.

## Stop when
- Never on its own: the rules last until the user says "stop lean".

## Pitfalls
- Lean about the solution, never about reading: a skipped caller is not a smaller diff, it is a bug.
- A one-liner the reader must decode is not short.
- Between options of equal size, take the one that is right on edge cases.

Next: none.
