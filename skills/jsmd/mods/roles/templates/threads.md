# The thread index

Used by `comms` for a message written in one thread, while the roles mod is on (`mods/roles/rules.md`).
`threads.py` is `scripts/threads.py` in this mod's folder. A channel post, or a place that is not one thread, does not
use it.

- `<place>` is the thread's permalink when the tool gives one, else its ids joined, channel first: `<channel
  id>/<thread id>`. Always that form, or the record is not found.
- In `comms` step 2, run `threads.py get <place>` before reading the thread. `full-read`: read it whole, as that
  step says, then `threads.py put <place> --read full`, with one JSON object on stdin: `{"link": "<url>",
  "last_reply": "<id or time of the newest message, as text>", "said": ["<a point the user already made or asked
  there, one line>"], "pending": [{"what": "<what is still owed>", "from": "<who owes it>"}]}`.
- `check-new-replies` stands for that step's whole read: read the replies after the record's `last_reply`, and
  after any new one `threads.py put <place> --read new` with its `last_reply`, what it adds to `said`, and
  `pending` restated. Run `get` again right before you write the text, whatever happened since step 2.
- The record only says what not to repeat and what is still owed. A fact, a date, an owner, or a commitment the
  card takes from the thread you read in its own message there, an old one included (it may have been edited),
  and you cite that message, never the record.
- Only what is in the thread goes in `said`: a draft's points enter at the next read, once the user's message is
  there. Never a message's words, a secret, an id, or a fact about a person. `pending` names who owes by the
  role they play in the thread ("the payments owner"), and by the handle the thread shows only when no role
  tells them apart.
- A refusal or an error from `threads.py`: say it in one line, read the thread whole, and go on without the
  index. Refused for more than 50 points: read whole and restate `said` as fewer, broader points.
- When `comms` runs through subagents, put the full paths of this file and of `threads.py` in the brief of the one
  that runs steps 1 to 7; it makes the `get` and `put` calls. The reviewer of step 8, when one runs, still reads
  the thread whole itself.
