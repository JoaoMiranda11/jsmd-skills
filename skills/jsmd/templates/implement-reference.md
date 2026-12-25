# implement: class requirements, running the change, and the Touches comparison

Used by `modes/implement.md` steps 3 and 7.

## Class requirements

What the class requires before building, and the review level:

| Class | Before building | Review |
|---|---|---|
| `trivial` | nothing more | level 1 |
| `standard` | a `brief` in the conversation, a ticket file in the repo as `tickets` writes it, or a plan file (offer a brief if none); any open question goes to `grill` | level 3 |
| `critical` | one of those and a finished `grill`; the plan as a tracker comment, drafted through `comms` and posted only on the user's yes, or for a ticket file, a plan file next to it | level 4, or 5 with two or more high axes (`modes/review.md` `## 1` step 3) |

## Run it

1. Pick the way in: the repo's own `verify` skill when it has one (`.claude/skills/` or `.agents/skills/`, at the root
   or beside the changed files), else the run command its docs give, with what the harness offers (a browser, a
   simulator, a container). For a library, a short script outside the repo that imports it as a caller would.
   - Run against a local or test instance and a copy of the data, never production or a real external service. A step
     of the `verify` skill that pushes, deploys, sends, or installs still waits for the user's yes; a `go-on` worker
     skips it and says so.
2. Go once through each criterion as written. For `trivial`, skip step 3.
3. Then try to break it, one run for each of these the change can meet: odd, empty, or huge input; the same action
   twice; a stop halfway, then a resume; its flag off; something it depends on missing or failing.
4. A break the change causes, wherever it shows: write the test that fails on it, fix it, then repeat the run,
   typecheck, lint, and the full relevant suite. A defect that was there before the change, even one only the change
   brings out, falls under shared rule 11: when a criterion cannot hold in real use without that fix, it blocks the
   task, so ask (a `go-on` worker reports `needs-user`).
5. Stop what you started. Report one line per run: the command or action, and what it showed. When it did not build or
   start, give the error; when nothing here can run it, say what you tried. Either way the change was not run: say so,
   and never let the passing tests stand in for it.

## Touches comparison

Before `review`, compare your work with the ticket's `Touches`: `git diff --name-status -M <from>` and `git
status --porcelain` (a `D` with a `??` of the same file is a move), `<from>` being step 6's `<base-sha>`, else
`git merge-base HEAD <base>`. In the report or PR, one line per file touched but not listed and per file
listed but not touched, never waiting on it, besides the line per unrelated finding (shared rule 11).
