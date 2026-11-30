# i-have-adhd
https://github.com/ayghri/i-have-adhd @ f3e783b · Licence: MIT; skill frontmatter also MIT.
ADHD-friendly response style and evaluation rubric for measuring persistence and focus in agent behavior.

## Taken
- Show action and state in the same reading point: state the current step and what is already verifiable, use the agent checklist when available, and limit visible volume per group without cutting analysis. `skills/i-have-adhd/SKILL.md:73-80,89-107` → `focus`
- Test persistence through a whole conversation: apply the instruction once and run both conditions through the same turns, including topic switches and stop order, then judge complete conversations blind. `evals/scenarios/persistence-topic-switch-stop/story.md:1-11,36-53` → `review`
- If the claim includes behavior after deactivation or compaction, add turns that observe that state; the current scenario ends at stop confirmation. `evals/README.md:81-93` → `review`
- Matter-of-fact errors, a five-item cap per visible group, and replies that start with the content and end when it ends (no recap or closer). `skills/i-have-adhd/SKILL.md:96-115` → `focus` steps 2, 4, 7

## Avoided
- Do not evaluate with operator hooks and personal profiles active; the project explains how always-on behavior contaminates the baseline, and the model should also be fixed. `evals/README.md:33-37`
