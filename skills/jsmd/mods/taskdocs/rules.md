While the taskdocs mod is on, a mode working a tracker item first runs `scripts/taskdocs.py where <id>` from the
taskdocs mod's folder. Read every path it lists under `older` before stating the item's decisions or blockers: a
decision or hold recorded there ("only after…") stands until the user says otherwise; cite it as `path:line`.
When the item has a folder (`dir` is set), the mode also writes there:

- `grill` and `spec`: settled criteria, scope, and decisions go to `scope.md` as the `taskdocs` mode's `scope`
  verb says.
- `implement`: the plan the user approves becomes the next plan version; a plan changed later becomes another.
- `handoff`: writes `resume.md` as the `resume` verb says, instead of a temp file.
- `todo` state changes, a PR opened or merged, a deploy, and a message sent: one `taskdocs.py log` line each.
- `comms` drafts about the item go to `drafts/`; evidence gathered by `investigate` or `validate` goes to
  `evidence/`, masked as the `taskdocs` mode says.

When the item has no folder: with `create: true`, run the `taskdocs` mode's `start` for it first and say so in
one line; otherwise never create one unasked, and suggest `/jsmd taskdocs start <id>` once.
