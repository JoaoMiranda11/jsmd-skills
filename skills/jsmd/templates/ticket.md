# Ticket <NN>: <short title>

Status: <todo | in progress | done>
Spec: <path or link to the spec>
Parent: <number of the ticket this one is a child of, or none>
Model: <suggested model for a leaf, as the dispatch setting of its class names it, or none>
Effort: <suggested effort for a leaf, as the dispatch setting of its class names it, or none>

## Goal
<one-line user-visible result or demonstration after delivery>

## Blocked by
- <ticket number that must merge first: for a parent, one bullet per child; or a native tracker blocker link>
- <ticket number> deployed to <environment>, checked by `<command>` (only when merging is not enough)

## Starting state
<state before the actor acts: branch, commit, data, configuration>

## Touches
- [NEW|MODIFY|DELETE] <path>: <short reason; a symbol id after the path only when the path is ambiguous or shared;
  a path with a space in backticks>

## Acceptance criteria
- [ ] Given <starting state>, when <actor> <action>, then <visible result>.
- [ ] Given <invalid input or boundary>, when <actor> <action>, then <result that changes the verdict>.
- [ ] <each criterion names the observation or result that decides it>
- [ ] <each criterion must fail on the current base commit for the reason it states: the missing behaviour, or a
  symbol this ticket creates; an unrelated import error, a missing fixture, or a broken setup is not a failure;
  if it passes, replace it>

Check: <a shell command that fails until this ticket is done>
