# compound-engineering-plugin
https://github.com/EveryInc/compound-engineering-plugin @ bea80fc · Licence: MIT

CE plugin keeps lessons in the cheapest durable form and reviews diffs against repo-owned criteria files rather than always-loaded instructions.

## Taken
- Discover repo-owned review criteria such as `CODING_STANDARDS.md` and `REVIEW.md` at review time, when they are needed. `refs/src/compound-engineering-plugin/docs/guides/ce-code-review.md` heading "Repo-owned review criteria" → `review`

## Avoided
- The multi-persona review pipeline and the `docs/solutions/` learning store are too heavy for jsmd; review already has levels and failure scenarios, and memory/retro already cover durable fixes. `refs/src/compound-engineering-plugin/docs/guides/ce-code-review.md` heading "Diff-aware persona selection" and `refs/src/compound-engineering-plugin/docs/guides/ce-compound.md` heading "What is worth compounding"
