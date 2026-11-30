# showboat
https://github.com/simonw/showboat @ d531261 · Licence: Apache-2.0

Showboat builds markdown demo documents that pair commands with captured output and re-executes them to prove the output still matches.

## Taken
- Record a command with its captured output in a single document so later verification re-runs the blocks and diffs actual output against the recorded output. `README.md, Help` → `implement`
- Keep the demo reconstructable with `extract`, which emits the sequence of showboat commands that recreate the document. `README.md, Help` → `guide`
- Remove a bad entry with `pop` instead of leaving a failed command and its output in the proof document. `README.md, Help` → `guide`

## Avoided
- Do not treat captured output as proof without re-execution; verification is the check that the recorded output still holds. `README.md, Verifying`
