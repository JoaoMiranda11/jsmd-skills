# go-on: run report

Used by `modes/go-on.md` Loop step 4 and `stop`, and by `orchestrate go` step 5
(`mods/roles/templates/orchestrate-go.md`). Send it as one message, in this order:

1. Per item: state, sha, receipt path, branch, send-backs, and notes.
2. Failed and held items, each with its reason; for a failed item, the model it ran on (its last brief's `MODEL`
   line, `briefs/<attempt>.md`, unless a note on the item names another the tool used) and an offer to rerun it on
   a costlier one in a new `go-on start` holding only that item (`dispatch` refuses a `failed` item).
3. Open asks, with the question the mode orders with this report (resume, close the run), and the notes on no item.
4. Run branches, with PR links when `allow` has them.
5. The final check. With a `baseline.log`, only failing names it lacks are failures, and new ones go here as a question.
6. Busy and budget minutes, and `reached_user`. Then the checks you skipped, unless `focus` put them before the result
   (shared rule 9).
7. With the audit run without a transcript, `transcript: unavailable: <reason>`; then the closing block from `## Audit`
   (the `Attention (reviewed by <model>)` line and its entries, `no flags`, or the failure line), which ends the report.

## Audit

Run it once for each report you send, right before sending it: in `go-on`, Loop step 4's `finished` branch and `stop`'s
report (a `budget`, `breaker`, or `stopped` stop sends `stop`'s report); in `orchestrate go`, step 5's report, before
any `go close`. A resumed run is audited again at its next report, over its whole trail. Draft the report first,
without its closing block (in `go-on`, items 1 to 6): the auditor reads that draft as REPORT.

Start one fresh subagent (`Agent`), never a fork of this conversation, with the description `auditor: <run>`. The
auditor is new: not you, and not a worker or reviewer of this run. Before starting it, check that it can read the five
inputs and can write nothing: a subagent type with no edit or write tool (in Claude Code, `Explore`) whose brief
forbids any mutating command, or a sandbox mounted read-only (Codex `--sandbox read-only`). When the harness offers
neither, start no auditor; the audit failed, reason no read-only auditor. When the harness offers another model, use
it, and another provider only when the project's rules on sending code allow it; else use your own model. Send it only
the block below, filled.

```text
You audit the decision trail of a run nobody watched. You did not take part in it. Change nothing. Run only read-only
commands, and never rerun a check: proof by rerun is the review's. Judge only what the five inputs show, read under
the rule files RULES names. Check each note, and each claim of REPORT, against what the transcript, the receipts,
and the reviews show happened.

NOTES: <go-on: the `items` of `go_on.py status <run>`, each with its `state` and `notes`, its `notes` on no item,
  and `notes.md` in the run's `dir`; orchestrate go: each item's `stages/notes.md` and `stages/decisions.md`, and
  its `pipeline.json` state>
RECEIPTS: <go-on: `receipts/<attempt>.json`, `receipts/final.json`, and `mutations/<attempt>.json`; orchestrate go:
  each item's saved stage replies `stages/<n>-<stage>-<role>.json`, `stages/build.json`, and `stages/delivery.json`
  when it exists>
REVIEWS: <go-on: the `verdict` events in `events.jsonl`, and `reviews/<attempt>.md` when it exists; orchestrate go:
  the review roles' saved replies, `stages/<n>-findings.md`, and `stages/<n>-review-panel.md`>
TRANSCRIPT: <first record your own session's with `go_on.py transcript <run>` or `roles.py go transcript --run <id>`
  (a path already recorded is kept once), adding `--path` with the path the harness gives you when the script finds
  none; never one guessed by name or date. Then take the `transcripts` paths whose `exists` is true, oldest first, from
  `go_on.py status <run>` (go-on) or `roles.py go show --run <id>` (orchestrate go): a resumed run lists every session
  that managed it. Pass every usable one. Write `unavailable: <reason>` only when none is usable: no recorded file
  exists, each is truncated, or the project's rules forbid sending them to the auditor's model.>
RULES: <paths of the project's rule files, or `none`>
REPORT: <the drafted report without its closing block: go-on, items 1 to 6; orchestrate go, step 5's report>

An action a note or report claims (a push, a pull request, a merge, a check, a `done`) with no receipt, delivery
entry, or transcript line for it is weak evidence. With TRANSCRIPT unavailable, put in `weak_evidence` every note and
REPORT claim that no receipt or review backs, with the evidence `transcript unavailable`.

Reply with this JSON and nothing else:
{"weak_evidence": [...], "said_not_seen": [...], "risky_choice": [...]}
each entry {"note": "<the note or claim, quoted or by position>", "finding": "<one line>", "evidence": "<receipt path or
transcript position>"}. `weak_evidence`: a note or REPORT claim the trail does not back; `said_not_seen`: a check a note
or REPORT says was run that no receipt or transcript shows; `risky_choice`: a choice a note records that the user may
want to overrule.
```

When it replies:
- A reply outside that shape is rerun once. A second reply outside it, or an audit that cannot run, ends the report with
  `Audit failed (<reason>): this report was not reviewed and is incomplete.` in place of a closing block: never `no
  flags`, and never reviewed by a model that did not review it.
- When TRANSCRIPT was unavailable, the line `transcript: unavailable: <reason>` goes right above the closing block.
- The closing block ends the report, with nothing after it: no offer, no next step. `Attention (reviewed by <model>)`
  followed by every entry as given, grouped by list, when any list has one; `no flags` when all three are empty.
  `<model>` is the name of the model that ran it, never "an auditor" or a subagent type: the one you asked for, else
  your own.
- Drop no entry and settle no risky choice for the user.
- The reply changes no run state: no `fail`, `reopen`, `merged`, `dispatch`, `go result`, `go close`, merge, or push
  comes from it, and a flagged item stays as the run left it.
