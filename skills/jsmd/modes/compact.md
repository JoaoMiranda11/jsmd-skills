# compact

Produces the block a harness compaction keeps, so this same work continues on a clean context.

## Steps

1. Read this conversation. A continuation the user already named is settled: the words after `/jsmd compact`,
   or the message that asked for the compaction. Do not ask it again.
2. Extract only what would change the next stretch:
   - Unfinished goals, in the user's words.
   - Decisions already made, as pointers (path, commit, ticket, URL).
   - Constraints the next stretch must respect.
   - Where the work stopped: branch, files, sha, when the chat states them.
   - Checks this chat actually ran, each as command and result. One you did not see is unverified.
   - The open choice, when the chat stopped on one.
3. Ask only a fork that would change the block. At most three questions, in one turn, even when `questions`
   is `one`. No fork left: skip this step.
   - Use the harness's question tool when it offers choices. Otherwise number the options in the message.
   - At most three options, each a distinct continuation from the chat. The first is the one you recommend.
     Two options that continue the same way are one. A single real option is not a question: take it and say
     so in Continue.
   - The user may type a different answer. Keep a typed answer in their words; it replaces the options. When
     the tool already accepts a typed answer, do not add an option for it. Without that tool, end the
     question with "or type another answer."
   - A fork that appears only in an answer is not a further question. Put it under Open.
   - A chat that stopped on "fix the delay or add a log first" is one question with those two options. A chat
     the user already pointed at the delay fix is no question.
4. Write the block and end the reply on it. One line before it: run the harness compact now, and when the
   tool takes a focus, pass the block and keep the block verbatim. Do not call the compact tool yourself.
   - Fill it from the extract and the answers. Omit an empty bullet. Use only the headings below.
   - Continue is one line, the user's words for the next stretch. Nothing unfinished: say so, and Next is none.
   - A line that only retells a turn is cut. A rejected approach stays only when an answer says it still
     matters, as one line under Constraints.
   - A credential the next stretch needs is the env var name.
   - When most of this chat is one failed attempt the user has moved past, add one line before the block:
     rewinding to before it (`/rewind`, or Esc twice) and asking again with what it taught keeps a cleaner
     context than a summary. Keep what it taught as one line under Constraints, even with no answer asking.

```markdown
# Compact

## Continue
<one line>

## Keep
- Decisions:
- Constraints:
- State:
- Verified:
- Open:

## Dropped
<one line: what this cut leaves out>

## Next
<one action>
```

5. The block is at most 40 lines. Past that, cut Dropped first, then the oldest Verified lines, and end
   Dropped with how many lines were cut.

## Stop when

The block is the end of the reply, and every question asked was answered, or there was nothing to ask.

## Pitfalls

- Do not ask the user to confirm the block. A wrong line is corrected by running this mode again.
- Do not start the action under Next. It waits until after the compact.

Next: none.
