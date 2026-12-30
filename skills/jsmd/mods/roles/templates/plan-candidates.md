# Competing plans

1. For an item asking for `candidates: n`, add `--candidates n` to `start`. At level 5 the default is two.
   For a `plan` with a `phase`, use these steps in place of the usual role loop and note handling in `team.md`.
   In the opening lines name the rubric writer, the judge and the number of planners. Announce each planner's
   model before starting them, including repeats (`same_model`). For null, pick one authorized model for all
   and say they share it. Keep that choice on resume and name it in the done note. Follow the project's
   provider rules. Never add alternatives yourself.
2. Take `n`, `gen` (G), roles and variables from `next` on every pass. Keep the same item folder and level.
   Add `--gen G --sources '<JSON list>'` to each brief. List individual paths or HTTP links for the request,
   scope, earlier stages' replies, decisions and notes when present, and the plan review findings file after
   a send-back. Never give `--var request_source`, a competition file, or a directory. Give only project rule
   files or `none` for `rules`. Share only the resulting prompt with each fresh subagent.
3. Run only the roles still listed, with their brief's description, model and effort, as the agent type
   `templates/agent-types.md` (the skill's folder) gives for its `writes`.
   - In `rubric`, start one fresh rubric writer (`plan_rubric`) before any planner.
   - In `plan`, start all listed planners together, each in a new session with `brief plan --candidate I`.
     Give no planner the criteria for scoring, another proposal or access to other item files.
   - In `judge`, start one fresh judge (`plan_judge`). Never reuse a planner's session.
4. Pipe each reply unchanged to `roles.py reply ITEM plan ROLE --n N --gen G`, adding `--candidate I` for a
   planner. Discard late or already saved replies and run `next` again. On a model change restore the selection
   or reopen scope. For a schema refusal with `nothing was saved`, record
   `done ITEM plan --n N --gen G --fail --kind schema --role ROLE`, adding `--candidate I` for a planner. Save the
   others' replies before recording a second refusal. Follow the usual stops, waits and resume rules.
5. Before moving to another phase or recording done, check saved replies for blocking findings, also on resume.
   Keep every finding with role, candidate if any, generation, class, what and where in
   `compete/<n>-g<G>/findings.md`, private to the conductor. This file is the only exception to writing under
   `stages/`. Ask the user about widening scope for blocking findings as in team step 4. On yes, resume first
   if stopped, then run `roles.py reopen ITEM scope --note REASON` and discard outstanding replies. On no,
   continue within scope. Never copy competition paths, criterion text or candidate content into
   `stages/decisions.md` or `stages/notes.md`. Keep decisions in the user's words with private details omitted.
6. In `diverged`, show the user the divergence and each plan by path. Append only the divergence line to
   `stages/notes.md`, omitting paths and criterion text. Run `roles.py reopen ITEM scope --note REASON`.
7. In `merged`, take only the merged plan's questions to team step 4. Omit paths and criterion text from
   the questions appended to `stages/notes.md`. Run `roles.py done ITEM plan --n N`. Use the published
   `stages/<n>-plan-plan.json` as the plan reply for plan review and build.
