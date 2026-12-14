#!/usr/bin/env python3
"""Check the jsmd roles mod's map and print, from it, who runs each stage of a risk level and a role's brief.

The map (roles.json, version 1):

  classes   {"trivial": n, "standard": n, "critical": n}: the level each risk class starts at, strictly
            increasing (trivial < standard < critical)
  options   optional; its only key is alignment_covers_pr (true or false, false when left out): whether the yes
            to the alignment page also covers what the page's covers lists. list prints it
  roles     <id>: {display, model, effort, prompt, returns, writes}. The id matches ^[a-z][a-z0-9_-]{0,23}$ and
            is not "user"; display is the plain name a user sees; model and effort are a string or null (null
            falls back to dispatch.<class> in the settings); prompt is a file path relative to the map's folder;
            returns is the non-empty list of fields the role replies with, each ^[a-z][a-z0-9_]*$; writes is what
            it may write, one line each with no comma (empty: read only). No list holds an entry twice
  levels    "1".."5": {stages: [{stage, roles, text_only?, panel?}], gates: [{after, who}], review_rounds,
            after_last_round}. Every level has one stage named build that names one role, the worker, and after
            it a stage named review, whose roles do not include the worker. text_only, when present, is the
            non-empty part of a stage's roles that runs for a text-only item. who is "user" or a role some stage
            of the level names. A stage named <x>-review reviews the stage <x>, which must come before it (the
            stage named review keeps its own rules). The level's alignment gate is its last gate with who "user"
            before build; a level may have none.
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
                       in a stage with text_only, only those roles. Both forms also print the map's "options"
  brief ROLE --level N --item ID [--stage S] [--var KEY=VALUE ...] [--text-only] [--map PATH]
                       print the role's brief: role, display, level, stage, model, effort, source,
                       description ("<role>: <item>"), prompt, returns, writes. The prompt is the role's file
                       with its variables filled, then what the role may write and the fields of its reply.
                       --stage is needed when the role runs in two stages of the level. The prompt file is
                       read at every call

An item's pipeline (each of these takes [--dir PATH] [--map PATH]; all but status and align print what next
prints, and all but start and status refuse an item with no pipeline, saying to run start):
  start ITEM --level N [--text-only]
                       create the item's state; refused when it has one (use next, or relevel)
  next ITEM            what the item does now, from the map read at this call:
                       {"action": "run", stage, roles, panel, n, round, review_rounds, extra_rounds}: each role
                       with display, model, effort, source, and vars (the names its prompt takes from brief's
                       --var, in order); a text-only item gets the stage's text-only roles; n is the number to
                       pass to done --n; round grows with each failed review and never repeats
                       {"action": "gate", after, who, alignment}: alignment is true for the level's alignment
                       gate, false for any other; a run of a stage named <x>-review also has sent_back, how many
                       times <x> was sent back by it (0 when never)
                       {"action": "rounds-exhausted", rounds, review_rounds, extra_rounds, after_last_round}
                       {"action": "finished"}
                       Each also has item, level, ignored (done stages the level no longer has), and file. The
                       first stage not done runs, after any gate waiting behind a stage before it; once rounds
                       is past review_rounds + extra_rounds, with review not done, the rounds are exhausted
  done ITEM STAGE [--n N] [--fail] [--note TEXT]
                       record that STAGE, the one next says to run, has run. --n: the n of that next; refused
                       when another session recorded something since. --fail, only for review: one more failed
                       round, and everything from build on goes back, as reopen build does. --fail on a stage
                       named <x>-review: <x> and everything after it go back, as reopen <x> does, sent_back.<x>
                       grows by one, and rounds stay as they are. Logged either way
  gate ITEM AFTER --by WHO
                       record that the gate next names, after AFTER, was passed. WHO is its who, or user, who
                       passes any gate (the entry then keeps the gate's who as by and adds passed_by: user)
  reopen ITEM STAGE [--note TEXT]
                       take a done STAGE of the level, every stage after it, and the gates after them out of
                       done, to run again; not a failed review round. Logged
  relevel ITEM [--level N] [--text-only | --code] [--more-rounds N]
                       change the level or the kind of item (done stages and gates are kept by name), or give N
                       (1 to 5) more review rounds, at most 20 in all; at least one of them. Each change is logged
  status ITEM          {"item", "started": false, "file"} when the item has no pipeline (nothing is made);
                       else the state as stored, plus "started": true, "file", and "next"
  align ITEM < page.json
                       only while next reports the alignment gate: write alignment.md and alignment.html (from
                       this mod's templates/alignment.html, every text HTML-escaped) beside pipeline.json, both
                       or neither, under the lock; record alignment in the state, log it, and print {"md",
                       "html", "covers": [the lines the yes covers]}. stdin is one JSON object of at most 1 MiB:
                       summary (1 to 5 lines), decisions, risks, out, validation (0 to 30 each), and covers, an
                       optional object {"push": {branch, remote}, "pr": {base}, "review": {reviewers: [1 to
                       10]}}, each key optional, pr only with push and review only with pr, refused unless the
                       map's alignment_covers_pr is true. Each entry is one non-blank line, with no line break,
                       of at most 400 characters; each name, of at most 200. Anything else is refused and nothing
                       written; another run while the gate waits replaces both files
--note is one non-blank line of at most 300 characters.

The state is <folder>/pipeline.json and holds only what happened: version 1, item, level, text_only, rounds (failed
reviews, never lowered), extra_rounds, seq (one more at every done), done ({stage, at, note?}), gates ({after, by,
at, passed_by?}), log ({at, what}), sent_back ({stage: times sent back by its <stage>-review}), and alignment
(null, or {at, covers} once align wrote the page). <folder> is --dir (an existing folder, its mode left alone), else
<state_dir>/items/<id>-<8 hex of its sha256>, made 0700, with every character of the id outside [A-Za-z0-9._-]
written as -. state_dir is mods.roles.settings.state_dir, else $XDG_STATE_HOME/jsmd/roles when that is absolute,
else ~/.local/state/jsmd/roles. The file is written whole (0600, a temp file renamed over it) under a lock. A state
file that is not JSON, not version 1, another item's, with a level outside 1 to 5, a stage done twice, a gate after
a stage not done, or review done without build is refused and left as it is.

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
  dev                  {workdir}         the worktree, on the item's own branch, where the role works and commits
  reviewer, qa, ship   {diff}            how to see the change: a commit range, a branch, or a diff file's path
  watch                {signals}         where to look after release: dashboards, log queries, alert names
  plan_reviewer        {plan}            the path of the plan to break, never its author's reasoning
"""

import argparse
import contextlib
import datetime
import hashlib
import html
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile

try:
    import fcntl
except ImportError:
    fcntl = None

MOD_DIR = Path(__file__).resolve().parents[1]
CONFIG = MOD_DIR.parents[1] / "scripts" / "config.py"
DEFAULT_MAP = MOD_DIR / "roles.json"
CLASSES = ("trivial", "standard", "critical")
LEVELS = tuple(str(n) for n in range(1, 6))
TOP_KEYS = {"version", "classes", "options", "roles", "levels"}
OPTIONS = {"alignment_covers_pr": False}  # each known option and its value when the map leaves it out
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


def reviewed_stage(name: str) -> str | None:
    """The stage a stage named <x>-review reviews, or None for any other name (review itself included)."""
    return name[:-len("-review")] if name.endswith("-review") else None


def alignment_gate(entry: dict) -> tuple[str, str] | None:
    """The level's alignment gate, as (after, who): the last gate with who user before the build stage."""
    names = [stage["stage"] for stage in entry["stages"]]
    before = [gate for name in names[:names.index("build")] for gate in entry["gates"]
              if gate["after"] == name and gate["who"] == "user"]
    return (before[-1]["after"], before[-1]["who"]) if before else None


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
    for index, title in enumerate(seen):
        reviewed = reviewed_stage(title)
        if reviewed is not None and reviewed not in seen[:index]:
            errors.append(f"{at}.stages.{title}: reviews stage {reviewed or '(none)'}, which the level does not "
                          f"have before it")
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
    options = data.get("options", {})
    if not isinstance(options, dict):
        errors.append("options: must be an object")
    else:
        errors += [f"options.{key}: unknown option" for key in sorted(set(options) - set(OPTIONS))]
        errors += [f"options.{key}: must be true or false" for key in sorted(set(options) & set(OPTIONS))
                   if not isinstance(options[key], bool)]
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


def options_of(data: dict) -> dict:
    """Every known option of a checked map, with its default where the map leaves it out."""
    return {**OPTIONS, **data.get("options", {})}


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
        return {"options": options_of(data),
                "levels": [describe_level(data, n, None, args.text_only, dispatch) for n in range(1, 6)]}
    return {"options": options_of(data), **describe_level(data, level, args.risk, args.text_only, dispatch)}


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


# An item's pipeline state: only what happened to it. What comes next is computed from the map at every call.

STATE_FILE = "pipeline.json"
LOCK_FILE = ".pipeline.lock"
STATE_KEYS = {"version", "item", "level", "text_only", "rounds", "extra_rounds", "seq", "done", "gates", "log",
              "sent_back", "alignment"}
ENTRY_KEYS = {"done": ({"stage", "at"}, {"note"}), "gates": ({"after", "by", "at"}, {"passed_by"}),
              "log": ({"at", "what"}, set())}
NOTE_MAX = 300
MAX_EXTRA_ROUNDS = 20  # the most review rounds relevel --more-rounds may add, in all


def now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def slug(item: str) -> str:
    """The item's folder name: its safe characters, then 8 hex of its sha256, so ids that differ only in a
    replaced character never share a folder."""
    return re.sub(r"[^A-Za-z0-9._-]", "-", item) + "-" + hashlib.sha256(item.encode("utf-8")).hexdigest()[:8]


def state_dir() -> Path:
    """mods.roles.settings.state_dir, else $XDG_STATE_HOME/jsmd/roles (when absolute), else ~/.local/state/."""
    given = (config_get("mods.roles.settings") or {}).get("state_dir")
    if given:
        try:
            path = Path(given).expanduser()
        except RuntimeError as error:
            raise Refused(f"roles: state_dir {given} cannot be used ({error})")
        if not path.is_absolute():
            raise Refused(f"roles: state_dir {given} is not an absolute path")
        return path
    xdg = os.environ.get("XDG_STATE_HOME", "")
    base = Path(xdg) if xdg and Path(xdg).is_absolute() else Path.home() / ".local" / "state"
    return base / "jsmd" / "roles"


def item_folder(item: str, given: str | None, create: bool) -> Path:
    """The folder of the item's pipeline.json. A --dir folder must exist and keeps its mode; a folder this call
    makes under state_dir is 0700, and one another call made meanwhile is left as it is."""
    if not ITEM_ID.fullmatch(item):
        raise Refused(f"roles: {item!r} is not an item id")
    if given is not None:
        if not given.strip():
            raise Refused("roles: --dir is empty; give the item's folder or leave --dir out")
        folder = Path(given).expanduser()
        if not folder.is_dir():
            raise Refused(f"roles: --dir {given} is not an existing folder")
        return folder
    folder = state_dir() / "items" / slug(item)
    if create:
        missing = [part for part in (folder, *folder.parents) if not part.exists()]
        try:
            for part in reversed(missing):
                try:
                    part.mkdir(mode=0o700)
                except FileExistsError:
                    continue
                os.chmod(part, 0o700)
        except OSError as error:
            raise Refused(f"roles: cannot make the item's folder {folder} ({error})")
    return folder


@contextlib.contextmanager
def state_lock(folder: Path):
    """Hold <folder>/.pipeline.lock while a command reads, changes, and writes the state. The system frees it
    when a call dies. Where Python has no fcntl, as on Windows, it does not lock."""
    handle = os.open(folder / LOCK_FILE, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        if fcntl is not None:
            fcntl.flock(handle, fcntl.LOCK_EX)
        yield
    finally:
        os.close(handle)


def state_problems(state, item: str) -> list[str]:
    """What is wrong with a parsed state file for this item; empty when it can be used."""
    if not isinstance(state, dict):
        return ["not a JSON object"]
    errors = [f"unknown key {key}" for key in sorted(set(state) - STATE_KEYS)]
    errors += [f"{key} is missing" for key in sorted(STATE_KEYS - set(state))]
    if errors:
        return errors
    if not (is_int(state["version"]) and state["version"] == 1):
        return [f"version {shown(state['version'])} is not 1"]
    if state["item"] != item:
        return [f"it is the state of {shown(state['item'])}, not of {item}"]
    if not (is_int(state["level"]) and str(state["level"]) in LEVELS):
        return [f"level {shown(state['level'])} is not one of 1 to 5"]
    if not isinstance(state["text_only"], bool):
        errors.append("text_only is not true or false")
    for key in ("rounds", "seq"):
        if not (is_int(state[key]) and state[key] >= 0):
            errors.append(f"{key} {shown(state[key])} is not an integer of 0 or more")
    if not (is_int(state["extra_rounds"]) and 0 <= state["extra_rounds"] <= MAX_EXTRA_ROUNDS):
        errors.append(f"extra_rounds {shown(state['extra_rounds'])} is not an integer from 0 to {MAX_EXTRA_ROUNDS}")
    for key, (required, optional) in ENTRY_KEYS.items():
        if not isinstance(state[key], list):
            errors.append(f"{key} is not a list")
            continue
        for index, entry in enumerate(state[key]):
            if not isinstance(entry, dict) or not required <= set(entry) <= required | optional:
                errors.append(f"{key}.{index} must be an object with {', '.join(sorted(required))}"
                              + (f" and optionally {', '.join(sorted(optional))}" if optional else ""))
            elif not all(is_text(entry[field]) for field in entry):
                errors.append(f"{key}.{index}: every field must be a non-empty string")
    if errors:
        return errors
    stages = [entry["stage"] for entry in state["done"]]
    errors += [f"done holds stage {name} twice" for name in twice(stages)]
    passed = [(entry["after"], entry["by"]) for entry in state["gates"]]
    errors += [f"gates holds the gate after {after} by {by} twice" for after, by in twice(passed)]
    errors += [f"gates holds a gate after {after}, which is not done" for after, _ in passed if after not in stages]
    if "review" in stages and "build" not in stages:
        errors.append("done holds review without build")
    return errors + sent_back_problems(state["sent_back"]) + alignment_problems(state["alignment"])


def sent_back_problems(value) -> list[str]:
    if not isinstance(value, dict):
        return ["sent_back is not an object of stage names to counts"]
    return [f"sent_back.{shown(stage)}: {shown(count)} is not an integer of 1 or more" for stage, count in value.items()
            if not is_text(stage) or not (is_int(count) and count >= 1)]


def alignment_problems(value) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, dict) or set(value) != {"at", "covers"} or not is_text(value["at"]):
        return ["alignment is neither null nor an object with at and covers"]
    return [f"alignment.{problem}" for problem in covers_problems(value["covers"])]


def read_state(folder: Path, item: str) -> dict | None:
    """The item's checked state, or None when it has none. A file that cannot be used stops here, untouched."""
    path = folder / STATE_FILE
    data, errors = load(path)
    if errors and errors[0] == f"{path}: no such file":
        return None
    if errors:
        raise Refused(f"roles: {errors[0]}; the file is left as it is")
    try:
        found = state_problems(data, item)
    except RecursionError:
        found = ["nested too deep"]
    if found:
        raise Refused("\n".join(f"roles: {path}: {error}; the file is left as it is" for error in found))
    return data


def write_state(folder: Path, state: dict) -> None:
    """Write pipeline.json whole: a 0600 temp file in the same folder, then a rename over the old one."""
    handle, temp = tempfile.mkstemp(prefix=".pipeline.", suffix=".tmp", dir=folder)
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            stream.write(json.dumps(state, indent=2, ensure_ascii=False) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temp, 0o600)
        os.replace(temp, folder / STATE_FILE)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temp)
        raise


def needs_from_var(data: dict, base: Path, rid: str) -> list[str]:
    """The names a role's prompt takes from --var, in the order it uses them."""
    text, problem = read_prompt(base, data["roles"][rid]["prompt"])
    if problem:
        raise Refused(f"roles: roles.{rid}.prompt: {problem}")
    return [name for name in placeholders(text)[0] if name not in FILLED]


def next_step(data: dict, base: Path, state: dict, folder: Path) -> dict:
    """What the item does now, from the map as it is: run a stage, pass a gate, ask past the last review round,
    or nothing left. base is the map's folder."""
    level = state["level"]
    entry = data["levels"][str(level)]
    stages = entry["stages"]
    names = [stage["stage"] for stage in stages]
    done = {item["stage"] for item in state["done"]}
    passed = {(item["after"], item["by"]) for item in state["gates"]}
    head = {"item": state["item"], "level": level}
    rounds = {"review_rounds": entry["review_rounds"], "extra_rounds": state["extra_rounds"]}
    tail = {"ignored": [item["stage"] for item in state["done"] if item["stage"] not in names],
            "file": str(folder / STATE_FILE)}
    waiting = [gate for name in names for gate in entry["gates"]
               if gate["after"] == name and (gate["after"], gate["who"]) not in passed]
    aligning = alignment_gate(entry)

    def gate(found: dict) -> dict:
        return {"action": "gate", **head, "after": found["after"], "who": found["who"],
                "alignment": (found["after"], found["who"]) == aligning, **tail}
    for index, stage in enumerate(stages):
        if stage["stage"] in done:
            continue
        before = [gate for gate in waiting if names.index(gate["after"]) < index]
        if before:
            return gate(before[0])
        if state["rounds"] > entry["review_rounds"] + state["extra_rounds"] and "review" not in done:
            return {"action": "rounds-exhausted", **head, "rounds": state["rounds"], **rounds,
                    "after_last_round": entry["after_last_round"], **tail}
        members = stage.get("text_only", stage["roles"]) if state["text_only"] else stage["roles"]
        dispatch = config_get("dispatch") or {}
        rows = []
        for rid in members:
            values, source = pick(data["roles"][rid], dispatch, class_of(data, level))
            rows.append({"role": rid, "display": data["roles"][rid]["display"], **values, "source": source,
                         "vars": needs_from_var(data, base, rid)})
        reviewed = reviewed_stage(stage["stage"])
        extra = {"sent_back": state["sent_back"].get(reviewed, 0)} if reviewed is not None else {}
        return {"action": "run", **head, "text_only": state["text_only"], "stage": stage["stage"], "roles": rows,
                "panel": stage.get("panel", False), "n": state["seq"] + 1,
                "round": state["rounds"] + 1 if stage["stage"] in ("build", "review") else 1, **rounds, **extra,
                **tail}
    if waiting:
        return gate(waiting[0])
    return {"action": "finished", **head, **tail}


def expected(step: dict) -> str:
    """What next asks for, in words, for a refusal."""
    if step["action"] == "run":
        return f"next for {step['item']} is to run stage {step['stage']}"
    if step["action"] == "gate":
        return f"next for {step['item']} is the gate after {step['after']}, passed by {step['who']}"
    if step["action"] == "rounds-exhausted":
        return (f"{step['item']} is past its last review round ({step['rounds']} failed, review_rounds "
                f"{step['review_rounds']}, extra_rounds {step['extra_rounds']}); relevel --more-rounds gives more")
    return f"{step['item']} is finished"


def no_pipeline(item: str) -> Refused:
    return Refused(f"roles: {item} has no pipeline; run start first")


@contextlib.contextmanager
def changing(args):
    """The checked map, its folder, the item's folder, and its state, held under the lock while a command changes
    it. An item with no pipeline is refused before anything is made, the lock file included."""
    data, path = read_map(args.map)
    folder = item_folder(args.item, args.dir, create=False)
    if not (folder / STATE_FILE).is_file():
        if (folder / STATE_FILE).exists():
            raise Refused(f"roles: {folder / STATE_FILE}: not a regular file; the file is left as it is")
        raise no_pipeline(args.item)
    with state_lock(folder):
        state = read_state(folder, args.item)
        if state is None:
            raise no_pipeline(args.item)
        yield data, path.parent, folder, state


def drop_stale_alignment(entry: dict, state: dict) -> None:
    """Forget the page once its gate is no longer passed: a yes given later was not given to that page."""
    gate = alignment_gate(entry)
    passed = {(item["after"], item["by"]) for item in state["gates"]}
    if state["alignment"] is not None and (gate is None or gate not in passed):
        state["alignment"] = None


def reopen_from(state: dict, names: list[str], stage: str) -> None:
    """Take out of done the stage and every stage after it in the level's order, and the gates passed after them."""
    dropped = set(names[names.index(stage):])
    state["done"] = [entry for entry in state["done"] if entry["stage"] not in dropped]
    state["gates"] = [entry for entry in state["gates"] if entry["after"] not in dropped]


def log(state: dict, what: str, note: str | None = None) -> None:
    state["log"].append({"at": now(), "what": what + (f": {note}" if note else "")})


def command_start(args) -> dict:
    level_arg(args.level)
    data, path = read_map(args.map)
    folder = item_folder(args.item, args.dir, create=True)
    with state_lock(folder):
        if read_state(folder, args.item) is not None:
            raise Refused(f"roles: {args.item} already has a pipeline in {folder / STATE_FILE}; use next, or "
                          f"relevel to change its level")
        state = {"version": 1, "item": args.item, "level": args.level, "text_only": args.text_only, "rounds": 0,
                 "extra_rounds": 0, "seq": 0, "done": [], "gates": [], "log": [], "sent_back": {}, "alignment": None}
        log(state, f"started at level {args.level}" + (", text-only" if args.text_only else ""))
        write_state(folder, state)
    return next_step(data, path.parent, state, folder)


def command_next(args) -> dict:
    data, path = read_map(args.map)
    folder = item_folder(args.item, args.dir, create=False)
    state = read_state(folder, args.item)
    if state is None:
        raise no_pipeline(args.item)
    return next_step(data, path.parent, state, folder)


def command_status(args) -> dict:
    data, path = read_map(args.map)
    folder = item_folder(args.item, args.dir, create=False)
    state = read_state(folder, args.item)
    if state is None:
        return {"item": args.item, "started": False, "file": str(folder / STATE_FILE)}
    return {**state, "started": True, "file": str(folder / STATE_FILE),
            "next": next_step(data, path.parent, state, folder)}


def one_line(note: str | None) -> str | None:
    if note is not None and (not note.strip() or len(note.splitlines()) != 1 or len(note) > NOTE_MAX):
        raise Refused(f"roles: --note must be one non-blank line of at most {NOTE_MAX} characters")
    return note


def command_done(args) -> dict:
    note = one_line(args.note)
    with changing(args) as (data, base, folder, state):
        if args.n is not None and args.n != state["seq"] + 1:
            raise Refused(f"roles: --n {args.n} is not {state['seq'] + 1}: another session already recorded "
                          f"something for {args.item}; run next again")
        step = next_step(data, base, state, folder)
        if step["action"] != "run" or step["stage"] != args.stage:
            raise Refused(f"roles: {expected(step)}, not done {args.stage}")
        reviewed = reviewed_stage(args.stage)
        if args.fail and args.stage != "review" and reviewed is None:
            raise Refused(f"roles: --fail is only for the stage named review or a stage named <stage>-review, not "
                          f"{args.stage}")
        state["seq"] += 1
        if args.fail and reviewed is not None:
            names = [stage["stage"] for stage in data["levels"][str(state["level"])]["stages"]]
            reopen_from(state, names, reviewed)
            drop_stale_alignment(data["levels"][str(state["level"])], state)
            state["sent_back"][reviewed] = state["sent_back"].get(reviewed, 0) + 1
            log(state, f"{args.stage} failed", note)
        elif args.fail:
            state["rounds"] += 1
            names = [stage["stage"] for stage in data["levels"][str(state["level"])]["stages"]]
            reopen_from(state, names, "build")
            log(state, f"review failed, round {state['rounds']}", note)
        else:
            state["done"].append({"stage": args.stage, "at": now(), **({"note": note} if note else {})})
            log(state, f"done {args.stage}", note)
        write_state(folder, state)
    return next_step(data, base, state, folder)


def command_gate(args) -> dict:
    with changing(args) as (data, base, folder, state):
        step = next_step(data, base, state, folder)
        if (step["action"] != "gate" or step["after"] != args.after
                or (args.by != "user" and step["who"] != args.by)):
            raise Refused(f"roles: {expected(step)}, not the gate after {args.after} by {args.by}")
        passing = {"after": args.after, "by": step["who"], "at": now()}
        if args.by != step["who"]:
            passing["passed_by"] = args.by
        state["gates"].append(passing)
        log(state, f"gate after {args.after} passed by {args.by}")
        write_state(folder, state)
    return next_step(data, base, state, folder)


def command_reopen(args) -> dict:
    note = one_line(args.note)
    with changing(args) as (data, base, folder, state):
        names = [stage["stage"] for stage in data["levels"][str(state["level"])]["stages"]]
        done = [entry["stage"] for entry in state["done"]]
        if args.stage not in names or args.stage not in done:
            raise Refused(f"roles: {args.stage} is not a done stage of level {state['level']}; done there: "
                          f"{', '.join(name for name in names if name in done) or 'none'}")
        reopen_from(state, names, args.stage)
        drop_stale_alignment(data["levels"][str(state["level"])], state)
        log(state, f"reopened {args.stage}", note)
        write_state(folder, state)
    return next_step(data, base, state, folder)


def command_relevel(args) -> dict:
    if args.level is None and args.kind is None and args.more_rounds is None:
        raise Refused("roles: relevel needs --level, --text-only or --code, or --more-rounds")
    level_arg(args.level)
    if args.more_rounds is not None and not 1 <= args.more_rounds <= MAX_ROUNDS:
        raise Refused(f"roles: --more-rounds must be from 1 to {MAX_ROUNDS}")
    with changing(args) as (data, base, folder, state):
        if args.more_rounds is not None and state["extra_rounds"] + args.more_rounds > MAX_EXTRA_ROUNDS:
            raise Refused(f"roles: {args.item} already has {state['extra_rounds']} extra review rounds; at most "
                          f"{MAX_EXTRA_ROUNDS} in all")
        if args.level is not None and args.level != state["level"]:
            log(state, f"level {state['level']} to {args.level}")
            state["level"] = args.level
        if args.kind is not None and (args.kind == "text") != state["text_only"]:
            state["text_only"] = args.kind == "text"
            log(state, "now text-only" if state["text_only"] else "now changes code")
        if args.more_rounds is not None:
            # N rounds past where the item stands: a level lowered after failed rounds may sit far past its limit
            limit = data["levels"][str(state["level"])]["review_rounds"]
            extra = max(state["extra_rounds"] + args.more_rounds, state["rounds"] - limit + args.more_rounds - 1)
            if extra > MAX_EXTRA_ROUNDS:
                raise Refused(f"roles: {args.item} would have {extra} extra review rounds; at most "
                              f"{MAX_EXTRA_ROUNDS} in all")
            log(state, f"{args.more_rounds} more review rounds: extra_rounds {state['extra_rounds']} to {extra}")
            state["extra_rounds"] = extra
        write_state(folder, state)
    return next_step(data, base, state, folder)


# The alignment page: what the user reads before saying yes, written beside the item's pipeline.json.

TEMPLATE = MOD_DIR / "templates" / "alignment.html"
STDIN_MAX = 1 << 20  # bytes
ENTRY_MAX = 400
NAME_MAX = 200
REVIEWERS_MAX = 10
LINE_BREAKS = set("\n\r\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029")  # every break str.splitlines() knows, as threads.py
ALIGN_LISTS = {"summary": (1, 5), "decisions": (0, 30), "risks": (0, 30), "out": (0, 30), "validation": (0, 30)}
COVERS = {"push": ("branch", "remote"), "pr": ("base",), "review": ("reviewers",)}  # in the order they happen
SECTIONS = (("decisions", "Decisions"), ("risks", "Risks"), ("out", "What stays out"),
            ("validation", "How it will be validated"), ("covers", "What your yes covers"))
NO_COVER = "A yes covers nothing beyond going on."
SLOT = re.compile(r"\{\{([a-z_]+)\}\}")


def read_alignment(raw: bytes) -> dict:
    """The checked content of the page from the bytes on stdin; anything off is refused, never trimmed."""
    if len(raw) > STDIN_MAX:
        raise Refused(f"roles: stdin holds more than {STDIN_MAX} bytes")
    if not raw.strip():
        raise Refused("roles: align reads one JSON object on stdin, and stdin is empty")
    try:
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=no_duplicates)
    except RecursionError:
        raise Refused("roles: stdin is nested too deep")
    except UnicodeDecodeError as error:
        raise Refused(f"roles: stdin is not UTF-8 ({error.reason})")
    except ValueError as error:
        raise Refused(f"roles: stdin is not JSON ({error})")
    if not isinstance(data, dict):
        raise Refused("roles: stdin must be one JSON object")
    errors = [f"unknown key {key}" for key in sorted(set(data) - set(ALIGN_LISTS) - {"covers"})]
    errors += [f"{key} is missing" for key in ALIGN_LISTS if key not in data]
    for key, (fewest, most) in ALIGN_LISTS.items():
        value = data.get(key, [])
        if not isinstance(value, list):
            errors.append(f"{key} must be a list")
        elif not fewest <= len(value) <= most:
            errors.append(f"{key} holds {len(value)} entries; it takes {fewest} to {most}")
        else:
            errors += [f"{key}.{index}: {problem}" for index, entry in enumerate(value)
                       for problem in [text_problem(entry, ENTRY_MAX)] if problem]
    covers = data.get("covers", {})
    errors += covers_problems(covers)
    if errors:
        raise Refused("\n".join(f"roles: stdin: {error}; nothing was written" for error in errors))
    return {**{key: data[key] for key in ALIGN_LISTS}, "covers": covers}


def text_problem(entry, most: int) -> str | None:
    """Why a text is not one non-blank line of at most `most` characters of valid Unicode, or None."""
    if not isinstance(entry, str):
        return f"must be a string, not {shown(entry)}"
    try:
        entry.encode("utf-8")
    except UnicodeEncodeError:
        return "holds a lone surrogate, which is not valid Unicode"
    if not entry.strip():
        return "is blank"
    if LINE_BREAKS.intersection(entry):
        return "must be one line, with no line break"
    if len(entry) > most:
        return f"has {len(entry)} characters; at most {most}"
    return None


def covers_problems(covers) -> list[str]:
    """What is wrong with a covers object: {"push": {branch, remote}, "pr": {base}, "review": {reviewers}}."""
    if not isinstance(covers, dict):
        return ["covers must be an object with push, pr, and review, each optional"]
    errors = [f"covers: unknown key {key}" for key in sorted(set(covers) - set(COVERS))]
    if "pr" in covers and "push" not in covers:
        errors.append("covers: pr needs push: a pull request is opened from the pushed branch")
    if "review" in covers and "pr" not in covers:
        errors.append("covers: review needs pr: review is requested on the pull request")
    for key, names in COVERS.items():
        if key not in covers:
            continue
        value = covers[key]
        if not isinstance(value, dict):
            errors.append(f"covers.{key} must be an object with {', '.join(names)}")
            continue
        errors += [f"covers.{key}: unknown key {name}" for name in sorted(set(value) - set(names))]
        errors += [f"covers.{key}.{name} is missing" for name in names if name not in value]
        for name in (name for name in names if name in value):
            if name != "reviewers":
                problem = text_problem(value[name], NAME_MAX)
                errors += [f"covers.{key}.{name}: {problem}"] if problem else []
            elif not isinstance(value[name], list) or not 1 <= len(value[name]) <= REVIEWERS_MAX:
                errors.append(f"covers.review.reviewers must name 1 to {REVIEWERS_MAX} reviewers")
            else:
                errors += [f"covers.review.reviewers.{index}: {problem}" for index, entry in enumerate(value[name])
                           for problem in [text_problem(entry, NAME_MAX)] if problem]
    return errors


def covers_lines(covers: dict) -> list[str]:
    """What the yes allows, one line per key given, in the order the steps happen; the one line when none."""
    lines = []
    if "push" in covers:
        lines.append(f"push the branch {covers['push']['branch']} to {covers['push']['remote']}, once the "
                     f"repository's tests pass on it")
    if "pr" in covers:
        lines.append(f"open a pull request from it into {covers['pr']['base']}")
    if "review" in covers:
        lines.append(f"request review from {', '.join(covers['review']['reviewers'])}, once the checks on the "
                     f"pull request are green")
    return lines or [NO_COVER]


def fill_template(template: str, values: dict[str, str]) -> str:
    """Put each value in its {{slot}}. The template must hold every slot of values and no other: a slot missing
    or one left unfilled is refused. One pass, so a value holding {{x}} stays as it is."""
    found = set(SLOT.findall(template))
    if found != set(values):
        missing, unknown = sorted(set(values) - found), sorted(found - set(values))
        raise Refused(f"roles: {TEMPLATE.name}: " + "; ".join(
            part for part in (f"no slot for {', '.join(missing)}" if missing else "",
                              f"no value for {', '.join(unknown)}" if unknown else "") if part))
    return SLOT.sub(lambda match: values[match.group(1)], template)


def page_html(template: str, item: str, level: int, page: dict) -> str:
    def items(entries: list[str]) -> str:
        if not entries:
            return '<p class="none">none</p>'
        return "<ul>\n" + "\n".join(f"<li>{html.escape(entry)}</li>" for entry in entries) + "\n</ul>"
    values = {key: items(page[key]) for key, _ in SECTIONS if key != "covers"}
    lines = covers_lines(page["covers"])
    values["covers"] = f"<p>{html.escape(NO_COVER)}</p>" if lines == [NO_COVER] else items(lines)
    values.update(item=html.escape(item), level=str(level),
                  summary="\n".join(f"<p>{html.escape(line)}</p>" for line in page["summary"]))
    return fill_template(template, values)


def page_markdown(item: str, level: int, page: dict) -> str:
    lines = [f"{item} · level {level}", "", "# Alignment", ""]
    lines += [part for line in page["summary"] for part in (f"> {line}", ">")][:-1]
    for key, title in SECTIONS:
        lines += ["", f"## {title}", ""]
        if key == "covers":
            built = covers_lines(page["covers"])
            lines += built if built == [NO_COVER] else [f"- {line}" for line in built]
        else:
            lines += [f"- {entry}" for entry in page[key]] or ["none"]
    return "\n".join(lines) + "\n"


def temp_file(folder: Path, name: str, text: str) -> str:
    """A 0600 temp file beside folder/name holding text, written and synced; its path."""
    handle, temp = tempfile.mkstemp(prefix=f".{name}.", suffix=".tmp", dir=folder)
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temp, 0o600)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temp)
        raise
    return temp


def write_pair(folder: Path, texts: dict[str, str]) -> None:
    """Write both files or neither: both temp files first, then the renames. When the second rename fails, the
    first file is put back as it was, or removed when there was none, and the error goes on."""
    for name in texts:
        if (folder / name).is_dir():
            raise Refused(f"roles: {folder / name} is a folder; nothing was written")
    temps = {}
    try:
        for name, text in texts.items():
            temps[name] = temp_file(folder, name, text)
        renamed = []
        for name, temp in temps.items():
            target = folder / name
            old = target.read_bytes() if target.is_file() else None
            try:
                os.replace(temp, target)
            except BaseException:
                for done_name, done_old in renamed:
                    if done_old is None:
                        with contextlib.suppress(OSError):
                            os.unlink(folder / done_name)
                    else:
                        os.replace(temp_bytes(folder, done_name, done_old), folder / done_name)
                raise
            renamed.append((name, old))
    finally:
        for temp in temps.values():
            with contextlib.suppress(OSError):
                os.unlink(temp)


def temp_bytes(folder: Path, name: str, data: bytes) -> str:
    handle, temp = tempfile.mkstemp(prefix=f".{name}.", suffix=".tmp", dir=folder)
    with os.fdopen(handle, "wb") as stream:
        stream.write(data)
    return temp


def command_align(args) -> dict:
    page = read_alignment(sys.stdin.buffer.read(STDIN_MAX + 1))
    try:
        template = TEMPLATE.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise Refused(f"roles: {TEMPLATE} cannot be read ({error})")
    with changing(args) as (data, base, folder, state):
        step = next_step(data, base, state, folder)
        if step["action"] != "gate" or not step["alignment"]:
            raise Refused(f"roles: align writes the page only while the alignment gate waits; {expected(step)}; "
                          f"nothing was written")
        if page["covers"] and not options_of(data)["alignment_covers_pr"]:
            raise Refused("roles: stdin: covers must be empty: the map's alignment_covers_pr is off, so the yes "
                          "covers nothing; nothing was written")
        texts = {"alignment.md": page_markdown(args.item, state["level"], page),
                 "alignment.html": page_html(template, args.item, state["level"], page)}
        write_pair(folder, texts)
        state["alignment"] = {"at": now(), "covers": page["covers"]}
        log(state, "alignment page written")
        write_state(folder, state)
    return {"md": str(folder / "alignment.md"), "html": str(folder / "alignment.html"),
            "covers": covers_lines(page["covers"])}


STATE_COMMANDS = {"start": command_start, "next": command_next, "done": command_done, "gate": command_gate,
                  "reopen": command_reopen, "relevel": command_relevel, "status": command_status,
                  "align": command_align}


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
    item = argparse.ArgumentParser(add_help=False, parents=[shared])
    item.add_argument("item", metavar="ITEM")
    item.add_argument("--dir", help="the item's folder, instead of one under state_dir")
    start = commands.add_parser("start", parents=[item], help="start the item's pipeline at a level")
    start.add_argument("--level", type=int, required=True)
    start.add_argument("--text-only", action="store_true", help="the item changes only text, no code")
    commands.add_parser("next", parents=[item], help="print what the item does now")
    done = commands.add_parser("done", parents=[item], help="record that the stage next named has run")
    done.add_argument("stage", metavar="STAGE")
    done.add_argument("--fail", action="store_true", help="the review stage failed: build runs again")
    done.add_argument("--note", help=f"one line of at most {NOTE_MAX} characters")
    done.add_argument("--n", type=int, metavar="N", help="the n next gave; refused when the item moved on since")
    gate = commands.add_parser("gate", parents=[item], help="record that the gate next named was passed")
    gate.add_argument("after", metavar="AFTER")
    gate.add_argument("--by", required=True, metavar="WHO")
    reopen = commands.add_parser("reopen", parents=[item], help="take a done stage, and every stage after it, "
                                                               "out of done")
    reopen.add_argument("stage", metavar="STAGE")
    reopen.add_argument("--note", help=f"one line of at most {NOTE_MAX} characters")
    relevel = commands.add_parser("relevel", parents=[item], help="change the level, the kind, or the rounds left")
    relevel.add_argument("--level", type=int)
    kind = relevel.add_mutually_exclusive_group()
    kind.add_argument("--text-only", dest="kind", action="store_const", const="text")
    kind.add_argument("--code", dest="kind", action="store_const", const="code")
    relevel.add_argument("--more-rounds", type=int, metavar="N", help="give N more review rounds (1 to 5)")
    commands.add_parser("status", parents=[item], help="print the item's state and what it does now")
    commands.add_parser("align", parents=[item], help="write the item's alignment page from JSON on stdin")
    args = parser.parse_args(argv)
    try:
        if args.command == "check":
            data, path = read_map(args.map)
            print(f"ok: {len(data['roles'])} roles, levels 1-5, map {path}")
            return 0
        if args.command in STATE_COMMANDS:
            result = STATE_COMMANDS[args.command](args)
        else:
            result = command_list(args) if args.command == "list" else command_brief(args)
    except Refused as refusal:
        print(refusal, file=sys.stderr)
        return 1
    except OSError as error:  # a folder or file the state commands cannot read or write
        print(f"roles: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
