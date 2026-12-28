# implement

Produces commits that satisfy a ticket's criteria, with rigor sized to the change's risk; it does not reopen the plan.

## Steps

Asked to run a ticket graph: say in one line that `/jsmd go-on start` on the tickets folder runs it; stop.

Inside a `go-on` worker, read `templates/implement-ticket.md` § Worker first. With a ticket, read the rest of that file
before step 1.

1. Classify the change before touching code.
   - First read the files the change touches, from the ticket's `Touches` when it has one. After a blocker merges,
     read them again and re-check `Touches` against what it changed.
   - Rate the five axes of `templates/review-levels.md` § Axes (Impact, Reversibility, Criticality, Relevance,
     Cost) on what the planned change does, with evidence only for an axis not rated low.
   - Class: every axis low → `trivial`; any medium → `standard`; any high → `critical`.
   - Type: `feature`, `bugfix`, or `spike`.
   - Show them with step 2's recommendation.
2. Say how to run it, and ask only when the answer can change the plan.
   - Run `scripts/config.py get dispatch.<class>`; a spike takes the next class up, `critical` stays `critical`. When
     it prints an entry, or the ticket has `Model:` or `Effort:`, follow `templates/implement-cases.md` § Model.
   - Recommend a costlier model only when the user asks, or after two runs on the chosen model failed the ticket's
     `Check:`; say which reason applied. With neither, keep the chosen one.
   - Without that setting, say the build runs on this session's model; for `critical`, recommend in words ("the
     strongest model, high effort") and offer to fill `dispatch`.
   - The user's answer wins over the setting. Switching this session's model is the user's to do.
   - Show class, type, axes, and this recommendation in one message. Wait once when the class is `critical`, the
     type is a spike, `dispatch` names another model than this session's, step 3 requires something that is
     missing, or the request leaves open a choice that changes what is built; the user may raise the class, never
     lower it below what a high axis requires. Otherwise go on in the same reply without waiting: the user can
     still stop it or raise the class.
3. Check what the class requires before building, as `templates/implement-reference.md` § Class
   requirements lays out:
   - A plan file is `<ticket-stem>.plan.md` in the ticket's folder: what step 5 restates, and the `grill` outcome.
   - When something required is missing, stop and name the mode that supplies it.
4. Let the type set the first step. Only for a `bugfix` whose failure is seen, heard, or felt and leaves no value a
   test in this repo can read, `templates/implement-proof.md` replaces the test below. A test that is only hard to
   write stays required.
   - `bugfix`: a failing test that reproduces the failure, before any fix.
   - `spike`: follow `templates/implement-cases.md` § Spike.
5. Restate in three lines what will be built and which seams test it; point to the ticket, `brief`, or plan by
   path, or say it is in the conversation.
6. Before committing in any variant, confirm the branch.
   - Never commit on the default branch without asking.
   - Create a branch if the user's rules require it.
   - Name it with `scripts/config.py branch --type <type> --id <ticket id> --title "<ticket title>"`: it prints
     the branch, the base to start from, and the worktree path. When it prints `worktree_use: always`, work in
     that worktree.
   - When `git rev-parse --path-format=absolute --git-dir` differs from `git rev-parse --path-format=absolute
     --git-common-dir` (a linked worktree), or this run makes a worktree, follow `templates/implement-cases.md`
     § Worktree before you make one or edit in it.
   - For a branch that will be pushed, follow `templates/default-branch.md` § Pushing.
   - On `branch: null`, no `git` settings, or `base: null`, follow `templates/default-branch.md` § Without settings.
   - A convention written in the repo wins over the settings; say which one you followed.
7. For a single ticket, or an item with none (a request, a `go-on` row that names no ticket):
   - With a ticket, claim it as `templates/implement-ticket.md` § Claim says.
   - Test-first at the agreed seams: write one failing test, make it pass, then move to the next.
   - Run typecheck and lint; once at the end, run the full relevant suite.
   - When the diff changes what the code does when it runs, run it as its user would and try to break it, before
     `review`, as `templates/implement-reference.md` § Run it says. A diff of only docs, tests, or comments skips it.
   - Before `review`, compare your work with the ticket's `Touches` as `templates/implement-ticket.md`
     § Touches comparison says. With no ticket, or none of its `Touches`, skip it and say so.
   - Before `review`, rate the axes again on the diff as built. A class above the one step 2 showed: show the new
     ratings and wait before the commit; a `go-on` worker reports `needs-user`.
   - Run `review` on the diff, then commit, at the level `templates/review-levels.md` § Level gives for the class as
     built and the size of the diff as built. For `trivial` too, neither the run above nor a look at your own diff
     stands in for it. At levels 1 and 2 follow `templates/implement-reference.md` § Light review; from level 3,
     read `modes/review.md`, follow it, and report its result.
   - When a step needs something only the user can do and the repo has a backlog (`scripts/config.py backlog`
     shows a file as `ours`), record it with the `need` steps of `modes/backlog.md`.
8. Write the commit message in the style, id placement, and language of `scripts/config.py git` (`commit`).
   Without it, use a conventional summary.
   - Add decision trailers when useful: `Constraint:`, `Rejected:`, `Not-tested:`.
9. A worker reports done with the test command and its output, never with a marker string.
   - Outside a worker, the final report opens with what was built and the check that shows it. Class, review level,
     and size share one line, and the axis ratings are repeated only when step 7 changed them. Below level 4 it
     fits in ten lines besides the lines a step asks for (each run, each `Touches` difference, each finding, each
     question, the security review) and what was not checked.
   - Besides the code, its tests, and what a step or a shared rule asks for, write no file: no notes or summary of
     your own.
10. If a test is skipped inside a worktree (missing gitignored file, missing env var), treat it as not run.

## revise

`implement revise <PR>`: follow `templates/implement-revise.md`; `## Steps` still holds wherever it does not say
otherwise. Never inside a `go-on` worker: report `needs-user` instead.

## Stop when

- Every criterion is shown passing, or, for a spike, the report is delivered, or a fix only a person can judge is
  committed and reported `fix not confirmed`.
- Do not close the ticket or tick criteria unless the user asks.
- For `revise`: every listed item has a verdict, each fix is verified or reported not fixed with its output,
  replies are drafted, and the push is done, declined, or not needed.

## Pitfalls

- A test server from another branch on the same port can give a false green: stop it or use another port.
- Generated code edited by hand: edit the source and regenerate.
- `<command> | tail` exits with the status of `tail`: read the command's own, with `set -o pipefail` or
  `scripts/quiet_run.py` as `quiet` does.
- Env vars that make a test hit a real external service: override or disconnect them.

Next: `pr`, and for `critical`, `watch` once the change is deployed; none for a `spike`.
