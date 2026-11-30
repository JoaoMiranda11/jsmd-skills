# comms
Produce messages in the user's own voice, shaped for one audience, and the voice profile they rest on.
Run as `/joao comms learn [source]` or `/joao comms <audience> [draft, facts, or a pointer to them]`.

## Settings
- Read the profile with `scripts/config.py get voice` and the overrides with `scripts/config.py get audiences`.
- Built-in audiences are the sections of `templates/audiences.md`: `product`, `dev`, `qa`, `client`, `lead`.
- A config audience starts from the built-in named in its `like` field; its fields win over the built-in.

## learn
1. Ask which samples to read, and recommend the richest one available:
   - `paste`: messages the user pastes.
   - `git`: commit bodies, `git log --author="$(git config user.email)" --format=%B -n 60`, per repo in
     `routine.repos` or the current repo.
   - `gh`: the user's PR bodies and review comments, through `gh search prs --author=@me` and `gh pr view`.
   - `files <paths>`: documents the user wrote.
2. Keep only text the user wrote by hand. Skip:
   - quoted replies and templates;
   - bot output;
   - text with an agent attribution line ("Generated with", "Co-Authored-By" an AI).
3. Collect at least ten samples or about 1,500 words. With fewer, build the profile and mark it thin.
4. Extract observable traits, each seen in three samples or more:
   - language per channel;
   - sentence length;
   - how messages open and close;
   - formality;
   - lists versus prose;
   - how the user asks, disagrees, and reports bad news.
5. Record generic phrasings in `prefer` and `avoid`. Keep names, ids, hosts, and data out of every field
   (shared rule 8). `learned_from` records kinds and counts only, such as "40 commit bodies via git".
6. Merge with the existing profile:
   - keep the traits the new samples confirm;
   - add the new ones;
   - list the traits the samples contradict, for the user to settle.
7. Show the new `voice` object as a diff. After the user's yes, write it with today's date in `updated`, then
   run `scripts/config.py check`.

## <audience>
1. Resolve the audience: a built-in name, a name under `audiences`, or else ask in one line, listing the names.
2. Collect the facts from the user's draft, the conversation, or the tickets, PRs, and logs the user points to.
   - Every fact keeps its source.
   - Turn each unsourced number, date, or cause into a question for the user.
3. Select what this audience acts on, from the template's "Needs". List what you dropped in one line under the
   draft.
4. Write in the user's voice: follow `voice.traits`, use `prefer`, keep clear of `avoid`.
   - Language: the audience's `language`, then `reply.language`, then the language of the user's draft.
   - With no profile, write plainly and suggest `/joao comms learn` once.
5. Fit the channel: the audience's `channel`, else ask. A PR body goes to `pr` instead.
6. Check the draft before showing it:
   - Every number, date, name, and id comes from step 2.
   - Every owner and commitment has a source (shared rule 10).
   - For `client` and any audience that starts from it, nothing internal reaches the text: systems, ids,
     colleagues, or causes still unconfirmed.
7. Show the draft in a code block, ready to paste, followed by the dropped line. Sending it through a connector
   waits for the user's explicit yes, with the channel and recipient named (shared rule 7).
8. When the user rewrites part of the draft, compare their version with yours. If it shows a trait missing from
   the profile, offer to add it in one line.

## Stop when
- `learn`: the user approved the `voice` object and `config.py check` passes.
- `<audience>`: the user accepted the draft or took it to edit.

## Pitfalls
- The same facts for two audiences are two messages, each built from its own "Needs".
- Softer wording keeps the facts intact: a missed date stays a missed date, with the new one beside it.
- A profile learned from agent-written text teaches the agent its own voice; step 2 exists for that.

Next: usually none. For the body of a PR, `pr`.
