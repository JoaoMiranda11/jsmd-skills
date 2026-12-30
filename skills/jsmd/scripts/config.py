#!/usr/bin/env python3
__doc__ = """Read, validate, and print the jsmd skill's personal settings.

The settings live in one JSON file, ${XDG_CONFIG_HOME:-~/.config}/jsmd/config.json, described by
config.schema.json at the skill root. Set JSMD_CONFIG, or pass --file, to use another file.

Commands:
  path                 print the settings file path
  check                validate the file against the schema; exit 1 and list errors if invalid
  get KEY              print one value as JSON, KEY dotted (routine.sources); exit 1 if absent
  set KEY JSON         set one value, JSON-encoded ('"develop"', '{"use": "never"}'); writes only
                       if the whole file stays valid, keeps the file as it was before this write as
                       config.json.bak, and creates the file when it is missing
  unset KEY            remove one value, with the same checks as set
  git [--cwd DIR]      print the git habits in effect in DIR: the git section with every matching
                       override merged in; exit 1 if the section is absent
  branch --type T --title TEXT [--id ID] [--cwd DIR]
                       print, as JSON, the branch name the habits give for that work, the base to
                       start from, and the worktree path when worktrees are used; branch and worktree
                       are null when git.branch is not set
  branch --name NAME [--cwd DIR]
                       the same for a name chosen elsewhere: base and worktree path for NAME
  session [--json] [--event start|prompt]
                       print the always-on reply settings, the lead's call name and the mode it
                       opens, and a line to load the skill for a request it covers (unless
                       conduct.offer is suggest) for a session-start hook, and the rules of the
                       `remote` mod when it is on and the session was opened from outside the
                       machine; prints nothing when the file is missing, and never fails the
                       session.
                       --event prompt prints only the reply language, for a hook on every user message
  backlog [--cwd DIR]  print, as JSON, where the repo's backlog files are: the backlog section with
                       every matching override merged in, defaults filled; each file's path and
                       state (missing, ours, other), and whether git ignores it; the exclude
                       file that keeps paths out of git for this clone only. In a linked
                       worktree the paths are the main checkout's, so every agent shares one set
  modes [--cwd DIR]    print the mod and extension modes and rules, and the conduct settings, active
                       in DIR (default: the current directory), and with lead.call set a `Call:` line: the
                       mode a message opening with it names (lead, or orchestrate with the roles mod on, per
                       lead.call_mode) and the check that route waits on, and when DIR is in a repo under
                       deployed.repos (a linked worktree counts) a `Deployed:` line: its name for deployed.py
                       and its ref; skips a broken mod or extension with a one-line warning, never fails
  commands [--cwd DIR] print the command table (templates/commands.md): every mode and its verbs by
                       moment of the work, how each starts with the conduct settings applied, the
                       active mods, and each extension mode under its Group or under Your modes;
                       skips a broken mod or extension with a one-line warning, never fails
  artifacts [--cwd DIR]
                       print, as JSON, where the modes write the repo's glossary, decision records,
                       specs, and rejected ideas: the artifacts section with every matching override
                       merged in, defaults filled; each path, whether it exists, whether git
                       ignores it, whether the repo commits files there (tracked) or a `!` in its
                       .gitignore takes it back (taken_back), and the pattern that would exclude it
                       (null in those two cases); the exclude file. With track local the paths are the main
                       checkout's, otherwise the current worktree's

A mod is an optional mode shipped in this skill's mods/ folder, in the same shape as an extension, and
turned on by naming it under `mods` in the settings. The `remote` mod holds only rules and is on only in a
session opened through Claude Code's Remote Control (or with JSMD_REMOTE=1). `check` also checks every mod and extension: its
modes.md routing table (an optional fourth column, Group, puts the mode in one of the command table's groups), one modes/<mode>.md per row, no mode name taken by a built-in mode, `help` (the command table), or
another mod or extension, each mod's settings against its settings.schema.json, and overrides/: a file there
replaces the skill's template of the same name, only for spec, ticket, adr, handoff, pr, guide, week,
and security-review, and only one mod or extension may replace each.

Every command but session, modes, and commands exits 3 when the settings path or --cwd starts with the `~user` of a
user that does not exist. get, git, branch, backlog, and artifacts exit 4 when the settings file is invalid or cannot
be read.
"""

import argparse
import contextlib
import functools
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import unicodedata

SKILL_DIR = Path(__file__).resolve().parents[1]
SCHEMA_PATH = SKILL_DIR / "config.schema.json"
MODS_DIR = SKILL_DIR / "mods"
MODE_NAME = re.compile(r"^[a-z][a-z0-9-]*$")
RESERVED = {"help": SKILL_DIR / "SKILL.md"}  # the command table is the router's own entry, not a mode file
REPLACEABLE = ("spec.md", "ticket.md", "adr.md", "handoff.md", "pr.md", "guide.md", "week.md",  # document skeletons
               "security-review.md")  # and the review checklist
SUPPORTED = {
    "$schema", "$id", "$defs", "$ref", "title", "description", "type", "properties", "required",
    "additionalProperties", "propertyNames", "items", "minItems", "enum", "const", "pattern", "minLength",
    "allOf", "if", "then", "minimum", "format",
}
SCHEMA_URL = ("https://raw.githubusercontent.com/JoaoMiranda11/jsmd-skills/main/skills/jsmd/"
              "config.schema.json")
GIT_PARTS = ("base", "worktree", "branch", "commit")
BACKLOG_PARTS = ("dir", "files", "track")
BACKLOG_FILES = {"todo": "TODO.md", "support": "SUPPORT.md", "actions": "REQUIRE-ACTIONS.md", "ideas": "IDEAS.md"}
BACKLOG_MARKER = "<!-- jsmd backlog:"
ARTIFACT_PARTS = ("glossary", "adr", "specs", "out_of_scope", "track")
ARTIFACTS = {"glossary": "GLOSSARY.md", "adr": "docs/adr", "specs": "docs/specs", "out_of_scope": ".out-of-scope"}
DEFAULT_WORKTREE_DIR = "../{repo}-worktrees/{branch}"
DEFAULT_SLUG_WORDS = 5
BAD_REF = re.compile(r"\.\.|@\{|//|[\x00-\x20\x7f~^:?*\[\\]|^[-/.]|[/.]$|\.lock$|/\.")
TYPES = {
    "object": dict, "array": list, "string": str, "boolean": bool,
    "integer": int, "number": (int, float),
}


class Refused(Exception):
    """A settings path that names no file. An Exception, never a SystemExit: comms.py's send guard stays closed on
    `except Exception`, so a SystemExit would let a message through unchecked."""


def on_one_line(text: str) -> str:
    """text with each character that has no printed form escaped: a line break, or a byte that is not UTF-8."""
    return "".join(char if char.isprintable() else char.encode("unicode_escape").decode("ascii") for char in text)


def home_path(path: Path | str, name: str, refused: type[Exception] = Refused) -> Path:
    """path with its `~` resolved. A `~user` with no home folder is refused by name, the option or the setting that
    gave the path, with the caller's own exception when it passes one."""
    try:
        return Path(path).expanduser()
    except (RuntimeError, UnicodeError):  # UnicodeError: a name no user can have
        raise refused(f"{name}: no home folder for {on_one_line(str(path))}") from None


def current_folder() -> Path:
    """The current folder, refused when it was deleted after the shell entered it."""
    try:
        return Path.cwd()
    except FileNotFoundError:
        raise Refused("the current folder no longer exists; run from another one, or pass --cwd") from None


def settings_path(given: Path | None = None, option: str = "--config") -> Path:
    """The settings file: the one `option` gave, else JSMD_CONFIG, else jsmd/config.json under XDG_CONFIG_HOME, else
    under ~/.config. A `~user` with no home folder is refused by the name of what gave the path."""
    places = [(option, given), *((name, os.environ.get(name)) for name in ("JSMD_CONFIG", "XDG_CONFIG_HOME"))]
    origin, path = next(((origin, path) for origin, path in places if path), ("HOME", "~/.config"))
    found = home_path(path, origin)
    return found if origin in (option, "JSMD_CONFIG") else found / "jsmd" / "config.json"


def default_path() -> Path:
    """The settings file when no option names one."""
    return settings_path()


def parse_json(text: str):
    """json.loads, with integral numbers such as 5.0 read as int: JSON Schema counts them as integers."""
    return json.loads(text, parse_float=lambda raw: int(float(raw)) if float(raw).is_integer() else float(raw))


def json_equal(a, b) -> bool:
    """Equality as JSON sees it: true is not 1."""
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a == b
    return a == b


def is_type(value, name: str | list[str]) -> bool:
    if isinstance(name, list):
        return any(is_type(value, one) for one in name)
    if isinstance(value, bool) and name in ("integer", "number"):
        return False
    return isinstance(value, TYPES[name])


LINE_BREAKS = "\n\r\v\f\x1c\x1d\x1e\x85\u2028\u2029"  # every break str.splitlines() knows


def pattern_matches(pattern: str, value: str) -> bool:
    """re.search, refusing any value with a line break in it, on purpose: several patterns are not anchored at the
    end (branch and worktree patterns, URLs), and a value with a line break printed by the session hook or put in a
    command would carry a second line nobody checked. Python's `$` would also let one through before a final
    newline. A mod's pattern cannot loosen this."""
    return not any(char in LINE_BREAKS for char in value) and bool(re.search(pattern, value))


def format_errors(value, name: str, at: str) -> list[str]:
    """The one format known is `regex`: a string Python's re compiles. Any other format is refused, not ignored."""
    if name != "regex":
        return [f"{at}: unsupported format {name}"]
    if not isinstance(value, str):
        return []
    try:
        re.compile(value)
    except re.error as error:
        return [f"{at}: not a valid regex ({error})"]
    return []


def validate(value, schema: dict, root: dict, where: str = "") -> list[str]:
    """Return error lines for the subset of JSON Schema 2020-12 listed in SUPPORTED."""
    if "$ref" in schema:
        target = root
        for part in schema["$ref"].removeprefix("#/").split("/"):
            target = target[part]
        return validate(value, target, root, where)
    at = where or "/"
    if "type" in schema and not is_type(value, schema["type"]):
        return [f"{at}: expected {schema['type']}"]
    if "const" in schema and not json_equal(value, schema["const"]):
        return [f"{at}: must be {json.dumps(schema['const'])}"]
    if "enum" in schema and not any(json_equal(value, option) for option in schema["enum"]):
        return [f"{at}: must be one of {', '.join(map(str, schema['enum']))}"]
    errors = []
    if "minimum" in schema and is_type(value, "number") and value < schema["minimum"]:
        errors.append(f"{at}: must be at least {schema['minimum']}")
    if isinstance(value, str):
        if "\0" in value:
            errors.append(f"{at}: contains a NUL character")
        if len(value) < schema.get("minLength", 0):
            errors.append(f"{at}: must not be empty")
        if "pattern" in schema and not pattern_matches(schema["pattern"], value):
            errors.append(f"{at}: does not match {schema['pattern']}")
    if "format" in schema:
        errors += format_errors(value, schema["format"], at)
    if isinstance(value, list) and len(value) < schema.get("minItems", 0):
        errors.append(f"{at}: must not be empty")
    if isinstance(value, list) and "items" in schema:
        for index, item in enumerate(value):
            errors += validate(item, schema["items"], root, f"{where}/{index}")
    if isinstance(value, dict):
        properties = schema.get("properties", {})
        for key in schema.get("required", []):
            if key not in value:
                errors.append(f"{at}: missing {key}")
        for key, item in value.items():
            if "propertyNames" in schema:
                errors += validate(key, schema["propertyNames"], root, f"{where}/{key} (name)")
            if key in properties:
                errors += validate(item, properties[key], root, f"{where}/{key}")
            elif schema.get("additionalProperties") is False:
                errors.append(f"{at}: unknown key {key}")
            elif isinstance(schema.get("additionalProperties"), dict):
                errors += validate(item, schema["additionalProperties"], root, f"{where}/{key}")
    for part in schema.get("allOf", []):
        errors += validate(value, part, root, where)
    if "if" in schema and not validate(value, schema["if"], root, where):
        errors += validate(value, schema.get("then", {}), root, where)
    return errors


def load_schema() -> dict:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def load(path: Path) -> tuple[dict | None, list[str]]:
    """Return the parsed settings and their errors; (None, []) only when the file does not exist: one that cannot be
    read, in a closed folder, below a file, or with a name too long, is an error of the file."""
    try:
        data = parse_json(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None, []
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        return None, [f"{path}: {error}"]
    return data, problems(data)


def problems(data) -> list[str]:
    """Schema errors, then, when the shape is right, each mod's settings checked against its own schema."""
    errors = validate(data, load_schema(), load_schema()) or mod_settings_errors(data)
    return errors + renamed_mode_hints(data, errors)


RENAMED_MODES = {"help": "support"}


def renamed_mode_hints(data, errors: list[str]) -> list[str]:
    """Name the new mode once for each renamed one still listed in conduct.start (the enum error alone does not)."""
    if not errors or not isinstance(data, dict) or not isinstance(data.get("conduct"), dict):
        return []
    start = data["conduct"].get("start")
    if not isinstance(start, list):
        return []
    first = {}
    for index, item in enumerate(start):
        if isinstance(item, str) and item in RENAMED_MODES:
            first.setdefault(item, index)
    return [f"/conduct/start/{index}: the mode {item} is now {RENAMED_MODES[item]}; write {RENAMED_MODES[item]}"
            for item, index in first.items()]


def renamed_mode_error(data, error: str) -> bool:
    """True when the error is about a value in RENAMED_MODES in conduct.start, the one list of mode names: its enum
    error or the hint naming the new mode. The pointer is matched whole, so a key holding ': ' cannot pass."""
    match = re.fullmatch(r"/conduct/start/(\d+): (.*)", error, re.S)
    conduct = data.get("conduct") if isinstance(data, dict) else None
    start = conduct.get("start") if isinstance(conduct, dict) else None
    if not match or not isinstance(start, list) or int(match[1]) >= len(start):
        return False
    value, message = start[int(match[1])], match[2]
    if not isinstance(value, str) or value not in RENAMED_MODES:
        return False
    new = RENAMED_MODES[value]
    return (message.startswith("must be one of ") and new in message.removeprefix("must be one of ").split(", ")
            or message == f"the mode {value} is now {new}; write {new}")


def mod_settings_errors(data: dict) -> list[str]:
    """Check each named mod's settings against the settings.schema.json in its folder."""
    errors = []
    for name, entry in data.get("mods", {}).items():
        schema_path = MODS_DIR / name / "settings.schema.json"
        settings = entry.get("settings", {})
        if schema_path.is_file():
            schema = json.loads(schema_path.read_text(encoding="utf-8"))
            errors += validate(settings, schema, schema, f"/mods/{name}/settings")
        elif settings and (MODS_DIR / name).is_dir():
            errors.append(f"/mods/{name}/settings: mod {name} takes no settings")
    return errors


def session_rules(mode: str) -> str:
    """Return the Steps and Pitfalls sections of modes/<mode>.md, the single source of an always-on mode's rules."""
    text = (SKILL_DIR / "modes" / f"{mode}.md").read_text(encoding="utf-8")
    sections = re.split(r"(?m)^(?=## )", text)
    kept = [s.strip() for s in sections if s.startswith(("## Steps", "## Pitfalls"))]
    text = "\n\n".join(kept)
    return re.sub(r"\n+Next:.*$", "", text)  # the mode's Next line is for the router, not for every session


def builtin_modes() -> set[str]:
    return {mode.stem for mode in (SKILL_DIR / "modes").glob("*.md")}


def remote_session(env=None) -> bool:
    """True in a session opened from outside the machine through Claude Code's Remote Control: a phone, the web
    app, or an agent app that hands work to this computer. Measured on Claude Code 2.1.332: such a session has
    CLAUDE_CODE_ENTRYPOINT=sdk-cli and CLAUDE_CODE_BRIDGE_* variables, and a terminal session has neither.
    JSMD_REMOTE=1 forces it, for a server that sets it and for tests."""
    env = os.environ if env is None else env
    if env.get("JSMD_REMOTE") == "1":
        return True
    return env.get("CLAUDE_CODE_ENTRYPOINT") == "sdk-cli" and any(key.startswith("CLAUDE_CODE_BRIDGE_") for key in env)


# A mod named here is on only while its test holds, and `session` prints its rules.md when the session starts, so
# they apply before the skill is loaded.
SESSION_MODS = {"remote": remote_session}


def is_mod(root: Path) -> bool:
    return (root / "modes.md").is_file() or (root / "rules.md").is_file()


def mod_entries(data: dict, every: bool = False) -> tuple[list[dict], list[str]]:
    """Turn the `mods` section into extension entries; a name with no folder in mods/ is an error. A mod in
    SESSION_MODS is left out while its test fails, unless `every` (for `check`)."""
    entries, errors = [], []
    for name, entry in data.get("mods", {}).items():
        root = MODS_DIR / name
        if not is_mod(root):
            known = ", ".join(sorted(p.name for p in MODS_DIR.iterdir() if is_mod(p)))
            errors.append(f"mods/{name}: no such mod (available: {known or 'none'})")
            continue
        if not every and name in SESSION_MODS and not SESSION_MODS[name]():
            continue
        entries.append({"dir": str(root), **({"only_in": entry["only_in"]} if "only_in" in entry else {})})
    return entries, errors


def mod_problems(data: dict) -> list[str]:
    """What `check` refuses beyond the schema: an unknown mod, or a mod or extension that cannot be loaded."""
    mods, errors = mod_entries(data, every=True)
    return errors + load_extensions(mods + data.get("extensions", []))[1]


def session_mod_rules(data: dict, cwd: Path) -> list[str]:
    """The rules.md of each SESSION_MODS mod that is on, active in cwd, and whose test holds."""
    lines = []
    for name in SESSION_MODS:
        entry = data.get("mods", {}).get(name)
        rules = MODS_DIR / name / "rules.md"
        if entry is None or not SESSION_MODS[name]() or not is_active(entry, cwd) or not rules.is_file():
            continue
        lines += ["", f"## Rules of the jsmd {name} mod", "", f"From {rules}, on top of the shared rules, in every reply:", "",
                  rules.read_text(encoding="utf-8").strip()]
    return lines


def table_rows(text: str) -> list[list[str]]:
    """Return the cells of each body row of the first Markdown table, header and separator dropped."""
    rows = []
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("|"):
            if rows:
                break
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if not all(set(cell) <= set("-: ") for cell in cells):
            rows.append(cells)
    return rows[1:]


def read_overrides(root: Path) -> tuple[dict, list[str]]:
    """Return {template name: replacement path} from <root>/overrides/, or the errors for files it may not hold."""
    folder = root / "overrides"
    if not folder.is_dir():
        return {}, []
    found, errors = {}, []
    for path in sorted(folder.iterdir()):
        if path.name not in REPLACEABLE:
            errors.append(f"{path}: templates/{path.name} cannot be replaced (replaceable: "
                          f"{', '.join(REPLACEABLE)}); scripts read the others or they carry a guard")
        elif not path.is_file():
            errors.append(f"{path}: must be a file")
        else:
            found[path.name] = path
    return found, errors


class Unreadable(Exception):
    """A file of an extension that cannot be read as UTF-8 text, or its folder under a `~user` with no home folder."""


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise Unreadable(f"{path}: cannot be read as UTF-8 ({error})") from None


def read_extension(entry: dict) -> tuple[dict | None, list[str]]:
    """read_extension_files, with a file that cannot be read as UTF-8, or a folder of a `~user` with no home folder,
    reported as that extension's error."""
    try:
        return read_extension_files(entry)
    except Unreadable as error:
        return None, [str(error)]


def canonical_group(cell: str) -> str | None:
    """The command table's label a Group cell names (case and `**` ignored), "" for an empty cell, None for a
    label the table does not have, a cell of only asterisks included."""
    if not cell.strip():
        return ""
    cell = cell.strip().strip("*").strip()
    return next((label for label in command_groups() if cell and label.lower() == cell.lower()), None)


def read_extension_files(entry: dict) -> tuple[dict | None, list[str]]:
    """Return the extension's dir, routing rows, rules text, and template overrides, or the errors that make it
    unusable. modes.md is optional for a folder that only adds rules or overrides."""
    root = home_path(entry["dir"], "extensions[].dir", Unreadable)
    table = root / "modes.md"
    if not root.is_dir():
        return None, [f"{root}: extension directory not found"]
    overrides, errors = read_overrides(root)
    rules = root / "rules.md"
    if not table.is_file():
        if not overrides and not rules.is_file():
            return None, errors + [f"{table}: missing routing table (needed unless the folder has rules.md or "
                                   f"overrides/)"]
        if (root / "modes").is_dir() and any((root / "modes").glob("*.md")):
            errors.append(f"{table}: missing routing table for the files in {root / 'modes'}")
        text = read_text(rules).strip() if rules.is_file() else ""
        return (None, errors) if errors else ({"dir": root, "rows": [], "rules": text, "overrides": overrides}, [])
    rows = []
    parsed = table_rows(read_text(table))
    if not parsed:
        errors.append(f"{table}: no rows in a | Mode | Use when | Not when | table")
    for cells in parsed:
        name = cells[0].strip("`")
        group = canonical_group(cells[3]) if len(cells) == 4 else ""
        if len(cells) not in (3, 4):
            errors.append(f"{table}: row {name!r} needs 3 or 4 cells (Mode, Use when, Not when, optional Group)")
        elif not MODE_NAME.match(name):
            errors.append(f"{table}: mode name {name!r} must match {MODE_NAME.pattern}")
        elif name in (row[0] for row in rows):
            errors.append(f"{table}: mode {name} is listed twice")
        elif not (root / "modes" / f"{name}.md").is_file():
            errors.append(f"{table}: mode {name} has no file modes/{name}.md")
        elif len(cells) == 4 and cells[3] and group is None:
            errors.append(f"{table}: mode {name} names group {cells[3].strip('*') or cells[3]}; use one of: "
                          f"{', '.join(command_groups())}")
        else:
            rows.append((name, cells[1], cells[2], group or None))
    listed = {cells[0].strip("`") for cells in parsed}
    for path in sorted((root / "modes").glob("*.md")):
        if path.stem not in listed:
            errors.append(f"{path}: not listed in {table}")
    text = read_text(rules).strip() if rules.is_file() else ""
    return (None, errors) if errors else ({"dir": root, "rows": rows, "rules": text, "overrides": overrides}, [])


@functools.lru_cache(maxsize=None)
def places(cwd: Path) -> tuple[Path, ...]:
    """cwd, plus the same folder in the main checkout when cwd is inside a linked worktree, so a worktree created
    outside the repo's folder still gets the settings scoped to the repo."""
    here = cwd.resolve()
    try:
        result = subprocess.run(["git", "-C", str(here), "rev-parse", "--path-format=absolute", "--show-toplevel",
                                 "--git-common-dir"], capture_output=True, encoding="utf-8", timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return (here,)
    lines = result.stdout.splitlines()
    if result.returncode != 0 or len(lines) != 2:
        return (here,)
    top, common = Path(lines[0]).resolve(), Path(lines[1]).resolve()
    if common.name != ".git" or common.parent == top or top not in (here, *here.parents):
        return (here,)
    return (here, common.parent / here.relative_to(top))


def is_active(entry: dict, cwd: Path) -> bool:
    if "only_in" not in entry:
        return True
    for here in places(cwd):
        for prefix in entry["only_in"]:
            try:
                base = Path(prefix).expanduser().resolve()
            except (RuntimeError, UnicodeError, FileNotFoundError):  # `~user` with no such user, or `.` in a current
                # folder that was deleted: no folder is inside it
                continue
            if here == base or base in here.parents:
                return True
    return False


def load_extensions(entries: list[dict]) -> tuple[list[dict], list[str]]:
    """Read extensions in order; one that fails, reuses a taken mode name, or replaces a template another one
    already replaces, is dropped with its errors."""
    owners = {**{name: SKILL_DIR / "modes" / f"{name}.md" for name in builtin_modes()}, **RESERVED}
    replaced: dict[str, Path] = {}
    loaded, errors = [], []
    for entry in entries:
        extension, problems = read_extension(entry)
        if extension:
            for name, *_ in extension["rows"]:
                if name in owners:
                    problems.append(f"{extension['dir'] / 'modes' / f'{name}.md'}: mode {name} "
                                    f"is already taken by {owners[name]}")
            for name, path in extension["overrides"].items():
                if name in replaced:
                    problems.append(f"{path}: templates/{name} is already replaced by {replaced[name]}")
        if problems:
            errors += problems
            continue
        owners.update({name: extension["dir"] / "modes" / f"{name}.md" for name, *_ in extension["rows"]})
        replaced.update(extension["overrides"])
        loaded.append(extension)
    return loaded, errors


CONDUCT = {
    "asks": {
        "thread": "A question other people must answer goes in its own message in the subject's thread; a status, "
                  "standup or update only says it was asked.",
        "inline": "A question other people must answer goes inside the status or update that raised it.",
        "ask": "A question other people must answer, found while writing a status: ask the user whether it goes in "
               "a thread or inside the status.",
    },
    "drafts": {
        "here": "A message about an item another session works on is drafted in this session.",
        "owner": "A message about an item another session works on is drafted by that session; ask it. When that "
                 "session cannot be reached or does not answer, say so and ask the user.",
        "ask": "A message about an item another session works on: ask the user which session drafts it.",
    },
    "relayed": {
        "verify": "A fact another agent or session reported is read in its primary source before you state it.",
        "mark": "A fact another agent or session reported may be stated unread, marked `(to confirm: <source>)` "
                "with the session or agent that reported it (shared rule 1).",
        "ask": "A fact another agent or session reported: ask the user whether to verify it before stating it.",
    },
    "offer": {
        "ask": "A mode the router asks before starting: ask in one line, naming the mode and its arguments, and run "
               "it on a plain yes.",
        "suggest": "A mode the router asks before starting is only suggested, as `/jsmd <mode> <arguments>`, for the "
                   "user to type; a yes to it is not a start. A never-unasked mode on a request to execute is "
                   "suggested the same way, instead of the four-option question.",
    },
    "questions": {
        "one": "An interview (grill, config) asks one question per message.",
        "rounds": "An interview (grill, config) asks in rounds: every question that can be asked now, in one "
                  "message, numbered, each with its recommended answer and one reason. A bare yes accepts them "
                  "all; an answer by number settles only that question.",
    },
}


def conduct_text(data: dict, cwd: Path) -> str:
    conduct = data.get("conduct", {})
    lines = [CONDUCT[key][conduct[key]] for key in CONDUCT if key in conduct]
    start = ", ".join(f"`{mode}`" for mode in dict.fromkeys(conduct.get("start", [])))
    if start:
        lines.append(f"The user added these modes to the ones a plain request starts by itself: {start}. For one of "
                     "them, say in one line the command you took it as, verb and arguments included, then run it. "
                     "Every other mode starts as its tier in the router says, and a mod or extension mode starts "
                     "only when the user types it.")
    rules = [f"When {rule['when']}: {rule['do']}" for rule in conduct.get("rules", []) if is_active(rule, cwd)]
    lines += rules
    if not lines:
        return ""
    if rules:
        header = ("The user's conduct settings, on top of the shared rules (which win on conflict; shared rule 7 "
                  "says when a rule here is a standing yes for this rule's own ask only):")
    else:
        header = "The user's conduct settings, on top of the shared rules (which win on conflict):"
    return "\n".join([header, ""] + [f"- {line}" for line in lines])


COMMANDS_PATH = SKILL_DIR / "templates" / "commands.md"


def mode_verbs(text: str, mode: str, prose: bool = True) -> set[str]:
    """The verbs a mode file defines: the first word of a lowercase `## ` heading, the first backticked word of
    each row under `## Verbs`, and, unless prose is False, the word after `/jsmd <mode> ` or after `<mode> ` at the
    start of a backticked span. A number, a placeholder, or an `Other` heading gives none. An extension's file is
    read with prose False: no test checks its table row, so a sentence must not turn into a verb."""
    word = r"([a-z][a-z-]*)\b(?![<\[])"
    verbs = set(re.findall(rf"^## {word}", text, re.MULTILINE))
    table = re.search(r"^## Verbs\n(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL)
    for cells in table_rows(table.group(1)) if table else []:
        match = re.match(r"`([a-z][a-z-]*)\b", cells[0])
        if match:
            verbs.add(match.group(1))
    if not prose:
        return verbs
    name = re.escape(mode)
    verbs |= set(re.findall(rf"/jsmd {name} {word}", text))
    verbs |= set(re.findall(rf"`{name} {word}", text))
    return verbs


def command_groups(path: Path = COMMANDS_PATH) -> list[str]:
    """The group labels of the command table, in order: the bold text in the first cell of each row that has one."""
    groups = []
    for line in read_text(path).splitlines():
        match = re.match(r"\|\s*\*\*([^*|]+)\*\*\s*\|", line)
        if match:
            groups.append(match.group(1).strip())
    return groups


def modes_text(extensions: list[dict], cwd: Path) -> str:
    lines = []
    if any(extension["rows"] for extension in extensions):
        lines = [f"jsmd mod and extension modes active in {cwd}:", "",
                 "| Mode | Use when | Not when | File |", "|---|---|---|---|"]
    for extension in extensions:
        for name, use, avoid, *_ in extension["rows"]:
            lines.append(f"| `{name}` | {use} | {avoid} | {extension['dir'] / 'modes' / f'{name}.md'} |")
    overrides = [(name, path) for extension in extensions for name, path in sorted(extension["overrides"].items())]
    if overrides:
        lines += ["", f"jsmd templates replaced in {cwd}: fill the replacement instead of the skill's file; a field "
                  "the mode's steps write or read keeps its name.", ""]
        lines += [f"- templates/{name} → {path}" for name, path in overrides]
    for extension in extensions:
        if extension["rules"]:
            lines += ["", f"Rules from {extension['dir'] / 'rules.md'}, on top of the shared rules:",
                      "", extension["rules"]]
    return "\n".join(lines).strip("\n")


def active(path: Path, cwd: Path) -> tuple[dict | None, list[dict], list[str], list[str]]:
    """The settings, the mods and extensions loaded for cwd, why each other one was skipped, and the settings'
    own errors (when there are any, nothing else is loaded). Shared by `modes` and `commands`."""
    data, errors = load(path)
    if errors:
        return None, [], [], errors
    loaded, problems = active_extensions(data or {}, cwd)
    return data, loaded, problems, []


def active_extensions(data: dict, cwd: Path) -> tuple[list[dict], list[str]]:
    """The mods and extensions active in cwd, loaded, and the problems that dropped any of them."""
    mods, mod_errors = mod_entries(data)
    entries = [e for e in mods + data.get("extensions", []) if is_active(e, cwd)]
    loaded, problems = load_extensions(entries)
    return loaded, mod_errors + problems


def invalid_line(path: Path) -> str:
    return (f"jsmd settings at {path} are invalid, so no mod, extension, or conduct setting was loaded. "
            f"Run: python3 {Path(__file__)} check")


LEAD_FILE = SKILL_DIR / "modes" / "lead.md"


def shell_word(text: str) -> str:
    """text as one word of a shell command. One with a byte that is not UTF-8 is written as `$'caf\\xe9'`: escaped by
    the print, the command would name another file."""
    try:
        text.encode("utf-8")
        return shlex.quote(text)
    except UnicodeEncodeError:
        return "$'" + re.sub(r"[^\w/. -]", lambda char: f"\\x{ord(char.group()):02x}",
                             os.fsencode(text).decode("latin-1"), flags=re.ASCII) + "'"


def check_command(roles: Path, path: Path | None) -> str:
    """The roles.py check the router runs, reading the settings file in use: whenever JSMD_CONFIG is set, or the
    file is not the usual one, the command names it with JSMD_CONFIG, so the check reads the same role map as this
    call whatever the shell it runs in holds."""
    command = f"python3 {shlex.quote(str(roles / 'scripts' / 'roles.py'))} check"
    with contextlib.suppress(Refused):  # no usual place, with no home folder: name the file
        if path is None or (not os.environ.get("JSMD_CONFIG")
                            and path.expanduser().resolve() == default_path().resolve()):
            return command
    return f"JSMD_CONFIG={shell_word(str(path.expanduser().resolve()))} {command}"


def call_route(data: dict, loaded: list[dict], cwd: Path, path: Path | None = None) -> dict | None:
    """Where a message opening with lead.call goes: the roles mod's orchestrate (auto under lead.call_mode auto)
    when that mod loaded here with its orchestrate mode, after the check its rules ask for; else lead. None when
    lead.call is unset. The role map is not read here: `roles.py check` validates it, and the router runs it."""
    lead = data.get("lead") or {}
    call = lead.get("call")
    if not call:
        return None
    roles = MODS_DIR / "roles"
    for extension in loaded:
        if Path(extension["dir"]) == roles and any(row[0] == "orchestrate" for row in extension["rows"]):
            mode = "orchestrate auto" if lead.get("call_mode") == "auto" else "orchestrate"
            return {"call": call, "mode": mode, "file": roles / "modes" / "orchestrate.md",
                    "check": check_command(roles, path), "reason": None}
    entry = (data.get("mods") or {}).get("roles")
    reason = None
    if isinstance(entry, dict) and is_active(entry, cwd):
        reason = "the roles mod did not load here; see the `jsmd extension skipped:` line"
    return {"call": call, "mode": "lead", "file": LEAD_FILE, "check": None, "reason": reason}


def call_text(route: dict) -> str:
    """The Call line of `modes`: the mode the router takes for the call, and the check that route waits on."""
    head = f"Call: a message that opens with '{route['call']}', in any case, and a comma or colon names "
    if route["mode"] == "lead":
        return head + f"`lead` ({route['file']})" + (f" — {route['reason']}" if route["reason"] else "")
    return head + (f"`{route['mode']}` ({route['file']}) once `{route['check']}` passes; when it fails, show its "
                   f"error and take `lead` ({LEAD_FILE}), saying why")


def git_common_dir(folder: Path) -> Path | None:
    """The git dir every worktree of folder's repository shares: the same for two folders only in one repository.
    A plain clone's root costs no git call; any other folder costs one, short, since `modes` waits on it."""
    if (folder / ".git").is_dir():
        return (folder / ".git").resolve()
    if not folder.is_dir():
        return None
    try:
        result = subprocess.run(["git", "-C", str(folder), "rev-parse", "--path-format=absolute", "--git-common-dir"],
                                capture_output=True, encoding="utf-8", timeout=2)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return Path(result.stdout.strip()).resolve() if result.returncode == 0 and result.stdout.strip() else None


def deployed_text(data: dict, cwd: Path) -> str:
    """The Deployed line of `modes`, empty when cwd is in no repo under deployed.repos. The ref is not resolved:
    `deployed.py ref` does that, and this runs at every mode start. An entry is named by the first of its names that
    deployed.py resolves to it, since that script takes the first entry a name fits; one with none is left out, and
    so is one whose path cannot be read."""
    entries = []
    for entry in data.get("deployed", {}).get("repos", []):
        with contextlib.suppress(OSError, RuntimeError, ValueError):  # expanduser: no such user
            path = Path(entry["path"]).expanduser()
            entries.append((entry, path, (entry.get("name"), path.name, str(path), entry["path"])))
    here = git_common_dir(cwd) if entries else None
    found = []
    for index, (entry, path, names) in enumerate(entries):
        with contextlib.suppress(OSError, RuntimeError, ValueError):
            if here and git_common_dir(path) == here:
                taken = {name for _, _, earlier in entries[:index] for name in earlier}
                name = next((name for name in names if name and name not in taken), None)
                if name:
                    found.append(f"`{name}` at `{entry['ref']}`")
    if not found:
        return ""
    return (f"Deployed: {', '.join(found)}. Read what runs in production, code and configuration, through "
            "`scripts/deployed.py` (shared rule 3), never from the working tree.")


def command_modes(path: Path | None, cwd: Path) -> int:
    try:
        path, cwd = settings_path(path, "--file"), home_path(cwd or current_folder(), "--cwd")
        data, loaded, problems, invalid = active(path, cwd)
        if invalid:
            print(invalid_line(path))
            return 0
        for problem in problems:
            print(f"jsmd extension skipped: {problem}")
        parts = [modes_text(loaded, cwd)] if loaded else []
        route = call_route(data or {}, loaded, cwd, path)
        if route:
            parts.append(call_text(route))
        deployed = deployed_text(data or {}, cwd)
        if deployed:
            parts.append(deployed)
        conduct = conduct_text(data or {}, cwd)
        if conduct:
            parts.append(conduct)
        if parts:
            print(("\n" if problems else "") + "\n\n".join(parts))
    except Exception as error:  # the router calls this on every invocation and must keep working
        print(f"jsmd extensions could not be read ({error.__class__.__name__}: {error}).")
    return 0


YOUR_MODES = "Your modes"
DEFAULTS_LEGEND = "The table shows the defaults; `/jsmd` prints it with your conduct settings applied."
COMMAND_ROW = re.compile(r"^`/jsmd ([a-z][a-z-]*)\b")


def extension_row(extension: dict, name: str, use: str) -> list[str]:
    """The command-table cells (command, what you get, starts) for one extension mode, verbs read from its file."""
    try:
        verbs = mode_verbs(read_text(extension["dir"] / "modes" / f"{name}.md"), name, prose=False)
    except Unreadable:
        verbs = set()
    command = " · ".join([f"`/jsmd {name}`"] + [f"`{verb}`" for verb in sorted(verbs)])
    return [command, use, "you"]


def commands_text(data: dict | None, loaded: list[dict]) -> str:
    """The command table of templates/commands.md for the active mods and extensions and the conduct settings."""
    lines = read_text(COMMANDS_PATH).splitlines()
    first = next(n for n, line in enumerate(lines) if line.startswith("|"))
    last = max(n for n, line in enumerate(lines) if line.startswith("|"))
    head, body = lines[first:first + 2], lines[first + 2:last + 1]
    mod_modes = {name for ext in loaded if Path(ext["dir"]).parent == MODS_DIR for name, *_ in ext["rows"]}
    groups: list[tuple[str, list[list[str]]]] = []
    for line in body:
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        label = re.match(r"\*\*(.+)\*\*$", cells[0])
        if label or not groups:
            groups.append((label.group(1) if label else "", []))
        mode = COMMAND_ROW.match(cells[1])
        if mode and "(mod `" in cells[2] and mode.group(1) not in mod_modes:
            continue  # a mod that is off, or outside its only_in
        groups[-1][1].append(cells[1:])
    conduct = (data or {}).get("conduct", {})
    started = list(dict.fromkeys(conduct.get("start", [])))
    suggest = conduct.get("offer") == "suggest"
    changed = set()
    for _, rows in groups:
        for row in rows:
            mode = COMMAND_ROW.match(row[0])
            if not mode or "(mod `" in row[1]:
                continue
            if mode.group(1) in started and row[2] != "itself":
                row[2] = "itself"
                changed.add("start")
            elif suggest and row[2] == "asks":
                row[2] = "you"
                changed.add("offer")
    extra: list[list[str]] = []
    for ext in loaded:
        if Path(ext["dir"]).parent == MODS_DIR:
            continue
        for name, use, _, group in ext["rows"]:
            cells = extension_row(ext, name, use)
            target = next((rows for label, rows in groups if label == group), None)
            if target is None:
                extra.append(cells)
                continue
            at = next((n for n, row in enumerate(target) if row[0].startswith("`/jsmd` ")), len(target))
            target.insert(at, cells)
    if extra:
        groups.append((YOUR_MODES, extra))
    table = [*head]
    for label, rows in groups:
        for n, row in enumerate(rows):
            cells = [f"**{label}**" if n == 0 else "", *row]
            table.append("|" + "|".join(f" {cell} " if cell else " " for cell in cells) + "|")
    text = "\n".join(lines[:first] + table + lines[last + 1:]).rstrip("\n")
    notes = []
    if "start" in changed:
        notes.append("the modes in `conduct.start` start by themselves")
    if "offer" in changed:
        notes.append("`conduct.offer: suggest` makes every asks-first mode `you`")
    if notes:  # the legend's "shows the defaults" is no longer true
        text = text.replace(DEFAULTS_LEGEND, f"Starts includes your conduct settings: {'; '.join(notes)}.")
    return text


def command_commands(path: Path | None, cwd: Path) -> int:
    try:
        path, cwd = settings_path(path, "--file"), home_path(cwd or current_folder(), "--cwd")
        data, loaded, problems, invalid = active(path, cwd)
        out = [f"jsmd extension skipped: {problem}" for problem in problems]
        out += [""] if problems else []
        out.append(commands_text(data, loaded))
        if invalid:
            out += ["", invalid_line(path)]
        print("\n".join(out))
    except Exception as error:  # the router calls this when the user types /jsmd and must keep working
        print(f"jsmd command table could not be read ({error.__class__.__name__}: {error}).")
    return 0


def language_line(data: dict) -> str:
    language = data.get("reply", {}).get("language")
    if not language:
        return ""
    return (f"Reply in {language}. This covers progress lines between tool calls and replies to task "
            "notifications, whatever language the tool output or the notification is in. Text written for "
            "others (a drafted message, a commit, a PR body, a file) keeps the language its mode or repo sets.")


def session_text(data: dict, path: Path, cwd: Path | None = None) -> str:
    reply = data.get("reply", {})
    lines = [f"jsmd settings, always on (source: {path}):"]
    if language_line(data):
        lines.append(f"- {language_line(data)}")
    lines += [f"- {note}" for note in reply.get("notes", [])]
    call = data.get("lead", {}).get("call")
    if call:
        try:  # the hook must never fail: on any error the call is announced as lead, as before mods
            route = call_route(data, active_extensions(data, cwd or Path.cwd())[0], cwd or Path.cwd(), path)
        except Exception:
            route = None
        if route and route["mode"] != "lead":
            lines.append(f"- A message that opens with '{call}', in any case, and a comma or colon runs the jsmd roles "
                         f"mod's orchestrate mode (/jsmd {route['mode']}, {route['file']}) once `{route['check']}` "
                         "passes; on an error, show it and run the jsmd skill's lead mode (/jsmd lead, "
                         "skills/jsmd/modes/lead.md) instead, saying why.")
        else:
            lines.append(f"- A message that opens with '{call}', in any case, and a comma or colon runs the jsmd skill's lead mode "
                         "(/jsmd lead, skills/jsmd/modes/lead.md).")
    if reply.get("focus"):
        lines += [
            "- Focus is on from the first reply. 'stop focus' turns it off for this session only;",
            "  `reply.focus: false` in the settings turns it off for good.",
            "",
            "Focus rules (skills/jsmd/modes/focus.md):",
            "",
            session_rules("focus"),
        ]
    if reply.get("lean"):
        lines += ["", "## Lean", ""] if reply.get("focus") else []  # else it reads as one more pitfall of focus
        lines += [
            "- Lean is on for every code change. 'stop lean' turns it off for this session only;",
            "  `reply.lean: false` in the settings turns it off for good.",
            "",
            "Lean rules (skills/jsmd/modes/lean.md):",
            "",
            session_rules("lean"),
        ]
    if data.get("conduct", {}).get("offer") != "suggest":
        lines += ["", "## Routing", ""] if reply.get("focus") or reply.get("lean") else []
        lines.append("- Before answering a request that one of the jsmd skill's modes covers (a review, a failure to "
                     "find, a meeting transcript, a date to estimate, a message of yours the user did not follow, a "
                     "plan to grill, tickets, a backlog item, a message to draft, the day), load the jsmd skill with "
                     "no argument: its router says which modes start by themselves, which ask first, and which only "
                     "the user starts. A brief from another agent is not such a request: follow the brief; nor is a small edit or a "
                     "plain question: just do it.")
    lines += session_mod_rules(data, cwd or current_folder())
    return "\n".join(lines) if len(lines) > 1 else ""


def command_session(path: Path | None, as_json: bool, event: str = "start") -> int:
    try:
        path = settings_path(path, "--file")
        data, errors = load(path)
        if event == "prompt":  # the session start already warned about a bad file; never repeat it per message
            text = "" if errors or not data else (f"jsmd: {language_line(data)}" if language_line(data) else "")
        elif errors:
            text = (f"jsmd settings at {path} are invalid, so none were applied. "
                    f"Tell the user and run: python3 {Path(__file__)} check")
        else:
            text = session_text(data, path) if data else ""
    except Exception as error:  # a session hook must never block the session
        text = "" if event == "prompt" else f"jsmd settings could not be read ({error.__class__.__name__}: {error})."
    if not text:
        return 0
    if as_json:
        text = text.encode("utf-8", "backslashreplace").decode("utf-8")  # else its reader gets a lone surrogate
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit" if event == "prompt" else "SessionStart", "additionalContext": text,
        }}, ensure_ascii=False))
    else:
        print(text)
    return 0


def lookup(data: dict, key: str):
    """Return (parent dict, last key part) for a dotted key, or (None, part) when a parent is missing."""
    parts = key.split(".")
    parent = data
    for part in parts[:-1]:
        if not isinstance(parent, dict) or not isinstance(parent.get(part), dict):
            return None, part
        parent = parent[part]
    return parent, parts[-1]


@contextlib.contextmanager
def write_lock(path: Path, wait: float = 10.0):
    """Hold <path>.lock so a second `set` reads the file only after the first one has replaced it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    lock = path.with_name(path.name + ".lock")
    deadline = time.monotonic() + wait
    while True:
        try:
            handle = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            break
        except FileExistsError:
            try:
                stale = time.time() - lock.stat().st_mtime > 60  # left behind by a killed writer
            except FileNotFoundError:  # released between the open and the stat: try again
                continue
            if stale:
                lock.unlink(missing_ok=True)
            elif time.monotonic() > deadline:
                raise TimeoutError(f"{lock} is held by another write; retry, or delete it if no write is running")
            time.sleep(0.05)
    try:
        yield
    finally:
        os.close(handle)
        lock.unlink(missing_ok=True)


def command_write(path: Path, key: str, raw: str | None) -> int:
    """Set (raw is JSON) or unset (raw is None) one key; write only when the result validates."""
    try:
        target = write_target(path)
        with write_lock(target):
            if write_target(path) != target:
                raise Refused(f"{path}: now links to another file than the one it waited for; nothing written, retry")
            return write_locked(path, target, key, raw)
    except Refused as error:
        print(error, file=sys.stderr)
        return 1
    except OSError as error:  # TimeoutError is one
        print(error if str(path) in str(error) else f"{path}: {error}", file=sys.stderr)
        return 1


def write_target(path: Path) -> Path:
    """The file a write reads, locks, and replaces: path itself, but when path is a link to a file, that file, so the
    link survives the replace. A link that cannot be followed to an existing file is refused."""
    if not os.path.islink(path):
        return path
    try:
        target = path.resolve(strict=True)
    except (OSError, RuntimeError):  # RuntimeError: a loop of links, before Python 3.13
        raise Refused(f"{path}: a link to {os.readlink(path)}, which cannot be opened; nothing written") from None
    return target if target.is_file() else path


def write_locked(path: Path, target: Path, key: str, raw: str | None) -> int:
    data, errors = load(target)
    # A renamed mode is the only error a write may fix (the result must validate, checked below); any other comes
    # before every check that assumes a valid file.
    if errors and not all(renamed_mode_error(data, error) for error in errors):
        print("\n".join(errors), file=sys.stderr)
        print("The file is already invalid; fix it before changing it.", file=sys.stderr)
        return 1
    data = data if data is not None else {"$schema": SCHEMA_URL, "version": 1}
    touches_mods = key.split(".")[0] in ("mods", "extensions")
    broken_before = set(mod_problems(data)) if touches_mods else set()
    if raw is not None:
        try:
            value = parse_json(raw)
        except json.JSONDecodeError:
            print(f"{raw!r} is not JSON; quote strings, as in '\"develop\"'", file=sys.stderr)
            return 1
        parent = data
        for part in key.split(".")[:-1]:
            child = parent.setdefault(part, {})
            if not isinstance(child, dict):
                print(f"{key}: {part} holds a {type(child).__name__}, not an object", file=sys.stderr)
                return 1
            parent = child
        parent[key.split(".")[-1]] = value
    else:
        parent, last = lookup(data, key)
        if parent is None or last not in parent:
            print(f"{key}: not set", file=sys.stderr)
            return 1
        del parent[last]
    errors = problems(data)
    if not errors and touches_mods:
        # Only what this edit breaks: an entry already broken must not block its own unset or another edit.
        errors = [error for error in mod_problems(data) if error not in broken_before]
    if errors:
        print("\n".join(errors), file=sys.stderr)
        print(f"Nothing written to {path}.", file=sys.stderr)
        return 1
    target.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():  # the backup sits beside the path as written, a link included
        path.with_name(path.name + ".bak").write_bytes(path.read_bytes())
    # half of a surrogate pair, which the file may hold as `\ud83d`, is written back so
    text = (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode("utf-8", "backslashreplace")
    handle, temporary = tempfile.mkstemp(dir=target.parent, prefix=target.name + ".", suffix=".tmp")
    with os.fdopen(handle, "wb") as out:
        out.write(text)
    os.replace(temporary, target)
    print(f"{path}: {'set' if raw is not None else 'unset'} {key}")
    return 0


def merge(base: dict, over: dict) -> dict:
    merged = dict(base)
    for key, value in over.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def in_effect(section: dict, parts: tuple[str, ...], cwd: Path) -> dict:
    """Return the section's parts with every override active in cwd merged in, in order."""
    habits = {key: section[key] for key in parts if key in section}
    for override in section.get("overrides", []):
        if is_active(override, cwd):
            habits = merge(habits, {key: override[key] for key in parts if key in override})
    return habits


def git_habits(git: dict, cwd: Path) -> dict:
    return in_effect(git, GIT_PARTS, cwd)


def main_checkout(cwd: Path) -> tuple[Path, Path] | None:
    """The main checkout's root and the shared git dir, also from inside a linked worktree; None outside a repo.

    A git dir not named `.git` (`--separate-git-dir`, a bare repo) does not record where the main checkout is, so a
    linked worktree of one exits with an error instead of standing in for it.
    """
    try:
        result = subprocess.run(["git", "-C", str(cwd), "rev-parse", "--path-format=absolute", "--show-toplevel",
                                 "--git-dir", "--git-common-dir"], capture_output=True, encoding="utf-8", timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    lines = result.stdout.splitlines()
    if result.returncode != 0 or len(lines) != 3:
        return None
    top, git_dir, common = (Path(line).resolve() for line in lines)
    if common.name == ".git":
        return common.parent, common
    if git_dir == common:
        return top, common
    raise SystemExit(f"{cwd}: the main checkout of a repo whose git dir is {common} is unknown; run this there")


def file_state(path: Path) -> str:
    if not path.exists():
        return "missing"
    if not path.is_file():
        return "other"
    with path.open(encoding="utf-8", errors="replace") as handle:
        return "ours" if handle.readline().startswith(BACKLOG_MARKER) else "other"


PROBE = "jsmd-probe"  # a file name inside a folder that may not exist yet, asked about, never written


def last_matches(root: Path, path: Path, folder: bool) -> list[tuple[bytes, bytes]] | None:
    """For the path (and, for a folder, the path with a trailing slash and a file inside it): the source and the
    pattern of the last gitignore line that matches it, empty when none does."""
    targets = [os.fsencode(path)] + ([os.fsencode(path) + b"/", os.fsencode(path / PROBE)] if folder else [])
    try:
        result = subprocess.run(["git", "-C", str(root), "check-ignore", "-v", "-n", "-z", "--stdin", "--no-index"],
                                input=b"".join(target + b"\0" for target in targets), capture_output=True,
                                timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    fields = result.stdout.split(b"\0")  # per path: source, line, pattern, path (empty fields when nothing matched)
    if result.returncode not in (0, 1) or len(fields) < 4 * len(targets):
        return None
    return [(fields[4 * i], fields[4 * i + 2]) for i in range(len(targets))]


def is_ignored(root: Path, path: Path, folder: bool = False) -> bool | None:
    """Whether git ignores the path, as `git status` would treat what gets written there.

    A path whose last matching pattern is a `!` is not ignored. A folder counts as ignored only when a pattern
    excludes the folder itself, which no later `!` can undo: its bare name matches (`/dir`, `/parent/*`), or with a
    trailing slash, so that `/dir/` matches before the folder exists, it matches a pattern that does not end in a
    component of only `*` (`/dir/*`, `/dir/**/`), since those take only its contents."""
    matches = last_matches(root, path, folder)
    if matches is None:
        return None
    patterns = [pattern for _, pattern in matches]
    excludes = [bool(pattern) and not pattern.startswith(b"!") for pattern in patterns]
    if folder and excludes[0] and not excludes[2]:  # `!dir/` takes back what `/parent/*` matched, unseen until
        return False                                  # the folder exists; a file inside it shows the outcome
    if not folder or excludes[0]:
        return excludes[0]
    last = patterns[1].rstrip(b"/").rsplit(b"/", 1)[-1]
    return excludes[1] and not (last and set(last) == {ord("*")})


def negation_in_tree(root: Path, path: Path) -> bool:
    """Whether a .gitignore between the repo root and the path's parent has a `!` line: only one there can take a
    folder back over a line in .git/info/exclude."""
    folder = root
    for part in (None, *path.relative_to(root).parts[:-1]):
        folder = folder / part if part else folder
        try:
            lines = (folder / ".gitignore").read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        if any(line.startswith("!") for line in lines):
            return True
    return False


def taken_back_in_tree(root: Path, path: Path, folder: bool = False) -> str | None:
    """`source:pattern` when a `!` in a .gitignore of the repo's tree takes the path back. A .gitignore wins over
    .git/info/exclude, so no line added there can exclude the path. A folder that does not exist yet hides a
    folder-only `!dir/` from git: when its name is excluded but a file inside it is not, some `!` takes it back,
    and this says so without being able to name the line."""
    matches = last_matches(root, path, folder) or []
    if folder and len(matches) == 3 and negation_in_tree(root, path):
        (source, pattern), probe = matches[0], matches[2][1]
        if pattern and not pattern.startswith(b"!") and not (probe and not probe.startswith(b"!")):
            return f"a `!` after {os.fsdecode(source)}:{os.fsdecode(pattern)}"
    for source, pattern in matches:
        if not pattern.startswith(b"!") or os.path.basename(source) != b".gitignore":
            continue
        where = (root / os.fsdecode(source)).resolve()
        if where.is_relative_to(root.resolve()) and ".git" not in where.relative_to(root.resolve()).parts:
            return f"{os.fsdecode(source)}:{os.fsdecode(pattern)}"
    return None


def is_tracked(root: Path, path: Path) -> bool | None:
    """True when the repo commits a file at the path or under it: excluding it would hide new files there."""
    try:
        result = subprocess.run(["git", "-C", str(root), "--literal-pathspecs", "ls-files", "--", str(path)],
                                capture_output=True, encoding="utf-8", timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return bool(result.stdout.strip()) if result.returncode == 0 else None


def command_backlog(section: dict | None, cwd: Path) -> int:
    found = main_checkout(cwd)
    if found is None:
        print(f"{cwd}: not inside a git repo", file=sys.stderr)
        return 1
    root, common = found
    habits = in_effect(section or {}, BACKLOG_PARTS, cwd)
    folder = (root / habits.get("dir", ".jsmd")).resolve()
    names = {**BACKLOG_FILES, **habits.get("files", {})}
    print(json.dumps({
        "configured": section is not None,
        "root": str(root),
        "dir": str(folder),
        "track": habits.get("track"),
        "exclude": str(common / "info" / "exclude"),
        "files": {kind: {"path": str(folder / name), "state": file_state(folder / name),
                         "ignored": is_ignored(root, folder / name),
                         "taken_back": (back := taken_back_in_tree(root, folder / name)),
                         "pattern": None if back or not folder.is_relative_to(root) else
                         "/" + gitignore_literal((folder / name).relative_to(root).as_posix())}
                  for kind, name in names.items()},
    }, separators=(",", ":"), ensure_ascii=False))
    return 0


def gitignore_literal(path: str) -> str:
    """Escape what gitignore reads as a glob or strips, so a folder named `docs[old]` matches only itself."""
    escaped = re.sub(r"([*?\[\\])", r"\\\1", path)
    return re.sub(r" +$", lambda spaces: "\\ " * len(spaces.group()), escaped)


def command_artifacts(section: dict | None, cwd: Path) -> int:
    found = main_checkout(cwd)
    if found is None:
        print(f"{cwd}: not inside a git repo", file=sys.stderr)
        return 1
    main_root, common = found
    habits = in_effect(section or {}, ARTIFACT_PARTS, cwd)
    track = habits.get("track", "commit")
    root = main_root if track == "local" else repo_root(cwd).resolve()
    paths = {kind: root / habits.get(kind, default) for kind, default in ARTIFACTS.items()}

    def entry(kind: str, path: Path) -> dict:
        folder = kind != "glossary"
        tracked = is_tracked(root, path)
        taken_back = taken_back_in_tree(root, path, folder)
        pattern = "/" + gitignore_literal(path.relative_to(root).as_posix()) + ("/" if folder else "")
        return {"path": str(path), "exists": path.exists(), "ignored": is_ignored(root, path, folder),
                "tracked": tracked, "taken_back": taken_back,
                "pattern": None if tracked is not False or taken_back else pattern}
    print(json.dumps({
        "configured": section is not None,
        "root": str(root),
        "track": track,
        "exclude": str(common / "info" / "exclude"),
        "paths": {kind: entry(kind, path) for kind, path in paths.items()},
    }, separators=(",", ":"), ensure_ascii=False))
    return 0


def slugify(title: str, words: int) -> str:
    ascii_text = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode("ascii")
    return "-".join(re.findall(r"[a-z0-9]+", ascii_text.lower())[:max(words, 1)])


def valid_branch(name: str, cwd: Path | None = None) -> bool:
    """BAD_REF, then git's own rule when git is there (it also refuses HEAD and a .lock component), run in cwd, else
    at the root: the current folder may be gone, and a cwd git cannot enter must not pass for git being absent."""
    if not name or BAD_REF.search(name):
        return False
    for where in ([cwd] if cwd is not None else []) + [os.path.abspath(os.sep)]:
        try:
            return subprocess.run(["git", "check-ref-format", "--branch", name], capture_output=True, cwd=where,
                                  timeout=10).returncode == 0
        except subprocess.TimeoutExpired:
            return True
        except OSError:
            if shutil.which("git") is None:
                return True  # no git here; else the folder could not be entered: try the next one
    return True


def render_branch(branch: dict, kind: str, title: str, ticket: str | None, cwd: Path | None = None) -> str:
    """Fill the pattern; a placeholder with no value disappears with the separators around it."""
    types = branch.get("types")
    if types is not None and kind not in types:
        raise ValueError(f"type {kind!r} is not in git.branch.types ({', '.join(types) or 'empty'})")
    values = {
        "type": types[kind] if types is not None else kind,
        "id": (ticket or "").strip(),
        "slug": slugify(title, branch.get("slug_words", DEFAULT_SLUG_WORDS)),
    }
    if "{slug}" in branch["pattern"] and not values["slug"] and not values["id"]:
        raise ValueError(f"title {title!r} has no letters or digits for {{slug}}; pass --id or reword the title")
    name = re.sub(r"\{(type|id|slug)\}", lambda m: values[m.group(1)], branch["pattern"])
    name = re.sub(r"([-_./])[-_.]+", r"\1", name)
    name = re.sub(r"/[-_.]+|[-_.]+/", "/", name).strip("-_./")
    if not valid_branch(name, cwd):
        raise ValueError(f"{name!r} is not a valid branch name; check git.branch.pattern")
    return name


def repo_root(cwd: Path) -> Path:
    try:
        result = subprocess.run(["git", "-C", str(cwd), "rev-parse", "--show-toplevel"],
                                capture_output=True, encoding="utf-8", timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return cwd.resolve()
    return Path(result.stdout.strip()) if result.returncode == 0 else cwd.resolve()


def main_root(cwd: Path) -> Path:
    """The main checkout's folder, also when cwd is inside a linked worktree."""
    try:
        result = subprocess.run(["git", "-C", str(cwd), "rev-parse", "--path-format=absolute", "--git-common-dir"],
                                capture_output=True, encoding="utf-8", timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return repo_root(cwd)
    common = Path(result.stdout.strip())
    return common.parent if result.returncode == 0 and common.name == ".git" else repo_root(cwd)


def worktree_path(pattern: str, name: str, cwd: Path) -> str:
    """The worktree folder a git.worktree.dir pattern gives for branch NAME, from the main checkout of cwd."""
    root = main_root(cwd)
    relative = pattern.replace("{repo}", root.name).replace("{branch}", name.replace("/", "-"))
    return str((root / home_path(relative, "git.worktree.dir")).resolve())


def command_branch(habits: dict, kind: str | None, title: str | None, ticket: str | None, cwd: Path,
                   chosen: str | None = None) -> int:
    name = chosen
    if chosen is not None:
        if not valid_branch(chosen, cwd):
            print(f"{chosen!r} is not a valid branch name", file=sys.stderr)
            return 1
    elif "branch" in habits:
        try:
            name = render_branch(habits["branch"], kind, title, ticket, cwd)
        except ValueError as error:
            print(error, file=sys.stderr)
            return 1
    worktree = habits.get("worktree", {})
    use = worktree.get("use", "never")
    path = None
    if use != "never" and name:
        try:
            path = worktree_path(worktree.get("dir", DEFAULT_WORKTREE_DIR), name, cwd)
        except Refused as error:
            print(f"refused: {error}", file=sys.stderr)
            return 1
    print(json.dumps({"branch": name, "base": habits.get("base"), "worktree_use": use, "worktree": path},
                     separators=(",", ":"), ensure_ascii=False))
    return 0


def main(argv: list[str] | None = None) -> int:
    # UTF-8 in any locale, as the hook, the router and the mods read it; a byte of a path that is not UTF-8 is a lone
    # surrogate here, printed as `\udcXX`
    if sys.stdout:  # None when it is closed
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(
        description=__doc__.split("\n\n")[0],
        epilog=__doc__.split("\n\n", 2)[2], formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--file", type=Path, help="settings file (default: the one `path` prints)")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("path", help="print the settings file path")
    commands.add_parser("check", help="validate against config.schema.json")
    get = commands.add_parser("get", help="print one value as JSON")
    get.add_argument("key", help="dotted key, such as routine.dir")
    put = commands.add_parser("set", help="set one value, JSON-encoded, if the file stays valid")
    put.add_argument("key", help="dotted key, such as git.base")
    put.add_argument("value", help="JSON value, such as '\"develop\"' or '{\"use\": \"never\"}'")
    unset = commands.add_parser("unset", help="remove one value, if the file stays valid")
    unset.add_argument("key", help="dotted key, such as git.overrides")
    git = commands.add_parser("git", help="print the git habits in effect in a directory")
    git.add_argument("--cwd", type=Path,
                     help="directory to match against each override's only_in (default: current)")
    branch = commands.add_parser("branch", help="print the branch name, base, and worktree for some work")
    branch.add_argument("--type", help="work type, such as feature, bugfix, spike")
    branch.add_argument("--title", help="ticket or work title, turned into {slug}")
    branch.add_argument("--name", help="a branch name chosen elsewhere, used as is instead of the pattern; "
                                       "for the worktree path when git.branch is not set")
    branch.add_argument("--id", help="ticket id, kept as written in {id}")
    branch.add_argument("--cwd", type=Path,
                        help="directory inside the repo (default: current)")
    session = commands.add_parser("session", help="print always-on settings for a session start")
    session.add_argument("--json", action="store_true",
                         help="wrap the text as hookSpecificOutput.additionalContext")
    session.add_argument("--event", choices=("start", "prompt"), default="start",
                         help="start: every always-on setting, for SessionStart (default); prompt: only the "
                              "reply language, for UserPromptSubmit")
    backlog = commands.add_parser("backlog", help="print where the repo's backlog files are, and their state")
    backlog.add_argument("--cwd", type=Path,
                         help="directory inside the repo (default: current)")
    artifacts = commands.add_parser("artifacts", help="print where the modes write the repo's artifacts")
    artifacts.add_argument("--cwd", type=Path,
                           help="directory inside the repo (default: current)")
    modes = commands.add_parser("modes", help="print the mod and extension modes and rules active here")
    modes.add_argument("--cwd", type=Path,
                       help="directory to match against each extension's only_in (default: current)")
    table = commands.add_parser("commands", help="print the command table with the active modes and settings")
    table.add_argument("--cwd", type=Path,
                       help="directory to match against each extension's only_in (default: current)")
    args = parser.parse_args(argv)

    # A session hook and the router's two calls resolve the paths themselves: they say on stdout that one could not be
    # read (`session --event prompt` says nothing) and exit 0.
    if args.command == "session":
        return command_session(args.file, args.json, args.event)
    if args.command == "modes":
        return command_modes(args.file, args.cwd)
    if args.command == "commands":
        return command_commands(args.file, args.cwd)
    try:
        path = settings_path(args.file, "--file")
        if "cwd" in args:
            args.cwd = home_path(args.cwd or current_folder(), "--cwd")
    except Refused as error:
        print(f"refused: {error}", file=sys.stderr)
        return 3  # a code of its own: the mods' scripts go on without settings after some of the others
    if args.command == "path":
        print(path)
        return 0
    if args.command in ("set", "unset"):
        return command_write(path, args.key, args.value if args.command == "set" else None)
    data, errors = load(path)
    if args.command == "backlog" and data is None and not errors:
        return command_backlog(None, args.cwd)
    if args.command == "artifacts" and data is None and not errors:
        return command_artifacts(None, args.cwd)
    if data is None and not errors:
        print(f"{path}: no settings file", file=sys.stderr)
        return 1
    if errors:
        print("\n".join(errors), file=sys.stderr)
        # a code of its own: an unknown key may be named `x: not set`, which reads like the line for an absent one
        return 1 if args.command == "check" else 4
    if args.command == "check":
        problems = mod_problems(data)
        if problems:
            print("\n".join(problems), file=sys.stderr)
            return 1
        print(f"{path}: valid")
        return 0
    if args.command == "backlog":
        return command_backlog(data.get("backlog"), args.cwd)
    if args.command == "artifacts":
        return command_artifacts(data.get("artifacts"), args.cwd)
    if args.command in ("git", "branch"):
        if "git" not in data:
            print("git: not set; run /jsmd config git", file=sys.stderr)
            return 1
        habits = git_habits(data["git"], args.cwd)
        if args.command == "branch":
            if args.name is None and not (args.type and args.title):
                print("branch needs --type and --title, or --name", file=sys.stderr)
                return 1
            return command_branch(habits, args.type, args.title, args.id, args.cwd, args.name)
        print(json.dumps(habits, separators=(",", ":"), ensure_ascii=False))
        return 0
    value = data
    for part in args.key.split("."):
        if not isinstance(value, dict) or part not in value:
            print(f"{args.key}: not set", file=sys.stderr)
            return 1
        value = value[part]
    print(json.dumps(value, separators=(",", ":"), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
