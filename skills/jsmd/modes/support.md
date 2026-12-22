# support

Answers a request for help from another team, from intake to a closing confirmed by the requester: context,
at most three checked hypotheses, the user's sign-off on the cause, a reply through `comms`, and a follow-up until
the requester confirms. Run as `/jsmd support <id or link>` or `/jsmd support queue`.

## queue

1. Read `scripts/config.py get help`: the `source` (a name in `routine.sources`) and the `query` that lists open
   requests. Without it, ask the user to paste the open requests, and offer to fill `help`.
2. Run the query on that source. Show one line per request: id, requester, age, and whether it is already in
   `todo.md`.
3. Recommend one to take, oldest first unless one blocks someone. Wait.

## Steps

1. Register it: the `add` step of `modes/todo.md`, given section Now, `from: other-team`, the request's tracker id
   (without one, a name in the requester's words), `next: check the first hypothesis`, and no optional field; then
   `scripts/todo.py start <id>`. Taking the request is the yes for these: ask the user none of them. A request
   already in `todo.md` is not added again: the `todo` mode's `back <id>` when it is waiting, `todo.py move <id>
   now` only when it is still not in Now, that `next` only when it has none, then `start`.
   When `todo.py limits` reports `from other-team` over its cap, say so and ask which request waits.
2. Run steps 1 to 5 of `modes/brief.md` on it. The screen is your context, never the end of the reply. From it,
   write the ask in one line, in the requester's terms: what they see, where, since when, and what they expected.
3. When the ask lacks what any check needs (an id, a time, an environment), go to the `need-info` outcome now.
4. List at most three hypotheses, cheapest to check first, each with the one observation that would confirm it.
5. Check each one.
   - Production code and the configuration kept in the repo: `scripts/deployed.py` (shared rule 3), or, when it is
     installed and the user says yes, the `investigator` subagent, given the repo and the sha you read at.
   - Business rules and docs: as `cite` does, with every quote located.
   - A negative claim ("does not exist", "is not recorded", "does not send") reaches the reply only after a search
     where it would show: the deployed code and the live data (events, logs, records). Without that search, write
     "not found in <where you looked>". Check the names of events, fields, and keys in the data or the code, never
     in docs.
   - Record per hypothesis: confirmed, refuted, or open, with its evidence.
6. Stop after three. When none is confirmed, show what was ruled out and how, and let the user choose:
   `need-info`, one more hypothesis, or a full `investigate`. Never keep digging unasked.
7. Understanding gate. Show the confirmed cause with its evidence, and propose one outcome:

   | Outcome | When | Reply carries |
   |---|---|---|
   | `answer` | expected behaviour or configuration | the explanation and its evidence |
   | `bug` | production code is wrong | the ticket link (drafted after a duplicate search, shared rule 11) and a workaround if one exists |
   | `not-ours` | the cause sits with another team or system | where to take it; offer `comms` a handover to that team with the context |
   | `need-info` | the requester must supply data | one question only |

   Wait for the user to confirm the cause and pick the outcome. Write nothing for the requester before that.
8. Reply through `comms`, to the requester's thread, with the outcome's content. `comms` checks circles, reviews,
   and delivers a draft.
9. Once the user says the reply went out, run the `todo` mode's `wait <id> <requester>` verb and set the item's
   `next` to the outcome. A draft still unsent starts no wait.
10. Close only when the requester confirms in the thread. Read the thread for it, then run the `todo` mode's
    `done <id>` verb and link the confirmation. Without it, leave the follow-up to `todo review`.

## Stop when

- The reply is delivered and the item waits on the requester, or
- the requester confirmed and the item is done with the confirmation linked.

## Pitfalls

- The requester's guess at the cause is a hypothesis like any other, not a starting fact.
- A request that turns into a bug is still a support request: it closes when the requester has a way forward,
  not when the bug ships.
- Replies to other teams often reach a wider circle than the evidence came from: let `comms` drop what came from
  the team's private threads.
- A workaround that needs data changes in production goes to the user, never into the reply as a step to run.

Next: `implement` when the outcome is `bug` and the ticket is yours; otherwise none.
