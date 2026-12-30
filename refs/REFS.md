# References

Projects studied while writing `skills/jsmd`. Nothing here is vendored: `refs/fetch.sh` clones them, at the commits
in `repos.tsv`, into the gitignored `refs/src/`. Each note in `notes/` says what was taken and what was avoided.

Licences were read from each clone's licence files, headers and manifests at that commit. That was not a full
audit of transitive dependencies. "Idea only" means no code or text from that project is used here.

| Reference | Licence | Fed | Note |
|---|---|---|---|
| mattpocock/skills | MIT | grill, wayfind, spec, tickets, go-on (fan-out merged into the run branch), review, pr, retro, handoff, triage, teach, explain, write, lead (dispatch with pointers, from `chief-of-staff`) | [note](notes/mattpocock-skills.md) |
| llama-agents | MIT | shared rule 5, implement, investigate | [note](notes/llama-agents.md) |
| langgraph | MIT | shared rule 5 (three resume ideas left with `implement graph`; see the note) | [note](notes/langgraph.md) |
| ai-memory | MIT | memory, `aimem.py` (optional backend over its MCP tools) | [note](notes/ai-memory.md) |
| rtk | Apache-2.0; `engine/`, `proxy/` BUSL-1.1 (idea only) | quiet, `quiet_run.py` | [note](notes/rtk.md) |
| langextract | Apache-2.0 | cite, `find_quote.py` | [note](notes/langextract.md) |
| paper-qa | Apache-2.0; one package AGPL | cite | [note](notes/paper-qa.md) |
| agent-orchestrator | Apache-2.0 | review, handoff | [note](notes/agent-orchestrator.md) |
| n8n | Sustainable Use 1.0 (idea only) | shared rule 5, review | [note](notes/n8n.md) |
| graphiti | Apache-2.0 | memory | [note](notes/graphiti.md) |
| mem0 | Apache-2.0 | memory | [note](notes/mem0.md) |
| cognee | Apache-2.0 | memory | [note](notes/cognee.md) |
| i-have-adhd | MIT | focus | [note](notes/i-have-adhd.md) |
| ponytail | MIT | lean | [note](notes/ponytail.md) |
| beads | MIT | tickets, implement, handoff, memory, routine (finish in-progress first) | [note](notes/beads.md) |
| ralph | MIT | tickets, implement, shared rule 4 | [note](notes/ralph.md) |
| logseq | AGPL-3.0 (idea only) | memory | [note](notes/logseq.md) |
| open-notebook | MIT | cite | [note](notes/open-notebook.md) |
| notebooklm-lite | Apache-2.0 | cite, `find_quote.py` | [note](notes/notebooklm-lite.md) |
| voltagent | MIT | router (load modes on demand) | [note](notes/voltagent.md) |
| langflow | MIT | shared rule 4 | [note](notes/langflow.md) |
| kotaemon | Apache-2.0 | cite | [note](notes/kotaemon.md) |
| openskills | Apache-2.0 | router (resolve files from the skill root) | [note](notes/openskills.md) |
| pm-skills | MIT | spec, tickets | [note](notes/pm-skills.md) |
| anytype-ts | Any Source Available 1.0 (idea only) | memory | [note](notes/anytype-ts.md) |
| semantic-router | MIT | router (ask instead of guessing) | [note](notes/semantic-router.md) |
| superpowers | MIT | write, investigate | [note](notes/superpowers.md) |
| anthropics/skills (`skills/skill-creator` only) | Apache-2.0 for that folder; no root licence | write, `evals/` | [note](notes/anthropic-skills.md) |
| agentskills | Apache-2.0 | `evals/` (routing near-misses) | [note](notes/agentskills.md) |
| spec-kit | MIT | tickets (coverage) | [note](notes/spec-kit.md) |
| OpenSpec | MIT | spec (MUST statements) | [note](notes/OpenSpec.md) |
| compound-engineering-plugin | MIT | review (repo review-criteria files), brainstorm (mechanisms counted, thin axes refilled, radical names its premise, context handed on) | [note](notes/compound-engineering-plugin.md), [survey](research/brainstorm-skills.md) |
| showboat | Apache-2.0 | pr, handoff (replayable evidence) | [note](notes/showboat.md) |
| aider | Apache-2.0 | guide (module map by references) | [note](notes/aider.md) |
| madr | MIT OR CC0-1.0 | ADR template (Confirmation field) | no note: one field |
| knowledge-work-plugins (`productivity` only) | Apache-2.0 | routine (waiting since, stale triage) | [note](notes/knowledge-work-plugins.md) |
| super-productivity | MIT | routine (tracker keeps status; the personal list only orders) | no note: one idea |
| git-standup | MIT | routine `end` (commits of the day across repos) | no note: one idea |
| Backlog.md | MIT | backlog (drafts kept apart from tasks agents take) | no note: one idea |
| tasks.md | MIT | backlog (done items deleted; a task blocked on the user's approval) | no note: one idea |
| cli-agent-orchestrator | Apache-2.0 | lead (dispatch, then end the turn; a "done" needs the deliverable) | [survey](research/manager-orchestrators.md) |
| gastown | MIT | lead (the lead reads no code; nudges, then escalate) | [survey](research/manager-orchestrators.md) |
| multi-agent-shogun | MIT | lead (the user's asks kept in one place) | [survey](research/manager-orchestrators.md) |
| autogen (Magentic-One) | MIT (code) | lead (a repeated blocker escalates) | [survey](research/manager-orchestrators.md) |
| Tmux-Orchestrator | no licence file (idea only) | lead (one-line status shape) | [survey](research/manager-orchestrators.md) |
| symphony | Apache-2.0 | go-on (state rebuilt from disk; claim before launch; stall time) | [survey](research/go-on-loops.md) |
| ralph-claude-code | MIT | go-on (breaker; a dirty tree is not progress; no self-declared done) | [survey](research/go-on-loops.md) |
| adhd (UditAkhourii) | MIT | brainstorm (all ideas before any judgement; a radical option drops a premise) | [survey](research/brainstorm-skills.md) |
| Claude-Code-Workflow | MIT | brainstorm (a second pass on one axis) | [survey](research/brainstorm-skills.md) |
| General Morphological Analysis (Ritchey) | paper; licence not read (idea only) | brainstorm (bundles of compatible values across independent axes) | [survey](research/brainstorm-skills.md) |
| pstack | MIT | grill (most uncertain slice first as a spike; harness and a run of the current checks before the work), review (proof by rerun in the panel; the safety line at levels 4–5), investigate (premise check, repeatable repro, legitimate state), retro (a check seen failing; rule enforcers; the round summary), compact, memory (canonical summary: closed status set, tried-and-failed line, lesson filter), roles prompts plan_reviewer and reviewer, go-on brief, go-on report and orchestrate go (outside audit of a run's trail), number-check template (from pr, watch, review Cost), go-on (move to a costlier model only on the user's ask or after two failed runs), implement (the same rule), roles plan stage (competing plans judged on a rubric fixed before planning, from skills/arena) | [note](notes/pstack.md) |
| ecc | MIT | review (`merge` only after a review that ran whole; naming what runs before running someone else's code, from what it lacks) | [note](notes/ecc.md) |
| gstack | MIT | review (a loosened test or check with no stated reason is a finding), roles prompt reviewer | [note](notes/gstack.md) |
| akita-my-skills | no licence file (idea only) | nothing yet (candidates for review in the note) | [note](notes/akita-my-skills.md) |
| ship-it | MIT | nothing yet (candidates for review in the note) | [note](notes/ship-it.md) |
| llm-council | no licence file (idea only) | nothing yet (candidates for review in the note) | [note](notes/llm-council.md) |
| Boris Cherny's thread on how he uses Claude Code (2026-12-23), read second-hand: a post with images and an article | social post (idea only) | implement (run the change and try to break it), review (product, design, and threat-model docs) | no note: two ideas |
| OWASP API Security Top 10 (2023), PCI DSS v4.0 | standards, cited by id only | review (tags in the security-review checklist) | none |

The `guide`, `investigate` and `review` modes also draw on two long onboarding guides for production systems
from the author's work. They are private, so only general lessons were kept, with no system-specific detail.
The security-review checklist generalises lessons from security reviews and incidents in the same work, in the
same way.
Shared rules 4, 7, 8 and 13 and the `review`, `grill`, `comms`, `tickets`, `write` and `spec` changes of
December 2026 come from a review of a private team's skill catalog, kept the same way: lessons only, no text.
