# rtk
https://github.com/rtk-ai/rtk @ 97e68d5 · Licence: Apache-2.0; `engine/` and `proxy/` are BUSL-1.1 (idea only)

RTK is a command-line agent toolkit with output compaction and filters.

## Taken
Idea only: no code or text from this repository is used.

- Compare compacted output against what the agent really sees. Count the summary with recovery notice and line break; accept ties and check that diagnostics are preserved because stderr is handled separately.
  `src/core/guard.rs:24–33`, `src/core/runner.rs:42–49`, `src/core/runner.rs:335–373` → `quiet_run.py`

- Measure savings against the equivalent reading, not the whole file. If the user requested a line window, compare against the same window of the original.
  `src/cmds/system/read.rs:252–285` → `quiet_run.py`

## Avoided

- Do not use numbering from a filtered read as an edit coordinate. The command may filter and truncate before numbering; open the original before citing a line or building a patch.
  `src/cmds/system/read.rs:93–104`, `src/cmds/system/read.rs:121–134` → `quiet_run.py`
