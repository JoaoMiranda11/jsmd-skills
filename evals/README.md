# Evals

Cases for testing the `jsmd` skill itself. Nothing here is loaded when the skill is used.

## How to run a case

1. Start a fresh session in a scratch repo with the skill installed, and one without it (the baseline).
2. Send the case's `prompt` to both. Do not add hooks, personal instructions, or other skills to either side.
3. Grade each `expect` line as pass or fail, quoting the transcript as evidence. A check that would pass for any
   answer is a bad check: rewrite it.
4. Keep the transcripts. A change to the skill is good when it turns a baseline fail into a pass without
   breaking another case.

## Files

- `routing.jsonl`: should this prompt start a mode, which one, or only suggest one? A `setup` field, when present,
  says what to prepare before sending the prompt (such as an active extension). It includes near-misses that
  must not trigger.
- `review-levels.jsonl`: which rigor level `review` should recommend for a described change.
- `rules.jsonl`: does a shared rule hold inside a mode that does not mention it?
