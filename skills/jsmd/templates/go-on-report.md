# go-on: run report

Used by `modes/go-on.md` Loop step 4 and `stop`. Send it as one message, in this order:

1. Per item: state, sha, receipt path, branch, send-backs, and notes.
2. Failed and held items, each with its reason.
3. Open asks, and the notes on no item.
4. Run branches, with PR links when `allow` has them.
5. The final check. With a `baseline.log`, only failing names it lacks are failures.
6. Busy and budget minutes, and `reached_user`.
