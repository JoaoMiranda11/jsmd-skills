# Artifacts

Where each artifact lives, and what `templates/` holds.

A location the project's AGENTS.md or CLAUDE.md names wins. Otherwise the glossary, decision records, specs and
tickets, and rejected ideas go where `scripts/config.py artifacts` prints: the user's `artifacts` settings, else the
defaults below. With `track: local`, add the printed `pattern` of each path whose `ignored` is `false` to the
printed `exclude` file before the first write there. A path with no `pattern` holds files the repo commits, or a
`!` in the repo's `.gitignore` takes it back (`taken_back`), which no exclude line overrides: ask the user for
another path instead. A name in a mode file, such as
`GLOSSARY.md` or `.out-of-scope/`, means that location.

| Artifact | Default location |
|---|---|
| Glossary | `GLOSSARY.md` at the repo root |
| Decision records | `docs/adr/NNNN-slug.md` |
| Spec and tickets | `docs/specs/<slug>/spec.md` and `docs/specs/<slug>/tickets/NN-slug.md`, or the tracker the project names |
| Rejected ideas | `.out-of-scope/<concept>.md` |
| Backlog | `.jsmd/TODO.md`, `SUPPORT.md`, `REQUIRE-ACTIONS.md`, `IDEAS.md`; `scripts/config.py backlog` prints the paths in effect |
| Memory | `.memory/` at the repo root (see `modes/memory.md`) |
| Onboarding guide | `docs/GUIDE.md`, or `docs/GUIDE-<repo>.md` when it covers several repos |
| Handoff | A file in the system temp dir; the path goes to the user |
| Personal settings | `${XDG_CONFIG_HOME:-~/.config}/jsmd/config.json`, shape in `config.schema.json`; never in a repo |

## Templates

Skeletons the modes fill (spec, ticket, ADR, handoff, PR body, guide, audiences, voice samples, card,
settings, brainstorm, todo, day, week, command table, lead ledger and report line, backlog, brief, security-review
checklist, review levels, review report, review panel, go-on plan review, go-on terms, go-on level check, worker
brief, review recipe, run report and its audit, implement revise, implement reference, implement proof, round summary, number check,
and default branch), the parts only some cases need (router cases, shared rules, implement ticket, implement cases,
review depth, and this file), and `agents/`: `investigator.md`, the subagent `investigate` and `support` hand checks to,
`reader.md`, the review panel's roles and refuters, and `builder.md`, a subagent that changes files.
