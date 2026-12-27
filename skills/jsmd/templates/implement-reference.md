# implement: class requirements, running the change, and the Touches comparison

Used by `modes/implement.md` steps 3 and 7.

## Class requirements

What the class requires before building; the review level comes from `templates/review-levels.md` § Level:

| Class | Before building |
|---|---|
| `trivial` | nothing more |
| `standard` | a `brief` in the conversation, a ticket file in the repo as `tickets` writes it, or a plan file (offer a brief if none); any open question goes to `grill` |
| `critical` | one of those and a finished `grill`; the plan as a tracker comment, drafted through `comms` and posted only on the user's yes, or for a ticket file, a plan file next to it |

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

## Light review

The review of `implement` step 7 at levels 1 and 2, on your own diff in the working tree:

1. Read the diff once, with the untracked files whole: obvious bugs, and every criterion covered. Rate the axes again
   on the diff as built; when `templates/review-levels.md` § Level now gives level 3 or higher, stop here and follow
   `modes/review.md` instead.
2. Check each test or check the diff loosens, as `templates/review-levels.md` § Loosened checks says.
3. At level 2, check the rules the diff falls under: AGENTS.md, CLAUDE.md, `.claude/docs/`, other agents' rule files
   (`.agents/`, `.cursor/rules/`, `.github/copilot-instructions.md`, `GEMINI.md`), `REVIEW.md`, `PRODUCT.md`,
   `DESIGN.md`, and the lint config; a rule file the diff edits is read at the comparison branch's tip. Run the tests
   the diff adds, changes, or covers.
4. When Criticality as built is medium or high, open `modes/review.md` only for its `## security-review` and run it.
5. Report one line: `Review: level <n> · <findings, each with file:line and what goes wrong | none>`, then the lines
   `## security-review` step 5 asks when it ran. A finding is fixed and its check rerun before the commit, or
   reported as not fixed.

## Touches comparison

Before `review`, compare your work with the ticket's `Touches`: `git diff --name-status -M <from>` and `git
status --porcelain` (a `D` with a `??` of the same file is a move), `<from>` being step 6's `<base-sha>`, else
`git merge-base HEAD <base>`. In the report or PR, one line per file touched but not listed and per file
listed but not touched, never waiting on it, besides the line per unrelated finding (shared rule 11).
