# The `review` stage

`team` step 3 runs this before it records `review` done.

From the second round, each reviewer's `request_source` also gets the earlier `stages/<n>-findings.md` files and
the build replies' `deviations` that answer them: a finding already answered is raised again only with a new case
that the answer does not cover.

Add `--fail` when any role's `verdict` is `fail`, after writing what failed (`findings`,
`criteria_failed`) to `stages/<n>-findings.md`, each line starting with its role; the next `build` gets that
file in `request_source`. With `panel: true`, a fresh subagent, described `panel: <item>`, also runs
`templates/review-panel.md` (the skill's folder) on the same range; save its report to
`stages/<n>-review-panel.md`; a `critical` or `high` finding it keeps fails the stage and joins the findings
file under `panel`, and a question it leaves is the user's (`team` step 4).
