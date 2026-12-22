# cite
Produce an answer where every claim has an openable source, or state not found.

## Steps
1. Break the question into sub-questions.
2. Gather evidence before writing the answer.
   - For a doc that may lag the code, read the code too: what it says is an evidence item like any other.
3. Record each evidence item in a numbered list with:
   - source: path:line@sha, URL, or doc id + title
   - exact short quote
   - the sub-question it serves
4. Locate every quote, the code's included, verbatim with scripts/find_quote.py in the source it is attributed to.
   Having read the line in the file is not locating it.
   - For deployed code, locate it with `scripts/deployed.py grep <repo> --sha <sha> -F -- '<quote>'` instead (shared
     rule 3). A quote of several lines: grep its first line, then read the span with `deployed.py show <repo>
     <path> --sha <sha> --lines <a>-<b>` and confirm every line in order; separate hits on each line are not the
     quote.
   - Do not use a fuzzy best match.
   - If not found, search again or drop the claim.
5. Score each evidence item 0–10 for relevance to its sub-question.
   - Drop any item scoring below 5.
6. Check coverage before writing.
   - Each sub-question has at least one evidence item.
   - For each source the user requested, state whether it contributed.
7. If a search with your own words (a sub-question rephrased, synonyms, a guessed identifier) finds nothing,
   retry with the user's original wording before concluding no source.
8. Write the answer only after the evidence list is built.
   - Put [1], [2] markers next to the claims that use each item.
9. Preserve structure when quoting tables or figures.
   - Table: keep header with row.
   - Figure: keep caption with figure.
   - Book or long doc: keep page with passage.
10. Mark source freshness: record the ref/sha or the date.
11. If no evidence remains for a question, answer exactly:
    "I don't know: no source found" plus where you looked.
    - Never fill the answer from memory.

## Stop when
- The answer is covered by the evidence list, or the not-found statement is delivered.

## Pitfalls
- Do not quote from memory and then locate it later; locate first.
- Do not keep an item that is only loosely related.

Next: none.
