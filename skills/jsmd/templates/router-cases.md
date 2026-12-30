# Router cases

What `SKILL.md` § Routing needs only in some cases. Read the section it names.

## Mods and extensions

- A mod is an optional mode, or only rules, in this skill's `mods/<name>/` folder, in the shape of an extension, that
  the user turned on under `mods` in the settings; an extension is a folder of their own. `mods/remote/` holds only
  rules, on only in a session opened through Remote Control. `mods/roles/` holds rules, the role map `roles.json`, its
  `prompts/`, and the mode `orchestrate`.
- Mod and extension modes join the router's table. Read one from the file path its row prints. Never start one
  unasked, even when it is the only fit: on a request to execute, ask the four-option question of the never-unasked
  tier; otherwise suggest it in one line.
- A mod or extension mode resolves `scripts/` and `templates/` against its own folder, unless it names this
  skill's.
- Mod and extension rules apply to every mode, or only to the modes a rule names, on top of the shared rules.
  Where one would loosen a shared rule, the shared rule wins.
- A template `config.py modes` lists as replaced: fill the replacement instead of the file in `templates/`. A
  field the mode's steps write or read keeps its name; when the replacement lacks one, say so and use the field.
- Relay each `jsmd extension skipped:` line to the user once, in one line.

## Call

A message that opens with the call name names the mode the `Call:` line of `config.py modes` gives: `lead`,
`orchestrate`, or `orchestrate auto`; with no `Call:` line, a message opening with the name the session announced names
`lead`. The call is the user naming that mode, so the never-unasked tier does not hold it back.

When the `Call:` line names `orchestrate` or `orchestrate auto`, first run the `roles.py check` it names (it counts as
the roles mod's check for the session): on an error, show it and take `lead`, saying the role map failed its check; only
on `ok` read the orchestrate file. Say in one line the mode and argument the call took, and why when it fell to `lead`.
`/jsmd lead` typed by the user still runs `lead`.

## After a mode

A message right after a mode ended that asks to build or carry out what the mode decided ("start building it")
counts as asking what comes next, when that mode's `Next:` names a mode. Do any plain part of the message first,
then route the `Next:` mode by its tier, with its arguments, and end the reply; where `Next:` offers two modes, the
router's table decides. A mode's own closing report still names the next mode only as a fact, never as an offer.

After a mode whose `Next:` gives none for the case that ran (`Next: none.`, or a none inside a condition such as
"in `grill challenge`, none"), or once the user declined that suggestion in this session, handle the message as
plain work.

The main chain is `grill → spec → tickets → implement → pr → watch → validate → retro`; `implement` runs `review` in
its step 7, so `pr` follows it directly. When the ticket names an environment for acceptance before the merge,
`validate` runs there, before `pr`'s merge and `watch`.

## Four options

The question a request to execute gets when its mode is never started unasked offers four options: a) type
`/jsmd <mode> <args>`, with the arguments filled in; b) make an exception: do it without the mode, as plain work;
c) delegate it to another agent, asking which one; d) cancel. A plain yes to it picks a), which is not a start: say
the user types it. Answer b) runs no mode, c) hands the plain task to the agent the user names without writing it
yourself, and d) ends with nothing written.

## Roles mod

The roles mod is on when `config.py modes` prints an `orchestrate` row whose file is this skill's
`mods/roles/modes/orchestrate.md`, and `roles.py check` passed (once per session, as `mods/roles/rules.md` asks; on
an error, work as if the mod were off). With it on, `orchestrate go` (several items) or `orchestrate <item>` (one
item) can carry an item from `tickets` to delivery in place of `implement → pr → watch`; the user chooses, and types
it as any mod mode.
