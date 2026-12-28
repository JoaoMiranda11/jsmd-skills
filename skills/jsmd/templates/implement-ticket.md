# implement: a ticket or a go-on worker

Read by `modes/implement.md`: § Worker inside a `go-on` worker, the rest with a ticket.

## Worker

Inside a `go-on` worker, the brief sets the class, model, effort, worktree, branch, and base; it is the `brief` step 3
asks, and the run's start met the rest of step 3. Skip the waits of steps 1 to 3 and the branch naming of step 6,
claim nothing in step 7, and write nothing to a tracker or backlog: put what only the user can do in the report.
Run `review` alone, with no second agent and no install: the run's own check and reviewer cover the rest. Report
`needs-user` instead of building when you rate the change above the brief's class. With no ticket, the report's `done`
says the `Touches` comparison was skipped (step 7).

## Claim

In step 7: assign the ticket or mark it in progress in the tracker, or set `Status: in progress` in its file. The
tracker write waits for the user's yes (shared rule 7); the ticket file does not. When the repo has a backlog, also
write `taken: <branch>` on the ticket's backlog line.

## Touches comparison

Before `review`, compare your work with the ticket's `Touches`: `git diff --name-status -M <from>` and `git
status --porcelain` (a `D` with a `??` of the same file is a move), `<from>` being step 6's `<base-sha>`, else
`git merge-base HEAD <base>`. In the report or PR, one line per file touched but not listed and per file
listed but not touched, never waiting on it, besides the line per unrelated finding (shared rule 11).
