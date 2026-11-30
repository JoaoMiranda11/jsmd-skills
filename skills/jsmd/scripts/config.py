#!/usr/bin/env python3
"""Read, validate, and print the jsmd skill's personal settings.

The settings live in one JSON file, ${XDG_CONFIG_HOME:-~/.config}/jsmd/config.json, described by
config.schema.json at the skill root. Set JSMD_CONFIG, or pass --file, to use another file.

Commands:
  path                 print the settings file path
  check                validate the file against the schema; exit 1 and list errors if invalid
  get KEY              print one value as JSON, KEY dotted (routine.sources); exit 1 if absent
  session [--json]     print the always-on reply settings for a session-start hook; prints
                       nothing when the file is missing, and never fails the session
  modes [--cwd DIR]    print the extension modes and rules active in DIR (default: the current
                       directory); skips a broken extension with a one-line warning, never fails

`check` also checks every extension: its modes.md routing table, one modes/<mode>.md per row, and
no mode name taken by a built-in mode or another extension.
"""

import argparse
import json
import os
from pathlib import Path
import re
import sys

SKILL_DIR = Path(__file__).resolve().parents[1]
SCHEMA_PATH = SKILL_DIR / "config.schema.json"
FOCUS_PATH = SKILL_DIR / "modes" / "focus.md"
MODE_NAME = re.compile(r"^[a-z][a-z0-9-]*$")
SUPPORTED = {
    "$schema", "$id", "$defs", "$ref", "title", "description", "type", "properties", "required",
    "additionalProperties", "propertyNames", "items", "enum", "const", "pattern", "minLength",
    "allOf", "if", "then",
}
TYPES = {
    "object": dict, "array": list, "string": str, "boolean": bool,
    "integer": int, "number": (int, float),
}


def default_path() -> Path:
    if os.environ.get("JSMD_CONFIG"):
        return Path(os.environ["JSMD_CONFIG"]).expanduser()
    base = os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"
    return Path(base) / "jsmd" / "config.json"


def is_type(value, name: str | list[str]) -> bool:
    if isinstance(name, list):
        return any(is_type(value, one) for one in name)
    if isinstance(value, bool) and name in ("integer", "number"):
        return False
    return isinstance(value, TYPES[name])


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
    if "const" in schema and value != schema["const"]:
        return [f"{at}: must be {json.dumps(schema['const'])}"]
    if "enum" in schema and value not in schema["enum"]:
        return [f"{at}: must be one of {', '.join(map(str, schema['enum']))}"]
    errors = []
    if isinstance(value, str):
        if len(value) < schema.get("minLength", 0):
            errors.append(f"{at}: must not be empty")
        if "pattern" in schema and not re.search(schema["pattern"], value):
            errors.append(f"{at}: does not match {schema['pattern']}")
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
    """Return the parsed settings and their errors; (None, []) when the file does not exist."""
    if not path.exists():
        return None, []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        return None, [f"{path}: {error}"]
    return data, validate(data, load_schema(), load_schema())


def focus_rules() -> str:
    """Return the Steps and Pitfalls sections of modes/focus.md, the single source of the rules."""
    text = FOCUS_PATH.read_text(encoding="utf-8")
    sections = re.split(r"(?m)^(?=## )", text)
    kept = [s.strip() for s in sections if s.startswith(("## Steps", "## Pitfalls"))]
    return "\n\n".join(kept)


def builtin_modes() -> set[str]:
    return {mode.stem for mode in (SKILL_DIR / "modes").glob("*.md")}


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


def read_extension(entry: dict) -> tuple[dict | None, list[str]]:
    """Return the extension's dir, routing rows, and rules text, or the errors that make it unusable."""
    root = Path(entry["dir"]).expanduser()
    table = root / "modes.md"
    if not root.is_dir():
        return None, [f"{root}: extension directory not found"]
    if not table.is_file():
        return None, [f"{table}: missing routing table"]
    errors, rows = [], []
    parsed = table_rows(table.read_text(encoding="utf-8"))
    if not parsed:
        errors.append(f"{table}: no rows in a | Mode | Use when | Not when | table")
    for cells in parsed:
        name = cells[0].strip("`")
        if len(cells) != 3:
            errors.append(f"{table}: row {name!r} needs 3 cells (Mode, Use when, Not when)")
        elif not MODE_NAME.match(name):
            errors.append(f"{table}: mode name {name!r} must match {MODE_NAME.pattern}")
        elif name in (row[0] for row in rows):
            errors.append(f"{table}: mode {name} is listed twice")
        elif not (root / "modes" / f"{name}.md").is_file():
            errors.append(f"{table}: mode {name} has no file modes/{name}.md")
        else:
            rows.append((name, cells[1], cells[2]))
    listed = {cells[0].strip("`") for cells in parsed}
    for path in sorted((root / "modes").glob("*.md")):
        if path.stem not in listed:
            errors.append(f"{path}: not listed in {table}")
    rules = root / "rules.md"
    text = rules.read_text(encoding="utf-8").strip() if rules.is_file() else ""
    return (None, errors) if errors else ({"dir": root, "rows": rows, "rules": text}, [])


def is_active(entry: dict, cwd: Path) -> bool:
    if "only_in" not in entry:
        return True
    here = cwd.resolve()
    for prefix in entry["only_in"]:
        base = Path(prefix).expanduser().resolve()
        if here == base or base in here.parents:
            return True
    return False


def load_extensions(entries: list[dict]) -> tuple[list[dict], list[str]]:
    """Read extensions in order; one that fails, or reuses a taken mode name, is dropped with its errors."""
    owners = {name: SKILL_DIR / "modes" / f"{name}.md" for name in builtin_modes()}
    loaded, errors = [], []
    for entry in entries:
        extension, problems = read_extension(entry)
        if extension:
            for name, *_ in extension["rows"]:
                if name in owners:
                    problems.append(f"{extension['dir'] / 'modes' / f'{name}.md'}: mode {name} "
                                    f"is already taken by {owners[name]}")
        if problems:
            errors += problems
            continue
        owners.update({name: extension["dir"] / "modes" / f"{name}.md" for name, *_ in extension["rows"]})
        loaded.append(extension)
    return loaded, errors


def modes_text(extensions: list[dict], cwd: Path) -> str:
    lines = [f"jsmd extension modes active in {cwd}:", "",
             "| Mode | Use when | Not when | File |", "|---|---|---|---|"]
    for extension in extensions:
        for name, use, avoid in extension["rows"]:
            lines.append(f"| `{name}` | {use} | {avoid} | {extension['dir'] / 'modes' / f'{name}.md'} |")
    for extension in extensions:
        if extension["rules"]:
            lines += ["", f"Extension rules from {extension['dir'] / 'rules.md'}, on top of the shared rules:",
                      "", extension["rules"]]
    return "\n".join(lines)


def command_modes(path: Path, cwd: Path) -> int:
    try:
        data, errors = load(path)
        if errors:
            print(f"jsmd settings at {path} are invalid, so no extension was loaded. "
                  f"Run: python3 {Path(__file__)} check")
            return 0
        entries = [e for e in (data or {}).get("extensions", []) if is_active(e, cwd)]
        loaded, problems = load_extensions(entries)
        for problem in problems:
            print(f"jsmd extension skipped: {problem}")
        if loaded:
            print(("\n" if problems else "") + modes_text(loaded, cwd))
    except Exception as error:  # the router calls this on every invocation and must keep working
        print(f"jsmd extensions could not be read ({error.__class__.__name__}: {error}).")
    return 0


def session_text(data: dict, path: Path) -> str:
    reply = data.get("reply", {})
    lines = [f"jsmd settings, always on (source: {path}):"]
    if reply.get("language"):
        lines.append(f"- Reply in {reply['language']}.")
    lines += [f"- {note}" for note in reply.get("notes", [])]
    if reply.get("focus"):
        lines += [
            "- Focus is on from the first reply. 'stop focus' turns it off for this session only;",
            "  `reply.focus: false` in the settings turns it off for good.",
            "",
            "Focus rules (skills/jsmd/modes/focus.md):",
            "",
            focus_rules(),
        ]
    return "\n".join(lines) if len(lines) > 1 else ""


def command_session(path: Path, as_json: bool) -> int:
    try:
        data, errors = load(path)
        if errors:
            text = (f"jsmd settings at {path} are invalid, so none were applied. "
                    f"Tell the user and run: python3 {Path(__file__)} check")
        else:
            text = session_text(data, path) if data else ""
    except Exception as error:  # a session-start hook must never block the session
        text = f"jsmd settings could not be read ({error.__class__.__name__}: {error})."
    if not text:
        return 0
    if as_json:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "SessionStart", "additionalContext": text,
        }}, ensure_ascii=False))
    else:
        print(text)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__.split("\n\n")[0],
        epilog=__doc__.split("\n\n", 2)[2], formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--file", type=Path, help="settings file (default: %(default)s)",
                        default=default_path())
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("path", help="print the settings file path")
    commands.add_parser("check", help="validate against config.schema.json")
    get = commands.add_parser("get", help="print one value as JSON")
    get.add_argument("key", help="dotted key, such as routine.dir")
    session = commands.add_parser("session", help="print always-on settings for a session start")
    session.add_argument("--json", action="store_true",
                         help="wrap the text as hookSpecificOutput.additionalContext")
    modes = commands.add_parser("modes", help="print the extension modes and rules active here")
    modes.add_argument("--cwd", type=Path, default=Path.cwd(),
                       help="directory to match against each extension's only_in (default: current)")
    args = parser.parse_args(argv)
    path = args.file.expanduser()

    if args.command == "path":
        print(path)
        return 0
    if args.command == "session":
        return command_session(path, args.json)
    if args.command == "modes":
        return command_modes(path, args.cwd.expanduser())
    data, errors = load(path)
    if data is None and not errors:
        print(f"{path}: no settings file", file=sys.stderr)
        return 1
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    if args.command == "check":
        _, problems = load_extensions(data.get("extensions", []))
        if problems:
            print("\n".join(problems), file=sys.stderr)
            return 1
        print(f"{path}: valid")
        return 0
    value = data
    for part in args.key.split("."):
        if not isinstance(value, dict) or part not in value:
            print(f"{args.key}: not set", file=sys.stderr)
            return 1
        value = value[part]
    print(json.dumps(value, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
