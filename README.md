# joao-skills

One skill for coding agents, with modes for the whole loop: shape an idea, spec it, slice it, build it, review it,
ship it, and learn from it. It also covers grounded answers, durable memory, quiet command output, codebase
onboarding guides, and incident investigation.

It works with any agent that reads [Agent Skills](https://agentskills.io) (`SKILL.md` folders), such as Claude Code
and Codex.

## Install

Copy or symlink `skills/joao` into your agent's skills directory:

```bash
git clone https://github.com/JoaoMiranda11/joao-skills
ln -s "$PWD/joao-skills/skills/joao" ~/.claude/skills/joao   # Claude Code
ln -s "$PWD/joao-skills/skills/joao" ~/.codex/skills/joao    # Codex
```

## Use

Name a mode, or describe the task and let the agent pick one:

```text
/joao grill          interview me about this plan until nothing is open
/joao spec           write down what we decided
/joao tickets        split the spec into vertical slices
/joao implement      build ticket 03
/joao review         rate the change on 5 risk axes, recommend a rigor level 1–5, then review
/joao pr             write the PR body
/joao cite           answer with quotes I can check
/joao guide          write an onboarding guide for this repo
/joao routine start  plan today from trackers, PRs, calendar and yesterday's notes
```

| Group | Modes |
|---|---|
| Plan | `grill`, `wayfind`, `spec`, `tickets` |
| Build and ship | `implement`, `review`, `pr`, `triage` |
| Improve | `retro`, `write` |
| Move and remember | `handoff`, `memory`, `routine` (start and end the day, personal priorities) |
| Learn and read | `teach`, `guide`, `explain`, `focus` |
| Evidence | `cite`, `investigate`, `quiet` |

`skills/joao/SKILL.md` routes to one file per mode in `skills/joao/modes/` and holds the rules every mode shares.
The two scripts in `skills/joao/scripts/` need only Python 3.10+.

## Design

See [docs/DESIGN.md](docs/DESIGN.md): why one skill, the shared rules, and what was left out on purpose.

## Credits

Written from scratch, with ideas from the projects in [refs/REFS.md](refs/REFS.md). The planning chain owes most to
[mattpocock/skills](https://github.com/mattpocock/skills) (MIT). No third-party code is included. `refs/fetch.sh`
clones the references at the commits that were studied, into the gitignored `refs/src/`.

## Licence

MIT.
