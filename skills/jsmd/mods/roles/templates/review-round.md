# The `review` stage

`team.md` step 3 runs this before it records `review` done.

Add `--fail` when any role's `verdict` is `fail`, after writing what failed (`findings`,
`criteria_failed`) to `stages/<n>-findings.md`, each line starting with its role; the next `build` gets that
file in `request_source`. That file opens with one line per role of the stage, `<role>: <verdict>`, before what
failed. What the user is shown lists each reviewer's `verdict` next to its role; the stage passes only when every
verdict is `pass` (`done` refuses otherwise). With `panel: true`, a fresh subagent, described `panel: <item>`,
also runs `templates/review-panel.md` (the skill's folder) on the same range; the panel subagent also gets the
`context_reviewer`'s `context` as its CONTEXT. Save its report to `stages/<n>-review-panel.md`; a `critical` or
`high` finding it keeps fails the stage and joins the findings file under `panel`, and a question it leaves is the
user's (`team.md` step 4).
