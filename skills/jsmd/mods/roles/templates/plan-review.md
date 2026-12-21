# The `plan-review` stage

`team.md` step 3 runs this before it records `plan-review` done.

Its `plan` is `stages/<n>-plan.md`, which you write with only the `steps`, `files`, and `checks` of the plan
role's reply; its `request_source` is the request, the `scope` reply, and `stages/decisions.md`, never the plan
role's reply or `stages/notes.md`. On a `fail`, write the flaws to `stages/<n>-findings.md`; with `sent_back` 0
in `next`'s answer, `done ... --fail` sends the plan back once, that file in the plan role's `request_source`;
otherwise `done` without `--fail`, and the gate shows the flaws left.
