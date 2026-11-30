# aider
https://github.com/Aider-AI/aider @ 5dc9490 · Licence: Apache-2.0

Aider builds a compact repo map by ranking definition and reference edges instead of listing files alphabetically.

## Taken
- Order a module map by reference density from likely entry points, not alphabetically. `refs/src/aider/aider/repomap.py` function `get_ranked_tags_map` → `guide`

## Avoided
- The tag cache, tree-sitter queries, and token-budget binary search are implementation details; jsmd scripts stay standard-library Python and refs hold no third-party code. `refs/src/aider/aider/repomap.py` function `get_ranked_tags`
