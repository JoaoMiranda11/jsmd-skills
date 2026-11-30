# ai-memory
https://github.com/akitaonrails/ai-memory @ ccc7dc0 · Licence: MIT; web UI fonts Chakra Petch, IBM Plex Sans, JetBrains Mono OFL-1.1.
Memory system for storing, consolidating, and updating AI notes with explicit confidence and provenance handling.

## Taken
- Treat new evidence and content changes as distinct operations: compare body hash and relevant metadata without generation time, keep the ID when content coincides, and attach the new evidence separately. `crates/ai-memory-store/src/ops.rs:2282-2309` → `memory`
- Define the defect signature before migrating stored values: repair only the exact stale-condition, preserve values that are intentionally different, and verify a second run leaves no changes. `crates/ai-memory-core/src/okf.rs:161-186,323-343` → `memory`
- Before deriving identity from a slug, add disambiguation by the full Unicode title; otherwise distinct titles with a common ASCII word can overwrite one another. `crates/ai-memory-consolidate/src/slug_digest.rs:1-10,29-58` → `memory`
- Use the server as an optional store instead of copying its ideas: `memory_write_page` with `create_only` and `expected_page_id` enforces no-duplicate and no-lost-update, `source_files` holds `depends_on`, and `memory_feedback` `stale` puts a changed dependency in `memory_lint`. Custom frontmatter is not kept (it lands as a second block in the body), so trust goes in a tag. `docs/programmatic-memory.md`, `docs/ARCHITECTURE.md:893` → `aimem.py`

## Avoided
- Do not derive note identity directly from an ASCII slug without reporting collisions from shared words. `crates/ai-memory-consolidate/src/consolidator.rs:1575-1610`
