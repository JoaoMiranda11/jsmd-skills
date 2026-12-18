# implement: class requirements and the Touches comparison

Used by `modes/implement.md` steps 3 and 7.

## Class requirements

What the class requires before building, and the review level:

| Class | Before building | Review |
|---|---|---|
| `trivial` | nothing more | level 1 |
| `standard` | a `brief` in the conversation, a ticket file in the repo as `tickets` writes it, or a plan file (offer a brief if none); any open question goes to `grill` | level 3 |
| `critical` | one of those and a finished `grill`; the plan as a tracker comment, drafted through `comms` and posted only on the user's yes, or for a ticket file, a plan file next to it | level 4, or 5 with two or more high axes (`modes/review.md` `## 1` step 3) |

## Touches comparison

Before `review`, compare your work with the ticket's `Touches`: `git diff --name-status -M <from>` and `git
status --porcelain` (a `D` with a `??` of the same file is a move), `<from>` being step 6's `<base-sha>`, else
`git merge-base HEAD <base>`. In the report or PR, one line per file touched but not listed and per file
listed but not touched, never waiting on it, besides the line per unrelated finding (shared rule 11). With no
`Touches` or no ticket, skip it and say so.
