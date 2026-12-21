# Number check

Use when a performance number is about to move an action or a report (a merge, a rollback, a threshold, a claim in a PR body or a message). Answer it in the reply; save no file.

## Claim

Write the claim as one sentence before reading any result: what changed, what was measured, in which unit, and which direction is better for that unit (lower time, higher rate). Every later answer refers to this sentence.

## From runs

Answer each item from runs done or read, never from memory or a description:

- What limits the measured thing (CPU, disk, network, a lock, the tool itself).
- Whether both sides ran tuned the same way (same settings, data, warm-up, machine).
- The arithmetic of the physical limit, and how close the result is to it.
- The error count of each side, and what it does to the numbers.
- At least 5 runs of each side, alternated A B A B ..., giving at least 5 pairs. Record them as pairs and report, per side, the median and the range. For each pair, take the difference as the changed side minus the other side, in the claim's unit; report the median paired difference, the range of the paired differences, and the resolution (the smallest difference the tool can tell apart).
- The end-to-end slice: what the user sees, not only the measured part.
- Whether the work landed inside the measured region.

A source read over time that cannot be run again alternately (a past deploy, a `watch` source) has no alternated runs. Reading both sides over the same window is not alternation: the same window does not replace alternation.

## Verdict

Give exactly one of `faster`, `slower`, `no measurable difference`, `inconclusive`. Take the first rule that applies.

1. A validity condition fails: a From-runs item unanswered, the two sides not tuned the same way (settings, data, warm-up, or machine differ), fewer than 5 alternated pairs or no alternation possible, errors not accounted for, the work outside the measured region, or the end-to-end slice disagreeing with the measured region. The verdict is `inconclusive`; name the missing evidence.
2. Every paired difference is better by more than the resolution: `faster`. Every one is worse by more than the resolution: `slower`.
3. The whole range of the paired differences lies within the resolution: `no measurable difference`.
4. Otherwise, `inconclusive`: the pairs split both ways beyond the resolution, or most beat the resolution and some do not. Name the runs to add.

The medians and the per-side ranges never decide the verdict alone, and overlapping ranges do not decide the verdict: only the paired differences do. The verdict line quotes the per-side medians and the median paired difference, when there are pairs.

Example: lower time is better; five pairs, each 8 to 14 ms faster on the new side, the resolution 3 ms, the per-side ranges 100-130 ms and 90-120 ms. The ranges overlap, yet every pair is better by more than the resolution: rule 2, verdict: `faster`.

On `inconclusive`, do not act on the comparison or report it as a difference: report the verdict and what is missing. The readings themselves can still be shown as observations, as a `watch` round shows each source against its thresholds.
