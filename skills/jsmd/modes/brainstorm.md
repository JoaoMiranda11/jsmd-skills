# brainstorm

Produces independent axes, 3 to 5 options on each, and 2 to 3 bundles across them, for `grill` to close; it
recommends nothing.

## Steps

1. Frame the problem.
   - Restate the goal in one line. Record the constraints in `grill`'s words: pins (choices already made),
     boundaries (out of scope), and conditions (if X, then Y). When two conflict, say so at once and ask which wins.
   - Check the code and docs for facts the topic rests on. A fact found there is a pin, not an option.
2. Hold every judgement until the user asks to converge.
   - Only the "Recommend one option" part of shared rule 7 is suspended; the rest of rule 7 holds.
   - Under `focus`, step 8 (cut comparisons) is suspended, and the full list of options counts as asked for under
     step 4.
   - Give no recommendation, ranking, score, or verdict, and no wording or order that reads as one: best first,
     "the obvious choice", "overkill", cons on only some options.
3. Propose the axes and wait.
   - 3 to 5 axes, lettered A, B, C, each with the one decision it covers. A pin is not an axis.
   - Keep them independent: when a choice on one axis forces a choice on another, merge them or cut them another
     way.
   - More than 5 axes, or axes that need sessions of discovery: say the scope is too big for one pass, name
     `wayfind`, and stop.
   - Give no options yet. End the reply on the request to confirm, add, drop, merge, or split the axes: it is a
     decision the user owes, not work the request already covers.
4. Generate the ideas for every confirmed axis before annotating any.
   - 3 to 5 per axis, numbered A1, A2, each a one-line idea.
   - Count mechanisms, not wordings: two options that work the same way are one. When an axis is short of distinct
     mechanisms, refill it through another lens: invert the goal, remove a part, borrow from another domain.
   - Mark one option per axis `(radical)`: buildable, and it drops a premise most people would keep. Its idea names
     the premise dropped and what replaces it. It may break a premise, never a boundary.
5. Annotate every option to the same depth: short pros, short cons, and rough hours (`~4–6`).
6. Build 2 to 3 bundles.
   - One option id per axis, picked so the parts work together; leave out a pairing that cannot.
   - Each bundle: a neutral name (never "recommended", "safe", or "best"), its ids (`A2 + B1 + C4`), one line on why
     the parts cohere, the summed hours, and what it gives up.
   - Bundles differ on at least one axis whose choice weighs on the result; two that differ only in minor choices
     are one bundle.
   - An interaction between two options that you cannot settle goes in the bundle's line, marked `assumption`.
7. Deliver with `templates/brainstorm.md`, in chat.
   - When the user says an axis feels predictable, or names a premise to challenge, redo steps 4 and 5 for that
     axis only and rebuild the bundles that use it.
   - Write a note only when the user asks. With no path named: inside a repo, propose `<specs>/<slug>/brainstorm.md`
     (the router's Where artifacts live); outside one, ask for a path. Confirm the path before writing.
   - End on the result, then one line, as a fact, naming `/jsmd grill` to converge.

## Stop when

- The user confirmed the axes; every axis has 3 to 5 options, one of them radical, each with idea, pros, cons, and
  hours; 2 to 3 bundles are delivered; nothing was recommended; `grill` is named.
- The user asks to converge, pick, or decide: deliver what is on the table with the template, name `/jsmd grill`,
  and stop.

## Pitfalls

- "Which one would you pick?" is a request to converge: stop as above; do not answer it inside this mode.

Next: `grill` in the same conversation.
