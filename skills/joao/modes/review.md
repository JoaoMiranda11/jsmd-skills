# review

Produces findings on a diff, ranked by severity, each with a location and a failure scenario.

## Steps

1. Pin the target: record the sha under review (`git rev-parse HEAD`, or the one the user names) and the base
   (`git merge-base <default-branch> <sha>`). Read everything at that sha, even if the branch moves:
   `git diff <base> <sha>`, then `git show <sha>:<path>` for each changed file, its callers, and its tests.
2. Collect the standards: AGENTS.md, CLAUDE.md, lint and format config, contributing docs, review checklists.
3. Collect the spec: the ticket or spec that asked for the change, with every acceptance criterion.
4. Review on two axes, kept apart in the report:
   - **Standards**: each documented rule the diff breaks, with the rule's location.
   - **Spec**: each criterion marked covered, missing, or wrong; anything built that nobody asked for.
5. Ask these of every changed path, whatever the standards say:
   - Runs twice, out of order, or concurrently: callbacks, retries, at-least-once events, locks, saves where the
     last write wins.
   - Boundaries: casing, null versus absent, unknown fields dropped silently, wrapped errors changing the status
     code, types written by hand on the other side.
   - Duplicates: the same rule or type in another layer or repo that must change too (search for it).
6. Keep a candidate only if you can write its failure scenario: starting state or input → action → wrong result.
   Without one it is commentary; drop it.
7. Report: the pinned sha, then findings ranked by severity as `file:line` · defect in one sentence · scenario.
   If you wrote the diff, say so; a reviewer that did not write it sees more.

## Re-review

Diff the old sha against the new one. Re-check every earlier finding at the new sha and mark it fixed, still open,
or refuted, with its current location.

## Stop when

Every finding has a location, a defect, and a scenario, and on a re-review every old finding has a verdict.

Next: `pr`.
