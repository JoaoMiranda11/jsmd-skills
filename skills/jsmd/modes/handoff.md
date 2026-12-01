# handoff

Produces one markdown file that lets another agent or person continue the work, and gives the user its path.

## Steps

1. Name where the work goes, from the user's words: another harness, another directory or repo, another person,
   or a side task forked to a parallel agent. When they have not said, ask in one line and wait. If it stays here
   and the phase is done, suggest compacting instead and stop.
2. Fill `templates/handoff.md`:
   - Goal and current state, with where each piece lives.
   - Verified: each item with the command that checked it. Assumed: everything else, labelled as unverified.
     A bare "X does not exist" will be read as fact.
   - Decisions as pointers (spec, ADR, ticket, commit, URL), never copied.
   - For each lookup that came back with nothing, its kind and what the receiver does:
     - empty (the source answered, nothing matched): the query, so it is not run again;
     - cut off (a limit stopped it): where it stopped and the narrower query to run next;
     - unavailable (the source did not answer): the source, to retry; never read it as "none exists".
   - Next step as one action, open risks, the mode the receiver should start with, and where the full conversation
     can be read.
3. Keep the latest exchange close to verbatim as the anchor and summarize older turns. When space is short, cut
   inherited history first.
4. Redact secrets and personal data.
5. Write the file to the system temp dir (`${TMPDIR:-/tmp}/handoff-<slug>.md`). Never pass the content on a shell
   command line; it truncates silently.
6. Give the user the full path, and tell them to copy it somewhere durable if it must survive a reboot.

## Stop when

The file exists, every lookup has a status, and the user has the path.

Next: the mode the handoff names, started by the receiver.
