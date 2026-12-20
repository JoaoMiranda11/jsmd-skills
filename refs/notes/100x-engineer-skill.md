# 100x-engineer-skill
https://github.com/DeadInternetStudios/100x-engineer-skill @ da712c6 · Licence: MIT; its `NOTICE.md` credits pstack
(MIT) for part of its structure and wording.
A suite of skills and a Node command line tool that takes one brief to a finished, reviewed prototype in one
thread: the riskiest slice first, a full build, polish passes, one thing tested hard, judge rounds by a second
model, and a report. Built from pstack, so several of its practices were already in jsmd through that note.

## Taken
- Name the riskiest assumption, build the smallest slice that tests it, score it on three tests, and pivot the idea
  at most twice. `skills/100x/references/core.md:9,28,38,48` → `templates/implement-prototype.md` § Frame, § Core
- Extras behind one seam each, cut-tested; both sides of a taste fork behind a switch; predicted next asks ranked.
  `skills/100x/references/depth.md:7,27,29,33`, `skills/100x/SKILL.md:23-24` → `templates/implement-prototype.md`
  § Build
- A check counts only after it failed on a defect planted in a throwaway copy; fix the cause, never loosen the
  check. `skills/100x/references/must-not-break.md:39-49` → `templates/implement-reference.md` § Seen failing,
  `implement` step 7
- Invariants written as sentences that can be false. `skills/100x/references/properties.md:31` → `spec` step 3,
  `templates/spec.md` § Seams
- Rejecting more than half the findings means rereading them; a finding that comes back means the fix missed the
  cause. `skills/100x-judge/SKILL.md:53`, `skills/100x-grind/SKILL.md:37` → `templates/implement-revise.md` § Triage
- Stop judge rounds on a stall, not only on a count. `skills/100x-grind/SKILL.md:43` → `review` § Re-review
- The deadline mode: one path in verbs, stock taken by running, cut by hiding, fix only what blocks the path, a
  labelled stub past a quarter of the time left, a check from a clean checkout.
  `skills/100x-wrapup/SKILL.md:27-32` → `templates/implement-deadline.md`
- Boundary values, zero, negative, fraction, and past each limit. `skills/100x/references/properties.md:47` →
  `templates/review-levels.md` § Boundary questions, with ponytail
- A judge from another model than the builder's. `skills/100x-judge/SKILL.md:7` → `mods/roles/rules.md` § Model and
  effort, with claude-code-best-practice

## Avoided
- The command line tool, the property checker, and the verification ledger: they need Node and that tool; jsmd keeps
  the habit (see a check fail) without the machinery.
- Polish passes, named looks, screenshot matrices, and the morning report: they serve visual prototypes.
- "Founder effort" as a default: it conflicts with `lean` and shared rule 11, so it lives only in
  `implement prototype`, which the user calls by name.
- Watchdog, decisions log, status, continue, and voice modes: `go-on`, `lead`, `compact`, and `focus` cover them.
- Solo and bake-off modes, and number phrases in the brief: `evals/` and the user's own words cover them.
