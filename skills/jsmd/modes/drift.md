# drift

Finds docs that changes in production may have made stale, and proposes each edit for the user to accept: which
commits touched what a doc depends on, the stale passage, and the new text. Run as `/jsmd drift [since YYYY-MM-DD]`.

## Steps

1. Run `scripts/deployed.py ref <repo> --fetch` for each repo under `deployed.repos` (shared rule 3), then
   `scripts/drift.py`, with `--since` when the user gave a date.
   - On `refused:`, relay it. Missing `drift.docs` or `deployed.repos`: ask for the folders or repos and offer to
     add them to the settings.
   - Docs that live on a branch of another repo (a site): use a `{repo, ref, dir}` entry, not a worktree. Run
     `git fetch` in that repo first; drift.py reads the ref as the clone has it.
2. Show the summary: the period, each repo's deployed sha and commit count, then four counts: docs touched,
   undocumented commits, docs without a Source of truth section, unparsed bullets.
   - List each `unparsed` bullet with its doc, and offer to rewrite it as a glob without spaces (`?` or `*` for
     each space).
   - A doc whose label is a key of `git` has no file on disk: read it with `git -C <git.repo> show
     <git.ref>:<git.path>`, and never run a tool on, or edit, a path made from its label.
3. For each touched doc, strong links first:
   - Read the doc, and read the matched files at the deployed sha the summary gave for that repo
     (`scripts/deployed.py show --sha <sha>`, shared rule 3). A file the commits deleted makes `show` refuse it:
     that refusal is the evidence that the doc's passage about it describes code that no longer runs. A name that
     holds U+FFFD (`�`) may not be the file's own, whether `show` refuses it or not: say that this file was not read,
     and when no matched file of the doc could be read, say "not checked".
   - Find the passage the change contradicts or leaves incomplete. Cite it as `path:line`, located with
     `scripts/find_quote.py`. For a doc in `git`, save the `git show` output to a file in the system temp dir,
     run find_quote.py on that file, and cite it as `<doc label>:<line>`.
   - Propose the edit as a diff: the passage, the new text, and the commit that justifies it.
   - When the change leaves the doc true, say "still accurate" in one line and move on.
   - Weak links: say the link is only the doc's name in a subject; check before proposing anything.
4. Apply edits one doc at a time, each on the user's yes. Never touch a doc without one.
   - A doc in `git`: hand the accepted edit to the user as a unified diff against `<git.path>` on `<git.ref>`.
5. List the undocumented commits by repo, one line each. Ask whether any needs a doc; an onboarding doc goes to
   `guide`; any other new doc is plain work, no mode.
6. For each doc without a Source of truth section, offer to add one. Infer the paths from what the doc describes,
   mark each `(inferred)`, and let the user correct them before writing. A doc in `git` gets the section, and an
   accepted rewrite of an unparsed bullet, as a diff, as in step 4.
   - On a page that gets rendered, wrap the section in a comment so readers never see it: `<!--` / `-->` in .md,
     `{/*` / `*/}` in .mdx, each marker on its own line. In .mdx, write globs without `*/`; `*` already crosses
     folders.
   - A doc with no code behind it (a manual list, a diagram of another team's system): add the heading with no
     bullets, so later runs stop asking.

## Stop when

Every touched doc has a proposal, "still accurate", or "not checked", the user answered each, and the undocumented
commits and missing sections were offered.

## Pitfalls

- A commit touching a doc's paths does not make the doc wrong. Propose an edit only for a passage the change
  contradicts.
- A doc's claims about behaviour come from the deployed ref, not from a branch the user is working on. A change not
  yet deployed does not count, even when it is merged into another branch.
- Globs are broad: `*` also crosses folders. When a doc keeps matching unrelated commits, suggest narrowing its
  Source of truth.

Next: none.
