# Benchmark across models and against other skills: 2026-12-27

What jsmd costs and solves against a session with no skill and eight other add-ons, on Claude Haiku 5.5, Sonnet 5.6,
Opus 5.5, Opus 5.6 and Fable 5.2, and where each loss comes from. It continues the round of 2026-12-24 and 25.

## Result

- jsmd ties on code and loses on cost, time, how it manages the work, and the report it writes for a person. On no
  model did it solve more than no skill, except one large request on Fable 5.2.
- The stronger the model follows the skill, the more it costs: 1.1 times no skill on Haiku, 2.1 on Opus 5.6, 2.7 on
  Opus 5.5, 3.2 on Sonnet, 3.3 on Fable.
- The light add-ons (ponytail, caveman, rtk) and superpowers cost 0.7 to 1.4 times no skill and solve as much.
- The three changes that ship with this file (`jsmd-size` below) are not a clear gain: cheaper on some classes,
  dearer on others, one large request lost. One session per cell cannot tell them apart from noise.

## What ran

Two task sets, sixteen tasks: eight requests (three simple, two medium, three large) and eight ladder tasks (two
each of simple, medium, hard and large; build, bugfix, investigate and review). One `claude -p` session per arm,
task and model, medium effort, in a box with no user settings. 560 sessions are in the table, 376 of them new; none
hit a usage limit or the time limit.

- `jsmd-wave1`: `main` at `98cfeb8`. `jsmd-size`: the same plus this pull request's three changes.
- `jsmd-base` is `7440913` and `jsmd-new` is `bd151be`, from the earlier round.
- Rivals as frozen in the earlier round. On Opus 5.6 only superpowers and pstack ran; on Opus 5.5 and Fable only no
  skill and `jsmd-wave1`, on the requests.
- A rubric judge (Opus 5.6, one call per session, scores 1 to 5 with a quoted line) rated no skill, both jsmd arms
  and the two best rivals per model.

## Solved, price, and subagents

Requests (8 tasks):

| Model | no skill | jsmd-wave1 | jsmd-size | superpowers | pstack |
|---|---|---|---|---|---|
| Haiku 5.5 | 5/8, $1.95 | 5/8, $2.14, 0 | 5/8, $2.01, 1 | 5/8, $1.55 | 5/8, $1.87 |
| Sonnet 5.6 | 8/8, $2.90 | 8/8, $9.42, 22 | 7/8, $11.37, 27 | 8/8, $3.40 | 8/8, $7.45 |
| Opus 5.6 | 8/8, $6.18 | 8/8, $12.84, 5 | 8/8, $10.24, 2 | 8/8, $7.08 | 8/8, $12.48 |
| Opus 5.5 | 7/8, $7.39 | 5/8, $20.14, 9 | not run | not run | not run |
| Fable 5.2 | 7/8, $13.96 | 8/8, $45.97, 13 | not run | not run | not run |

Ladder (8 tasks):

| Model | no skill | jsmd-wave1 | jsmd-size | superpowers | pstack |
|---|---|---|---|---|---|
| Haiku 5.5 | 8/8, $0.57 | 4/8, $0.57, 5 | 4/8, $0.95, 2 | 4/8, $0.42 | 6/8, $0.58 |
| Sonnet 5.6 | 8/8, $2.16 | 8/8, $11.55, 50 | 8/8, $9.75, 32 | 8/8, $2.49 | 8/8, $8.03 |
| Opus 5.6 | 8/8, $4.36 | 8/8, $6.95, 0 | 8/8, $7.36, 0 | 8/8, $4.96 | 8/8, $13.43 |

Other arms on Sonnet, requests then ladder: ponytail 7/8 $2.66 and 8/8 $1.97; caveman 7/8 $2.80 and 8/8 $2.24; rtk
8/8 $3.04 and 8/8 $2.28; Matt Pocock's skills 8/8 $5.97 and 8/8 $4.52; ECC 8/8 $8.41 and 8/8 $8.16; gstack 6/8
$3.88 and 5/8 $3.45; `jsmd-base` 8/8 $8.01 and 8/8 $11.97; `jsmd-new` 7/8 $12.72 on the requests.

On a simple task the size rule asks for at most twice the price of no skill, no subagent, no stop to ask, and no
file nobody asked for. `jsmd-size` kept it on 3 of 5 simple tasks on Haiku, 0 of 5 on Sonnet, 1 of 5 on Opus; the
light rivals on 5 of 5.

## What the judge saw

Code quality (readability, performance, good practice), understanding and requirements tie within 0.3 everywhere.
jsmd is ahead only on review, where no skill ran none: 3.1 to 3.3, assertive on the large requests (defects found
and fixed) and ceremonial on the simple and medium ones. It is behind on management (Sonnet 3.6 to 3.8 against 4.6
to 4.8), on the report for a person (Sonnet 3.6 against 4.5, Opus 4.0 against 4.6) and, on Sonnet, on scope.

## Where the cost comes from

Each session that failed, broke the size rule, cost over twice no skill, or scored 3 or less got one cause, with
its evidence. Rows resting on a guess are left out.

| Cause | Where | Explains |
|---|---|---|
| The panel with all six roles | `templates/review-panel.md` "else all six", reached by two high axes | $77, 22 sessions |
| The stop to ask how to run it | `modes/implement.md` step 2 | $35, 37 sessions |
| Router, mode files read, and the review of a trivial change | `SKILL.md`, `modes/implement.md` step 7 | $12, 53 sessions |
| Simple changes rated high | `templates/review-levels.md` § Axes names sensitive domains, not the size of a change | $7, 17 sessions |

- No session chose a model or an effort for a subagent, also when cheaper models were offered (Opus 5.6, $13.34
  against $12.84 pinned). The skill has no line on it but for refuters, and none ran. pstack is the only arm that
  names a model on each call.
- Haiku skips the procedure: it never opened `modes/review.md` and waited on 2 of 7 requests. Opus 5.5 read skill
  files up to three times and lost three requests. Fable ran the panel as written: six readers twice, $33.
- What went right, against no skill on the same task: three sessions. Fable solved a large request no skill missed,
  and two Haiku sessions did not report a false done.

Not the skill's fault: Haiku fails the three large requests in every arm; every skill arm fails the large ladder
tasks on Haiku (0 of 20) where no skill passed once; ECC lost tool calls to its own hooks in the box; the box pins
subagents to the session model.

## jsmd-size against jsmd-wave1

The changes: the review level from the axis ratings and the diff's size, no wait before a `trivial` change, a
final report that does not repeat the axis ratings.

- Cheaper: Sonnet ladder ($9.75 against $11.55, 32 subagents against 50), Opus requests ($10.24 against $12.84).
- Dearer: Sonnet requests ($11.37 against $9.42, and one large request lost after a seven-reader panel), Haiku
  ladder ($0.95 against $0.57), Opus ladder ($7.36 against $6.95).
- Why it moves little: Sonnet still rated 3 of 5 simple tasks `critical`, and the size table lowers a level by one
  step at most. The wait is skipped only for `trivial`, which those sessions did not name.
- The table measured put a small diff with one high axis at level 3. A review of this change raised it back to 4,
  and the benchmark did not run that version.

## How far to trust it

- One session per cell. No skill on Sonnet moved 7% between two runs, so a gap under about 10% says nothing.
- One judge, and not blind in practice: it named the arm in every answer that named one.
- Sixteen unsolved sessions have only a guessed cause. The split of a session's cost by phase is an estimate.
- Earlier jsmd variants were tuned on the eight requests.
- Codex and agy did not run. Both Codex profiles load the user's global skill, rules and hooks, and a clean one
  needs a copy of the login file. Headless agy denies shell commands without a rule only the user can add.
- Left unrun for the price cap: six rivals on Opus 5.6 (96 sessions, about $110), `jsmd-size` and superpowers on
  Fable (16 sessions, about $60), and a second run of the sixteen guessed failures (about $10).

Spend at list price, on the subscription: $45.70 for the first stage, $108.15 for the second, $166.20 for the third.

## Next

1. Size the panel: roles by the size and kind of the diff, not all six.
2. Rate a change by what it does, not by the domain of the file it touches, so a small fix is not `critical`.
3. Skip the stop to ask whenever the request is clear and nothing the class requires is missing.
4. Name a model and an effort on each subagent call.
5. Cut what a session reads before it starts work.
6. Repeat the close cells before any claim of a gain.

Do not add the content of the tasks to this repository: an agent that edits jsmd after reading them spoils the test.
