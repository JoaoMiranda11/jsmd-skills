# logseq
https://github.com/logseq/logseq @ a94a536 · Licence: GNU AGPL v3 (idea only); cljs-sdk and prepared CLI package declare MIT; local notices also include Apache-2.0, MPL-2.0, and MIT components.

Logseq is a local-first outliner and markdown knowledge base.

## Taken
Idea only: no code or text from this repository is used.

- Preserve undo as operations tied to an author and target. History stores direct and inverse operations for eligible local transactions; a new local action invalidates redo.
  `src/main/frontend/worker/undo_redo.cljs:183–200,315–352` → `implement`

- Refresh a derived mirror before writing. The mirror reads the file and records unchanged when contents match, so replacement is atomic and only on change.
  `src/main/frontend/worker/markdown_mirror.cljs:809–818` → `write`

- Keep link identity separate from display title so references survive renames. Normalized keys are stored apart from titles, and backlinks are derived rather than stored.
  → `memory`

- Save reusable query notes as an index, not as a source of truth.
  → `memory`

## Avoided

- Do not clear both undo stacks on an unclassifiable failure. The flow can empty them even without an operation applier.
  `src/main/frontend/worker/undo_redo.cljs:70–74,220–260` → `implement`

## Not checked

Not checked: exact AGPL suffix and the scope of the MIT declaration on the generated CLI package.
