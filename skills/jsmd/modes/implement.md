# implement

Produces commits that satisfy a ticket's criteria, with rigor sized to the change's risk; it does not reopen the
plan.

## Steps

Inside a `go-on` worker, the brief sets the class, model, effort, worktree, branch, and base; it is the `brief` step 3
asks, and the run's start met the rest of step 3. Skip the waits of steps 1 to 3 and the branch naming of step 6,
claim nothing in step 7, and write nothing to a tracker or backlog: put what only the user can do in the report.
Run `review` alone, with no second agent and no install: the run's own check and reviewer cover the rest. Report
`needs-user` instead of building when you rate the change above the brief's class.

1. Classify the change before touching code.
   - Rate the five axes of `modes/review.md` (Impact, Reversibility, Criticality, Relevance, Cost) on the ticket
     and the planned change, one line of evidence each.
   - Class: every axis low → `trivial`; any medium → `standard`; any high → `critical`.
   - Type: `feature`, `bugfix`, or `spike`.
   - Show class, type, and axes, and wait. The user may raise the class, never lower it below what a high axis
     requires.
2. Ask how to run it, every time.
   - Recommend the entry for the class from `scripts/config.py get dispatch.<class>`: model, effort, and notes
     such as harness flags. A spike takes the next class up; `critical` stays `critical`.
   - Without that setting, recommend in words ("the strongest model, high effort") and offer to fill `dispatch`.
   - The user's answer wins over the setting. Switching this session's model is the user's to do.
3. Check what the class requires before building:

   | Class | Before building | Review |
   |---|---|---|
   | `trivial` | nothing more | level 1 |
   | `standard` | a `brief` in the conversation (offer one if missing); any open question goes to `grill` | level 3 |
   | `critical` | a `brief` and a finished `grill`; the plan as a tracker comment, drafted through `comms` and posted only on the user's yes | level 4 or 5 |

   - When something required is missing, stop and name the mode that supplies it.
4. Let the type set the first step.
   - `bugfix`: a failing test that reproduces the failure, before any fix.
   - `spike`: no production code and no PR. The output is a short report: what was tried, what was learned,
     options, and a recommendation.
5. Restate in three lines what will be built and which seams test it.
   - If the input plan lives only in the conversation, say so.
6. Before committing in any variant, confirm the branch.
   - Never commit on the default branch without asking.
   - Create a branch if the user's rules require it.
   - Name it with `scripts/config.py branch --type <type> --id <ticket id> --title "<ticket title>"`: it prints
     the branch, the base to start from, and the worktree path. When it prints `worktree_use: always`, work in
     that worktree.
   - Before creating that branch, if it will be pushed, check its name on the remote:
     `git ls-remote --exit-code --heads <remote> refs/heads/<branch>` (exit 0: it exists, ask; exit 2: it does not).
   - A push rejected as non-fast-forward means the remote branch holds commits yours lacks: stop, and never
     open a PR for it. After another rejection, such as a hook's, open the PR only once the fixed push succeeds.
   - `branch: null` (no pattern set): name it like the repo's recent branches, then run
     `scripts/config.py branch --name <name>` for its worktree path; start from the printed `base`.
   - Without `git` settings, or when `base` prints `null`, follow the repo's recent branches and start from the
     tip of the local default branch. Get `<name>` from `git symbolic-ref --short refs/remotes/<remote>/HEAD` (strip
     the remote prefix; `<remote>` is the branch's upstream remote, else `origin`). When that ref is missing, take
     `<name>` from `ref: refs/heads/<name>` in `git ls-remote --symref <remote> HEAD`. Start from `refs/heads/<name>`
     only when it exists locally (`git show-ref --verify --quiet refs/heads/<name>`), whichever path gave `<name>`;
     otherwise ask. Only when `git rev-list --count <remote-default>..<local-default>` is above 0
     (`<remote-default>` is `refs/remotes/<remote>/<name>`, `<local-default>` is `refs/heads/<name>`), warn that
     the PR will carry those commits unless they are pushed first. When that count cannot be read, ask.
   - Before the first edit in a worktree made for this run (HEAD detached or on the branch this step named),
     resolve `<base-sha>` with `git rev-parse <base>`. `<base>` is the base this step starts from; for a `go-on`
     worker it is the `base` its brief names, never the default branch. When `git merge-base --is-ancestor
     <base-sha> HEAD` holds, there is nothing to do. When `git merge-base --is-ancestor HEAD <base-sha>` holds,
     fast-forward with `git merge --ff-only --no-overwrite-ignore <base-sha>`. When neither holds, or git refuses,
     stop and ask. A harness-made worktree may start from the remote's tip, so run this check.
   - A convention written in the repo wins over the settings; say which one you followed.
7. For a single ticket:
   - Claim the ticket: assign it or mark it in progress in the tracker, or set `Status: in progress` in its file.
     The tracker write waits for the user's yes (shared rule 7); the ticket file does not.
     When the repo has a backlog, also write `taken: <branch>` on the ticket's backlog line.
   - Test-first at the agreed seams: write one failing test, make it pass, then move to the next.
   - Run typecheck and lint.
   - Run the full relevant suite once at the end.
   - Run `review` at the class's level on the diff.
   - Commit after review.
   - When a step needs something only the user can do and the repo has a backlog (`scripts/config.py backlog`
     shows a file as `ours`), record it with the `need` steps of `modes/backlog.md`.
8. For `implement graph`:
   - Compute the frontier from the blocking edges: tickets whose blockers are all merged, and deployed where an
     edge says so. Run the edge's check; one you cannot run keeps the ticket out of the frontier.
   - Classify each frontier ticket (step 1). Ask once for the whole frontier, one line per ticket with its class
     and the recommended model and effort (step 2). Start each worker with the answer when the harness allows it.
   - Run one worker per frontier ticket in its own git worktree, at the path `config.py branch` prints.
     Claim each ticket as in step 7 before its worker starts.
     When it prints `worktree_use: never`, ask before creating any worktree, or run the tickets one at a time.
   - Pass pointers to the worker: spec path, ticket path, notes. Do not paste summaries.
   - Each worker merges the integration branch tip before reporting so the merge fast-forwards.
   - Recompute the frontier after each merge and each deploy an edge waits on.
   - Review once, at the end, on the integration branch, at the highest class among the tickets. Do not review
     mid-run; it flags unbuilt tickets as failures and loops.
9. Write the commit message in the style, id placement, and language of `scripts/config.py git` (`commit`).
   Without it, use a conventional summary.
   - Add decision trailers when useful: `Constraint:`, `Rejected:`, `Not-tested:`.
10. A worker reports done with the test command and its output.
    - Never report done with a marker string.
11. If a test is skipped inside a worktree, treat it as not run.
    - Examples: missing gitignored file, missing env var.

## Stop when

- Every criterion is shown passing, or, for a spike, the report is delivered.
- Do not close the ticket or tick criteria unless the user asks.

## Pitfalls

- Tests that pass from cache: force a rerun.
- A test server from another branch on the same port can give a false green: stop it or use another port.
- Generated code edited by hand: edit the source and regenerate.
- `<command> | tail` exits with the status of `tail`: read the command's own, with `set -o pipefail` or
  `scripts/quiet_run.py` as `quiet` does.
- Env vars that make a test hit a real external service: override or disconnect them.
- A class picked from the ticket's wording alone: read the files the change touches before rating Criticality.

Next: `review`, then `pr`; for `critical`, `watch` once the change is deployed.
