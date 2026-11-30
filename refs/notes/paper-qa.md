# paper-qa
https://github.com/Future-House/paper-qa @ c692d0d · Licence: Apache-2.0; paper-qa-pymupdf is GNU AGPL v3; test fixtures include CC BY-SA 4.0.

PaperQA is a library for question answering over papers with citation support.

## Taken

- Distribute candidates by partition before applying a global cut. Rank within each group, interleave the lists, and check coverage after the final ranking.
  `src/paperqa/llms.py:132–155,207–239` → `investigate`

- Preserve the subquestion that motivated each search. Group evidence by subquestion after filtering and build citation keys from surviving excerpts; carry the subquestion through the budget decision.
  `src/paperqa/settings.py:1191–1231,1244–1250` → `cite`

- Use code-generated citation keys so citations stay verifiable without trusting model-chosen labels.
  → `cite`

## Avoided

- Do not store a temporary search filter on a shared object during an async call. The code mutates `_texts_filter`, awaits, and cleans only after the loop, so an exception can leak the filter to the next call.
  `src/paperqa/llms.py:217–226,248–261` → `investigate`

- Do not delete invented citation keys silently instead of refusing; also avoid enabling network metadata search by default.
  → `cite`
