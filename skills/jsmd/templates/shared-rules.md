# Shared rules: the long parts

## Another ref

How shared rule 3 reads production or a remote branch.

- A repo is under `deployed` when the `Deployed:` line of `config.py modes` names it; for a repo other than this
  directory's, check `config.py get deployed.repos`. Read such a repo through `scripts/deployed.py`: run
  `ref <repo> --fetch` once and pass its sha as `--sha` to every `show`, `grep`, and `log`.
- Otherwise fetch first when the ref is a remote one (`origin/<branch>`), then resolve it once
  (`git rev-parse <ref>`) and read `git show <sha>:<path>`.
- When a fetch fails, read the ref as it is and say it may be stale.
- A claim read at an older sha is stale: before repeating it, run `git diff --stat <old sha>..<sha> -- <its files>`
  and re-read every file that changed.

## Write path

How shared rule 4 proves a write when the run applied nothing: when a small probe change is cheap and safe, put it in
the plan and, after the yes, apply it and check its effect at the target.

## Standing yes

The limits of shared rule 7 on a conduct rule the user set (`conduct.rules`).

One that names a write to a tracker covers showing the plan and waiting: do that write under the conditions
it states, without asking, and say after that you did. It never covers a push, a merge, a delete, or a publish.
One that names a message to send replaces only step 9's ask in `comms`: the text still goes through steps 3 to
8 and the send guard, and the rule never covers a message for an external place or a verdict with notes. A mode's
prohibition, confirmation, or worker boundary still wins over either standing yes, for a tracker write and for a
message: `todo` never changes a tracker, `go-on` and `lead` still confirm tracker, chat, and mail, and a worker's
boundary still holds. A mode that cites rule 7 for its tracker write follows it, so the standing yes applies
there.

## Live systems

How shared rule 13 changes something outside git.

- Before the first change, save the current state of every target to a file created under `umask 077`, with
  secret values masked.
- A dry run writes the plan, targets and changes, to a file; the real run applies that file.
- Before each target, compare its state with the plan, and skip a target that already matches.
- The yes to the plan covers the rest; ask again, naming the exact target, only before an irreversible step or
  an overwrite of a value that differs.
- Restore whatever you loosened to get through, such as a protection, a flag, or a rule, even when a later step
  fails.
- In a batch, apply and check one target before the rest; end with one line per target.
- A target selector that matches more than one candidate stops and lists them; never take the first.
