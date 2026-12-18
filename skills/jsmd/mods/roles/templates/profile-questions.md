# Profile questions

Used by `templates/orchestrate-config.md`. Ask them in this order. Each has its options, the first one recommended
unless the user's answers so far point to another, and a free answer: "other: say it". Leave a key out of the
profile when the answer keeps what the map does.

1. **Name.** A short id (`[a-z][a-z0-9-]*`, at most 24 characters, not `default`). Options: the current folder's
   name, lowercased, every other character turned to `-`, with `p-` before it when it does not start with a
   letter or is `default`, cut to 24; `work`; `personal`. When the name exists, say so and ask whether to change
   that profile.
2. **Folders** (`only_in`). Where it starts without asking. Options: the current folder; none (it starts only
   when picked); other folders (absolute or `~/` paths).
3. **Stops** (`stops`). Where the run comes back to the user, besides questions and failures. Options: every gate
   of the map (`map`); the alignment and the delivery (`alignment-and-delivery`); only the delivery (`delivery`).
4. **Models.** For each group, `plan` (the stages before the build), `build`, `review`, and `delivery` (the stages
   after the review): keep the map's and `dispatch`; a cheaper one; a stronger one; other. Ask the model and the
   effort; write `models.<group>`.
5. **Tendencies** (`tendencies`). Standing guidance added to every role's brief, one line each, at most ten.
   Options: none; "small pull requests, one concern each"; "a failing test before every change"; other.
6. **Review.** Rounds, one value for every level (`review_rounds`, 0 to 5): the map's; 1; 3. Then what follows the
   last one (`after_last_round`): ask the user (`ask-user`); stop the item (`stop`).
7. **Plan review** (`plan_review`): on, as the map has it; off (the plan goes to the user unreviewed).
8. **The yes to the page** (`alignment_covers_pr`): covers nothing more; also covers the push, the pull request,
   and its review request, by the names the page lists.
9. **Parallel** (`parallel`, `max_parallel`): several items at once, at most 3; one at a time; several, at most N
   (1 to 10).
