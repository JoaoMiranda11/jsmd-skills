# perf

Produce a game performance capture, a budget check per system and a verdict on any build comparison.

## Steps

1. Record the build id, target hardware, frame rate, scene and workload. For a comparison, identify the
   baseline and candidate. Before opening results, read `templates/number-check.md` in the skill's folder
   and write its Claim for each comparison.
2. Take the targets from the project or the user and cite them. Compute the frame budget in milliseconds
   as 1000 divided by target frames per second.
   - List each system under test, the thread or device it runs on, its time allowance in ms per frame,
     any allocation limit in bytes per frame and the statistic each limit applies to.
   - Map serial work, parallel work and waits. Check that the planned critical path fits the frame.
     Count overlapping CPU and GPU work only once when computing elapsed time.
   - Mark missing limits as unset. Ask for a missing frame rate. Propose a split of the available time
     for confirmation when system budgets are missing.
     Never use an observed cost as its own target.
3. Write a repeatable capture procedure. Specify build options, resolution, quality, frame cap, input replay
   or route, starting state, entity count, warm-up, sampling window and profiler settings.
   - Include both steady load and the peak event of interest. Keep their samples separate.
   - For comparisons, alternate baseline and candidate for at least five pairs under the same conditions.
     Each run yields one value per claimed statistic. Frames within a run do not form separate runs.
4. Capture with the project's profiler or read supplied traces. For each run, record the trace location,
   build id, window, frame count, timer resolution, errors and dropped samples.
   - Trace frame delivery end to end alongside system timings, waits and allocations. Check that the
     markers cover the changed work and note any overhead from profiling.
   - If capture is blocked, give the procedure and request the missing trace or access. Label any
     requested comparison `inconclusive` until the necessary evidence is available.
5. For each build and window, show frame times at the median and 95th percentile, the count over budget
   out of all measured frames and the worst frame's location in the trace.
   - Give one row per system with statistic, unit, limit, measured value, headroom and trace reference.
     Mark each limit met, missed or unverified. Locate the work on the critical path in an overrun.
6. For each comparison, follow From runs and Verdict in the skill's `templates/number-check.md` in full.
   Report the paired results and verdict separately from budget compliance. On an inconclusive comparison,
   specify the evidence needed for another run.

## Stop when

The report links the captures, accounts for each budget and gives each requested verdict, or names what
blocked the capture and gives the steps to collect it.

Next: `investigate` for an unexplained overrun.
