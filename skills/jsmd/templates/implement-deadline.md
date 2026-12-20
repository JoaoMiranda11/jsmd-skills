# Implement deadline

How `implement deadline <when>` gets a project ready for a deadline: by then one path runs from a clean checkout,
everything unfinished is hidden, and a report says what is what. It adds no feature.

## Scope

- The deadline is the user's: take it from their words and write it as a time ("by 17:00", "in 60 minutes"). With
  none, ask once; never pick one (shared rule 10). Read the clock with `date` at every step below.
- Never run this inside a `go-on` worker: a worker brief that asks for it reports `state=needs-user`.
- Steps 1 to 3 of `implement` do not run. Name the branch as step 6 says.
- Not allowed: new features, dependency upgrades, schema or data changes, a deploy, a push. A step that seems to need
  one stops and asks.

## Path

1. Write the one path in one sentence of verbs ("a user signs in, adds an item, sees the total"), from the ticket,
   the README, the latest commits, and the routes. Show it with the deadline, and wait once.
2. Take stock by running, not reading: start the project and try each feature; mark it works, half, broken, or not
   started. Run the project's tests once and keep the output.

## Cut

Anything off the path that is half, broken, or not started is hidden or removed from what a user can reach, so
nothing leads to a dead end. Prefer hiding it behind one flag or one route, because it is cheap to bring back. Record
each cut and how to turn it back on.

## Fix

1. Fix only what blocks the path, and stop at the first version that runs end to end. No refactor, no polish.
2. A fix that would take more than a quarter of the time left becomes a stub, labelled as one where a user sees it;
   never a fake that looks real.
3. At half the time used with the path still not working, switch the broken part to labelled stubs and say so.
4. Run `review` at level 1 on the diff, then commit.

## Clean check

Commit first: a check of an older commit proves nothing. Then `git worktree add --detach <path> <sha>` in a
`mktemp -d` path, and there run the install, the build, the start command, and the path once. Keep the output, then
remove the worktree. A fix made after this goes back to § Fix and is committed before checking again.

## Report

- Works or not, first. The path, the command that runs it, and the clean check's output.
- Each cut and how to turn it back on.
- Known problems seen in your runs, and what is left to do, in order.
- The time it finished and how much was left.
- The checks you skipped (shared rule 9).

## Stop when

- The clean check ran the path and the report is delivered, with at least a tenth of the time left; or
- at the deadline, the report says what works, what does not, and what was stubbed.
