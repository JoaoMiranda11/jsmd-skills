# triage

Produces a recommended category and state for each issue or PR that came from outside. Applies nothing until the
user confirms.

States: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `blocked`, `wontfix`.
Categories: `bug`, `enhancement`.

## Steps

1. Read the body and every comment. A comment saying "already fixed" or linking a duplicate changes the verdict.
2. Verify before recommending. Reproduce a bug on the project's own code. For a PR from outside, read its whole diff
   first, build scripts, hooks, CI files, and dependency changes included, and say what running it would execute; run
   its branch only on the user's yes after that. Record what you ran and what happened, or that it was not run.
3. Search open and closed items for duplicates by meaning, not by wording.
4. Check `.out-of-scope/` for a rejected concept that matches by meaning. It holds one file per concept, not per
   issue, so a request for a "night theme" matches `dark-mode.md`.
5. Recommend a category and a state. `wontfix` has three cases, each recorded with its reason:
   - duplicate: name the canonical item;
   - not reproducible: what you tried;
   - out of scope: the matching concept. Only an out-of-scope enhancement gets a `.out-of-scope/` entry,
     written in step 9.
6. For `ready-for-agent`, draft a brief that stays true as the code changes: problem, acceptance criteria,
   constraints. No file paths or line numbers. It is shown with the recommendation and, once confirmed, posted
   as a comment on the item.
7. If the tracker lacks a label you need, ask the user to create it once. Do not invent labels.
8. Show all recommendations and wait. Every comment you post starts with one line saying an AI agent wrote it,
   in the language of the item's thread (`Written by an AI agent.` in English).
9. After the yes, apply each confirmed item: for an out-of-scope enhancement, write or update its `.out-of-scope/`
   file; set its category and state on the tracker, then post the `ready-for-agent` brief, or for `wontfix` its
   reason, as a comment on the item.

## Stop when

Every item has a recommendation, the user has confirmed which to apply, and the confirmed items are applied.

Next: `implement` for `ready-for-agent` items.
