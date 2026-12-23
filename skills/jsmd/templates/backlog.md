# backlog files

Four files in the folder `scripts/config.py backlog` prints. Each one starts with its marker line: that line is how
`config.py` tells this mode's file from a file of the same name kept for something else. Inside a section, file
order is priority order. Items are deleted when done; with `track: commit`, git keeps them once the user commits.

Ids are numbered up and never reused. The marker line of each numbered file holds the next free id; raise it in the
same write that adds an item. A new file starts at `-001` and holds the marker, title, and intro line, plus both
section headings for REQUIRE-ACTIONS; never copy the example items below.

Item text is in the user's language; headings, keys, and markers stay as written here.

## TODO.md

```markdown
<!-- jsmd backlog: todo · next id: T-006 -->
# TODO

Refined project work. An agent takes the first item that is neither blocked nor taken.

## <epic or spec name, optional>

- T-004 · name: <short name> · ticket: docs/specs/<slug>/tickets/02-<slug>.md · next: <first step> · taken: feat/T-004-x
- T-005 · name: <short name> · accept: <starting state, action, visible result> · next: <first step> · blocked: A-002
```

## SUPPORT.md

```markdown
<!-- jsmd backlog: support -->
# Support

Work that comes from a tracker. The tracker owns title, status, priority, and assignee: read them there.

- [ABC-123](<url>) · name: <tracker title when added, for reading only> · next: <first step>
- ABC-130 · name: (to confirm: title) · next: brief ABC-130 · blocked: A-003
```

The second form is for a tracker no source could reach: no link, title to confirm.

## REQUIRE-ACTIONS.md

Written for the user to read without the conversation: every id carries its item's name.

```markdown
<!-- jsmd backlog: actions · next id: A-004 -->
# Require actions

Only you can do these.

## Blocking

- **A-002** <one action, imperative>
  - why: <what fails or waits without it>
  - how: <exact command, screen, or link>
  - unblocks: T-005 (<name>), ABC-130 (<name>) · added: 2026-11-30

## Other

- **A-003** <one action>
  - why: <reason>
  - how: <exact command, screen, or link>
  - added: 2026-11-30
```

## IDEAS.md

```markdown
<!-- jsmd backlog: ideas · next id: I-008 -->
# Ideas

Not refined, not committed. No agent picks these up.

- I-007 · <the idea in one line> · why: <optional> · added: 2026-11-30
```

## Fields

| Key | Files | Value |
|---|---|---|
| name | TODO, SUPPORT | short name; in SUPPORT, a copy the tracker overrides |
| ticket | TODO | path to the ticket file; its criteria count, nothing is copied here |
| spec | TODO | path to the spec section, when there is a spec but no ticket |
| accept | TODO | for an item with no ticket: starting state, action, visible result |
| next | TODO, SUPPORT | one concrete step |
| blocked | TODO, SUPPORT | ids that must finish first: `A-`, `T-`, or tracker ids; an `I-` id is a demoted blocker, for the user to decide |
| taken | TODO, SUPPORT | the branch an agent started it on |
| unblocks | REQUIRE-ACTIONS | the items that wait on this action, each as `id (name)` |
| added | REQUIRE-ACTIONS, IDEAS | `YYYY-MM-DD`; a kept idea gets the review date |

## Ready

An item is refined, and may enter TODO, only when all three hold:
1. Nothing about what to build is undecided.
2. Done is observable: a ticket with criteria, or `accept`.
3. The first step is known: `next`.

Anything else is an idea. A tracker item always enters SUPPORT, ready or not; when it is vague, its `next` is
`brief <id>`.

## Verbs

| Verb | Does |
|---|---|
| (none) | Show the state |
| `add <text or tracker id>` | File one item in the right file |
| `need <action> for <ids>` | Record an action only the user can do, and block what waits on it |
| `refine <I-id>` | Turn an idea into a TODO item, or say which mode it needs first |
| `move <id> <where>` | Reorder an item, or demote a TODO item to IDEAS |
| `pick [todo or support]` | Name the next item an agent should take |
| `done <id>` | Delete the item and release what it blocked |
| `review` | Prune ideas, close finished work, and remind open actions |
