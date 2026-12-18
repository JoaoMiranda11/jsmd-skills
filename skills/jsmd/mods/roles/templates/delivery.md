# Delivery at the gate after `ship`

`orchestrate` step 4 runs this at the gate after `ship`.

At the gate after `ship`, read `roles.py status <item>` and `roles.py list` again. With `alignment_covers_pr` on
now and `alignment.covers` in the status not empty, and the branch, remote, base, and reviewers still the ones
it names (any of them changed: ask as `team.md` does), do in this order, each by a subagent that makes only
that change and returns `{done, receipt}`, saved to `stages/delivery.json` and never done twice:
- `push`, once the repository's own test command passes on the branch's tip, run in the worktree, and then `modes/pr.md`
  step 1 (the skill's folder), and not its steps 2 and 3, finds no blocker against the base the page names: a conflict,
  a sequence-number clash, a diverged remote branch, or a merged PR that already does the item; its other checks are
  only reported. On a blocker, push nothing and take it to the user; the push goes on only on their word, and the `pr`
  body lists above it the blockers they let through;
- `pr`, right after the push, with a body in the shape of `templates/pr.md` (the skill's folder), written from
  the stages' replies and naming the review stage's verdicts;
- `review`, once the checks the git host runs on the pull request have finished green. None listed right after
  it opens proves nothing: wait for them, and skip the wait only in a repository with no host checks at all.
A failing test or check: do nothing further, and say which. Say what you did when it is done. A review request
sent as a chat message or mail is never covered: it goes through `comms`. The merge, a production deploy, and
the acceptance stay the user's: the gate still waits for their word. With the option off, or `covers` empty,
the gate is `team.md`'s, unchanged.
