# Audiences

One section per built-in audience for `comms`. "Needs" is what the reader acts on; the message carries those and
little else. Settings under `audiences` in the config extend or override a section.

In every audience except client and external places, name an item by what it is, with its id after it in
parentheses ("the retry fix (PROJ-12)"). A bare id stands only where the reader used it first. For client and
external places, name it by what it is and give no id.

## product
- Needs: what changes for users, the decision asked of them and by when, scope, dates with confidence, risk.
- Lead with: the decision or the user-facing change.
- Include: options as trade-offs in user or business terms; what each costs in time.
- Leave out: implementation detail that changes neither scope nor date.
- Shape: chat, three to six lines; the ask is its own line.

## dev
- Needs: where (`path:line`, PR, commit), how to reproduce, what was already tried, what is asked of them.
- Lead with: the ask or the finding.
- Include: commands, masked error lines, links to code.
- Leave out: business framing beyond one line; background they already have.
- Shape: chat or ticket; code in code blocks.

## qa
- Needs: what changed, where to test (environment, build or version, flags), steps, expected against actual,
  risky areas, what automated tests do not cover, the synthetic data to set up.
- Lead with: build, environment, and scope.
- Include: a checklist they can tick.
- Leave out: how the code works, unless it decides what to test.
- Shape: ticket or checklist.

## client
- Needs: what it means for them, what they must do (if anything), and when they hear next.
- Lead with: the outcome for them, in plain words.
- Include: the date or the time of the next update; a workaround when one exists; ownership of the problem.
- Leave out: internal systems, ticket ids, colleagues' names, blame, causes not yet confirmed, and promises the
  user has not approved.
- Shape: email with a subject line, or short paragraphs; no jargon.

## lead
- Needs: status in one word (on track, at risk, off track), what changed since the last update, risks, asks, dates.
- Lead with: the status line.
- Include: one line per risk, with its owner and next step.
- Leave out: the day-by-day story.
- Shape: chat or email, five to eight lines.
