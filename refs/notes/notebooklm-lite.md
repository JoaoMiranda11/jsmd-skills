# notebooklm-lite
https://github.com/LRriver/NotebookLM-Lite @ 0fb41d0 · Licence: Apache-2.0

NotebookLM-Lite is a self-hosted NotebookLM-style RAG service.

## Taken

- Fall back from a rewritten query to the original question for retrieval. If the rewritten query returns empty, run the original question with the same filters; the original question also guides the answer.
  `backend/core/services/rag_service.py:89–128` → `investigate`

- Give minimum coverage to selected sources. The overview alternates excerpts across sources; the relevance search adds up to one excerpt for missing sources.
  `backend/core/services/rag_service.py:136–159,187–233` → `cite`

- Use stable offsets for chunks so the cited span matches the source after loading. Keep start and end character offsets and validate that `source[start:end]` equals the chunk after normalization.
  → `cite`

- Use closed artifact schemas by template for repeatable outputs such as FAQs, guides, or flashcards.
  → `write`

## Avoided

- Do not assume `top_k` is a ceiling. The overview uses the larger of `top_k` or the number of sources with excerpts; balanced search adds results after the cut with no second limit.
  `backend/core/services/rag_service.py:187–233` → `investigate`
