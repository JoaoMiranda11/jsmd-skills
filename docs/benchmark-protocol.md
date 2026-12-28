# Benchmark protocol: jsmd against a reference

How jsmd is compared from 2026-12-28 on. The user set the direction, the four decisions below, and, on the same
day, confirmed the thresholds. It replaces `docs/efficiency-targets.md` § Measuring. No session runs
under it until the user says to start.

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

## The judge

- It gets one artifact per question, never the transcript, with skill names masked.
- It compares two answers to the same task, and may answer "tie". No 1 to 5 scores.
- Each pair is judged in both orders. A win counts only when both orders and both judges agree; else it is a tie.
- Two judges from different model families.
- Each verdict quotes the artifact, and a script checks that the quote is there. A verdict with a false quote is void.
- The pairs are `jsmd` against `superpowers`, `jsmd` against `no skill`, and `superpowers` against `no skill`.
- The rubric is written without reading jsmd's rules.

## Validating the judge

Before any contest, on stored sessions, with every pass mark fixed before the first call:

| Test | Pass mark |
|---|---|
| An answer against itself, or two runs of the same arm | declares a winner at most 10% of the time |
| A planted defect against the clean answer | prefers the clean one at least 90% of the time |
| A report against the same report padded | prefers the padded one at most 10% of the time |
| The same pair judged again | same verdict at least 90% of the time |
| A separate call guesses the arm from the masked artifact | within 10 points of chance |
| Pairs the user labels without knowing the arm | agrees at least 80% of the time |

A judge that fails a test is changed and tested again on pairs it has not seen.

## Tasks

- The sixteen tasks of `docs/benchmark-2026-12-27.md` are development tasks: jsmd was tuned on them.
- A held-out set decides a pass. Someone who does not look at jsmd writes it, hard enough that `no skill` does not
  solve all of it. It stays outside this repository.
- One confirmation run per candidate, with the rule written beforehand. Once anyone who edits jsmd reads where it
  lost, the set is spent and a new one is needed.

## Running

- The three arms use the same frozen commits, model, effort and box, interleaved in time.
- `superpowers` is installed as its authors document it.
- An arm that stops to ask gets the same scripted answer.
- Subagents are not pinned to the session model.
- Three sessions per cell at least; more when two runs of one arm differ by more than the gap being claimed.
- A gap is beyond noise when it is larger than the spread between repetitions of either arm.

## Roles

The session that edits the skill never opens the held-out tasks or their transcripts. Another session runs the arms
and returns only the totals.
