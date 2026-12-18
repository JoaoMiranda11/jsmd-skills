# Delivery of SKILLS-8 to SKILLS-11

Landed on `main` on 2026-12-18 as five squashed pull requests, #106 to #110, ending at `d5c82ac`. Not released:
the four CHANGELOG lines wait under `## Unreleased`. This file records how the stack was run and what it taught,
so the next run through `orchestrate go` starts from it. It changes no mode.

## What landed

| PR | Item | Change |
|---|---|---|
| #106 | prep | Long formats move from `team.md` and `orchestrate.md` to `mods/roles/templates/` (`delivery.md`, `build.md`, `review-round.md`), freeing 22 lines before four PRs added to them |
| #107 | SKILLS-11 | Every role's brief asks for `scope_check`; `roles.py reply` checks and saves each reply; a blocking finding waits for the user |
| #108 | SKILLS-8 | `situate` labels each answer `verified`, `inferred`, or `unknown`; `roles.py confidence` checks quotes and holds the alignment gate and build |
| #109 | SKILLS-9 | `roles.py done --fail --kind schema\|limit\|auth\|base-moved`, the `stopped` action, and `roles.py resume` |
| #110 | SKILLS-10 | `roles.py go overlap` keeps two items that touch the same file from building at once |

Line counts after the stack: `team.md` 118, `orchestrate.md` 120 (the cap). The next change to either file frees
lines first.

## How it ran

- One `orchestrate go` run of four level-3 items: scope, plan, plan review, alignment gate, build, review (QA and
  tech lead), ship, delivery gate.
- Claude subagents did scope, plan, build, and QA. An outside model did the plan review and the tech-lead review,
  read-only.
- The user answered the four alignment pages in one message; every recommended answer was taken.
- The items were built in stack order on local branches. Each one was rebased when the item below it changed.

## Results by stage

- Plan review failed all four plans twice. After the second failure no send-back was left, so the flaws went to
  the alignment page as risks and the build fixed them.
- Tech-lead review: SKILLS-11 failed once (one blocking finding); SKILLS-9 failed twice, and its round-2 blocking
  finding was a misread of code, kept as a test that pins the order; SKILLS-8 and SKILLS-10 passed with notes.
  Every note was fixed before ship, each with a test that fails without it.
- QA passed every item on its first round.
- Full suite at the top of the stack: 2123 passed, 1 skipped. CI passed on every pull request on 3.10 and 3.13,
  before and after each replay.

## Lessons for the next run

1. A reviewer that runs outside this machine sees only the repository checkout. Inline in its prompt every file
   it must judge: the item's request, decisions, plan, findings, builder report, and the diff.
2. A reviewer without a shell reports what it could not run. Read its `not_checked` before acting on a blocking
   finding: one blocking finding here was a nested function read as a return.
3. Rebasing a stack after a lower item's review fix conflicts mostly in `CHANGELOG.md` and at the end of
   `tests/test_roles.py` and `tests/test_mode_text.py`. Both sides are additions; keep both.
4. Landing the stack: squash the parent, reset the child onto `main` as one commit with the same tree, push with
   the lease pinned to the old tip, then retarget its pull request to `main`. After a retarget, GitHub may not
   start CI; closing and reopening the pull request starts it.
5. `team.md` and `orchestrate.md` are full. The prep PR freed 22 lines and the four items used them all.

## Left open

- SKILLS-3 is parked until 2027-01-01.
- SKILLS-12 to SKILLS-16 are new on the board (route odds, task trees, paired review, re-centring the goal,
  canonical summaries).
- `docs/review-0.11.0.md` was not checked against this stack: whether any of its findings changed is unknown.
- The five branches stay on GitHub, and the worktrees stay on the machine.
