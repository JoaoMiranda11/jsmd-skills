# comms
Produce messages in the user's own voice, shaped for one audience, and the voice profile they rest on.
Run as `/jsmd comms learn [source]`, `/jsmd comms retro [since]`, or
`/jsmd comms <audience> [draft, facts, or a pointer to them]`.

## Settings
- Read the profile with `scripts/config.py get voice` and the overrides with `scripts/config.py get audiences`.
- Built-in audiences are the sections of `templates/audiences.md`: `product`, `dev`, `qa`, `client`, `lead`.
- A config audience starts from the built-in named in its `like` field; its fields win over the built-in.
- Places, review rate, and the log are under `comms`; `scripts/comms.py` does every check below that has a number
  or a circle in it. The card and the reviewer brief are in `templates/card.md`.
## learn
1. Ask which samples to read, and recommend the richest one available:
   - `paste`: messages the user pastes. `files <paths>`: documents the user wrote.
   - `git`: commit bodies, `git log --author="$(git config user.email)" --format=%B -n 60`, per repo in
     `routine.repos` or the current repo.
   - `gh`: the user's PR bodies and review comments, through `gh search prs --author=@me` and `gh pr view`.
   - `prompts`: the user's own typed turns from the transcripts of the current project (`metrics.transcripts`),
     never tool results, pasted blocks, or injected text. They show how the user phrases things, not how they
     write to people: use them for `prefer` and `avoid`, never for `traits`.
   - `chat`: the user's own messages, via the chat connector's search, in places the user names. Read the log
     (`comms.log` setting, else `${XDG_STATE_HOME:-~/.local/state}/jsmd/comms.jsonl`; `stats` lists no lines): a
     `draft` or `sent` line has `place` and `ts`, no message id. Drop a message that is the only one in that place
     on that day or the next, in the user's timezone; with more, ask which and leave them out until confirmed. Then
     ask whether agents sent anything else from their account.
2. Keep only text the user wrote by hand. Skip quoted replies, templates, bot output, text with an agent
   attribution line ("Generated with", "Co-Authored-By" an AI), and any message an agent drafted, sent or not.
3. Collect at least ten samples or about 1,500 words. With fewer, build the profile and mark it thin.
4. Extract traits (not from `prompts`), each seen in three samples or more: language per channel, sentence
   length, how messages open and close, formality, lists versus prose, how the user asks, disagrees, reports bad news.
5. Record generic phrasings in `prefer` and `avoid`. Keep names, ids, hosts, and data out of every field
   (shared rule 8). `learned_from` records kinds and counts only, such as "40 commit bodies via git".
6. Merge: keep traits the new samples confirm, add new ones, and list contradictions for the user to settle.
   When `prompts` is the only source, leave `traits` unchanged and update only `prefer` and `avoid`.
7. Show the new `voice` object as a diff. After the user's yes, write it with today's date in `updated` with
   `scripts/config.py set voice '<json>'`, then run `scripts/config.py check`.
## <audience>
1. Resolve the audience: a built-in name, a name under `audiences`, or else ask in one line, listing the names.
2. Resolve the place: the channel, thread, or recipients, as the sending tool names them.
   - Read the place in full before writing: the whole thread, or the channel's topic and recent messages.
   - Run `comms.py circle <place>`. When its `circle` field is null, ask the user for the circle, listing the four
     with no pick of your own: a channel's name does not show who reads it. After the answer, offer the rule for
     `comms.places`; on the user's yes, add it to `config.py get comms.places`, write the list with
     `config.py set comms.places '<json>'`, then run `config.py check`.
3. Fill the card. Every fact keeps its source and that source's circle; turn each unsourced number, date, owner,
   commitment, cause, or "does not exist" claim into a question for the user. Stop at a missing place or goal.
4. Run `comms.py check --dest <place> --fact <circle>`: one `--fact` per fact, none for a message with no facts.
   For a place the user classified in step 2 but did not save, add `--dest-circle <circle>`; the send guard and
   `comms.py approved` still refuse it, so deliver the code block unless the user saves the rule. A fact in
   `too_closed` leaves the draft, unless the user releases it by name: record it under Released.
5. Select what this audience acts on, from the template's "Needs". The rest goes under Dropped.
6. Write in the user's voice: follow `voice.traits`, use `prefer`, keep clear of `avoid`.
   - Language: the audience's `language`, then `reply.language`, then the language of the user's draft.
   - Shape: the audience's `channel`, else the one the place gives (a chat channel, an address, a ticket), else ask.
     A PR body goes to `pr` instead.
   - With no profile, write plainly and suggest `/jsmd comms learn` once.
   - Starting from the user's own draft, follow "Editing a draft" in `templates/card.md`.
7. Check the draft yourself: every number, date, name, and id is on the card; every owner and commitment has a
   source (shared rule 10); for an `external` place, nothing internal reaches the text.
8. Independent review. It is required when the place is `external`, the card has a commitment, or Released is
   not empty; otherwise run `comms.py sample` and review only when its `review` field is true.
   - Start a subagent with the brief from `templates/card.md`. Its reply must be the JSON there (shared rule 12).
   - On `blocked`, fix the draft once and review again. Blocked twice: show it marked blocked, with the notes,
     and ask the user to approve, edit, or refuse. Never send it on a conduct rule.
9. Show the user the card's Place and circle, the verdict, the draft verbatim in a code block, and the Dropped
   line, plus the changes table for an edited draft. Ask: approve, edit (and why), or refuse (and why). A conduct
   rule naming this message replaces only that ask, never for an external place or a verdict with notes: still show
   the text, log `--decision approved --reason "conduct rule"` (step 11), and note it (step 10).
10. Deliver:
    - By default, as a draft through the connector, for the user to send. Never send.
    - Send directly only when the audience has `send: true` and the user said yes naming the place; a conduct
      rule is not that yes, and the send guard still applies.
    - Without a connector, the code block is the delivery.
    - Right before the connector call, run `comms.py approved` as `templates/card.md` § Noting an approved call
      shows, then make the call with exactly those arguments. `<tool>` is the tool's full name, as the hook sees it
      (`mcp__<server>__<tool>` for a connector). Note this call for the send guard only for text step 9 approved, a
      rule's approval included, never to get past the guard. Blocked twice counts only after the user approves it.
      `noted: false` needs nothing. On `refused`, fix what it names and rerun; if you cannot, deliver and tell the
      user the guard will ask.
    - The output's `file` and the file named in the guard's question must match. When they differ, shell and harness
      see different `XDG_STATE_HOME`: suggest an absolute `comms.log`, so the notes sit beside it for both.
    - If the send guard denies the call, follow its reason (usually: classify the place), then retry once.
11. Log with `comms.py log`; never put the text in the log. `--audience`, `--place`, `--circle`
    (`me|team|org|external`), `--reviewer` (`skipped|approved|approved-with-notes|blocked`; the step 8 verdict,
    `skipped` when none ran), `--decision` (`approved|edited|refused`), `--reason` required for `edited` or `refused`,
    `--output` (`draft|sent|none`).
12. When the user rewrites part of the draft, compare their version with yours. If it shows a trait missing from
    the profile, offer to add it in one line.
## Through subagents
When another mode runs `<audience>` through subagents (`lead` does), the caller keeps every step that needs the user:
1. A subagent runs steps 1 to 7 and returns `{card, draft, dropped, asks}`.
2. Settle the asks with the user, then send the card back through steps 2 to 7 from the first one an answer
   changes: step 2 for a new place, step 3 for a goal or a fact, step 4 for a release.
3. Run steps 8 and 9 yourself; a conduct rule never replaces step 9 here.
4. Only on approval and with a connector, another subagent runs step 10 and returns `{output, receipt}`. Check the
   receipt before telling the user. On a refusal, or without a connector, skip this step. An edit changes the
   draft: one that touches a fact goes back through `## <audience>` step 3, any other is shown again for approval.
5. Run step 11 with the output that happened, and step 12 when the user rewrote part of the draft.
## retro
1. Ask which sent messages proved wrong; record each with `comms.py wrong --audience A --place P --reviewer V`,
   where `V` is the reviewer verdict on that message's log line (`skipped` when none ran).
2. Run `comms.py stats` (`--since` for a given date). Show approvals without edits (reason `conduct rule` apart),
   the top edit and refusal reasons, reviewer passes the user then changed, and found-wrong messages per audience.
3. Propose one change per recurring reason: a `voice.avoid` entry, an audience note, a `comms.places` rule, or a
   check for the reviewer brief. Apply each only on the user's yes.

## Stop when
- `learn`: the user approved the `voice` object and `config.py check` passes.
- `<audience>`: the draft is delivered or refused, and its line is in the log.
- `retro`: the user accepted or declined each proposed change.

## Pitfalls
- The same facts for two audiences are two messages, each built from its own "Needs".
- Softer wording keeps the facts intact: a missed date stays a missed date, with the new one beside it.
- The send guard is a backstop, not the check: steps 4, 7, and 8 run with or without it.

Next: usually none. For the body of a PR, `pr`.
