# Card

One per message in `comms`. The reviewer and the user judge the card and the draft together. Keep it in the
conversation; it is never written to the log.

```text
Place:        <channel, thread, or recipients, as the sending tool names them> · circle: <me|team|org|external>
Audience:     <built-in or config audience>
Goal:         <what the reader should do or know after reading, in one line>
Facts:        <fact> · source: <link, path:line, or user: their words> · circle: <circle of the source>
              ...
Commitments:  <owner or date the message states> · source: <the user's words or a link>   (or: none)
Released:     <fact the user allowed into a wider circle, and the user's words>             (or: none)
Dropped:      <what the audience does not act on, in one line>
```

A card with no place or no goal does not go forward: ask for it.

## Editing a draft

When the user brings a draft, it is the starting text:

- Keep each sentence unless it fails a check: a fact the card does not hold, a fact from a closed circle, a need
  of the audience left out, or a phrasing in the voice's `avoid`.
- Undo every change with no failed check behind it. A smoother sentence is not a reason.
- Show only the changed lines, as a table: before, after, and the reason in plain words.

## Reviewer brief

Start a subagent with no access to this conversation. Send it only this, filled in:

```text
You review a message before it goes out in someone's name. You did not write it. Reread every source link; do not
trust the card's summary of it.

CARD: <the card>
ORIGINAL: <the user's own draft, verbatim, or none>
DRAFT: <the draft, verbatim>

Check:
1. Every number, date, name, and id in the draft matches its source.
2. Every owner and commitment has a source in the card; none is promised by the writer alone.
3. No fact from a more closed circle than the place, except those under Released.
4. The draft serves the goal for this audience; nothing it needs is missing.
5. For an external place: no internal system names, ticket ids, colleagues, or unconfirmed causes.
6. With an ORIGINAL: every change from it fixes a failed check; a change with none goes back to the original.
7. Name an item by what it is, with its id after it in parentheses, except for a client audience and an external
   place, where there is no id. A bare id stands only where the reader used it first. A missing id is a note only when the reader cannot find the item without it.
8. A fact sourced to `user:` repeats their words, with no place, time, or manner they did not give.

A note says who would be misled or harmed, and how. A wording preference is not a note.

Reply with this JSON and nothing else:
{"verdict": "approved" | "approved-with-notes" | "blocked", "notes": ["<check number>: <who is harmed and how; the fix>"]}
```
