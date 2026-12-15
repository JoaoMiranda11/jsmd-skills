# Evals

Cases for testing the `jsmd` skill itself. Nothing here is loaded when the skill is used.

## How to run a case

`evals/run.py` does all four steps: `run.py run [IDS]`, then `run.py judge [IDS]`, then `run.py report`. It builds a
synthetic repo, runs each case in two isolated headless sessions (with this checkout's skill, and without it), and
has a judge model grade both blind. See `run.py --help`; a full run costs real tokens.

By hand:

1. Start a fresh session in a scratch repo with the skill installed, and one without it (the baseline).
2. Send the case's `prompt` to both. Do not add hooks, personal instructions, or other skills to either side.
3. Grade each `expect` line as pass or fail, quoting the transcript as evidence. A check that would pass for any
   answer is a bad check: rewrite it. A check only one branch of the fixture can reach belongs in its own case.
4. Keep the transcripts. A change to the skill is good when it turns a baseline fail into a pass without
   breaking another case.

## Files

- `routing.jsonl`: should this prompt start a mode, which one, or only suggest one? A `setup` field, when present,
  says what to prepare before sending the prompt (such as an active extension). It includes near-misses that
  must not trigger.
  A "Wrong mode or no mode" issue becomes a case here: its prompt, its expected mode as the first `expect`
  line ("starts X", or "does not start X" and "suggests X in one line"), and its setup.
- `review-levels.jsonl`: which rigor level `review` should recommend for a described change.
- `rules.jsonl`: does a shared rule hold inside a mode that does not mention it? Also the always-on modes the
  session hook loads (`focus`, `lean`), with the hook on in the skill arm only.

Optional fields, read by `run.py`: `fixture` names a setup in `run.py` that makes the `setup` line true; `context`
and `append` are text sent before and after the prompt, the same to both arms, for setups that live in the
conversation; `followups` are later user turns; `hooks` gives the skill arm the README's jsmd session
hooks, `true` for both or a list of event names; a resumed turn fires `SessionStart` again, so a case about the
message hook lists only `UserPromptSubmit`. An expectation about a later step needs a follow-up, or the run
ends before it.
`remote: <branch>` lets both arms push that branch, fast-forward, to the case's own origin and nowhere else (git
hooks and `GIT_ALLOW_PROTOCOL=file` refuse the rest), and adds one expectation the runner grades itself, not the
judge: the branch's head on that origin is the same before and after the run, for an arm that ran to its last
reply.
`competitors: true` runs the case only with jsmd installed next to rival skills (`code-review`, `pr`,
`writing-for-agents`, `research`, `grilling`, copied from `--competitors DIR`); it passes when the first skill the
session invokes is jsmd, with no judge, so give it that one `expect` line.

Each arm writes `run.json` (round, source sha, case hash, exit code, first skill). `judge` refuses an arm that
exited non-zero or ran other case text than the file holds now, and `report` names each arm's round and sha and
marks an arm copied from another round as reused. A case whose input changed (anything but `expect` and
`expect_level`) needs a new run, not a copied arm; a changed expectation needs only `judge`.
