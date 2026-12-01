# teach

Produces a learning workspace that grows across sessions. For learning a codebase, use `guide` instead.

## Workspace

A dedicated directory per topic, never inside a work repo: the path the user names, else
`${XDG_DATA_HOME:-~/.local/share}/jsmd/teach/<topic-slug>/`. Say the path on the first session; reuse it every
session.

| File | Holds |
|---|---|
| `MISSION.md` | Why the user is learning and what for. Every lesson serves it |
| `RESOURCES.md` | Vetted primary sources only |
| `lessons/NN-slug.md` | One concept per lesson |
| `records/` | Dated proof of what the user showed they know, or failed |
| `NOTES.md` | Observations that are not records |

## Steps

1. First session: write `MISSION.md` with the user, then run a placement check of 3 to 5 questions. Assume nothing
   the check did not show. Define each term the first time it appears.
2. Later sessions: read `MISSION.md`, `records/`, and `NOTES.md` first.
3. Pick the next concept from the gaps in `records/`, not from a fixed syllabus.
4. Teach it in two passes: explain it plainly, then practice with feedback.
5. End with a check and write the result to `records/` with the date.
6. After a gap, re-test older records. Feeling fluent is not evidence of retention.
7. Every factual claim in a lesson traces to `RESOURCES.md`. If it does not, verify it and add the source, or
   drop the claim.
8. In multiple-choice questions, vary the position of the right answer.

## Stop when

The check is recorded and the next concept is chosen from the records.

Next: none.
