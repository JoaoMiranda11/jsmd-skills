# memory
Produce and maintain durable notes in `.memory/` or an ai-memory server, with provenance and staleness checks.

## Steps
1. Read the requested action: add, update, read, revoke, or prune.
   - A request to record what a round produced: fill `templates/summary.md` § Format per objective (Objective, Facts,
     Decisions, Open) and show it as the answer. Store each Facts or Decisions line that passes the template's § What
     memory stores as its own note through steps 3 to 5; the fact text is the line without its ` · <status>` suffix,
     plus `PR #N` when that status names one and the line has no other pointer; the status never goes into the note's
     `status` field. A line marked `planned` is shown, not stored: it is not yet true, and Open carries it. Objective
     and Open are shown, not stored.
2. Pick the store with `scripts/aimem.py ping`.
   - Exit 0: use ai-memory, only through `aimem.py` (see "With ai-memory").
   - Exit 3 saying "use .memory/ files": store one markdown file per fact under `.memory/`.
   - Exit 3 otherwise: the store cannot be used (the server is down, or the settings are invalid). Report "Store
     unavailable" with the reason the script printed (step 7) and write nothing, not even to `.memory/`: a note in
     the wrong store is never found again.
3. For add or update, search for an existing note with the same meaning.
   - Match by exact id, or by same subject and claim.
   - If found, update that note or add evidence; do not duplicate.
   - If found and the request brings nothing new (same claim, same source), tell the user it is stored; write
     nothing.
4. You write only the fact text. Derive the rest mechanically, never from the title alone:
   - `id`: `printf '%s' "<fact text>" | sha256sum | cut -c1-12` at creation. Keep it when the note is updated.
   - `observed`: today's date from `date +%F`.
   - The file is `.memory/<id>.md`, and `.memory/INDEX.md` gets one line: `<id> · <subject> · <first line>`.
5. Write each note with this frontmatter and body:

```yaml
---
id: <12-char content hash>
observed: <YYYY-MM-DD>
source: user said | code at <path>@<sha> | doc <path>@<sha> | inferred
trust: user | code | doc | inferred
depends_on:
  - <path>@<sha>
status: active | revoked
---
<fact in one to three lines>
```

6. When reading, use a budget.
   - L0: the lines of `.memory/INDEX.md`.
   - L1: body only for notes relevant to the question.
   - L2: sources only when verifying.
7. Report read limitations.
   - Results were empty.
   - Cut by budget: how many notes left out.
   - Store unavailable.
8. Check staleness before relying on a note.
   - For each `depends_on` path@sha, run `git log <sha>..HEAD -- <path>` from the repo root.
   - If changes exist, report the note as "possibly outdated".
   - Re-verify any stale note before using it. Still true: set each changed `depends_on` to the sha you verified
     at. No longer true: revoke it (step 9).
9. Revoke, never delete.
   - Set `status: revoked` with date and reason.
   - Keep the note as a lesson.
10. On write, do not judge contradiction globally.
    - Check only notes with the same subject.
11. Prune: run step 8 on every active note, then show one line per stale note with the proposal (re-verify and
    keep, or revoke with a reason). Apply only what the user approves. Pruning revokes; it never deletes a file.

## With ai-memory
Steps 3 to 10 still apply; `aimem.py` does their mechanical parts. Never write `.memory/` or `INDEX.md` here.
Exit 1 means the server answered and refused: relay the reason, nothing was written. `scope: "new"` from `ping`
means no note exists yet; the first `add` creates the scope.
- Add: `aimem.py add --fact <text> --subject <s> --trust <t> --source <s> --depends <path>@<sha>`. Refused as
  "already exists": the same fact is stored; update that note instead.
- Update: `aimem.py update <id>` with only the changed fields. `--depends` replaces the entry for that path and
  keeps the others; `--drop <path>` removes one. Refused as "changed": run `get` again, then redo it.
- Read: L0 `aimem.py index`, L1 `get <id>` or `search <text>`. A note with `status: revoked`, or an index line
  ending in `revoked`, is a lesson, never a current fact.
- Staleness: `aimem.py check <id>`, from inside the repository. It runs the git log of step 8 and flags changed
  notes `stale` in ai-memory. An `unknown` entry is a commit missing from this checkout: report the note as
  unverified, not as stale. After re-verifying, a note that still holds gets
  `aimem.py update <id> --depends <path>@<sha verified>`, which clears the flag.
- Revoke: `aimem.py revoke <id> --reason <why>`.
- Prune: `aimem.py index` for the active notes, `check` on each, then step 11.

## Stop when
- The requested memory operation is complete and any stale notes used are flagged.

## Pitfalls
- Do not create a second note for the same subject and claim.
- Do not delete a note that should be revoked.

Next: usually none. To check a note against the code, `cite`.
