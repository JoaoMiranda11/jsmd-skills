# investigate
Produce the cause of a failure with evidence, a mitigation, and a fix plan.

## Steps
1. Before any tool call, write the symptom in the reply: what fails, where, since when, how often, who is affected.
2. If users are affected, propose a mitigation that needs no deploy (flag, config, rollback) before hunting the
   root cause, and apply it once the user agrees.
3. Collect correlation ids: request, session, trace.
4. List hypotheses.
   - Order by cost to check times likelihood: cheapest first.
5. For each hypothesis, name the one discriminating observation that confirms it and rules out the others.
6. Read configuration and flags before any code file. For a failure in production, resolve the deployed ref first
   (shared rule 3) and read the configuration kept in the repo at that sha, never the working tree.
   - Compare default in code with value in environment.
   - Identify which config source wins.
   - Check cache TTLs and config frozen in a session.
7. Check each hypothesis.
   - Run the discriminating observation.
   - For code in production, read it through `scripts/deployed.py` (shared rule 3).
   - Phrase code checks as closed questions. With more than three, or on the user's yes, hand up to four to the
     `investigator` subagent when it is installed (`templates/agents/investigator.md`), with the repo and the
     sha you read at; otherwise run `deployed.py` yourself. Its JSON evidence goes into the record as given.
   - Record the result for each.
8. Reproduce in the cheapest place that shows the bug.
   - Order: unit test, local, staging.
   - Outside a test, write down how a correct and a broken run each end, then reproduce twice from a clean start.
   - Never use real payments or real personal data in production.
9. Determine root cause from the recorded evidence.
   - Before adding a guard, retry, or catch where the symptom shows, find what wrote the bad value. Valid input:
     the fix goes in the code that broke on it. Invalid: in what wrote it, and in every other writer with the same
     fault.
   - When two fixes have failed, list what both took for granted and test that first, with a check that comes out
     differently if it is wrong. If three fixes have already failed, say so and question the design before
     proposing a fourth.
   - Rerun the reproduction on the base commit, where it must fail, and, once a fix exists, on it, where it must
     pass; with none yet, the fix plan names that check.
10. Plan prevention: test, check, alert.
11. Prepare the output:
    - Timeline.
    - Cause with evidence.
    - Mitigation done.
    - Fix plan.
    - Prevention items.
    - For incidents, a blameless post-mortem section.

## Stop when
- Cause is linked to evidence and the fix plan is written.

## Pitfalls
- Log retention may hide the first occurrence.
- Log backends may use different field names; a filter with the old name returns zero without error.
- Alerts with thresholds may miss partial degradation.
- Opaque errors may be returned on purpose.

Next: `implement`, with a failing test that reproduces the failure first, or step 8's written reproduction when no
test can show it.
