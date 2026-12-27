# Review panel

What `review` runs at level 5 and as `/jsmd review panel [role ...]`: reviewers in roles, each started fresh, one
of them also given the item's context, then a refuter that tries to break each finding before the user sees it.

## Roles

| Role | Asks | A finding looks like |
|---|---|---|
| `dev` | Is the code right? | Wrong branch, off-by-one, error swallowed, a caller the change breaks |
| `qa` | How does it break, and what would catch it? | An input or order that fails, with steps; a criterion with no test that would fail without the change |
| `tech-lead` | Does it fit the system, and can it be undone? | A rule duplicated in another layer, coupling across a boundary, a migration with no rollback, cost on a hot path |
| `team-lead` | Who else must act, and can it ship as sliced? | A consumer, job, or team that must change or be told; a deploy order; a diff too large to review in one sitting |
| `product` | Does it do what was asked, as the user sees it? | A criterion missing or wrong, visible behaviour nobody asked for, a message or empty state that misleads |
| `context` | Does the change do what the plan and the decisions say? | A plan step not done or done otherwise, a decision the change contradicts, a note it ignores |

Security stays in `security-review`; no role repeats it.

## Steps

1. Pick roles: the ones the user named; with none named, all six when run alone or by the roles mod, and at level 5
   the ones the diff calls for, one line naming those left out and why:
   - `dev` and `qa`: always.
   - `tech-lead`: the diff is `large` (`templates/review-levels.md` § Level), crosses a module or service boundary,
     changes a schema, a migration, or a contract others call, or is rated high on Reversibility or Cost.
   - `team-lead`: the diff is `large`, or another consumer, job, or team must change or be told.
   - `product`: the spec, ticket, or request has a criterion a user can see.
   - `context`: the item has context paths.
   A role the diff does not call for is left out, not skipped: it bars no verdict and step 7 does not list it. A
   role the user named, or one of all six, is skipped when its input is missing: `product` without a spec, ticket,
   or request to read, `context` without an item's context paths (a ticket link alone is no item). Say so:
   `no item: context reviewer not run`.
2. Start one subagent per role in parallel, with no access to this conversation, using the role brief below and
   the description `<role>: <target>` so `metrics` can group it. Give each the same pinned target. Never pass
   your own findings, the other roles' findings, or the author's reasoning: a reviewer handed a conclusion tends
   to confirm it. Only `context` gets a CONTEXT line; the other roles get none. Name a model and an effort on every
   call: for a role, the cheapest model the harness offers that is no weaker than its mid tier and no dearer than
   the session's, at medium effort. Where the call takes no model or effort, or refuses the one named, go on with
   the harness default and say so. Start each as the `reader` agent
   type where the harness has it installed (`templates/agents/reader.md`); where it has no such type, start a
   plain subagent with the same brief, and do not report the missing type.
3. Collect the JSON. A reply outside the shape is rerun once, then reported as failed (shared rule 12).
4. Merge: one candidate per defect, listing every role that raised it. Two roles that want opposite things, such
   as `product` asking for a field that `tech-lead` calls a contract break, are not a finding: they become one
   question for the user, with both sides.
5. With no candidate, start no refuter. Otherwise start the refuters with the refuter brief and the description
   `refuter: <target>`: one for all candidates when there are three or fewer, else one per file that has any, three
   at most, the files shared out among them. Your own `## 2` candidates go through them too. A refuter never sees
   which role raised the candidate. A refuter runs as the `reader` on the same terms as the roles. It runs at high
   effort, on the session's model or another the harness offers that is no weaker and no dearer; another provider
   only when the project's rules on sending code allow it.
6. Keep `holds` and `unsure` candidates, `unsure` marked as such, and rate each on the severity scale in
   `templates/review-report.md`. Drop `refuted` ones from the list, but print one line for each under the findings:
   the claim and the refuter's evidence (`path:line`), so the user can overrule it.
7. Report in the shape `review` uses, each finding tagged with its roles and each defect with its proof, each
   finding also tagged `fresh`, `context`, or `both`, by which kind of role raised it, then the questions from
   step 4, then the refuted lines, then the roles skipped for a missing input or failed.
8. After the fixes, start no role again: one refuter rechecks the earlier findings and reads the fix diff.

## Role brief

```text
You review a code change as its <role>. You did not write it and nobody has reviewed it for you.
Your question: <the role's "Asks" cell>. Stay on it; leave the rest to the other roles.

TARGET: <repo path> at <sha>, base <base sha> (`git diff <base> <sha>`); or: working tree, files <list>.
SPEC: <the criteria, verbatim, or a link; or none>
RULES: <paths of AGENTS.md, CLAUDE.md, review-criteria files; for PRODUCT.md and DESIGN.md, the command
`git show <comparison branch's tip>:<path>`, or the path at the target in a whole-repository review>
CONTEXT: <paths of the item's plan, decisions, and notes; only for the `context` role>

Read at the target, never at another checkout; run a RULES command as given. Run any read-only command; change
nothing. For scratch, make your own folder with `mktemp -d`, never write to or delete one you did not make, and
remove yours before you reply. Run nothing in the background, not even a monitor: background work holds your
reply until it ends.
A defect needs a failure scenario: starting state or input → action → wrong result. A Standards or Spec finding
needs the rule or criterion it breaks. Without either, drop it. Give each defect a proof: `run` with the command
whose output shows it, from your own folder; `trace` only when no command can show it, with the lines walked.

Reply with this JSON and nothing else:
{"role": "<role>", "findings": [{"file": "<path>", "line": <n>, "claim": "<the defect in one sentence>",
  "scenario": "<state or input → action → wrong result; or the rule or criterion broken>",
  "proof": "run: <command> | trace | none (a Standards or Spec finding)",
  "evidence": "<path:line or command and its output>"}],
 "not_checked": ["<what you could not check and why>"]}
```

## Refuter brief

```text
Someone claims this code change has the defects below. Your job is to prove each claim wrong. Look for: a guard
or check elsewhere that makes the scenario impossible, a caller that never passes that input, a test that already
covers it, or a misread of the code. If you cannot prove one wrong, try to show it happening: a test, a command, or
a trace through the code with line numbers.

TARGET: <repo path> at <sha>, base <base sha>; or: working tree, files <list>.
RULES: <as in the role brief>
CLAIMS:
1. <file:line> · <claim> · <scenario, or rule broken> · proof: <run: command | trace | none>

Read at the target, and a rule where RULES says: a rule the change edits still holds as RULES gives it. Run any
read-only command and any test; change nothing outside your own `mktemp -d` folder.
Never write to or delete a temporary folder you did not make, and remove yours before you reply.
Run nothing in the background, not even a monitor: background work holds your reply until it ends.
For a `run` claim, rerun its command first: `holds` needs that output, and a rerun that does not show the defect is
never `holds`. A `trace` claim `holds` only when you showed it happening yourself. A `none` claim is judged on the
rule or criterion it cites.

Reply with this JSON and nothing else, one entry per claim, in order:
{"verdicts": [{"claim": <n>, "verdict": "holds" | "refuted" | "unsure",
  "evidence": ["<path:line, or a command and its output>"], "reason": "<one sentence>"}]}
```

`refuted` needs evidence that shows the scenario cannot happen; a guess that it is unlikely is `unsure`.
