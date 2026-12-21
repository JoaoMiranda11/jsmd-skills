# Role variables

What `team.md` step 3 gives each `--var` of a role's `vars`.

- `request_source` is the request, `stages/decisions.md`, and `stages/notes.md`, plus the `stages/` replies of
  earlier stages, by path; `rules` the repository's rule files, or `none`; `diff` and `workdir` come from
  `stages/build.json`; `signals` is the plan role's `signals`, else what the request or the user names (unknown:
  ask at the gate after `ship`).
- At `plan-review`, the `plan_reviewer`'s `plan` and `request_source` are what `templates/plan-review.md` says, never
  the rule above; write that file before its brief.
- At the stage named `review`, the `reviewer` role's `request_source` is only the request and the scope stage's
  reply, by path, never `stages/decisions.md`, `stages/notes.md`, or a plan reply; at level 1, which has no scope
  stage, the request alone. `context_reviewer` gets the same `request_source`.
- `context`, which only `context_reviewer` takes, is the latest plan reply, `stages/decisions.md`, and
  `stages/notes.md`, by path, each only when it exists, else `none`; never the dev's reply or an earlier stage's
  findings.
- On a yes to widen the scope at `review` (`team.md` step 4), also append the user's answer, in their words, to
  `stages/scope-widened.md`; while that file exists, it is in the `request_source` of both `reviewer` and
  `context_reviewer`.
- When the user adds, changes, or drops an acceptance criterion at a gate, write the whole list as it now stands to
  `stages/criteria.md`, the changed ones in their words; while that file exists, it is in the `request_source` of
  both `reviewer` and `context_reviewer`, and its list replaces the request's criteria.
