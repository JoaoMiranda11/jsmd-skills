# memory
Produce and maintain durable notes in `.memory/` or an ai-memory server, with provenance and staleness checks.

## Steps
1. Read the requested action: add, update, read, revoke, or prune.
2. Pick the store with `scripts/aimem.py ping`.
   - Exit 0: use ai-memory, only through `aimem.py` (see "With ai-memory").
   - Exit 3 saying "use .memory/ files": store one markdown file per fact under `.memory/`.
   - Exit 3 otherwise: the server is down. Report "Store unavailable" (step 7) and write nothing, not even to
     `.memory/`: a note in the wrong store is never found again.
3. For add or update, search for an existing note with the same meaning.
   - Match by exact id, or by same subject and claim.
   - If found, update that note or add evidence; do not duplicate.
4. You write only the fact text. Derive the rest mechanically, never from the title alone:
   - `id`: `printf '%s' "<fact text>" | sha256sum | cut -c1-12` at creation. Keep it when the note is updated.
   - `observed`: today's date from `date +%F`.
   - The file is `.memory/<id>.md`, and `.memory/INDEX.md` gets one line: `<id> · <subject> · <first line>`.
5. Write each note with this frontmatter and body:

```yaml
---
id: <content-hash-or-counter>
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
   - For each `depends_on` path@sha, run `git log <sha>..HEAD -- <path>`.
   - If changes exist, report the note as "possibly outdated".
   - Re-verify any stale note before using it.
9. Revoke, never delete.
   - Set `status: revoked` with date and reason.
   - Keep the note as a lesson.
10. On write, do not judge contradiction globally.
    - Check only notes with the same subject.

## With ai-memory
Steps 3 to 10 still apply; `aimem.py` does their mechanical parts. Never write `.memory/` or `INDEX.md` here.
- Add: `aimem.py add --fact <text> --subject <s> --trust <t> --source <s> --depends <path>@<sha>`. Refused as
  "already exists": the same fact is stored; update that note instead.
- Update: `aimem.py update <id>` with the changed fields. Refused as "changed": run `get` again, then redo it.
- Read: L0 `aimem.py index` (report `capped` as cut by budget), L1 `get <id>` or `search <text>`.
  A note with `status: revoked` is a lesson, never a current fact.
- Staleness: `aimem.py check <id>`. It runs the git log of step 8 and flags the note `stale` in ai-memory.
- Revoke: `aimem.py revoke <id> --reason <why>`.

## Stop when
- The requested memory operation is complete and any stale notes used are flagged.

## Pitfalls
- Do not create a second note for the same subject and claim.
- Do not delete a note that should be revoked.
