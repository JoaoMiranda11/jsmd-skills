# `orchestrate config`

`orchestrate` `## config` runs this: create or change a profile.

## Steps

1. Ask `templates/profile-questions.md` (this mod's folder) in its order, one question per message, or in rounds
   when `conduct.questions` is `rounds`, each with its options and a free answer. A free answer to a closed
   question is taken as one of its options, or asked again. A profile stores only what differs from the map.
2. To change a profile, start from `roles.py profile show <name>` and ask only what the user wants changed; the
   profile written is the whole object, with its other keys kept.
3. `roles.py profile try <name>` with the profile on stdin. Not `ok`: say the errors and ask again the questions
   they touch. `ok`: show the profile as JSON and, per level, what its `levels` change from `roles.py list` without
   a profile; wait for a yes.
4. Write it with `scripts/config.py set mods.roles.settings.profiles.<name> '<json>'` (the skill's folder), then
   run `roles.py check`. It fails on this profile: put the old value back (`set` it, or `unset` a new profile)
   and say why; it fails only on others: keep this one and say which others to fix.
