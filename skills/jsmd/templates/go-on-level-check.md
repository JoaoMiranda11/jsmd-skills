# go-on: dependency level check

Used by `modes/go-on.md` `start` step 5, Loop steps 2 to 5, and `resume` step 2. When a dependency level closes, one
cheap read-only subagent compares what was done with the goal and the items' criteria, before anything of the next
dependency level starts.

## Levels

An item's dependency level is 0 with no `after`, else 1 + the highest dependency level among its `after` items,
computed from `plan.json` in the run's `dir`. It is not the `roles` mod's risk level. A dependency level is closed
when each of its items is done and merged (or done outside git), failed, skipped, or held.

The highest dependency level is never checked: the final check and the report cover it, so a one-level run runs zero
checks. A closed dependency level that merged nothing and holds no item done outside git starts no checker: `note <run>
--text "dependency level <n> merged nothing at <tip per repo>"`. § Gate treats it as checked, like a `checked by the
user` note (§ Reply).

## Gate

`go_on.py` holds an item `waiting`, out of `ready`, while a lower dependency level has no result note on no item (`on
track`, `drift noted`, `checked by the user`, or `merged nothing`, each as `dependency level <n> <result> at ...`), and
holds every item while an `ask --level` is open: write those notes and asks exactly as this file words them. It
refuses a result note for a level that is not closed yet. A
`related` confirmation holds no dispatch, only the run's end.

Loop step 5 drops a `ready` item, before counting `slots`, while it holds:
- The item has a `condition: <line>` note (`start` step 5) with no `condition met: <line>` note for that same line.
  Before its first dispatch, test each such line with a read-only command that shows it (a deploy's status, an
  environment's version). Met: `note <run> --item <id> --text "condition met: <line>"`.
- Not met, or no command shows it, with no `condition wait: <line>` note: `ask --item <id>` once, naming the line, and,
  when its blocker is an item of this run, that the run never deploys it: met now, wait, skip, or stop. On met, the
  `condition met` note; on wait, `note <run> --item <id> --text "condition wait: <line>"`, ask no more on it, and test
  it again at each check-in (with no command, until the user says it is met: then the `condition met` note); on skip,
  `skip <run> <id>`; on stop, `modes/go-on.md` § stop.

A dropped item takes no slot: a `ready` item behind it that § Gate lets through still goes out.

## Checker

Once per closed dependency level, before any item of a higher one is dispatched, while no checker is out and no ask is
open on it (§ Reply, § After), start one fresh read-only subagent (`Agent`), never a fork and never a worker, in both
`go_on.workers` modes, in the background, with the description `level-check: <run> <level>`. First `note <run> --text
"dependency level <n> check started"`: after a resume, a live agent with that description means a checker is out; start
no second one. A started note with no live agent, no result note, and no ask on that level, open or answered (§ Reply,
§ After), means the checker was lost with the old session: `note <run> --text "level-check lost <n>"`, then start one
again (still one at a time) after a new started note, or `ask` the user. Use `dispatch.trivial`'s model and effort
(`scripts/config.py get dispatch.trivial`), else the cheapest the harness offers; when the tool refuses the model, use
your own and say so. Do not send the final report while one is out.

Send pointers only, in this block, filled:

```text
You compare finished work with its goal. You did not build it. Change nothing: no code, tickets, backlog, or ticked
criteria. Run only read-only commands. Read what ITEMS, POINTERS, and RULES name, and the diff; no further.

GOAL: <the run's goal from `next`>
ITEMS: <per item of the level: id, title, check, and its spec or ticket path when the row came from one;
`notes.md` names the tickets dir>
POINTERS: <per repository whose run branch moved: the diff <base>..<tip> of go-on/<run>/run; outside git, the
artifact paths and the receipts instead>
RULES: <paths of the project's rule files>

Find where the work drifts from GOAL or from an item's criterion: something missing, something added that nobody
asked for, a criterion met only in letter. List only what you can show, by quoting the line.
Reply with this JSON and nothing else:
{"level": <n>, "result": "on track"|"drift", "drifts": [{"line": "<the goal line or criterion quoted>",
 "class": "blocking|related|unrelated", "files": ["<path>"]}]}
```

The base is the latest tip noted for that repository (start step 5 or any dependency level note), and the tip is the
run branch's tip now. Classes are rule 11's: `blocking` when the goal cannot be met without fixing it.

## Reply

A reply outside the shape is rerun once: ask the same checker again with `SendMessage`, not a new agent. Off shape
again: `ask --level <n>` the user, naming the dependency level; `go_on.py` holds every item until it is answered. On the
answer (go on, or stop the run), `note <run> --text "dependency level <n> checked by the user at <tip per repo>"`: that
note counts as checked. No second checker, no review loop. An answered ask on a level with no result note yet: write
that note now, before anything else.

## After

- `on track`: `note <run> --text "dependency level <n> on track at <tip per repo>"`, nothing to the user, go on.
- `drift`, by rule 11:
  - `blocking`: `ask --level <n>` whether to widen or change the scope; `go_on.py` holds every item until it is
    answered.
  - `related`: search the tracker, draft the ticket or link the duplicate, send it as `ask --kind confirmation`,
    create it only on yes, and carry on. `next` holds the final check while it is open: once it is all that is left,
    ask it again, saying that the run's end waits on it.
  - `unrelated`: `note` it on no item, so it reaches the report's notes line and nowhere else.
- Then mark the dependency level checked. With no `blocking` entry: `note <run> --text "dependency level <n> drift
  noted at <tip per repo>"`. With one: no result note while its ask is open; on the user's answer, `note <run> --text
  "dependency level <n> checked by the user at <tip per repo>"`.
