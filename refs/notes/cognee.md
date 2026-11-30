# cognee
https://github.com/topoteretes/cognee @ 1961133 · Licence: Apache-2.0; BEAM eval artifacts include CC BY-SA 4.0; LoCoMo artifacts reference IDs and audit error types with CC BY-NC 4.0 attribution.
Memory and graph system with incremental chunking, execution receipts, and license-compatibility tooling.

## Taken
- Before accepting an incremental update, recompose the document in the new order and require equality with the target; keep unchanged chunks with the same bytes and ID while excluding them from removals. `cognee/modules/chunking/incremental_chunking.py:309-321` → `memory`
- Bind derived artifacts to the execution that produced them: when a receipt includes hashes, verify each derived file against the byte hash before incorporating it into a report or index. `cognee/tasks/code_graph/enola.py:685-700` → `memory`
- Inspect distributed content beyond the root manifest: look for license notices in bundled native libraries and mark each component whose license remains open. `scripts/check_license_compatibility.py:198-248,302-322` → `cite`

## Avoided
- A zero exit code from the license checker is not proof that all components have known licenses; it lists undeclared distributions and libraries, but exit status depends on the copyleft findings it counts. `scripts/check_license_compatibility.py:302-337`
