While the taskdocs mod is on, a mode working a tracker item first runs `scripts/taskdocs.py where <id>` from the
taskdocs mod's folder. `older` lists notes kept before this layout, each with a `state`:

- `new` (the item has no folder, or its `scope.md` does not cite that path) or `changed` (modified after
  `scope.md` was written): read it right after `where`, before stating the item's decisions or blockers and
  before any write to `scope.md`. A decision or hold recorded there ("only after…") stands until the user says
  otherwise; cite it as `path:line`. When the item has a folder, the first write to `scope.md`, whatever the
  mode, carries what the note adds, as step 3 of the `taskdocs` mode's `start` says: any write to `scope.md`
  marks the notes it cites as read.
- `in scope`: `scope.md` cites that path and is newer, so it wins: read the scope, not the note.

When the item has a folder (`dir` is set), the mode also writes there:

- `grill` and `spec`: settled criteria, scope, and decisions go to `scope.md` as the `taskdocs` mode's `scope`
  verb says.
- `implement`: the plan the user approves becomes the next plan version; a plan changed later becomes another.
- `handoff`: writes `handoff.md` in the item's folder instead of a temp file, unless the caller names a path
  (`lead end` does), and links it from `resume.md`. Its Scope section points to `scope.md` for the criteria, what
  is out of scope, and open questions, and still writes the ask, the tasks, the checks, and the report back, which
  `scope.md` does not hold.
- `todo` state changes, a PR opened or merged, a deploy, and a message sent: one `taskdocs.py log` line each.
- `comms` drafts about the item go to `drafts/`; evidence gathered by `investigate` or `validate` goes to
  `evidence/`, masked as the `taskdocs` mode says.

When the item has no folder:

- `create: true` is the user's standing request (the `auto` setting): run the `taskdocs` mode's `start` for the
  item first and say so in one line. When the tracker cannot be read, skip it and say so instead of asking.
- Otherwise never create one unasked: suggest `/jsmd taskdocs start <id>` once.
