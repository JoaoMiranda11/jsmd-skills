# Ticket <NN>: <short title>

Status: <todo | in progress | done>
Spec: <path or link to the spec>

## Goal
<one-line user-visible result or demonstration after delivery>

## Blocked by
- <native tracker blocker link, or ticket number that must merge first>
- <ticket number> deployed to <environment>, checked by `<command>` (only when merging is not enough)

## Starting state
<state before the actor acts: branch, commit, data, configuration>

## Touches
- [NEW|MODIFY|DELETE] <path>: <short reason; a symbol id after the path only when the path is ambiguous or shared>

## Acceptance criteria
- [ ] Given <starting state>, when <actor> <action>, then <visible result>.
- [ ] Given <invalid input or boundary>, when <actor> <action>, then <result that changes the verdict>.
- [ ] <each criterion names the observation or result that decides it>
- [ ] <each criterion must fail on the current base commit for the reason it states: the missing behaviour, or a
  symbol this ticket creates; an unrelated import error, a missing fixture, or a broken setup is not a failure;
  if it passes, replace it>

Check: <a shell command that fails until this ticket is done>
