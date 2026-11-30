# kotaemon
https://github.com/Cinnamon/kotaemon @ 9ad3e4e · Licence: Apache-2.0; Cookiecutter generated-project template setup declares MIT for the generated project.
QA/RAG toolkit for building evidence-based answers with explicit citation formatting.

## Taken
- Preserve evidence structure when preparing context: read tables with their headers, preserve source/page labels, and keep images separate from captions. `libs/kotaemon/kotaemon/indices/qa/format_context.py:49-98,100-114` → `cite`
- Build a numbered evidence catalog before prose, with two literal anchors delimiting each passage, and require both anchors in the same identified passage before publishing a claim. `libs/kotaemon/kotaemon/indices/qa/citation_qa_inline.py:28-47,103-150` → `cite`

## Avoided
- Do not treat visual highlighting as citation validation: the search matches anchors across all retrieved documents and picks the best available match without binding it to the passage ID indicated in the answer. `libs/kotaemon/kotaemon/indices/qa/citation_qa_inline.py:322-361`
