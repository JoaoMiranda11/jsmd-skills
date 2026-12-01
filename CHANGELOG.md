# Changelog

Versions follow [SemVer](https://semver.org). While the version is 0.x, a minor release may change how a mode
behaves. Each release is tagged `vX.Y.Z` on `main`, and the tag publishes a
[GitHub Release](https://github.com/JoaoMiranda11/jsmd-skills/releases) with the same notes.

## Unreleased

### Added

- `lead` mode: plans the day (and the week on its first working day), opens one agent session per task, then
  relays between the user and the sessions, keeping only each task's state. Writes to trackers, chat, and mail
  go through a subagent after the user's yes. A message that opens with the lead's call name and a comma or colon
  starts it, also from a new session's first message: the session-start hook announces the name.
- `lead` settings: the name that calls the lead, the session name template, the commands that open, message,
  list, and close sessions (a Claude Code background session in its own worktree by default), how a session sends its
  report back, the nudges before escalating, and the minutes between check-ins.
- Mods: optional modes shipped in `skills/jsmd/mods/`, in the shape of an extension, turned on by name under
  `mods` in the settings, each with its own settings checked against its `settings.schema.json`.
  `/jsmd config mods` lists and turns them on.
- `taskdocs` mod: one folder per tracker item inside one per epic, with `scope.md`, an append-only `timeline.md`,
  one `plan-vX.Y.Z.md` per plan version, `resume.md`, `evidence/`, and `drafts/`. Local by default. While it is
  on, `grill`, `spec`, `implement`, `handoff`, `todo`, and `comms` also write to the item's folder.
- Each version tag publishes a GitHub Release whose notes are that version's section of this file.

## 0.1.0 (2026-11-30)

First versioned release: the `jsmd` skill with 32 modes, the shared rules, personal settings, and eleven scripts.
The entries below are the changes since the docs site was last checked against the repo (`60b052e`).

### Added

- `backlog` mode: a repo's task files, by default in `.jsmd/`. `TODO.md` holds refined work an agent can pick
  up, `SUPPORT.md` tracker work, `REQUIRE-ACTIONS.md` actions only the user can do, and `IDEAS.md` unrefined
  ideas. Verbs: `add`, `need`, `refine`, `move`, `pick`, `done`, `review`.
- `backlog` settings: the folder, the file names, and whether the files are committed or kept local, with
  per-folder overrides. `config.py backlog` prints the paths in effect.
- `conduct` settings: what to do in recurring situations (where questions for others go, who drafts a message
  about another session's item, whether a relayed fact is verified first), plus free-form rules.
  `/jsmd config conduct` sets them.
- `git.commit.id: scope`, for repos that write the ticket id as the commit scope (`fix(ABC-12): ...`).

### Changed

- Modes end on their result. `brief`, `todo start`, `implement`, `routine end`, `pr`, and `watch close` no longer
  offer another mode or message after it; the next mode stays in each file's `Next:` line. `routine end` no
  longer offers `drift` on the last working day of the week.
- `review` accepts uncommitted work: it diffs the working tree against the base and reports
  `working tree, not pinned`. Its base is the one the `git` settings name, else the remote's default branch.
- `config.py branch` prints the base when no branch pattern is set, and a linked worktree inherits the settings
  scoped to its repo with `only_in`.

### Fixed

- `drift`: `**/` in a Source of truth glob also matches no folder, so `app/**/x.py` covers `app/x.py`.
- `SKILL.md` lists `aimem.py`, the `day` and `brief` templates, and the investigator subagent.
