# playtest

Produce a session script and a decision for each game build from what players do and say.

## Steps

1. Identify the build, the change under test and one question about feel, difficulty or onboarding.
   Name the intended players and their prior experience. For a first encounter, select players who have
   never seen the task or its solution.
2. Write a hypothesis before the session. State what a player will do or report, under what conditions,
   and what observation would count against it.
   - Set the decision rule with the user. Include the number of eligible sessions needed, the success
     threshold and how to count hints, retries and players who quit.
   - With notes already collected, recover the original hypothesis and rule. Label a question formed
     after reading the notes as exploratory and reserve its test for a fresh session.
3. Write the facilitator's script in order.
   - Give the starting location, save state, controls, difficulty setting and time limit. Specify what
     to reset between players and keep those conditions fixed across builds being compared.
   - Write the goal in words the facilitator can read aloud. Leave out the solution and the expected result.
   - Say when to stay silent, when to offer a hint, the exact hint to use and when to end the attempt.
   - After the attempt, ask what the player expected and what felt different. For difficulty, ask where
     they considered giving up and why.
4. Use the user's session notes or observed play. With neither, give the script and a blank observation
   table, ask for the results and pause. Never simulate a player's reactions.
5. Record one row per attempt with build, anonymous session id, task, elapsed time, action, outcome,
   retries, help given and the player's own words. Cite the note or timestamp. Mark missing fields unknown.
   - Separate actions from player comments and both from your interpretation. Flag interruptions and
     deviations from the script before counting results.
   - Count distinct players separately from attempts. Keep a returning player's second run out of
     first-encounter results, even on another build.
6. For each build, show the eligible count, successes, exclusions with reasons and contrary observations.
   Apply the agreed rule and decide whether to keep the change, revise it or test again.
   - With no prior rule, too little evidence or a confounding change, choose another test and name the gap.
   - For a revision, tie one proposed change to an observation and say how to test it on the next build.

## Stop when

Each build has a decision with its evidence, or the script is ready and the missing observations are listed.

Next: `spec` for an agreed revision.
