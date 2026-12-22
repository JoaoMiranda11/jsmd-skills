# minutes

Produces a meeting's decisions, actions, open questions, and things that only sounded decided, each tied to a
timestamp and a verbatim quote from the full transcript. Run as `/jsmd minutes <transcript: path, link, or paste>`.

## Steps

1. Get the full transcript.
   - A file, a document through a connector, or text the user pastes.
   - An auto-generated summary is an index, never a source. If only a summary exists, say so and ask for the
     transcript; with none, stop.
   - Save a fetched or pasted transcript to a file in the system temp dir, so quotes can be located. Delete it at
     the end, and never write it into a repo.
2. Record the meeting: title, date, and the transcript's link or path. Refer to it below as `doc`.
3. Read the whole transcript before extracting. Later turns often reverse or narrow earlier ones.
4. Extract into four lists:

   | List | Each item |
   |---|---|
   | Decisions | what was decided · `doc@HH:MM:SS` · quote |
   | Actions | what · owner · due · `doc@HH:MM:SS` · quote |
   | Open | the question · who raised it · `doc@HH:MM:SS` · quote |
   | Not decided | what sounded like a decision but was left open ("let's see", "probably") · `doc@HH:MM:SS` · quote |

   - The timestamp is the transcript's marker for the turn that holds the quote. Without markers, use the line
     number from `find_quote.py` instead.
   - A decision needs agreement in the transcript, not one person's proposal. A proposal nobody took up goes
     under Not decided.
   - Owner: only someone who took the action in their own words, or was named and accepted. Otherwise
     `(to confirm: owner)`. A due date only when one was said (shared rule 10).
   - When a later turn reverses an earlier one, keep the later one and note "reverses `doc@<earlier time>`".
5. Locate every quote with `scripts/find_quote.py "<quote>" <transcript file>`. A quote it cannot find is dropped
   or replaced with one it finds. Keep quotes short: the words that carry the decision or the commitment.
6. Show the four lists. Under them, list what the transcript could not settle (inaudible parts, speakers not
   identified) and the checks you skipped; with `focus` on, the checks go above the lists.
7. Propose, one line each, and do nothing without the user's yes:
   - Action owned by the user: the `add` step of `modes/todo.md` with `from: team` and the `doc@time` in `next`.
   - Action owned by someone else that the user follows: that `add`, then the `todo` mode's `wait <item> <owner>` verb.
   - Action that needs a tracker ticket: a draft ticket, after searching for a duplicate (shared rule 11).
   - A follow-up message to the attendees: hand the lists to `comms`.
8. Keep the minutes in the conversation. Write them to today's `routine` day file, or where the project says,
   only when the user asks.

## Stop when

Every item has a timestamp and a located quote, or is marked `(to confirm)`, and the user has answered each
proposal.

## Pitfalls

- Speaker labels in transcripts are often wrong or merged. When an owner rests on a label alone, mark it
  `(to confirm: owner)`.
- "I'll look into it" is not a commitment to an outcome or a date. Record the action as "look into", not as the
  outcome.
- A transcript is personal data: mask names and details when quoting it outside the meeting's own circle
  (shared rule 8), and let `comms` check circles before anything leaves.

Next: usually `todo` for the user's actions, or `comms` for the follow-up.
