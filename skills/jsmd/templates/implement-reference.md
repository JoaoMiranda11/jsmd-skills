# implement: class requirements, the Touches comparison, and a test seen failing

Used by `modes/implement.md` steps 3 and 7, and by the prototype template.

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

## Seen failing

A test that never failed proves nothing. Before `review` on a `critical` change, and for a prototype's must-not-break
check:

1. Pick the test that exists to catch the change's main risk: the seam step 5 named for it.
2. In a throwaway worktree of the last commit (`git worktree add --detach <path> <sha>` in a `mktemp -d` path), plant
   one small defect in the code under test: a limit off by one, a flipped condition, a dropped check, a wrong
   rounding.
3. Run that test there. It must fail with a message that points at the defect. Keep the command and its output for
   the report, then remove the worktree.
4. A test that stays green does not test the change: fix the test, never the defect, and plant again. Never loosen
   a check, drop a case, or widen a range to make the real code pass.
