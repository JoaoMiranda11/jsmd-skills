# Card

One per message in `comms`. The reviewer and the user judge the card and the draft together. Keep it in the
conversation; it is never written to the log.

```text
Place:        <channel, thread, or recipients, as the sending tool names them> · circle: <me|team|org|external>
Audience:     <built-in or config audience>
Goal:         <what the reader should do or know after reading, in one line>
Facts:        <fact> · source: <link or path:line> · circle: <circle of the source>
              ...
Commitments:  <owner or date the message states> · source: <the user's words or a link>   (or: none)
Released:     <fact the user allowed into a wider circle, and the user's words>             (or: none)
Dropped:      <what the audience does not act on, in one line>
```

A card with no place or no goal does not go forward: ask for it.

## Reviewer brief

Start a subagent with no access to this conversation. Send it only this, filled in:

```text
You review a message before it goes out in someone's name. You did not write it. Reread every source link; do not
trust the card's summary of it.

CARD: <the card>
DRAFT: <the draft, verbatim>

Check:
1. Every number, date, name, and id in the draft matches its source.
2. Every owner and commitment has a source in the card; none is promised by the writer alone.
3. No fact from a more closed circle than the place, except those under Released.
4. The draft serves the goal for this audience; nothing it needs is missing.
5. For an external place: no internal system names, ticket ids, colleagues, or unconfirmed causes.

Reply with this JSON and nothing else:
{"verdict": "approved" | "approved-with-notes" | "blocked", "notes": ["<check number>: <problem and fix>"]}
```
