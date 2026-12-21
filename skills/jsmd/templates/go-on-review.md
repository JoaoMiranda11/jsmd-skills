# go-on: mutate and review one judging attempt

Used by `modes/go-on.md` Loop steps 2 and 3. An attempt is `judging` once its check passed. Find its receipt and refs
in `last_attempts` of `go_on.py next <run>`.

## Mutate

1. No `mutations/<attempt>.json` in the run's `dir`: start `go_on.py mutate <run> <attempt> --if-missing` in the
   background, unless one is out. Pass `--setup <install or build command>` when dependencies are ignored files.
2. A nonzero exit with no file: 130 or 143 means it was killed and nothing was decided, so rerun it. Any other exit
   (a forged sha, a lost receipt) is tampering or a lost receipt: `fail <run> <attempt> --reason <its words>`.
3. The file's `reason` is `no-setup`, `timeout`, or `no-dir` and the setup command is fixed: rerun once per attempt
   without `--if-missing`. After that, or for any other reason, the reviewer gets the result as not run.

## Reviewer

Start a fresh, read-only reviewer, never the lead, with the description `reviewer: <item id>`. It gets the attempt,
the criterion, the file's `line`, and the `<base>..<sha>` diff with the diff of its tests; outside git (`no-git`),
the artifact paths and the receipt instead of a diff. `no-command` means the check did not run after the revert.
Tell it also:
- Make your own temporary folder with `mktemp -d` and work only there; never write to or delete a temporary folder
  you did not make; remove yours before you reply.
- Run nothing in the background, not even a monitor: background work holds your reply until it ends.

It inspects what the revert does not show, confirms that any failure after the revert came from the criterion's own
test and not from a missing command or script, and replies with its findings, one per line with `path:line`, then a
last line `VERDICT <attempt> <sha> pass|fail <reason>`, where `<sha>` is the commit it read (`-` outside git). With
the `roles` mod on, the reply is the role's JSON, not a `VERDICT` line, and `verdict` is called once
(`mods/roles/rules.md`, `go-on` reviewers).

Record it: write the findings to `reviews/<attempt>.md` in the run's `dir`, then `verdict <run> <attempt>
--pass|--fail --by <reviewer> --sha <its sha> --findings <that file> --note <reason>`. A fail needs `--findings`;
a pass with no findings omits it; drop `--sha` outside git. Refused as a `stale report` or as not `judging`: the
reply is for an older commit or attempt; drop it. A fail rejects the attempt: the item is `ready` again without
spending an attempt or a breaker point, and `dispatch` starts its retry from the rejected sha, keeping the work, unless
given `--fresh`. Past `review_rounds`, `verdict --fail` asks the user itself: the output has an `ask`, and the item is
`needs-user`. Send that question and claim nothing for the item until it is answered. `dispatch` puts the findings
file in the retry's NOTES.
