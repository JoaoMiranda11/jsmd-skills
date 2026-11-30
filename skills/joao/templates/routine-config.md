# joao routine config

dir: <path to the routine directory; default ~/.local/share/joao/routine>
repos: <paths of repos whose commits count for `end`, one per line, or a parent dir to scan one level deep>

## Sources

One block per source. Kinds: gh, mcp, command, paste, calendar.

### <name, e.g. github>
kind: gh
scope: <optional: --owner=<org> or a repo list>

### <name, e.g. client-a>
kind: <mcp | command | paste>
server: <for mcp: server name and the tool that lists items assigned to me>
command: <for command: a shell command that prints my open items, one per line, id first>
note: <how ids look, e.g. ABC-123, and the URL pattern to link them>

### <name, e.g. calendar>
kind: calendar
server: <connector name>
