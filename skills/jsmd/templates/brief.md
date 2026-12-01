# Brief

The screen `brief` shows. At most about 40 lines. Every fact ends with `· <source link> @ <HH:MM or YYYY-MM-DD HH:MM
read>`; a section with nothing in it says `none`.

```text
Brief <id> · <title> · read <YYYY-MM-DD HH:MM>

Ask:        <the ask, quoted from its source> · asked by <who> · due <date or none> · <source @ time>
State:      tracker <status> · PRs <link: state, checks, reviews> · todo <state from todo.py> · <source @ time>
Decisions:  <decision> · <where it was made @ time>
Open:       <question> · raised in <source @ time> · (to confirm: <who can answer>)
People:     owner <who> · reviewer <who> · waiting on <who> · each with <source>
Timeline:   <YYYY-MM-DD> <event> · <source>        (5 to 8 lines, newest last)
Conflicts:  <source A> says <X>; <source B> says <Y>
Not read:   <source>: <unavailable: reason | skipped: over the limit>
```

## Gatherer brief

Start a subagent with this, filled in. It returns the screen above and nothing else.

```text
Build a brief for <id>. Use only these sources and tools: <the routine.sources entries, with how to call each>.

1. Read the item in its tracker: description, comments, links (hop 1).
2. Follow what it links to: PRs (description, reviews, checks), chat threads, documents (hop 2). Go no further.
   Also search open PRs by the item's id, bots' PRs included; one the item does not link goes under Conflicts.
3. Read at most 10 documents in all. For a long thread keep only its last decision and its open questions.
4. Do not read code.
5. Name a person only with a source: the tracker's assignee, a request that names them, or a reviewer listed on a
   PR. Otherwise write (to confirm: owner).
6. A source that fails goes under Not read with the reason. Never report it as empty.
7. Where two sources disagree, write both under Conflicts; do not pick one.

Reply with the screen in the layout below, filled in, and no other text:
<the layout above>
```
