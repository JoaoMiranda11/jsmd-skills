#!/usr/bin/env python3
__doc__ = """Read code only at a deployed commit, never the working tree, and cite it as path:line@sha.

Repos and their deployed refs are listed under `deployed` in the settings:
  "deployed": {"repos": [{"path": "~/code/api", "ref": "origin/master"}], "remotes": ["git@git.example.com:*"]}
A repo is named by its `name`, else the basename of its path. With `remotes`, every remote URL of the repo must
match one of the globs, or the repo is refused.

Commands:
  ref REPO [--fetch]                 the deployed ref and its sha (JSON); --fetch updates the ref first
  show REPO PATH [--lines A-B]       a file at the deployed sha, each line prefixed path:line@sha
  grep REPO PATTERN [PATHSPEC ...]   git grep at the deployed sha (-i, -F, -E), as path:line@sha: text;
                                     -e PATTERN, repeated, matches any of several (every other argument
                                     is then a path and comes after the patterns), and -l prints only
                                     the files, as path@sha. With no match, it names the files in UTF-16,
                                     which git grep matches as bytes (or skips as binary), not as text
  log REPO [PATH] [-n N]             commits reachable from the deployed sha, newest first
  lock                               PreToolUse hook for the investigator subagent: allows only this script's
                                     read commands as a plain Bash command, denies everything else

show, grep, and log take --sha SHA: read that commit instead of the ref's tip. It must be a full or abbreviated
hash of the tip or of a commit in its history. Take it from `ref` once and pass it to every read, so one
answer never mixes two commits when the ref moves. Under `lock`, a read without --sha and any --fetch are denied.

In a file name, a byte that is not UTF-8 is printed as `\\udcXX`, XX being the byte; PATH and PATHSPEC take it so too, in
single quotes: 'app/caf\\udce9.py'.
"""

import argparse
from fnmatch import fnmatchcase
import importlib.util
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys

READS = {"ref", "show", "grep", "log"}
MAX_LINES = 200


class Refused(Exception):
    """A request this script will not run; nothing was read."""


def deployed_settings(config_file: Path | None) -> dict:
    spec = importlib.util.spec_from_file_location("jsmd_config", Path(__file__).with_name("config.py"))
    config = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(config)
    try:
        path = config.settings_path(config_file)
    except config.Refused as error:
        raise Refused(str(error)) from None
    data, errors = config.load(path)
    if errors:
        raise Refused(f"settings at {path} are invalid; run config.py check")
    return (data or {}).get("deployed", {})


def as_text(output: bytes) -> str:
    """Text that can be printed: a byte that is not UTF-8 is replaced, and every line break is `\\n`."""
    return output.decode("utf-8", "replace").replace("\r\n", "\n").replace("\r", "\n")


def line_text(line: bytes, ended: bool = True) -> str:
    """One line of a file, as `show` and `grep` print it on one line: the CR of a CRLF is dropped, any other CR is
    written `\\r`, and a byte that is not UTF-8 is replaced. `ended`: a line feed followed the line in the file."""
    return (line.removesuffix(b"\r") if ended else line).decode("utf-8", "replace").replace("\r", "\\r")


def shown(name: bytes) -> str:
    """A file name as it is printed: a byte that is not UTF-8 becomes `\\udcXX`. The backslashes before one, or before
    a `udcXX` the name holds as written, are doubled, so given_name() can tell the two apart."""
    text = name.decode("utf-8", "surrogateescape")
    text = re.sub(r"\\+(?=udc[89a-f][0-9a-f]|[\udc80-\udcff])", lambda slashes: slashes[0] * 2, text)
    return text.encode("utf-8", "backslashreplace").decode("utf-8")


def named_by(printed: str, pattern: bool = False) -> str:
    """The file name shown() printed: an odd run of backslashes before `udcXX` ends in the escape of a byte. In a
    pattern the others stay doubled, as git reads them there."""
    def read(found: re.Match) -> bytes:
        slashes, digits = found.groups()
        byte = len(slashes) % 2
        kept = slashes[byte:] if pattern else slashes[:len(slashes) // 2]
        return kept + (bytes.fromhex(digits.decode()) if byte else b"udc" + digits)
    return os.fsdecode(re.sub(rb"(\\+)udc([89a-f][0-9a-f])", read, os.fsencode(printed)))


def exists(repo: dict, head: dict, path: str) -> bool:
    return subprocess.run(["git", "-C", str(repo["path"]), "cat-file", "-e", f"{head['sha']}:{path}"],
                          capture_output=True).returncode == 0


def given_name(repo: dict, head: dict, path: str) -> str:
    """The path an argument names: the one shown() printed so, else the path as given when only that one exists."""
    name = named_by(path)
    return path if name != path and not exists(repo, head, name) and exists(repo, head, path) else name


def pathspec(repo: dict, head: dict, path: str) -> str:
    """The path of an argument for a command that takes git's patterns. One that holds an escape of shown() and names
    a file is marked literal, since git reads a backslash in a pattern as an escape of its own."""
    if named_by(path) == path:
        return path
    if path.startswith(":"):  # the user's own `:(literal)`, `:(icase)`, `:!`
        return named_by(path, pattern="literal" not in path.partition(")")[0])
    name = given_name(repo, head, path)
    if os.environ.get("GIT_LITERAL_PATHSPECS", "").lower() not in ("", "0", "false", "no", "off"):
        return name
    return f":(literal){name}" if exists(repo, head, name) else named_by(path, pattern=True)


def git_bytes(repo: Path, *args: str, timeout: int = 30, stdin: bytes = b"") -> bytes:
    """git's output as it is, for a file name that goes back to git: in the text of git() it may name no file."""
    result = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, timeout=timeout, input=stdin)
    error = as_text(result.stderr).strip()
    if result.returncode not in (0, 1) or (result.returncode == 1 and error):
        raise Refused(f"git {args[0]} failed: {error or result.returncode}")
    return result.stdout


def git(repo: Path, *args: str, timeout: int = 30) -> str:
    return as_text(git_bytes(repo, *args, timeout=timeout))


def for_git(value: str, name: str) -> str:
    """A setting's value that goes to git, refused by the setting's name when it holds half of a surrogate pair (one
    `\\ud83d` alone in the JSON), or a character the locale has no bytes for."""
    if re.search(r"[\ud800-\udfff]", value):
        raise Refused(f"{name}: {value!r} holds half of a surrogate pair, which no name in git can")
    try:
        os.fsencode(value)
    except UnicodeEncodeError as error:
        raise Refused(f"{name}: {ascii(value)} cannot be given to git in this locale ({error.encoding})") from None
    return value


def find_repo(name: str, settings: dict) -> dict:
    for entry in settings.get("repos", []):
        try:
            path = Path(entry["path"]).expanduser()
        except RuntimeError:  # `~user` with no such user: the entries after it still resolve
            continue
        if name in (entry.get("name"), path.name, entry["path"], str(path)):
            return {"name": entry.get("name") or path.name, "path": path,
                    "ref": for_git(entry["ref"], "deployed.repos: ref")}
    known = ", ".join(e.get("name") or Path(e["path"]).name for e in settings.get("repos", [])) or "none"
    raise Refused(f"repo {name!r} is not under deployed.repos (known: {known}); add it with its deployed ref")


def check_remotes(repo: dict, settings: dict) -> None:
    globs = settings.get("remotes")
    if globs is None:  # absent: no check; an empty list allows no remote
        return
    urls = set()
    for name in git(repo["path"], "remote").splitlines():
        for flags in ((), ("--push",)):
            urls.update(git(repo["path"], "remote", "get-url", *flags, "--all", name).splitlines())
    bad = sorted(url for url in urls if not any(fnmatchcase(url, g) for g in globs))
    if not urls or bad:
        raise Refused(f"{repo['name']}: remote {', '.join(bad) or 'missing'} is outside deployed.remotes")


def resolve(repo: dict, settings: dict, fetch: bool = False, pinned: str | None = None) -> dict:
    if not repo["path"].is_dir():
        raise Refused(f"{repo['path']} does not exist")
    if subprocess.run(["git", "-C", str(repo["path"]), "rev-parse", "--git-dir"], capture_output=True).returncode:
        raise Refused(f"{repo['path']} is not a git repository")
    check_remotes(repo, settings)
    if fetch:
        remote, _, branch = repo["ref"].partition("/")
        if remote in git(repo["path"], "remote").split() and branch:
            git(repo["path"], "fetch", "--quiet", remote, branch, timeout=120)
        else:
            git(repo["path"], "fetch", "--quiet", "--all", "--tags", timeout=120)
    sha = git(repo["path"], "rev-parse", "--verify", "--quiet", f"{repo['ref']}^{{commit}}").strip()
    if not sha:
        raise Refused(f"{repo['name']}: ref {repo['ref']} does not exist here; try --fetch")
    if pinned is not None:
        if not re.fullmatch(r"[0-9a-fA-F]+", pinned):
            raise Refused(f"--sha expects a commit hash, got {pinned!r}")
        commit = git(repo["path"], "rev-parse", "--verify", "--quiet", f"{pinned}^{{commit}}").strip()
        if not commit or not commit.startswith(pinned.lower()):
            raise Refused(f"{pinned!r} does not identify a commit here")
        ancestor = subprocess.run(["git", "-C", str(repo["path"]), "merge-base", "--is-ancestor", commit, sha],
                                  capture_output=True, timeout=30)
        if ancestor.returncode:
            raise Refused(f"{pinned} is not verified as an ancestor of {repo['ref']} ({sha[:9]})")
        sha = commit
    return {"repo": repo["name"], "path": str(repo["path"]), "ref": repo["ref"], "sha": sha, "short": sha[:9]}


def capped(lines: list[str]) -> str:
    if len(lines) > MAX_LINES:
        lines = lines[:MAX_LINES] + [f"... {len(lines) - MAX_LINES} more lines cut; narrow the request"]
    return "\n".join(lines)


def show(repo: dict, head: dict, path: str, span: str | None) -> str:
    path = given_name(repo, head, path)
    kind = subprocess.run(["git", "-C", str(repo["path"]), "cat-file", "-t", f"{head['sha']}:{path}"],
                          capture_output=True, encoding="utf-8", errors="replace").stdout.strip()
    if kind != "blob":
        raise Refused(f"{path} is not a file at {head['short']}" + (f" (it is a {kind})" if kind else ""))
    # line feeds only, as grep and git count lines
    parts = git_bytes(repo["path"], "show", f"{head['sha']}:{path}").split(b"\n")
    lines = [line_text(part, n < len(parts) - 1) for n, part in enumerate(parts) if n < len(parts) - 1 or part]
    first, last = 1, len(lines)
    if span:
        try:
            first, last = (int(n) for n in span.split("-", 1))
        except ValueError:
            raise Refused(f"--lines must look like 10-40, got {span!r}") from None
    name = shown(os.fsencode(path))
    return capped([f"{name}:{n}@{head['short']}: {lines[n - 1]}" for n in range(max(first, 1), min(last, len(lines)) + 1)])


def grep(repo: dict, head: dict, patterns: list[str], paths: list[str], flags: list[str],
         names: bool = False) -> str:
    wanted = [part for pattern in patterns for part in ("-e", pattern)]
    paths = [pathspec(repo, head, path) for path in paths]
    if names:  # -z -l: "<sha>:<path>\0" per file
        out = git_bytes(repo["path"], "grep", "--no-color", "-z", "-l", "-I", *flags, *wanted, head["sha"], "--",
                        *paths)
        files = [shown(where.split(b":", 1)[1]) for where in filter(None, out.split(b"\0"))]
        return capped([f"{path}@{head['short']}" for path in files]) if files else not_found(repo, head, paths)
    out = git_bytes(repo["path"], "grep", "--no-color", "-z", "-n", "-I", *flags, *wanted, head["sha"], "--", *paths)
    hits, start = [], 0
    while start < len(out):  # -z: "<sha>:<path>\0<line>\0<text>\n"; a ':' or a line break may be in the path
        number_at = out.index(b"\0", start) + 1
        text_at = out.index(b"\0", number_at) + 1
        end = out.find(b"\n", text_at)
        end = len(out) if end < 0 else end
        hits.append((out[start:number_at - 1].split(b":", 1)[1], int(out[number_at:text_at - 1]), out[text_at:end]))
        start = end + 1
    # git ends every line it prints with a line feed: only the file tells a last line that ends in a lone CR
    facts = blob_facts(repo, head, {name for name, _, text in hits if text.endswith(b"\r")})
    lines = [f"{shown(name)}:{number}@{head['short']}: "
             + line_text(text, name not in facts or facts[name][1:] != (b"\r", number - 1))
             for name, number, text in hits]
    return capped(lines) if lines else not_found(repo, head, paths)


def blob_facts(repo: dict, head: dict, names: set[bytes]) -> dict[bytes, tuple[bytes, bytes, int]]:
    """For each file of names at the sha: its first two bytes, its last byte, and how many line feeds it holds, read
    through one `git cat-file --batch`, by object id."""
    if not names:
        return {}
    tree = git_bytes(repo["path"], "ls-tree", "-r", "-z", head["sha"])  # names from repo's folder, as grep gives
    blobs = [(name, info.split()[2]) for info, _, name in (entry.partition(b"\t") for entry in tree.split(b"\0"))
             if name in names]
    facts = {}
    with subprocess.Popen(["git", "-C", str(repo["path"]), "cat-file", "--batch"], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as batch:
        for name, oid in blobs:
            batch.stdin.write(oid + b"\n")
            batch.stdin.flush()
            left = int(batch.stdout.readline().split()[2])
            first, last, feeds = b"", b"", 0
            while left and (chunk := batch.stdout.read(min(left, 1 << 16))):
                first, last, feeds = (first + chunk[:2])[:2], chunk[-1:], feeds + chunk.count(b"\n")
                left -= len(chunk)
            batch.stdout.read(1)  # the line feed after the content
            facts[name] = (first, last, feeds)
        batch.stdin.close()
    return facts


def not_found(repo: dict, head: dict, paths: list[str]) -> str:
    """The answer of a grep that matched nothing, naming the files under paths that start with a UTF-16 byte order
    mark: git grep matches their bytes, or skips them as binary, and never their text."""
    # the marks go in on stdin, as bytes: as an argument they would need a file name encoding that can hold them
    out = git_bytes(repo["path"], "grep", "--no-color", "-z", "-l", "-a", "-F", "-f", "-", head["sha"], "--", *paths,
                    stdin=b"\xff\xfe\n\xfe\xff\n")
    holders = {where.split(b":", 1)[1] for where in filter(None, out.split(b"\0"))}  # a mark anywhere in the file
    facts = blob_facts(repo, head, holders)
    skipped = [shown(name) for name in sorted(facts) if facts[name][0] in (b"\xff\xfe", b"\xfe\xff")]
    said = f"not found at {head['short']}"
    return f"{said}; in UTF-16, which git grep matches as bytes, not as text: {', '.join(skipped)}" if skipped else said


def trusted_pythons() -> set[Path]:
    """The interpreters a path to python3 may resolve to: this one, and the python3 on PATH."""
    found = {Path(sys.executable).resolve()}
    on_path = shutil.which("python3")
    if on_path:
        found.add(Path(on_path).resolve())
    return found


def shell_hazard(command: str) -> str | None:
    """Why Bash would run something this lock does not see, judged from the characters outside single quotes
    (Bash takes everything inside them literally): `operator` for pipes, chains, redirects, and subshells;
    `expansion` for variables, substitution, braces, globs, escapes, comments, and history. None when clear."""
    single = double = False
    for char in command:
        if single:
            single = char != "'"
        elif char == "'" and not double:
            single = True
        elif char == '"':
            double = not double
        elif char in ";&|<>()":
            return "operator"
        elif char in "$`\\{}*?[]#!":
            return "expansion"
    return None


def lock_decision(event: dict) -> tuple[str, str] | None:
    """Allow only `python3 [-I] <this script> <read command> ...` as one plain command; deny everything else."""
    if event.get("tool_name") != "Bash":
        return "deny", "the investigator may only run deployed.py through Bash"
    command = (event.get("tool_input") or {}).get("command", "")
    if "\n" in command or "\r" in command:
        return "deny", "multi-line commands are not allowed; run deployed.py alone"
    hazard = shell_hazard(command)
    if hazard == "operator":
        return "deny", "pipes, chains, redirects, and subshells are not allowed; run deployed.py alone"
    if hazard:
        return "deny", ("the shell would expand $ ` \\ { } * ? [ ] # or ! here; put the pattern or path in single "
                        "quotes")
    try:
        lexer = shlex.shlex(command, posix=True, punctuation_chars=";&|<>()")
        lexer.whitespace_split = True
        lexer.commenters = ""
        argv = list(lexer)
    except ValueError as error:
        return "deny", f"could not parse the command ({error})"
    if argv and re.fullmatch(r"python3(\.\d+)?", Path(argv[0]).name):
        if "/" in argv[0] and Path(argv[0]).resolve() not in trusted_pythons():
            return "deny", f"{argv[0]} is not a trusted python3; call `python3` by name"
        argv = argv[1:]
        while argv and argv[0].startswith("-") and argv[0] in ("-I", "-E", "-s", "-B"):
            argv = argv[1:]
    me = Path(__file__).resolve()
    if len(argv) >= 2 and Path(argv[0]).expanduser().resolve() == me and argv[1] in READS:
        args = argv[2:]
        if any("~" in arg for arg in args):
            return "deny", "the shell may expand ~ in an argument; leave it out of the repo, path, and pattern"
        guidance = "take the sha from `ref <repo>` once, without --fetch, and pass it with --sha to each read"
        if argv[1] == "ref":  # one repo name and nothing else: no --fetch in any spelling
            return ("allow", "deployed.py read command") if len(args) == 1 and not args[0].startswith("-") \
                else ("deny", guidance)
        if "--" in args:
            args = args[:args.index("--")]
        # in a short cluster, what follows `e` is grep's pattern (`-ehash`, `-ie hash`), not more flags
        # `=` after short flags is read through: before Python 3.11.9 and 3.12.3, argparse took `-i=h` for `-i`
        # then `-h`; `-=h x` starts with no flag and is a word
        if any(arg.startswith("--h") or "h" in short_flags(arg.replace("=", "") if re.fullmatch(
                f"-[{''.join(SHORT_FLAGS)}]+", arg.split("=", 1)[0]) else arg) for arg in args):
            return "deny", "--help is not a read; the commands are in the brief"
        if not any(
            (arg == "--sha" and i + 1 < len(args) and args[i + 1] and not args[i + 1].startswith("-"))
            or (arg.startswith("--sha=") and arg != "--sha=")
            for i, arg in enumerate(args)
        ):
            return "deny", guidance
        return "allow", "deployed.py read command"
    return "deny", f"only `python3 {me} {'|'.join(sorted(READS))} ...` may run here"


def command_named(argv: list[str]) -> str | None:
    """The command word in argv, found the way the real parser finds it, abbreviated `--config` included."""
    first = argparse.ArgumentParser(add_help=False)
    first.add_argument("--config")
    first.add_argument("command", nargs="?")
    return first.parse_known_args(argv)[0].command


def takes_value(arg: str) -> bool:
    """Whether this option's value is the next argument: `--sha` and `--config`, in full or abbreviated."""
    return arg.startswith("--") and "=" not in arg and len(arg) > 2 and ("--sha".startswith(arg)
                                                                       or "--config".startswith(arg))


SHORT_FLAGS = set("hiFElne")  # every one-letter option of the read commands


def short_flags(arg: str) -> str:
    """The one-letter options argparse reads in arg, in order: `-iel` is `i` then `e`, whose value is `l`. It stops
    at `e`, whose value is the rest, and at the first character that is no option (`- hash`, `-n5`, `-1`)."""
    if not arg.startswith("-") or arg.startswith("--"):
        return ""
    flags = ""
    for char in arg[1:]:
        if char not in SHORT_FLAGS:
            break
        flags += char
        if char == "e":
            break
    return flags


def option_like(arg: str) -> bool:
    """Whether argparse would take this leftover argument for an option. It reads `-`, a negative number, and
    anything with a space as a positional, so a pattern such as `- item` or `-1` needs no `--` before it."""
    return arg.startswith("-") and arg != "-" and " " not in arg and not re.fullmatch(r"-\d+|-\d*\.\d+", arg)


def grep_arguments(parser: argparse.ArgumentParser, argv: list[str]) -> argparse.Namespace:
    """Parse a grep call. argparse does not join positionals that an option separates (`grep api -e A app/`), so
    grep collects its own: what argparse leaves over before `--`, and everything after it. An option argparse does
    not know is still refused. With `-e`, every other argument is a path, so one written before the first `-e`
    is refused, as git does: taken as a path, a pattern put there would answer "not found" for text that exists."""
    cut = argv.index("--") if "--" in argv else len(argv)
    skip = False
    for arg in argv[:cut]:  # argparse would read the `5` of `-n5` as an option `-5`, then take it for the pattern
        if skip:
            skip = False
            continue
        flags = short_flags(arg)
        if flags.endswith("e"):
            skip = len(flags) + 1 == len(arg)  # `-e` or `-ie`: the pattern is the next argument
        elif takes_value(arg):
            skip = True
        elif flags and len(flags) + 1 < len(arg):
            parser.error(f"unrecognized arguments: {arg} (grep takes no context lines or other short options)")
    args, extra = parser.parse_known_args(argv[:cut])
    unknown = [arg for arg in extra if option_like(arg)]
    if unknown:
        parser.error(f"unrecognized arguments: {' '.join(unknown)}")
    given = [*extra, *argv[cut + 1:]]
    if not given:
        parser.error("grep needs a repo: grep REPO PATTERN [PATHSPEC ...], or grep REPO -e PATTERN [PATHSPEC ...]")
    args.repo, args.rest = given[0], given[1:]
    args.misplaced = None
    if args.e:
        words, skip = [], False
        for arg in argv[:cut]:
            if skip:
                skip = False
            elif short_flags(arg).endswith("e"):
                break  # -e, -eVALUE, or -e inside a cluster such as -ie; `- name` is a word, not a cluster
            elif takes_value(arg):
                skip = True
            elif "=" in arg and takes_value(arg.split("=", 1)[0]):
                continue  # `--config=/a b.json`: an option with its value, even with a space in it
            elif not option_like(arg):
                words.append(arg)
        if len(words) > 2:  # the command word, the repo, and something more
            args.misplaced = words[2]
    return args


def command_lock() -> int:
    try:
        decision, reason = lock_decision(json.loads(sys.stdin.read() or "{}"))
    except Exception as error:  # a lock that fails must stay locked
        decision, reason = "deny", f"lock error ({error.__class__.__name__}: {error})"
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse", "permissionDecision": decision,
        "permissionDecisionReason": f"jsmd deployed lock: {reason}",
    }}))
    return 0


def main(argv: list[str] | None = None) -> int:
    # UTF-8 in any locale, as config.py prints; the event `lock` reads is UTF-8 too. A byte of a name that is not
    # UTF-8 is a lone surrogate here, printed as `\udcXX`
    if sys.stdin:  # None when it is closed
        sys.stdin.reconfigure(encoding="utf-8")
    if sys.stdout:  # None when it is closed; stderr keeps the locale's encoding, as in config.py
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(
        description=__doc__.split("\n\n")[0],
        epilog=__doc__.split("\n\n", 1)[1], formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--config", type=Path, help="settings file (default: config.py's path)")
    commands = parser.add_subparsers(dest="command", required=True)
    ref = commands.add_parser("ref", help="the deployed ref and its sha")
    ref.add_argument("repo")
    ref.add_argument("--fetch", action="store_true", help="update the ref from its remote first")
    show_cmd = commands.add_parser("show", help="a file at the deployed sha")
    show_cmd.add_argument("repo")
    show_cmd.add_argument("path")
    show_cmd.add_argument("--lines", help="line span, such as 10-40")
    grep_cmd = commands.add_parser(
        "grep", help="git grep at the deployed sha",
        usage="%(prog)s REPO PATTERN [PATHSPEC ...] | %(prog)s REPO -e PATTERN [-e PATTERN ...] [PATHSPEC ...]",
        description="REPO, then the pattern, then pathspecs to limit the search. With -e, every argument after "
                    "the patterns is a pathspec. Options: -i -F -E -l -n --sha SHA. After `--`, nothing is an option.")
    for flag, text in (("-i", "ignore case"), ("-F", "fixed string"), ("-E", "extended regex")):
        grep_cmd.add_argument(flag, action="store_true", help=text)
    grep_cmd.add_argument("-e", action="append", metavar="PATTERN", default=[],
                          help="a pattern; repeat it to match any of several")
    grep_cmd.add_argument("-l", action="store_true", help="print only the files that match")
    grep_cmd.add_argument("-n", action="store_true", help="accepted and ignored: line numbers are always printed")
    log = commands.add_parser("log", help="commits reachable from the deployed sha")
    log.add_argument("repo")
    log.add_argument("path", nargs="?")
    log.add_argument("-n", type=int, default=20, help="how many commits (default 20)")
    for command in (show_cmd, grep_cmd, log):
        command.add_argument("--sha", help="read this commit from the deployed ref's history")
    commands.add_parser("lock", help="PreToolUse hook for the investigator subagent")
    argv = list(sys.argv[1:] if argv is None else argv)
    args = grep_arguments(parser, argv) if command_named(argv) == "grep" else parser.parse_args(argv)

    if args.command == "lock":
        return command_lock()
    try:
        settings = deployed_settings(args.config)
        repo = find_repo(args.repo, settings)
        head = resolve(repo, settings, fetch=getattr(args, "fetch", False), pinned=getattr(args, "sha", None))
        if args.command == "ref":
            print(json.dumps(head, separators=(",", ":")))
        elif args.command == "show":
            print(show(repo, head, args.path, args.lines))
        elif args.command == "grep":
            flags = [f"-{f}" for f in ("i", "F", "E") if getattr(args, f if f == "i" else f.upper(), False)]
            if args.misplaced is not None:
                raise Refused(f"with -e, every other argument is a path, and {args.misplaced!r} comes before the "
                              "first -e: give each pattern its own -e and put the paths after them")
            patterns, paths = (args.e, args.rest) if args.e else (args.rest[:1], args.rest[1:])
            if not patterns:
                raise Refused("grep needs a pattern: `grep <repo> <pattern> [paths]`, or one or more `-e <pattern>`")
            print(grep(repo, head, patterns, paths, flags, names=args.l))
        else:
            spec = ["--", pathspec(repo, head, args.path)] if args.path else []
            out = git(repo["path"], "log", f"-n{args.n}", "--date=short", "--format=%h %ad %an: %s",
                      head["sha"], *spec)
            print(f"log at {head['short']} ({head['ref']}):\n{out.rstrip() or 'no commits'}")
    except (Refused, subprocess.TimeoutExpired) as error:
        print(f"refused: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
