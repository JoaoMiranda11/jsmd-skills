# jsmd-skills: rules for agents editing this repo

One skill, `skills/jsmd/`, with a router (`SKILL.md`) and one file per mode (`modes/<mode>.md`).
`refs/` records where the ideas came from; it holds no third-party code.

## Writing a mode file

- English. Imperative, addressed to the agent running the mode ("Ask...", "Stop when...").
- Shape: `# <mode>`, one line on what it produces, then `## Steps` (numbered), `## Stop when`, and only if needed
  `## Pitfalls`. A mode with verbs (`/jsmd todo add`) has one section per verb, in place of `## Steps` or beside
  it; verbs of one line each may share a table in one section. Move long formats to `templates/` and point to them.
- A verb's procedure may move to `templates/` too, with a pointer left in the mode. Every template keeps the
  mode's limits: at most 120 lines and no `Next:` line (the mode has it). Only a checklist the mode reads by
  section, such as `security-review.md`, may run longer.
- At most 120 lines, and prose lines at most 120 columns (a table row may run longer); a short mode is fine. Every
  line must change what the agent does: delete a line, and if behaviour would not change, leave it deleted. No
  motivation paragraphs, no restating the router's shared rules.
- End with a `Next:` line naming the next mode, or `Next: none.`; never start it.
- Examples only where the rule is ambiguous without one. Keep them generic: no real companies, products, people,
  hosts, or repositories.

## Originality and licences

- Write from scratch. Do not paste or closely paraphrase text from a reference, even an MIT one.
- Never copy code from refs licensed AGPL, BUSL, Sustainable Use, or source-available (see `refs/REFS.md`).
- When a mode takes an idea from a reference, add the reference to that mode's row in `refs/REFS.md`.

## Versions

- Every change a user of the skill would notice adds a line under `## Unreleased` in `CHANGELOG.md`, in the same
  commit. Tests, evals, refs, and wording-only edits do not.
- A release is the user's call: it renames `Unreleased` to `X.Y.Z (date)`, opens a new empty `Unreleased`, sets
  `version` in `.claude-plugin/plugin.json` to `X.Y.Z` (plugin users update only when it changes), and
  tags `vX.Y.Z` on `main` after the merge. Pushing the tag publishes the GitHub Release: `release.yml` copies
  that version's CHANGELOG section as its notes. Never write release notes by hand.

## Several pull requests at once

- Before two or more open pull requests add lines to a mode file that is within five lines of the cap, land one
  that frees them: a long format moved to `templates/`. A pull request never drops an instruction to fit.
- Each pull request adds its own `CHANGELOG.md` line. The one that merges second is replayed on `main` first, as
  one commit, keeping both entries; so is a pull request stacked on another, once its parent is squashed.

## Backlog

- Pending work for this repo is in `.jsmd/TODO.md`, read and changed only through `/jsmd backlog`.
- The folder is git-ignored and exists only in the main checkout; `skills/jsmd/scripts/config.py backlog` prints
  its path, also from a worktree. Never commit it.

## Scripts

- Python 3.10+, standard library only, one file each, `--help` that explains usage.
- Open a script with `__doc__ = """..."""`, an assignment: `python3 -OO` drops a docstring, and `--help` prints it.
- Tests in `tests/`, run with `python3 -m pytest -q`.
