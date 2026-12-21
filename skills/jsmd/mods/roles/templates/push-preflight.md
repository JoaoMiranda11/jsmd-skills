# Pre-flight before a push

`team.md`'s gate after `ship`, `templates/delivery.md`'s `push`, and `templates/orchestrate-auto.md`'s light-item
push run this before each push.

1. Read `stages/build.json`. In its `worktree`, check that the branch checked out is its `branch` and that `HEAD`
   is its `sha`. Either differs: push nothing, tell the user which, with both values, and wait; on their word,
   start again from this step.
2. The base is `covers.pr.base` when the alignment page, or under `orchestrate auto` the item's `stages/covers.json`,
   names one, else the one `modes/pr.md` step 1 (the skill's folder) picks. A page that covers only the push still
   covers only the push.
3. Start one read-only subagent in that worktree. It runs `modes/pr.md` step 1 against that base, with that `HEAD`,
   and none of its later steps, and returns `{blockers, reported, questions}`. `blockers` holds a conflict, a
   sequence-number clash, a diverged remote branch, or a merged PR that already does the item; `reported` holds
   every other check's result; `questions` holds what it could not settle. You never run or judge the check
   yourself (`team.md` setup step 4).
4. With no `blockers` and no `questions`, the push may go. Otherwise push nothing and take both to the user, as
   `team.md` step 4 takes a question; the push goes on only on their word.
5. Say `reported` in the push's report, one line per check. The pull request's body lists, above its sections,
   the blockers the user let through.
