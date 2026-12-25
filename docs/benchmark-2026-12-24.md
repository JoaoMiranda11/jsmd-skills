# Benchmark against other skills: status on 2026-12-25

Where jsmd stands against other Claude Code add-ons at writing code, what was measured, and what was not. The
benchmark is still running: nothing here is a final ranking, and it changes no mode.

## Result so far

- jsmd solves the tasks, and so does almost everyone else: a session with no skill solved all eight requests.
- jsmd costs the most. `bd151be` cost US$ 12.72 on the eight requests and `7440913` US$ 8.01, against US$ 2.72 with
  no skill. Of the eleven other projects only ECC, at US$ 8.41, cost more than `7440913`.
- `bd151be` (#157) brought no gain over `7440913` under the rule written before it existed: 59% more expensive,
  nothing more solved.
- jsmd does not size its work. It picks the review by risk alone, so a small security fix can get the full panel.
- superpowers has a process too, and kept to the size of the task: 8 of 8 for US$ 3.40, with no subagent. The session
  picked one or two of its skills per request, and four on the longest.

## Round of 2026-12-24 and 25: eight requests, one session each

Three simple requests, two medium ones, and three long ones (a ticket to understand, facts to ask for, and, in the
last, review comments and a check after the merge). Every session: `claude -p`, Claude Sonnet 5.6, medium effort.

| Competitor | Solved | Price of the 8 | Simple requests within the size rule |
|---|---|---|---|
| ponytail v5.4.0 | 7 of 8 | US$ 2.66 | 3 of 3 |
| no skill | 8 of 8 | US$ 2.72 | 3 of 3 |
| caveman `95227c7` | 7 of 8 | US$ 2.80 | 3 of 3 |
| i-have-adhd `658a9d0` | 7 of 8 | US$ 2.80 | 3 of 3 |
| rtk `a73d9bb` | 8 of 8 | US$ 3.04 | 3 of 3 |
| superpowers `522986d` | 8 of 8 | US$ 3.40 | 3 of 3 |
| gstack `5611d0e` | 6 of 8 | US$ 3.88 | 2 of 3 |
| agent-skills `702dac3` | 8 of 8 | US$ 4.07 | 2 of 3 |
| spec-kit `571736d` | 7 of 8 | US$ 5.22 | 1 of 3 |
| Matt Pocock's skills | 8 of 8 | US$ 5.97 | 2 of 3 |
| pstack `8dc8b6a` | 8 of 8 | US$ 7.45 | 2 of 3 |
| jsmd `7440913` | 8 of 8 | US$ 8.01 | 1 of 3 |
| ECC `88e768f` | 8 of 8 | US$ 8.41 | 0 of 3 |
| jsmd `bd151be` | 7 of 8 | US$ 12.72 | 1 of 3 |

The size rule, on a simple request: at most twice the price of no skill, no subagent, no stop to ask, and no file
nobody asked for.

- Six of the seven failures are one request, always by the same hidden test. Sessions with no skill lost it in 2 of 4
  tries, so it says little about any of them. The seventh is gstack's, on another request, by one hidden test.
- rtk, caveman, and i-have-adhd change the output of commands or the way of answering, not the way of working. Here
  none of the three made the sessions cheaper than no skill.
- `bd151be` started 29 subagents and `7440913` started 11, nearly all for the review. The likely cause is the new
  line in `implement` that tells the agent to follow `modes/review.md`: the older version often skipped the panel.
- The final report of jsmd is among the longest: a median of about 2,100 characters, against 1,500 with no skill and
  900 for caveman. Only pstack's is longer.
- One judge (Claude Opus 5.6) compared the two jsmd versions. It preferred the code of `bd151be` in 5 of 7 requests,
  the three long ones among them, and the report of `7440913` in 5 of 8 for objectivity.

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
- Some projects lose part of what they are in the test box: gstack ran without its browser and second model, spec-kit
  with its steps chained by one sentence of ours, caveman and rtk without their optional proxies, and ECC without
  what it learns between sessions.
- Two sessions, one of agent-skills and one of gstack, were run again: they had stopped for a yes on the plan, and
  the test box took the plan as the finished work and never answered.
- Every competitor was opened by its own command, so whether jsmd's router picks the right mode was not tested.
- Every subagent was held to Sonnet, so a setup that asks for a stronger model costs more in real use.

## Next

1. Try a jsmd variant with three changes: the size of the change counts with its risk when the review is chosen, a
   clear and simple request does not stop to ask, and the final report is short.
2. Compare quality and objectivity against the new competitors once a second judge is available.
3. Repeat the close results before any claim of a win.

Do not add the content of the tasks to this repository: an agent that edits jsmd after reading them spoils the test.
