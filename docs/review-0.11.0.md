# Review of 0.11.0

Read at `c2b6cde` (release 0.11.0, 2026-12-15) on 2026-12-16. Three adversarial passes. This file records what still stands and what was checked and dropped, so a later pass does not re-file the dropped claims. It changes no mode.

`Next:` is the successor (`docs/DESIGN.md`). The chain sentence in `SKILL.md` is a map. The findings below are sentences that disagree with `Next:` or with each other.

Severity: high stops a step the same mode already started; medium is a disagreement an agent can follow the wrong way; low is drift or a recoverable order. Each item names the smallest fix. None is applied here. A fix is scheduled through the backlog, not from this file.

Open board items SKILLS-3 and SKILLS-8 through SKILLS-16 are left as they are.

`tests/test_mode_text.py` freezes `modes/implement.md`'s last line (`Next: pr; for critical, watch once the change is deployed.`). A spike exception on that line updates the test in the same change.

## High

### 1. Review called from implement can end the reply before the commit

`modes/review.md` `## 1` accepts a pre-chosen level only as `/jsmd review 4`. Any other entry rates the axes, shows `templates/review-levels.md`, and ends the reply until the user picks (`modes/review.md` lines 6–26).

`modes/implement.md` step 7 says to run `review` at the class's level on the diff, then commit (line 69). The class table already names that level (lines 30–34). Step 2's yes confirms the class. It is not `/jsmd review N`.

Inside a `go-on` worker the preamble skips the waits of steps 1 to 3 only, and says to run `review` alone (lines 6–11). The level wait is in `review`, so the commit in the same bullet never runs and the attempt stalls.

Smallest fix: in `review` `## 1`, a level the calling step already names is the pick, and the reply continues.

## Medium

### 2. Level 4 and 5 adds, and tests on your own diff, have no method

`templates/review-levels.md` lines 10–11: level 4 adds "runs twice, out of order, concurrently" and "a rollback step that works"; level 5 adds "full suite and benchmarks" and "re-review after fixes". `## Stop when` requires every check of the chosen level (`modes/review.md` lines 117–118).

`## 2` step 5 names the panel at level 5 (line 70). Re-review is a separate section (lines 105–109) that `## 2` does not call. "Run the tests the level needs" is written only for someone else's PR (lines 42–44). The two Adds cells have no step.

Smallest fix: one sentence in `## 2` that maps each Adds cell to a step, including the tests on your own diff.

### 3. A pre-merge validate does not hand the work back

`modes/pr.md` lines 54–55 and `SKILL.md` lines 104–105 put `validate` before the merge and before `watch`, when the ticket names an acceptance environment. `modes/validate.md` line 61 names only `retro`, or none.

The red-watch stop in `validate` step 2 (lines 18–19) applies to the production bullet. Those `Next:` lines do not schedule a second validate after `watch`.

Smallest fix: when this validate was the pre-merge one, `Next:` names the merge, then `watch`.

### 4. Two `Next:` lines name a mode the same mode excludes

`grill challenge` does not settle and writes no files (`modes/grill.md` lines 46 and 52). Its `Next:` is still `spec` or `implement` (line 69), the same line as a grill that produced a plan.

A spike has no PR (`modes/implement.md` lines 40–41). Its `Next:` is still `pr` (line 120), and that line is frozen by `tests/test_mode_text.py`.

Smallest fixes: `Next:` for `grill challenge` is none; `implement`'s `Next:` leaves a spike out, and the test expects the new line.

### 5. `go-on start` gives two orders to a ticket Check

Step 1: a ticket's command runs, in step 2 or in a check, only after the user's yes (`modes/go-on.md` lines 23–24). Step 2: run the check in `dir` now and rewrite one that passes (lines 26–27). The wait is step 4 (line 37).

`scripts/go_on.py` lists every check taken from a ticket in `checks_to_confirm`, for the user to see before anything runs it (lines 115–116).

The two sentences and the script are the disagreement. The yes is step 4; step 2 already ran the command.

Smallest fix: step 2 shows a ticket Check and does not run it; the confirmed check runs after step 4.

### 6. Parallel graph workers break the fast-forward the text asks for

`modes/implement.md` step 8 runs one worker per frontier ticket (line 84). Each worker merges the integration tip before reporting so the manager's merge fast-forwards (lines 89–91). The manager merges one at a time and checks that `git rev-parse` still equals the tip it recorded. The text never says `--ff-only`.

Two workers can both merge that same tip. The second merge is not a fast-forward. The work still integrates; the invariant the sentence states does not hold.

Smallest fix: `git merge --ff-only`; on failure that worker merges the new tip and reports again.

### 7. Triage writes early and does not set tracker state

The header says the mode applies nothing until the user confirms (`modes/triage.md` lines 3–4). Step 5 writes or updates `.out-of-scope/` while recommending, before the wait in step 8 (lines 21 and 26).

The ready-for-agent brief is specified: step 6 shows it with the recommendation and posts it once confirmed (lines 22–24). No step after the yes sets the tracker's state.

Smallest fix: write `.out-of-scope/` after the yes, and name the tracker write that follows a confirmed state.

### 8. With the remote mod on, the reply cannot have a single last line

`mods/remote/rules.md` lines 14–22: the State / Done / Pending / Where block ends the turn, with nothing after it. `SKILL.md` lines 47–48: an asks-first question is the reply's only question and its last line. Pending is "the decision". Neither text puts the question there.

This holds only when the remote mod is on and the router wants to ask.

Smallest fix: the asks-first question is the Pending line, and the block stays last.

### 9. The orchestrate and team push skips `pr` step 1

`mods/roles/modes/orchestrate.md` step 4, with `alignment_covers_pr` on and the branch, remote, base, and reviewers still matching, pushes once the repo's test command passes on the tip, then opens a PR whose body follows `templates/pr.md` (lines 48–54). That path does not run `modes/pr.md` step 1 (conflicts and sequence numbers).

`modes/routine.md` `start` step 2 already runs that pre-flight on each open PR, without writing a body (lines 41–43). `pr` steps 2 and 3 wait, which would undo the alignment cover, so they stay out of this fix.

`mods/roles/modes/team.md` lines 75–78 also push, open a PR, merge, or deploy on a yes to that change, and do not name the pre-flight.

Smallest fix: the covered push runs `modes/pr.md` step 1 first and stops on the blockers it reports. The same sentence belongs on the team ship gate.

## Low

### 10. The chain sentence still writes `implement → review → pr`

`SKILL.md` lines 104–105. `implement`'s `Next:` is `pr`, because step 7 already ran review (CHANGELOG 0.11.0). The sentence does not by itself start a second review. It is one drifted sentence in the map.

Smallest fix: the chain sentence matches `Next:`.

### 11. `watch` names three successors

`modes/watch.md` line 75: `validate` when the item has a requester, `retro` if the rollout went badly, `comms` for a closing message. The router decides when `Next:` names two modes (`SKILL.md` lines 101–102). Validate-then-retro is already the order of the chain and of `validate`'s own `Next:`. When a requester and a bad rollout are both true, and `comms` is also named, the file does not say which runs.

`modes/watch.md` line 70 ("No number, no colour") is the same rule as "never mark green from a feeling". `scripts/watch.py` lines 18–19: unknown counts as yellow, never green.

Smallest fix: one order for the three names, or drop the third from `Next:`.

### 12. On `go-on` `done`, check runs before the commit the script requires

Loop step 2 on `done`: `check`, then request a commit for outstanding work (`modes/go-on.md` line 58). `scripts/go_on.py` `head_sha` refuses uncommitted tracked changes with "commit first" and writes no receipt (line 821). The brief already says to commit before reporting done (`templates/go-on-brief.md` line 31). The mode does not say to `check` again after the commit that follows a refused `check`.

Smallest fix: on `done` with a dirty tree, ask for the commit first, then `check`.

### 13. Rule 7 does not withhold the step-9 replacement for a verdict with notes

`SKILL.md` lines 145–146: a conduct rule that names a message to send replaces only step 9's ask in `comms`. The text still goes through steps 3 to 8 and the send guard, and the rule never covers an external place. It does not mention a verdict with notes.

`modes/comms.md` lines 65–67 and `modes/config.md` lines 53–54 do: the replacement never covers an external place, a verdict with notes, or (in `config`) a blocked draft. Step 10's own yes and the send guard already agree in all three. A blocked draft is already "never send on a conduct rule" (`modes/comms.md` line 63) plus rule 7's line that a mode prohibition wins.

Smallest fix: rule 7 names the verdict-with-notes exception in the same sentence as the external-place one.

### 14. `go-on` still says to record the `VERDICT` line the roles mod drops

`modes/go-on.md` line 62: record a reviewer's `VERDICT` reply as `templates/go-on-review.md` says. That template's last line is `VERDICT <attempt> <sha> pass|fail <reason>` (line 27).

With the roles mod on, reviewers reply in the role's JSON, without that template's reply lines, and the lead records one `verdict` after every reviewer has replied (`mods/roles/rules.md` lines 20–27). `scripts/go_on.py` accepts `verdict` only while the attempt is `judging` (line 1567) and then ends the attempt (lines 541–551), so a second call is refused. The template already says to drop a reply that is not `judging` (lines 31–32).

`SKILL.md` lines 28–29 say a mod rule may not loosen a shared rule. They do not say a mod rule that names a step replaces that step. This `VERDICT` residue is the place that shows.

Smallest fix: `go-on` Loop step 2 says that, with the roles mod on, the reply is the role JSON and `verdict` is called once, as `mods/roles/rules.md` says.

## Checked and dropped

These were claimed and do not stand. A later pass leaves them dropped.

- Four owners of the successor. `Next:` is the owner. The chain sentence is finding 10.
- `modes/lean.md` restating rule 11. The session hook injects Steps and Pitfalls and the test forbids that text from citing rule 11, so the restatement is the copy the hook can print.
- `alignment_covers_pr` loosening rule 7, including a missing tip sha. `covers` is the yes to the names it lists. Orchestrate step 4 asks again when branch, remote, base, or reviewers moved, and the push waits until tests pass on the tip.
- Orchestrate writing the lead ledger. `lead.py day` writes nothing. Orchestrate does not run lead step 6 `row add`. The differences table says there is no ledger.
- Taskdocs as a second state machine. The folder is a record; the tracker and the code win. Replacing the temp handoff with the item folder is the mod's override.
- Three confirms of the day plan. Each path confirms once: lead runs routine `start` steps 1–3 then its own wait; orchestrate runs lead `start` steps 1–2 then one wait at routine step 5; routine alone waits once.
- Two Check contracts. `tickets` points at `go-on` `start` step 2. The template line is a slot hint.
- Shared-file overlap as one function every runner must call. An agent reads one mode, so each runner states its own rule. Orchestrate's file overlap is already SKILLS-10.
- "Through comms" and "Through subagents" as two full procedures. "Through subagents" is the contract when another mode delegates those steps. "Through comms" elsewhere means run the comms mode.
- Routine skipping the todo verbs. The mode says the verbs apply. `help`'s direct `scripts/todo.py start` is locked by `tests/test_mode_text.py`.
- The Files section of `SKILL.md` as a defect. It is a map. Run `--help`. A blurb that disagrees with the script would matter.
- The 120-line cap as a current defect. `backlog`, `go-on`, `implement`, `review`, and `orchestrate` sit on the cap. The rule is to free a file within five lines of the cap before two pull requests add lines.
- The remote mod forbidding `lead`, `go-on`, `team`, and `orchestrate`. The ban does not say "even when asked". Forbidding those modes is the mod.
- `recorded: false` and `todo none` as a second state. `todo none` matches the flag. "No events" is a gloss. An add-only item stays `recorded: false` on purpose.
- A role's watch colour against `watch.py`. The role prompt and the script are different procedures. The prompt does not say to run `/jsmd watch`.
- The single-ticket ready gate. The user names the ticket. The graph is the selector that checks blockers.
- A later `validate` rechecking staging and skipping the red stop. `Next:` does not schedule a second validate. The pre-merge dead end is finding 3.
- Implement step 4 "let the type set the first step" as an order bug. The failing test is written in step 7. Step 4 does not say to write it in that moment.
- The graph refusing a user-named blocked ticket. The user names the ticket. The frontier check belongs to `implement graph`.
