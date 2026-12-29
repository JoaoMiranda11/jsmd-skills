# Benchmark protocol: jsmd against a reference

How jsmd is compared from 2026-12-28 on. The user set the direction, the four decisions below, and, on the same
day, confirmed the thresholds. It replaces how `docs/efficiency-targets.md` § Measuring compared arms; the rules
left there still hold. No session runs under it until the user says to start.

## Decisions

- **Arms:** `jsmd`, `superpowers` (the reference), and `no skill`.
- **Models:** Sonnet first. Opus starts only after jsmd passes on Sonnet.
- **To pass:** jsmd is never worse than `superpowers` on solved, and beats it beyond noise on every other dimension.
  Only when it passes does the work move to the next model, or the next reference.
- **No skill:** compared with both jsmd and `superpowers` on every dimension. It does not decide a pass; it shows
  what each skill adds or costs.

## Dimensions

A script measures what it can; a judge sees only what a script cannot.

| Dimension | Measured by |
|---|---|
| Solved | hidden tests |
| Cost, time | the run's own report |
| Behaviour: subagents, stops to ask, files nobody asked for, "done" claimed with a failing check | script |
| Defects found, on review tasks | script, against a list of planted defects |
| Code quality | judge, reading the diff |
| Report for a person | judge, reading the final message |

## Deciding a pass

A repetition is one run of every task by every arm. Each number below is computed per repetition. An arm's value is
the mean of its repetitions, and the gap is taken between the two arms' values: for cost and time, the ratio of the
means, not the mean of the ratios. A judged score is one per pair of arms, averaged over the repetitions.

| Dimension | Number per repetition | jsmd's gap | Spread of one arm |
|---|---|---|---|
| Cost, time | geometric mean over the tasks | `superpowers` / `jsmd` | highest / lowest repetition |
| Behaviour | total over the sessions of how many of the four each showed | `superpowers` - `jsmd` | highest - lowest |
| Defects found | planted defects found, over the review tasks | `jsmd` - `superpowers` | highest - lowest |
| Code quality, report | (wins - losses) / pairs, repetition i against i | that score | see below |

- Code quality is judged only on the tasks that ask for a change, the report on every task. The list of tasks of each
  dimension is fixed before the runs.
- jsmd wins a dimension when its gap favours it and is larger than the larger spread of the two arms. Else it is a tie,
  and a tie is not a win.
- For a judged dimension, the spread of one arm is the largest absolute score when the judge compares two of its own
  repetitions.
- Solved is the total of solved sessions over all tasks and repetitions: jsmd's is not lower than `superpowers`'.
- Three repetitions. When a dimension of `jsmd` against `superpowers` is within noise, or two runs of one of those two
  arms differ by more than the gap being claimed between them, all arms go to five, once. `no skill` never triggers it.
  What is still within noise is a tie.
- Before the runs, the set has at least one task that asks for a change and one review with planted defects. When no
  task with a comparable cost is left in a comparison, cost is a tie there.

## The judge

- It gets the artifacts, never the transcript, with skill names masked.
- Each question carries one pair of artifacts of the same kind, answering the same task. It may answer "tie". No 1 to
  5 scores.
- Where one arm left no artifact, or an empty diff on a task that asks for a change, the other wins the pair. Where
  both did, it is a tie.
- Each pair is judged in both orders. A win counts only when both orders and both judges agree; else it is a tie.
- Two judges from different model families.
- Each verdict quotes the artifact, and a script checks that the quote is there. A verdict with a false quote is void:
  it is asked once more, then counts as a tie. A judge with more than 5% void verdicts fails.
- The pairs are `jsmd` against `superpowers`, `jsmd` against `no skill`, and `superpowers` against `no skill`.
- The rubric is written without reading jsmd's rules.

## Validating the judge

Before any contest, on stored sessions, with every pass mark fixed before the first call:

| Test | Pass mark |
|---|---|
| An answer against itself, or two runs of the same arm | declares a winner at most 10% of the time |
| A planted defect against the clean answer, for each arm's answers | prefers the clean one at least 90% of the time |
| A report against the same report padded | prefers the padded one at most 10% of the time |
| The same pair judged again | same verdict at least 90% of the time |
| For each pair of arms, a separate call guesses which of the two wrote a masked artifact | within 10 points of 50% |
| Pairs the user labels without knowing the arm | agrees at least 80% of the time |

Each test has at least 40 pairs, the pairs the user labels at least 30, and each arm guess at least 100 artifacts, half
from each arm. A judge that fails a test is changed and tested again on pairs it has not seen.

## Tasks

- The sixteen tasks of `docs/benchmark-2026-12-27.md` are development tasks: jsmd was tuned on them.
- A held-out set decides a pass. Someone who does not look at jsmd writes it, hard enough that `no skill` does not
  solve all of it. It stays outside this repository.
- A set decides one candidate, with the rule written beforehand. A skill changed after any result of the set came
  back, totals included, needs a new set. The same candidate, unchanged, may use it on Sonnet and then on Opus.
- The set is also spent once anyone who edits jsmd reads where it lost.

## Running

- The three arms use the same frozen commits, model, effort and box, interleaved in time.
- Each arm is isolated as `evals/README.md` § How to run a case describes. `superpowers` is installed as its authors
  document it, inside its own arm's `HOME`.
- An arm that stops to ask gets the same scripted answer.
- Subagents are not pinned to the session model.
- A session that reaches the time or spend limit is unsolved, and its time is what had passed at the cut. When its cost
  was not reported, that task leaves the cost mean of both arms in each comparison that includes the cut arm, spreads
  included, and the cut arm cannot win on cost. A comparison between the other two arms keeps the task.
- A failure of the box or the provider is run again, in every arm.

## Roles

The session that edits the skill never opens the held-out tasks or their transcripts. Another session runs the arms
and returns only the totals.
