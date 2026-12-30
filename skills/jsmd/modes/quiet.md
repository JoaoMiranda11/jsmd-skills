# quiet
Produce a compact result for a noisy command without hiding failures, errors, warnings, or the summary line.

## Steps
1. Take the command whose raw output is long and mostly noise.
2. Run it through the wrapper:
   `python3 <skill-dir>/scripts/quiet_run.py -- <command>`
3. Report the exit code the wrapper returns: it is the real command's, not a reading of the summary line.
   The header also prints it, with the path of the full raw output when the command failed or lines were left out.
   - A failing run with no line the wrapper recognises as its reason prints raw, up to `--raw-cap` lines (200).
   - On a `[quiet_run] warning:` line, open the full output before naming a cause.
4. Before using any compacted line number to edit a file, open the original file first.
   - Never edit from compacted line numbers directly.
5. When the output itself is the object of debugging, run the raw command instead.

## Stop when
- The command's result is reduced to only the lines that matter, with the real exit code.

Next: none.
