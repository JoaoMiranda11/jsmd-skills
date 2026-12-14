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

Start a fresh, read-only reviewer, never the lead. It gets the criterion, the file's `line`, and the `<base>..<sha>`
diff with the diff of its tests; outside git (`no-git`), the artifact paths and the receipt instead of a diff.
`no-command` means the check did not run after the revert.

It inspects what the revert does not show, confirms that any failure after the revert came from the criterion's own
test and not from a missing command or script, and replies `VERDICT pass|fail <reason>`.
Record it: `verdict <run> <attempt> --pass|--fail --by <reviewer> --note <reason>`.
