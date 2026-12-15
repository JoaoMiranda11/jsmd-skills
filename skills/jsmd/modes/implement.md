# implement

Produces commits that satisfy a ticket's criteria, with rigor sized to the change's risk; it does not reopen the plan.

## Steps

Inside a `go-on` worker, the brief sets the class, model, effort, worktree, branch, and base; it is the `brief` step 3
asks, and the run's start met the rest of step 3. Skip the waits of steps 1 to 3 and the branch naming of step 6,
claim nothing in step 7, and write nothing to a tracker or backlog: put what only the user can do in the report.
Run `review` alone, with no second agent and no install: the run's own check and reviewer cover the rest. Report
`needs-user` instead of building when you rate the change above the brief's class.

1. Classify the change before touching code.
   - First read the files the change touches, from the ticket's `Touches` when it has one. After a blocker merges,
     read them again and re-check `Touches` against what it changed.
   - Rate the five axes of `modes/review.md` (Impact, Reversibility, Criticality, Relevance, Cost) on the ticket
     and the planned change, one line of evidence each.
   - Class: every axis low → `trivial`; any medium → `standard`; any high → `critical`.
   - Type: `feature`, `bugfix`, or `spike`.
   - Show them with step 2's recommendation.
2. Ask how to run it, every time.
   - Recommend the entry for the class from `scripts/config.py get dispatch.<class>`: model, effort, and notes
     such as harness flags. A spike takes the next class up; `critical` stays `critical`.
   - Without that setting, recommend in words ("the strongest model, high effort") and offer to fill `dispatch`.
   - The user's answer wins over the setting. Switching this session's model is the user's to do.
   - Show class, type, axes, and this recommendation in one message, and wait once; the user may raise the class,
     never lower it below what a high axis requires.
3. Check what the class requires before building:

   | Class | Before building | Review |
   |---|---|---|
   | `trivial` | nothing more | level 1 |
   | `standard` | a `brief` in the conversation, a ticket file in the repo as `tickets` writes it, or a plan file (offer a brief if none); any open question goes to `grill` | level 3 |
   | `critical` | one of those and a finished `grill`; the plan as a tracker comment, drafted through `comms` and posted only on the user's yes, or for a ticket file, a plan file next to it | level 4, or 5 with two or more high axes (`modes/review.md` `## 1` step 3) |

   - A plan file is `<ticket-stem>.plan.md` in the ticket's folder: what step 5 restates, and the `grill` outcome.
   - When something required is missing, stop and name the mode that supplies it.
4. Let the type set the first step.
   - `bugfix`: a failing test that reproduces the failure, before any fix.
   - `spike`: no production code and no PR. The output is a short report: what was tried, what was learned,
     options, and a recommendation. Its empty diff is no `Touches` deviation.
5. Restate in three lines what will be built and which seams test it; point to the ticket, `brief`, or plan by
   path, or say it is in the conversation.
6. Before committing in any variant, confirm the branch.
   - Never commit on the default branch without asking.
   - Create a branch if the user's rules require it.
   - Name it with `scripts/config.py branch --type <type> --id <ticket id> --title "<ticket title>"`: it prints
     the branch, the base to start from, and the worktree path. When it prints `worktree_use: always`, work in
     that worktree.
   - When `git rev-parse --path-format=absolute --git-dir` differs from `git rev-parse --path-format=absolute
     --git-common-dir`, this session already runs in a linked worktree (a `lead` session's, a harness's): work there
     and create no worktree, even with `worktree_use: always`. Still name the branch and rename the current one to
     it, except inside a `go-on` worker, which keeps its branch.
   - For a branch that will be pushed, follow `templates/default-branch.md` § Pushing.
   - `branch: null` (no pattern set): name it like the repo's recent branches, then run
     `scripts/config.py branch --name <name>` for its worktree path; start from the printed `base`.
   - Without `git` settings, or when `base` prints `null`, follow the repo's recent branches and start from the
     local default branch as `templates/default-branch.md` § Default branch resolves it.
   - Before the first edit in a worktree made for this run, bring it to the base as `templates/default-branch.md`
     § Worktree base says; for a `go-on` worker, the base is the `base` its brief names.
   - A convention written in the repo wins over the settings; say which one you followed.
7. For a single ticket:
   - Claim the ticket: assign it or mark it in progress in the tracker, or set `Status: in progress` in its file.
     The tracker write waits for the user's yes (shared rule 7); the ticket file does not.
     When the repo has a backlog, also write `taken: <branch>` on the ticket's backlog line.
   - Test-first at the agreed seams: write one failing test, make it pass, then move to the next.
   - Run typecheck and lint; once at the end, run the full relevant suite.
   - Before `review`, compare your work with the ticket's `Touches`: `git diff --name-status -M <from>` and `git
     status --porcelain` (a `D` with a `??` of the same file is a move), `<from>` being step 6's `<base-sha>`, else
     `git merge-base HEAD <base>`. In the report or PR, one line per file touched but not listed and per file
     listed but not touched, never waiting on it, besides the line per unrelated finding (shared rule 11). With no
     `Touches` or no ticket, skip it and say so.
   - Run `review` at the class's level on the diff, then commit.
   - When a step needs something only the user can do and the repo has a backlog (`scripts/config.py backlog`
     shows a file as `ours`), record it with the `need` steps of `modes/backlog.md`.
8. For `implement graph`:
   - Compute the frontier from the blocking edges: tickets whose blockers are all merged, and deployed where an
     edge says so. Run the edge's check; one you cannot run keeps the ticket out of the frontier.
   - Classify each frontier ticket (step 1). Ask once for the whole frontier, one line per ticket with its class
     and the recommended model and effort (step 2). Start each worker with the answer when the harness allows it.
   - Before the first worker, name the integration branch with `scripts/config.py branch --type <the tickets' type>
     --title "<graph> integration"`, `<graph>` being the spec folder's name. When the tickets' types differ, it
     exits 1, or it prints `branch: null`, name it `implement/<graph>/run` and run `config.py branch --name
     implement/<graph>/run` for its worktree path. When that exits 1 too, or prints `base: null`, take the base as
     `templates/default-branch.md` § Default branch resolves it. Record the base sha, create the branch (`git
     worktree add -b <name> <worktree> <base-sha>` when `worktree` is a path, else `git branch <name> <base-sha>`),
     and record its tip.
   - Run one worker per frontier ticket in its own git worktree, at the path `config.py branch` prints.
     Claim each ticket as in step 7 before its worker starts.
     When it prints `worktree: null`, or there are no `git` settings, say the path of each worker's worktree and
     wait, or run the tickets one at a time; never start a worker without a path.
   - Pass pointers to the worker: spec path, ticket path, notes. Do not paste summaries.
   - Each worker merges the integration branch tip before reporting so the merge fast-forwards.
     Merge their results into it one at a time; before each merge, `git rev-parse <integration>` must equal the tip
     you recorded, else stop and ask; record the new tip.
   - Recompute the frontier after each merge and each deploy an edge waits on.
   - Then compare as in step 7 the integration branch, from its recorded base sha, to the tickets' `Touches` union.
     A ticket without `Touches` is left out of the union, and its files are not reported as unlisted.
   - Review once, at the end, on the integration branch named above, at the highest class among the tickets. Do
     not review mid-run; it flags unbuilt tickets as failures and loops.
9. Write the commit message in the style, id placement, and language of `scripts/config.py git` (`commit`).
   Without it, use a conventional summary.
   - Add decision trailers when useful: `Constraint:`, `Rejected:`, `Not-tested:`.
10. A worker reports done with the test command and its output, never with a marker string.
11. If a test is skipped inside a worktree (missing gitignored file, missing env var), treat it as not run.

## Stop when

- Every criterion is shown passing, or, for a spike, the report is delivered.
- Do not close the ticket or tick criteria unless the user asks.

## Pitfalls

- A test server from another branch on the same port can give a false green: stop it or use another port.
- Generated code edited by hand: edit the source and regenerate.
- `<command> | tail` exits with the status of `tail`: read the command's own, with `set -o pipefail` or
  `scripts/quiet_run.py` as `quiet` does.
- Env vars that make a test hit a real external service: override or disconnect them.

Next: `pr`; for `critical`, `watch` once the change is deployed.
