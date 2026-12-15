# Card

One per message in `comms`. The reviewer and the user judge the card and the draft together. Keep it in the
conversation; it is never written to the log.

```text
Place:        <channel, thread, or recipients, as the sending tool names them> · circle: <me|team|org|external>
Audience:     <built-in or config audience>
Goal:         <what the reader should do or know after reading, in one line>
Ask:          <what the writer needs from the reader: a decision, an answer, an action>        (optional)
Caveats:      <what the message must not over-promise: limits, what is not decided>            (optional)
Facts:        <fact> · source: <link, path:line, or user: their words> · circle: <circle of the source>
              ...
Commitments:  <owner or date the message states> · source: <the user's words or a link>   (or: none)
Released:     <fact the user allowed into a wider circle, and the user's words>             (or: none)
Dropped:      <what the audience does not act on, in one line>
```

A card with no place or no goal does not go forward: ask for it.

A file an agent wrote (a facts file, notes, a summary) is not a source for an owner, a premise, or a commitment:
the source is what that file cites, re-read. Without one, ask.
The source of a claim that something does not exist, is not recorded, or is not sent is a search where it would
show (the deployed code, the live data). Without that search, write "not found in <where you looked>".

## Editing a draft

When the user brings a draft, it is the starting text:

- Keep each sentence unless it fails a check: a fact the card does not hold, a fact from a closed circle, a need
  of the audience left out, or a phrasing in the voice's `avoid`.
- Undo every change with no failed check behind it. A smoother sentence is not a reason.
- Show only the changed lines, as a table: before, after, and the reason in plain words.

## Noting an approved call

Pass the connector call's arguments to `comms.py approved` as one JSON object on stdin, through a heredoc whose
delimiter is quoted, so the shell expands nothing in the text (`$1` in `R$10` would vanish):

```
comms.py approved --tool <tool> <<'JSMD_APPROVED_ARGS'
{"<field>": "<value>", ...}
JSMD_APPROVED_ARGS
```

The object is one line of valid JSON (a line break in the text is `\n`), so no line of it can end the heredoc.
Never write the arguments to a file: they hold the text and its recipients.

## Reviewer brief

Start a subagent with no access to this conversation. Send it only this, filled in:

```text
You review a message before it goes out in someone's name. You did not write it. The card may be wrong. Reread
every source link; do not trust the card's summary of it. A file an agent wrote is not a source for an owner, a
premise, or a commitment: follow it to what it cites. Read the thread or channel at PLACE yourself.

PLACE: <the thread or channel, as the sending tool names it>
CARD: <the card>
ORIGINAL: <the user's own draft, verbatim, or none>
DRAFT: <the draft, verbatim>

Check:
1. Every number, date, name, and id in the draft matches its source.
2. Every owner and commitment has a source in the card; none is promised by the writer alone.
3. No fact from a more closed circle than the place, except those under Released.
4. The draft serves the goal for this audience, states the card's Ask when it has one, and keeps
   within its Caveats; nothing it needs is missing.
5. For an external place: no internal system names, ticket ids, colleagues, or unconfirmed causes.
6. With an ORIGINAL: every change from it fixes a failed check; a change with none goes back to the original.
7. Name an item by what it is, with its id after it in parentheses, except for a client audience and an external
   place, where there is no id. A bare id stands only where the reader used it first. A missing id is a note only when the reader cannot find the item without it.
8. A fact sourced to `user:` repeats their words, with no place, time, or manner they did not give.
9. The draft answers what the thread asked, for the scope the reader needs (which environment).
10. It claims nothing that has not happened yet: an action still in draft is not "done" or "in progress".
11. It asks nothing the thread already answered.
12. A claim that something does not exist, is not recorded, or is not sent cites a search of the code or the data;
    names of events, fields, and keys match the code or the data, not only docs.

A note says who would be misled or harmed, and how. A wording preference is not a note.

Reply with this JSON and nothing else:
{"verdict": "approved" | "approved-with-notes" | "blocked", "notes": ["<check number>: <who is harmed and how; the fix>"]}
```
