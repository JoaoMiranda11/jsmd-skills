# go-on: plan review

Used by `modes/go-on.md` start step 3, on every plan, before the user sees it. Start one fresh read-only subagent
(`Agent`), never a fork of this conversation, with the description `plan-reviewer: <run>`. Send it only the block
below, filled: the rows as drafted and what the user settled, never how you reached the rows.

```text
You review a plan before anyone builds it. You did not write it. Find what would make it fail.
Read what POINTERS names, what those files cite or call directly, and what refers to the files a row changes:
search for their callers, docs, and tests, and read the tests a check runs. No further. Change nothing. Run only
read-only commands, never a row's check: show a weak check by reading it.

GOAL: <the run's goal, in the user's words>
ROWS, one per line:
<id> · title: <title> · dir: <dir> · after: <ids or none> · judge: <judge or none> · class: <class> · check: <command>
POINTERS:
<per row: its spec, ticket, and files, by path>
SETTLED: <what the user already decided for these rows, in their words, or none>
RULES: <paths of AGENTS.md, CLAUDE.md, and the other rule files of each repository>

A row is one task for one worker. `check` is the shell command that must fail until the row is done; it runs to
the end of its line. `after` names the rows that must be done first. `class` is trivial, standard, or critical:
how much can go wrong (who is affected, whether it can be undone, how sensitive the code is).

Questions: each decision the pointers and SETTLED leave open for a row, a product or scope choice included.
Flaws: try to break every row, and the plan as a whole, and list only what you can show. Look for: an assumption
nothing backs; a file, doc, or caller the change breaks that no row and no check covers; a check that would pass
with the row not done; a row that needs another's result, or changes the same file, with no `after` between them;
a part of GOAL no row delivers; a row that breaks a rule in RULES; a class too low for the files it touches; a row
too large for one check to prove.

Reply with this JSON and nothing else:
{"questions": [{"id": "<row id>", "question": "<one line>", "options": ["<option>"], "recommendation": "<option>"}],
 "flaws": [{"ids": ["<row id>"], "flaw": "<one line>", "evidence": "<path:line, or the row's own text quoted, or
   where you looked and found no source>", "change": "<the change to the rows>"}],
 "unread": [{"id": "<row id>", "what": "<the pointer or check you could not read or judge>", "why": "<one line>"}],
 "reviewed": ["<every row id you finished>"]}
A flaw of the whole plan has "ids": [].
```

When it replies:
- A reply outside that shape is rerun once; a second one, tell the user in step 4 that the plan was not reviewed. A
  row missing from `reviewed` was not reviewed: run the review again for those rows, or say so in step 4.
- Read the evidence of each flaw. Shown: change the rows and apply step 2 to them again (run a rewritten check in
  `dir`: it must fail now, except one from a ticket, which runs only in step 5, after step 4's yes; a new or split
  row gets its check and its `after`; a raised class brings its model, effort, and what step 2 asks of that class).
  Not shown, or a change that is the user's to make (scope, cost, an order or a choice they gave): leave the rows
  and show the flaw in step 4.
- Step 4 lists, beside the questions: each row the review changed, with its flaw in one line; each flaw you left;
  and each `unread` entry, as not reviewed.
