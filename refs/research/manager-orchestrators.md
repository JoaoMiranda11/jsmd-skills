# Manager orchestrators: references for a lightweight "manager" mode

Research date 2026-11-30. Scope: ideas for a chat that dispatches work to other coding-agent sessions, messages
them, waits on them, unblocks or escalates, and keeps only status, blocker and next milestone per task.
Citations use `repo@commit path:lines`. Docs pages cite URL and section. Licences come from each clone's LICENSE
file at that commit.

## 1. Answer

The five most useful references are:

1. **Claude Code's own primitives**: cross-session `SendMessage`/`ListAgents` with `notify_when_idle`, the
   agent-view state fields, and the agent-teams idle notification. They give the manager a native way to
   message, wait and read status with no extra framework. They also define the trust rule the mode needs: a
   message from a peer session is never the user's consent.
2. **awslabs/cli-agent-orchestrator (CAO) supervisor protocol**: the smallest clear contract for async
   dispatch ("assign, then end the turn so replies can arrive") against blocking dispatch, plus deliverables
   returned as absolute paths.
3. **Gas Town's Mayor and Witness prompts**: the clearest rules on context hygiene ("file it, sling it", "the
   Solo Artist trap"), a nudge-count-then-escalate ladder, and severity-tiered escalation with stale
   re-escalation.
4. **Magentic-One's progress ledger**: a five-question check after every step (done? looping? progressing? who
   next? what instruction?) plus a stall counter that triggers a re-plan. It is the best model for "is this
   worker stuck?".
5. **Tmux-Orchestrator**: the minimal working design. One prompt file and two shell scripts give
   hub-and-spoke messaging, fixed STATUS/TASK templates, self-scheduled check-ins that leave a note for the next
   check, and a cap of three exchanges before escalating. No LICENSE file, so it is idea only.

Everything else is either a human-facing session manager (claude-squad, ccmanager, uzi, vibe-kanban) or a
heavier framework whose one good idea is listed below.

Already-studied references (not re-surveyed):
- run-llama/llama-agents: journal-and-reducer runtime. Relevant here only for its retry and deadline evidence
  rules, which apply when a manager re-dispatches after a failure (`refs/notes/llama-agents.md`).
- OrchestratorInc/agent-orchestrator: lifecycle reactions over tracked state and budgeted handoff notes. Its
  "combine simultaneous alerts into one update" idea fits a manager's report to the human
  (`refs/notes/agent-orchestrator.md`).
- mattpocock/skills `chief-of-staff`: dispatch with pointers instead of pasted context. This is the same
  hygiene rule as Gas Town's and CAO's, already used by `routine` (`refs/REFS.md`).
- gastownhall/beads: conditional claims and a typed status set. This is the ledger under Gas Town; the
  manager's per-task record maps onto a bead (`refs/notes/beads.md`).

## 2. Table

| Project | URL | Licence | Weight | Manager role there | Verdict |
|---|---|---|---|---|---|
| Claude Code (teams, cross-session, agent view, subagents) | code.claude.com/docs | Proprietary product docs | Light (built in) | Team lead or any session: spawns, messages, waits on idle notices | Use as reference |
| Anthropic multi-agent research post | anthropic.com/engineering/multi-agent-research-system | Article | n/a | Lead agent plans, delegates, synthesizes | Use as reference |
| OpenAI Codex CLI multi-agent tools | github.com/openai/codex @8c04e25 | Apache-2.0 | Light (built in) | Parent thread spawns, messages, waits, interrupts, closes children | Use as reference |
| awslabs/cli-agent-orchestrator | github.com/awslabs/cli-agent-orchestrator @c9f2d25 | Apache-2.0 | Medium (local server + tmux) | Supervisor CLI with assign/handoff/send_message over MCP | Use as reference |
| gastownhall/gastown | github.com/gastownhall/gastown @94cc822 | MIT | Heavy | Mayor coordinates, Witness patrols workers, Deacon watchdogs | Use as reference (ideas; skip the platform) |
| Jedward23/Tmux-Orchestrator | github.com/Jedward23/Tmux-Orchestrator @7193530 | No LICENSE file (README says "MIT") | Light | Orchestrator, then PM, then engineers in tmux windows | Idea only |
| yohey-w/multi-agent-shogun | github.com/yohey-w/multi-agent-shogun @aff8dc8 | MIT | Medium (tmux + YAML + inotify) | Karo splits, dispatches and aggregates; dashboard.md goes to the human | Use as reference |
| Magentic-One (in microsoft/autogen) | github.com/microsoft/autogen @8390985 | MIT (code, `LICENSE-CODE`); CC-BY-4.0 (docs) | Medium (framework) | Orchestrator keeps task and progress ledgers, re-plans on stall | Use as reference |
| langgraph-supervisor-py | github.com/langchain-ai/langgraph-supervisor-py @88859b3 | MIT | Medium | Supervisor node routes to workers via handoff tools | Idea only (one idea) |
| openai-agents-python | github.com/openai/openai-agents-python @f56b233 | MIT | Medium | Manager uses agents as tools, or hands off | Idea only (one idea) |
| crewAI hierarchical process | github.com/crewAIInc/crewAI @02b55fe | MIT | Medium | Manager agent delegates and validates | Idea only (one idea) |
| kbwo/ccmanager | github.com/kbwo/ccmanager @b0948dd | MIT | Light (TUI) | None; the human manages. Detects busy, waiting, idle | Idea only (status detection, fail-closed auto-approve) |
| Dicklesworthstone/mcp_agent_mail | github.com/Dicklesworthstone/mcp_agent_mail @83aa4e9 | MIT plus a rider excluding OpenAI and Anthropic and anyone acting for them | Medium (MCP server) | None; peer mail and file leases | Idea only (rider makes it not plain MIT) |
| smtg-ai/claude-squad | github.com/smtg-ai/claude-squad @070eb93 | AGPL-3.0 | Light (TUI) | None; the human manages tmux sessions and worktrees | Idea only; nothing new |
| devflowinc/uzi | github.com/devflowinc/uzi @421685f | MIT | Light | None; broadcast and auto-Enter | Skip |
| BloopAI/vibe-kanban | github.com/BloopAI/vibe-kanban @3918b33 | Apache-2.0 | Heavy | None; the human plans on a kanban board. README says it is sunsetting | Skip |
| stravu/crystal | github.com/stravu/crystal @1e18e0b | MIT | n/a | Deprecated Feb 2026 (README) | Skip |
| ruvnet/ruflo (ex claude-flow) | github.com/ruvnet/ruflo @718cdc6 | MIT | Heavy (swarms, federation, learning) | Swarm coordinator | Skip (overengineered for this) |

## 3. Findings per project

### Claude Code primitives
- **State**: Agent view exposes, per background session, `state` (working/blocked/done/failed/stopped),
  `status` (busy/waiting/idle) and `waitingFor` (for example "permission prompt" or "input needed"), read by
  polling `claude agents --json --all`. The docs warn that `~/.claude/jobs/` is not a stable interface
  (agent-view, "Read session state from a script"). Team tasks have three states plus blocked-by-dependency
  (agent-teams, "Assign and claim tasks").
- **Channel and waiting**: `ListAgents` finds sessions. `SendMessage` sends plain text, read between tool calls
  or starting a new turn if the receiver is idle. `notify_when_idle` sends one notice when the target next goes
  idle, at no token cost to the watched session, and is dropped after 12 h (cross-session-messaging, "Message
  delivery", "Get a notice when another session goes idle"). Teammates notify the lead automatically on
  finishing, with their final answer or the API error (agent-teams, "Context and communication").
- **Handles vs escalates**: A peer message cannot approve a permission or change configuration. Claude is told
  never to ask another session for an action its own session was denied, and to route that to the user
  instead (cross-session-messaging, "How a session treats an incoming message"; agent-teams, "Messages between
  agents").
- **Context hygiene**: A message is "never the sender's conversation history or files" (cross-session intro).
  Subagents return only a summary, and many detailed returns "can consume significant context" (sub-agents,
  "Run parallel research"). Spawn prompts must carry task context because the lead's history does not carry
  over (agent-teams, "Give teammates enough context").
- **Caps and failures**: Inbox burst limits, identical-repeat drops and a 50-message queue. Slow
  session-to-session loops can still run "thousands of messages" (cross-session, "Limitations"). Known team
  failures: the lead starts implementing instead of waiting, the lead declares done early, task status lags,
  teammates stop on errors (agent-teams, "Wait for teammates to finish", "Agents stopping early",
  "Limitations").
- Anthropic's research-system post adds four points. Subagents should write to storage and pass "lightweight
  references" back, to avoid a "game of telephone". Each delegation needs an objective, an output format, tools
  and boundaries. Effort should scale to the task (1 agent for simple, 3-5 in parallel). Early versions spawned
  50 subagents for simple queries (anthropic.com/engineering/multi-agent-research-system, Appendix and
  "Prompt engineering" principles 2, 3 and 8).

### OpenAI Codex CLI (multi-agent tools)
- **State**: Agent status is one of `pending_init`, `running`, `interrupted`, `shutdown`, `not_found`,
  `completed(msg)` or `errored(msg)` (`codex@8c04e25 codex-rs/core/src/tools/handlers/multi_agents_spec.rs:390-418`).
- **Channel and waiting**: The verbs are `send_message` (no new turn), `followup_task` (triggers a turn if
  idle), `wait_agent`, `interrupt_agent` and `close_agent` (`multi_agents_spec.rs:229,262,312,353,377`).
  The v2 wait returns only "which agents have updates", not their content (`:312`). The default wait is 30 s
  and is clamped between a min and a max (`multi_agents_common.rs:23-25`). The bundled hint says to prefer
  waits of minutes "to avoid busy polling" (`codex-rs/prompts/src/multi_agent_instructions.rs:11-12`).
- **Handles vs escalates**: By default, no spawning unless the user, AGENTS.md or a skill asks
  (`codex-rs/prompts/src/model_messages/multi_agent.rs:48`).
- **Context hygiene**: Wait-without-content keeps worker output out of the parent until it asks. Reuse a worker
  through `send_input` only when the new task depends on its prior context (`multi_agents_spec.rs:200`).
- **Caps**: Completed agents count toward the concurrency limit until closed, so close them
  (`multi_agents_spec.rs:353`). Agents share one working directory and see each other's edits
  (`multi_agent_instructions.rs:15-18`).

### awslabs/cli-agent-orchestrator (CAO)
- **State**: Terminal status IDLE / PROCESSING / COMPLETED / WAITING_USER_ANSWER / ERROR, plus a per-message
  PENDING/DELIVERED/FAILED record (`cli-agent-orchestrator@c9f2d25 docs/inbox-delivery.md:26-30`). The
  supervisor profile tracks progress "using the file system" and keeps absolute paths of artifacts
  (`src/cli_agent_orchestrator/agent_store/code_supervisor.md:21-33`).
- **Channel and waiting**: The supervisor has `assign` (async), `handoff` (blocks until done) and
  `send_message` (`skills/cao-supervisor-protocols/SKILL.md:13-22,45-54`). Replies are delivered only when the
  supervisor's terminal is idle. So: dispatch everything, end the turn, never `sleep`/`echo`/poll to wait
  (`SKILL.md:35-39,56-68`). The server confirms that a pasted message was actually submitted and re-sends at
  most 2 times (`docs/inbox-delivery.md:32-60`).
- **Handles vs escalates**: A worker stuck on a human prompt is answered through a dedicated
  `answer_user_prompt`, not ordinary messages (`SKILL.md:20,94-98`). Do small, fully specified changes yourself
  and delegate the rest, unless the profile forbids coding (`SKILL.md:24-33`).
- **Context hygiene**: Write the task to a file and pass its absolute path (`code_supervisor.md:31-33,52-57`).
  A callback is not proof that the work landed: ask for the deliverable and absolute paths up front
  (`SKILL.md:42,107-112`).
- **Caps**: Kept idle workers are torn down after a window, with the oldest-idle evicted at the cap
  (`docs/terminal-lifecycle.md:150-166`).

### Gas Town (Mayor, Witness, Deacon)
- **State**: Work is a bead with a fixed status set: open, in_progress, blocked, deferred, closed, pinned,
  hooked (`gastown@94cc822 internal/templates/roles/mayor.md.tmpl:317-318`). Batches are tracked as a
  "convoy" for a single in-flight view (`docs/overview.md:45-68`).
- **Channel and waiting**: Two channels. `gt nudge` is ephemeral, waits for the target to go idle and then
  queues. `gt mail` is durable. The test: "If the recipient dies and restarts, do they need this message?"
  (`internal/templates/roles/witness.md.tmpl:197-217`; `mayor.md.tmpl:201-203`). The Witness sleeps on
  `await-signal` with 30 s to 15 min backoff when idle (`witness.md.tmpl:244-252`).
- **Handles vs escalates**: The Mayor does coordination itself, files and dispatches code changes, and fixes
  only trivial one-file issues (`mayor.md.tmpl:53-64,77-84`). The Witness nudges a stuck worker N times, then
  escalates with a template carrying issue, reason, last status, nudge count and suggested actions
  (`internal/templates/messages/nudge.md.tmpl:5,28`; `messages/escalation.md.tmpl:1-29`). Escalations are
  tiered Deacon, then Mayor, then human. MEDIUM, HIGH and CRITICAL route to different channels. Unacknowledged
  escalations past `stale_threshold` (4 h) are re-escalated with higher severity, at most twice
  (`docs/design/escalation.md:11-33,61-62,139-145`). HELP mail format: Agent, Issue, Problem, Tried
  (`docs/design/mail-protocol.md:184-202`).
- **Context hygiene**: "Every file you read ... burns context that you need for coordination". Anti-pattern:
  reading code "to understand the issue" and then fixing it (`mayor.md.tmpl:66-75`). Per-worker cleanup and
  routine nudging are "NOT your job" (`mayor.md.tmpl:184-192`). HANDOFF mail carries Context, Status, Next
  (`mail-protocol.md:204-230`).
- **Caps**: The Witness hands off its own session after 15 patrol loops or right after any extraordinary
  action, such as an escalation or a stuck worker after 3+ nudges (`witness.md.tmpl:232-252`). A second-order
  monitor alerts the Mayor if a watcher's heartbeat is stale for more than 5 min (`mail-protocol.md:350-364`).

### Tmux-Orchestrator (idea only)
- **State**: Per agent, a STATUS block with Completed, Current, Blocked and ETA. Per task, a TASK block with ID,
  assignee, objective, success criteria and priority (`Tmux-Orchestrator@7193530 CLAUDE.md:351-374`).
- **Channel and waiting**: `tmux send-keys` with text and Enter sent separately (`send-claude-message.sh:1-24`).
  Waiting is self-scheduled: a detached `sleep N` wakes the orchestrator's own window and shows a note it wrote
  for its next check (`schedule_with_note.sh:1-29`; `CLAUDE.md:458-498`).
- **Handles vs escalates**: Hub-and-spoke. Developers report to the PM, the PM aggregates for the orchestrator,
  emergencies go straight up (`CLAUDE.md:337-343`). Rules: ACK tasks, escalate when blocked more than 10 min,
  one topic per message (`CLAUDE.md:450-456`).
- **Context hygiene**: The orchestrator keeps "high-level oversight without getting bogged down in
  implementation details" (`CLAUDE.md:8-14`). It ends agents by capturing the transcript to a log and writing a
  short summary (`CLAUDE.md:408-422`).
- **Caps**: "Max 3 exchanges, then escalate". No broadcast storms (`CLAUDE.md:500-507`).

### multi-agent-shogun
- **State**: One task/report YAML pair per worker. The manager (Karo) alone owns `dashboard.md`, with a
  "needs action" section for items the human must decide (`multi-agent-shogun@aff8dc8 instructions/karo.md:564-579`).
- **Channel and waiting**: The message is written to the recipient's YAML file under flock. An `inotifywait`
  watcher wakes the agent with a short "you have mail" nudge only. Message content never goes through tmux
  (`README.md:727-793`). A Stop hook delivers at turn end so busy agents are not interrupted (`README.md:758-771`).
  The manager must never `sleep` in the foreground after dispatching (`karo.md:266`).
- **Handles vs escalates**: The manager reports through the dashboard, never by interrupting the human's chat
  (`karo.md:176,260`). Before closing a command, it re-reads the original goal and compares it with the
  combined deliverables. If the goal is unmet, it adds subtasks or flags the gap (`karo.md:484`).
- **Failure ladder**: Nudge at 0-2 min, a stronger nudge at 2-4 min, then a context reset (`/clear` or `/new`)
  at 4+ min, at most once per 5 min (`README.md:783-789`).
- Note: the author later shrank the 10-agent setup to a single agent (`README.md:20`).

### Magentic-One (AutoGen)
- **State**: A task ledger (facts given, to look up, to derive, guesses; plus a plan) and a progress ledger
  per step (`autogen@8390985 python/packages/autogen-agentchat/src/autogen_agentchat/teams/_group_chat/_magentic_one/_prompts.py:6-56,59-100`).
- **Channel and waiting**: Synchronous turn-taking. The orchestrator names the next speaker and one instruction
  each step (`_prompts.py:73-74`). Paper: Fourney et al., arXiv:2411.04468.
- **Handles vs escalates**: It finishes when `is_request_satisfied` is true. Otherwise it instructs the chosen
  worker (`_magentic_one_orchestrator.py:389-392`). There is no human escalation in this loop.
- **Context hygiene**: On re-plan it resets every worker and clears its own message thread, keeping only the
  rewritten ledger (`_magentic_one_orchestrator.py:262-298`).
- **Caps**: The stall counter goes up when there is no progress or a loop is detected, and down otherwise. At
  `max_stalls` (default 3) it rewrites facts and plan and restarts (`_magentic_one_orchestrator.py:393-405`;
  `_magentic_one_group_chat.py:53,119`). Turn cap `max_turns` (`_magentic_one_orchestrator.py:303`).

### Framework supervisors (one idea each)
- **LangGraph supervisor**: `output_mode` defaults to `last_message`, so only a worker's final message enters
  the supervisor history, not its full trace (`langgraph-supervisor-py@88859b3 langgraph_supervisor/supervisor.py:37-41,225`).
  The README now recommends a plain tool-calling supervisor for "more control over context engineering"
  (`README.md:3`).
- **OpenAI Agents SDK**: "Agents as tools" keeps the manager in control, while a handoff gives the
  conversation to the specialist (`openai-agents-python@f56b233 docs/multi_agent.md:26-29`). A nested agent
  does not inherit the parent's history (`docs/tools.md:730-732`). `custom_output_extractor` pulls just the
  needed payload (`docs/tools.md:787-806`). Approvals from nested agents surface on the outer run
  (`docs/human_in_the_loop.md:5-7`).
- **crewAI**: The delegate and ask tools require "ALL necessary context" because the coworker "know[s] nothing
  about the task" (`crewAI@02b55fe lib/crewai/src/crewai/translations/en.json:58-59`). The manager validates
  results and does not perform tasks itself (`en.json:2-5`).
- **ccmanager**: Idle is declared only after terminal output has been stable for 1.5 s, to avoid false idle
  readings (`ccmanager@b0948dd src/services/stateDetector/claude.ts:17-21`). Auto-approval asks a cheap model
  whether a waiting prompt needs a human. On error or timeout it falls back to the human
  (`docs/auto-approval.md:53-57`).

## 4. Patterns across projects

1. **Pass pointers, not context.** Write the task or result to a file or ticket and send its path or ID.
   Seen in: CAO (`code_supervisor.md:31-33`), Anthropic post ("lightweight references"), Gas Town (bead ID +
   sling), Shogun (YAML pair), mattpocock `chief-of-staff`.
2. **The manager does not do the work.** Coordination stays with the manager. Anything that needs reading code
   is dispatched, with a narrow "trivial fix" exception. Seen in: Gas Town (`mayor.md.tmpl:53-84`), CAO
   (`code_supervisor.md:28`), Tmux-Orchestrator (`CLAUDE.md:8-14`), crewAI (`en.json:5`), Claude teams
   ("Wait for teammates").
3. **Dispatch, then yield; wake on an event.** No busy polling: end the turn or block on a long wait, then
   resume on an idle or done notice. Seen in: CAO (`SKILL.md:56-68`), Codex (`wait_agent`, "prefer longer
   waits"), Claude (`notify_when_idle`, idle notifications), Shogun (inotify, no foreground sleep), Gas Town
   (`await-signal` backoff). Tmux-Orchestrator approximates it with self-scheduled timers.
4. **Read the reply as status only, fetch content on demand.** Seen in: Codex v2 wait (no content), LangGraph
   `last_message`, Claude subagent summaries, Agents SDK output extractor.
5. **A small fixed status vocabulary plus a fixed report format.** Seen in: Codex status enum, CAO terminal
   states, Claude agent-view `state`/`waitingFor`, beads statuses, Tmux-Orchestrator STATUS/TASK templates,
   Gas Town HELP (Problem/Tried) and HANDOFF (Context/Status/Next).
6. **A counted ladder for stalled workers.** Nudge, then a stronger nudge, then reset, re-plan or reassign,
   then escalate, each step bounded by a count or a time. Seen in: Gas Town (N nudges, then an escalation
   template; stale re-escalation at most twice), Shogun (2/4 min, then `/clear`), Magentic-One (`max_stalls=3`,
   then re-plan), Tmux-Orchestrator (3 exchanges, 10 min blocked).
7. **Escalate by severity, and keep the human's channel quiet.** Routine progress goes to a dashboard or
   ledger. Only decisions or blockers interrupt. Seen in: Gas Town severity routes, Shogun "needs action"
   section, agent-orchestrator combined alerts.
8. **A peer's message is not the human's consent.** Never relay a denied action, and answer approval prompts
   through a separate path. Seen in: Claude cross-session and teams rules, CAO `answer_user_prompt`, ccmanager
   fail-closed auto-approve.

## 5. Not checked

- Codex's official docs site for multi-agent features. Only the source at `8c04e25` was read. The tool set has
  v1/v2/v3 variants, and which one ships by default was not verified.
- Claude Code docs were read on 2026-11-30 and change often. Version-gated details (for example the 12 h
  notice expiry or the 50-message queue) may move. The second half of the sub-agents and agent-view pages was
  not read.
- Gas Town's Go implementation of nudge, wait-idle and escalation was not read, only the prompts and design
  docs. `docs/design/witness-at-team-lead.md` describes a planned Agent Teams transport, "NOT YET IMPLEMENTED".
- The Magentic-One paper beyond its abstract. Ledger behaviour is cited from code only.
- CAO's handoff timeout values and the `terminal-lifecycle.md` cap semantics beyond the cited lines.
- Whether Tmux-Orchestrator's README "MIT" line is meant as a licence grant. Without a LICENSE file it is
  treated as idea only.
- uzi, claude-squad, vibe-kanban, crystal and ruflo were only read at README level.
