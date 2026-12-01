# quiet
Produce a compact result for a noisy command without hiding failures, errors, warnings, or the summary line.

## Steps
1. Take the command whose raw output is long and mostly noise.
2. Run it through the wrapper:
   `python3 <skill-dir>/scripts/quiet_run.py -- <command>`
3. Let the wrapper keep failures, errors, warnings, and the summary line.
   - The wrapper falls back to raw output when compaction would not be smaller.
   - The wrapper falls back when compaction would drop a failure.
   - The wrapper is never worse than raw output for the preserved signal.
4. Report the exit code the wrapper returns: it is the real command's, not a reading of the summary line.
   The header also prints it, with the path of the full raw output if you need more.
5. Before using any compacted line number to edit a file, open the original file first.
   - Never edit from compacted line numbers directly.
6. When the output itself is the object of debugging, run the raw command instead.

## Stop when
- The command's result is reduced to only the lines that matter, with the real exit code.

## Pitfalls
- Do not derive file positions from compacted output.
- Do not report a green summary as exit code 0 when the real command exited non-zero.

Next: none.
