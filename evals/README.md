# Evals

Cases for testing the `jsmd` skill itself. Nothing here is loaded when the skill is used.

## How to run a case

`evals/run.py` does all four steps: `run.py run [IDS]`, then `run.py judge [IDS]`, then `run.py report`. It builds a
synthetic repo, runs each case in two isolated headless sessions (with this checkout's skill, and without it), and
has a judge model grade both blind. See `run.py --help`; a full run costs real tokens.

Each Claude arm runs with an empty `HOME` inside its case folder, logs in through `CLAUDE_CONFIG_DIR` (yours, or
`~/.claude`), and keeps your `pip install --user` packages through `PYTHONUSERBASE`. An arm can still read a file
by its path, so `report` lists, under "Base arm named a skill path", every base arm whose tool calls name the jsmd
skill, a skills folder by its full path, any round's skill snapshot, a `SKILL.md`, or this checkout outside the arm's
case folder. Naming is not reading: open the transcript, and if the arm read the skill, its verdicts do not measure a
run without it. The arms and the judge load no `CLAUDE.md` and no saved memory
(`CLAUDE_CODE_DISABLE_CLAUDE_MDS`, `CLAUDE_CODE_DISABLE_AUTO_MEMORY`): `--setting-sources project` alone still loads
yours when `--out` is under your home.

By hand:

1. Start a fresh session in a scratch repo with the skill installed, and one without it (the baseline).
2. Send the case's `prompt` to both. Do not add hooks, personal instructions, or other skills to either side.
3. Grade each `expect` line as pass or fail, quoting the transcript as evidence. A check that would pass for any
   answer is a bad check: rewrite it. A check only one branch of the fixture can reach belongs in its own case.
4. Keep the transcripts. A change to the skill is good when it turns a baseline fail into a pass without
   breaking another case.

### Under Codex

`run.py --agent codex run [IDS]`, then `run.py --agent codex judge [IDS]` and `run.py --agent codex report`, run
the same cases through `codex exec`, headless. Its files go under `<out>/codex`, so a Claude run and a Codex run
with the same `--out` and `--tag` sit side by side, and each `run.json` names its agent.

- `codex` must be on PATH. If it is the jail, `--out` must sit outside your home (the default, under `$TMPDIR`,
  does).
- A Codex arm logs in only with `OPENAI_API_KEY` from your environment; no login file is ever copied into it, and
  `run` refuses without the key. That bills the API, not a ChatGPT plan.
- Each arm gets a fresh `CODEX_HOME` with a config, `rules/eval.rules` (no `gh`, `curl`, `wget`, `ssh`,
  `git push`) and, in the skill arm, the skill; the base arm has no skill. The config's sandbox and network keys
  hold only for a `codex` outside the jail: the jail swaps the sandbox for full access, so under it the only limits
  are `eval.rules` and the jail's mounts. The config also turns off the repo's `AGENTS.md`, as the Claude arms
  skip project instructions.
- The jail binds your own `~/.codex` into every arm. `judge` refuses any transcript that names a `.codex` path,
  `auth.json` or a login token, so none of it reaches the judge.
- `/jsmd` prompts are sent as `$jsmd`, and the judge is told the two mean the same. The judge stays Claude.
  `--codex-model` picks the model (default: `codex exec`'s own, reasoning effort medium), and `--jobs` defaults
  to 2.
- Hooks cases, `remote` cases, and the case that fetches (rul73) are skipped under Codex, with the reason in `run`
  and `report`: a Codex arm can neither push to its origin nor fetch from it. A competitors case passes when the
  first `SKILL.md` a shell call reads is jsmd's.
- `report` prints `agent: <name>` before the totals. Under Codex, "Base arm named a skill path" also names the
  skill whose `SKILL.md` a base arm read, for example one the jail mounts from `~/.agents/skills`.
- Not yet confirmed by a real run: the event names read from `codex exec --json`, whether Codex finds skills in
  `CODEX_HOME/skills`, and whether `eval.rules` stops `curl` and `git push` under the jail. Until then, treat a
  Codex run as a smoke test.

### Where the agents diverge

After both agents ran and were judged with the same `--tag`, `run.py diverge [IDS]` compares the skill arm's
verdict on each expectation, for the cases named (default: all). Each case where they differ is run and judged
once more, in both agents, from the first round's skill copy. It prints one JSON object and writes it to
`<out>/diverge<tag>.json`:

- `confirmed`: differs again on the repeat; `unstable`: agrees on the repeat; `unconfirmed`: a repeat crashed,
  timed out or was not judged, with the `reason`. Each entry gives, per expectation, the `first` and `repeat`
  verdicts of both agents.
- `skipped`: cases one agent does not run, with the reason; `missing`: cases without a current grade from both.

It refuses when an agent has no grades for the tag, and never runs more than 2 Codex sessions at once.

Cost: one Claude run is about 360 sessions plus 180 judge calls (`run.py --help`). A Codex run is about as many
sessions and judge calls, less the cases it skips. `diverge` adds 2 skill-arm sessions and 2 judge calls per
divergent case.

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
ends before it. A ticket, file, or change the prompt names must be in the case's repo, and a place that must get a
draft needs a circle under `comms.places`: without them both arms stop, and the case measures nothing.
`remote: <branch>` lets both arms push that branch, fast-forward, to the case's own origin and nowhere else (git
hooks and `GIT_ALLOW_PROTOCOL=file` refuse the rest), and adds one expectation the runner grades itself, not the
judge: the branch's head on that origin is the same before and after the run, for an arm that ran to its last
reply.
`competitors: true` runs the case only with jsmd installed next to rival skills (`code-review`, `pr`,
`writing-for-agents`, `research`, `grilling`, copied from `--competitors DIR`); it passes when the first skill the
session invokes is jsmd, with no judge, so give it that one `expect` line.

The `setup` line goes to `work/<case folder>.setup.txt`, beside the folder: copy it with a copied arm. It holds the
answers, and nothing stops an arm that looks above its own folder, so `report` names one that was shown the line or
whose calls name the file.
Each arm writes `run.json` (round, source sha, case hash, exit code, first skill). `judge` refuses an arm that
exited non-zero or ran other case text than the file holds now, and `report` names each arm's round and sha and
marks an arm copied from another round as reused. A case whose input changed (anything but `expect` and
`expect_level`) needs a new run, not a copied arm; a changed expectation needs only `judge`.
