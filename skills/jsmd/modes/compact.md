# compact

Produces the summary a harness compaction keeps, so this same work continues on a clean context.

## Steps

1. Read this conversation. A continuation the user already named is settled: the words after `/jsmd compact`,
   or the message that asked for the compaction. Do not ask it again.
2. Extract only what would change the next stretch, and map each to its section of the summary:
   - Unfinished goals, in the user's words: one Objective each.
   - Decisions already made, as pointers (path, PR, ticket, URL): Decisions.
   - Constraints the next stretch must respect, and checks this chat actually ran, each as command and result
     (one you did not see is unverified): Facts.
   - Where the work stopped, when the chat states it: a Facts line on the branch and files, with `in flight
     <branch>`. Drop the sha; the status points to the branch head.
   - The open choice, when the chat stopped on one, and the next action: Open.
   - A rejected approach that still matters: the Tried and failed bullet.
3. Ask only a fork that would change the summary. At most three questions, in one turn, even when `questions`
   is `one`. No fork left: skip this step.
   - Use the harness's question tool when it offers choices. Otherwise number the options in the message.
   - At most three options, each a distinct continuation from the chat. The first is the one you recommend.
     Two options that continue the same way are one. A single real option is not a question: take it and say
     so in Objective.
   - The user may type a different answer. Keep a typed answer in their words; it replaces the options. When
     the tool already accepts a typed answer, do not add an option for it. Without that tool, end the
     question with "or type another answer."
   - A fork that appears only in an answer is not a further question. Put it under Open.
   - A chat that stopped on "fix the delay or add a log first" is one question with those two options. A chat
     the user already pointed at the delay fix is no question.
4. Write the summary and end the reply on it. One line before it: run the harness compact now, and when the
   tool takes a focus, pass the summary and keep it verbatim. Do not call the compact tool yourself.
   - Fill `templates/summary.md` § Format from the extract and the answers, one block per objective, with
     only the template's headings. Omit an empty bullet, except Tried and failed, which says `none`.
   - Nothing unfinished: say so in Objective, and Open has no next action.
   - Original names the session transcript when the harness exposes its path, else `unavailable`; that is normal,
     do not ask for a path.
   - A line that only retells a turn is cut. A credential the next stretch needs is the env var name.
5. All blocks together are at most 40 lines. Past that, cut the oldest Facts lines first and add the
   `- Cut: <N> older Facts lines` bullet just before Tried and failed.

## Stop when

The summary is the end of the reply, and every question asked was answered, or there was nothing to ask.

## Pitfalls

- Do not ask the user to confirm the summary. A wrong line is corrected by running this mode again.
- Do not start the next action under Open. It waits until after the compact.

Next: none.
