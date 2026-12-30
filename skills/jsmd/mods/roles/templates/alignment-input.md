# Alignment input

Used by `modes/orchestrate.md` step 3: the one JSON object `roles.py align <item>` reads on stdin.

```json
{"summary": ["at most five lines: what will be done and why"],
 "decisions": ["each one made, with who made it"],
 "risks": ["each with what guards it"],
 "out": ["what stays out"],
 "validation": ["how it will be checked, criterion by criterion"],
 "covers": {"push": {"branch": "...", "remote": "..."}, "pr": {"base": "..."}, "review": {"reviewers": ["..."]}}}
```

- Every line comes from the saved replies of the stages, `stages/decisions.md`, and `stages/notes.md`; a section
  no stage has produced is left empty, never filled from memory. `risks` holds every flaw a failed plan review
  left open.
- Each entry of the five lists is one non-blank line of at most 400 characters. `align` refuses a longer one and
  writes nothing: rewrite it shorter.
- `covers` is what the yes allows with no further question. Leave it out unless `roles.py list` shows
  `alignment_covers_pr` on. Use the exact names: the branch and base of `team.md`'s `build` step, and reviewers
  only as the user or the repository's rule files name them. An unknown one leaves its key out.
