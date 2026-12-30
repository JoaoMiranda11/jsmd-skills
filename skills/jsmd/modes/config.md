# config

Produces a valid personal settings file, one section at a time, from the user's answers. `/jsmd config` shows the
sections; `/jsmd config <section>` goes straight to one, such as `/jsmd config git`.

## Steps

1. Read the state.
   - Run `scripts/config.py path` and `scripts/config.py check`.
   - Invalid file: show the errors and fix them with the user first; `set` refuses to write while the file is
     invalid.
2. Without a section, show one table and ask which to set.
   - Columns: section, what it changes, used by, set or not set (`scripts/config.py get <section>`).
   - Take the sections from `config.schema.json`, in its order.
   - Recommend one: the section the user's words point to, otherwise `git` or `reply` when not set.
3. Send a section filled by another mode to that mode, in one line, and stop.
   - `voice`: `/jsmd comms learn`. `routine`, only when it is missing: `/jsmd routine start` builds it; an
     existing one (such as `routine.overview`) is changed here like any other section.
4. Gather evidence before asking, for `git`, from the current repo.
   - Base: `git symbolic-ref --short refs/remotes/origin/HEAD`, and whether a `develop` or similar branch exists.
   - Branch names: `git branch -a --format='%(refname:short)'`; find the shape most of them share.
   - Commits: `git log -30 --format=%s`; count summaries that start with `type:` or `type(scope):`, note where
     ticket ids sit (in the scope as `fix(ABC-12):`, after the prefix, or in a trailer), and the language.
   - Worktrees: `git worktree list`.
   - Repo rules: branch or commit conventions in AGENTS.md, CLAUDE.md, CONTRIBUTING, or the PR template.
   - Not in a repo: skip this step and say the recommendations are generic.
5. Ask one question at a time, or in rounds when the `questions` conduct setting is `rounds`. The orders in steps 6
   to 10 hold either way: a round asks every question in that order whose answer does not depend on another.
   - Each question shows the current value, a recommended answer with its evidence, and the options.
   - Take options and limits from the field's `description` in `config.schema.json`; never offer a value the
     schema refuses.
   - Unclear answer: ask again with an example of the resulting value, such as the branch name it would give.
6. For `git`, ask in this order:
   - Worktrees: `always`, `parallel` (recommended when the user runs agents side by side), or `never`; then
     where they go, only when the default `../{repo}-worktrees/{branch}` does not suit them.
   - Branch pattern, built from the evidence; then the prefix for each work type `implement` uses (`feature`,
     `bugfix`, `spike`) and any other the user names.
   - Commits: `conventional` or `plain`, where the ticket id goes (show the summary each choice gives), and the
     language.
   - Base branch, only when it is not the remote's default.
   - Scope: everywhere, or only under some folders through `overrides` with `only_in`. Recommend an override when
     this repo's evidence differs from the user's other repos or from habits already set.
7. For `conduct`, ask `questions` first and alone, since it changes how the rest are asked; recommend `one` unless
   the user has asked for batched questions before. Then ask the situations in the schema's order, `asks`,
   `drafts`, `relayed`, `offer`, `start`, one at a time or as one round, as the answer to `questions` says.
   - Show each option with what it does, from the field's description, and a free answer: "other: say what to do".
   - Recommend the option the user's past corrections point to; with none, recommend `ask`.
   - For `start`, list the modes its schema accepts that do not start by themselves (the router's first tier) and
     ask which ones a plain request may start. Recommend only the ones the user says they keep having to name;
     with none, recommend leaving it unset. For `offer`, say that `suggest` also silences the session-start line.
   - A free answer becomes a `rules` entry, `when` and `do` in the user's words; read it back in one line. When
     it names a write to a tracker, say it is a standing yes for shared rule 7's own ask only, and that it never
     covers a push, a merge, a delete, or a publish. When it names a message to send, say it covers only step 9's
     ask in `comms`, step 10 still needs its own yes, and it never covers an external place, a verdict with notes, or a
     blocked draft. For either, say a mode's prohibition, confirmation, or worker
     boundary still wins. When it names a push, a merge, a delete, or a publish, say it still asks.
   - Then ask for other situations to add as `rules`, and whether any applies only under some folders (`only_in`).
8. For `backlog`, run `scripts/config.py backlog` first; a file in `other` state is a name already taken here.
   - Folder: `.jsmd` (recommended), the repo root (`.`) only when no file there is `other`, or another folder.
   - File names, only for a name that is taken or that the user dislikes.
   - `track`: `commit`, or `local` (recommended for repos shared with a team or holding tracker ids).
   - Scope: everywhere, or per folder through `overrides` with `only_in`, as for `git`.
9. For `mods`, list each folder in `mods/` with the rows of its `modes.md`, and mark which are on. A folder with
   no `modes.md` adds only rules: show the first sentence of its `rules.md`.
   - Turning one on writes `{}` for it; ask for its settings only when the user wants other values than the
     defaults its `settings.schema.json` describes, asked as step 5 says.
   - Scope: everywhere, or only under some folders with `only_in`, as for `git`.
10. For `artifacts`, run `scripts/config.py artifacts` first; a path that `exists` is already in use here.
   - A location the repo's AGENTS.md or CLAUDE.md names wins: say so, and set only what it leaves out.
   - `track`: `commit`, or `local` (recommended when the repo belongs to a team that has not asked for these files).
   - Paths: keep the defaults unless the user names others; with `local`, recommend one folder for all four:
     `.jsmd/GLOSSARY.md`, `.jsmd/adr`, `.jsmd/specs`, `.jsmd/out-of-scope`. A path the script prints as `tracked`
     holds committed files, and one with `taken_back` is kept in git by the repo's `.gitignore`: never set either
     with `local`.
   - Scope: everywhere, or per folder through `overrides` with `only_in`, as for `git`.
11. Show the change before writing.
   - Show only the changed section, before and after, as JSON.
   - Wait for the user's yes.
12. Write the whole section in one call: `scripts/config.py set <section> '<json>'`; remove with `unset <key>`.
   - Never edit the file by hand: `set` validates the whole file and keeps the file as it was before that write
     as `config.json.bak`. One write per section keeps the user's previous section there.
   - A refused write prints the schema error: fix the value with the user, then retry.
13. Verify.
    - Run `scripts/config.py check`.
    - For `git`, run `scripts/config.py git` and
      `scripts/config.py branch --type feature --id ABC-1 --title "Sample title"`, and show the branch and worktree
      path. Ask whether that is the name they expected.
    - For `conduct`, run `scripts/config.py modes` and show the lines it prints.
    - For `backlog`, run `scripts/config.py backlog` and show the four paths and their states.
    - For `mods`, run `scripts/config.py modes` and show the rows it prints.
    - For `artifacts`, run `scripts/config.py artifacts` and show the four paths, `exists`, `ignored`, `tracked`, and
      `taken_back`.
    - For `reply`, look for the hooks in the harness settings (Claude Code: `~/.claude/settings.json` and the
      repo's `.claude/settings.json` and `.claude/settings.local.json`): a `SessionStart` hook running
      `config.py session`, and for `reply.language` a `UserPromptSubmit` one with `--event prompt`. A `jsmd@...`
      plugin set to `true` under `enabledPlugins` there brings both; `false` in a more specific file (local over
      project over user) overrides that `true`. Point to the README for each one missing; when the plugin is on and
      the settings have the hooks too, say the text arrives twice and the settings ones can go.

## Stop when

- Every section the user picked passes `check`, and they saw the sample output for it.
- The user says stop: report what was written and what was left as it was.

## Pitfalls

- A convention written in the repo wins over the settings. When the evidence shows one, say so and recommend an
  override that matches it, not a global habit that fights it.
- Settings are habits, not actions. Do not create branches or worktrees, rename branches, or run `git config`.
- `set` rewrites the file with two-space indentation; say so the first time, since the user's layout changes.
- Do not fill sections the user did not pick, even with obvious defaults.

Next: `implement` reads `git` when it branches and commits.
