# spec-kit
https://github.com/github/spec-kit @ f201054 · Licence: MIT

Spec-kit's analyze template checks cross-artifact consistency after tasks exist; its clarify template turns underspecified areas into targeted questions.

## Taken
- Map every requirement and buildable success criterion to at least one task, and report the uncovered ones. `refs/src/spec-kit/templates/commands/analyze.md` heading "E. Coverage Gaps" → `tickets`

## Avoided
- The extension-hook dispatch and structured report ceremony in analyze/clarify would add process weight without changing jsmd's lean mode files. `refs/src/spec-kit/templates/commands/analyze.md` headings "Pre-Execution Checks" and "Produce Compact Analysis Report"
