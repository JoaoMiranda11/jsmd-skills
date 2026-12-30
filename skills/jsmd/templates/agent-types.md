# Which agent type a subagent starts as

Used by `templates/go-on-terms.md` § Workers and, in the `roles` mod, `team.md`, `plan-candidates.md`, and
`go-on-reviews.md`. The types are in `templates/agents/`; the type changes nothing else of the call: same prompt,
description, model, and effort.

- The brief changes files (a `go-on` worker, a role whose `writes` is not empty): `builder`.
- The brief only reads (a role whose `writes` is `[]`): `reader`.
- The general agent instead, when the work needs what the type lacks: a page, tracker, chat, or monitoring source no
  shell command reaches, a browser or another MCP tool, a subagent of its own (the panel's), or, for a `reader`, a
  process kept running while it works. When you cannot tell, the general agent.
- The harness does not have the type installed: the general agent with the same brief, and do not report the missing
  type.
