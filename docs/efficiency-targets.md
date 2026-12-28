# Efficiency and quality targets for jsmd

What a change to a mode must move, and how it is measured. The baseline is the benchmark of 2026-12-27
(`docs/benchmark-2026-12-27.md`); the user approved these targets on 2026-12-27.

## Baseline

Ratios to a session with no skill on the same tasks and model, sixteen tasks, one session per cell.

| Model | Other skills, mean: cost, time, solved | jsmd: cost, time, solved |
|---|---|---|
| Haiku 5.5 | 0.89, 1.03, 62% (8 skills) | 1.08 to 1.18, 1.15 to 1.31, 56% |
| Sonnet 5.6 | 1.69 (median 1.45), 1.35, 94% (11 skills) | 4.2, 1.7 to 2.0, 94 to 100% |
| Opus 5.6 | 1.80, 2.06, 100% (2 skills) | 1.7 to 2.0, 1.4 to 1.9, 100% |

No skill solved 81% on Haiku and 100% on Sonnet and Opus. The judge gave no skill 4.8 on management and 4.6 on the
report for a person, and jsmd 4.1 and 3.9 to 4.0. A jsmd session on Sonnet spent about a quarter of itself building.

## Targets

| | Stage 1 | Stage 2 |
|---|---|---|
| Cost against no skill, Sonnet and Opus | at most 2.0 | at most 1.5 |
| Time against no skill | measured, no pass mark | at most 1.35 |
| Solved | no less than no skill on Sonnet and Opus | no less than no skill on every model |
| Size rule on the simple tasks | every one | every one |
| Management, report for a person (judge, 1 to 5) | measured, no pass mark | at least 4.5 and 4.4 |
| Share of a session spent building | at least 40% | at least 50% |

The size rule: at most twice the price of no skill, no subagent, no stop to ask, no file nobody asked for.

## Measuring

`docs/benchmark-protocol.md` replaces this section from 2026-12-28 on.

- Three sessions per cell, the same tasks, models, effort and box as the baseline; report the mean and the spread.
- A gap smaller than the spread between repetitions of one cell is no result.
- Two judges that agree for a quality claim; one judge is a hint.
- A pull request that changes what a mode does names the target it moves. It may merge before it is measured, and
  then says so; no release note claims a gain that was not measured.
- A cause is written as fact only from a transcript line or another arm, model or repetition on the same task.

Do not add the content of the tasks to this repository: an agent that edits jsmd after reading them spoils the test.
