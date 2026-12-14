#!/usr/bin/env python3
"""Check the jsmd roles mod's map and print, from it, who runs each stage of a risk level and a role's brief.

The map (roles.json, version 1):

  classes   {"trivial": n, "standard": n, "critical": n}: the level each risk class starts at, strictly
            increasing (trivial < standard < critical)
  roles     <id>: {display, model, effort, prompt, returns, writes}. The id matches ^[a-z][a-z0-9_-]{0,23}$ and
            is not "user"; display is the plain name a user sees; model and effort are a string or null (null
            falls back to dispatch.<class> in the settings); prompt is a file path relative to the map's folder;
            returns is the non-empty list of fields the role replies with, each ^[a-z][a-z0-9_]*$; writes is what
            it may write, one line each with no comma (empty: read only). No list holds an entry twice
  levels    "1".."5": {stages: [{stage, roles, text_only?, panel?}], gates: [{after, who}], review_rounds,
            after_last_round}. Every level has one stage named build that names one role, the worker, and after
            it a stage named review, whose roles do not include the worker. text_only, when present, is the
            non-empty part of a stage's roles that runs for a text-only item. who is "user" or a role some stage
            of the level names.
            review_rounds is an integer from 0 to 5; after_last_round is "ask-user" or "stop". Both are
            required

Where the map is: --map PATH; else mods.roles.settings.map in the settings (~ expanded); else the roles.json
beside this script's folder. Prompt paths resolve from the folder of the map in use. Blank text counts as empty.

Commands (all but check print JSON; errors go to stderr with exit 1; nothing is guessed):
  check [--map PATH]   list every error in the map, one per line, or print "ok: <n> roles, levels 1-5, map
                       <path>". Every other command runs the same check first and refuses a map with errors
  list [--level N | --class C] [--text-only] [--map PATH]
                       print one level (--class picks the level the class starts at) or, without either, every
                       level: its stages with each role's display, model, effort, and their source ("map",
                       "dispatch", or null), its gates, review_rounds, and after_last_round. --text-only keeps,
                       in a stage with text_only, only those roles
  brief ROLE --level N --item ID [--stage S] [--var KEY=VALUE ...] [--text-only] [--map PATH]
                       print the role's brief: role, display, level, stage, model, effort, source,
                       description ("<role>: <item>"), prompt, returns, writes. The prompt is the role's file
                       with its variables filled, then what the role may write and the fields of its reply.
                       --stage is needed when the role runs in two stages of the level. The prompt file is
                       read at every call

Prompt variables: brief fills these itself:
  {item} {level} {stage} {role} {display}
  {peers}              the display names of the other roles of the same stage (with --text-only, of its
                       text-only set), each once, joined with ", "; "none" when the role is alone
Every other {name} in a prompt comes from --var, and brief refuses a missing or blank one, a --var the prompt does
not use, a --var given twice, and a --var for a name it fills. Substitution is one pass: a value holding {x}
stays as typed. Write a literal brace as {{ or }}. The shipped prompts take:
  every role           {request_source}  where the ask and its sources are (a ticket link, a spec path, a saved
                                         message), never the text itself
                       {rules}           the paths of the repository's rule files, or none
  reviewer, qa, ship   {diff}            how to see the change: a commit range, a branch, or a diff file's path
  watch                {signals}         where to look after release: dashboards, log queries, alert names
"""

import argparse
import json
from pathlib import Path
import re
import stat
import subprocess
import sys

MOD_DIR = Path(__file__).resolve().parents[1]
CONFIG = MOD_DIR.parents[1] / "scripts" / "config.py"
DEFAULT_MAP = MOD_DIR / "roles.json"
CLASSES = ("trivial", "standard", "critical")
LEVELS = tuple(str(n) for n in range(1, 6))
TOP_KEYS = {"version", "classes", "roles", "levels"}
ROLE_KEYS = {"display", "model", "effort", "prompt", "returns", "writes"}
LEVEL_KEYS = {"stages", "gates", "review_rounds", "after_last_round"}
STAGE_KEYS = {"stage", "roles", "text_only", "panel"}
GATE_KEYS = {"after", "who"}
AFTER_LAST = ("ask-user", "stop")
MAX_ROUNDS = 5  # the most scripts/go_on.py takes for limits.review_rounds
ROLE_ID = re.compile(r"[a-z][a-z0-9_-]{0,23}")  # a shape scripts/metrics.py role_of groups by
FIELD = re.compile(r"[a-z][a-z0-9_]*")
ITEM_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._#/-]*")
VARIABLE = re.compile(r"[a-z_]+")
FILLED = ("item", "level", "stage", "role", "display", "peers")
TOKEN = re.compile(r"\{\{|\}\}|\{([^{}]*)\}|[{}]")


class Refused(Exception):
    pass


def config_get(key: str) -> dict | None:
    """The settings value at key, None when it or the settings file is absent; any other failure stops."""
    result = subprocess.run([sys.executable, str(CONFIG), "get", key], capture_output=True, encoding="utf-8",
                            timeout=10)
    if result.returncode == 0:
        return json.loads(result.stdout)
    if "not set" in result.stderr or "no settings file" in result.stderr:
        return None
    sys.exit(f"roles: the settings could not be read ({key}):\n{result.stderr.strip()}")


def map_path(given: str | None) -> Path:
    if given is not None and not given.strip():
        raise Refused("roles: --map is empty; give the map's path or leave --map out")
    if given is None:
        settings = config_get("mods.roles.settings") or {}
        if not settings.get("map"):
            return DEFAULT_MAP
        given = settings["map"]
    try:
        return Path(given).expanduser().resolve()
    except (OSError, ValueError, RuntimeError) as error:
        raise Refused(f"roles: map path {given!r} cannot be used ({error})")


def no_duplicates(pairs: list) -> dict:
    keys = [key for key, _ in pairs]
    twice = sorted({key for key in keys if keys.count(key) > 1})
    if twice:
        raise ValueError(f"key used twice: {', '.join(twice)}")
    return dict(pairs)


def load(path: Path) -> tuple[object, list[str]]:
    """The parsed map, or the error that keeps it from being read. Only a regular file is opened."""
    try:
        if not stat.S_ISREG(path.stat().st_mode):
            return None, [f"{path}: not a regular file"]
        return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=no_duplicates), []
    except FileNotFoundError:
        return None, [f"{path}: no such file"]
    except RecursionError:
        return None, [f"{path}: nested too deep"]
    except (OSError, UnicodeDecodeError) as error:
        return None, [f"{path}: cannot be read ({error})"]
    except ValueError as error:
        return None, [f"{path}: not JSON ({error})"]


def placeholders(text: str) -> tuple[list[str], list[str]]:
    """The {name} variables a prompt uses, in order and each once, and what is wrong with its braces."""
    names, problems = [], []
    for match in TOKEN.finditer(text):
        token = match.group(0)
        if token in ("{{", "}}"):
            continue
        if match.group(1) is None:
            problems.append(f"a lone {token!r}; write a literal brace as {token * 2}")
        elif not VARIABLE.fullmatch(match.group(1)):
            problems.append(f"variable {{{match.group(1)}}} is not named [a-z_]+")
        elif match.group(1) not in names:
            names.append(match.group(1))
    return names, problems


def fill(text: str, values: dict[str, str]) -> str:
    """One pass: each {name} becomes its value as typed, {{ and }} become one brace."""
    def swap(match: re.Match) -> str:
        token = match.group(0)
        return token[0] if token in ("{{", "}}") else values[match.group(1)]
    return TOKEN.sub(swap, text)


def read_prompt(base: Path, prompt: str) -> tuple[str | None, str | None]:
    """The prompt file's text, read from under the map's folder, or why it is not usable."""
    if "\0" in prompt:
        return None, "prompt path holds a NUL byte"
    if prompt.startswith(("/", "\\", "~")) or re.match(r"[A-Za-z]:", prompt) or Path(prompt).is_absolute():
        return None, f"prompt {prompt} must be a path relative to the map's folder"
    if ".." in re.split(r"[/\\]", prompt):
        return None, f"prompt {prompt} leaves the map's folder"
    try:
        path = (base / prompt).resolve()
        if not path.is_relative_to(base.resolve()):
            return None, f"prompt {prompt} leaves the map's folder"
        if not path.exists():
            return None, f"prompt file {prompt} does not exist"
        if not stat.S_ISREG(path.stat().st_mode):
            return None, f"prompt file {prompt} is not a regular file"
        text = path.read_text(encoding="utf-8")
    except (OSError, ValueError, RuntimeError) as error:  # UnicodeDecodeError is a ValueError
        return None, f"prompt file {prompt} cannot be read ({error})"
    if not text.strip():
        return None, f"prompt file {prompt} is empty"
    return text, None


def is_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def is_text(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def shown(value) -> str:
    """A value for an error line: a string as it is (quoted when blank), a list or object by its kind, any
    other value as JSON writes it."""
    if isinstance(value, str):
        return repr(value) if not value.strip() else value
    if isinstance(value, (list, dict)):
        return "a list" if isinstance(value, list) else "an object"
    return json.dumps(value)


def twice(entries: list) -> list[str]:
    seen, found = [], []
    for entry in entries:
        if entry in seen and entry not in found:
            found.append(entry)
        seen.append(entry)
    return found


def check_list(at: str, value, what: str, entry_ok, entry_rule: str, empty_ok: bool) -> list[str]:
    """Errors for a list of strings: its type, emptiness, each entry against entry_ok, and repeats."""
    if not isinstance(value, list) or (not value and not empty_ok):
        return [f"{at}: must be a {'' if empty_ok else 'non-empty '}list of {what}"]
    errors = [f"{at}: entry {index} ({shown(entry)}) {entry_rule}" for index, entry in enumerate(value)
              if not (isinstance(entry, str) and entry_ok(entry))]
    return errors + [f"{at}: {entry} is listed twice" for entry in twice([e for e in value if isinstance(e, str)])]


def check_role(rid: str, role, base: Path) -> list[str]:
    at = f"roles.{rid}"
    if not ROLE_ID.fullmatch(rid):
        return [f"{at}: role id must match ^{ROLE_ID.pattern}$"]
    if rid == "user":
        return [f"{at}: 'user' names the user in gates; pick another id"]
    if not isinstance(role, dict):
        return [f"{at}: must be an object"]
    errors = [f"{at}: unknown key {key}" for key in sorted(set(role) - ROLE_KEYS)]
    if not is_text(role.get("display")):
        errors.append(f"{at}.display: must be a non-empty string")
    for key in ("model", "effort"):
        if key not in role:
            errors.append(f"{at}.{key}: missing (a string, or null to use dispatch)")
        elif role[key] is not None and not is_text(role[key]):
            errors.append(f"{at}.{key}: must be a non-empty string or null")
    errors += check_list(f"{at}.returns", role.get("returns"), "field names", FIELD.fullmatch,
                         f"is not a field name ^{FIELD.pattern}$", empty_ok=False)
    errors += check_list(f"{at}.writes", role.get("writes"), "what the role may write (empty: read only)",
                         lambda entry: is_text(entry) and "," not in entry and len(entry.splitlines()) == 1,
                         "must be one non-blank line with no comma", empty_ok=True)
    if not is_text(role.get("prompt")):
        errors.append(f"{at}.prompt: missing; name the role's prompt file")
        return errors
    text, problem = read_prompt(base, role["prompt"])
    if problem:
        return errors + [f"{at}.prompt: {problem}"]
    _, problems = placeholders(text)
    return errors + [f"{at}.prompt: {role['prompt']}: {problem}" for problem in problems]


def check_stage(where: str, stage: dict, roles: dict) -> tuple[list[str], list[str]]:
    """Errors for one stage's roles, text_only, and panel, and the role ids it names that exist."""
    errors = [f"{where}: unknown key {key}" for key in sorted(set(stage) - STAGE_KEYS)]
    named = stage.get("roles")
    if not isinstance(named, list) or not named:
        errors.append(f"{where}.roles: the stage names no role")
        named = []
    errors += check_list(f"{where}.roles", named, "role ids", is_text, "must be a role id", empty_ok=True)
    errors += [f"{where}.roles: no role {rid}" for rid in named if is_text(rid) and rid not in roles]
    if "text_only" in stage:
        text_only = stage["text_only"]
        errors += check_list(f"{where}.text_only", text_only, "role ids", is_text, "must be a role id",
                             empty_ok=False)
        for rid in text_only if isinstance(text_only, list) else []:
            if is_text(rid) and rid not in roles:
                errors.append(f"{where}.text_only: no role {rid}")
            elif is_text(rid) and rid not in named:
                errors.append(f"{where}.text_only: {rid} is not in the stage's roles")
    if "panel" in stage and not isinstance(stage["panel"], bool):
        errors.append(f"{where}.panel: must be true or false")
    return errors, [rid for rid in named if is_text(rid) and rid in roles]


def check_level(name: str, level, roles: dict) -> list[str]:
    at = f"levels.{name}"
    if not isinstance(level, dict):
        return [f"{at}: must be an object"]
    errors = [f"{at}: unknown key {key}" for key in sorted(set(level) - LEVEL_KEYS)]
    stages = level.get("stages")
    if not isinstance(stages, list) or not stages:
        errors.append(f"{at}.stages: the level has no stages")
        stages = []
    seen, members, build = [], {}, None  # stage names in order; stage name -> its role ids; the build stage
    for index, stage in enumerate(stages):
        where = f"{at}.stages.{index}"
        if not isinstance(stage, dict):
            errors.append(f"{where}: must be an object")
            continue
        title = stage.get("stage")
        named = is_text(title) and title not in seen
        if not is_text(title):
            errors.append(f"{where}: the stage has no name")
        elif not named:
            errors.append(f"{where}: stage {title} is used twice in the level")
        else:
            seen.append(title)
            where = f"{at}.stages.{title}"
        found, ids = check_stage(where, stage, roles)
        errors += found
        if named:
            members[title] = ids
            build = stage if title == "build" else build
    if stages and build is None:
        errors.append(f"{at}.stages: no stage named build; every level has one, naming the worker")
    elif build is not None and isinstance(build.get("roles"), list) and len(build["roles"]) > 1:
        errors.append(f"{at}.stages.build.roles: must name exactly one role, the worker")
    if "build" in seen and "review" not in seen:
        errors.append(f"{at}.stages: no stage named review; every level has one, after build")
    elif "build" in seen and seen.index("review") < seen.index("build"):
        errors.append(f"{at}.stages: review must come after build")
    for rid in members.get("build", []):
        if rid in members.get("review", []):
            errors.append(f"{at}.stages.review.roles: {rid} is the worker of the build stage and would review "
                          f"its own work")
    in_level = {rid for ids in members.values() for rid in ids}
    gates = level.get("gates")
    if not isinstance(gates, list):
        errors.append(f"{at}.gates: must be a list (empty: no gate)")
        gates = []
    for index, gate in enumerate(gates):
        where = f"{at}.gates.{index}"
        if not isinstance(gate, dict):
            errors.append(f"{where}: must be an object")
            continue
        errors += [f"{where}: unknown key {key}" for key in sorted(set(gate) - GATE_KEYS)]
        if not isinstance(gate.get("after"), str) or gate["after"] not in seen:
            errors.append(f"{where}.after: the level has no stage {shown(gate.get('after'))}")
        who = gate.get("who")
        if not isinstance(who, str) or (who != "user" and who not in roles):
            errors.append(f"{where}.who: must be user or a role id, not {who}")
        elif who != "user" and who not in in_level:
            errors.append(f"{where}.who: {who} runs in no stage of level {name}")
    if "review_rounds" not in level:
        errors.append(f"{at}.review_rounds: missing; an integer from 0 to {MAX_ROUNDS}")
    else:
        rounds = level["review_rounds"]
        if not is_int(rounds) or not 0 <= rounds <= MAX_ROUNDS:
            errors.append(f"{at}.review_rounds: must be an integer from 0 to {MAX_ROUNDS}, the range go_on.py "
                          f"takes for limits.review_rounds, not {shown(rounds)}")
    if "after_last_round" not in level:
        errors.append(f"{at}.after_last_round: missing; say what follows the last round ({' or '.join(AFTER_LAST)})")
    elif level["after_last_round"] not in AFTER_LAST:
        errors.append(f"{at}.after_last_round: must be {' or '.join(AFTER_LAST)}")
    return errors


def problems(data, base: Path) -> list[str]:
    """Every error in the map, each as '<where>: <what>'; base is the map's folder."""
    if not isinstance(data, dict):
        return ["map: must be a JSON object"]
    errors = [f"{key}: unknown top-level key" for key in sorted(set(data) - TOP_KEYS)]
    if not (is_int(data.get("version")) and data["version"] == 1):
        errors.append("version: must be 1")
    roles = data.get("roles")
    if not isinstance(roles, dict) or not roles:
        errors.append("roles: must be an object with at least one role")
        roles = {}
    for rid, role in roles.items():
        errors += check_role(rid, role, base)
    levels = data.get("levels")
    if not isinstance(levels, dict):
        errors.append("levels: must be an object with the levels 1 to 5")
        levels = {}
    errors += [f"levels.{name}: missing" for name in LEVELS if name not in levels]
    errors += [f"levels.{name}: no such level (levels are 1 to 5)" for name in levels if name not in LEVELS]
    for name in LEVELS:
        if name in levels:
            errors += check_level(name, levels[name], roles)
    classes = data.get("classes")
    if not isinstance(classes, dict):
        return errors + ["classes: must be an object with trivial, standard, and critical"]
    errors += [f"classes.{name}: unknown class" for name in classes if name not in CLASSES]
    starts = []
    for name in CLASSES:
        if name not in classes:
            errors.append(f"classes.{name}: missing")
        elif not is_int(classes[name]) or str(classes[name]) not in LEVELS:
            errors.append(f"classes.{name}: level {shown(classes[name])} does not exist (levels are 1 to 5)")
        else:
            starts.append(classes[name])
    if len(starts) == len(CLASSES) and not starts[0] < starts[1] < starts[2]:
        errors.append("classes: must increase, trivial < standard < critical "
                      f"({', '.join(f'{n} {classes[n]}' for n in CLASSES)})")
    return errors


def read_map(given: str | None) -> tuple[dict, Path]:
    """The checked map and its path; a map with errors stops here."""
    path = map_path(given)
    data, errors = load(path)
    if not errors:
        try:
            errors = problems(data, path.parent)
        except RecursionError:
            errors = [f"{path}: nested too deep"]
    if errors:
        raise Refused("\n".join(f"roles: {error}" for error in errors))
    return data, path


def class_of(data: dict, level: int) -> str | None:
    """The class with the highest starting level that is at most this level (classes strictly increase)."""
    reached = [name for name in CLASSES if data["classes"][name] <= level]
    return reached[-1] if reached else None


def pick(role: dict, dispatch: dict, risk: str | None) -> tuple[dict, dict]:
    """The role's model and effort, from the map or else from dispatch.<class>, and where each came from."""
    fallback = (dispatch.get(risk) or {}) if risk else {}
    values, source = {}, {}
    for key in ("model", "effort"):
        if role[key] is not None:
            values[key], source[key] = role[key], "map"
        elif fallback.get(key):
            values[key], source[key] = fallback[key], "dispatch"
        else:
            values[key], source[key] = None, None
    return values, source


def describe_level(data: dict, level: int, risk: str | None, text_only: bool, dispatch: dict) -> dict:
    entry = data["levels"][str(level)]
    risk = risk or class_of(data, level)
    stages = []
    for stage in entry["stages"]:
        reduced = stage.get("text_only", stage["roles"])
        rows = []
        for rid in (reduced if text_only else stage["roles"]):
            values, source = pick(data["roles"][rid], dispatch, risk)
            rows.append({"role": rid, "display": data["roles"][rid]["display"], **values, "source": source})
        stages.append({"stage": stage["stage"], "roles": rows, "text_only": list(reduced),
                       "panel": stage.get("panel", False)})
    return {"level": level, "class": risk, "stages": stages, "gates": entry["gates"],
            "review_rounds": entry["review_rounds"], "after_last_round": entry["after_last_round"]}


def level_arg(value: int | None) -> int | None:
    if value is not None and str(value) not in LEVELS:
        raise Refused(f"roles: no level {value}; levels are 1 to 5")
    return value


def command_list(args) -> dict:
    data, _ = read_map(args.map)
    if args.level is not None and args.risk is not None:
        raise Refused("roles: give --level or --class, not both")
    level = level_arg(args.level)
    if args.risk is not None:
        if args.risk not in CLASSES:
            raise Refused(f"roles: no class {args.risk}; classes are {', '.join(CLASSES)}")
        level = data["classes"][args.risk]
    dispatch = config_get("dispatch") or {}
    if level is None:
        return {"levels": [describe_level(data, n, None, args.text_only, dispatch) for n in range(1, 6)]}
    return describe_level(data, level, args.risk, args.text_only, dispatch)


def parse_vars(pairs: list[str]) -> dict[str, str]:
    values = {}
    for pair in pairs:
        key, sep, value = pair.partition("=")
        if not sep or not key:
            raise Refused(f"roles: --var {pair!r} is not KEY=VALUE")
        if key in values:
            raise Refused(f"roles: --var {key} is given twice")
        values[key] = value
    return values


def peers_of(data: dict, stage: dict, role: str, text_only: bool) -> str:
    """The display names of the stage's other roles, each once, or none."""
    members = stage.get("text_only", stage["roles"]) if text_only else stage["roles"]
    names = dict.fromkeys(data["roles"][rid]["display"] for rid in members if rid != role)
    return ", ".join(names) or "none"


def command_brief(args) -> dict:
    data, path = read_map(args.map)
    if level_arg(args.level) is None:
        raise Refused("roles: brief needs --level")
    if not ITEM_ID.fullmatch(args.item):
        raise Refused(f"roles: {args.item!r} is not an item id")
    given = parse_vars(args.var)
    stages = data["levels"][str(args.level)]["stages"]
    named = list(dict.fromkeys(rid for stage in stages for rid in stage["roles"]))
    if args.role not in named:
        raise Refused(f"roles: level {args.level} has no role {args.role}; its roles: {', '.join(named)}")
    if args.stage is not None:
        found = [stage for stage in stages if stage["stage"] == args.stage]
        if not found:
            raise Refused(f"roles: level {args.level} has no stage {args.stage}; its stages: "
                          f"{', '.join(stage['stage'] for stage in stages)}")
        if args.role not in found[0]["roles"]:
            raise Refused(f"roles: stage {args.stage} of level {args.level} does not name {args.role}")
        stage = found[0]
    else:
        found = [stage for stage in stages if args.role in stage["roles"]]
        if len(found) > 1:
            raise Refused(f"roles: {args.role} runs in more than one stage of level {args.level} "
                          f"({', '.join(stage['stage'] for stage in found)}); pass --stage")
        stage = found[0]
    if args.text_only and args.role not in stage.get("text_only", stage["roles"]):
        raise Refused(f"roles: stage {stage['stage']} of level {args.level} leaves {args.role} out for "
                      f"text-only items")
    role = data["roles"][args.role]
    text, problem = read_prompt(path.parent, role["prompt"])
    if problem:
        raise Refused(f"roles: roles.{args.role}.prompt: {problem}")
    used, _ = placeholders(text)
    errors = [f"roles: --var {key} is filled by brief itself; drop it" for key in given if key in FILLED]
    errors += [f"roles: --var {key} is not used by {role['prompt']}" for key in given
               if key not in FILLED and key not in used]
    missing = [name for name in used if name not in FILLED and not given.get(name, "").strip()]
    if missing:
        errors.append(f"roles: {role['prompt']} needs --var for: {', '.join(missing)} (an empty or blank value "
                      f"is missing)")
    if errors:
        raise Refused("\n".join(errors))
    values = {**given, "item": args.item, "level": str(args.level), "stage": stage["stage"], "role": args.role,
              "display": role["display"], "peers": peers_of(data, stage, args.role, args.text_only)}
    writes = (f"You may write: {', '.join(role['writes'])}. Nothing else." if role["writes"]
              else "Read only: change nothing.")
    reply = f"Reply with one JSON object with exactly these fields and nothing else: {', '.join(role['returns'])}."
    picked, source = pick(role, config_get("dispatch") or {}, class_of(data, args.level))
    return {"role": args.role, "display": role["display"], "level": args.level, "stage": stage["stage"], **picked,
            "source": source, "description": f"{args.role}: {args.item}",
            "prompt": f"{fill(text, values).rstrip()}\n\n{writes}\n\n{reply}\n", "returns": role["returns"],
            "writes": role["writes"]}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__.split("\n\n")[0],
        epilog=__doc__.split("\n\n", 1)[1], formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    shared = argparse.ArgumentParser(add_help=False)
    shared.add_argument("--map", help="the map to read, instead of the settings or the shipped roles.json")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check", parents=[shared], help="list every error in the map, or print ok")
    listing = commands.add_parser("list", parents=[shared], help="print the stages and roles of one level or all")
    listing.add_argument("--level", type=int)
    listing.add_argument("--class", dest="risk", metavar="CLASS")
    listing.add_argument("--text-only", action="store_true", help="keep each stage's text_only roles")
    brief = commands.add_parser("brief", parents=[shared], help="print one role's brief for an item")
    brief.add_argument("role")
    brief.add_argument("--level", type=int, required=True)
    brief.add_argument("--item", required=True)
    brief.add_argument("--stage")
    brief.add_argument("--var", action="append", default=[], metavar="KEY=VALUE")
    brief.add_argument("--text-only", action="store_true", help="refuse a role the stage leaves out for text-only")
    args = parser.parse_args(argv)
    try:
        if args.command == "check":
            data, path = read_map(args.map)
            print(f"ok: {len(data['roles'])} roles, levels 1-5, map {path}")
            return 0
        result = command_list(args) if args.command == "list" else command_brief(args)
    except Refused as refusal:
        print(refusal, file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
