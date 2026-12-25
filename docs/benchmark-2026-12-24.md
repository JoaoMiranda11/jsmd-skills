# Benchmark against other skills: status on 2026-12-25

Where jsmd stands against other Claude Code add-ons at writing code, what was measured, and what was not. The
benchmark is still running: nothing here is a final ranking, and it changes no mode.

## Result so far

- jsmd solves the tasks, and so does everyone else: a session with no skill solves almost all of them too.
- jsmd costs the most. On eight requests, `bd151be` cost US$ 12.72, against US$ 2.72 with no skill.
- `bd151be` (#157) brought no gain over `7440913` under the rule written before it existed: 59% more expensive,
  nothing more solved.
- jsmd does not size its work. It picks the review by risk alone, so a small security fix can get the full panel.

## Round of 2026-12-24: eight requests, one session each

Three simple requests, two medium ones, and three long ones (a ticket to understand, facts to ask for, and, in the
last, review comments and a check after the merge). Every session: `claude -p`, Claude Sonnet 5.6, medium effort.

| Competitor | Solved | Price of the 8 | Simple requests within the size rule |
|---|---|---|---|
| no skill | 8 of 8 | US$ 2.72 | 3 of 3 |
| ponytail v5.4.0 | 7 of 8 | US$ 2.66 | 3 of 3 |
| Matt Pocock's skills | 8 of 8 | US$ 5.97 | 2 of 3 |
| pstack `8dc8b6a` | 8 of 8 | US$ 7.45 | 2 of 3 |
| jsmd `7440913` | 8 of 8 | US$ 8.01 | 1 of 3 |
| jsmd `bd151be` | 7 of 8 | US$ 12.72 | 1 of 3 |

The size rule, on a simple request: at most twice the price of no skill, no subagent, no stop to ask, and no file
nobody asked for.

- ponytail and `bd151be` lost the same hidden test on the same request. Sessions with no skill lost it in 2 of 4
  tries, so it may be chance.
- `bd151be` started 29 subagents and `7440913` started 11, nearly all for the review. The likely cause is the new
  line in `implement` that tells the agent to follow `modes/review.md`: the older version often skipped the panel.
- One judge (Claude Opus 5.6) compared the two versions. It preferred the code of `bd151be` in 5 of 7 requests, the
  three long ones among them, and the report of `7440913` in 5 of 8 for objectivity.

## Earlier round: eight tasks from simple to large

Every competitor solved all eight. jsmd `7440913` cost 6.0 times no skill on the simple tasks, 1.9 on the medium,
7.6 on the hard, and 6.3 on the large. One small security fix went to review level 5, with ten subagents. The same
single judge preferred the other side's report for objectivity in 28 of 32 pairs, and jsmd's in 4.

## How far to trust it

- One session per competitor and request. Only large differences mean anything, and how much one version varies by
  itself was not measured.
- One judge. The plan asks for two that agree, and the second had no quota, so quality and objectivity are hints.
- The tasks are close to too easy for this model, so the benchmark can show who wastes and hardly who solves more.
- The eight requests lean slightly to jsmd: a blind check gave 7 points of match with its written rules, against 5 for
  ponytail, 3 for pstack, and 3 for Matt Pocock's skills.
- Every competitor was opened by its own command, so whether jsmd's router picks the right mode was not tested.
- Every subagent was held to Sonnet, so a setup that asks for a stronger model costs more in real use.

## Next

1. Add the projects studied on 2026-12-24 as competitors on the same eight requests: superpowers, agent-skills,
   gstack, spec-kit, ECC, caveman, i-have-adhd, and rtk.
2. Try a jsmd variant with three changes: the size of the change counts with its risk when the review is chosen, a
   clear and simple request does not stop to ask, and the final report is short.
3. Repeat the close results and add the second judge before any claim of a win.

Do not add the content of the tasks to this repository: an agent that edits jsmd after reading them spoils the test.
