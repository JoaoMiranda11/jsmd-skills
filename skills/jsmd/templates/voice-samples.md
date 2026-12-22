# Voice samples

The sources `modes/comms.md` `learn` step 1 offers, and how to read each.

- `paste`: messages the user pastes. `files <paths>`: documents the user wrote.
- `git`: commit bodies, `git log --author="$(git config user.email)" --format=%B -n 60`, per repo in `routine.repos`
  or the current repo.
- `gh`: the user's PR bodies and review comments, through `gh search prs --author=@me` and `gh pr view`.
- `prompts`: the user's own typed turns from the transcripts of the current project (`metrics.transcripts`), never
  tool results, pasted blocks, or injected text. They show how the user phrases things, not how they write to
  people: use them for `prefer` and `avoid`, never for `traits`.
- `chat`: the user's own messages, via the chat connector's search, in places the user names. Read the log
  (`comms.log` setting, else `${XDG_STATE_HOME:-~/.local/state}/jsmd/comms.jsonl`; `stats` lists no lines): a
  `draft` or `sent` line has `place` and `ts`, no message id. Drop a message that is the only one in that place on
  that day or the next, in the user's timezone; with more, ask which and leave them out until confirmed. Then ask
  whether agents sent anything else from their account.
