import datetime
import hashlib
import html
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import time

import pytest

from conftest import InProcess, time_limit

SKILL = Path(__file__).resolve().parents[1] / "skills" / "jsmd"
MOD = SKILL / "mods" / "roles"
SCRIPT = MOD / "scripts" / "roles.py"
CONFIG = SKILL / "scripts" / "config.py"
PROMPTS = sorted((MOD / "prompts").glob("*.md"))
VARS = ["--var", "request_source=docs/specs/item.md", "--var", "rules=AGENTS.md"]
DEV_VARS = [*VARS, "--var", "workdir=/work/item"]  # the dev prompt also takes the worktree it works in

sys.path.insert(0, str(SKILL / "scripts"))
import metrics  # noqa: E402

script = InProcess(SCRIPT, CONFIG)


def run(*args, settings=None):
    """roles.py with a settings file of its own: never the user's."""
    return script(*args, env={**os.environ, "JSMD_CONFIG": str(settings)})


def test_a_script_that_hangs_fails_the_test_that_ran_it():
    with pytest.raises(pytest.fail.Exception, match="did not end in 1 s"), time_limit(1):
        time.sleep(5)


def test_a_script_that_hangs_after_its_child_ended_still_fails():
    """The limit of the child, a script run inside this one, ended the limit of its caller."""
    with pytest.raises(pytest.fail.Exception, match="did not end in 1 s"), time_limit(1):
        run("check", settings="none.json")
        time.sleep(5)


def test_a_script_in_this_process_sees_the_real_subprocess_but_for_run(monkeypatch):
    monkeypatch.delenv("JSMD_CONFIG", raising=False)
    seen = script.module.subprocess
    assert seen.SubprocessError is subprocess.SubprocessError and seen.TimeoutExpired is subprocess.TimeoutExpired
    child = [sys.executable, str(CONFIG), "path"]
    assert seen.run(child, capture_output=True, encoding="utf-8", timeout=10).stdout.endswith("config.json\n")
    assert seen.run(child, capture_output=False, encoding="utf-8", timeout=10).stdout is None
    with pytest.raises(subprocess.TimeoutExpired):
        seen.run(child, capture_output=True, encoding="utf-8", timeout=0)


def test_a_run_in_this_process_answers_as_one_of_its_own(tmp_path):
    """Most tests here call main() to save the start of an interpreter: hold the two to the same answer."""
    env = {**os.environ, "JSMD_CONFIG": str(tmp_path / "none.json"), "XDG_STATE_HOME": str(tmp_path / "xdg"),
           "HOME": str(tmp_path), "COLUMNS": "80"}
    page = json.dumps({"summary": ["é"]})
    for args in (["check"], ["list", "--level", "3"], ["list", "9"], ["nothing"], ["check", "--map", tmp_path / "none"],
                 ["check", "--map", "/nope/a\rb"], ["check", "--map", "/nope/\udce9x"],
                 ["next", "ABC-1"], ["align", "ABC-1"]):
        real = subprocess.run([sys.executable, str(SCRIPT), *map(str, args)], capture_output=True, encoding="utf-8",
                              env=env, input=page, timeout=20)
        here = script(*args, env=env, input=page)
        assert (here.returncode, here.stdout, here.stderr) == (real.returncode, real.stdout, real.stderr), args


@pytest.fixture
def settings(tmp_path):
    """A settings path; write(data) creates the file, and until then it does not exist."""
    path = tmp_path / "config.json"

    def write(data):
        path.write_text(json.dumps({"version": 1, **data}), encoding="utf-8")
        return path
    write.path = path
    return write


@pytest.fixture
def roles(settings):
    def call(*args, config=None):
        return run(*args, settings=config or settings.path)
    return call


@pytest.fixture
def copy(tmp_path):
    """A copy of the shipped map and its prompts; copy(change) applies change(data) and returns the map's path."""
    folder = tmp_path / "map"
    shutil.copytree(MOD / "prompts", folder / "prompts")
    path = folder / "roles.json"

    def make(change=None):
        data = json.loads((MOD / "roles.json").read_text(encoding="utf-8"))
        if change:
            change(data)
        path.write_text(json.dumps(data), encoding="utf-8")
        return path
    make.folder = folder
    return make


def out(result):
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def refused(result, text):
    assert result.returncode == 1, result.stdout
    assert text in result.stderr, result.stderr
    assert result.stdout == ""


# check

def test_check_passes_on_the_shipped_map(roles):
    result = roles("check")
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == f"ok: 14 roles, levels 1-5, map {MOD / 'roles.json'}"


def test_check_fails_on_a_role_with_no_prompt_file(roles, copy):
    path = copy()
    (copy.folder / "prompts" / "qa.md").unlink()
    refused(roles("check", "--map", path), "roles: roles.qa.prompt: prompt file prompts/qa.md does not exist")


def test_check_fails_on_a_stage_that_names_no_role(roles, copy):
    path = copy(lambda d: d["levels"]["2"]["stages"][0].update(roles=[]))
    refused(roles("check", "--map", path), "roles: levels.2.stages.scope.roles: the stage names no role")


def test_check_fails_on_a_gate_after_an_unknown_stage(roles, copy):
    path = copy(lambda d: d["levels"]["3"]["gates"].append({"after": "deploy", "who": "user"}))
    refused(roles("check", "--map", path), "roles: levels.3.gates.2.after: the level has no stage deploy")


def test_check_refuses_stages_and_roles_that_share_a_reply_file_name(roles, copy):
    def same_level(data):
        data["roles"]["security-reviewer"] = dict(data["roles"]["reviewer"])
        data["levels"]["1"]["stages"] = [
            {"stage": "api-security", "roles": ["reviewer"]},
            {"stage": "api", "roles": ["security-reviewer"]},
            *data["levels"]["1"]["stages"],
        ]

    def across_levels(data):
        data["roles"]["security-reviewer"] = dict(data["roles"]["reviewer"])
        data["levels"]["1"]["stages"].insert(0, {"stage": "api-security", "roles": ["reviewer"]})
        data["levels"]["2"]["stages"].insert(0, {"stage": "api", "roles": ["security-reviewer"]})

    def distinct(data):
        data["roles"]["security_reviewer"] = dict(data["roles"]["reviewer"])
        data["levels"]["1"]["stages"] = [
            {"stage": "api-security", "roles": ["reviewer"]},
            {"stage": "api", "roles": ["security_reviewer"]},
            *data["levels"]["1"]["stages"],
        ]

    for change in (same_level, across_levels):
        refused(roles("check", "--map", copy(change)), "share the reply file name api-security-reviewer.json")
    assert roles("check", "--map", copy(distinct)).returncode == 0


def drop(key):
    return lambda d: d.pop(key)


def set_in(*keys, value):
    def change(data):
        for key in keys[:-1]:
            data = data[key]
        data[keys[-1]] = value
    return change


def delete_in(*keys):
    def change(data):
        for key in keys[:-1]:
            data = data[key]
        del data[keys[-1]]
    return change


BROKEN = {
    "version_not_1": (set_in("version", value=2), "version: must be 1"),
    "version_true": (set_in("version", value=True), "version: must be 1"),
    "unknown_top_level_key": (set_in("stages", value={}), "stages: unknown top-level key"),
    "class_missing": (delete_in("classes", "standard"), "classes.standard: missing"),
    "class_names_no_level": (set_in("classes", "critical", value=6), "classes.critical: level 6 does not exist"),
    "classes_decrease": (set_in("classes", "standard", value=5), "classes: must increase"),
    "role_id_shape": (lambda d: d["roles"].update({"Dev Lead": d["roles"]["dev"]}),
                      "roles.Dev Lead: role id must match ^[a-z][a-z0-9_-]{0,23}$"),
    "role_id_too_long": (lambda d: d["roles"].update({"a" * 25: d["roles"]["dev"]}),
                         f"roles.{'a' * 25}: role id must match"),
    "role_without_prompt": (delete_in("roles", "dev", "prompt"), "roles.dev.prompt: missing"),
    "prompt_outside_with_dots": (set_in("roles", "dev", "prompt", value="../dev.md"),
                                 "roles.dev.prompt: prompt ../dev.md leaves the map's folder"),
    "prompt_absolute": (set_in("roles", "dev", "prompt", value=str(MOD / "prompts" / "dev.md")),
                        f"roles.dev.prompt: prompt {MOD / 'prompts' / 'dev.md'} must be a path relative"),
    "model_not_string": (set_in("roles", "dev", "model", value=4),
                         "roles.dev.model: must be a non-empty string or null"),
    "effort_not_string": (set_in("roles", "dev", "effort", value=["high"]), "roles.dev.effort: must be"),
    "returns_missing": (delete_in("roles", "qa", "returns"), "roles.qa.returns: must be a non-empty list"),
    "returns_empty": (set_in("roles", "qa", "returns", value=[]), "roles.qa.returns: must be a non-empty list"),
    "level_missing": (delete_in("levels", "5"), "levels.5: missing"),
    "level_extra": (lambda d: d["levels"].update({"6": d["levels"]["5"]}), "levels.6: no such level"),
    "level_without_stages": (set_in("levels", "1", "stages", value=[]), "levels.1.stages: the level has no stages"),
    "stage_without_name": (delete_in("levels", "1", "stages", 0, "stage"), "levels.1.stages.0: the stage has no name"),
    "stage_name_twice": (set_in("levels", "1", "stages", 1, "stage", value="build"),
                         "levels.1.stages.1: stage build is used twice in the level"),
    "stage_roles_missing": (delete_in("levels", "1", "stages", 0, "roles"),
                            "levels.1.stages.build.roles: the stage names no role"),
    "stage_unknown_role": (set_in("levels", "1", "stages", 0, "roles", value=["builder"]),
                           "levels.1.stages.build.roles: no role builder"),
    "text_only_unknown_role": (set_in("levels", "3", "stages", 4, "text_only", value=["auditor"]),
                               "levels.3.stages.review.text_only: no role auditor"),
    "text_only_not_subset": (set_in("levels", "3", "stages", 4, "text_only", value=["dev"]),
                             "levels.3.stages.review.text_only: dev is not in the stage's roles"),
    "panel_not_boolean": (set_in("levels", "5", "stages", 6, "panel", value="yes"),
                          "levels.5.stages.review.panel: must be true or false"),
    "gate_unknown_who": (set_in("levels", "3", "gates", 0, "who", value="boss"),
                         "levels.3.gates.0.who: must be user or a role id, not boss"),
    "gate_who_not_text": (set_in("levels", "3", "gates", 0, "who", value=["user"]),
                          "levels.3.gates.0.who: must be user or a role id"),
    "review_rounds_negative": (set_in("levels", "2", "review_rounds", value=-1),
                               "levels.2.review_rounds: must be an integer from 0 to 5"),
    "review_rounds_not_integer": (set_in("levels", "2", "review_rounds", value="2"),
                                  "levels.2.review_rounds: must be an integer from 0 to 5"),
    "review_rounds_without_after_last_round": (delete_in("levels", "2", "after_last_round"),
                                               "levels.2.after_last_round: missing"),
    "after_last_round_unknown": (set_in("levels", "2", "after_last_round", value="retry"),
                                 "levels.2.after_last_round: must be ask-user or stop"),
    "no_review_stage": (set_in("levels", "1", "stages", 1, "stage", value="check"),
                        "levels.1.stages: no stage named review; every level has one, after build"),
    "no_review_stage_with_zero_rounds": (
        lambda d: d["levels"]["1"].update({"stages": d["levels"]["1"]["stages"][:1], "review_rounds": 0}),
        "levels.1.stages: no stage named review; every level has one, after build"),
    "review_before_build": (lambda d: d["levels"]["1"]["stages"].reverse(),
                            "levels.1.stages: review must come after build"),
}


@pytest.mark.parametrize("name", BROKEN)
def test_check_names_each_error_class(roles, copy, name):
    change, error = BROKEN[name]
    refused(roles("check", "--map", copy(change)), f"roles: {error}")


def test_check_refuses_a_map_that_is_not_json(roles, tmp_path):
    path = tmp_path / "roles.json"
    path.write_text("{", encoding="utf-8")
    refused(roles("check", "--map", path), f"roles: {path}: not JSON")


def test_check_refuses_a_map_that_is_not_an_object(roles, tmp_path):
    path = tmp_path / "roles.json"
    path.write_text("[]", encoding="utf-8")
    refused(roles("check", "--map", path), "roles: map: must be a JSON object")


def test_check_refuses_a_key_written_twice(roles, tmp_path):
    path = tmp_path / "roles.json"
    path.write_text('{"version": 1, "version": 1}', encoding="utf-8")
    refused(roles("check", "--map", path), "key used twice: version")


def test_check_refuses_an_empty_prompt_file(roles, copy):
    path = copy()
    (copy.folder / "prompts" / "plan.md").write_text("  \n", encoding="utf-8")
    refused(roles("check", "--map", path), "roles: roles.plan.prompt: prompt file prompts/plan.md is empty")


@pytest.mark.skipif(os.name != "posix", reason="needs a symbolic link")
def test_check_refuses_a_prompt_linked_from_outside_the_map_folder(roles, copy, tmp_path):
    path = copy()
    (tmp_path / "elsewhere.md").write_text("Do {item}. {request_source} {rules}\n", encoding="utf-8")
    (copy.folder / "prompts" / "dev.md").unlink()
    (copy.folder / "prompts" / "dev.md").symlink_to(tmp_path / "elsewhere.md")
    refused(roles("check", "--map", path), "roles: roles.dev.prompt: prompt prompts/dev.md leaves the map's folder")


@pytest.mark.parametrize("text, error", [
    ("Work on {Item}.", "variable {Item} is not named [a-z_]+"),
    ("Work on {item.id}.", "variable {item.id} is not named [a-z_]+"),
    ("Work on {}.", "variable {} is not named [a-z_]+"),
    ("A lone } here.", "a lone '}'"),
])
def test_check_refuses_a_prompt_variable_with_a_bad_name(roles, copy, text, error):
    path = copy()
    (copy.folder / "prompts" / "close.md").write_text(text, encoding="utf-8")
    refused(roles("check", "--map", path), f"roles: roles.close.prompt: prompts/close.md: {error}")


def test_check_lists_every_error_not_only_the_first(roles, copy):
    def break_three(data):
        data["version"] = 3
        data["levels"]["1"]["stages"][0]["roles"] = []
        data["levels"]["4"]["gates"] = [{"after": "deploy", "who": "user"}]
    result = roles("check", "--map", copy(break_three))
    lines = result.stderr.strip().splitlines()
    assert result.returncode == 1 and len(lines) == 3, result.stderr
    assert all(line.startswith("roles: ") for line in lines)


# list

def test_list_level_1_and_level_4_follow_the_map(roles):
    one, four = out(roles("list", "--level", 1)), out(roles("list", "--level", 4))
    assert [s["stage"] for s in one["stages"]] == ["build", "review"]
    assert [s["stage"] for s in four["stages"]] == ["situate", "scope", "refine", "plan", "plan-review", "build",
                                                    "review", "ship", "watch", "close"]
    assert (one["review_rounds"], four["review_rounds"]) == (1, 3)
    assert one["gates"] == [] and four["gates"] == [{"after": "refine", "who": "refine", "alignment": False},
                                                   {"after": "plan-review", "who": "user", "alignment": True},
                                                   {"after": "ship", "who": "user", "alignment": False}]


def test_list_class_picks_the_level_the_class_starts_at(roles):
    found = out(roles("list", "--class", "standard"))
    assert (found["level"], found["class"]) == (3, "standard")


def test_list_gives_a_level_the_class_that_reaches_it(roles):
    assert out(roles("list", "--level", 2))["class"] == "trivial"
    assert out(roles("list", "--level", 5))["class"] == "critical"


def test_list_without_level_prints_every_level(roles):
    assert [level["level"] for level in out(roles("list"))["levels"]] == [1, 2, 3, 4, 5]


def test_list_text_only_keeps_only_the_text_only_roles(roles):
    review = out(roles("list", "--level", 3, "--text-only"))["stages"][4]
    assert [r["role"] for r in review["roles"]] == ["reviewer", "context_reviewer"]


def test_list_without_text_only_keeps_every_role_and_shows_text_only(roles):
    review = out(roles("list", "--level", 3))["stages"][4]
    assert [r["role"] for r in review["roles"]] == ["reviewer", "context_reviewer", "qa"]
    assert review["text_only"] == ["reviewer", "context_reviewer"] and review["panel"] is False


def test_list_a_stage_without_text_only_runs_every_role_for_text_only_items(roles):
    review = out(roles("list", "--level", 5, "--text-only"))["stages"][6]
    assert [r["role"] for r in review["roles"]] == ["reviewer", "context_reviewer", "qa"] and review["panel"] is True


def test_list_falls_back_to_dispatch_for_a_null_model_and_effort(roles, settings):
    settings({"dispatch": {"standard": {"model": "model-b", "effort": "high"}}})
    dev = out(roles("list", "--level", 3))["stages"][2]["roles"][0]
    assert (dev["model"], dev["effort"]) == ("model-b", "high")
    assert dev["source"] == {"model": "dispatch", "effort": "dispatch"}


def test_list_prefers_the_map_over_dispatch(roles, settings, copy):
    settings({"dispatch": {"trivial": {"model": "model-a", "effort": "low"}}})
    path = copy(set_in("roles", "dev", "model", value="model-c"))
    dev = out(roles("list", "--level", 1, "--map", path))["stages"][0]["roles"][0]
    assert (dev["model"], dev["effort"]) == ("model-c", "low")
    assert dev["source"] == {"model": "map", "effort": "dispatch"}


def test_list_says_null_when_neither_map_nor_dispatch_has_a_model(roles):
    dev = out(roles("list", "--level", 1))["stages"][0]["roles"][0]
    assert (dev["model"], dev["effort"]) == (None, None)
    assert dev["source"] == {"model": None, "effort": None}


@pytest.mark.parametrize("args, error", [
    (("--level", 2, "--class", "standard"), "give --level or --class, not both"),
    (("--level", 6), "no level 6"),
    (("--level", 0), "no level 0"),
    (("--class", "urgent"), "no class urgent"),
])
def test_list_refuses(roles, args, error):
    refused(roles("list", *args), error)


def test_list_refuses_a_map_with_errors(roles, copy):
    refused(roles("list", "--level", 1, "--map", copy(set_in("version", value=2))), "roles: version: must be 1")


def test_a_settings_file_that_cannot_be_read_stops_the_script(roles, settings):
    settings.path.write_text("{", encoding="utf-8")
    result = roles("list")
    assert result.returncode != 0 and "the settings could not be read" in result.stderr


# brief

def test_brief_prints_the_documented_fields(roles):
    found = out(roles("brief", "reviewer", "--level", 3, "--item", "ABC-12", *VARS, "--var", "diff=main..topic"))
    assert set(found) == {"role", "display", "level", "stage", "model", "effort", "source", "description", "prompt",
                          "returns", "writes"}
    assert (found["role"], found["display"], found["level"], found["stage"]) == ("reviewer", "Tech lead", 3, "review")
    assert found["returns"] == ["findings", "verdict", "not_checked", "scope_check"] and found["writes"] == []


def test_brief_description_is_grouped_by_role_in_metrics(roles):
    found = out(roles("brief", "dev", "--level", 1, "--item", "ABC-12", *DEV_VARS))
    assert found["description"] == "dev: ABC-12"
    assert metrics.role_of(found["description"]) == "dev"


def test_brief_fills_the_variables_the_script_owns(roles):
    prompt = out(roles("brief", "dev", "--level", 1, "--item", "ABC-12", *DEV_VARS))["prompt"]
    assert "Dev for ABC-12, at the build stage of a level 1 item" in prompt
    assert "docs/specs/item.md" in prompt and "AGENTS.md" in prompt
    assert not re.search(r"\{[a-z_]+\}", prompt)


def test_brief_fails_not_guesses_when_a_required_variable_is_missing(roles):
    result = roles("brief", "reviewer", "--level", 3, "--item", "ABC-12", "--var", "rules=AGENTS.md")
    refused(result, "prompts/reviewer.md needs --var for: diff, request_source")


def test_brief_counts_an_empty_variable_as_missing(roles):
    result = roles("brief", "dev", "--level", 1, "--item", "ABC-12", "--var", "request_source=",
                   "--var", "rules=AGENTS.md")
    refused(result, "needs --var for: request_source")


def test_brief_refuses_a_variable_the_prompt_does_not_use(roles):
    result = roles("brief", "dev", "--level", 1, "--item", "ABC-12", *VARS, "--var", "rulez=AGENTS.md")
    refused(result, "--var rulez is not used by prompts/dev.md")


def test_brief_refuses_a_variable_it_fills_itself(roles):
    refused(roles("brief", "dev", "--level", 1, "--item", "ABC-12", *VARS, "--var", "item=XYZ-1"),
            "--var item is filled by brief itself")


def test_brief_refuses_a_variable_that_is_not_key_value(roles):
    refused(roles("brief", "dev", "--level", 1, "--item", "ABC-12", *VARS, "--var", "rules"), "is not KEY=VALUE")


def test_brief_substitutes_in_one_pass(roles):
    found = out(roles("brief", "dev", "--level", 1, "--item", "ABC-12", "--var", "request_source={rules}",
                      "--var", "rules=AGENTS.md", "--var", "workdir=/work/item"))
    assert "The request and its sources are at: {rules};" in found["prompt"]


def test_brief_turns_doubled_braces_into_one(roles, copy):
    path = copy()
    (copy.folder / "prompts" / "dev.md").write_text("Write {{\"done\": true}} for {item}. {request_source} {rules}",
                                                    encoding="utf-8")
    found = out(roles("brief", "dev", "--level", 1, "--item", "ABC-12", *VARS, "--map", path))
    assert found["prompt"].startswith('Write {"done": true} for ABC-12. docs/specs/item.md AGENTS.md')


def test_brief_appends_what_the_role_may_write_and_the_reply_shape(roles):
    dev = out(roles("brief", "dev", "--level", 1, "--item", "ABC-12", *DEV_VARS))["prompt"]
    assert dev.endswith("\n\nYou may write: code, tests, docs in the repository. Nothing else.\n\n"
                        + load_roles_module().SCOPE_TEXT + "\n\nReply with one JSON object with exactly these "
                        "fields and nothing else: done, commits, checks_run, deviations, not_verified, scope_check.\n")


SCOPE_WORDS = ('"in_scope"', '"findings"', '"blocking|related|unrelated"', "path:line", "[]", "Fix none of them",
               "still reply with the whole JSON object", "scope_check.findings is not your reply's own findings field",
               "what and where at most 400 characters each")


def shipped_briefs():
    """Every (level, stage, role, text_only) of the shipped map, text-only roles included."""
    data = json.loads((MOD / "roles.json").read_text(encoding="utf-8"))
    found = []
    for level, entry in data["levels"].items():
        for stage in entry["stages"]:
            found += [(int(level), stage["stage"], rid, False) for rid in stage["roles"]]
            found += [(int(level), stage["stage"], rid, True) for rid in stage.get("text_only", [])]
    return found


@pytest.mark.parametrize("level, stage, role, text_only", shipped_briefs())
def test_every_shipped_brief_asks_for_scope_check(roles, level, stage, role, text_only):
    module = load_roles_module()
    data = json.loads((MOD / "roles.json").read_text(encoding="utf-8"))
    used, _ = module.placeholders((MOD / data["roles"][role]["prompt"]).read_text(encoding="utf-8"))
    given = [arg for name in used if name not in module.FILLED for arg in ("--var", f"{name}=x")]
    found = out(roles("brief", role, "--level", level, "--item", "ABC-12", "--stage", stage, *given,
                      *(["--text-only"] if text_only else [])))
    assert found["returns"][-1] == "scope_check"
    assert "scope_check" in found["prompt"].rstrip("\n").splitlines()[-1]
    for words in SCOPE_WORDS:
        assert words in found["prompt"], words


def test_scope_check_text_needs_nothing_from_the_prompt_file(roles, copy):
    path = copy()
    (copy.folder / "prompts" / "dev.md").write_text("Work on {item}. {request_source} {rules}", encoding="utf-8")
    found = out(roles("brief", "dev", "--level", 1, "--item", "ABC-12", *VARS, "--map", path))
    assert "scope_check" not in found["prompt"].split("\n\n")[0]
    for words in SCOPE_WORDS:
        assert words in found["prompt"], words


def test_a_map_that_lists_scope_check_gets_it_once(roles, copy):
    path = copy(lambda d: d["roles"]["qa"]["returns"].append("scope_check"))
    found = out(roles("brief", "qa", "--level", 3, "--item", "ABC-12", *VARS, "--var", "diff=a..b", "--map", path))
    assert found["returns"] == ["criteria_met", "criteria_failed", "verdict", "not_checked", "scope_check"]
    assert found["prompt"].rstrip("\n").splitlines()[-1].count("scope_check") == 1
    assert '"in_scope"' in found["prompt"]


def test_brief_marks_a_role_with_no_writes_read_only(roles):
    prompt = out(roles("brief", "scope", "--level", 2, "--item", "ABC-12", *VARS))["prompt"]
    assert "\n\nRead only: change nothing.\n\n" in prompt


def test_brief_reads_the_prompt_file_at_every_call(roles, copy):
    path = copy()
    first = out(roles("brief", "dev", "--level", 1, "--item", "ABC-12", *DEV_VARS, "--map", path))["prompt"]
    (copy.folder / "prompts" / "dev.md").write_text("New text for {item}. {request_source} {rules}", encoding="utf-8")
    second = out(roles("brief", "dev", "--level", 1, "--item", "ABC-12", *VARS, "--map", path))["prompt"]
    assert first != second and second.startswith("New text for ABC-12.")


def two_build_stages(data):
    data["levels"]["2"]["stages"].append({"stage": "fix", "roles": ["dev"]})


def test_brief_needs_stage_for_a_role_in_two_stages(roles, copy):
    path = copy(two_build_stages)
    refused(roles("brief", "dev", "--level", 2, "--item", "ABC-12", *DEV_VARS, "--map", path),
            "dev runs in more than one stage of level 2 (build, fix); pass --stage")
    assert out(roles("brief", "dev", "--level", 2, "--item", "ABC-12", "--stage", "fix", *DEV_VARS, "--map", path)
               )["stage"] == "fix"


def test_brief_refuses_a_role_the_level_does_not_name_and_lists_its_roles(roles):
    refused(roles("brief", "qa", "--level", 1, "--item", "ABC-12", *VARS),
            "level 1 has no role qa; its roles: dev, reviewer")


def test_brief_refuses_a_stage_the_level_does_not_have(roles):
    refused(roles("brief", "dev", "--level", 1, "--item", "ABC-12", "--stage", "ship", *VARS),
            "level 1 has no stage ship")


def test_brief_refuses_a_stage_that_does_not_name_the_role(roles):
    refused(roles("brief", "dev", "--level", 1, "--item", "ABC-12", "--stage", "review", *VARS),
            "stage review of level 1 does not name dev")


def test_brief_text_only_refuses_a_role_left_out_for_text_only_items(roles):
    refused(roles("brief", "qa", "--level", 3, "--item", "ABC-12", "--text-only", *VARS, "--var", "diff=main..x"),
            "stage review of level 3 leaves qa out for text-only items")


@pytest.mark.parametrize("item", ["-x", "ABC 12", "ABC-12\n", ""])
def test_brief_refuses_an_item_that_is_not_an_id(roles, item):
    refused(roles("brief", "dev", "--level", 1, f"--item={item}", *VARS), "is not an item id")


def test_brief_refuses_a_level_outside_1_to_5(roles):
    refused(roles("brief", "dev", "--level", 7, "--item", "ABC-12", *VARS), "no level 7")


def test_brief_takes_the_model_from_dispatch_for_the_level_class(roles, settings):
    settings({"dispatch": {"critical": {"model": "model-d", "effort": "max"}}})
    found = out(roles("brief", "dev", "--level", 5, "--item", "ABC-12", *DEV_VARS))
    assert (found["model"], found["effort"], found["source"]) == ("model-d", "max",
                                                                  {"model": "dispatch", "effort": "dispatch"})


def test_brief_reads_a_user_map_from_the_settings_with_prompts_beside_it(roles, settings, tmp_path):
    folder = tmp_path / "mine"
    (folder / "briefs").mkdir(parents=True)
    (folder / "briefs" / "maker.md").write_text("Make {item} from {request_source} under {rules}.", encoding="utf-8")
    (folder / "briefs" / "checker.md").write_text("Check {item}.", encoding="utf-8")
    one = {"stages": [{"stage": "build", "roles": ["maker"]}, {"stage": "review", "roles": ["checker"]}],
           "gates": [], "review_rounds": 0, "after_last_round": "stop"}
    (folder / "team.json").write_text(json.dumps({
        "version": 1, "classes": {"trivial": 1, "standard": 2, "critical": 3},
        "roles": {"maker": {"display": "Maker", "model": "model-e", "effort": "low", "prompt": "briefs/maker.md",
                            "returns": ["done"], "writes": ["code"]},
                  "checker": {"display": "Checker", "model": None, "effort": None, "prompt": "briefs/checker.md",
                              "returns": ["verdict"], "writes": []}},
        "levels": {str(n): one for n in range(1, 6)}}), encoding="utf-8")
    settings({"mods": {"roles": {"settings": {"map": str(folder / "team.json")}}}})
    assert roles("check").stdout.strip() == f"ok: 2 roles, levels 1-5, map {folder / 'team.json'}"
    found = out(roles("brief", "maker", "--level", 2, "--item", "ABC-12", *VARS))
    assert found["prompt"].startswith("Make ABC-12 from docs/specs/item.md under AGENTS.md.")
    assert found["source"] == {"model": "map", "effort": "map"}


def test_brief_refuses_a_prompt_path_that_leaves_the_map_folder(roles, copy):
    (copy.folder.parent / "outside.md").write_text("Do {item}. {request_source} {rules}", encoding="utf-8")
    path = copy(set_in("roles", "dev", "prompt", value="../outside.md"))
    refused(roles("brief", "dev", "--level", 1, "--item", "ABC-12", *VARS, "--map", path),
            "roles.dev.prompt: prompt ../outside.md leaves the map's folder")


def test_the_settings_refuse_a_relative_map_path(settings):
    path = settings({"mods": {"roles": {"settings": {"map": "team.json"}}}})
    result = subprocess.run([sys.executable, str(CONFIG), "--file", str(path), "check"], capture_output=True,
                            encoding="utf-8", timeout=20)
    assert result.returncode == 1 and "/mods/roles/settings/map" in result.stderr


# the shipped prompts

@pytest.mark.parametrize("path", PROMPTS, ids=lambda p: p.name)
def test_shipped_prompt_fits_in_25_lines(path):
    assert len(path.read_text(encoding="utf-8").splitlines()) <= 25


@pytest.mark.parametrize("path", PROMPTS, ids=lambda p: p.name)
def test_shipped_prompt_takes_where_the_request_is_and_the_rules(path):
    text = path.read_text(encoding="utf-8")
    assert "{request_source}" in text and "{rules}" in text


@pytest.mark.parametrize("path", PROMPTS, ids=lambda p: p.name)
def test_shipped_prompt_never_hands_control_to_the_user(path):
    text = path.read_text(encoding="utf-8").lower()
    assert not [phrase for phrase in ("ask the user", "wait for", "/jsmd") if phrase in text]


@pytest.mark.parametrize("path", PROMPTS, ids=lambda p: p.name)
def test_shipped_prompt_asks_for_cited_lines_and_what_was_not_checked(path):
    text = path.read_text(encoding="utf-8")
    assert "`path:line`" in text and ("not check" in text or "not_checked" in text)


def test_every_role_of_the_shipped_map_has_its_prompt_and_every_prompt_a_role():
    data = json.loads((MOD / "roles.json").read_text(encoding="utf-8"))
    assert sorted(MOD / role["prompt"] for role in data["roles"].values()) == PROMPTS


def test_the_dev_prompt_needs_a_failing_test_and_forbids_writes_outside_the_repo():
    text = (MOD / "prompts" / "dev.md").read_text(encoding="utf-8")
    assert "a test that fails without it" in text
    assert all(word in text for word in ("Never push", "pull request", "tracker", "chat", "email"))


def test_help_names_every_prompt_variable_the_shipped_prompts_take():
    names = {name for path in PROMPTS for name in re.findall(r"\{([a-z_]+)\}", path.read_text(encoding="utf-8"))}
    help_text = run("--help").stdout
    section = help_text[help_text.index("Prompt variables:"):]
    assert "peers" in names
    assert [name for name in sorted(names) if f"{{{name}}}" not in section] == []


def test_help_exits_0_and_names_every_command():
    result = run("--help")
    assert result.returncode == 0
    assert all(f"  {command} " in result.stdout for command in ("check", "list", "brief"))


# rules added after the first review

def add_role(rid, display, prompt="prompts/qa.md"):
    def change(data):
        data["roles"][rid] = {"display": display, "model": None, "effort": None, "prompt": prompt,
                              "returns": ["verdict"], "writes": []}
    return change


def both(*changes):
    def change(data):
        for one in changes:
            one(data)
    return change


NEW_RULES = {
    "classes_equal": (set_in("classes", "standard", value=4), "classes: must increase, trivial < standard < critical"),
    "review_rounds_missing": (delete_in("levels", "1", "review_rounds"), "levels.1.review_rounds: missing"),
    "review_rounds_above_5": (set_in("levels", "4", "review_rounds", value=6),
                              "levels.4.review_rounds: must be an integer from 0 to 5, the range go_on.py takes"),
    "after_last_round_missing_without_rounds": (both(delete_in("levels", "1", "review_rounds"),
                                                     delete_in("levels", "1", "after_last_round")),
                                                "levels.1.after_last_round: missing"),
    "no_build_stage": (set_in("levels", "1", "stages", 0, "stage", value="make"),
                       "levels.1.stages: no stage named build"),
    "build_with_two_roles": (set_in("levels", "2", "stages", 1, "roles", value=["dev", "plan"]),
                             "levels.2.stages.build.roles: must name exactly one role, the worker"),
    "worker_reviews_its_own_work": (set_in("levels", "1", "stages", 1, "roles", value=["reviewer", "dev"]),
                                    "levels.1.stages.review.roles: dev is the worker of the build stage"),
    "gate_who_a_role_outside_the_level": (set_in("levels", "1", "gates", value=[{"after": "build", "who": "watch"}]),
                                          "levels.1.gates.0.who: watch runs in no stage of level 1"),
    "text_only_empty": (set_in("levels", "3", "stages", 4, "text_only", value=[]),
                        "levels.3.stages.review.text_only: must be a non-empty list of role ids"),
    "text_only_twice": (set_in("levels", "3", "stages", 4, "text_only", value=["reviewer", "reviewer"]),
                        "levels.3.stages.review.text_only: reviewer is listed twice"),
    "returns_not_a_field_name": (set_in("roles", "qa", "returns", value=["verdict", "Not Checked"]),
                                 "roles.qa.returns: entry 1 (Not Checked) is not a field name"),
    "returns_twice": (set_in("roles", "qa", "returns", value=["verdict", "verdict"]),
                      "roles.qa.returns: verdict is listed twice"),
    "writes_with_a_comma": (set_in("roles", "dev", "writes", value=["code, tests"]),
                            "roles.dev.writes: entry 0 (code, tests) must be one non-blank line with no comma"),
    "writes_on_two_lines": (set_in("roles", "dev", "writes", value=["code\ntests"]),
                            "roles.dev.writes: entry 0 (code\ntests) must be one non-blank line"),
    "writes_twice": (set_in("roles", "dev", "writes", value=["code", "code"]),
                     "roles.dev.writes: code is listed twice"),
    "stage_name_blank": (set_in("levels", "1", "stages", 1, "stage", value="  "),
                         "levels.1.stages.1: the stage has no name"),
    "display_blank": (set_in("roles", "dev", "display", value=" "), "roles.dev.display: must be a non-empty string"),
    "model_blank": (set_in("roles", "dev", "model", value=" "), "roles.dev.model: must be a non-empty string or null"),
    "effort_blank": (set_in("roles", "dev", "effort", value="\t"), "roles.dev.effort: must be a non-empty string"),
    "prompt_blank": (set_in("roles", "dev", "prompt", value=" "), "roles.dev.prompt: missing"),
    "roles_entry_blank": (set_in("levels", "1", "stages", 1, "roles", value=["reviewer", " "]),
                          "levels.1.stages.review.roles: entry 1 (' ') must be a role id"),
    "text_only_entry_blank": (set_in("levels", "3", "stages", 4, "text_only", value=[" "]),
                              "levels.3.stages.review.text_only: entry 0 (' ') must be a role id"),
    "returns_entry_blank": (set_in("roles", "qa", "returns", value=[" "]),
                            "roles.qa.returns: entry 0 (' ') is not a field name"),
    "writes_entry_blank": (set_in("roles", "dev", "writes", value=[" "]),
                           "roles.dev.writes: entry 0 (' ') must be one non-blank line"),
    "prompt_with_a_nul_byte": (set_in("roles", "dev", "prompt", value="prompts/dev\u0000.md"),
                               "roles.dev.prompt: prompt path holds a NUL byte"),
    "stage_roles_nested_list": (set_in("levels", "1", "stages", 0, "roles", value=[["dev"]]),
                                "levels.1.stages.build.roles: entry 0 (a list) must be a role id"),
    "text_only_an_object": (set_in("levels", "3", "stages", 4, "text_only", value={"reviewer": True}),
                            "levels.3.stages.review.text_only: must be a non-empty list of role ids"),
    "gate_after_an_object": (set_in("levels", "3", "gates", 0, "after", value={"stage": "plan"}),
                             "levels.3.gates.0.after: the level has no stage an object"),
}


@pytest.mark.parametrize("name", NEW_RULES)
def test_check_enforces_the_rules_added_after_review(roles, copy, name):
    change, error = NEW_RULES[name]
    refused(roles("check", "--map", copy(change)), f"roles: {error}")


MISSING = {
    "role_id_user": (lambda d: d["roles"].update({"user": d["roles"]["dev"]}),
                     "roles.user: 'user' names the user in gates"),
    "unknown_key_in_role": (set_in("roles", "dev", "colour", value="red"), "roles.dev: unknown key colour"),
    "unknown_key_in_level": (set_in("levels", "1", "rounds", value=1), "levels.1: unknown key rounds"),
    "unknown_key_in_stage": (set_in("levels", "1", "stages", 0, "lens", value="x"),
                             "levels.1.stages.build: unknown key lens"),
    "unknown_key_in_gate": (set_in("levels", "3", "gates", 0, "when", value="x"), "levels.3.gates.0: unknown key when"),
    "display_missing": (delete_in("roles", "dev", "display"), "roles.dev.display: must be a non-empty string"),
    "model_missing": (delete_in("roles", "dev", "model"), "roles.dev.model: missing"),
    "effort_missing": (delete_in("roles", "dev", "effort"), "roles.dev.effort: missing"),
    "writes_missing": (delete_in("roles", "dev", "writes"), "roles.dev.writes: must be a list"),
    "gates_missing": (delete_in("levels", "1", "gates"), "levels.1.gates: must be a list"),
    "role_twice_in_a_stage": (set_in("levels", "3", "stages", 4, "roles", value=["reviewer", "qa", "qa"]),
                              "levels.3.stages.review.roles: qa is listed twice"),
    "returns_entry_empty": (set_in("roles", "qa", "returns", value=["verdict", ""]),
                            "roles.qa.returns: entry 1 ('') is not a field name"),
    "writes_entry_empty": (set_in("roles", "dev", "writes", value=[""]), "roles.dev.writes: entry 0 ('')"),
    "roles_entry_empty": (set_in("levels", "1", "stages", 1, "roles", value=[""]),
                          "levels.1.stages.review.roles: entry 0 ('') must be a role id"),
    "text_only_entry_empty": (set_in("levels", "3", "stages", 4, "text_only", value=[""]),
                              "levels.3.stages.review.text_only: entry 0 ('') must be a role id"),
}


@pytest.mark.parametrize("name", MISSING)
def test_check_finds_each_error_the_reviews_left_untested(roles, copy, name):
    change, error = MISSING[name]
    refused(roles("check", "--map", copy(change)), f"roles: {error}")


def test_check_refuses_a_missing_map_file(roles, tmp_path):
    refused(roles("check", "--map", tmp_path / "absent.json"), f"roles: {tmp_path / 'absent.json'}: no such file")


def test_check_refuses_an_empty_map_option(roles):
    refused(roles("check", "--map", ""), "roles: --map is empty")


def test_check_refuses_a_map_that_is_a_directory(roles, tmp_path):
    refused(roles("check", "--map", tmp_path), f"roles: {tmp_path}: not a regular file")


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="needs a named pipe")
def test_check_refuses_a_map_that_is_a_pipe_without_opening_it(roles, tmp_path):
    os.mkfifo(tmp_path / "roles.json")
    refused(roles("check", "--map", tmp_path / "roles.json"), "not a regular file")


def test_check_refuses_a_map_nested_too_deep(roles, tmp_path):
    path = tmp_path / "roles.json"
    path.write_text("[" * 100000 + "]" * 100000, encoding="utf-8")
    refused(roles("check", "--map", path), f"roles: {path}: nested too deep")


def test_check_refuses_a_prompt_that_is_a_directory(roles, copy):
    path = copy()
    (copy.folder / "prompts" / "close.md").unlink()
    (copy.folder / "prompts" / "close.md").mkdir()
    refused(roles("check", "--map", path), "roles: roles.close.prompt: prompt file prompts/close.md is not a regular")


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="needs a named pipe")
def test_check_refuses_a_prompt_that_is_a_pipe_without_opening_it(roles, copy):
    path = copy()
    (copy.folder / "prompts" / "close.md").unlink()
    os.mkfifo(copy.folder / "prompts" / "close.md")
    refused(roles("check", "--map", path), "roles: roles.close.prompt: prompt file prompts/close.md is not a regular")


def test_check_refuses_classes_given_as_a_list(roles, copy):
    refused(roles("check", "--map", copy(set_in("classes", value=[1, 3, 4]))), "roles: classes: must be an object")


def test_brief_refuses_a_variable_given_twice(roles):
    refused(roles("brief", "dev", "--level", 1, "--item", "ABC-12", *VARS, "--var", "rules=CONTRIBUTING.md"),
            "--var rules is given twice")


def test_brief_counts_a_blank_variable_as_missing(roles):
    refused(roles("brief", "dev", "--level", 1, "--item", "ABC-12", "--var", "request_source=  ",
                  "--var", "rules=AGENTS.md"), "needs --var for: request_source")


def review_brief(roles, level, *extra, role="reviewer"):
    return out(roles("brief", role, "--level", level, "--item", "ABC-12", "--stage", "review", *VARS,
                     "--var", "diff=main..topic", *extra))["prompt"]


def test_brief_peers_is_none_for_a_reviewer_alone(roles, copy):
    path = copy(set_in("levels", "1", "stages", 1, "roles", value=["reviewer"]))
    assert "Other reviewers at this stage: none." in review_brief(roles, 1, "--map", path)


def test_brief_peers_names_the_other_roles_of_the_stage(roles):
    assert "Other reviewers at this stage: Context reviewer, QA." in review_brief(roles, 3)


def test_brief_peers_follows_the_text_only_set(roles):
    assert "Other reviewers at this stage: Context reviewer." in review_brief(roles, 3, "--text-only")


def test_brief_peers_names_a_shared_display_once(roles, copy):
    path = copy(both(add_role("qa_two", "QA"),
                     set_in("levels", "3", "stages", 4, "roles", value=["reviewer", "qa", "qa_two"]),
                     set_in("levels", "3", "stages", 4, "text_only", value=["reviewer"])))
    assert "Other reviewers at this stage: QA." in review_brief(roles, 3, "--map", path)


def test_brief_refuses_a_var_for_peers(roles):
    refused(roles("brief", "reviewer", "--level", 1, "--item", "ABC-12", *VARS, "--var", "diff=a..b",
                  "--var", "peers=QA"), "--var peers is filled by brief itself")


# the reviewer with the item's context

CONTEXT_PATHS = ["stages/2-plan-plan.json", "stages/decisions.md", "stages/notes.md"]


def test_every_level_reviews_with_a_fresh_reviewer_and_one_with_the_items_context():
    data = json.loads((MOD / "roles.json").read_text(encoding="utf-8"))
    for name, level in data["levels"].items():
        review = next(stage for stage in level["stages"] if stage["stage"] == "review")
        for members in (review["roles"], review.get("text_only", review["roles"])):
            assert {"reviewer", "context_reviewer"} <= set(members), name
        build = next(stage for stage in level["stages"] if stage["stage"] == "build")
        assert "context_reviewer" not in build["roles"] and "reviewer" not in build["roles"], name


@pytest.mark.parametrize("level", [3, 4, 5])
def test_list_runs_the_context_reviewer_beside_the_fresh_one(roles, level):
    review = next(s for s in out(roles("list", "--level", level))["stages"] if s["stage"] == "review")
    assert [r["role"] for r in review["roles"]][:2] == ["reviewer", "context_reviewer"]
    assert review["roles"][1]["display"] == "Context reviewer"


def test_check_refuses_the_context_reviewer_as_the_worker_of_the_build_stage(roles, copy):
    path = copy(set_in("levels", "3", "stages", 3, "roles", value=["context_reviewer"]))
    refused(roles("check", "--map", path), "context_reviewer is the worker of the build stage and would review "
                                           "its own work")


def test_only_the_context_reviewers_brief_names_the_plan_decisions_and_notes(roles):
    request = "stages/request.md,stages/1-scope-scope.json"
    common = ["--level", 3, "--item", "ABC-12", "--stage", "review", "--var", f"request_source={request}",
              "--var", "rules=AGENTS.md", "--var", "diff=main..topic"]
    fresh = out(roles("brief", "reviewer", *common))["prompt"]
    context = out(roles("brief", "context_reviewer", *common, "--var", f"context={','.join(CONTEXT_PATHS)}"))
    assert (context["display"], context["description"]) == ("Context reviewer", "context_reviewer: ABC-12")
    for path in CONTEXT_PATHS:
        assert path in context["prompt"], path
    assert [word for word in ("decisions.md", "notes.md", "-plan-plan.json") if word in fresh] == []
    assert request in fresh and request in context["prompt"]


def test_the_fresh_reviewer_takes_no_context(roles):
    refused(roles("brief", "reviewer", "--level", 3, "--item", "ABC-12", "--stage", "review", *VARS,
                  "--var", "diff=main..topic", "--var", "context=stages/notes.md"),
            "--var context is not used by prompts/reviewer.md")


def test_both_reviewers_check_the_criteria_when_qa_is_not_their_peer():
    for name in ("reviewer.md", "context_reviewer.md"):
        prompt = " ".join((MOD / "prompts" / name).read_text(encoding="utf-8").split())
        assert "When QA is not among them, nobody else checks the ask: also check the request's acceptance " \
               "criteria" in prompt, name


def test_list_prints_review_rounds_and_after_last_round_for_every_level(roles):
    for level in out(roles("list"))["levels"]:
        assert isinstance(level["review_rounds"], int) and level["after_last_round"] in ("ask-user", "stop")


def test_shipped_map_gates_ship_wherever_a_level_watches():
    data = json.loads((MOD / "roles.json").read_text(encoding="utf-8"))
    watched = [name for name, level in data["levels"].items() if any(s["stage"] == "watch" for s in level["stages"])]
    assert watched
    for name in watched:
        assert {"after": "ship", "who": "user"} in data["levels"][name]["gates"], name


# an item's pipeline state

@pytest.fixture
def team(tmp_path, settings):
    """roles.py with state_dir under tmp_path, and XDG_STATE_HOME there too, so no call reaches the real home."""
    state = tmp_path / "state"
    path = settings({"mods": {"roles": {"settings": {"state_dir": str(state)}}}})

    def call(*args, env=None, replies=True):
        if replies:
            save_review_replies(call, [str(arg) for arg in args], env)
        return script(*args, env={**call.env, **(env or {})})
    call.state = state
    call.env = {**os.environ, "JSMD_CONFIG": str(path), "XDG_STATE_HOME": str(tmp_path / "xdg"),
                "HOME": str(tmp_path / "home")}
    return call


ITEM_OPTIONS = ("--map", "--dir", "--profile")


def save_review_replies(team, args, env):
    """Before a `done <item> review` that is not a failure class, save through reply a reply from every role the
    stage runs, as team does: verdict fail with --fail, else pass. done review refuses without them. Nothing is
    saved when next does not run review, so a done refused for another reason is refused as it was."""
    if args[:1] != ["done"] or len(args) < 3 or args[2] != "review" or "--kind" in args:
        return
    options = [part for index, arg in enumerate(args) if arg in ITEM_OPTIONS for part in args[index:index + 2]]
    options += [arg for arg in args if isinstance(arg, str) and arg.split("=", 1)[0] in ITEM_OPTIONS and "=" in arg]
    run_env = {**team.env, **(env or {})}
    step = script("next", args[1], *options, env=run_env)
    if step.returncode != 0:
        return
    step = json.loads(step.stdout)
    if step["action"] != "run" or step["stage"] != "review":
        return
    verdict = "fail" if "--fail" in args else "pass"
    for row in step["roles"]:
        data = json.dumps({"findings": [], "verdict": verdict, "not_checked": [],
                           "scope_check": {"in_scope": True, "findings": []}})
        saved = script("reply", args[1], "review", row["role"], "--n", step["n"], *options, input=data, env=run_env)
        assert saved.returncode == 0, f"reply {row['role']} refused: {saved.stderr}"


def state_of(team, item="ABC-12"):
    return json.loads(Path(out(team("next", item))["file"]).read_text(encoding="utf-8"))


def walk(team, item, *steps):
    """Run each (command, *args) for the item and return the last answer."""
    found = None
    for command, *rest in steps:
        found = out(team(command, item, *rest))
    return found


def test_start_at_level_1_and_level_4_begins_where_the_map_says(team):
    one, four = out(team("start", "ABC-1", "--level", 1)), out(team("start", "ABC-4", "--level", 4))
    assert (one["action"], one["stage"], [r["role"] for r in one["roles"]]) == ("run", "build", ["dev"])
    assert (four["action"], four["stage"], [r["role"] for r in four["roles"]]) == ("run", "situate", ["situate"])
    assert out(team("next", "ABC-4")) == four


def test_start_twice_is_refused(team):
    out(team("start", "ABC-12", "--level", 3))
    refused(team("start", "ABC-12", "--level", 1), "already has a pipeline")


def test_next_without_a_pipeline_is_refused(team):
    refused(team("next", "ABC-12"), "ABC-12 has no pipeline; run start first")


def test_done_moves_to_the_next_stage_of_the_map(team):
    out(team("start", "ABC-12", "--level", 3))
    found = out(team("done", "ABC-12", "scope", "--note", "criteria agreed"))
    assert (found["action"], found["stage"], found["round"]) == ("run", "plan", 1)
    assert state_of(team)["done"][0]["note"] == "criteria agreed"


def test_the_gate_after_plan_waits_for_the_user_before_build(team):
    out(team("start", "ABC-12", "--level", 3))
    found = walk(team, "ABC-12", ("done", "scope"), ("done", "plan"), ("done", "plan-review"))
    assert {k: found[k] for k in ("action", "after", "who")} == {"action": "gate", "after": "plan-review",
                                                                 "who": "user"}
    refused(team("done", "ABC-12", "build"),
            "next for ABC-12 is the gate after plan-review, passed by user, not done build")
    found = out(team("gate", "ABC-12", "plan-review", "--by", "user"))
    assert (found["action"], found["stage"], found["round"]) == ("run", "build", 1)


def test_gate_refuses_a_wrong_who(team):
    walk(team, "ABC-12", ("start", "--level", 3), ("done", "scope"), ("done", "plan"), ("done", "plan-review"))
    refused(team("gate", "ABC-12", "plan-review", "--by", "qa"),
            "the gate after plan-review, passed by user, not the gate after plan-review by qa")


def test_gate_refuses_a_gate_that_is_not_waiting(team):
    out(team("start", "ABC-12", "--level", 3))
    refused(team("gate", "ABC-12", "plan", "--by", "user"), "next for ABC-12 is to run stage scope")


def test_done_refuses_a_stage_out_of_order(team):
    out(team("start", "ABC-12", "--level", 3))
    refused(team("done", "ABC-12", "build"), "next for ABC-12 is to run stage scope, not done build")


def test_a_refused_done_leaves_the_state_file_as_it_was(team):
    path = Path(out(team("start", "ABC-12", "--level", 3))["file"])
    before = path.read_bytes()
    team("done", "ABC-12", "review")
    assert path.read_bytes() == before


def test_the_walk_of_level_3_ends_finished(team):
    found = walk(team, "ABC-12", ("start", "--level", 3), ("done", "scope"), ("done", "plan"), ("done", "plan-review"),
                 ("gate", "plan-review", "--by", "user"), ("done", "build"), ("done", "review"), ("done", "ship"),
                 ("gate", "ship", "--by", "user"))
    assert (found["action"], found["item"], found["level"]) == ("finished", "ABC-12", 3)


def test_finished_waits_for_a_gate_after_the_last_stage(team, copy):
    path = copy(set_in("levels", "1", "gates", value=[{"after": "review", "who": "user"}]))
    found = walk(team, "ABC-12", ("start", "--level", 1, "--map", path), ("done", "build", "--map", path),
                 ("done", "review", "--map", path))
    assert (found["action"], found["after"]) == ("gate", "review")
    assert out(team("gate", "ABC-12", "review", "--by", "user", "--map", path))["action"] == "finished"


def test_done_after_finished_is_refused(team):
    walk(team, "ABC-12", ("start", "--level", 1), ("done", "build"), ("done", "review"))
    refused(team("done", "ABC-12", "review"), "ABC-12 is finished, not done review")


def test_a_failed_review_sends_build_back_in_round_2(team):
    walk(team, "ABC-12", ("start", "--level", 1), ("done", "build"))
    found = out(team("done", "ABC-12", "review", "--fail", "--note", "no test for the parser"))
    assert (found["action"], found["stage"], found["round"]) == ("run", "build", 2)
    state = state_of(team)
    assert state["rounds"] == 1 and [d["stage"] for d in state["done"]] == []
    assert state["log"][-1]["what"] == "review failed, round 1: no test for the parser"


def test_past_review_rounds_the_answer_is_rounds_exhausted(team):
    walk(team, "ABC-12", ("start", "--level", 1), ("done", "build"), ("done", "review", "--fail"), ("done", "build"))
    found = out(team("done", "ABC-12", "review", "--fail"))
    assert {k: found[k] for k in ("action", "rounds", "review_rounds", "after_last_round")} == {
        "action": "rounds-exhausted", "rounds": 2, "review_rounds": 1, "after_last_round": "ask-user"}
    refused(team("done", "ABC-12", "build"), "past its last review round")


def test_relevel_more_rounds_gives_one_more_round(team):
    walk(team, "ABC-12", ("start", "--level", 1), ("done", "build"), ("done", "review", "--fail"), ("done", "build"),
         ("done", "review", "--fail"))
    found = out(team("relevel", "ABC-12", "--more-rounds", 1))
    assert (found["action"], found["stage"], found["round"], found["extra_rounds"]) == ("run", "build", 3, 1)
    assert state_of(team)["log"][-1]["what"] == "1 more review rounds: extra_rounds 0 to 1"


def test_more_rounds_never_takes_rounds_below_0(team):
    out(team("start", "ABC-12", "--level", 1))
    out(team("relevel", "ABC-12", "--more-rounds", 5))
    assert (state_of(team)["rounds"], state_of(team)["extra_rounds"]) == (0, 5)


def test_more_rounds_count_from_where_the_item_stands_after_a_level_was_lowered(team):
    walk(team, "ABC-12", ("start", "--level", 5), ("done", "situate"), ("done", "scope"),
         ("done", "refine"), ("gate", "refine", "--by", "user", "--who", "refine"),
         ("gate", "refine", "--by", "user", "--who", "user"))
    competed_plan(team, "ABC-12")
    walk(team, "ABC-12", ("done", "plan"), ("done", "plan-review"), ("gate", "plan-review", "--by", "user"))
    for _ in range(3):
        walk(team, "ABC-12", ("done", "build"), ("done", "review", "--fail"))
    assert out(team("relevel", "ABC-12", "--level", 1))["action"] == "rounds-exhausted"
    found = out(team("relevel", "ABC-12", "--more-rounds", 1))
    assert (found["action"], found["stage"], found["round"]) == ("run", "build", 4), "the yes gives a real round"
    walk(team, "ABC-12", ("done", "build"), ("done", "review", "--fail"))
    assert out(team("next", "ABC-12"))["action"] == "rounds-exhausted", "and only that one"


def test_a_passed_gate_stays_in_the_log_when_its_stage_is_reopened(team):
    walk(team, "ABC-12", ("start", "--level", 3), ("done", "scope"), ("done", "plan"), ("done", "plan-review"),
         ("gate", "plan-review", "--by", "user"),
         ("reopen", "plan", "--note", "a smaller plan"))
    assert state_of(team)["gates"] == []
    lines = [entry["what"] for entry in state_of(team)["log"]]
    assert "gate after plan-review passed by user" in lines and lines[-1] == "reopened plan: a smaller plan"


def test_fail_on_a_stage_other_than_review_is_refused(team):
    out(team("start", "ABC-12", "--level", 1))
    refused(team("done", "ABC-12", "build", "--fail"),
            "--fail is only for the stage named review or a stage named <stage>-review, not build")


def test_a_text_only_item_is_reviewed_by_the_text_only_roles(team):
    found = walk(team, "ABC-12", ("start", "--level", 3, "--text-only"), ("done", "scope"), ("done", "plan"),
                 ("done", "plan-review"), ("gate", "plan-review", "--by", "user"), ("done", "build"))
    assert found["stage"] == "review" and found["text_only"] is True
    assert [r["role"] for r in found["roles"]] == ["reviewer", "context_reviewer"]


# done review needs a saved reply from every reviewer

def review_reply(verdict="pass", **extra):
    found = {"findings": [], "not_checked": [], "scope_check": {"in_scope": True, "findings": []}, **extra}
    return found if verdict is None else {**found, "verdict": verdict}


def at_review(team, item="ABC-12"):
    """Walk level 3 to its review stage and return next's answer there."""
    return walk(team, item, ("start", "--level", 3), ("done", "scope"), ("done", "plan"), ("done", "plan-review"),
                ("gate", "plan-review", "--by", "user"), ("done", "build"))


def save_reply(step, role, data):
    """Write a reply straight to the item's stages folder, past reply's own checks, as a saved one would be."""
    path = Path(step["file"]).parent / "stages" / f"{step['n']}-review-{role}.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def test_done_review_needs_a_saved_reply_from_every_reviewer(team):
    step = at_review(team)
    for role in ("reviewer", "qa"):
        save_reply(step, role, review_reply())
    refused(team("done", "ABC-12", "review", replies=False),
            "roles: done review needs a saved reply from: context_reviewer; pipe each through reply first")
    refused(team("done", "ABC-12", "review", "--fail", replies=False), "a saved reply from: context_reviewer")
    assert state_of(team)["seq"] == step["n"] - 1


@pytest.mark.parametrize("held, shown", [({"verdict": "fail"}, "fail"), ({"verdict": None}, "no verdict"),
                                         ({"verdict": "PASS"}, "PASS")])
def test_done_review_without_fail_needs_a_pass_from_every_reviewer(team, held, shown):
    step = at_review(team)
    save_reply(step, "reviewer", review_reply())
    save_reply(step, "context_reviewer", review_reply(**held) if held["verdict"] else review_reply(None))
    save_reply(step, "qa", review_reply())
    refused(team("done", "ABC-12", "review", replies=False),
            f"roles: done review without --fail needs verdict pass from every reviewer; context_reviewer: {shown}")


def test_done_review_passes_when_every_reviewer_passes(team):
    step = at_review(team)
    for role in ("reviewer", "context_reviewer", "qa"):
        save_reply(step, role, review_reply())
    assert out(team("done", "ABC-12", "review", replies=False))["stage"] == "ship"


@pytest.mark.parametrize("failing", ["reviewer", "context_reviewer", "qa"])
def test_done_review_fail_takes_a_fail_from_any_reviewer(team, failing):
    step = at_review(team)
    for role in ("reviewer", "context_reviewer", "qa"):
        save_reply(step, role, review_reply("fail" if role == failing else "pass"))
    refused(team("done", "ABC-12", "review", replies=False), f"needs verdict pass from every reviewer; {failing}: fail")
    found = out(team("done", "ABC-12", "review", "--fail", replies=False))
    assert (found["stage"], found["round"]) == ("build", 2)


def test_done_review_refuses_a_saved_reply_that_is_not_one_json_object(team):
    step = at_review(team)
    for role in ("reviewer", "context_reviewer", "qa"):
        save_reply(step, role, review_reply())
    path = Path(step["file"]).parent / "stages" / f"{step['n']}-review-qa.json"
    path.write_text("[1]", encoding="utf-8")
    refused(team("done", "ABC-12", "review", replies=False), f"roles: {path} is not one JSON object")


def test_done_review_counts_only_the_replies_of_this_round(team):
    step = at_review(team)
    for role in ("reviewer", "context_reviewer", "qa"):
        save_reply(step, role, review_reply("fail"))
    assert out(team("done", "ABC-12", "review", "--fail", replies=False))["stage"] == "build"
    out(team("done", "ABC-12", "build"))
    refused(team("done", "ABC-12", "review", replies=False), "a saved reply from: reviewer, context_reviewer, qa")


def test_relevel_code_brings_the_other_reviewers_back(team):
    walk(team, "ABC-12", ("start", "--level", 3, "--text-only"), ("done", "scope"), ("done", "plan"),
         ("done", "plan-review"), ("gate", "plan-review", "--by", "user"), ("done", "build"))
    found = out(team("relevel", "ABC-12", "--code"))
    assert [r["role"] for r in found["roles"]] == ["reviewer", "context_reviewer", "qa"] and found["text_only"] is False
    assert state_of(team)["log"][-1]["what"] == "now changes code"


def test_next_follows_a_stage_added_to_the_map_between_calls(team, copy):
    path = copy()
    walk(team, "ABC-12", ("start", "--level", 1, "--map", path), ("done", "build", "--map", path),
         ("done", "review", "--map", path))
    assert out(team("next", "ABC-12", "--map", path))["action"] == "finished"
    copy(lambda d: d["levels"]["1"]["stages"].append({"stage": "ship", "roles": ["ship"]}))
    assert out(team("next", "ABC-12", "--map", path))["stage"] == "ship"


def test_next_lists_a_done_stage_the_map_dropped_as_ignored(team, copy):
    path = copy()
    walk(team, "ABC-12", ("start", "--level", 2, "--map", path), ("done", "scope", "--map", path))
    copy(lambda d: d["levels"]["2"]["stages"].pop(0))
    found = out(team("next", "ABC-12", "--map", path))
    assert (found["stage"], found["ignored"]) == ("build", ["scope"])


def test_next_asks_a_gate_added_after_a_done_stage(team, copy):
    path = copy()
    walk(team, "ABC-12", ("start", "--level", 3, "--map", path), ("done", "scope", "--map", path))
    copy(lambda d: d["levels"]["3"]["gates"].append({"after": "scope", "who": "user"}))
    found = out(team("next", "ABC-12", "--map", path))
    assert (found["action"], found["after"], found["who"]) == ("gate", "scope", "user")


def test_next_prints_a_model_changed_in_the_map_between_calls(team, copy):
    path = copy()
    assert out(team("start", "ABC-12", "--level", 1, "--map", path))["roles"][0]["model"] is None
    copy(set_in("roles", "dev", "model", value="model-f"))
    dev = out(team("next", "ABC-12", "--map", path))["roles"][0]
    assert (dev["model"], dev["source"]["model"]) == ("model-f", "map")


def test_relevel_from_3_to_4_keeps_what_is_done_and_runs_the_new_first_stage(team):
    walk(team, "ABC-12", ("start", "--level", 3), ("done", "scope"), ("done", "plan"), ("done", "plan-review"),
         ("gate", "plan-review", "--by", "user"))
    found = out(team("relevel", "ABC-12", "--level", 4))
    assert (found["level"], found["stage"]) == (4, "situate")
    found = out(team("done", "ABC-12", "situate"))
    assert found["stage"] == "refine", "refine is new at level 4"
    found = walk(team, "ABC-12", ("done", "refine"), ("gate", "refine", "--by", "user"))
    assert found["stage"] == "build"
    assert "level 3 to 4" in [line["what"] for line in state_of(team)["log"]]


def test_relevel_needs_an_option(team):
    out(team("start", "ABC-12", "--level", 1))
    refused(team("relevel", "ABC-12"), "relevel needs --level, --text-only or --code, or --more-rounds")


@pytest.mark.parametrize("args, error", [
    (("--more-rounds", 0), "--more-rounds must be from 1 to 5"),
    (("--more-rounds", 6), "--more-rounds must be from 1 to 5"),
    (("--level", 9), "no level 9"),
])
def test_relevel_refuses_values_out_of_range(team, args, error):
    out(team("start", "ABC-12", "--level", 1))
    refused(team("relevel", "ABC-12", *args), error)


@pytest.mark.parametrize("note", ["two\nlines", "x" * 301, "  "])
def test_done_refuses_a_note_that_is_not_one_short_line(team, note):
    out(team("start", "ABC-12", "--level", 1))
    refused(team("done", "ABC-12", "build", "--note", note), "--note must be one non-blank line of at most 300")


def test_status_prints_the_state_and_what_comes_next(team):
    walk(team, "ABC-12", ("start", "--level", 1), ("done", "build"))
    found = out(team("status", "ABC-12"))
    assert (found["version"], found["item"], found["level"], found["rounds"]) == (1, "ABC-12", 1, 0)
    assert [d["stage"] for d in found["done"]] == ["build"] and found["next"]["stage"] == "review"


def test_ids_that_differ_only_in_slash_and_hash_get_their_own_folders(team):
    one, two = out(team("start", "A/1", "--level", 1)), out(team("start", "A#1", "--level", 1))
    assert Path(one["file"]).parent != Path(two["file"]).parent
    assert Path(one["file"]).parent.parent == team.state / "items"
    assert Path(one["file"]).parent.name.startswith("A-1-") and Path(two["file"]).parent.name.startswith("A-1-")


@pytest.mark.skipif(os.name != "posix", reason="POSIX modes")
def test_the_folder_under_state_dir_is_0700_and_the_file_0600(team):
    path = Path(out(team("start", "ABC-12", "--level", 1))["file"])
    assert path.stat().st_mode & 0o777 == 0o600
    assert path.parent.stat().st_mode & 0o777 == 0o700
    assert out(team("done", "ABC-12", "build"))["stage"] == "review"
    assert path.stat().st_mode & 0o777 == 0o600


def test_a_dir_that_does_not_exist_is_refused(team, tmp_path):
    refused(team("start", "ABC-12", "--level", 1, "--dir", tmp_path / "absent"), "is not an existing folder")
    assert not (tmp_path / "absent").exists()


@pytest.mark.skipif(os.name != "posix", reason="POSIX modes")
def test_a_dir_keeps_its_mode_and_holds_the_file(team, tmp_path):
    folder = tmp_path / "item"
    folder.mkdir()
    os.chmod(folder, 0o751)
    found = out(team("start", "ABC-12", "--level", 1, "--dir", folder))
    assert found["file"] == str(folder / "pipeline.json") and folder.stat().st_mode & 0o777 == 0o751
    assert not team.state.exists()


def test_without_state_dir_the_state_goes_under_xdg_state_home(tmp_path, settings):
    result = subprocess.run([sys.executable, str(SCRIPT), "start", "ABC-12", "--level", "1"], capture_output=True,
                            encoding="utf-8", env={**os.environ, "JSMD_CONFIG": str(settings.path),
                                                   "XDG_STATE_HOME": str(tmp_path / "xdg"),
                                                   "HOME": str(tmp_path / "home")}, timeout=20)
    assert Path(out(result)["file"]).is_relative_to(tmp_path / "xdg" / "jsmd" / "roles" / "items")


BAD_STATES = {
    "not_json": ('{"version": 1, "item": "ABC-12", "lev', "not JSON"),
    "wrong_version": (None, "version 2 is not 1"),
    "another_item": (None, "it is the state of ABC-13, not of ABC-12"),
    "level_9": (None, "level 9 is not one of 1 to 5"),
    "done_entry_a_list": (None, "done.0 must be an object with at, stage and optionally note"),
    "gate_fields_not_text": (None, "gates.0: every field must be a non-empty string"),
    "rounds_a_boolean": (None, "rounds true is not an integer of 0 or more"),
    "nested_too_deep": ("[" * 100000 + "]" * 100000, "nested too deep"),
}
VALID = {"version": 1, "item": "ABC-12", "level": 3, "text_only": False, "rounds": 0, "extra_rounds": 0, "seq": 2,
         "sent_back": {}, "alignment": None, "profile": None,
         "done": [{"stage": "scope", "at": "2026-01-02T03:04:05Z"}, {"stage": "plan", "at": "2026-01-02T03:04:05Z"}],
         "gates": [{"after": "plan", "by": "user", "at": "2026-01-02T03:04:05Z"}], "log": []}
CHANGES = {"wrong_version": {"version": 2}, "another_item": {"item": "ABC-13"}, "level_9": {"level": 9},
           "done_entry_a_list": {"done": [["scope"]]},
           "gate_fields_not_text": {"gates": [{"after": [], "by": "user", "at": 1}]},
           "rounds_a_boolean": {"rounds": True}}


@pytest.mark.parametrize("name", BAD_STATES)
@pytest.mark.parametrize("command", [("next",), ("done", "scope"), ("status",)])
def test_a_state_file_that_cannot_be_used_is_refused_and_left_as_it_was(team, tmp_path, name, command):
    text, error = BAD_STATES[name]
    path = tmp_path / "pipeline.json"
    path.write_text(text if text is not None else json.dumps({**VALID, **CHANGES[name]}), encoding="utf-8")
    before = path.read_bytes()
    refused(team(command[0], "ABC-12", *command[1:], "--dir", tmp_path), error)
    assert path.read_bytes() == before


def test_start_refuses_over_a_state_file_that_cannot_be_used(team, tmp_path):
    (tmp_path / "pipeline.json").write_text("{", encoding="utf-8")
    refused(team("start", "ABC-12", "--level", 1, "--dir", tmp_path), "not JSON")
    assert (tmp_path / "pipeline.json").read_text(encoding="utf-8") == "{"


@pytest.mark.skipif(importlib.util.find_spec("fcntl") is None, reason="the lock needs fcntl")
def test_eight_done_calls_on_one_item_at_once_record_it_once(team):
    out(team("start", "ABC-12", "--level", 3))
    calls = [subprocess.Popen([sys.executable, str(SCRIPT), "done", "ABC-12", "scope", "--n", "1"],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8", env=team.env)
             for _ in range(8)]
    results = [(call.wait(timeout=60), call.stderr.read()) for call in calls]
    assert sorted(code for code, _ in results) == [0] + [1] * 7, results
    assert all("another session already recorded" in err for code, err in results if code == 1), results
    state = state_of(team)
    assert [d["stage"] for d in state["done"]] == ["scope"] and state["seq"] == 1


def test_help_names_the_pipeline_commands():
    result = run("--help")
    assert result.returncode == 0
    assert all(f"  {command} ITEM" in result.stdout for command in ("start", "next", "done", "gate", "reopen",
                                                                     "relevel", "status"))


@pytest.mark.parametrize("value, ok", [("/var/tmp/roles", True), ("~/state/roles", True), ("state/roles", False)])
def test_the_settings_take_an_absolute_or_home_state_dir(settings, value, ok):
    path = settings({"mods": {"roles": {"settings": {"state_dir": value}}}})
    result = subprocess.run([sys.executable, str(CONFIG), "--file", str(path), "check"], capture_output=True,
                            encoding="utf-8", timeout=20)
    assert (result.returncode == 0) is ok, result.stderr


# the pipeline after review: status, n, vars, extra rounds, reopen, gates the user passes

def test_status_of_an_item_not_started_says_so_and_makes_nothing(team):
    found = out(team("status", "ABC-12"))
    assert (found["item"], found["started"]) == ("ABC-12", False) and set(found) == {"item", "started", "file"}
    assert Path(found["file"]).name == "pipeline.json" and Path(found["file"]).parent.parent == team.state / "items"
    assert not team.state.exists()


def test_status_of_a_started_item_has_started_file_and_next(team):
    start = out(team("start", "ABC-12", "--level", 1))
    found = out(team("status", "ABC-12"))
    assert found["started"] is True and found["file"] == start["file"] and found["next"]["stage"] == "build"


@pytest.mark.parametrize("command", [("next",), ("done", "build"), ("gate", "build", "--by", "user"),
                                     ("reopen", "build"), ("relevel", "--level", 2)])
def test_a_command_on_an_item_with_no_pipeline_is_refused_and_makes_nothing(team, tmp_path, command):
    folder = tmp_path / "item"
    folder.mkdir()
    refused(team(command[0], "ABC-12", *command[1:]), "ABC-12 has no pipeline; run start first")
    refused(team(command[0], "ABC-12", *command[1:], "--dir", folder), "ABC-12 has no pipeline; run start first")
    assert not team.state.exists() and list(folder.iterdir()) == []


def test_run_answers_carry_n_one_past_seq(team):
    assert out(team("start", "ABC-12", "--level", 3))["n"] == 1
    assert out(team("done", "ABC-12", "scope", "--n", 1))["n"] == 2
    assert state_of(team)["seq"] == 1


def test_done_with_a_stale_n_is_refused(team):
    walk(team, "ABC-12", ("start", "--level", 3), ("done", "scope", "--n", "1"))
    refused(team("done", "ABC-12", "plan", "--n", 1),
            "--n 1 is not 2: another session already recorded something for ABC-12; run next again")


def test_a_failed_review_also_raises_seq(team):
    walk(team, "ABC-12", ("start", "--level", 1), ("done", "build"))
    assert out(team("done", "ABC-12", "review", "--fail"))["n"] == 3


def test_run_rows_list_the_vars_each_prompt_needs(team):
    found = walk(team, "ABC-12", ("start", "--level", 1), ("done", "build"))
    assert [row["vars"] for row in found["roles"]] == [["diff", "request_source", "rules"],
                                                       ["diff", "request_source", "context", "rules"]]


def test_next_at_build_asks_for_workdir(team):
    assert out(team("start", "ABC-12", "--level", 1))["roles"][0]["vars"] == ["request_source", "rules", "workdir"]


def test_next_at_watch_asks_for_signals(team):
    found = walk(team, "ABC-12", ("start", "--level", 4), ("done", "situate"), ("done", "scope"),
                 ("done", "refine"), ("gate", "refine", "--by", "user"), ("done", "plan"),
                 ("done", "plan-review"), ("gate", "plan-review", "--by", "user"), ("done", "build"),
                 ("done", "review"), ("done", "ship"), ("gate", "ship", "--by", "user"))
    assert found["stage"] == "watch" and "signals" in found["roles"][0]["vars"]


def test_next_vars_follow_a_prompt_edited_between_calls(team, copy):
    path = copy()
    out(team("start", "ABC-12", "--level", 1, "--map", path))
    (copy.folder / "prompts" / "dev.md").write_text("Do {item} from {request_source} and {ticket}.", encoding="utf-8")
    assert out(team("next", "ABC-12", "--map", path))["roles"][0]["vars"] == ["request_source", "ticket"]


def test_brief_dev_needs_workdir(roles):
    refused(roles("brief", "dev", "--level", 1, "--item", "ABC-12", *VARS), "needs --var for: workdir")


def test_rounds_are_never_lowered_and_extra_rounds_extend_the_limit(team):
    walk(team, "ABC-12", ("start", "--level", 1), ("done", "build"), ("done", "review", "--fail"), ("done", "build"))
    found = out(team("done", "ABC-12", "review", "--fail"))
    assert (found["action"], found["rounds"], found["review_rounds"], found["extra_rounds"]) == (
        "rounds-exhausted", 2, 1, 0)
    found = out(team("relevel", "ABC-12", "--more-rounds", 2))
    assert (found["stage"], found["round"], found["review_rounds"], found["extra_rounds"]) == ("build", 3, 1, 2)
    assert state_of(team)["rounds"] == 2


def test_more_rounds_past_20_in_all_is_refused(team):
    out(team("start", "ABC-12", "--level", 1))
    for _ in range(4):
        out(team("relevel", "ABC-12", "--more-rounds", 5))
    refused(team("relevel", "ABC-12", "--more-rounds", 1), "already has 20 extra review rounds; at most 20 in all")
    assert state_of(team)["extra_rounds"] == 20


def test_every_done_is_logged_with_its_note(team):
    walk(team, "ABC-12", ("start", "--level", 1), ("done", "build", "--note", "parser added"),
         ("done", "review", "--fail", "--note", "no test for empty input"))
    assert [line["what"] for line in state_of(team)["log"]][1:] == [
        "done build: parser added", "review failed, round 1: no test for empty input"]


def test_reopen_takes_the_stage_and_every_later_one_out_with_their_gates(team):
    walk(team, "ABC-12", ("start", "--level", 3), ("done", "scope"), ("done", "plan"), ("done", "plan-review"),
         ("gate", "plan-review", "--by", "user"),
         ("done", "build"))
    found = out(team("reopen", "ABC-12", "plan", "--note", "the plan missed the export"))
    assert (found["action"], found["stage"]) == ("run", "plan")
    state = state_of(team)
    assert [d["stage"] for d in state["done"]] == ["scope"] and state["gates"] == [] and state["rounds"] == 0
    assert state["log"][-1]["what"] == "reopened plan: the plan missed the export"


@pytest.mark.parametrize("stage, error", [("review", "review is not a done stage of level 3; done there: scope"),
                                          ("deploy", "deploy is not a done stage of level 3")])
def test_reopen_refuses_a_stage_that_is_not_done_in_the_level(team, stage, error):
    walk(team, "ABC-12", ("start", "--level", 3), ("done", "scope"))
    refused(team("reopen", "ABC-12", stage), error)


def test_a_failed_review_sends_back_every_stage_from_build_with_its_gates(team, copy):
    def lint_stage(data):
        data["levels"]["1"]["stages"].insert(1, {"stage": "lint", "roles": ["qa"]})
        data["levels"]["1"]["gates"] = [{"after": "lint", "who": "user"}]
    path = copy(lint_stage)
    found = walk(team, "ABC-12", ("start", "--level", 1, "--map", path), ("done", "build", "--map", path),
                 ("done", "lint", "--map", path), ("gate", "lint", "--by", "user", "--map", path),
                 ("done", "review", "--fail", "--map", path))
    assert (found["stage"], found["round"]) == ("build", 2)
    state = state_of(team)
    assert state["done"] == [] and state["gates"] == []


def test_the_user_passes_a_gate_whose_who_is_a_role(team, copy):
    path = copy(set_in("levels", "1", "gates", value=[{"after": "build", "who": "reviewer"}]))
    walk(team, "ABC-12", ("start", "--level", 1, "--map", path), ("done", "build", "--map", path))
    assert out(team("gate", "ABC-12", "build", "--by", "user", "--map", path))["stage"] == "review"
    assert {k: v for k, v in state_of(team)["gates"][0].items() if k != "at"} == {
        "after": "build", "by": "reviewer", "passed_by": "user"}


def test_a_role_gate_passed_by_its_role_has_no_passed_by(team, copy):
    path = copy(set_in("levels", "1", "gates", value=[{"after": "review", "who": "reviewer"}]))
    walk(team, "ABC-12", ("start", "--level", 1, "--map", path), ("done", "build", "--map", path),
         ("done", "review", "--map", path))
    refused(team("gate", "ABC-12", "review", "--by", "dev", "--map", path), "not the gate after review by dev")
    out(team("gate", "ABC-12", "review", "--by", "reviewer", "--map", path))
    assert "passed_by" not in state_of(team)["gates"][0]


def test_a_role_passes_its_gate_by_its_last_reply_at_any_stage(team, copy):
    """The reviewer holds the gate after build: its reply of the review before the rebuild is its last one."""
    path = copy(set_in("levels", "1", "gates", value=[{"after": "build", "who": "reviewer"}]))
    opts = ("--map", path)
    gate = ("gate", "ABC-12", "build", "--by", "reviewer", *opts)
    walk(team, "ABC-12", ("start", "--level", 1, *opts), ("done", "build", *opts))
    refused(team(*gate), "roles: reviewer passes the gate after build only with verdict pass, and it has no saved "
                         "reply; ask the user, then gate ABC-12 build --by user --who reviewer")
    walk(team, "ABC-12", ("gate", "build", "--by", "user", *opts), ("done", "review", "--fail", *opts),
         ("done", "build", *opts))
    refused(team(*gate), "its last reply has verdict fail")
    walk(team, "ABC-12", ("gate", "build", "--by", "user", *opts), ("done", "review", *opts),
         ("reopen", "build", *opts), ("done", "build", *opts))
    assert out(team(*gate))["stage"] == "review", "the pass of round 2 is later than the fail of round 1"


def test_a_role_gate_uses_save_order_when_reopen_gives_two_stages_the_same_n(team, copy):
    def two_stages(data):
        data["levels"]["1"]["stages"] = [
            {"stage": "verify", "roles": ["reviewer"]},
            {"stage": "audit", "roles": ["reviewer"]},
            *data["levels"]["1"]["stages"],
        ]
        data["levels"]["1"]["gates"] = [{"after": "verify", "who": "reviewer"}]

    path = copy(two_stages)
    opts = ("--map", path)
    step = out(team("start", "ABC-12", "--level", 1, *opts))
    assert (step["stage"], step["n"]) == ("verify", 1)
    saved(reply(team, "ABC-12", "verify", "reviewer", review_reply("pass"), "--n", 1, *opts))
    step = walk(team, "ABC-12", ("done", "verify", *opts), ("gate", "verify", "--by", "reviewer", *opts))
    assert (step["stage"], step["n"]) == ("audit", 2)
    saved(reply(team, "ABC-12", "audit", "reviewer", review_reply("pass"), "--n", 2, *opts))
    step = out(team("reopen", "ABC-12", "verify", *opts))
    assert (step["stage"], step["n"]) == ("verify", 2)
    saved(reply(team, "ABC-12", "verify", "reviewer", review_reply("fail"), "--n", 2, *opts))
    step = out(team("done", "ABC-12", "verify", *opts))
    assert (step["action"], step["after"], step["who"]) == ("gate", "verify", "reviewer")
    refused(team("gate", "ABC-12", "verify", "--by", "reviewer", *opts), "its last reply has verdict fail")
    step = out(team("reopen", "ABC-12", "verify", *opts))
    assert (step["stage"], step["n"]) == ("verify", 3)
    saved(reply(team, "ABC-12", "verify", "reviewer", review_reply("pass"), "--n", 3, *opts))
    step = walk(team, "ABC-12", ("done", "verify", *opts), ("gate", "verify", "--by", "reviewer", *opts))
    assert step["stage"] == "audit"


def test_a_role_gate_refuses_another_roles_reply_across_valid_maps(team, copy):
    def map_one(data):
        data["roles"]["security-reviewer"] = dict(data["roles"]["reviewer"])
        data["levels"]["1"]["stages"] = [
            {"stage": "check", "roles": ["reviewer"]},
            {"stage": "api", "roles": ["security-reviewer"]},
            *data["levels"]["1"]["stages"],
        ]
        data["levels"]["1"]["gates"] = [{"after": "api", "who": "reviewer"}]

    def map_two(data):
        data["levels"]["1"]["stages"] = [
            {"stage": "check", "roles": ["reviewer"]},
            {"stage": "api-security", "roles": ["reviewer"]},
            *data["levels"]["1"]["stages"],
        ]
        data["levels"]["1"]["gates"] = [{"after": "check", "who": "reviewer"}]

    first = copy(map_one)
    assert team("check", "--map", first).returncode == 0
    step = out(team("start", "ABC-12", "--level", 1, "--map", first))
    assert (step["stage"], step["n"]) == ("check", 1)
    saved(reply(team, "ABC-12", "check", "reviewer", review_reply("fail"), "--n", 1, "--map", first))
    step = out(team("done", "ABC-12", "check", "--map", first))
    assert (step["stage"], step["n"]) == ("api", 2)
    saved(reply(team, "ABC-12", "api", "security-reviewer", review_reply("pass"), "--n", 2, "--map", first))
    out(team("done", "ABC-12", "api", "--map", first))
    refused(team("gate", "ABC-12", "api", "--by", "reviewer", "--map", first), "its last reply has verdict fail")

    second = copy(map_two)
    assert team("check", "--map", second).returncode == 0
    step = out(team("next", "ABC-12", "--map", second))
    assert (step["action"], step["after"], step["who"]) == ("gate", "check", "reviewer")
    refused(team("gate", "ABC-12", "check", "--by", "reviewer", "--map", second), "its last reply has verdict fail")

    saved_file = Path(step["file"]).parent / "stages" / "1-check-reviewer.json"
    saved_file.write_text(json.dumps(review_reply("pass")), encoding="utf-8")
    refused(team("gate", "ABC-12", "check", "--by", "reviewer", "--map", second),
            "changed since reviewer saved it at stage check")
    saved_file.unlink()
    refused(team("gate", "ABC-12", "check", "--by", "reviewer", "--map", second), "is missing")


def test_done_review_refuses_a_colliding_reply_saved_under_another_stage_and_role(team, copy):
    def map_one(data):
        data["levels"]["1"]["stages"] = [
            data["levels"]["1"]["stages"][0],
            {"stage": "review-security", "roles": ["reviewer"]},
            data["levels"]["1"]["stages"][1],
        ]

    def map_two(data):
        data["roles"]["security-reviewer"] = dict(data["roles"]["reviewer"])
        data["levels"]["1"]["stages"][1]["roles"] = ["security-reviewer"]

    first = copy(map_one)
    step = walk(team, "ABC-12", ("start", "--level", 1, "--map", first), ("done", "build", "--map", first))
    assert (step["stage"], step["n"]) == ("review-security", 2)
    saved(reply(team, "ABC-12", "review-security", "reviewer", review_reply("pass"), "--n", 2, "--map", first))

    second = copy(map_two)
    step = out(team("next", "ABC-12", "--map", second))
    assert (step["stage"], step["n"]) == ("review", 2)
    refused(team("done", "ABC-12", "review", "--map", second, replies=False),
            "done review needs a saved reply from: security-reviewer")


def test_a_state_with_malformed_replies_is_refused(team, tmp_path):
    good = {"order": 1, "n": 1, "stage": "review", "role": "reviewer", "file": "1-review-reviewer.json",
            "sha256": "a" * 64}
    cases = [
        ("not-a-list", "replies must be a list"),
        ([{"order": 1}], "replies.0 must be an object with file, n, order, role, sha256, stage"),
        ([{**good, "order": 0}], "replies.0.order 0 is not an integer of 1 or more"),
        ([good, {**good, "file": "2-review-reviewer.json"}], "replies.1.order 1 must be greater than 1"),
        ([good, {**good, "order": 2}], "replies holds file 1-review-reviewer.json twice"),
        ([{**good, "file": "../escape.json"}], "is not a stages reply file name"),
        ([{**good, "sha256": "xyz"}], "is not a sha256 hex digest"),
    ]
    path = tmp_path / "pipeline.json"
    for bad, error in cases:
        path.write_text(json.dumps({**VALID, "replies": bad}), encoding="utf-8")
        refused(team("status", "ABC-12", "--dir", tmp_path), error)


def test_reply_takes_back_its_file_when_writing_the_state_fails(team, monkeypatch):
    step = out(team("start", "ABC-12", "--level", 1))
    folder = Path(step["file"]).parent
    target = folder / "stages" / "1-build-dev.json"
    for key in ("JSMD_CONFIG", "XDG_STATE_HOME", "HOME"):
        monkeypatch.setenv(key, team.env[key])
    module = load_roles_module()

    def failing_write(where, state):
        assert target.is_file()
        raise OSError("disk full")

    monkeypatch.setattr(module, "write_state", failing_write)
    data = json.dumps({"done": True, "scope_check": IN_SCOPE}).encode("utf-8")
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(data)))
    assert module.main(["reply", "ABC-12", "build", "dev", "--n", "1"]) == 1
    assert not target.exists()


def test_relevel_text_only_on_a_code_item_keeps_only_the_text_only_reviewers(team):
    walk(team, "ABC-12", ("start", "--level", 3), ("done", "scope"), ("done", "plan"), ("done", "plan-review"),
         ("gate", "plan-review", "--by", "user"),
         ("done", "build"))
    found = out(team("relevel", "ABC-12", "--text-only"))
    assert found["text_only"] is True and [r["role"] for r in found["roles"]] == ["reviewer", "context_reviewer"]


MORE_BAD_STATES = {
    "a_stage_done_twice": ({"done": [{"stage": "scope", "at": "t"}, {"stage": "scope", "at": "t"}], "gates": []},
                           "done holds stage scope twice"),
    "an_unknown_key": ({"owner": "someone"}, "unknown key owner"),
    "a_gate_after_a_stage_not_done": ({"done": [{"stage": "scope", "at": "t"}]},
                                      "gates holds a gate after plan, which is not done"),
    "review_done_without_build": ({"done": [{"stage": "scope", "at": "t"}, {"stage": "plan", "at": "t"},
                                            {"stage": "review", "at": "t"}]}, "done holds review without build"),
    "seq_missing": (None, "seq is missing"),
    "seq_not_an_integer": ({"seq": "2"}, "seq 2 is not an integer of 0 or more"),
    "extra_rounds_below_0": ({"extra_rounds": -1}, "extra_rounds -1 is not an integer from 0 to 20"),
    "extra_rounds_missing": (None, "extra_rounds is missing"),
}


@pytest.mark.parametrize("name", MORE_BAD_STATES)
def test_the_state_check_refuses_what_the_reviews_found(team, tmp_path, name):
    change, error = MORE_BAD_STATES[name]
    state = {**VALID, **(change or {})}
    if change is None:
        del state[name.split("_missing")[0]]
    path = tmp_path / "pipeline.json"
    path.write_text(json.dumps(state), encoding="utf-8")
    before = path.read_bytes()
    refused(team("next", "ABC-12", "--dir", tmp_path), error)
    refused(team("done", "ABC-12", "build", "--dir", tmp_path), error)
    assert path.read_bytes() == before


def test_eight_starts_at_once_under_a_fresh_state_dir_all_succeed(team):
    calls = [subprocess.Popen([sys.executable, str(SCRIPT), "start", f"ABC-{n}", "--level", "1"],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8", env=team.env)
             for n in range(8)]
    results = [(call.wait(timeout=60), call.stderr.read()) for call in calls]
    assert [code for code, _ in results] == [0] * 8, results
    assert len(list((team.state / "items").iterdir())) == 8


def test_the_shipped_map_gates_every_ship_stage():
    data = json.loads((MOD / "roles.json").read_text(encoding="utf-8"))
    shipping = [name for name, level in data["levels"].items() if any(s["stage"] == "ship" for s in level["stages"])]
    assert shipping
    for name in shipping:
        assert any(gate["after"] == "ship" for gate in data["levels"][name]["gates"]), name


def test_help_names_reopen_and_lists_workdir_with_the_prompt_variables():
    text = run("--help").stdout
    assert "  reopen ITEM STAGE" in text and "{workdir}" in text[text.index("Prompt variables:"):]


def test_team_md_walk_of_level_5_runs_every_stage_once_per_round_and_never_repeats_n(team):
    """The calls templates/team.md and orchestrate.md make, on level 5 of the shipped map: one failed plan review,
    the page at the alignment gate, four failed reviews, one more round after the rounds run out, and a no at the
    gate after review, up to finished."""
    assert out(team("status", "ABC-12"))["started"] is False
    step = out(team("start", "ABC-12", "--level", 5))
    ran, fails, said_no, gates, pages = [], 4, False, [], 0
    for _ in range(80):  # the walk takes about 30 answers; a loop that never ends fails here instead
        if step["action"] == "finished":
            break
        assert out(team("next", "ABC-12")) == step
        if step["action"] == "run":
            if step["stage"] == "plan":
                competed_plan(team, "ABC-12")
            ran.append((step["stage"], step["n"]))
            fail = (step["stage"] == "review" and fails > 0) or step.get("sent_back") == 0
            fails -= step["stage"] == "review" and fail
            step = out(team("done", "ABC-12", step["stage"], "--n", step["n"], *(["--fail"] if fail else []),
                            "--note", f"{step['stage']} replied"))
        elif step["action"] == "rounds-exhausted":
            assert (step["rounds"], step["review_rounds"], step["after_last_round"]) == (4, 3, "ask-user")
            step = out(team("relevel", "ABC-12", "--more-rounds", 1))
        elif step["after"] == "review" and not said_no:
            said_no = True
            step = out(team("reopen", "ABC-12", "build", "--note", "the user wants the error message changed"))
        else:
            gates.append((step["after"], step["alignment"]))
            if step["alignment"]:
                pages += 1
                aligned(team, "ABC-12", PAGE)
            step = out(team("gate", "ABC-12", step["after"], "--by", "user", "--who", step["who"]))
    assert step["action"] == "finished", step
    stages = [stage for stage, _ in ran]
    assert stages == (["situate", "scope", "refine", "plan", "plan-review", "plan", "plan-review"]
                      + ["build", "review"] * 6 + ["ship", "watch", "close"])
    assert [n for _, n in ran] == list(range(1, 23))
    assert gates == [("refine", False), ("refine", False), ("plan-review", True), ("review", False),
                     ("ship", False)] and pages == 1
    state = state_of(team)
    assert state["sent_back"] == {"plan": 1} and state["alignment"]["covers"] == {}
    assert said_no and "reopened build: the user wants the error message changed" in [
        line["what"] for line in state["log"]]


@pytest.mark.skipif(os.name != "posix", reason="POSIX modes")
def test_a_folder_another_start_made_meanwhile_is_used_and_its_mode_left_alone(tmp_path, monkeypatch):
    """Two starts at once: this one saw items/ missing, the other made it first. Deterministic stand-in for the
    race: items/ exists with its own mode, and this call is told it did not when it looked."""
    spec = importlib.util.spec_from_file_location("roles_under_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    state = tmp_path / "state"
    (state / "items").mkdir(parents=True)
    os.chmod(state / "items", 0o751)
    monkeypatch.setattr(module, "config_get", lambda key: {"state_dir": str(state)} if "settings" in key else None)
    real_exists = Path.exists
    monkeypatch.setattr(Path, "exists", lambda self: False if self in (state, state / "items") else real_exists(self))
    folder = module.item_folder("ABC-1", None, create=True)
    assert folder.is_dir() and folder.stat().st_mode & 0o777 == 0o700
    assert (state / "items").stat().st_mode & 0o777 == 0o751


# the map's options, the plan-review stage, and the alignment page

TEMPLATE = MOD / "templates" / "alignment.html"
PAGE = {"summary": ["Add an export of the monthly report as CSV.", "Only the totals table; the charts stay out."],
        "decisions": ["CSV, not a spreadsheet file: decided in the scope stage"],
        "risks": ["Large months could time out: guarded by streaming the rows"],
        "out": ["Charts", "Scheduled exports"],
        "validation": ["A test exports a known month and compares it byte by byte"]}
HEADINGS_MD = ["# Alignment", "## Decisions", "## Risks", "## What stays out", "## How it will be validated",
               "## What your yes covers"]
HEADINGS_HTML = ["<h1>Alignment</h1>", "<h2>Decisions</h2>", "<h2>Risks</h2>", "<h2>What stays out</h2>",
                 "<h2>How it will be validated</h2>", "<h2>What your yes covers</h2>"]


def align(team, item, payload, *args):
    """roles.py align with payload on stdin: a dict is sent as JSON, str and bytes as they are."""
    data = json.dumps(payload) if isinstance(payload, dict) else payload
    data = data.encode("utf-8") if isinstance(data, str) else data
    return subprocess.run([sys.executable, str(SCRIPT), "align", item, *map(str, args)], input=data,
                          capture_output=True, env=team.env, timeout=20)


def aligned(team, item, payload, *args):
    result = align(team, item, payload, *args)
    assert result.returncode == 0, result.stderr.decode("utf-8", "replace")
    return json.loads(result.stdout)


def in_order(text, parts):
    places = [text.index(part) for part in parts]
    return places == sorted(places)


def at_alignment_gate(team, item="ABC-12", *args):
    """Walk level 3 of the map to its alignment gate, the gate after plan-review, where align may write."""
    step = walk(team, item, ("start", "--level", 3, *args), ("done", "scope", *args), ("done", "plan", *args),
                ("done", "plan-review", *args))
    assert (step["action"], step["after"], step["alignment"]) == ("gate", "plan-review", True)
    return step


def covering_map(copy):
    return copy(set_in("options", value={"alignment_covers_pr": True}))


@pytest.mark.parametrize("options, error", [
    (["alignment_covers_pr"], "options: must be an object"),
    ({"alignment_covers_pr": True, "colour": "red"}, "options.colour: unknown option"),
    ({"alignment_covers_pr": "yes"}, "options.alignment_covers_pr: must be true or false"),
    ({"alignment_covers_pr": 1}, "options.alignment_covers_pr: must be true or false"),
])
def test_check_refuses_a_bad_options_key(roles, copy, options, error):
    refused(roles("check", "--map", copy(set_in("options", value=options))), f"roles: {error}")


def test_list_prints_the_option_off_when_the_map_leaves_it_out(roles, copy):
    path = copy(drop("options"))
    assert out(roles("list", "--level", 3, "--map", path))["options"] == {"alignment_covers_pr": False}
    assert out(roles("list", "--map", path))["options"] == {"alignment_covers_pr": False}


def test_list_prints_the_option_on_when_the_map_sets_it(roles, copy):
    path = covering_map(copy)
    assert out(roles("list", "--level", 1, "--map", path))["options"] == {"alignment_covers_pr": True}
    assert out(roles("list", "--map", path))["options"] == {"alignment_covers_pr": True}


def test_next_runs_plan_review_after_plan_then_asks_the_gate(team):
    found = walk(team, "ABC-12", ("start", "--level", 3), ("done", "scope"), ("done", "plan"))
    assert found["stage"] == "plan-review" and [r["role"] for r in found["roles"]] == ["plan_reviewer"]
    assert found["roles"][0]["vars"] == ["plan", "request_source", "rules"]
    found = out(team("done", "ABC-12", "plan-review"))
    assert (found["action"], found["after"], found["who"]) == ("gate", "plan-review", "user")


def test_brief_plan_reviewer_needs_the_plan(roles):
    refused(roles("brief", "plan_reviewer", "--level", 3, "--item", "ABC-12", *VARS), "needs --var for: plan")
    found = out(roles("brief", "plan_reviewer", "--level", 3, "--item", "ABC-12", *VARS, "--var", "plan=stages/3.json"))
    assert "The plan: stages/3.json." in found["prompt"]


def test_align_writes_both_files_with_every_section_in_order(team):
    at_alignment_gate(team)
    found = aligned(team, "ABC-12", PAGE)
    md, page = Path(found["md"]).read_text(encoding="utf-8"), Path(found["html"]).read_text(encoding="utf-8")
    assert Path(found["md"]).parent == Path(state_file(team)).parent
    assert found["covers"] == ["A yes covers nothing beyond going on."]
    assert md.startswith("ABC-12 · level 3\n\n# Alignment\n") and in_order(md, HEADINGS_MD)
    assert in_order(md, [PAGE["summary"][0], *HEADINGS_MD[1:]])
    assert in_order(page, ["ABC-12 · level 3", "<h1>Alignment</h1>", PAGE["summary"][0], *HEADINGS_HTML[1:]])
    for entries in PAGE.values():
        assert all(entry in md and html_escape(entry) in page for entry in entries)


def state_file(team, item="ABC-12"):
    return out(team("status", item))["file"]


def html_escape(text):
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;").replace(
        "'", "&#x27;")


def test_align_writes_none_in_an_empty_section(team):
    at_alignment_gate(team)
    found = aligned(team, "ABC-12", {**PAGE, "risks": []})
    md, page = Path(found["md"]).read_text(encoding="utf-8"), Path(found["html"]).read_text(encoding="utf-8")
    assert "## Risks\n\nnone\n" in md
    assert '<h2>Risks</h2>\n<p class="none">none</p>' in page


def test_align_says_the_yes_covers_nothing_when_covers_is_empty(team):
    at_alignment_gate(team)
    found = aligned(team, "ABC-12", PAGE)
    assert "## What your yes covers\n\nA yes covers nothing beyond going on.\n" in Path(found["md"]).read_text(
        encoding="utf-8")
    assert "<p>A yes covers nothing beyond going on.</p>" in Path(found["html"]).read_text(encoding="utf-8")


def test_align_refuses_covers_while_the_option_is_off(team):
    at_alignment_gate(team)
    result = align(team, "ABC-12", {**PAGE, "covers": {"push": {"branch": "team/ABC-12", "remote": "origin"}}})
    assert result.returncode == 1 and b"alignment_covers_pr is off" in result.stderr
    assert not (Path(state_file(team)).parent / "alignment.html").exists()


def test_align_lists_covers_when_the_option_is_on(team, copy):
    path = covering_map(copy)
    at_alignment_gate(team, "ABC-12", "--map", path)
    given = {"push": {"branch": "team/ABC-12", "remote": "origin"}, "pr": {"base": "main"},
             "review": {"reviewers": ["reviewer-a", "reviewer-b"]}}
    covers = ["push the branch team/ABC-12 to origin, once the repository's tests pass on it",
              "open a pull request from it into main",
              "request review from reviewer-a, reviewer-b, once the checks on the pull request are green"]
    found = aligned(team, "ABC-12", {**PAGE, "covers": given}, "--map", path)
    assert found["covers"] == covers and state_of(team)["alignment"]["covers"] == given
    md, page = Path(found["md"]).read_text(encoding="utf-8"), Path(found["html"]).read_text(encoding="utf-8")
    assert all(f"- {line}" in md and f"<li>{html_escape(line)}</li>" in page for line in covers)
    assert "nothing beyond going on" not in md


BAD_PAGES = {
    "six_summary_lines": ({**PAGE, "summary": ["a"] * 6}, "summary holds 6 entries; it takes 1 to 5"),
    "thirty_one_validation_entries": ({**PAGE, "validation": ["v"] * 31},
                                      "validation holds 31 entries; it takes 0 to 30"),
    "a_401_character_line": ({**PAGE, "out": ["x" * 401]}, "out.0: has 401 characters; at most 400"),
    "two_lines_in_one_entry": ({**PAGE, "decisions": ["one\ntwo"]},
                               "decisions.0: must be one line, with no line break"),
    "an_unknown_key": ({**PAGE, "notes": ["x"]}, "unknown key notes"),
    "a_key_twice": ('{"summary": ["a"], "summary": ["b"], "decisions": [], "risks": [], "out": [], '
                    '"validation": ["v"]}', "key used twice: summary"),
    "not_json": ('{"summary": ["a"], "decisions": [', "stdin is not JSON"),
    "empty_stdin": ("", "stdin is empty"),
    "a_missing_key": ({key: value for key, value in PAGE.items() if key != "risks"}, "risks is missing"),
    "an_entry_that_is_not_text": ({**PAGE, "risks": [{"risk": "x"}]}, "risks.0: must be a string, not an object"),
    "a_list_that_is_not_a_list": ({**PAGE, "out": "charts"}, "out must be a list"),
    "a_blank_entry": ({**PAGE, "summary": ["  "]}, "summary.0: is blank"),
    "a_lone_surrogate": ('{"summary": ["\\ud800"], "decisions": [], "risks": [], "out": [], "validation": ["v"]}',
                         "summary.0: holds a lone surrogate"),
    "bytes_that_are_not_utf_8": (b'{"summary": ["\xff"], "validation": ["v"]}', "stdin is not UTF-8"),
    "nested_too_deep": ("[" * 100000 + "]" * 100000, "stdin is nested too deep"),
    "more_than_1_mib": ({**PAGE, "out": ["x" * 400] * 30, "risks": ["y" * (1 << 20)]}, "more than 1048576 bytes"),
    "eleven_reviewers": ({**PAGE, "covers": {"push": {"branch": "b", "remote": "r"}, "pr": {"base": "main"},
                                             "review": {"reviewers": ["r"] * 11}}},
                         "covers.review.reviewers must name 1 to 10 reviewers"),
    "not_an_object": ('[["a"]]', "stdin must be one JSON object"),
}


@pytest.mark.parametrize("name", BAD_PAGES)
def test_align_refuses_a_bad_page_and_writes_nothing(team, name):
    payload, error = BAD_PAGES[name]
    at_alignment_gate(team)
    result = align(team, "ABC-12", payload)
    assert result.returncode == 1 and error in result.stderr.decode("utf-8"), result.stderr
    assert result.stdout == b"" and b"Traceback" not in result.stderr
    folder = Path(state_file(team)).parent
    assert not (folder / "alignment.md").exists() and not (folder / "alignment.html").exists()


@pytest.mark.parametrize("name", BAD_PAGES)
def test_align_refused_leaves_an_earlier_page_as_it_was(team, name):
    at_alignment_gate(team)
    found = aligned(team, "ABC-12", PAGE)
    before = {path: Path(found[path]).read_bytes() for path in ("md", "html")}
    log = state_of(team)["log"]
    assert align(team, "ABC-12", BAD_PAGES[name][0]).returncode == 1
    assert {path: Path(found[path]).read_bytes() for path in ("md", "html")} == before
    assert state_of(team)["log"] == log


def test_align_escapes_every_text_from_stdin_and_the_item_id(team):
    at_alignment_gate(team, "AB#12")
    hostile = ["<script>alert(1)</script>", "Tom & Jerry", "say \"yes\" or 'no'"]
    found = aligned(team, "AB#12", {**PAGE, "summary": hostile, "decisions": hostile, "out": hostile})
    page = Path(found["html"]).read_text(encoding="utf-8")
    assert "<script" not in page and "&lt;script&gt;alert(1)&lt;/script&gt;" in page
    assert "Tom &amp; Jerry" in page and "say &quot;yes&quot; or &#x27;no&#x27;" in page
    assert "Tom & Jerry" not in page and "\"yes\"" not in page
    assert "<title>Alignment: AB#12</title>" in page and "AB#12 · level 3" in page


def test_align_escapes_a_value_shaped_like_a_template_slot(team):
    at_alignment_gate(team)
    found = aligned(team, "ABC-12", {**PAGE, "risks": ["{{summary}}"]})
    assert "<li>{{summary}}</li>" in Path(found["html"]).read_text(encoding="utf-8")


def test_align_without_a_pipeline_is_refused(team, tmp_path):
    result = align(team, "ABC-12", PAGE)
    assert result.returncode == 1 and b"ABC-12 has no pipeline; run start first" in result.stderr
    assert not team.state.exists()


def test_align_logs_the_page(team):
    at_alignment_gate(team)
    aligned(team, "ABC-12", PAGE)
    assert state_of(team)["log"][-1]["what"] == "alignment page written"


def test_align_again_replaces_both_files(team):
    at_alignment_gate(team)
    aligned(team, "ABC-12", PAGE)
    found = aligned(team, "ABC-12", {**PAGE, "summary": ["A second, shorter summary."]})
    for key in ("md", "html"):
        text = Path(found[key]).read_text(encoding="utf-8")
        assert "A second, shorter summary." in text and PAGE["summary"][0] not in text
    assert sorted(p.name for p in Path(found["md"]).parent.iterdir() if p.name.startswith("alignment")) == [
        "alignment.html", "alignment.md"]


def test_align_writes_in_a_dir_folder(team, tmp_path):
    folder = tmp_path / "item"
    folder.mkdir()
    at_alignment_gate(team, "ABC-12", "--dir", folder)
    found = aligned(team, "ABC-12", PAGE, "--dir", folder)
    assert (found["md"], found["html"]) == (str(folder / "alignment.md"), str(folder / "alignment.html"))


def test_the_alignment_page_exists_in_the_items_folder_before_the_session_asks_for_the_yes(team):
    step = walk(team, "ABC-12", ("start", "--level", 3), ("done", "scope"), ("done", "plan"), ("done", "plan-review"))
    assert (step["action"], step["after"], step["who"]) == ("gate", "plan-review", "user")
    found = aligned(team, "ABC-12", PAGE)
    folder = Path(step["file"]).parent
    assert Path(found["html"]) == folder / "alignment.html" and (folder / "alignment.html").is_file()
    assert (folder / "alignment.md").is_file() and state_of(team)["gates"] == []
    assert out(team("next", "ABC-12")) == step
    assert out(team("gate", "ABC-12", "plan-review", "--by", "user"))["stage"] == "build"


def test_the_template_is_self_contained_and_reads_in_both_schemes():
    text = TEMPLATE.read_text(encoding="utf-8")
    assert len(text.splitlines()) <= 120
    assert "<script" not in text.lower() and "http://" not in text and "https://" not in text
    assert '<meta charset="utf-8">' in text and "prefers-color-scheme" in text
    assert "<link" not in text.lower() and "<img" not in text.lower() and "@import" not in text
    assert "max-width" in text and "url(" not in text and "http" not in text
    light = set(re.findall(r"(--[a-z]+):", text.split("@media (prefers-color-scheme: dark)")[0]))
    dark = set(re.findall(r"(--[a-z]+):", text.split("@media (prefers-color-scheme: dark)")[1].split("}\n  }")[0]))
    assert light and light == dark
    assert re.search(r"\.summary p \{[^}]*overflow-wrap: anywhere", text)


def load_roles_module():
    spec = importlib.util.spec_from_file_location("roles_under_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# reply: a role's reply checked for scope_check and saved under stages/

IN_SCOPE = {"in_scope": True, "findings": []}
FINDINGS = [{"what": "the parser drops tabs", "class": "blocking", "where": "src/parse.py:12"},
            {"what": "the docs name an old flag", "class": "related", "where": "README.md:40"},
            {"what": "a typo in a comment", "class": "unrelated", "where": "src/util.py:3"}]


def reply(team, item, stage, role, payload, *args):
    """roles.py reply with payload on stdin: a dict is sent as JSON, str and bytes as they are."""
    data = json.dumps(payload) if isinstance(payload, dict) else payload
    data = data.encode("utf-8") if isinstance(data, str) else data
    return subprocess.run([sys.executable, str(SCRIPT), "reply", item, stage, role, *map(str, args)], input=data,
                          capture_output=True, env=team.env, timeout=20)


def reply_refused(result, text):
    assert result.returncode == 1, result.stdout
    assert text in result.stderr.decode("utf-8"), result.stderr
    assert result.stdout == b""


def item_dir(team, item):
    return Path(out(team("status", item))["file"]).parent


def test_reply_without_scope_check_is_refused_and_nothing_is_saved(team):
    out(team("start", "ABC-1", "--level", 1))
    reply_refused(reply(team, "ABC-1", "build", "dev", {}, "--n", 1),
                  "roles: dev: scope_check is missing; nothing was saved")
    assert not (item_dir(team, "ABC-1") / "stages").exists()


@pytest.mark.parametrize("scope, error", [
    ([], "scope_check must be an object"),
    ({"findings": []}, "scope_check.in_scope is missing"),
    ({"in_scope": "yes", "findings": []}, "scope_check.in_scope must be true or false"),
    ({"in_scope": True}, "scope_check.findings is missing"),
    ({"in_scope": True, "findings": {}}, "scope_check.findings must be a list"),
    ({"in_scope": True, "findings": [], "notes": "x"}, "scope_check: unknown key notes"),
    ({"in_scope": True, "findings": ["x"]}, "scope_check.findings.0 must be an object"),
    ({"in_scope": True, "findings": [{"what": "a", "where": "b"}]}, "scope_check.findings.0.class is missing"),
    ({"in_scope": True, "findings": [{"what": "a", "class": "minor", "where": "b"}]},
     "scope_check.findings.0.class must be one of blocking, related, unrelated"),
    ({"in_scope": True, "findings": [{"what": " ", "class": "related", "where": "b"}]},
     "scope_check.findings.0.what is blank"),
    ({"in_scope": True, "findings": [{"what": "a\nb", "class": "related", "where": "b"}]},
     "scope_check.findings.0.what must be one line, with no line break"),
    ({"in_scope": True, "findings": [{"what": "a" * 401, "class": "related", "where": "b"}]},
     "scope_check.findings.0.what has 401 characters; at most 400"),
    ({"in_scope": True, "findings": [{"what": "a", "class": "related", "where": "b" * 401}]},
     "scope_check.findings.0.where has 401 characters; at most 400"),
    ({"in_scope": True, "findings": [{"what": "a", "class": "related", "where": "b", "fix": "c"}]},
     "scope_check.findings.0: unknown key fix"),
    ({"in_scope": True, "findings": [FINDINGS[0]]},
     "scope_check.in_scope is true, but a finding is blocking"),
    ({"in_scope": False, "findings": []}, "scope_check.in_scope is false, but no finding is blocking"),
    ({"in_scope": False, "findings": FINDINGS[1:]}, "scope_check.in_scope is false, but no finding is blocking"),
])
def test_reply_refuses_a_malformed_scope_check(team, scope, error):
    out(team("start", "ABC-1", "--level", 1))
    reply_refused(reply(team, "ABC-1", "build", "dev", {"done": True, "scope_check": scope}, "--n", 1),
                  f"roles: dev: {error}; nothing was saved")
    assert not (item_dir(team, "ABC-1") / "stages").exists()


def test_reply_refuses_stdin_that_is_not_json(team):
    out(team("start", "ABC-1", "--level", 1))
    result = reply(team, "ABC-1", "build", "dev", "{not json", "--n", 1)
    reply_refused(result, "roles: dev: stdin is not JSON")
    assert result.stderr.decode("utf-8").rstrip().endswith("; nothing was saved")


def test_a_valid_reply_is_saved_as_it_came_and_its_findings_split(team):
    out(team("start", "ABC-1", "--level", 1))
    text = '{"done": true,  "scope_check": ' + json.dumps({"in_scope": False, "findings": FINDINGS}) + "}\n"
    found = json.loads(reply(team, "ABC-1", "build", "dev", text, "--n", 1).stdout)
    saved = item_dir(team, "ABC-1") / "stages" / "1-build-dev.json"
    assert found["file"] == str(saved) and saved.read_bytes() == text.encode("utf-8")
    assert found["in_scope"] is False
    assert found["blocking"] == [{"what": "the parser drops tabs", "where": "src/parse.py:12"}]
    assert found["related"] == [{"what": "the docs name an old flag", "where": "README.md:40"}]
    assert found["unrelated"] == [{"what": "a typo in a comment", "where": "src/util.py:3"}]
    assert state_of(team, "ABC-1")["seq"] == 0


def test_a_second_valid_reply_for_the_same_n_replaces_the_first(team):
    out(team("start", "ABC-1", "--level", 1))
    first = reply(team, "ABC-1", "build", "dev", {"done": False, "scope_check": IN_SCOPE}, "--n", 1)
    assert first.returncode == 0, first.stderr
    second = {"done": True, "scope_check": IN_SCOPE}
    assert reply(team, "ABC-1", "build", "dev", second, "--n", 1).returncode == 0
    saved = item_dir(team, "ABC-1") / "stages" / "1-build-dev.json"
    assert json.loads(saved.read_text(encoding="utf-8")) == second


def test_reply_refuses_a_stale_n_a_stage_not_running_and_a_role_the_stage_does_not_run(team):
    out(team("start", "ABC-1", "--level", 1))
    good = {"done": True, "scope_check": IN_SCOPE}
    reply_refused(reply(team, "ABC-1", "build", "dev", good, "--n", 2),
                  "roles: --n 2 is not 1: another session already recorded something for ABC-1; run next again")
    out(team("start", "ABC-12", "--level", 3))
    reply_refused(reply(team, "ABC-12", "build", "dev", {}, "--n", 1),
                  "roles: next for ABC-12 is to run stage scope, not reply build")
    reply_refused(reply(team, "ABC-12", "scope", "plan", good, "--n", 1),
                  "roles: stage scope of ABC-12 does not run plan; it runs: scope")
    walk(team, "ABC-13", ("start", "--level", 3, "--text-only"), ("done", "scope"), ("done", "plan"),
         ("done", "plan-review"), ("gate", "plan-review", "--by", "user"), ("done", "build"))
    reply_refused(reply(team, "ABC-13", "review", "qa", good, "--n", 5),
                  "roles: stage review of ABC-13 does not run qa; it runs: reviewer")
    assert not (item_dir(team, "ABC-12") / "stages").exists()


def test_reply_needs_a_pipeline_and_its_n(team):
    good = {"done": True, "scope_check": IN_SCOPE}
    reply_refused(reply(team, "ABC-1", "build", "dev", good, "--n", 1), "ABC-1 has no pipeline; run start first")
    reply_refused(reply(team, "ABC-1", "build", "dev", good), "reply needs --n, or --check")


def test_reply_check_validates_a_reviewer_reply_with_no_pipeline_and_writes_nothing(team):
    good = {"findings": [], "verdict": "pass", "not_checked": [], "scope_check": {"in_scope": True,
                                                                                  "findings": FINDINGS[1:]}}
    result = reply(team, "GO-1", "review", "reviewer", good, "--check", "--level", 3)
    assert result.returncode == 0, result.stderr
    found = json.loads(result.stdout)
    assert found["file"] is None and found["in_scope"] is True and found["blocking"] == []
    assert [f["what"] for f in found["related"] + found["unrelated"]] == ["the docs name an old flag",
                                                                          "a typo in a comment"]
    assert not team.state.exists()
    reply_refused(reply(team, "GO-1", "review", "reviewer", {"verdict": "pass"}, "--check", "--level", 3),
                  "roles: reviewer: scope_check is missing; nothing was saved")
    reply_refused(reply(team, "GO-1", "review", "qa", good, "--check", "--level", 3, "--text-only"),
                  "roles: stage review of level 3 leaves qa out for text-only items")
    reply_refused(reply(team, "GO-1", "review", "dev", good, "--check", "--level", 3),
                  "roles: stage review of level 3 does not name dev")


@pytest.mark.parametrize("held, error", [({"verdict": "PASS-ish"}, "verdict must be pass or fail, not PASS-ish"),
                                         ({}, "verdict is missing"),
                                         ({"verdict": None}, "verdict must be pass or fail, not null")])
def test_reply_refuses_a_verdict_that_is_not_pass_or_fail(team, held, error):
    data = {"findings": [], "not_checked": [], "scope_check": IN_SCOPE, **held}
    for role in ("reviewer", "context_reviewer", "qa"):
        reply_refused(reply(team, "GO-1", "review", role, data, "--check", "--level", 3),
                      f"roles: {role}: {error}; nothing was saved")
    step = walk(team, "ABC-1", ("start", "--level", 1), ("done", "build"))
    reply_refused(reply(team, "ABC-1", "review", "context_reviewer", data, "--n", step["n"]),
                  f"roles: context_reviewer: {error}; nothing was saved")
    assert not (item_dir(team, "ABC-1") / "stages").exists()
    for verdict in ("pass", "fail"):
        result = reply(team, "ABC-1", "review", "context_reviewer", {**data, "verdict": verdict}, "--n", step["n"])
        assert result.returncode == 0, result.stderr


def test_reply_takes_no_verdict_from_a_role_whose_returns_lack_it(team):
    out(team("start", "ABC-1", "--level", 1))
    result = reply(team, "ABC-1", "build", "dev", {"done": True, "verdict": "maybe", "scope_check": IN_SCOPE},
                   "--n", 1)
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("args, error", [(("--check", "--level", 3, "--n", 1), "--n is not taken with --check"),
                                         (("--check",), "reply --check needs --level"),
                                         (("--n", 1, "--level", 3), "--level is only for --check"),
                                         (("--n", 1, "--text-only"), "--text-only is only for --check")])
def test_reply_refuses_options_that_do_not_go_together(team, args, error):
    reply_refused(reply(team, "GO-1", "review", "reviewer", {"scope_check": IN_SCOPE}, *args), error)


def test_a_rule_registered_for_a_role_refuses_its_reply(team, tmp_path, monkeypatch, capsys):
    folder = tmp_path / "item"
    folder.mkdir()
    out(team("start", "ABC-1", "--level", 1, "--dir", folder))
    module = load_roles_module()
    monkeypatch.setenv("JSMD_CONFIG", team.env["JSMD_CONFIG"])
    monkeypatch.setitem(module.REPLY_RULES, "dev", lambda r: ["x is wrong"])
    data = json.dumps({"done": True, "scope_check": IN_SCOPE}).encode("utf-8")
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(data)))
    assert module.main(["reply", "ABC-1", "build", "dev", "--n", "1", "--dir", str(folder)]) == 1
    assert "roles: dev: x is wrong; nothing was saved" in capsys.readouterr().err
    assert not (folder / "stages").exists()


def test_latest_reply_reads_the_highest_n(tmp_path):
    module = load_roles_module()
    assert module.latest_reply(tmp_path, "plan", "plan") is None
    (tmp_path / "stages").mkdir()
    (tmp_path / "stages" / "1-plan-plan.json").write_text('{"steps": [1]}', encoding="utf-8")
    (tmp_path / "stages" / "3-plan-plan.json").write_text('{"steps": [3]}', encoding="utf-8")
    (tmp_path / "stages" / "4-plan-review-plan_reviewer.json").write_text("{}", encoding="utf-8")
    assert module.latest_reply(tmp_path, "plan", "plan") == (3, {"steps": [3]})
    assert module.reply_file(tmp_path, 3, "plan", "plan") == tmp_path / "stages" / "3-plan-plan.json"
    (tmp_path / "stages" / "5-plan-plan.json").write_text("[]", encoding="utf-8")
    with pytest.raises(module.Refused, match="5-plan-plan.json is not one JSON object"):
        module.latest_reply(tmp_path, "plan", "plan")


def test_help_names_reply_and_its_check_form():
    result = run("--help")
    assert result.returncode == 0
    assert "  reply ITEM STAGE ROLE" in result.stdout and "--check --level N" in result.stdout
    flat = " ".join(result.stdout.split())
    assert "may forget a stale alignment page (below), even when the reply is then refused" in flat
    assert "one non-blank line of at most 400 characters each" in flat


def test_a_400_character_finding_is_accepted(team):
    out(team("start", "ABC-1", "--level", 1))
    scope = {"in_scope": True, "findings": [{"what": "a" * 400, "class": "related", "where": "b" * 400}]}
    assert reply(team, "ABC-1", "build", "dev", {"scope_check": scope}, "--n", 1).returncode == 0


SLOT_VALUES = {"item": "ABC-12", "level": "3", "summary": "<p>s</p>", "decisions": "d", "risks": "r", "out": "o",
               "validation": "v", "covers": "c"}


@pytest.mark.parametrize("slot", sorted(SLOT_VALUES))
def test_a_template_missing_a_slot_is_refused(slot):
    module = load_roles_module()
    broken = TEMPLATE.read_text(encoding="utf-8").replace("{{" + slot + "}}", "")
    with pytest.raises(module.Refused, match=f"no slot for {slot}"):
        module.fill_template(broken, SLOT_VALUES)


def test_a_template_with_a_slot_nothing_fills_is_refused():
    module = load_roles_module()
    broken = TEMPLATE.read_text(encoding="utf-8").replace("</main>", "{{footer}}\n</main>")
    with pytest.raises(module.Refused, match="no value for footer"):
        module.fill_template(broken, SLOT_VALUES)


def test_align_with_a_broken_template_is_refused_and_writes_nothing(team, tmp_path, monkeypatch, capsys):
    module = load_roles_module()
    broken = tmp_path / "alignment.html"
    broken.write_text(TEMPLATE.read_text(encoding="utf-8").replace("{{risks}}", ""), encoding="utf-8")
    folder = tmp_path / "item"
    folder.mkdir()
    for key in ("JSMD_CONFIG", "XDG_STATE_HOME", "HOME"):
        monkeypatch.setenv(key, team.env[key])
    for call in (["start", "ABC-12", "--level", "3"], ["done", "ABC-12", "scope"], ["done", "ABC-12", "plan"],
                 ["done", "ABC-12", "plan-review"]):
        assert module.main([*call, "--dir", str(folder)]) == 0
    monkeypatch.setattr(module, "TEMPLATE", broken)
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(json.dumps(PAGE).encode("utf-8"))))
    assert module.main(["align", "ABC-12", "--dir", str(folder)]) == 1
    assert "no slot for risks" in capsys.readouterr().err
    assert not (folder / "alignment.html").exists() and not (folder / "alignment.md").exists()


def test_help_names_align_and_options():
    text = run("--help").stdout
    assert "  align ITEM" in text and "  options " in text and "alignment_covers_pr" in text


# after the second review: <x>-review stages, the alignment gate, the covers object, and paired writes

HOSTILE = "</li><script>alert(1)</script> & \"q\" 'a'"
FULL_COVERS = {"push": {"branch": "team/ABC-12", "remote": "origin"}, "pr": {"base": "main"},
               "review": {"reviewers": ["reviewer-a"]}}


def plan_review_of(team, item="ABC-12", level=3):
    stages = [("done", "situate")] * (level >= 4) + [("done", "scope")]
    stages += [("done", "refine")] * (level >= 4)
    stages += [("gate", "refine", "--by", "user", "--who", who) for who in ("refine", "user")[:max(level - 3, 0)]]
    walk(team, item, ("start", "--level", level), *stages)
    if level == 5:
        competed_plan(team, item)
    return out(team("done", item, "plan"))


def test_check_refuses_a_review_stage_whose_stage_is_not_before_it(roles, copy):
    path = copy(lambda d: d["levels"]["2"]["stages"].insert(0, {"stage": "scope-review", "roles": ["plan_reviewer"]}))
    refused(roles("check", "--map", path),
            "roles: levels.2.stages.scope-review: reviews stage scope, which the level does not have before it")


def test_check_refuses_a_review_stage_whose_stage_the_level_lacks(roles, copy):
    path = copy(lambda d: d["levels"]["1"]["stages"].insert(0, {"stage": "scope-review", "roles": ["plan_reviewer"]}))
    refused(roles("check", "--map", path), "roles: levels.1.stages.scope-review: reviews stage scope")


def test_a_failed_plan_review_sends_the_plan_back_once_counted(team):
    step = plan_review_of(team)
    assert (step["stage"], step["sent_back"]) == ("plan-review", 0)
    found = out(team("done", "ABC-12", "plan-review", "--fail", "--note", "step 2 has no check"))
    assert (found["stage"], "sent_back" in found) == ("plan", False)
    state = state_of(team)
    assert [d["stage"] for d in state["done"]] == ["scope"] and state["sent_back"] == {"plan": 1}
    assert state["rounds"] == 0 and state["seq"] == 3
    assert state["log"][-1]["what"] == "plan-review failed: step 2 has no check"
    assert out(team("done", "ABC-12", "plan"))["sent_back"] == 1


def test_a_failed_plan_review_keeps_the_gates_before_the_plan(team):
    plan_review_of(team, level=5)
    out(team("done", "ABC-12", "plan-review", "--fail"))
    assert [g["after"] for g in state_of(team)["gates"]] == ["refine", "refine"]


def test_the_users_no_at_the_gate_does_not_count_as_a_plan_sent_back(team):
    at_alignment_gate(team)
    walk(team, "ABC-12", ("reopen", "plan", "--note", "the user wants a smaller plan"), ("done", "plan"))
    assert out(team("next", "ABC-12"))["sent_back"] == 0 and state_of(team)["sent_back"] == {}


def test_status_in_a_new_session_shows_how_often_a_stage_was_sent_back(team):
    plan_review_of(team)
    out(team("done", "ABC-12", "plan-review", "--fail"))
    assert out(team("status", "ABC-12"))["sent_back"] == {"plan": 1}


def test_a_run_of_the_review_stage_has_no_sent_back(team):
    found = walk(team, "ABC-12", ("start", "--level", 1), ("done", "build"))
    assert found["stage"] == "review" and "sent_back" not in found


def test_the_alignment_gate_of_each_level_of_the_shipped_map():
    module = load_roles_module()
    data = json.loads((MOD / "roles.json").read_text(encoding="utf-8"))
    found = {name: module.alignment_gate(level) for name, level in data["levels"].items()}
    assert found == {"1": None, "2": None, "3": ("plan-review", "user"), "4": ("plan-review", "user"),
                     "5": ("plan-review", "user")}


def test_only_the_alignment_gate_is_marked_alignment(team):
    step = walk(team, "ABC-12", ("start", "--level", 5), ("done", "situate"), ("done", "scope"), ("done", "refine"))
    assert (step["after"], step["who"], step["alignment"]) == ("refine", "refine", False)
    step = walk(team, "ABC-12", ("gate", "refine", "--by", "user", "--who", "refine"))
    assert (step["after"], step["who"], step["alignment"]) == ("refine", "user", False)
    walk(team, "ABC-12", ("gate", "refine", "--by", "user", "--who", "user"))
    competed_plan(team, "ABC-12")
    step = walk(team, "ABC-12", ("done", "plan"), ("done", "plan-review"))
    assert (step["after"], step["alignment"]) == ("plan-review", True)


@pytest.mark.parametrize("moment", ["before_any_gate", "at_the_gate_after_refine", "after_the_gate_passed",
                                    "at_the_gate_after_ship"])
def test_align_is_refused_unless_the_alignment_gate_waits(team, moment):
    if moment == "before_any_gate":
        out(team("start", "ABC-12", "--level", 3))
    elif moment == "at_the_gate_after_refine":
        walk(team, "ABC-12", ("start", "--level", 5), ("done", "situate"), ("done", "scope"), ("done", "refine"))
    else:
        at_alignment_gate(team)
        aligned(team, "ABC-12", PAGE)
        out(team("gate", "ABC-12", "plan-review", "--by", "user"))
        if moment == "at_the_gate_after_ship":
            assert walk(team, "ABC-12", ("done", "build"), ("done", "review"), ("done", "ship"))["after"] == "ship"
    folder = Path(state_file(team)).parent
    before = {name: (folder / name).read_bytes() for name in ("alignment.md", "alignment.html")
              if (folder / name).exists()}
    result = align(team, "ABC-12", {**PAGE, "summary": ["A page written at the wrong moment."]})
    assert result.returncode == 1 and b"only while the alignment gate waits" in result.stderr
    assert {name: (folder / name).read_bytes() for name in ("alignment.md", "alignment.html")
            if (folder / name).exists()} == before


def test_align_is_allowed_again_when_a_reopen_brings_the_gate_back(team):
    at_alignment_gate(team)
    aligned(team, "ABC-12", PAGE)
    out(team("gate", "ABC-12", "plan-review", "--by", "user"))
    step = walk(team, "ABC-12", ("reopen", "plan"), ("done", "plan"), ("done", "plan-review"))
    assert step["alignment"] is True
    found = aligned(team, "ABC-12", {**PAGE, "summary": ["The plan, smaller."]})
    assert "The plan, smaller." in Path(found["md"]).read_text(encoding="utf-8")


def test_a_reopen_that_brings_the_alignment_gate_back_forgets_the_page_and_its_covers(team, copy):
    path = covering_map(copy)
    at_alignment_gate(team, "ABC-12", "--map", path)
    covers = {"push": {"branch": "team/ABC-12", "remote": "origin"}}
    aligned(team, "ABC-12", {**PAGE, "covers": covers}, "--map", path)
    out(team("gate", "ABC-12", "plan-review", "--by", "user", "--map", path))
    assert state_of(team)["alignment"]["covers"] == covers
    out(team("done", "ABC-12", "build", "--map", path))
    assert state_of(team)["alignment"]["covers"] == covers, "a later stage keeps the page the yes was given to"
    out(team("reopen", "ABC-12", "plan", "--map", path))
    assert state_of(team)["alignment"] is None, "the gate is back: a yes given now is not a yes to that page"


def test_align_records_the_alignment_in_the_state(team, copy):
    path = covering_map(copy)
    assert out(team("start", "ABC-12", "--level", 3, "--map", path))["action"] == "run"
    assert state_of(team)["alignment"] is None
    walk(team, "ABC-12", ("done", "scope", "--map", path), ("done", "plan", "--map", path),
         ("done", "plan-review", "--map", path))
    aligned(team, "ABC-12", {**PAGE, "covers": {"push": {"branch": "b", "remote": "r"}}}, "--map", path)
    found = out(team("status", "ABC-12", "--map", path))["alignment"]
    assert set(found) == {"at", "covers", "level", "profile_hash"}
    assert found["covers"] == {"push": {"branch": "b", "remote": "r"}}
    assert (found["level"], found["profile_hash"]) == (3, None)


def test_align_takes_an_empty_covers_object_with_the_option_off(team):
    at_alignment_gate(team)
    assert aligned(team, "ABC-12", {**PAGE, "covers": {}})["covers"] == ["A yes covers nothing beyond going on."]


def test_align_lists_only_the_covers_given(team, copy):
    path = covering_map(copy)
    at_alignment_gate(team, "ABC-12", "--map", path)
    found = aligned(team, "ABC-12", {**PAGE, "covers": {"push": {"branch": "b", "remote": "r"}}}, "--map", path)
    assert found["covers"] == ["push the branch b to r, once the repository's tests pass on it"]


def test_align_takes_an_empty_validation(team):
    at_alignment_gate(team)
    found = aligned(team, "ABC-12", {**PAGE, "validation": []})
    assert "## How it will be validated\n\nnone\n" in Path(found["md"]).read_text(encoding="utf-8")


BAD_COVERS = {
    "a_list": (["push"], "covers must be an object"),
    "an_unknown_key": ({"merge": {}}, "covers: unknown key merge"),
    "an_unknown_inner_key": ({"push": {"branch": "b", "remote": "r", "force": "yes"}},
                             "covers.push: unknown key force"),
    "pr_without_push": ({"pr": {"base": "main"}}, "covers: pr needs push"),
    "review_without_pr": ({"push": {"branch": "b", "remote": "r"}, "review": {"reviewers": ["x"]}},
                          "covers: review needs pr"),
    "a_missing_name": ({"push": {"branch": "b"}}, "covers.push.remote is missing"),
    "a_blank_name": ({"push": {"branch": " ", "remote": "r"}}, "covers.push.branch: is blank"),
    "eleven_reviewers": (dict(FULL_COVERS, review={"reviewers": ["x"] * 11}), "must name 1 to 10 reviewers"),
    "no_reviewers": (dict(FULL_COVERS, review={"reviewers": []}), "must name 1 to 10 reviewers"),
    "a_201_character_name": ({"push": {"branch": "b" * 201, "remote": "r"}}, "has 201 characters; at most 200"),
    "a_name_on_two_lines": ({"push": {"branch": "b\nc", "remote": "r"}}, "must be one line"),
    "a_name_that_is_not_text": ({"pr": {"base": 3}, "push": {"branch": "b", "remote": "r"}},
                                "covers.pr.base: must be a string, not 3"),
    "a_reviewer_with_a_lone_surrogate": (dict(FULL_COVERS, review={"reviewers": ["\ud800"]}), "lone surrogate"),
    "push_not_an_object": ({"push": "origin"}, "covers.push must be an object with branch, remote"),
}


@pytest.mark.parametrize("name", BAD_COVERS)
def test_align_refuses_a_bad_covers_object_and_writes_nothing(team, copy, name):
    path = covering_map(copy)
    at_alignment_gate(team, "ABC-12", "--map", path)
    covers, error = BAD_COVERS[name]
    payload = json.dumps({**PAGE, "covers": covers}).encode("utf-8", "surrogatepass")
    result = align(team, "ABC-12", payload, "--map", path)
    assert result.returncode == 1 and error in result.stderr.decode("utf-8"), result.stderr
    assert not (Path(state_file(team)).parent / "alignment.md").exists() and state_of(team)["alignment"] is None


@pytest.mark.parametrize("entry", ["a\n", "a\r", "a\u2028b", "a\x0bb"])
def test_align_refuses_an_entry_with_any_line_break(team, entry):
    at_alignment_gate(team)
    result = align(team, "ABC-12", {**PAGE, "risks": [entry]})
    assert result.returncode == 1 and b"risks.0: must be one line, with no line break" in result.stderr


def test_align_escapes_a_hostile_string_everywhere_it_goes(team, copy):
    path = covering_map(copy)
    at_alignment_gate(team, "ABC-12", "--map", path)
    covers = {"push": {"branch": HOSTILE, "remote": HOSTILE}, "pr": {"base": HOSTILE},
              "review": {"reviewers": [HOSTILE]}}
    lists = {key: [HOSTILE] for key in ("summary", "decisions", "risks", "out", "validation")}
    found = aligned(team, "ABC-12", {**lists, "covers": covers}, "--map", path)
    page = Path(found["html"]).read_text(encoding="utf-8")
    escaped = html.escape(HOSTILE)
    assert HOSTILE not in page and "<script" not in page and "</li><script" not in page
    assert page.count(escaped) == 9
    sections = re.split(r"<h2>", page)
    assert all(escaped in part for part in sections[1:]) and escaped in sections[0].split("<h1>")[1]


def test_align_refuses_when_a_target_is_a_folder_and_writes_neither(team):
    step = at_alignment_gate(team)
    folder = Path(step["file"]).parent
    (folder / "alignment.html").mkdir()
    result = align(team, "ABC-12", PAGE)
    assert result.returncode == 1 and b"is a folder; nothing was written" in result.stderr
    assert not (folder / "alignment.md").exists() and state_of(team)["alignment"] is None


@pytest.mark.parametrize("earlier", [True, False])
def test_a_failed_second_rename_puts_the_first_file_back(team, tmp_path, monkeypatch, capsys, earlier):
    module = load_roles_module()
    folder = tmp_path / "item"
    folder.mkdir()
    for key in ("JSMD_CONFIG", "XDG_STATE_HOME", "HOME"):
        monkeypatch.setenv(key, team.env[key])
    for call in (["start", "ABC-12", "--level", "3"], ["done", "ABC-12", "scope"], ["done", "ABC-12", "plan"],
                 ["done", "ABC-12", "plan-review"]):
        assert module.main([*call, "--dir", str(folder)]) == 0

    def page(summary):
        monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(json.dumps({**PAGE, "summary": [summary]})
                                                                          .encode("utf-8"))))
    if earlier:
        page("The first page.")
        assert module.main(["align", "ABC-12", "--dir", str(folder)]) == 0
    before = {p.name: p.read_bytes() for p in folder.iterdir()}
    real_replace = os.replace

    def failing(source, target):
        if Path(target).name == "alignment.html":
            raise OSError("disk full")
        return real_replace(source, target)
    monkeypatch.setattr(module.os, "replace", failing)
    page("The second page.")
    assert module.main(["align", "ABC-12", "--dir", str(folder)]) == 1
    assert "disk full" in capsys.readouterr().err
    assert {p.name: p.read_bytes() for p in folder.iterdir()} == before


def test_the_plan_role_returns_signals_and_watch_still_asks_for_them():
    data = json.loads((MOD / "roles.json").read_text(encoding="utf-8"))
    assert "signals" in data["roles"]["plan"]["returns"]
    assert "{signals}" in (MOD / "prompts" / "watch.md").read_text(encoding="utf-8")


MORE_STATES = {
    "sent_back_a_list": ({"sent_back": ["plan"]}, "sent_back is not an object of stage names to counts"),
    "sent_back_zero": ({"sent_back": {"plan": 0}}, "sent_back.plan: 0 is not an integer of 1 or more"),
    "sent_back_text": ({"sent_back": {"plan": "1"}}, "sent_back.plan: 1 is not an integer of 1 or more"),
    "sent_back_missing": (None, "sent_back is missing"),
    "alignment_a_list": ({"alignment": []}, "alignment is neither null nor an object with at and covers"),
    "alignment_without_at": ({"alignment": {"covers": {}}}, "alignment is neither null nor an object"),
    "alignment_bad_covers": ({"alignment": {"at": "t", "covers": {"pr": {"base": "main"}}}},
                             "alignment.covers: pr needs push"),
    "alignment_missing": (None, "alignment is missing"),
    "hold_a_list": ({"hold": []}, "hold is neither null nor an object with stage, class and at"),
    "hold_class_base_moved": ({"hold": {"stage": "build", "class": "base-moved", "at": "2026-01-31T09:00:00Z"}},
                              "hold.class base-moved is not one of schema, limit, auth"),
    "hold_schema_without_role": ({"hold": {"stage": "build", "class": "schema", "at": "2026-01-31T09:00:00Z"}},
                                 "hold.role is needed with class schema, and only with it"),
    "hold_until_on_auth": ({"hold": {"stage": "build", "class": "auth", "at": "2026-01-31T09:00:00Z",
                                     "until": "2026-01-31T09:01:00Z"}}, "hold.until is only for class limit"),
    "hold_at_not_a_time": ({"hold": {"stage": "build", "class": "auth", "at": "soon"}},
                           "hold.at soon is not a time as 2026-01-31T09:00:00Z"),
    "strikes_zero": ({"strikes": {"schema:build:dev": 0}},
                     "strikes.schema:build:dev: 0 is not an integer of 1 or more"),
    "strikes_a_list": ({"strikes": []}, "strikes is not an object of failure counts"),
    "strikes_bad_key": ({"strikes": {"auth:build": 1}},
                        "strikes.auth:build is neither schema:<stage>:<role> nor limit:<stage>"),
}


@pytest.mark.parametrize("name", MORE_STATES)
def test_the_state_check_refuses_a_bad_sent_back_or_alignment(team, tmp_path, name):
    change, error = MORE_STATES[name]
    state = {**VALID, **(change or {})}
    if change is None:
        del state[name.removesuffix("_missing")]
    path = tmp_path / "pipeline.json"
    path.write_text(json.dumps(state), encoding="utf-8")
    before = path.read_bytes()
    refused(team("status", "ABC-12", "--dir", tmp_path), error)
    assert path.read_bytes() == before


def test_the_state_check_takes_a_recorded_alignment(team, tmp_path):
    state = {**VALID, "sent_back": {"plan": 2}, "alignment": {"at": "t", "covers": FULL_COVERS}}
    (tmp_path / "pipeline.json").write_text(json.dumps(state), encoding="utf-8")
    assert out(team("status", "ABC-12", "--dir", tmp_path))["alignment"]["covers"] == FULL_COVERS


# profiles: what differs from the map, per name, in mods.roles.settings.profiles

WORK = {"only_in": ["/srv/work"], "models": {"build": {"model": "m-build"}}, "tendencies": ["Keep each change small."]}


def with_profiles(settings, team, profiles, **more):
    """Rewrite the team fixture's settings file with these profiles, keeping its state_dir."""
    return settings({"mods": {"roles": {"settings": {"state_dir": str(team.state), "profiles": profiles, **more}}}})


def config_check(path):
    return subprocess.run([sys.executable, str(CONFIG), "--file", str(path), "check"], capture_output=True,
                          encoding="utf-8", timeout=20)


def shipped_map():
    return json.loads((MOD / "roles.json").read_text(encoding="utf-8"))


BAD_PROFILES = {  # profiles, what the schema names, what roles.py's own check says
    "profiles_a_list": ([], "/mods/roles/settings/profiles: expected object", "profiles: must be an object"),
    "bad_name": ({"Work": {}}, "/profiles/Work (name): does not match",
                 'profiles."Work": a name matches ^[a-z][a-z0-9-]{0,23}$ and is not default'),
    "name_too_long": ({"a" * 25: {}}, f"/profiles/{'a' * 25} (name)", "a name matches"),
    "default_as_name": ({"default": {}}, "/profiles/default (name)", "profiles.default: a name matches"),
    "profile_a_list": ({"work": []}, "/profiles/work: expected object", "profiles.work: must be an object"),
    "unknown_key": ({"work": {"colour": "red"}}, "/profiles/work: unknown key colour",
                    "profiles.work: unknown key colour"),
    "unknown_group": ({"work": {"models": {"ship": {}}}}, "/profiles/work/models: unknown key ship",
                      "profiles.work.models: unknown group ship"),
    "model_entry_a_string": ({"work": {"models": {"build": "m"}}}, "/profiles/work/models/build: expected object",
                             "profiles.work.models.build: must be an object"),
    "model_a_number": ({"work": {"models": {"build": {"model": 4}}}}, "/models/build/model: expected string",
                       "profiles.work.models.build.model: must be a string, not 4"),
    "effort_blank": ({"work": {"models": {"review": {"effort": " "}}}}, "/models/review/effort: does not match",
                     "profiles.work.models.review.effort: is blank"),
    "tendency_with_a_line_break": ({"work": {"tendencies": ["one\ntwo"]}}, "/tendencies/0: does not match",
                                   "profiles.work.tendencies.0: must be one line"),
    "tendency_301_characters": ({"work": {"tendencies": ["x" * 301]}}, "/tendencies/0: does not match",
                                "profiles.work.tendencies.0: has 301 characters; at most 300"),
    "no_tendency": ({"work": {"tendencies": []}}, "/tendencies: must not be empty",
                    "profiles.work.tendencies: must be a list of 1 to 10 lines"),
    "stops_unknown": ({"work": {"stops": "never"}}, "/profiles/work/stops: must be one of",
                      "profiles.work.stops: must be map or alignment-and-delivery or delivery"),
    "review_rounds_6": ({"work": {"review_rounds": 6}}, "/profiles/work/review_rounds: must be one of",
                        "profiles.work.review_rounds: must be an integer from 0 to 5, not 6"),
    "review_rounds_true": ({"work": {"review_rounds": True}}, "/profiles/work/review_rounds: expected integer",
                           "must be an integer from 0 to 5, not true"),
    "after_last_round_unknown": ({"work": {"after_last_round": "retry"}}, "/after_last_round: must be one of",
                                 "profiles.work.after_last_round: must be ask-user or stop"),
    "plan_review_text": ({"work": {"plan_review": "no"}}, "/profiles/work/plan_review: expected boolean",
                         "profiles.work.plan_review: must be true or false"),
    "parallel_a_number": ({"work": {"parallel": 1}}, "/profiles/work/parallel: expected boolean",
                          "profiles.work.parallel: must be true or false"),
    "max_parallel_11": ({"work": {"max_parallel": 11}}, "/profiles/work/max_parallel: must be one of",
                        "profiles.work.max_parallel: must be an integer from 1 to 10, not 11"),
    "max_parallel_0": ({"work": {"max_parallel": 0}}, "/profiles/work/max_parallel: must be one of",
                       "must be an integer from 1 to 10, not 0"),
    "relative_only_in": ({"work": {"only_in": ["work/repo"]}}, "/profiles/work/only_in/0: does not match",
                         "profiles.work.only_in: entry 0 (work/repo) must be an absolute or ~/ folder"),
    "only_in_a_string": ({"work": {"only_in": "/srv"}}, "/profiles/work/only_in: expected array",
                         "profiles.work.only_in: must be a list of folders"),
}


@pytest.mark.parametrize("name", BAD_PROFILES)
def test_the_settings_schema_refuses_a_bad_profile_and_roles_stops_on_it(settings, team, name):
    profiles, schema_error, _ = BAD_PROFILES[name]
    result = config_check(with_profiles(settings, team, profiles))
    assert result.returncode == 1 and schema_error in result.stderr, result.stderr
    found = team("check")
    assert found.returncode == 1 and "the settings could not be read" in found.stderr
    assert "Traceback" not in found.stderr


@pytest.mark.parametrize("name", BAD_PROFILES)
def test_roles_check_refuses_a_bad_profile_without_the_schema(name):
    profiles, _, error = BAD_PROFILES[name]
    errors = load_roles_module().profiles_problems(profiles, shipped_map(), MOD)
    assert [line for line in errors if error in line], errors


def test_check_refuses_eleven_tendencies_which_the_schema_cannot_count(settings, team):
    path = with_profiles(settings, team, {"work": {"tendencies": [f"Line {n}." for n in range(11)]}})
    assert config_check(path).returncode == 0
    refused(team("check"), "roles: profiles.work.tendencies: must be a list of 1 to 10 lines")
    refused(team("list", "--level", 1, "--profile", "work"), "roles: profiles.work.tendencies")


@pytest.mark.skipif(os.name != "posix", reason="a backslash is a separator on Windows")
def test_check_refuses_an_only_in_that_home_expansion_cannot_use(settings, team):
    path = with_profiles(settings, team, {"work": {"only_in": ["~\\work"]}})
    assert config_check(path).returncode == 0
    refused(team("check"), "roles: profiles.work.only_in: entry 0 (~\\work) must be an absolute or ~/ folder")
    found = out(team("profile", "pick", "--cwd", team.state.parent))
    assert [entry["name"] for entry in found["broken"]] == ["work"] and found["choices"] == ["default"]
    assert found["broken"][0]["errors"][0].startswith("profiles.work.only_in: entry 0")


def test_check_refuses_a_profile_that_breaks_a_rule_of_the_map_and_names_it(settings, team, copy):
    path = copy(set_in("levels", "3", "gates", value=[{"after": "plan-review", "who": "plan_reviewer"},
                                                      {"after": "ship", "who": "user"}]))
    with_profiles(settings, team, {"lean": {"plan_review": False}, "work": {}})
    error = "roles: profiles.lean: levels.3.gates.0.who: plan_reviewer runs in no stage of level 3"
    refused(team("check", "--map", path), error)
    refused(team("list", "--level", 1, "--map", path, "--profile", "lean"), error)
    assert out(team("list", "--level", 1, "--map", path, "--profile", "work"))["profile"] == "work"


def test_check_says_ok_and_names_the_profiles(settings, team):
    with_profiles(settings, team, {"work": WORK, "home": {}})
    result = team("check")
    assert result.returncode == 0 and result.stdout.strip().endswith(", profiles home, work"), result.stderr


def test_profile_list_show_and_pick_with_no_profile(team):
    assert out(team("profile", "list")) == {"profiles": [], "default": True}
    assert out(team("profile", "pick", "--cwd", team.state.parent)) == {"pick": None, "matches": [],
                                                                       "choices": ["default"], "broken": []}
    shown_default = out(team("profile", "show", "default"))
    assert (shown_default["name"], shown_default["profile"]) == ("default", {})
    assert shown_default["levels"] == [out(team("list", "--level", n, "--profile", "default")) for n in range(1, 6)]


def test_profile_list_prints_names_sorted_with_their_folders(settings, team):
    with_profiles(settings, team, {"work": WORK, "home": {}})
    assert out(team("profile", "list")) == {"profiles": [{"name": "home", "only_in": []},
                                                         {"name": "work", "only_in": ["/srv/work"]}],
                                            "default": True}


def test_profile_show_prints_it_as_stored_and_every_level_with_it(settings, team):
    with_profiles(settings, team, {"work": {**WORK, "stops": "delivery"}})
    found = out(team("profile", "show", "work"))
    assert found["name"] == "work" and found["profile"] == {**WORK, "stops": "delivery"}
    assert found["levels"] == [out(team("list", "--level", n, "--profile", "work")) for n in range(1, 6)]
    assert found["levels"][4]["gates"] == [{"after": "refine", "who": "refine", "alignment": False},
                                          {"after": "ship", "who": "user", "alignment": False}]


def test_profile_show_refuses_an_unknown_name_listing_the_names(settings, team):
    with_profiles(settings, team, {"work": WORK, "home": {}})
    refused(team("profile", "show", "office"), "roles: no profile office; the profiles: default, home, work")


@pytest.fixture
def folders(tmp_path):
    for part in ("repos/one/src", "repos/one-more", "repos/two"):
        (tmp_path / part).mkdir(parents=True)
    return tmp_path / "repos"


def test_profile_pick_takes_the_one_match_and_a_folder_below_it(settings, team, folders):
    with_profiles(settings, team, {"work": {"only_in": [str(folders / "one")]}, "home": {}})
    for cwd in (folders / "one", folders / "one" / "src"):
        assert out(team("profile", "pick", "--cwd", cwd)) == {"pick": "work", "matches": ["work"],
                                                              "choices": ["default", "home", "work"], "broken": []}
    assert out(team("profile", "pick", "--cwd", folders / "one-more"))["matches"] == []
    assert out(team("profile", "pick", "--cwd", folders))["pick"] is None


def test_profile_pick_with_nested_matches_takes_the_deepest_folder(settings, team, folders):
    with_profiles(settings, team, {"work": {"only_in": [str(folders)]}, "team": {"only_in": [str(folders / "one")]}})
    found = out(team("profile", "pick", "--cwd", folders / "one" / "src"))
    assert (found["pick"], found["matches"]) == ("team", ["team", "work"])
    assert out(team("profile", "pick", "--cwd", folders / "two"))["pick"] == "work"


def test_profile_pick_with_two_matches_at_the_same_depth_picks_none(settings, team, folders):
    with_profiles(settings, team, {"work": {"only_in": [str(folders / "one")]},
                                   "team": {"only_in": ["/srv", str(folders / "one")]}})
    found = out(team("profile", "pick", "--cwd", folders / "one" / "src"))
    assert (found["pick"], found["matches"]) == (None, ["team", "work"])


def test_profile_pick_expands_home_and_defaults_to_the_current_folder(settings, team):
    home = Path(team.env["HOME"])
    (home / "code" / "app").mkdir(parents=True)
    with_profiles(settings, team, {"personal": {"only_in": ["~/code"]}})
    result = subprocess.run([sys.executable, str(SCRIPT), "profile", "pick"], capture_output=True, encoding="utf-8",
                            env=team.env, cwd=home / "code" / "app", timeout=20)
    assert out(result)["pick"] == "personal"


@pytest.mark.skipif(os.name != "posix", reason="needs a symbolic link")
def test_profile_pick_compares_folders_with_links_resolved(settings, team, folders):
    (folders / "link").symlink_to(folders / "one")
    with_profiles(settings, team, {"work": {"only_in": [str(folders / "link")]}})
    assert out(team("profile", "pick", "--cwd", folders / "one" / "src"))["pick"] == "work"


def test_list_without_profile_prints_the_parallel_defaults_but_no_profile_name(settings, team):
    with_profiles(settings, team, {"work": WORK})
    one, every = out(team("list", "--level", 1)), out(team("list"))
    assert "profile" not in one and "profile" not in every
    assert (one["parallel"], one["max_parallel"]) == (every["parallel"], every["max_parallel"]) == (True, 3)


def test_list_with_a_profile_prints_its_name_and_parallel_or_the_defaults(settings, team):
    with_profiles(settings, team, {"work": {"parallel": False, "max_parallel": 5}, "home": {}})
    one = out(team("list", "--level", 1, "--profile", "work"))
    assert (one["profile"], one["parallel"], one["max_parallel"]) == ("work", False, 5)
    every = out(team("list", "--profile", "home"))
    assert (every["profile"], every["parallel"], every["max_parallel"]) == ("home", True, 3)
    assert len(every["levels"]) == 5
    assert out(team("list", "--level", 1, "--profile", "default"))["profile"] == "default"


def test_list_refuses_an_unknown_profile(settings, team):
    with_profiles(settings, team, {"work": WORK})
    refused(team("list", "--level", 1, "--profile", "office"), "no profile office; the profiles: default, work")


GROUP_OF_STAGE = {"situate": "plan", "scope": "plan", "refine": "plan", "plan": "plan", "plan-review": "plan",
                  "build": "build",
                  "review": "review", "ship": "delivery", "watch": "delivery", "close": "delivery"}
MODELS = {"plan": {"model": "m-plan", "effort": "low"}, "build": {"model": "m-build"},
          "review": {"effort": "high"}, "delivery": {"model": "m-ship", "effort": "medium"}}


def test_each_group_of_models_reaches_its_stages_with_source_profile(settings, team):
    with_profiles(settings, team, {"work": {"models": MODELS}})
    for stage in out(team("list", "--level", 4, "--profile", "work"))["stages"]:
        given = MODELS[GROUP_OF_STAGE[stage["stage"]]]
        for row in stage["roles"]:
            assert {key: row[key] for key in ("model", "effort")} == {key: given.get(key) for key in
                                                                      ("model", "effort")}, stage["stage"]
            assert row["source"] == {key: "profile" if key in given else None for key in ("model", "effort")}


def test_a_group_the_profile_leaves_out_keeps_the_map_and_dispatch(settings, team):
    settings({"dispatch": {"standard": {"model": "d-model", "effort": "d-effort"}},
              "mods": {"roles": {"settings": {"state_dir": str(team.state),
                                              "profiles": {"work": {"models": {"build": {"effort": "max"}}}}}}}})
    stages = {s["stage"]: s["roles"][0] for s in out(team("list", "--level", 3, "--profile", "work"))["stages"]}
    assert (stages["build"]["model"], stages["build"]["effort"]) == ("d-model", "max")
    assert stages["build"]["source"] == {"model": "dispatch", "effort": "profile"}
    assert stages["scope"]["source"] == {"model": "dispatch", "effort": "dispatch"}


def test_brief_takes_the_group_model_and_adds_the_tendencies_before_the_writes(settings, team):
    tendencies = ["Keep each change small.", "Write the failing test first."]
    with_profiles(settings, team, {"work": {"models": MODELS, "tendencies": tendencies}})
    found = out(team("brief", "dev", "--level", 3, "--item", "ABC-12", *DEV_VARS, "--profile", "work"))
    assert (found["model"], found["source"]["model"]) == ("m-build", "profile")
    block = "Standing guidance from the user, for every role:\n- Keep each change small.\n- Write the failing test first."
    assert f"\n\n{block}\n\nYou may write: " in found["prompt"]
    reviewer = out(team("brief", "reviewer", "--level", 3, "--item", "ABC-12", *VARS, "--var", "diff=a..b",
                        "--profile", "work"))
    assert f"\n\n{block}\n\nRead only: change nothing." in reviewer["prompt"] and reviewer["effort"] == "high"


def test_brief_without_tendencies_adds_no_guidance(settings, team):
    with_profiles(settings, team, {"work": {"models": MODELS}})
    for extra in ((), ("--profile", "work"), ("--profile", "default")):
        found = out(team("brief", "dev", "--level", 1, "--item", "ABC-12", *DEV_VARS, *extra))
        assert "Standing guidance" not in found["prompt"]


@pytest.mark.parametrize("stops, level, kept", [
    ("alignment-and-delivery", 3, [("plan-review", "user"), ("ship", "user")]),
    ("alignment-and-delivery", 5, [("refine", "refine"), ("plan-review", "user"), ("ship", "user")]),
    ("delivery", 3, [("ship", "user")]),
    ("delivery", 5, [("refine", "refine"), ("ship", "user")]),
    ("map", 5, [("refine", "refine"), ("refine", "user"), ("plan-review", "user"), ("review", "user"),
                ("ship", "user")]),
])
def test_stops_keep_only_the_gates_they_name(settings, team, stops, level, kept):
    with_profiles(settings, team, {"work": {"stops": stops}})
    gates = out(team("list", "--level", level, "--profile", "work"))["gates"]
    assert [(gate["after"], gate["who"]) for gate in gates] == kept


def test_stops_never_remove_a_gate_a_role_passes(settings, team, copy):
    path = copy(lambda d: d["levels"]["5"]["gates"].insert(0, {"after": "review", "who": "qa"}))
    with_profiles(settings, team, {"work": {"stops": "delivery"}})
    gates = out(team("list", "--level", 5, "--profile", "work", "--map", path))["gates"]
    assert gates == [{"after": "review", "who": "qa", "alignment": False},
                     {"after": "refine", "who": "refine", "alignment": False},
                     {"after": "ship", "who": "user", "alignment": False}]


def test_with_stops_delivery_no_gate_is_marked_alignment(settings, team):
    with_profiles(settings, team, {"work": {"stops": "delivery"}})
    found = walk(team, "ABC-12", ("start", "--level", 3, "--profile", "work"), ("done", "scope"), ("done", "plan"),
                 ("done", "plan-review"))
    assert (found["action"], found["stage"]) == ("run", "build")


def test_review_rounds_and_after_last_round_apply_to_every_level(settings, team):
    with_profiles(settings, team, {"work": {"review_rounds": 0, "after_last_round": "stop"}})
    levels = out(team("list", "--profile", "work"))["levels"]
    assert {(level["review_rounds"], level["after_last_round"]) for level in levels} == {(0, "stop")}
    found = walk(team, "ABC-12", ("start", "--level", 1, "--profile", "work"), ("done", "build"),
                 ("done", "review", "--fail"))
    assert (found["action"], found["review_rounds"], found["after_last_round"]) == ("rounds-exhausted", 0, "stop")


def test_plan_review_off_walks_level_3_from_plan_to_the_gate_to_build(settings, team):
    with_profiles(settings, team, {"lean": {"plan_review": False}})
    level = out(team("list", "--level", 3, "--profile", "lean"))
    assert [s["stage"] for s in level["stages"]] == ["scope", "plan", "build", "review", "ship"]
    assert level["gates"] == [{"after": "plan", "who": "user", "alignment": True},
                              {"after": "ship", "who": "user", "alignment": False}]
    found = walk(team, "ABC-12", ("start", "--level", 3, "--profile", "lean"), ("done", "scope"), ("done", "plan"))
    assert (found["action"], found["after"], found["who"], found["alignment"]) == ("gate", "plan", "user", True)
    found = out(team("gate", "ABC-12", "plan", "--by", "user"))
    assert (found["action"], found["stage"]) == ("run", "build")


def test_plan_review_off_keeps_one_gate_where_a_moved_gate_meets_the_same_one(settings, team, copy):
    path = copy(lambda d: d["levels"]["3"]["gates"].insert(0, {"after": "plan", "who": "user"}))
    with_profiles(settings, team, {"lean": {"plan_review": False}})
    gates = out(team("list", "--level", 3, "--profile", "lean", "--map", path))["gates"]
    assert gates == [{"after": "plan", "who": "user", "alignment": True},
                     {"after": "ship", "who": "user", "alignment": False}]


def test_plan_review_on_keeps_the_map(settings, team):
    with_profiles(settings, team, {"work": {"plan_review": True}})
    assert out(team("list", "--level", 4, "--profile", "work")) == {
        **out(team("list", "--level", 4)), "profile": "work", "parallel": True, "max_parallel": 3}


def test_alignment_covers_pr_of_the_profile_lets_align_take_covers(settings, team):
    with_profiles(settings, team, {"covers": {"alignment_covers_pr": True}})
    assert out(team("list", "--level", 3, "--profile", "covers"))["options"] == {"alignment_covers_pr": True}
    at_alignment_gate(team, "ABC-12", "--profile", "covers")
    assert len(aligned(team, "ABC-12", {**PAGE, "covers": FULL_COVERS})["covers"]) == 3


def test_alignment_covers_pr_off_in_the_profile_wins_over_the_map(settings, team, copy):
    path = covering_map(copy)
    with_profiles(settings, team, {"plain": {"alignment_covers_pr": False}})
    at_alignment_gate(team, "ABC-12", "--profile", "plain", "--map", path)
    result = align(team, "ABC-12", {**PAGE, "covers": FULL_COVERS}, "--map", path)
    assert result.returncode == 1 and b"alignment_covers_pr is off" in result.stderr


def test_start_records_the_profile_and_next_uses_it(settings, team):
    with_profiles(settings, team, {"work": {"models": MODELS}})
    found = out(team("start", "ABC-12", "--level", 1, "--profile", "work"))
    assert (found["roles"][0]["model"], found["roles"][0]["source"]["model"]) == ("m-build", "profile")
    state = state_of(team)
    assert state["profile"] == "work" and state["log"][0]["what"] == "started at level 1, profile work"
    assert out(team("next", "ABC-12")) == found
    assert out(team("status", "ABC-12"))["profile"] == "work"


def test_start_without_a_profile_or_with_default_records_null(settings, team):
    with_profiles(settings, team, {"work": WORK})
    out(team("start", "ABC-1", "--level", 1))
    out(team("start", "ABC-2", "--level", 1, "--profile", "default"))
    assert state_of(team, "ABC-1")["profile"] is None and state_of(team, "ABC-2")["profile"] is None


def test_start_refuses_an_unknown_profile_and_makes_nothing(settings, team):
    with_profiles(settings, team, {"work": WORK})
    refused(team("start", "ABC-12", "--level", 1, "--profile", "office"), "no profile office")
    assert not team.state.exists()


def test_a_profile_edited_between_two_next_calls_is_followed(settings, team):
    with_profiles(settings, team, {"work": {"models": {"build": {"model": "m-one"}}}})
    assert out(team("start", "ABC-12", "--level", 1, "--profile", "work"))["roles"][0]["model"] == "m-one"
    with_profiles(settings, team, {"work": {"models": {"build": {"model": "m-two"}}, "review_rounds": 4}})
    found = out(team("next", "ABC-12"))
    assert (found["roles"][0]["model"], found["review_rounds"]) == ("m-two", 4)


def test_a_profile_deleted_from_the_settings_is_refused_naming_it(settings, team):
    with_profiles(settings, team, {"work": WORK, "home": {}})
    out(team("start", "ABC-12", "--level", 1, "--profile", "work"))
    with_profiles(settings, team, {"home": {}})
    error = "ABC-12 runs with profile work, which the settings no longer have; the profiles: default, home"
    for command in (("next",), ("status",), ("done", "build"), ("gate", "build", "--by", "user")):
        refused(team(command[0], "ABC-12", *command[1:]), error)


def test_a_profile_that_differs_from_the_state_is_refused(settings, team):
    with_profiles(settings, team, {"work": WORK, "home": {}})
    out(team("start", "ABC-12", "--level", 1, "--profile", "work"))
    refused(team("next", "ABC-12", "--profile", "home"), "ABC-12 runs with profile work, not home")
    refused(team("done", "ABC-12", "build", "--profile", "default"), "runs with profile work, not default")
    before = state_of(team)
    assert out(team("done", "ABC-12", "build", "--profile", "work"))["stage"] == "review"
    assert len(state_of(team)["done"]) == len(before["done"]) + 1
    out(team("start", "ABC-13", "--level", 1))
    refused(team("next", "ABC-13", "--profile", "work"), "ABC-13 runs with profile default, not work")
    assert out(team("next", "ABC-13", "--profile", "default"))["stage"] == "build"


def test_relevel_to_another_level_forgets_the_alignment_page(team):
    at_alignment_gate(team)
    aligned(team, "ABC-12", PAGE)
    assert state_of(team)["alignment"] is not None
    out(team("relevel", "ABC-12", "--level", 4))
    assert state_of(team)["alignment"] is None
    assert state_of(team)["log"][-1]["what"] == "alignment page forgotten: the level or the profile changed"


def test_relevel_profile_changes_the_items_profile_and_logs_it(settings, team):
    with_profiles(settings, team, {"work": {"models": {"build": {"model": "m-work"}}},
                                   "home": {"models": {"build": {"model": "m-home"}}}})
    out(team("start", "ABC-12", "--level", 1, "--profile", "work"))
    found = out(team("relevel", "ABC-12", "--profile", "home"))
    assert found["roles"][0]["model"] == "m-home" and out(team("next", "ABC-12"))["roles"][0]["model"] == "m-home"
    state = state_of(team)
    assert state["profile"] == "home" and state["log"][-1]["what"] == "profile work to home"
    out(team("relevel", "ABC-12", "--profile", "default"))
    assert state_of(team)["profile"] is None and state_of(team)["log"][-1]["what"] == "profile home to default"
    refused(team("relevel", "ABC-12", "--profile", "office"), "no profile office")


def test_relevel_profile_moves_an_item_off_a_deleted_profile(settings, team):
    with_profiles(settings, team, {"work": WORK})
    out(team("start", "ABC-12", "--level", 1, "--profile", "work"))
    with_profiles(settings, team, {})
    refused(team("next", "ABC-12"), "runs with profile work, which the settings no longer have")
    assert out(team("relevel", "ABC-12", "--profile", "default"))["stage"] == "build"


PROFILE_STATES = {
    "profile_default": ({"profile": "default"}, "profile default is neither null nor a profile name"),
    "profile_a_number": ({"profile": 3}, "profile 3 is neither null nor a profile name"),
    "profile_bad_name": ({"profile": "Bad Name"}, "profile Bad Name is neither null nor a profile name"),
}


@pytest.mark.parametrize("name", PROFILE_STATES)
def test_the_state_check_refuses_a_bad_profile(team, tmp_path, name):
    change, error = PROFILE_STATES[name]
    state = {**VALID, **change}
    path = tmp_path / "pipeline.json"
    path.write_text(json.dumps(state), encoding="utf-8")
    before = path.read_bytes()
    refused(team("status", "ABC-12", "--dir", tmp_path), error)
    assert path.read_bytes() == before


def test_help_names_profile_the_profile_option_and_every_key():
    text = run("--help").stdout
    assert all(part in text for part in ("  profile list", "  profile show NAME", "  profile pick", "--profile NAME",
                                         "Standing guidance from the user, for every role:"))
    keys = ("only_in", "models", "tendencies", "stops", "review_rounds", "after_last_round", "plan_review",
            "alignment_covers_pr", "parallel", "max_parallel", "alignment-and-delivery", "delivery")
    assert [key for key in keys if key not in text[text.index("Profiles:"):]] == []


# no settings shape makes roles.py print a traceback

JUNK = [None, True, False, 0, -1, 11, 2.5, float("nan"), "", " ", "x", "map", "a\nb", " ", "\0", "~x", "~\\x",
        "/ok", "x" * 400, [], [None], ["/ok", "/ok"], [[]], ["x"] * 11, {}, {"model": None}, {"x": 1},
        {"build": {"model": []}}]


def junk_shapes():
    """Every junk value at every position of a profiles object."""
    for junk in JUNK:
        yield junk
        yield {"work": junk}
        for key in ("only_in", "models", "tendencies", "stops", "review_rounds", "after_last_round", "plan_review",
                    "alignment_covers_pr", "parallel", "max_parallel", "unknown"):
            yield {"work": {key: junk}}
        for group in ("plan", "build", "review", "delivery", "ship"):
            yield {"work": {"models": {group: junk}}}
            yield {"work": {"models": {group: {"model": junk, "effort": junk}}}}
        yield {"work": {"tendencies": [junk]}, "x" * 30: {}}
        yield {"work": {"only_in": [junk]}}


def test_the_profile_check_refuses_every_junk_shape_the_schema_refuses_and_never_raises(tmp_path, monkeypatch):
    import config
    monkeypatch.setenv("HOME", str(tmp_path))
    module, data = load_roles_module(), shipped_map()
    schema = json.loads((MOD / "settings.schema.json").read_text(encoding="utf-8"))
    for shape in junk_shapes():
        errors = module.profiles_problems(shape, data, MOD)
        assert isinstance(errors, list) and all(isinstance(line, str) for line in errors), shape
        if config.validate({"profiles": shape}, schema, schema):
            assert errors, shape


NASTY_SETTINGS = {
    "nested_too_deep": '{"version": 1, "mods": {"roles": {"settings": {"profiles": {"work": {"models": '
                       + "[" * 100000 + "]" * 100000 + "}}}}}}",
    "profiles_a_list": {"profiles": [{"work": {}}]},
    "a_line_separator_in_a_tendency": {"profiles": {"work": {"tendencies": ["a b"]}}},
    "a_name_with_a_newline": {"profiles": {"work\n": {}}},
    "a_huge_max_parallel": '{"version": 1, "mods": {"roles": {"settings": {"profiles": {"work": '
                           '{"max_parallel": 1e309}}}}}}',
    "an_only_in_home_cannot_expand": {"profiles": {"work": {"only_in": ["~\\x"]}}},
    "models_holding_null": {"profiles": {"work": {"models": None}}},
}


@pytest.mark.parametrize("name", NASTY_SETTINGS)
@pytest.mark.parametrize("command", [("check",), ("list", "--profile", "work"), ("profile", "pick", "--cwd", "/"),
                                     ("next", "ABC-12")])
def test_a_nasty_settings_shape_is_refused_without_a_traceback(settings, team, name, command):
    given = NASTY_SETTINGS[name]
    if isinstance(given, str):
        settings.path.write_text(given, encoding="utf-8")
    else:
        with_profiles(settings, team, given["profiles"])
    result = team(*command)
    if command[0] == "profile" and result.returncode == 0:  # pick leaves a broken profile out instead of refusing
        found = json.loads(result.stdout)
        assert found["broken"] and found["choices"] == ["default"] and result.stderr == "", result.stderr
        return
    assert result.returncode == 1 and result.stderr.startswith("roles: ") and "Traceback" not in result.stderr, (
        result.stderr[-2000:])


# round 1 of fixes to profiles: old states, stale pages, brief, pick, check, try, and the go run record

def test_a_state_written_before_profiles_reads_as_default_and_runs(team, tmp_path):
    state = {key: value for key, value in VALID.items() if key != "profile"}
    path = tmp_path / "pipeline.json"
    path.write_text(json.dumps(state), encoding="utf-8")
    assert out(team("status", "ABC-12", "--dir", tmp_path))["profile"] is None
    assert out(team("next", "ABC-12", "--dir", tmp_path))["stage"] == "plan-review"
    found = out(team("done", "ABC-12", "plan-review", "--dir", tmp_path))
    assert (found["action"], found["after"]) == ("gate", "plan-review")
    assert json.loads(path.read_text(encoding="utf-8"))["profile"] is None


def stored(team, item="ABC-12"):
    """The item's state as the file holds it, read without running a command."""
    return json.loads(next(team.state.glob(f"items/{item}-*/pipeline.json")).read_text(encoding="utf-8"))


def test_a_profile_changed_to_stops_delivery_forgets_the_page_and_its_covers(settings, team):
    with_profiles(settings, team, {"fast": {"stops": "alignment-and-delivery", "alignment_covers_pr": True}})
    at_alignment_gate(team, "ABC-12", "--profile", "fast")
    aligned(team, "ABC-12", {**PAGE, "covers": FULL_COVERS})
    page = stored(team)["alignment"]
    assert page["covers"] == FULL_COVERS and page["level"] == 3 and re.fullmatch(r"[0-9a-f]{64}", page["profile_hash"])
    with_profiles(settings, team, {"fast": {"stops": "delivery"}})
    status = out(team("status", "ABC-12"))
    assert status["alignment"] is None and stored(team)["alignment"] is None
    assert status["log"][-1]["what"] == "alignment page forgotten: the profile changed"
    assert (status["next"]["action"], status["next"]["stage"]) == ("run", "build")


def test_status_read_only_leaves_a_stale_alignment_page_on_disk(settings, team):
    with_profiles(settings, team, {"fast": {"stops": "alignment-and-delivery", "alignment_covers_pr": True}})
    at_alignment_gate(team, "ABC-12", "--profile", "fast")
    aligned(team, "ABC-12", {**PAGE, "covers": FULL_COVERS})
    with_profiles(settings, team, {"fast": {"stops": "delivery"}})
    path = next(team.state.glob("items/ABC-12-*/pipeline.json"))
    (path.parent / ".pipeline.lock").unlink()
    before, names = path.read_bytes(), sorted(p.name for p in path.parent.iterdir())
    status = out(team("status", "ABC-12", "--read-only"))
    assert status["alignment"] is None
    assert status["log"][-1]["what"] == "alignment page forgotten: the profile changed"
    assert (status["next"]["action"], status["next"]["stage"]) == ("run", "build")
    assert path.read_bytes() == before and sorted(p.name for p in path.parent.iterdir()) == names
    assert not (path.parent / ".pipeline.lock").exists()
    assert out(team("status", "ABC-12"))["alignment"] is None and stored(team)["alignment"] is None


def test_status_read_only_of_a_fresh_page_equals_status(team):
    at_alignment_gate(team)
    aligned(team, "ABC-12", PAGE)
    assert out(team("status", "ABC-12", "--read-only")) == out(team("status", "ABC-12"))


def test_status_read_only_of_an_item_with_no_pipeline_makes_nothing(team):
    found = out(team("status", "XYZ-9", "--read-only"))
    assert found["started"] is False and not list(team.state.glob("items/XYZ-9-*"))


def test_tendencies_edited_while_the_page_waits_forget_the_page(settings, team):
    with_profiles(settings, team, {"work": {"tendencies": ["Keep each change small."]}})
    at_alignment_gate(team, "ABC-12", "--profile", "work")
    aligned(team, "ABC-12", PAGE)
    out(team("next", "ABC-12"))
    assert stored(team)["alignment"] is not None
    with_profiles(settings, team, {"work": {"tendencies": ["Keep each change small.", "Name every risk."]}})
    found = out(team("next", "ABC-12"))
    assert (found["action"], found["alignment"]) == ("gate", True)
    state = stored(team)
    assert state["alignment"] is None and state["log"][-1]["what"] == "alignment page forgotten: the profile changed"


def test_a_map_that_drops_the_alignment_gate_forgets_the_page(team, copy):
    at_alignment_gate(team)
    aligned(team, "ABC-12", PAGE)
    path = copy(lambda d: d["levels"]["3"].update(gates=[{"after": "ship", "who": "user"}]))
    assert out(team("next", "ABC-12", "--map", path))["stage"] == "build"
    state = stored(team)
    assert state["alignment"] is None and state["log"][-1]["what"] == "alignment page forgotten: the gate is gone"


def test_a_page_whose_gate_was_passed_after_it_is_kept(team):
    at_alignment_gate(team)
    aligned(team, "ABC-12", PAGE)
    out(team("gate", "ABC-12", "plan-review", "--by", "user"))
    assert out(team("status", "ABC-12"))["alignment"] is not None
    assert out(team("done", "ABC-12", "build"))["stage"] == "review" and stored(team)["alignment"] is not None


def test_brief_uses_the_profile_the_items_state_records(settings, team, tmp_path):
    with_profiles(settings, team, {"work": {"tendencies": ["Keep each change small."]}, "home": {}})
    out(team("start", "ABC-12", "--level", 1, "--profile", "work"))
    brief = ("brief", "dev", "--level", 1, *DEV_VARS, "--item")
    assert "Keep each change small." in out(team(*brief, "ABC-12"))["prompt"]
    refused(team(*brief, "ABC-12", "--profile", "home"), "roles: ABC-12 runs with profile work, not home")
    assert "Keep each change small." in out(team(*brief, "ABC-12", "--profile", "work"))["prompt"]
    folder = tmp_path / "item"
    folder.mkdir()
    out(team("start", "ABC-13", "--level", 1, "--profile", "work", "--dir", folder))
    assert "Keep each change small." in out(team(*brief, "ABC-13", "--dir", folder))["prompt"]
    assert "Standing guidance" not in out(team(*brief, "ABC-14"))["prompt"]
    assert "Keep each change small." in out(team(*brief, "ABC-14", "--profile", "work"))["prompt"]


def walked_past_plan_review(settings, team):
    """Level 3 on profile lean, its gate after plan-review passed, then lean turned plan_review off."""
    with_profiles(settings, team, {"lean": {}})
    at_alignment_gate(team, "ABC-12", "--profile", "lean")
    out(team("gate", "ABC-12", "plan-review", "--by", "user"))
    with_profiles(settings, team, {"lean": {"plan_review": False}})


def test_plan_review_turned_off_after_its_gate_passed_does_not_ask_the_moved_gate(settings, team):
    walked_past_plan_review(settings, team)
    found = out(team("next", "ABC-12"))
    assert (found["action"], found["stage"], found["ignored"]) == ("run", "build", ["plan-review"])


def test_reopen_takes_out_the_stages_a_profile_drops_and_their_gates(settings, team):
    walked_past_plan_review(settings, team)
    assert out(team("reopen", "ABC-12", "plan"))["stage"] == "plan"
    state = stored(team)
    assert [entry["stage"] for entry in state["done"]] == ["scope"] and state["gates"] == []
    found = out(team("done", "ABC-12", "plan"))
    assert (found["action"], found["after"], found["alignment"]) == ("gate", "plan", True)


def test_plan_review_off_keeps_both_gates_where_a_role_gate_after_plan_meets_the_moved_user_gate(settings, team,
                                                                                               copy):
    path = copy(lambda d: d["levels"]["3"]["gates"].insert(0, {"after": "plan", "who": "plan"}))
    with_profiles(settings, team, {"lean": {"plan_review": False}})
    gates = out(team("list", "--level", 3, "--profile", "lean", "--map", path))["gates"]
    assert gates == [{"after": "plan", "who": "plan", "alignment": False},
                     {"after": "plan", "who": "user", "alignment": True},
                     {"after": "ship", "who": "user", "alignment": False}]
    found = walk(team, "ABC-12", ("start", "--level", 3, "--profile", "lean", "--map", path),
                 ("done", "scope", "--map", path), ("done", "plan", "--map", path))
    assert (found["after"], found["who"], found["alignment"]) == ("plan", "plan", False)
    refused(team("gate", "ABC-12", "plan", "--by", "plan", "--map", path), "only with verdict pass")
    found = out(team("gate", "ABC-12", "plan", "--by", "user", "--who", "plan", "--map", path))
    assert (found["after"], found["who"], found["alignment"]) == ("plan", "user", True)


def test_a_role_whose_returns_lack_verdict_cannot_pass_its_gate_with_an_extra_verdict(team, copy):
    path = copy(lambda d: d["levels"]["3"]["gates"].insert(0, {"after": "plan", "who": "plan"}))
    step = walk(team, "ABC-12", ("start", "--level", 3, "--map", path), ("done", "scope", "--map", path))
    saved(reply(team, "ABC-12", "plan", "plan", {"verdict": "pass", "scope_check": IN_SCOPE},
                "--n", step["n"], "--map", path))
    found = out(team("done", "ABC-12", "plan", "--map", path))
    assert (found["action"], found["after"], found["who"]) == ("gate", "plan", "plan")
    refused(team("gate", "ABC-12", "plan", "--by", "plan", "--map", path),
            "roles: plan passes the gate after plan only with verdict pass, and plan returns no verdict; ask the "
            "user, then gate ABC-12 plan --by user --who plan")
    assert out(team("gate", "ABC-12", "plan", "--by", "user", "--who", "plan", "--map", path))["stage"] == "plan-review"


@pytest.mark.skipif(shutil.which("git") is None, reason="needs git")
def test_profile_pick_in_a_linked_worktree_matches_the_main_checkout(settings, team, tmp_path):
    main = tmp_path / "repos" / "app"
    (main / "src").mkdir(parents=True)
    (main / "src" / "a.txt").write_text("a", encoding="utf-8")

    def git(*args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=main, check=True,
                       capture_output=True, env=team.env, timeout=20)
    git("init", "-q")
    git("add", ".")
    git("commit", "-qm", "a")
    tree = tmp_path / "trees" / "app-item"
    git("worktree", "add", "-q", str(tree))
    with_profiles(settings, team, {"work": {"only_in": [str(main)]}, "src": {"only_in": [str(main / "src")]}})
    assert out(team("profile", "pick", "--cwd", tree))["pick"] == "work"
    found = out(team("profile", "pick", "--cwd", tree / "src"))
    assert (found["pick"], found["matches"]) == ("src", ["src", "work"])
    assert out(team("profile", "pick", "--cwd", tmp_path / "trees"))["matches"] == []


def test_check_refuses_stops_delivery_with_alignment_covers_pr_naming_the_profile(settings, team):
    with_profiles(settings, team, {"fast": {"stops": "delivery", "alignment_covers_pr": True}})
    refused(team("check"), "roles: profiles.fast.alignment_covers_pr: true needs the alignment gate, which stops "
                           "delivery removes")
    with_profiles(settings, team, {"fast": {"stops": "delivery", "alignment_covers_pr": False}})
    assert team("check").returncode == 0


ELEVEN = {"tendencies": [f"Line {n}." for n in range(11)]}  # what the schema lets through and check refuses


def test_a_broken_profile_blocks_only_itself(settings, team):
    with_profiles(settings, team, {"work": {"tendencies": ["Keep each change small."]}, "home": {}})
    out(team("start", "ABC-1", "--level", 1))
    out(team("start", "ABC-2", "--level", 1, "--profile", "work"))
    path = with_profiles(settings, team, {"work": {"tendencies": ["Keep each change small."]}, "home": {},
                                          "broken": ELEVEN})
    assert config_check(path).returncode == 0
    error = "roles: profiles.broken.tendencies: must be a list of 1 to 10 lines"
    for command in (("check",), ("profile", "list"), ("list", "--profile", "broken"), ("profile", "show", "broken"),
                    ("start", "ABC-3", "--level", 1, "--profile", "broken")):
        refused(team(*command), error)
    assert out(team("done", "ABC-1", "build"))["stage"] == "review"
    assert out(team("next", "ABC-2"))["stage"] == "build" and out(team("status", "ABC-2"))["profile"] == "work"
    assert out(team("list", "--profile", "work"))["profile"] == "work"
    assert out(team("profile", "show", "home"))["name"] == "home"
    assert "Keep each change small." in out(team("brief", "dev", "--level", 1, "--item", "ABC-2", *DEV_VARS))["prompt"]
    with_profiles(settings, team, {"work": ELEVEN})
    refused(team("next", "ABC-2"), "roles: profiles.work.tendencies: must be a list of 1 to 10 lines")
    assert out(team("next", "ABC-1"))["stage"] == "review"


def profile_try(team, name, payload):
    data = payload if isinstance(payload, str) else json.dumps(payload)
    return subprocess.run([sys.executable, str(SCRIPT), "profile", "try", name], input=data, capture_output=True,
                          encoding="utf-8", env=team.env, timeout=20)


def test_profile_try_prints_the_levels_as_show_would_and_saves_nothing(settings, team):
    path = with_profiles(settings, team, {"work": WORK})
    before = path.read_bytes()
    result = profile_try(team, "lean", {"plan_review": False, "max_parallel": 2})
    found = json.loads(result.stdout)
    assert result.returncode == 0 and (found["ok"], found["errors"]) == (True, [])
    assert found["levels"][2]["gates"] == [{"after": "plan", "who": "user", "alignment": True},
                                           {"after": "ship", "who": "user", "alignment": False}]
    assert path.read_bytes() == before
    with_profiles(settings, team, {"lean": {"plan_review": False, "max_parallel": 2}})
    assert found["levels"] == out(team("profile", "show", "lean"))["levels"]


@pytest.mark.parametrize("name, payload, error", [
    ("default", {}, 'profiles.default: a name matches ^[a-z][a-z0-9-]{0,23}$ and is not default'),
    ("Fast", {}, 'profiles."Fast": a name matches'),
    ("fast", {"stops": "delivery", "alignment_covers_pr": True}, "profiles.fast.alignment_covers_pr: true needs"),
    ("fast", {"colour": "red", "review_rounds": 6}, "profiles.fast: unknown key colour"),
    ("fast", {"review": {}, "plan_review": False}, "profiles.fast: unknown key review"),
    ("fast", "{not json", "stdin is not JSON"),
    ("fast", "", "stdin is empty"),
    ("fast", [], "profiles.fast: must be an object"),
])
def test_profile_try_lists_the_errors_and_exits_1(team, name, payload, error):
    result = profile_try(team, name, payload)
    found = json.loads(result.stdout)
    assert result.returncode == 1 and (found["ok"], found["levels"]) == (False, None)
    assert any(error in line for line in found["errors"]), found["errors"]


def test_profile_try_lists_every_error_not_only_the_first(team):
    found = json.loads(profile_try(team, "fast", {"colour": "red", "review_rounds": 6}).stdout)
    assert found["errors"] == ["profiles.fast: unknown key colour",
                               "profiles.fast.review_rounds: must be an integer from 0 to 5, not 6"]


START = datetime.datetime(2026, 1, 31, 9, 0, tzinfo=datetime.timezone.utc)


def minute(n):
    return (START + datetime.timedelta(minutes=n)).strftime("%Y-%m-%dT%H:%M:%SZ")


def go(team, *args, at=0):
    """roles.py go at START plus `at` minutes, through the clock only tests set."""
    return team("go", *args, env={"JSMD_ROLES_NOW": minute(at)})


def with_limits(settings, team, **limits):
    return settings({"mods": {"roles": {"settings": {"state_dir": str(team.state)}}}, "go_on": {"limits": limits}})


RUN = "2026-01-31T090000Z"


def run_file(team, rid=RUN):
    return team.state / "go" / f"{rid}.json"


def test_go_show_with_no_run_open_is_empty_and_makes_nothing(team):
    assert out(go(team, "show")) == {"runs": []}
    assert not team.state.exists()
    refused(go(team, "show", "--run", RUN), f"roles: no go run {RUN} is open; open runs: none")
    for verb in (("wait",), ("resume",), ("result", "ABC-1", "ok"), ("close",)):
        refused(go(team, *verb, "--run", RUN), f"roles: no go run {RUN} is open; open runs: none")
        refused(go(team, *verb), "roles: --run ID names the run; open runs: none")


def test_go_open_keeps_the_session_transcript_and_go_transcript_adds_another(team, tmp_path):
    sid = "0b1c2d3e-aaaa-bbbb-cccc-000000000001"
    config = tmp_path / "claude-config"
    first = config / "projects" / "-work-repo" / f"{sid}.jsonl"
    first.parent.mkdir(parents=True)
    first.write_text("{}\n", encoding="utf-8")
    session = {"CLAUDE_CONFIG_DIR": str(config), "CLAUDE_CODE_SESSION_ID": sid, "JSMD_ROLES_NOW": minute(0)}
    found = out(team("go", "open", "ABC-1", env=session))
    assert found["run"]["transcripts"] == [{"path": str(first), "at": minute(0)}]
    assert found["transcripts"] == [{"path": str(first), "at": minute(0), "exists": True}]
    again = out(team("go", "transcript", "--run", RUN, env={**session, "JSMD_ROLES_NOW": minute(1)}))
    assert again["recorded"] is False and len(again["run"]["transcripts"]) == 1
    second = tmp_path / "codex-session.jsonl"
    second.write_text("{}\n", encoding="utf-8")
    added = out(go(team, "transcript", "--path", second, "--run", RUN, at=2))
    assert added["recorded"] is True
    assert [t["path"] for t in added["transcripts"]] == [str(first), str(second)]
    first.unlink()
    assert [t["exists"] for t in out(go(team, "show", "--run", RUN, at=3))["transcripts"]] == [False, True]


def test_go_without_a_session_keeps_no_transcript_and_refuses_the_verb(team, tmp_path):
    found = out(go(team, "open", "ABC-1"))
    assert "transcripts" not in found and "transcripts" not in found["run"]
    refused(go(team, "transcript", "--run", RUN), "roles: no transcript found for this session: pass --path")
    refused(go(team, "transcript", "--path", tmp_path / "missing.jsonl", "--run", RUN), "no such file")
    refused(go(team, "open", "ABC-2", "--transcript", tmp_path / "missing.jsonl"), "no such file")


def test_go_open_records_the_run_and_lets_others_open_beside_it(settings, team):
    with_profiles(settings, team, {"work": WORK})
    found = out(go(team, "open", "ABC-1", "ABC-2", "--profile", "work"))
    assert found == {"id": RUN,
                     "run": {"items": ["ABC-1", "ABC-2"], "profile": "work", "opened_at": minute(0), "waits": [],
                             "failures_in_row": 0, "results": {}, "asks": [], "parked": {}},
                     "minutes_worked": 0, "waiting": False, "stop": None,
                     "limit": {"max_minutes": 240, "from": "settings"}}
    assert json.loads(run_file(team).read_text(encoding="utf-8")) == found["run"]
    assert stat.S_IMODE(run_file(team).stat().st_mode) == 0o600
    assert out(go(team, "open", "ABC-3"))["id"] == f"{RUN}-2"
    assert out(go(team, "open", "ABC-4", at=1))["id"] == "2026-01-31T090100Z"
    shown = out(go(team, "show", at=2))
    assert [run["id"] for run in shown["runs"]] == [RUN, f"{RUN}-2", "2026-01-31T090100Z"]
    assert shown["runs"][0]["minutes_worked"] == 2


def test_go_open_refuses_an_item_already_in_an_open_run(team):
    out(go(team, "open", "ABC-1", "ABC-2"))
    refused(go(team, "open", "ABC-2", "ABC-3", at=1),
            f"roles: ABC-2 already in the open go run {RUN}; leave it out or go close that run")
    assert [run["id"] for run in out(go(team, "show"))["runs"]] == [RUN]


def test_go_verbs_touch_only_the_run_named(team):
    out(go(team, "open", "A-1"))
    out(go(team, "open", "B-1", at=1))
    out(go(team, "wait", "--run", RUN, at=5))
    out(go(team, "result", "B-1", "failed", "--run", "2026-01-31T090100Z", at=6))
    first, second = out(go(team, "show", at=10))["runs"]
    assert (first["waiting"], first["run"]["results"]) == (True, {})
    assert (second["waiting"], second["run"]["results"]) == (False, {"B-1": "failed"})
    refused(go(team, "result", "B-1", "ok", "--run", RUN), "roles: B-1 is not an item of the run; its items: A-1")
    refused(go(team, "wait"), f"roles: --run ID names the run; open runs: {RUN}, 2026-01-31T090100Z")


@pytest.mark.parametrize("args, error", [
    (("ABC-1", "--profile", "office"), "no profile office"),
    (("ABC-1", "ABC-1"), "'ABC-1' is given twice"),
    (("bad id",), "'bad id' is not an item id"),
])
def test_go_open_refuses_a_bad_profile_or_items_and_makes_nothing(team, args, error):
    refused(go(team, "open", *args), error)
    assert not run_file(team).exists()


def test_go_minutes_worked_leave_out_every_wait_an_open_one_to_now(team):
    out(go(team, "open", "ABC-1"))
    assert out(go(team, "wait", "--run", RUN, at=30))["waiting"] is True
    refused(go(team, "wait", "--run", RUN, at=31), "roles: the run already waits on the user since 2026-01-31T09:30:00Z")
    shown = out(go(team, "show", "--run", RUN, at=50))
    assert (shown["minutes_worked"], shown["waiting"]) == (30, True)
    out(go(team, "resume", "--run", RUN, at=90))
    refused(go(team, "resume", "--run", RUN, at=91), "roles: the run is not waiting on the user")
    shown = out(go(team, "show", "--run", RUN, at=100))
    assert (shown["minutes_worked"], shown["waiting"]) == (40, False)
    assert shown["run"]["waits"] == [{"start": minute(30), "end": minute(90)}]


def test_go_stops_past_max_minutes_from_the_settings_or_240(settings, team):
    out(go(team, "open", "ABC-1"))
    shown = out(go(team, "show", "--run", RUN, at=240))
    assert (shown["stop"], shown["limit"]) == (None, {"max_minutes": 240, "from": "settings"})
    assert out(go(team, "show", "--run", RUN, at=241))["stop"] == "minutes"
    with_limits(settings, team, max_minutes=60)
    shown = out(go(team, "show", "--run", RUN, at=60))
    assert (shown["stop"], shown["limit"]) == (None, {"max_minutes": 60, "from": "settings"})
    assert out(go(team, "show", "--run", RUN, at=61))["stop"] == "minutes"


def test_go_open_takes_its_own_max_minutes_over_the_settings(settings, team):
    found = out(go(team, "open", "ABC-1", "--max-minutes", 600))
    assert (found["run"]["max_minutes"], found["limit"]) == (600, {"max_minutes": 600, "from": "run"})
    assert json.loads(run_file(team).read_text(encoding="utf-8"))["max_minutes"] == 600
    for limits in ({}, {"max_minutes": 60}):
        with_limits(settings, team, **limits)
        assert out(go(team, "show", "--run", RUN, at=241))["stop"] is None
        assert out(go(team, "show", "--run", RUN, at=600))["stop"] is None
        shown = out(go(team, "show", "--run", RUN, at=601))
        assert (shown["stop"], shown["limit"]) == ("minutes", {"max_minutes": 600, "from": "run"})


@pytest.mark.parametrize("minutes", ["0", "-5"])
def test_go_open_refuses_a_max_minutes_below_1_and_makes_nothing(team, minutes):
    refused(go(team, "open", "ABC-1", "--max-minutes", minutes),
            f"roles: --max-minutes must be an integer of 1 or more, not {minutes}")
    assert not team.state.exists()
    result = go(team, "open", "ABC-1", "--max-minutes", "x")
    assert result.returncode == 2 and "invalid int value: 'x'" in result.stderr
    assert not team.state.exists()


def test_go_add_puts_an_item_in_an_open_run(team):
    out(go(team, "open", "A-1"))
    assert out(go(team, "add", "A-2", "--run", RUN))["run"]["items"] == ["A-1", "A-2"]
    assert out(go(team, "show", "--run", RUN))["run"]["items"] == ["A-1", "A-2"]
    assert out(go(team, "result", "A-2", "failed", "--run", RUN))["run"]["results"] == {"A-2": "failed"}
    assert out(go(team, "result", "A-2", "ok", "--run", RUN))["run"]["results"] == {"A-2": "ok"}
    refused(go(team, "open", "A-2", at=1), f"roles: A-2 already in the open go run {RUN}")
    out(go(team, "close", "--run", RUN))
    assert out(go(team, "open", "A-2", at=1))["run"]["items"] == ["A-2"]


def test_go_add_refuses_and_leaves_the_file(team):
    refused(go(team, "add", "A-3", "--run", RUN), f"roles: no go run {RUN} is open; open runs: none")
    assert not team.state.exists()
    out(go(team, "open", "A-1"))
    out(go(team, "open", "B-1", at=1))
    out(go(team, "open", "C-1", at=2))
    out(go(team, "close", "--run", "2026-01-31T090200Z"))
    before = run_file(team).read_text(encoding="utf-8")
    for args, error in [
        (("A-1", "--run", RUN), f"roles: A-1 already in the open go run {RUN}; leave it out or go close that run"),
        (("B-1", "--run", RUN), "roles: B-1 already in the open go run 2026-01-31T090100Z; leave it out"),
        (("bad id", "--run", RUN), "roles: 'bad id' is not an item id"),
        (("A-3", "--run", "2026-01-31T095900Z"), "roles: no go run 2026-01-31T095900Z is open; open runs: "),
        (("A-3",), "roles: --run ID names the run; open runs: "),
        (("A-3", "--run", "2026-01-31T090200Z"), "roles: no go run 2026-01-31T090200Z is open"),
    ]:
        refused(go(team, "add", *args), error)
        assert run_file(team).read_text(encoding="utf-8") == before


def test_go_result_counts_failures_in_a_row_and_trips_the_breaker(settings, team):
    out(go(team, "open", "A-1", "A-2", "A-3"))
    result = lambda item, how: out(go(team, "result", item, how, "--run", RUN))
    assert result("A-1", "failed")["run"]["failures_in_row"] == 1
    assert result("A-2", "failed")["stop"] is None
    found = result("A-3", "ok")
    assert (found["run"]["failures_in_row"], found["run"]["results"]) == (0, {"A-1": "failed", "A-2": "failed",
                                                                                "A-3": "ok"})
    for item in ("A-1", "A-2"):
        result(item, "failed")
    assert out(go(team, "show", "--run", RUN))["stop"] is None
    assert result("A-3", "failed")["stop"] == "breaker"
    with_limits(settings, team, breaker=5)
    assert out(go(team, "show", "--run", RUN))["stop"] is None
    refused(go(team, "result", "B-9", "ok", "--run", RUN), "roles: B-9 is not an item of the run; its items: A-1, A-2, A-3")


def test_go_result_parked_keeps_the_reason_and_spares_the_breaker(team):
    out(go(team, "open", "A-1", "A-2", "A-3", "A-4"))
    result = lambda item, how, *more: out(go(team, "result", item, how, *more, "--run", RUN))
    result("A-1", "failed")
    result("A-2", "failed")
    for item in ("A-1", "A-3", "A-4"):
        found = result(item, "parked", "--reason", f"{item} waits on a key")
    assert (found["run"]["failures_in_row"], found["stop"]) == (2, None)
    assert found["run"]["parked"] == {"A-1": "A-1 waits on a key", "A-3": "A-3 waits on a key",
                                      "A-4": "A-4 waits on a key"}
    assert found["run"]["results"] == {"A-2": "failed"}
    assert result("A-3", "parked", "--reason", "the user is away")["run"]["parked"]["A-3"] == "the user is away"
    found = result("A-4", "ok")
    assert (found["run"]["results"]["A-4"], "A-4" in found["run"]["parked"]) == ("ok", False)
    result("A-2", "failed")
    result("A-1", "failed")
    found = result("A-3", "failed")
    assert (found["stop"], found["run"]["parked"]) == ("breaker", {})
    assert out(go(team, "show", "--run", RUN))["run"]["results"] == {"A-1": "failed", "A-2": "failed", "A-3": "failed",
                                                                     "A-4": "ok"}


def test_go_result_parked_keeps_a_reason_of_several_lines_and_go_show_reads_it_back(team):
    out(go(team, "open", "A-1"))
    out(go(team, "result", "A-1", "parked", "--reason", "waits on a key\nasked the user", "--run", RUN))
    assert out(go(team, "show", "--run", RUN))["run"]["parked"] == {"A-1": "waits on a key\nasked the user"}


def test_go_result_parked_refuses_and_leaves_the_file(team):
    out(go(team, "open", "A-1"))
    before = run_file(team).read_text(encoding="utf-8")
    for args, error in [
        (("parked",), "roles: go result parked needs --reason, a non-blank line"),
        (("parked", "--reason", " "), "roles: go result parked needs --reason, a non-blank line"),
        (("ok", "--reason", "done"), "roles: --reason goes only with parked"),
    ]:
        refused(go(team, "result", "A-1", *args, "--run", RUN), error)
        assert run_file(team).read_text(encoding="utf-8") == before


def test_go_unpark_puts_a_parked_item_back_to_work(team):
    out(go(team, "open", "A-1", "B-1"))
    out(go(team, "result", "B-1", "failed", "--run", RUN))
    out(go(team, "result", "A-1", "parked", "--reason", "waits on a key", "--run", RUN))
    found = out(go(team, "unpark", "A-1", "--run", RUN))["run"]
    assert (found["parked"], found["results"], found["failures_in_row"]) == ({}, {"B-1": "failed"}, 1)
    out(go(team, "result", "A-1", "parked", "--reason", "again", "--run", RUN))
    assert out(go(team, "unpark", "A-1", "--run", RUN))["run"]["parked"] == {}
    out(go(team, "result", "A-1", "parked", "--reason", "once more", "--run", RUN))
    found = out(go(team, "result", "A-1", "ok", "--run", RUN))["run"]
    assert (found["parked"], found["results"]["A-1"]) == ({}, "ok")


def test_go_unpark_refuses_and_leaves_the_file(team):
    out(go(team, "open", "A-1", "B-1", "C-1"))
    out(go(team, "result", "C-1", "ok", "--run", RUN))
    before = run_file(team).read_text(encoding="utf-8")
    for args, error in [
        (("A-1", "--run", RUN), "roles: A-1 is not parked in the run; parked: none"),
        (("C-1", "--run", RUN), "roles: C-1 is not parked in the run; parked: none"),
        (("Z-9", "--run", RUN), "roles: Z-9 is not an item of the run; its items: A-1, B-1, C-1"),
        (("A-1",), f"roles: --run ID names the run; open runs: {RUN}"),
        (("A-1", "--run", "2026-01-31T095900Z"), "roles: no go run 2026-01-31T095900Z is open"),
    ]:
        refused(go(team, "unpark", *args), error)
        assert run_file(team).read_text(encoding="utf-8") == before
    out(go(team, "result", "B-1", "parked", "--reason", "waits on a key", "--run", RUN))
    refused(go(team, "unpark", "A-1", "--run", RUN), "roles: A-1 is not parked in the run; parked: B-1")


def test_go_ask_and_answer_keep_numbered_questions(team):
    out(go(team, "open", "A-1", "B-1"))
    ask = lambda item, box, text, at: out(go(team, "ask", item, "--box", box, "--text", text, "--run", RUN, at=at))
    ask("A-1", "plan", "which file?", 1)
    ask("B-1", "refine", "which name?", 2)
    found = ask("A-1", "review", "ship it?", 3)
    assert [q["n"] for q in found["run"]["asks"]] == [1, 2, 3]
    assert (found["stop"], found["waiting"]) == (None, False)
    found = out(go(team, "answer", "2", "--text", "the short one", "--run", RUN, at=4))
    assert found["run"]["asks"][1] == {"n": 2, "item": "B-1", "box": "refine", "text": "which name?",
                                       "asked_at": minute(2), "answer": "the short one", "answered_at": minute(4)}
    ask("B-1", "plan", "and the tests?", 5)
    for shown in (out(go(team, "show", "--run", RUN)), out(go(team, "show"))["runs"][0]):
        asks = shown["run"]["asks"]
        assert [(q["n"], q["item"], q["box"]) for q in asks] == [(1, "A-1", "plan"), (2, "B-1", "refine"),
                                                                 (3, "A-1", "review"), (4, "B-1", "plan")]
        assert [(q["answer"], q["answered_at"]) for q in asks if q["n"] != 2] == [(None, None)] * 3
        assert asks[0]["asked_at"] == minute(1)


def test_go_ask_and_answer_refuse_and_leave_the_file(team):
    out(go(team, "open", "A-1"))
    out(go(team, "ask", "A-1", "--box", "plan", "--text", "which file?", "--run", RUN))
    out(go(team, "answer", "1", "--text", "a.py", "--run", RUN))
    out(go(team, "ask", "A-1", "--box", "review", "--text", "ship it?", "--run", RUN))
    before = run_file(team).read_text(encoding="utf-8")
    for args, error in [
        (("ask", "A-1", "--box", "plan", "--text", " "), "roles: go ask needs --text, a non-blank line"),
        (("ask", "_x", "--box", "plan", "--text", "why?"), "roles: '_x' is not an item id"),
        (("answer", "2", "--text", " "), "roles: go answer needs --text, a non-blank line"),
        (("answer", "3", "--text", "yes"), "roles: no question 3 in the run; its questions: 1, 2"),
        (("answer", "0", "--text", "yes"), "roles: no question 0 in the run; its questions: 1, 2"),
        (("answer", "1", "--text", "b.py"), "roles: question 1 is already answered"),
    ]:
        refused(go(team, *args, "--run", RUN), error)
        assert run_file(team).read_text(encoding="utf-8") == before
    result = go(team, "ask", "A-1", "--box", "ship", "--text", "why?", "--run", RUN)
    assert result.returncode == 2 and "invalid choice: 'ship'" in result.stderr
    assert run_file(team).read_text(encoding="utf-8") == before
    out(go(team, "open", "B-1", at=1))
    refused(go(team, "answer", "1", "--text", "yes", "--run", "2026-01-31T090100Z"),
            "roles: no question 1 in the run; its questions: none")


def test_go_ask_takes_an_item_not_yet_in_the_run_and_a_question_about_the_whole_run(team):
    out(go(team, "open", "A-1"))
    found = out(go(team, "ask", "Z-9", "--box", "plan", "--text", "add it today?", "--run", RUN, at=1))
    assert found["run"]["asks"][0]["item"] == "Z-9" and found["run"]["items"] == ["A-1"]
    found = out(go(team, "ask", "--box", "review", "--text", "600 minutes reached: go on?", "--run", RUN, at=2))
    assert found["run"]["asks"][1]["item"] is None
    assert out(go(team, "show", "--run", RUN))["run"]["asks"][1]["item"] is None  # the file reads back
    out(go(team, "answer", "2", "--text", "yes", "--run", RUN, at=3))


def test_go_extend_adds_minutes_to_the_limit_in_force_and_can_reset_the_breaker(settings, team):
    out(go(team, "open", "A-1", "B-1", "C-1", "--max-minutes", 600))
    for item in ("A-1", "B-1", "C-1"):
        out(go(team, "result", item, "failed", "--run", RUN))
    shown = out(go(team, "show", "--run", RUN, at=601))
    assert shown["stop"] == "minutes"
    found = out(go(team, "extend", "--minutes", "600", "--reset-breaker", "--run", RUN, at=601))
    assert (found["run"]["max_minutes"], found["run"]["failures_in_row"], found["stop"]) == (1201, 0, None)
    assert out(go(team, "show", "--run", RUN, at=1202))["stop"] == "minutes"  # 601 worked, then 600 more
    with_limits(settings, team, max_minutes=60)
    out(go(team, "open", "D-1", at=1))
    other = out(go(team, "show"))["runs"][1]["id"]
    assert out(go(team, "extend", "--minutes", "30", "--run", other))["run"]["max_minutes"] == 90
    refused(go(team, "extend", "--minutes", "0", "--run", other),
            "roles: --minutes must be an integer of 1 or more, not 0")


def test_go_close_keeps_the_record_beside_and_frees_its_items(team):
    out(go(team, "open", "ABC-1"))
    kept = team.state / f"go-{RUN}.json"
    assert out(go(team, "close", "--run", RUN, at=5)) == {"id": RUN, "run": None, "closed": str(kept)}
    assert json.loads(kept.read_text(encoding="utf-8"))["items"] == ["ABC-1"]
    assert not run_file(team).exists() and out(go(team, "show")) == {"runs": []}
    assert out(go(team, "open", "ABC-1", at=10))["run"]["opened_at"] == minute(10)
    out(go(team, "open", "ABC-2", at=10))
    out(go(team, "close", "--run", "2026-01-31T091000Z", at=11))
    assert out(go(team, "open", "ABC-3", at=10))["id"] == "2026-01-31T091000Z-3"


def test_go_reads_a_go_json_from_before_ids_as_an_open_run(team):
    team.state.mkdir(parents=True)
    record = {"items": ["ABC-1"], "profile": None, "opened_at": minute(0), "waits": [], "failures_in_row": 0,
              "results": {}}
    (team.state / "go.json").write_text(json.dumps(record), encoding="utf-8")
    shown = out(go(team, "show"))["runs"]
    assert [run["id"] for run in shown] == [RUN]
    assert (shown[0]["run"]["asks"], shown[0]["run"]["parked"]) == ([], {})
    refused(go(team, "open", "ABC-1", at=1), f"ABC-1 already in the open go run {RUN}")
    assert out(go(team, "result", "ABC-1", "ok", "--run", RUN))["run"]["results"] == {"ABC-1": "ok"}
    rewritten = json.loads((team.state / "go.json").read_text(encoding="utf-8"))
    assert (rewritten["asks"], rewritten["parked"]) == ([], {})
    out(go(team, "close", "--run", RUN))
    assert not (team.state / "go.json").exists() and (team.state / f"go-{RUN}.json").exists()


def test_go_refuses_a_record_that_is_not_a_run_and_leaves_it(team):
    (team.state / "go").mkdir(parents=True)
    run_file(team).write_text('{"items": []}', encoding="utf-8")
    refused(go(team, "show"), "the file is left as it is")
    assert run_file(team).read_text(encoding="utf-8") == '{"items": []}'


def question(n, **more):
    return {"n": n, "item": "A-1", "box": "plan", "text": "which file?", "asked_at": minute(0), "answer": None,
            "answered_at": None, **more}


@pytest.mark.parametrize("more, error", [
    ({"asks": "x"}, "asks is not a list"),
    ({"asks": [question(1), question(3)]}, "asks.1 is not"),
    ({"asks": [question(True)]}, "asks.0 is not"),
    ({"asks": [question(1, box="ship")]}, "asks.0 is not"),
    ({"asks": [question(1, text=" ")]}, "asks.0 is not"),
    ({"asks": [question(1, item="_bad id")]}, "asks.0 is not"),
    ({"asks": [question(1, answer=" ", answered_at=minute(1))]}, "asks.0 is not"),
    ({"asks": [question(1, answer="yes")]}, "asks.0 is not"),
    ({"asks": [question(1, answered_at=minute(1))]}, "asks.0 is not"),
    ({"parked": {"Z-9": "waits on a key"}}, "parked is not an object from the run's items to non-blank reasons"),
    ({"parked": {"A-1": " "}}, "parked is not an object from the run's items to non-blank reasons"),
    ({"parked": {"A-1": "waits on a key"}, "results": {"A-1": "ok"}}, "parked and results both hold A-1"),
    ({"max_minutes": 0}, "max_minutes 0 is not an integer of 1 or more"),
    ({"max_minutes": "x"}, "max_minutes x is not an integer of 1 or more"),
    ({"max_minutes": True}, "max_minutes true is not an integer of 1 or more"),
])
def test_go_refuses_a_bad_asks_parked_or_max_minutes_and_leaves_it(team, more, error):
    (team.state / "go").mkdir(parents=True)
    record = {**go_record(), "items": ["A-1", "A-2"], "asks": [], "parked": {}, **more}
    text = json.dumps(record)
    run_file(team).write_text(text, encoding="utf-8")
    result = go(team, "show")
    refused(result, error)
    assert "the file is left as it is" in result.stderr
    assert run_file(team).read_text(encoding="utf-8") == text


def test_go_never_writes_a_record_its_next_read_would_refuse(tmp_path):
    module = load_roles_module()
    path = tmp_path / "go" / f"{RUN}.json"
    path.parent.mkdir()
    path.write_text("{}", encoding="utf-8")
    record = {**go_record(), "asks": [], "parked": {"ABC-1": " "}}
    with pytest.raises(module.Refused, match="parked is not an object"):
        module.write_go(path, record)
    assert path.read_text(encoding="utf-8") == "{}"
    module.write_go(path, {**record, "parked": {"ABC-1": "waits on a key"}})
    assert json.loads(path.read_text(encoding="utf-8"))["parked"] == {"ABC-1": "waits on a key"}


def test_help_names_go_profile_try_brief_dir_and_the_stale_page():
    text = run("--help").stdout
    parts = ("  profile try NAME", "  go open ITEM...", "  go wait --run ID", "  go resume --run ID",
             "  go result ITEM ok|failed|dropped --run ID", "  go show [--run ID]", "  go close --run ID",
             "[--dir PATH]", "JSMD_ROLES_NOW", "minutes_worked", "profile_hash",
             "alignment page forgotten: the profile changed", "deepest", "linked git worktree",
             "  go overlap ITEM --run ID", "{item, build, parallel, waits_on", "[--max-minutes N]",
             "  go add ITEM --run ID", "  go result ITEM parked --reason TEXT --run ID", "  go unpark ITEM --run ID",
             "  go ask [ITEM] --box plan|refine|review --text TEXT --run ID", "  go answer N --text TEXT --run ID",
             "  go extend [--minutes N] [--reset-breaker] --run ID",
             "  status ITEM [--read-only]", "and status --read-only")
    assert [part for part in parts if part not in text] == []
    flat = " ".join(text.split())
    assert "every verb but open, show and overlap prints what go show --run prints" in flat
    for part in ("each item of builds with no result and not parked", "asks: [{n, item, box, text, asked_at, answer,",
                 "parked: {item: reason}", '"limit": {max_minutes, from: run or settings}', "max_minutes of the run"):
        assert part in flat, part
    assert "the id open printed, and prints what go show --run prints" not in flat
    assert flat.count("prints what go show --run prints") == 1


def test_profile_pick_leaves_out_a_broken_profile_even_when_its_only_in_matches(settings, team, folders):
    with_profiles(settings, team, {"work": {"only_in": [str(folders / "one")], "stops": "delivery",
                                            "alignment_covers_pr": True},
                                   "home": {"only_in": [str(folders)]}})
    found = out(team("profile", "pick", "--cwd", folders / "one" / "src"))
    assert (found["pick"], found["matches"], found["choices"]) == ("home", ["home"], ["default", "home"])
    assert [entry["name"] for entry in found["broken"]] == ["work"]
    assert found["broken"][0]["errors"] == ["profiles.work.alignment_covers_pr: true needs the alignment gate, "
                                            "which stops delivery removes"]
    refused(team("check"), "roles: profiles.work.alignment_covers_pr")
    refused(team("profile", "list"), "roles: profiles.work.alignment_covers_pr")


def test_list_show_and_try_mark_only_the_alignment_gate(settings, team):
    marks = [(gate["after"], gate["alignment"]) for gate in out(team("list", "--level", 5))["gates"]]
    assert marks == [("refine", False), ("refine", False), ("plan-review", True), ("review", False), ("ship", False)]
    with_profiles(settings, team, {"work": {}})
    shown_levels = out(team("profile", "show", "work"))["levels"]
    tried = json.loads(profile_try(team, "lean", {}).stdout)["levels"]
    for levels in (shown_levels, tried, out(team("list"))["levels"]):
        assert [(gate["after"], gate["alignment"]) for gate in levels[4]["gates"]] == marks


def test_help_of_profile_and_go_names_every_verb():
    profile = " ".join((run("profile", "--help").stdout + run("--help").stdout).split())
    assert "list, show, pick, or try the profiles" in profile
    assert "open, add, wait, resume, result, unpark, overlap, ask, answer, extend, transcript, show, or close" in profile


# confidence: situate labels each answer, roles.py checks each quote, and the build waits on what is still open

QUOTE = "the cache is flushed on every write"


def verified(aid, quote=QUOTE, path="src/cache.py"):
    return {"id": aid, "text": f"the cache flushes on write, {path}:1", "label": "verified", "quote": quote,
            "path": path}


def guessed(aid, text="the old flag is probably unused"):
    return {"id": aid, "text": text, "label": "inferred"}


def unsure(aid, text="who owns the cache is not known"):
    return {"id": aid, "text": text, "label": "unknown"}


def situated(state=(), unknown=(), ask=None):
    return {"ask": [verified("a1")] if ask is None else ask, "state": list(state), "people": [],
            "unknown": list(unknown), "scope_check": IN_SCOPE}


def planned(rests_on=None):
    data = {"steps": ["add the flush"], "files": ["src/cache.py"], "risks": [], "checks": ["a test"], "signals": [],
            "questions": [], "scope_check": IN_SCOPE}
    return data if rests_on is None else {**data, "rests_on": rests_on}


@pytest.fixture
def repo(tmp_path):
    """The checkout situate read: src/cache.py holds QUOTE once."""
    folder = tmp_path / "repo"
    (folder / "src").mkdir(parents=True)
    (folder / "src" / "cache.py").write_text(f"# {QUOTE}\ndef flush():\n    pass\n", encoding="utf-8")
    return folder


def saved(result):
    assert result.returncode == 0, result.stderr.decode("utf-8", "replace")
    return json.loads(result.stdout)


def to_check(team, situate=None, plan=None, item="ABC-12", level=4, *args):
    """Walk the item from start up to the confidence check, the alignment gate, or build, saving the situate and
    plan replies given (dicts) through roles.py reply; a gate that is not the alignment gate is passed by user."""
    step = out(team("start", item, "--level", level, *args))
    for _ in range(20):
        if step["action"] == "gate" and not step["alignment"]:
            step = out(team("gate", item, step["after"], "--by", "user", "--who", step["who"], *args))
            continue
        if step["action"] != "run" or step["stage"] == "build":
            return step
        given = {"situate": situate, "plan": plan}.get(step["stage"])
        if given is not None:
            saved(reply(team, item, step["stage"], step["stage"], given, "--n", step["n"], *args))
        step = out(team("done", item, step["stage"], "--n", step["n"], *args))
    raise AssertionError("the walk did not reach the confidence point")


def confidence(team, item, repo, *args):
    return team("confidence", item, "--repo", repo, *args)


def test_start_writes_no_confidence_and_no_clears(team):
    out(team("start", "ABC-12", "--level", 4))
    state = state_of(team)
    assert state["confidence"] is None and state["cleared"] == []


def test_a_state_written_before_confidence_reads_as_null_and_no_clears(team, tmp_path):
    (tmp_path / "pipeline.json").write_text(json.dumps(VALID), encoding="utf-8")
    found = out(team("status", "ABC-12", "--dir", tmp_path))
    assert found["confidence"] is None and found["cleared"] == []


def test_two_older_states_never_share_one_cleared_list(tmp_path):
    module = load_roles_module()
    for name in ("one", "two"):
        (tmp_path / name).mkdir()
        (tmp_path / name / "pipeline.json").write_text(json.dumps(VALID), encoding="utf-8")
    one, two = module.read_state(tmp_path / "one", "ABC-12"), module.read_state(tmp_path / "two", "ABC-12")
    one["cleared"].append({"id": "s1"})
    assert two["cleared"] == [] and module.LATER_KEYS["cleared"] == []


@pytest.mark.parametrize("change, error", [
    ({"confidence": {"at": "t", "situate_n": "1", "plan_n": None, "inferred": []}},
     "confidence.situate_n 1 is not an integer of 1 or more"),
    ({"confidence": {"at": "t", "situate_n": 1, "plan_n": 0, "inferred": []}},
     "confidence.plan_n 0 is neither null nor an integer of 1 or more"),
    ({"confidence": {"at": "t", "situate_n": 1, "plan_n": None, "inferred": ["a\nb"]}},
     "confidence.inferred.0 must be one line, with no line break"),
    ({"confidence": {"at": "t", "situate_n": 1}},
     "confidence is neither null nor an object with at, inferred, plan_n and situate_n"),
    ({"cleared": [{"id": "s1"}]}, "cleared.0 must be an object with at, by, id, situate_n and optionally note"),
    ({"cleared": {}}, "cleared is not a list"),
    ({"cleared": [{"id": "s1", "situate_n": 0, "by": "user", "at": "t"}]},
     "cleared.0.situate_n 0 is not an integer of 1 or more"),
])
def test_a_bad_confidence_or_cleared_is_refused_and_the_file_left(team, tmp_path, change, error):
    path = tmp_path / "pipeline.json"
    path.write_text(json.dumps({**VALID, **change}), encoding="utf-8")
    before = path.read_bytes()
    refused(team("status", "ABC-12", "--dir", tmp_path), error)
    assert path.read_bytes() == before


@pytest.mark.parametrize("level", [4, 5])
def test_the_situate_brief_asks_for_a_label_and_a_quote_on_every_answer(roles, level):
    prompt = out(roles("brief", "situate", "--level", level, "--item", "X", "--stage", "situate", *VARS))["prompt"]
    flat = " ".join(prompt.split())
    for part in ("exactly one of `verified`, `inferred` or `unknown`", "carries `quote`",
                 "`path`, that file relative to the repository root", "`inferred` at most",
                 "after every run of whitespace is made one space", "Cite `path:line` for every claim about code",
                 "Say in `unknown` what you did not check"):
        assert part in flat, part


@pytest.mark.parametrize("change, error", [
    (lambda r: r["state"].append({"id": "s1", "text": "t", "label": "verified", "path": "a.py"}),
     "state.0 is verified and needs a non-blank quote"),
    (lambda r: r["state"].append({"id": "s1", "text": "t", "label": "verified", "quote": QUOTE}),
     "state.0 is verified and needs a non-blank path"),
    (lambda r: r["state"].append({**verified("s1"), "path": "/etc/passwd"}),
     "state.0.path must be relative to the repository root"),
    (lambda r: r["unknown"].append(verified("u1")), "unknown.0 must be labelled unknown"),
    (lambda r: r["state"].append(guessed("a1")), "id a1 is used twice"),
    (lambda r: r["state"].append(guessed("1x")), "state.0.id 1x must be a letter then letters, digits, - or _"),
    (lambda r: r["state"].append({**guessed("s1"), "label": "likely"}),
     "state.0.label must be one of verified, inferred, unknown"),
    (lambda r: r["state"].append(guessed("s1", "a\nb")), "state.0.text must be one line, with no line break"),
    (lambda r: r["state"].append({**guessed("s1"), "source": "x"}), "state.0: unknown key source"),
    (lambda r: r["state"].append("the cache exists"), "state.0 must be an object with id, text and label"),
    (lambda r: r.pop("people"), "people is missing"),
    (lambda r: r.update(people="none"), "people must be a list"),
])
def test_reply_refuses_a_malformed_situate_reply_and_saves_nothing(team, change, error):
    out(team("start", "ABC-12", "--level", 4))
    data = situated()
    change(data)
    reply_refused(reply(team, "ABC-12", "situate", "situate", data, "--n", 1),
                  f"roles: situate: {error}; nothing was saved")
    assert not (item_dir(team, "ABC-12") / "stages").exists()


def test_reply_saves_a_well_formed_situate_reply_as_it_came(team):
    out(team("start", "ABC-12", "--level", 4))
    text = json.dumps(situated([guessed("s2"), {**guessed("s3"), "link": "https://example.com/t/1"}],
                               [unsure("u1")])) + "\n"
    found = saved(reply(team, "ABC-12", "situate", "situate", text, "--n", 1))
    assert Path(found["file"]).read_bytes() == text.encode("utf-8")


def test_the_plan_prompt_and_brief_ask_for_rests_on(roles):
    text = " ".join((MOD / "prompts" / "plan.md").read_text(encoding="utf-8").split())
    assert "list in `rests_on` each step that depends on one of its answers" in text
    assert "With no situate reply, `rests_on` is `[]`" in text
    brief = out(roles("brief", "plan", "--level", 4, "--item", "X", "--stage", "plan", *VARS))
    assert "rests_on" in brief["returns"] and "rests_on" in brief["prompt"].rstrip().splitlines()[-1]


@pytest.mark.parametrize("rests_on, error", [
    ([{"step": 1}], "rests_on.0 must be an object with step and ids"),
    ([{"step": 0, "ids": ["s1"]}], "rests_on.0.step 0 is not an integer of 1 or more"),
    ([{"step": 1, "ids": []}], "rests_on.0.ids must be a non-empty list of answer ids"),
    ([{"step": 1, "ids": ["s 1"]}], "rests_on.0.ids must be a non-empty list of answer ids"),
    ({"1": ["s1"]}, "rests_on must be a list"),
])
def test_reply_refuses_a_malformed_rests_on(team, rests_on, error):
    step = walk(team, "ABC-12", ("start", "--level", 3), ("done", "scope"))
    reply_refused(reply(team, "ABC-12", "plan", "plan", planned(rests_on), "--n", step["n"]),
                  f"roles: plan: {error}; nothing was saved")
    assert not (item_dir(team, "ABC-12") / "stages").exists()


def test_reply_takes_an_empty_rests_on_and_one_that_names_answers(team):
    step = walk(team, "ABC-12", ("start", "--level", 3), ("done", "scope"))
    saved(reply(team, "ABC-12", "plan", "plan", planned([{"step": 1, "ids": ["s1"]}]), "--n", step["n"]))
    found = saved(reply(team, "ABC-12", "plan", "plan", planned([]), "--n", step["n"]))
    assert json.loads(Path(found["file"]).read_text(encoding="utf-8"))["rests_on"] == []
    step = walk(team, "ABC-12", ("done", "plan"), ("done", "plan-review"))
    assert (step["action"], step["alignment"]) == ("gate", True)


# judge: the pure part, on files written by hand

def judged(tmp_path, repo, situate, plan="none", cleared=(), level="4"):
    module = load_roles_module()
    folder = tmp_path / "item"
    (folder / "stages").mkdir(parents=True, exist_ok=True)
    (folder / "stages" / "1-situate-situate.json").write_text(json.dumps(situate), encoding="utf-8")
    if plan != "none":
        (folder / "stages" / "3-plan-plan.json").write_text(json.dumps(plan), encoding="utf-8")
    else:
        (folder / "stages" / "3-plan-plan.json").unlink(missing_ok=True)
    entry = json.loads((MOD / "roles.json").read_text(encoding="utf-8"))["levels"][level]
    return module.judge(folder, entry, repo, {"cleared": list(cleared)})


def results(found):
    return {answer["id"]: (answer["result"], answer["why"]) for answer in found["answers"]}


def test_judge_verifies_a_quote_the_file_holds_once(tmp_path, repo):
    found = judged(tmp_path, repo, situated(), planned([]))
    assert results(found)["a1"][0] == "verified" and found["blocking"] == []
    assert (found["situate_n"], found["plan_n"]) == (1, 3)


@pytest.mark.parametrize("answer, why", [
    (verified("a1", "the cache is never flushed at all"), "not found"),
    (verified("a1", "too short"), "too short"),
    (verified("a1", "-x the cache is never flushed"), "not found"),
    (verified("a1", path="src"), "not a file inside the repository"),
    (verified("a1", path="../outside.txt"), "not a file inside the repository"),
    (verified("a1", path="src/../../outside.txt"), "not a file inside the repository"),
    (verified("a1", path="/abs/cache.py"), "not a file inside the repository"),
    (verified("a1", path="src/missing.py"), "not a file inside the repository"),
])
def test_judge_turns_a_quote_that_does_not_check_into_unknown(tmp_path, repo, answer, why):
    (tmp_path / "outside.txt").write_text(QUOTE, encoding="utf-8")
    found = judged(tmp_path, repo, situated(ask=[answer]), planned([]))
    assert results(found)["a1"] == ("unknown", why)
    assert [b["id"] for b in found["blocking"]] == ["a1"]


def test_judge_finds_a_quote_said_twice_ambiguous(tmp_path, repo):
    (repo / "src" / "cache.py").write_text(f"{QUOTE}\n{QUOTE}\n", encoding="utf-8")
    assert results(judged(tmp_path, repo, situated(), planned([])))["a1"] == ("unknown", "ambiguous")


def test_judge_folds_whitespace_as_the_situate_prompt_says(tmp_path, repo):
    (repo / "src" / "cache.py").write_text("x = 1  # flush always\nthe cache is\nflushed now\n"
                                           "and the cache is flushed now\n", encoding="utf-8")
    found = judged(tmp_path, repo, situated(ask=[verified("a1", "flush  always"),
                                                 verified("a2", "the cache is flushed now")]), planned([]))
    assert results(found)["a1"][0] == "verified"  # 12 characters once whitespace is folded, double space and all
    assert results(found)["a2"] == ("unknown", "ambiguous")  # its exact text is once, folded it is twice


def test_judge_takes_a_verified_answer_with_only_a_link_as_inferred(tmp_path, repo):
    linked = {"id": "s1", "text": "the ticket says so", "label": "verified", "link": "https://example.com/t/1"}
    found = judged(tmp_path, repo, situated([linked]), planned([]))
    assert results(found)["s1"][0] == "inferred" and found["blocking"] == []


def test_judge_blocks_an_inferred_answer_only_when_the_plan_rests_on_it(tmp_path, repo):
    reply_ = situated([guessed("s2")])
    found = judged(tmp_path, repo, reply_, planned([{"step": 1, "ids": ["s2"]}]))
    assert [(b["id"], b["result"]) for b in found["blocking"]] == [("s2", "inferred")]
    found = judged(tmp_path, repo, reply_, planned([]))
    assert found["blocking"] == [] and found["inferred"] == ["s2 (state): the old flag is probably unused"]
    for plan in (planned(), "none"):  # the strict rule: no rests_on, or no plan reply at all
        found = judged(tmp_path, repo, reply_, plan)
        assert [b["id"] for b in found["blocking"]] == ["s2"] and found["plan_n"] == (3 if plan != "none" else None)
    found = judged(tmp_path, repo, reply_, planned([{"step": 2, "ids": ["s9"]}]))
    assert [(b["id"], b["why"]) for b in found["blocking"]] == [
        ("s9", "the plan rests on it and situate has no such answer")]


def test_judge_blocks_every_unknown_and_an_id_used_twice(tmp_path, repo):
    found = judged(tmp_path, repo, situated([guessed("s2")], [unsure("u1"), unsure("s2")]), planned([]))
    assert [(b["id"], b["field"]) for b in found["blocking"]] == [("s2", "state"), ("u1", "unknown"),
                                                                  ("s2", "unknown")]
    assert any(b["why"] == "id used twice" for b in found["blocking"])


def test_judge_drops_a_clear_of_this_situate_reply_and_ignores_one_of_an_older_reply(tmp_path, repo):
    reply_ = situated(unknown=[unsure("u1")])
    clear = {"id": "u1", "situate_n": 1, "by": "user", "at": "2026-01-02T03:04:05Z"}
    assert judged(tmp_path, repo, reply_, planned([]), [clear])["blocking"] == []
    older = [{**clear, "situate_n": 0}]
    assert [b["id"] for b in judged(tmp_path, repo, reply_, planned([]), older)["blocking"]] == ["u1"]


def test_judge_makes_one_line_of_an_inferred_text_with_line_breaks(tmp_path, repo):
    found = judged(tmp_path, repo, situated([guessed("s2", "first\nsecond third " + "x" * 500)]), planned([]))
    line = found["inferred"][0]
    assert line.startswith("s2 (state): first second third") and len(line) <= 400
    assert load_roles_module().text_problem(line, 400) is None


# the confidence verb and next

def test_next_asks_for_the_confidence_check_after_plan_review_and_a_pass_reaches_the_gate(team, repo):
    step = to_check(team, situated([guessed("s2")]), planned([]))
    assert {k: step[k] for k in ("action", "situate_n", "plan_n")} == {"action": "confidence", "situate_n": 1,
                                                                       "plan_n": 4}
    assert out(team("next", "ABC-12")) == step
    found = out(confidence(team, "ABC-12", repo))
    assert (found["passed"], found["situate_n"], found["plan_n"]) == (True, 1, 4)
    assert found["inferred"] == ["s2 (state): the old flag is probably unused"]
    assert (found["next"]["action"], found["next"]["after"], found["next"]["alignment"]) == ("gate", "plan-review",
                                                                                            True)
    state = state_of(team)
    assert state["confidence"]["inferred"] == found["inferred"] and "confidence passed" in state["log"][-1]["what"]
    after = out(team("gate", "ABC-12", "plan-review", "--by", "user"))
    to_check(team, item="ABC-13")
    plain = out(team("gate", "ABC-13", "plan-review", "--by", "user"))
    assert {**after, "item": "ABC-13", "file": plain["file"]} == plain


def test_a_refused_check_writes_nothing_and_holds_the_gate_build_and_align(team, repo):
    to_check(team, situated(unknown=[unsure("s3")]), planned([]))
    path = Path(out(team("status", "ABC-12"))["file"])
    before = path.read_bytes()
    result = confidence(team, "ABC-12", repo)
    refused(result, "roles: ABC-12: s3 (unknown) is unknown: situate left it open")
    assert "--clear" in result.stderr and "reopen ABC-12 situate" in result.stderr
    assert path.read_bytes() == before
    assert out(team("next", "ABC-12"))["action"] == "confidence"
    for result in (team("done", "ABC-12", "build"), team("gate", "ABC-12", "plan-review", "--by", "user"),
                   align(team, "ABC-12", PAGE)):
        err = result.stderr if isinstance(result.stderr, str) else result.stderr.decode("utf-8")
        assert result.returncode == 1 and "the confidence check" in err and "is finished" not in err, err
    assert path.read_bytes() == before


def test_the_user_clears_an_open_answer_and_the_check_passes(team, repo):
    to_check(team, situated(unknown=[unsure("s3")]), planned([]))
    path = Path(out(team("status", "ABC-12"))["file"])
    before = path.read_bytes()
    assert confidence(team, "ABC-12", repo, "--clear", "s3").returncode != 0
    refused(confidence(team, "ABC-12", repo, "--clear", "s9", "--by", "user"), "s9 is not open")
    assert path.read_bytes() == before
    found = out(confidence(team, "ABC-12", repo, "--clear", "s3", "--by", "user", "--note", "answered in decisions.md"))
    assert found["passed"] is True
    state = state_of(team)
    whats = [line["what"] for line in state["log"]]
    assert "cleared s3 by user: answered in decisions.md" in whats and whats[-1] == "confidence passed"
    assert {k: state["cleared"][0][k] for k in ("id", "situate_n", "by", "note")} == {
        "id": "s3", "situate_n": 1, "by": "user", "note": "answered in decisions.md"}


def test_a_clear_that_leaves_another_blocker_is_kept_and_names_the_rest(team, repo):
    to_check(team, situated(unknown=[unsure("s3"), unsure("s4")]), planned([]))
    refused(confidence(team, "ABC-12", repo, "--clear", "s3", "--by", "user"), "s4 (unknown) is unknown")
    state = state_of(team)
    assert [c["id"] for c in state["cleared"]] == ["s3"] and state["confidence"] is None
    assert out(team("next", "ABC-12"))["action"] == "confidence"


def test_reopen_situate_brings_the_check_back_and_an_old_clear_stops_counting(team, repo):
    to_check(team, situated(unknown=[unsure("s3")]), planned([]))
    out(confidence(team, "ABC-12", repo, "--clear", "s3", "--by", "user"))
    step = out(team("reopen", "ABC-12", "situate"))
    while step["action"] == "run" or (step["action"] == "gate" and not step["alignment"]):
        if step["action"] == "gate":
            step = out(team("gate", "ABC-12", step["after"], "--by", "user"))
            continue
        if step["stage"] in ("situate", "plan"):
            data = situated(unknown=[unsure("s3")]) if step["stage"] == "situate" else planned([])
            saved(reply(team, "ABC-12", step["stage"], step["stage"], data, "--n", step["n"]))
        step = out(team("done", "ABC-12", step["stage"], "--n", step["n"]))
    assert (step["action"], step["situate_n"]) == ("confidence", 6)
    refused(confidence(team, "ABC-12", repo), "s3 (unknown) is unknown")


def test_a_plan_sent_back_after_a_pass_brings_the_check_back(team, repo):
    to_check(team, situated(), planned([]))
    out(confidence(team, "ABC-12", repo))
    step = out(team("reopen", "ABC-12", "plan"))
    saved(reply(team, "ABC-12", "plan", "plan", planned([]), "--n", step["n"]))
    step = walk(team, "ABC-12", ("done", "plan"), ("done", "plan-review"))
    assert (step["action"], step["plan_n"]) == ("confidence", 6)


def test_a_pass_with_no_plan_reply_does_not_come_back(team, repo):
    to_check(team, situated())
    found = out(confidence(team, "ABC-12", repo))
    assert found["plan_n"] is None and found["next"]["action"] == "gate"
    assert out(team("next", "ABC-12"))["action"] == "gate"
    assert out(team("next", "ABC-12"))["action"] == "gate"


def test_the_check_comes_before_build_when_a_profile_drops_the_alignment_gate(team, settings, repo):
    with_profiles(settings, team, {"fast": {"stops": "delivery"}})
    step = to_check(team, situated(unknown=[unsure("s3")]), planned([]), "ABC-12", 4, "--profile", "fast")
    assert step["action"] == "confidence"
    out(confidence(team, "ABC-12", repo, "--clear", "s3", "--by", "user"))
    assert out(team("next", "ABC-12"))["stage"] == "build"


def test_the_check_refuses_when_it_is_not_due_and_a_repo_that_is_not_a_folder(team, repo):
    out(team("start", "ABC-12", "--level", 4))
    refused(confidence(team, "ABC-12", repo), "roles: next for ABC-12 is to run stage situate; the confidence "
                                              "check is not due")
    refused(confidence(team, "ABC-12", repo / "src" / "cache.py"), "is not a folder")


@pytest.mark.parametrize("case", ["level_3", "relevel_3", "no_situate_stage", "no_reply", "strings", "a_string",
                                  "a_field_missing"])
def test_no_confidence_step_where_situate_did_not_run_or_its_reply_is_old(team, copy, case):
    old = {"strings": {"ask": ["x"], "state": ["y"], "people": [], "unknown": ["z"]},
           "a_string": {"ask": "x", "state": [], "people": [], "unknown": []},
           "a_field_missing": {"ask": [unsure("u1")], "state": [], "people": []}}
    args = []
    if case == "no_situate_stage":
        args = ["--map", copy(lambda d: d["levels"]["4"]["stages"].pop(0))]
    level = 3 if case == "level_3" else 4
    if case == "relevel_3":
        out(team("start", "ABC-12", "--level", 4))
        saved(reply(team, "ABC-12", "situate", "situate", situated(unknown=[unsure("u1")]), "--n", 1))
        out(team("done", "ABC-12", "situate"))
        out(team("relevel", "ABC-12", "--level", 3))
        step = walk(team, "ABC-12", ("done", "scope"), ("done", "plan"), ("done", "plan-review"))
    else:
        out(team("start", "ABC-12", "--level", level, *args))
        if case != "no_reply":
            stages = item_dir(team, "ABC-12") / "stages"
            stages.mkdir()
            body = old.get(case, situated(unknown=[unsure("u1")]))
            (stages / "1-situate-situate.json").write_text(json.dumps(body), encoding="utf-8")
        step = out(team("next", "ABC-12", *args))
        while step["action"] == "run" or (step["action"] == "gate" and not step["alignment"]):
            verb = ("gate", "ABC-12", step["after"], "--by", "user") if step["action"] == "gate" else (
                "done", "ABC-12", step["stage"])
            step = out(team(*verb, *args))
    assert (step["action"], step["alignment"]) == ("gate", True)


def test_align_lists_the_inferred_answers_left_under_risks(team, repo):
    to_check(team, situated([guessed("s2", "the export <runs> nightly")]), planned([]))
    out(confidence(team, "ABC-12", repo))
    found = aligned(team, "ABC-12", PAGE)
    md = Path(found["md"]).read_text(encoding="utf-8")
    risks = md.split("## Risks")[1].split("##")[0]
    assert "- Inferred, not verified: s2 (state): the export <runs> nightly" in risks
    assert "Inferred, not verified: s2 (state): the export &lt;runs&gt; nightly" in Path(found["html"]).read_text(
        encoding="utf-8")


def test_help_names_the_confidence_check_its_state_and_who_prints_what_next_prints():
    text = " ".join(run("--help").stdout.split())
    assert "all but status, align, reply, and confidence print what next prints" in text
    for part in ("confidence ITEM --repo PATH [--clear ID ...] [--by user] [--note TEXT]",
                 '{"action": "confidence", situate_n, plan_n}', "cleared ({id, situate_n, by, at, note?} for each",
                 "a refusal without --clear records nothing of the check", "a stale alignment page is still "
                 "forgotten first", "situate_n null when the latest situate reply cannot be read", "rests_on", "verified, inferred, or unknown"):
        assert part in text, part


def test_the_situate_prompt_ends_on_lists_of_answers_not_on_reasons_in_place_of_a_list(roles):
    prompt = out(roles("brief", "situate", "--level", 4, "--item", "X", "--stage", "situate", *VARS))["prompt"]
    flat = " ".join(prompt.split())
    assert "says why it is empty" not in flat
    assert "each of the four lists holds its answers, or is `[]` when the sources give none" in flat


def test_an_unreadable_situate_reply_holds_the_gate_and_the_check_names_it(team, repo):
    to_check(team, situated(), planned([]))
    broken = item_dir(team, "ABC-12") / "stages" / "1-situate-situate.json"
    broken.write_text("[]", encoding="utf-8")
    step = out(team("next", "ABC-12"))
    assert (step["action"], step["situate_n"], step["plan_n"]) == ("confidence", None, None)
    refused(team("gate", "ABC-12", "plan-review", "--by", "user"), "the confidence check")
    result = confidence(team, "ABC-12", repo)
    refused(result, "1-situate-situate.json is not one JSON object")
    assert "reopen ABC-12 situate" in result.stderr
    broken.write_text(json.dumps(situated()), encoding="utf-8")
    assert out(confidence(team, "ABC-12", repo))["passed"] is True


@pytest.mark.parametrize("args", [("--by", "user"), ("--note", "an answer")])
def test_by_and_note_without_clear_are_refused_and_write_nothing(team, repo, args):
    to_check(team, situated(), planned([]))
    path = Path(out(team("status", "ABC-12"))["file"])
    before = path.read_bytes()
    refused(confidence(team, "ABC-12", repo, *args), "--by and --note go with --clear")
    assert path.read_bytes() == before


@pytest.mark.parametrize("effect, why", [
    (subprocess.TimeoutExpired("find_quote", 10), "find_quote timed out"),
    (OSError("no interpreter"), "find_quote could not run (no interpreter)"),
    (subprocess.CompletedProcess([], 9, "", ""), "find_quote exited 9"),
])
def test_quote_result_is_unknown_when_find_quote_times_out_cannot_run_or_exits_oddly(repo, monkeypatch, effect, why):
    module = load_roles_module()

    def fake(*args, **kwargs):
        if isinstance(effect, BaseException):
            raise effect
        return effect
    monkeypatch.setattr(module.subprocess, "run", fake)
    assert module.quote_result(repo, "src/cache.py", QUOTE) == ("unknown", why)


# failure kinds: done --fail --kind, the stopped action, and resume

def kind_fail(team, item, stage, kind, *args, env=None):
    return team("done", item, stage, "--fail", "--kind", kind, *args, env=env)


def to_review(team, item="ABC-12"):
    """Walk level 3 to its review stage, the one with two roles."""
    step = walk(team, item, ("start", "--level", 3), ("done", "scope"), ("done", "plan"), ("done", "plan-review"),
                ("gate", "plan-review", "--by", "user"), ("done", "build"))
    assert (step["stage"], [r["role"] for r in step["roles"]]) == ("review", ["reviewer", "context_reviewer", "qa"])
    return step


def test_start_writes_no_hold_and_no_strikes(team):
    out(team("start", "ABC-12", "--level", 1))
    state = state_of(team)
    assert state["hold"] is None and state["strikes"] == {}


def test_a_state_written_before_failure_classes_reads_them_empty(team, tmp_path):
    (tmp_path / "pipeline.json").write_text(json.dumps(VALID), encoding="utf-8")
    found = out(team("status", "ABC-12", "--dir", tmp_path))
    assert found["hold"] is None and found["strikes"] == {}


def test_two_older_states_never_share_one_strikes_object(tmp_path):
    module = load_roles_module()
    for name in ("one", "two"):
        (tmp_path / name).mkdir()
        (tmp_path / name / "pipeline.json").write_text(json.dumps(VALID), encoding="utf-8")
    one, two = (module.read_state(tmp_path / name, "ABC-12") for name in ("one", "two"))
    one["strikes"]["limit:build"] = 1
    assert two["strikes"] == {} and module.LATER_KEYS["strikes"] == {}


def test_schema_first_failure_repeats_and_the_second_stops(team):
    out(team("start", "ABC-12", "--level", 1))
    found = out(kind_fail(team, "ABC-12", "build", "schema", "--n", 1, "--role", "dev", "--note", "bad json"))
    assert (found["action"], found["stage"], found["n"], found["round"]) == ("run", "build", 1, 1)
    state = state_of(team)
    assert (state["rounds"], state["seq"], state["strikes"]) == (0, 0, {"schema:build:dev": 1})
    assert state["log"][-1]["what"] == "build failed (class schema, role dev, strike 1): bad json"
    found = out(kind_fail(team, "ABC-12", "build", "schema", "--n", 1, "--role", "dev", "--note", "bad json again"))
    assert {k: found[k] for k in ("action", "class", "stage", "role")} == {
        "action": "stopped", "class": "schema", "stage": "build", "role": "dev"}
    assert {"item", "level", "at", "ignored", "file"} <= set(found)
    state = state_of(team)
    assert state["hold"]["class"] == "schema" and state["rounds"] == 0
    assert state["log"][-1]["what"] == "build stopped (class schema, role dev, strike 2): bad json again"
    assert out(team("next", "ABC-12")) == found


def test_schema_counts_per_role_on_a_panel(team):
    to_review(team)
    for role in ("reviewer", "qa"):
        found = out(kind_fail(team, "ABC-12", "review", "schema", "--role", role))
        assert (found["action"], found["stage"]) == ("run", "review")
    found = out(kind_fail(team, "ABC-12", "review", "schema", "--role", "qa"))
    assert (found["action"], found["role"]) == ("stopped", "qa")
    state = state_of(team)
    assert state["rounds"] == 0 and "build" in [d["stage"] for d in state["done"]]
    assert state["strikes"] == {"schema:review:reviewer": 1, "schema:review:qa": 2}


def test_plan_review_fail_with_a_class_sends_nothing_back(team):
    walk(team, "ABC-12", ("start", "--level", 3), ("done", "scope"), ("done", "plan"))
    found = out(kind_fail(team, "ABC-12", "plan-review", "schema", "--role", "plan_reviewer"))
    assert (found["action"], found["stage"], found["sent_back"]) == ("run", "plan-review", 0)
    state = state_of(team)
    assert state["sent_back"] == {} and "plan" in [d["stage"] for d in state["done"]]


def test_a_success_resets_the_schema_strike(team):
    out(team("start", "ABC-12", "--level", 1))
    out(kind_fail(team, "ABC-12", "build", "schema", "--role", "dev"))
    out(team("done", "ABC-12", "build"))
    assert state_of(team)["strikes"] == {}
    out(kind_fail(team, "ABC-12", "review", "schema", "--role", "reviewer"))
    found = out(kind_fail(team, "ABC-12", "review", "schema", "--role", "reviewer"))
    assert found["action"] == "stopped"
    walk(team, "ABC-12", ("resume",))
    out(kind_fail(team, "ABC-12", "review", "schema", "--role", "reviewer"))
    assert out(team("done", "ABC-12", "review"))["action"] == "finished"
    assert state_of(team)["strikes"] == {}


def test_a_stopped_item_refuses_done_gate_and_reply(team):
    out(team("start", "ABC-12", "--level", 1))
    for _ in range(2):
        kind_fail(team, "ABC-12", "build", "schema", "--role", "dev")
    refused(team("done", "ABC-12", "build"), "ABC-12 is stopped on stage build (class schema); resume ABC-12 "
                                             "clears it, not done build")
    refused(team("gate", "ABC-12", "build", "--by", "user"), "is stopped on stage build (class schema)")
    reply_refused(reply(team, "ABC-12", "build", "dev", {"scope_check": {"in_scope": True, "findings": []}},
                        "--n", 1), "is stopped on stage build (class schema)")


@pytest.mark.parametrize("args, error", [
    (("--fail", "--kind", "nope"), "--kind must be one of schema, limit, auth, base-moved"),
    (("--kind", "schema", "--role", "dev"), "--kind needs --fail"),
    (("--fail", "--kind", "schema"), "--kind schema needs --role"),
    (("--fail", "--kind", "auth", "--role", "dev"), "--role is only for --kind schema"),
    (("--fail", "--role", "dev"), "--role is only for --kind schema"),
    (("--fail", "--kind", "schema", "--role", "qa"), "stage build of ABC-12 does not run qa; it runs: dev"),
    (("--fail", "--kind", "schema", "--role", "dev", "--wait", 30), "--wait is only for --kind limit"),
    (("--fail", "--kind", "limit", "--wait", 0), "--wait must be from 1 to 3600 seconds"),
    (("--fail", "--kind", "limit", "--wait", 3601), "--wait must be from 1 to 3600 seconds"),
])
def test_a_bad_failure_class_is_refused_and_writes_nothing(team, args, error):
    path = Path(out(team("start", "ABC-12", "--level", 1))["file"])
    before = path.read_bytes()
    refused(team("done", "ABC-12", "build", *args), error)
    assert path.read_bytes() == before


def test_fail_without_a_class_keeps_its_old_rules(team):
    out(team("start", "ABC-12", "--level", 1))
    refused(team("done", "ABC-12", "build", "--fail"),
            "--fail is only for the stage named review or a stage named <stage>-review, not build")


def test_auth_pauses_until_resume_with_the_same_round(team):
    walk(team, "ABC-12", ("start", "--level", 1), ("done", "build"), ("done", "review", "--fail"))
    before = out(team("next", "ABC-12"))
    assert (before["stage"], before["round"]) == ("build", 2)
    found = out(kind_fail(team, "ABC-12", "build", "auth", "--note", "token expired"))
    assert {k: found[k] for k in ("action", "class", "stage")} == {"action": "stopped", "class": "auth",
                                                                   "stage": "build"}
    assert "role" not in found
    state = state_of(team)
    assert (state["rounds"], state["log"][-1]["what"]) == (1, "build paused (class auth): token expired")
    assert out(team("resume", "ABC-12", "--note", "logged in again")) == before
    assert state_of(team)["log"][-1]["what"] == "resumed build (class auth): logged in again"
    assert state_of(team)["hold"] is None


def test_resume_needs_a_stop(team):
    path = Path(out(team("start", "ABC-12", "--level", 1))["file"])
    before = path.read_bytes()
    refused(team("resume", "ABC-12"), "roles: ABC-12 is not stopped")
    assert path.read_bytes() == before
    refused(team("resume", "ABC-13"), "ABC-13 has no pipeline; run start first")


def test_resume_after_a_schema_stop_starts_the_count_again(team):
    out(team("start", "ABC-12", "--level", 1))
    for _ in range(2):
        kind_fail(team, "ABC-12", "build", "schema", "--role", "dev")
    out(team("resume", "ABC-12"))
    found = out(kind_fail(team, "ABC-12", "build", "schema", "--role", "dev"))
    assert (found["action"], found["stage"]) == ("run", "build")
    assert state_of(team)["strikes"] == {"schema:build:dev": 1}
    assert out(kind_fail(team, "ABC-12", "build", "schema", "--role", "dev"))["action"] == "stopped"


def test_reopen_clears_strikes_but_not_a_stop(team):
    walk(team, "ABC-12", ("start", "--level", 3), ("done", "scope"), ("done", "plan"))
    out(kind_fail(team, "ABC-12", "plan-review", "schema", "--role", "plan_reviewer"))
    out(team("reopen", "ABC-12", "plan"))
    assert state_of(team)["strikes"] == {}
    walk(team, "ABC-12", ("done", "plan"))
    assert out(kind_fail(team, "ABC-12", "plan-review", "schema", "--role", "plan_reviewer"))["action"] == "run"
    out(kind_fail(team, "ABC-12", "plan-review", "auth"))
    out(team("reopen", "ABC-12", "scope"))
    assert out(team("next", "ABC-12"))["action"] == "stopped"


def test_a_failed_review_clears_the_strikes_of_the_stages_it_sends_back(team):
    walk(team, "ABC-12", ("start", "--level", 1), ("done", "build"))
    out(kind_fail(team, "ABC-12", "review", "schema", "--role", "reviewer"))
    out(team("done", "ABC-12", "review", "--fail"))
    assert state_of(team)["strikes"] == {}


def now_at(seconds):
    return {"JSMD_ROLES_NOW": (START + datetime.timedelta(seconds=seconds)).strftime("%Y-%m-%dT%H:%M:%SZ")}


def test_limit_waits_then_retries_and_stops_on_the_third(team):
    out(team("start", "ABC-12", "--level", 1))
    out(go(team, "open", "ABC-12"))
    found = out(kind_fail(team, "ABC-12", "build", "limit", "--wait", 30, "--note", "429", env=now_at(0)))
    assert (found["action"], found["stage"], found["wait_until"]) == ("run", "build", "2026-01-31T09:00:30Z")
    assert out(team("next", "ABC-12")) == found
    assert state_of(team)["log"][-1]["what"] == "build failed (class limit, try 1 of 3, wait until " \
                                                "2026-01-31T09:00:30Z): 429"
    found = out(kind_fail(team, "ABC-12", "build", "limit", "--note", "429 again", env=now_at(0)))
    assert found["wait_until"] == "2026-01-31T09:01:00Z"
    found = out(kind_fail(team, "ABC-12", "build", "limit", "--note", "429 a third time", env=now_at(0)))
    assert {k: found[k] for k in ("action", "class", "stage")} == {"action": "stopped", "class": "limit",
                                                                   "stage": "build"}
    state = state_of(team)
    assert state["log"][-1]["what"] == "build stopped (class limit, try 3 of 3): 429 a third time"
    assert (state["rounds"], state["strikes"], "until" in state["hold"]) == (0, {"limit:build": 3}, False)
    assert out(go(team, "show", "--run", RUN))["run"]["failures_in_row"] == 0
    out(team("resume", "ABC-12"))
    assert state_of(team)["strikes"] == {} and out(team("next", "ABC-12"))["action"] == "run"


def test_a_limit_wait_is_not_resumed_and_a_success_clears_it(team):
    out(team("start", "ABC-12", "--level", 1))
    kind_fail(team, "ABC-12", "build", "limit")
    kind_fail(team, "ABC-12", "build", "limit")
    refused(team("resume", "ABC-12"), "a limit wait ends at ")
    found = out(team("done", "ABC-12", "build"))
    assert found["stage"] == "review" and "wait_until" not in found
    state = state_of(team)
    assert state["strikes"] == {} and state["hold"] is None


def test_reopen_drops_a_limit_wait_on_a_stage_it_takes_back(team):
    walk(team, "ABC-12", ("start", "--level", 2), ("done", "scope"))
    kind_fail(team, "ABC-12", "build", "limit")
    found = out(team("reopen", "ABC-12", "scope"))
    assert found["stage"] == "scope" and "wait_until" not in found
    state = state_of(team)
    assert state["hold"] is None and state["strikes"] == {}


def test_relevel_drops_a_limit_wait_on_a_stage_the_new_level_has_not(team):
    out(team("start", "ABC-12", "--level", 4))
    kind_fail(team, "ABC-12", "situate", "limit")
    found = out(team("relevel", "ABC-12", "--level", 1))
    assert (found["action"], found["stage"]) == ("run", "build") and "wait_until" not in found
    state = state_of(team)
    assert state["hold"] is None and state["strikes"] == {}
    assert "limit wait on situate dropped: level 1, with the item's profile, does not run situate" in [
        entry["what"] for entry in state["log"]]


def test_relevel_keeps_a_stop(team):
    out(team("start", "ABC-12", "--level", 4))
    kind_fail(team, "ABC-12", "situate", "auth")
    assert out(team("relevel", "ABC-12", "--level", 1))["action"] == "stopped"


def test_base_moved_goes_back_to_plan_and_drops_the_page(team):
    at_alignment_gate(team)
    aligned(team, "ABC-12", PAGE)
    out(team("gate", "ABC-12", "plan-review", "--by", "user"))
    found = out(kind_fail(team, "ABC-12", "build", "base-moved", "--note", "main moved"))
    assert (found["action"], found["stage"]) == ("run", "plan")
    state = state_of(team)
    assert [d["stage"] for d in state["done"]] == ["scope"] and state["gates"] == []
    assert state["alignment"] is None and (state["rounds"], state["sent_back"]) == (0, {})
    assert state["log"][-1]["what"] == "build failed (class base-moved), back to plan: main moved"


@pytest.mark.parametrize("level, steps", [(1, []), (2, ["scope"])])
def test_base_moved_goes_back_to_build_where_the_level_has_no_plan(team, level, steps):
    walk(team, "ABC-12", ("start", "--level", level), *[("done", stage) for stage in steps], ("done", "build"))
    found = out(kind_fail(team, "ABC-12", "review", "base-moved"))
    assert (found["action"], found["stage"], found["round"]) == ("run", "build", 1)
    assert [d["stage"] for d in state_of(team)["done"]] == steps


def test_base_moved_before_the_plan_is_refused(team):
    path = Path(out(team("start", "ABC-12", "--level", 3))["file"])
    before = path.read_bytes()
    refused(kind_fail(team, "ABC-12", "scope", "base-moved"),
            "--kind base-moved goes back to plan, and scope comes before it; run scope again")
    assert path.read_bytes() == before


def test_help_names_the_failure_classes():
    text = " ".join(run("--help").stdout.split())
    for part in ("done ITEM STAGE [--n N] [--fail [--kind K [--role R] [--wait S]]] [--note TEXT]",
                 "resume ITEM [--note TEXT]", '{"action": "stopped", class, stage, role, at}', "wait_until",
                 "hold (null, or", "strikes ({", "seq (one more at every done but a --fail with --kind)"):
        assert part in text, part
    assert "  resume ITEM [--note TEXT]" in run("--help").stdout
    done = " ".join(run("done", "--help").stdout.split())
    for part in ("schema: run the role again, the second strike stops", "limit: wait, then run again; the third "
                 "stops", "auth: pause until resume", "base-moved: back to plan, or build", "--role", "--wait",
                 "failure class"):
        assert part in done, part


def test_a_stopped_item_is_reported_before_a_due_confidence_check(team, repo):
    step = to_check(team, situated(), planned([]))
    assert step["action"] == "confidence"
    path = Path(step["file"])
    state = json.loads(path.read_text(encoding="utf-8"))
    state["hold"] = {"stage": "plan-review", "class": "auth", "at": "2026-01-31T09:00:00Z"}
    path.write_text(json.dumps(state), encoding="utf-8")
    found = out(team("next", "ABC-12"))
    assert (found["action"], found["class"], found["stage"]) == ("stopped", "auth", "plan-review")
    refused(confidence(team, "ABC-12", repo), "ABC-12 is stopped on stage plan-review (class auth)")
    out(team("resume", "ABC-12"))
    assert out(team("next", "ABC-12"))["action"] == "confidence"


# go overlap: two items whose plans or ## Touches name the same file never build at once

def test_touched_paths_compare_in_one_normal_form():
    module = load_roles_module()
    for entry in ("./a/x.py", "a/x.py", "- [MODIFY] a/x.py: add a helper", "`a/x.py`", "a/x.py:12", "a/x.py:12-30",
                  "a\\x.py", "[NEW] `a/x.py`: z", "- a/x.py"):
        assert module.touched(entry) == "a/x.py", entry
    assert module.touched("a/") == "a"
    assert module.touched(".") == "" and module.touched("./") == "" and module.touched("- [DELETE] ./: all") == ""
    for blank in ("-   ", "", "  ", "- [NEW] ", "``"):
        assert module.touched(blank) is None, blank
    assert module.overlaps("a", "a/x.py") and module.overlaps("a/", "a/x.py") and module.overlaps("a/x.py", "a/x.py")
    assert not module.overlaps("a/x", "a/x.py") and not module.overlaps("b", "a/x.py")
    assert module.shared(["a/"], ["a/x.py", "b"]) == ["a/x.py"]
    assert module.shared(["a/x.py", "c"], ["b", "c/d/e.py", "a"]) == ["a/x.py", "c/d/e.py"]


def test_a_path_with_a_space_is_read_whole_in_a_plan_and_in_backticks():
    module = load_roles_module()
    for entry in ("Assets/My Game/Player.cs", "./Assets/My Game/Player.cs", "Assets\\My Game\\Player.cs",
                  "Assets/My Game/Player.cs:12-30", "`Assets/My Game/Player.cs`"):
        assert module.touched(entry, listed=True) == "Assets/My Game/Player.cs", entry
    assert module.touched("Assets/My Game/Player.cs: jump", listed=True) == "Assets/My Game/Player.cs*"
    assert module.touched("- [MODIFY] `Assets/My Game/Player.cs`: jump") == "Assets/My Game/Player.cs"
    assert module.touched("Assets/My Game/", listed=True) == module.touched("- [NEW] `Assets/My Game/`: z") \
        == "Assets/My Game"
    assert module.touched("Assets/My Game", listed=True) == "Assets/My Game"
    assert module.touched("Assets/v1.0 Files/a.cs", listed=True) == "Assets/v1.0 Files/a.cs"


def test_an_entry_that_lost_words_is_a_prefix_and_overlaps_every_reading_of_it():
    module = load_roles_module()
    for entry, path in (("- [MODIFY] a/x.py Thing.run: r", "a/x.py*"), ("- a/x.py and b/y.py", "a/x.py*"),
                        ("- [MODIFY] a/Makefile build: r", "a/Makefile*"), ("- [MODIFY] docs/ the intro: r", "docs*"),
                        ("- [MODIFY] Makefile build.release: r", "Makefile*"),
                        ("- [MODIFY] Makefile build/release: r", "Makefile*"),
                        ("- [MODIFY] Assets/My Game/Player.cs: jump", "Assets/My*"), ("- a/x.py: r", "a/x.py"),
                        ("- [MODIFY] docs/Release: notes.md: edit", "docs/Release*"),
                        ("- [MODIFY] src/My Game/../Player.cs: edit", ""),
                        ("- [MODIFY] src/My Game/../../Player.cs: edit", ""), ("- [MODIFY] src/My Game/..:", ""), ("- a/x.py", "a/x.py")):
        assert module.touched(entry) == path, entry
    for entry, path in (("a/x.py", "a/x.py"), ("a/x.py Thing", "a/x.py*"), ("a/x.py (new)", "a/x.py*"),
                        ("docs/v1.beta notes", "docs/v1.beta*"), ("a/x.py: r", "a/x.py*"),
                        ("docs/Release: notes.md", "docs/Release*")):
        assert module.touched(entry, listed=True) == path, entry
    for one, other in (("Makefile*", "Makefile"), ("Assets/My*", "Assets/My Game/Player.cs"), ("Assets/My*", "Assets"),
                       ("docs/v1.beta*", "docs/v1.beta notes/page.md"), ("a/x.py*", "a/x.py"), ("a/x*", "a/x.py*"),
                       ("docs/Release*", "docs/Release: notes.md"), ("", "Player.cs")):
        assert module.overlaps(one, other) and module.overlaps(other, one), (one, other)
    for one, other in (("Makefile*", "src/Makefile"), ("a/x.py*", "a/y.py"), ("Assets/My*", "Assets/Other/a.cs"),
                       ("a/x.py", "a/x.pyi")):
        assert not module.overlaps(one, other) and not module.overlaps(other, one), (one, other)


def stage_file(folder, name, data):
    (folder / "stages").mkdir(parents=True, exist_ok=True)
    path = folder / "stages" / name
    path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
    return path


def touches(*lines, before="# Ask\n\nDo it.\n\n", after="\n## Other\n\n- [MODIFY] z/z.py: not a touch\n"):
    return before + "## Touches\n\n" + "".join(f"{line}\n" for line in lines) + after


def test_item_files_union_the_latest_plan_and_touches(tmp_path):
    module = load_roles_module()
    raw = json.loads((MOD / "roles.json").read_text(encoding="utf-8"))
    folder = tmp_path / "item"
    folder.mkdir()
    assert module.item_files(folder, raw, None) == (None, "names no files")
    stage_file(folder, "1-plan-plan.json", {"files": ["a/x.py"]})
    stage_file(folder, "request.md", touches("- [NEW] b/y.py: z"))
    assert module.item_files(folder, raw, None) == (["a/x.py", "b/y.py"], None)
    stage_file(folder, "9-plan-plan.json", {"files": ["c/z.py"]})
    stage_file(folder, "10-plan-plan.json", {"files": ["d/w.py"]})
    assert module.item_files(folder, raw, None) == (["b/y.py", "d/w.py"], None)
    stage_file(folder, "11-plan-review-plan_reviewer.json", {"files": ["e/v.py"]})
    assert module.item_files(folder, raw, None) == (["b/y.py", "d/w.py"], None)
    elsewhere = tmp_path / "ticket.md"
    elsewhere.write_text(touches("- f/u.py"), encoding="utf-8")
    assert module.item_files(folder, raw, elsewhere) == (["d/w.py", "f/u.py"], None)
    stage_file(folder, "12-plan-plan.json", {"steps": []})
    assert module.item_files(folder, raw, None) == (["b/y.py"], None)
    stage_file(folder, "13-plan-plan.json", {"files": {"a": 1}})
    assert module.item_files(folder, raw, None) == (None, "its plan's files are not a list of paths")
    stage_file(folder, "14-plan-plan.json", "not json")
    assert module.item_files(folder, raw, None) == (None, "its plan reply 14-plan-plan.json is not one JSON object")
    stage_file(folder, "15-plan-plan.json", {"files": ["."]})
    assert module.item_files(folder, raw, None) == (None, "its plan names the whole repository")
    stage_file(folder, "16-plan-plan.json", {"files": ["g/t.py"]})
    stage_file(folder, "request.md", touches("- [MODIFY] ./: everything"))
    assert module.item_files(folder, raw, None) == (None, "its Touches names the whole repository")


def test_the_plan_prompt_asks_for_files_as_paths(roles):
    brief = out(roles("brief", "plan", "--level", 3, "--item", "X", *VARS))
    assert "one per entry, relative to the root, a folder with a trailing `/`" in " ".join(brief["prompt"].split())


def test_reply_refuses_plan_files_that_are_not_paths(team):
    step = walk(team, "ABC-12", ("start", "--level", 3), ("done", "scope"))
    for files in ({"a": 1}, ["a/x.py", 3], ["  "], "a/x.py"):
        reply_refused(reply(team, "ABC-12", "plan", "plan", {**planned([]), "files": files}, "--n", step["n"]),
                      "roles: plan: files is not a list of repository paths; nothing was saved")
        assert not (item_dir(team, "ABC-12") / "stages").exists()
    no_files = {key: value for key, value in planned([]).items() if key != "files"}
    saved(reply(team, "ABC-12", "plan", "plan", no_files, "--n", step["n"]))
    found = saved(reply(team, "ABC-12", "plan", "plan", {**planned([]), "files": ["a/x.py"]}, "--n", step["n"]))
    assert Path(found["file"]).name == f"{step['n']}-plan-plan.json"


def go_record(**more):
    return {"items": ["ABC-1"], "profile": None, "opened_at": minute(0), "waits": [], "failures_in_row": 0,
            "results": {}, **more}


def test_a_run_record_takes_an_optional_builds(team):
    (team.state / "go").mkdir(parents=True)
    claim = {"dir": None, "request": None, "at": minute(0)}
    run_file(team).write_text(json.dumps(go_record(builds={"ABC-1": claim})), encoding="utf-8")
    assert out(go(team, "show", "--run", RUN))["run"]["builds"] == {"ABC-1": claim}
    for builds in ({"ZZZ-9": claim}, {"ABC-1": {**claim, "at": 5}}, {"ABC-1": {**claim, "dir": "rel/dir"}},
                   {"ABC-1": {"dir": None, "at": minute(0)}}, ["ABC-1"]):
        text = json.dumps(go_record(builds=builds))
        run_file(team).write_text(text, encoding="utf-8")
        refused(go(team, "show"), "builds is not an object from the run's items to {dir, request, at}")
        assert run_file(team).read_text(encoding="utf-8") == text


def with_git(settings, team, git, profiles=None):
    """The team fixture's settings with this git section (a worktree.use string, or the whole object)."""
    roles_settings = {"state_dir": str(team.state), **({"profiles": profiles} if profiles else {})}
    section = {"worktree": {"use": git}} if isinstance(git, str) else git
    return settings({"mods": {"roles": {"settings": roles_settings}}, "git": section})


def overlap(team, item, *args, at=0):
    return out(go(team, "overlap", item, "--run", RUN, *args, at=at))


def build_items(team, *items, profile=None, plans=None):
    """Start each item at level 1 (next: run build), give it a plan reply naming these files, and open one run."""
    for item in items:
        out(team("start", item, "--level", 1, *(["--profile", profile] if profile else [])))
        if plans and item in plans:
            stage_file(item_dir(team, item), "1-plan-plan.json", {"files": plans[item]})
    out(go(team, "open", *items, *(["--profile", profile] if profile else [])))


def go_builds(team):
    return json.loads(run_file(team).read_text(encoding="utf-8")).get("builds")


def granted(found, parallel=True):
    assert found["build"] is True and found["parallel"] is parallel, found
    assert found["waits_on"] == [] and found["line"] is None, found


def held(found, line):
    assert found["build"] is False and found["parallel"] is True, found
    assert found["line"] == line, found


def test_go_overlap_holds_the_second_item_on_the_same_file_until_the_first_build_is_done(settings, team):
    with_git(settings, team, "parallel")
    build_items(team, "A-1", "B-1", plans={"A-1": ["a/x.py", "c.py"], "B-1": ["a/x.py"]})
    found = overlap(team, "A-1")
    assert found == {"item": "A-1", "build": True, "parallel": True, "waits_on": [], "line": None}
    assert list(go_builds(team)) == ["A-1"]
    found = overlap(team, "B-1")
    held(found, "B-1 waits for A-1: both touch a/x.py")
    assert found["waits_on"] == [{"item": "A-1", "files": ["a/x.py"], "reason": "both touch a/x.py"}]
    assert list(go_builds(team)) == ["A-1"]
    out(team("done", "A-1", "build"))
    granted(overlap(team, "B-1"))
    assert list(go_builds(team)) == ["A-1", "B-1"]


def test_go_overlap_items_back_on_build_never_hold_each_other_forever(settings, team):
    with_git(settings, team, "always")
    build_items(team, "A-1", "B-1", plans={"A-1": ["a/x.py"], "B-1": ["a/x.py"]})
    granted(overlap(team, "A-1"))
    walk(team, "A-1", ("done", "build"))
    granted(overlap(team, "B-1"))
    walk(team, "B-1", ("done", "build"))
    walk(team, "A-1", ("done", "review", "--fail"))
    walk(team, "B-1", ("done", "review", "--fail"))
    held(overlap(team, "A-1"), "A-1 waits for B-1: both touch a/x.py")
    granted(overlap(team, "B-1"))
    held(overlap(team, "A-1"), "A-1 waits for B-1: both touch a/x.py")
    out(team("done", "B-1", "build"))
    granted(overlap(team, "A-1"))


def test_go_overlap_an_item_with_a_result_holds_nothing(settings, team):
    with_git(settings, team, "parallel")
    build_items(team, "A-1", "B-1", plans={"A-1": ["a/x.py"], "B-1": ["a/"]})
    granted(overlap(team, "B-1"))
    held(overlap(team, "A-1"), "A-1 waits for B-1: both touch a/x.py")
    out(go(team, "result", "B-1", "failed", "--run", RUN))
    granted(overlap(team, "A-1"))


def test_go_overlap_a_parked_item_holds_nothing(settings, team):
    with_git(settings, team, "parallel")
    build_items(team, "A-1", "B-1", plans={"A-1": ["a/x.py"], "B-1": ["a/"]})
    granted(overlap(team, "B-1"))
    held(overlap(team, "A-1"), "A-1 waits for B-1: both touch a/x.py")
    out(go(team, "result", "B-1", "parked", "--reason", "waits on a key", "--run", RUN))
    granted(overlap(team, "A-1"))


def test_go_overlap_an_unparked_item_holds_again(settings, team):
    with_git(settings, team, "parallel")
    build_items(team, "A-1", "B-1", plans={"A-1": ["a/x.py"], "B-1": ["a/"]})
    granted(overlap(team, "B-1"))
    held(overlap(team, "A-1"), "A-1 waits for B-1: both touch a/x.py")
    out(go(team, "result", "B-1", "parked", "--reason", "waits on a key", "--run", RUN))
    granted(overlap(team, "A-1"))
    out(go(team, "unpark", "B-1", "--run", RUN))
    held(overlap(team, "A-1"), "A-1 waits for B-1: both touch a/x.py")


@pytest.mark.parametrize("serial", [False, True])
def test_go_overlap_refuses_a_parked_item_its_own_build_until_unpark(settings, team, serial):
    with_git(settings, team, "never" if serial else "parallel")
    build_items(team, "A-1", "B-1", plans={"A-1": ["a/x.py"], "B-1": ["a/x.py"]})
    out(go(team, "result", "A-1", "parked", "--reason", "waits on a key", "--run", RUN))
    before = run_file(team).read_text(encoding="utf-8")
    refused(go(team, "overlap", "A-1", "--run", RUN), "roles: A-1 is parked in the run; go unpark it before its build")
    assert run_file(team).read_text(encoding="utf-8") == before
    granted(overlap(team, "B-1")) if not serial else overlap(team, "B-1")
    out(go(team, "unpark", "A-1", "--run", RUN))
    if not serial:
        held(overlap(team, "A-1"), "A-1 waits for B-1: both touch a/x.py")


def test_run_id_names_the_checkout_so_two_repositories_never_share_an_id(tmp_path):
    first, second, spaced = tmp_path / "first" / "api", tmp_path / "second" / "api", tmp_path / "my app"
    for folder in (first, second, spaced):
        folder.mkdir(parents=True)
    ids = [out(run("run-id", "T-001", "--repo", str(folder)))["id"] for folder in (first, second, spaced)]
    assert ids[0].startswith("api-") and ids[0].endswith("-T-001") and ids[0] != ids[1]
    assert ids[2].startswith("my-app-")
    assert ids == [out(run("run-id", "T-001", "--repo", str(folder)))["id"] for folder in (first, second, spaced)]
    refused(run("run-id", "T-001", "--repo", str(tmp_path / "none")), f"roles: {tmp_path / 'none'} is not a folder")
    refused(run("run-id", "_x", "--repo", str(first)), "roles: '_x' is not an item id")


def test_run_id_gives_a_linked_worktree_and_a_subfolder_the_main_checkouts_id(tmp_path):
    main, linked = tmp_path / "shop", tmp_path / "trees" / "feat-x"
    (main / "src").mkdir(parents=True)
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com"]
    subprocess.run([*git, "init", "-q", str(main)], check=True)
    subprocess.run([*git, "-C", str(main), "commit", "-q", "--allow-empty", "-m", "start"], check=True)
    subprocess.run([*git, "-C", str(main), "worktree", "add", "-q", "-b", "feat-x", str(linked)], check=True)
    ids = {out(run("run-id", "T-004", "--repo", str(folder)))["id"] for folder in (main, main / "src", linked)}
    assert len(ids) == 1 and ids.pop().startswith("shop-")


def test_go_extend_needs_minutes_or_the_breaker_and_counts_from_the_minutes_worked(settings, team):
    out(team("start", "A-1", "--level", 1))
    out(go(team, "open", "A-1", "--max-minutes", 60))
    refused(go(team, "extend", "--run", RUN), "roles: go extend needs --minutes N, --reset-breaker, or both")
    out(go(team, "extend", "--reset-breaker", "--run", RUN))
    assert json.loads(run_file(team).read_text(encoding="utf-8"))["max_minutes"] == 60
    out(go(team, "extend", "--minutes", 30, "--run", RUN, at=90))
    shown = out(go(team, "show", "--run", RUN, at=90))
    assert shown["limit"]["max_minutes"] == 120 and shown["stop"] is None


def test_go_overlap_reads_touches_and_compares_the_normal_form(settings, team):
    with_git(settings, team, "parallel")
    build_items(team, "A-1", "B-1", "C-1", plans={"A-1": ["./a/x.py"]})
    stage_file(item_dir(team, "B-1"), "request.md", touches("- [MODIFY] a/x.py: r"))
    ticket = team.state.parent / "C-1.md"
    ticket.write_text(touches("- `a\\x.py`: r"), encoding="utf-8")
    granted(overlap(team, "A-1"))
    held(overlap(team, "B-1"), "B-1 waits for A-1: both touch a/x.py")
    held(overlap(team, "C-1", "--request", ticket), "C-1 waits for A-1: both touch a/x.py")


def test_go_overlap_compares_paths_with_spaces_whole(settings, team):
    with_git(settings, team, "parallel")
    build_items(team, "A-1", "B-1", "C-1", plans={"A-1": ["Assets/My Game/Player.cs"], "C-1": ["Assets/My Level.unity"]})
    stage_file(item_dir(team, "B-1"), "request.md", touches("- [MODIFY] `Assets/My Game/Player.cs`: jump"))
    granted(overlap(team, "A-1"))
    held(overlap(team, "B-1"), "B-1 waits for A-1: both touch Assets/My Game/Player.cs")
    granted(overlap(team, "C-1"))


def test_go_overlap_lets_items_with_no_file_in_common_build_together(settings, team):
    with_git(settings, team, "parallel")
    build_items(team, "A-1", "B-1", "C-1", plans={"A-1": ["a/x.py"], "B-1": ["b/y.py"]})
    no_files = {key: value for key, value in planned([]).items() if key != "files"}
    stage_file(item_dir(team, "C-1"), "1-plan-plan.json", no_files)
    stage_file(item_dir(team, "C-1"), "request.md", touches("- [NEW] c/z.py: new"))
    for item in ("A-1", "B-1", "C-1"):
        granted(overlap(team, item))
    assert list(go_builds(team)) == ["A-1", "B-1", "C-1"]
    assert all(claim["dir"] is None and claim["request"] is None and claim["at"] == minute(0)
               for claim in go_builds(team).values())


def test_go_overlap_reads_the_latest_plan_at_every_call(settings, team):
    with_git(settings, team, "parallel")
    build_items(team, "A-1", "B-1", "C-1", plans={"A-1": ["a/x.py"], "B-1": ["a/x.py"], "C-1": ["c/z.py"]})
    granted(overlap(team, "A-1"))
    held(overlap(team, "B-1"), "B-1 waits for A-1: both touch a/x.py")
    stage_file(item_dir(team, "B-1"), "2-plan-plan.json", {"files": ["b/y.py"]})
    granted(overlap(team, "B-1"))
    stage_file(item_dir(team, "C-1"), "2-plan-plan.json", {"files": ["b/"]})
    found = overlap(team, "C-1")
    held(found, "C-1 waits for B-1: both touch b/y.py")


def test_go_overlap_holds_an_item_with_no_files_or_the_whole_repository_against_every_build(settings, team):
    with_git(settings, team, "parallel")
    build_items(team, "A-1", "B-1", "X-1", "R-1", "C-1",
                plans={"A-1": ["a/x.py"], "B-1": ["b/y.py"], "R-1": ["."], "C-1": ["c/z.py"]})
    granted(overlap(team, "A-1"))
    granted(overlap(team, "B-1"))
    found = overlap(team, "X-1")
    held(found, "X-1 waits for A-1: X-1 names no files")
    assert [entry["item"] for entry in found["waits_on"]] == ["A-1", "B-1"]
    assert found["waits_on"][1] == {"item": "B-1", "files": [], "reason": "X-1 names no files"}
    held(overlap(team, "R-1"), "R-1 waits for A-1: R-1's plan names the whole repository")
    stage_file(item_dir(team, "A-1"), "2-plan-plan.json", {"files": {"a": 1}})
    found = overlap(team, "C-1")
    held(found, "C-1 waits for A-1: A-1's plan's files are not a list of paths")
    assert [entry["item"] for entry in found["waits_on"]] == ["A-1"]


@pytest.mark.parametrize("case", ["parallel-false", "max-parallel-1", "never", "no-worktree", "empty-worktree",
                                  "no-git", "no-settings"])
def test_go_overlap_in_serial_mode_lets_each_build_and_records_nothing(settings, team, tmp_path, case):
    profiles = {"one": {"parallel": False}, "single": {"max_parallel": 1}}
    profile = {"parallel-false": "one", "max-parallel-1": "single"}.get(case)
    git = {"never": "never", "no-worktree": {"base": "main"}, "empty-worktree": {"worktree": {}}}.get(case, "always")
    with_git(settings, team, git, profiles)
    if case == "no-git":
        with_profiles(settings, team, profiles)
    env = {}
    if case == "no-settings":
        env = {"JSMD_CONFIG": str(tmp_path / "missing.json"), "XDG_STATE_HOME": str(team.state.parent / "xdg")}
        team.state = team.state.parent / "xdg" / "jsmd" / "roles"
        team.env = {**team.env, **env}
    build_items(team, "A-1", "B-1", profile=profile, plans={"A-1": ["a/x.py"], "B-1": ["a/x.py"]})
    for item in ("A-1", "B-1"):
        found = overlap(team, item)
        assert found == {"item": item, "build": True, "parallel": False, "waits_on": [], "line": None}
    assert go_builds(team) is None


def test_go_overlap_refuses_an_item_not_on_build_or_not_in_the_run(settings, team):
    with_git(settings, team, "parallel")
    build_items(team, "A-1", plans={"A-1": ["a/x.py"]})
    refused(go(team, "overlap", "Z-9", "--run", RUN), "roles: Z-9 is not an item of the run; its items: A-1")
    out(team("done", "A-1", "build"))
    refused(go(team, "overlap", "A-1", "--run", RUN), "roles: next for A-1 is to run stage review, not go overlap")
    refused(go(team, "overlap", "A-1"), "roles: --run ID names the run")


def test_go_overlap_records_the_dir_and_request_its_blockers_read(settings, team, tmp_path):
    with_git(settings, team, "parallel")
    folder = tmp_path / "a-folder"
    folder.mkdir()
    out(team("start", "A-1", "--level", 1, "--dir", folder))
    out(team("start", "B-1", "--level", 1))
    stage_file(item_dir(team, "B-1"), "1-plan-plan.json", {"files": ["a/x.py"]})
    ticket = tmp_path / "A-1.md"
    ticket.write_text(touches("- [MODIFY] a/x.py: r"), encoding="utf-8")
    out(go(team, "open", "A-1", "B-1"))
    granted(overlap(team, "A-1", "--dir", folder, "--request", ticket))
    assert go_builds(team)["A-1"] == {"dir": str(folder.resolve()), "request": str(ticket.resolve()),
                                      "at": minute(0)}
    held(overlap(team, "B-1"), "B-1 waits for A-1: both touch a/x.py")


def test_item_files_takes_only_dash_bullets_from_touches_and_names_an_unreadable_request(tmp_path):
    module = load_roles_module()
    raw = json.loads((MOD / "roles.json").read_text(encoding="utf-8"))
    folder = tmp_path / "item"
    stage_file(folder, "request.md", touches("---", "- a/x.py", "-b/y.py", "--- c", "* d.py"))
    assert module.item_files(folder, raw, None) == (["a/x.py"], None)
    (folder / "stages" / "request.md").write_bytes(b"## Touches\n\n- a/\xff.py\n")
    assert module.item_files(folder, raw, None) == (None, "its request cannot be read")
    (folder / "stages" / "request.md").unlink()
    (folder / "stages" / "request.md").mkdir()
    assert module.item_files(folder, raw, None) == (None, "its request cannot be read")


# orchestrate auto (SKILLS-36): the template's own commands against roles.py

AUTO = MOD / "templates" / "orchestrate-auto.md"


def test_orchestrate_auto_run_keeps_its_own_limit_and_stops_past_it(settings, team):
    assert "go open --profile <name> --max-minutes 600" in " ".join(AUTO.read_text(encoding="utf-8").split())
    with_limits(settings, team, max_minutes=60)
    auto = out(go(team, "open", "A-1", "--max-minutes", 600))["id"]
    plain = out(go(team, "open", "B-1", at=1))["id"]
    assert auto != plain
    for at in (241, 600):
        shown = out(go(team, "show", "--run", auto, at=at))
        assert (shown["stop"], shown["limit"]) == (None, {"max_minutes": 600, "from": "run"}), at
    assert out(go(team, "show", "--run", auto, at=601))["stop"] == "minutes"
    shown = out(go(team, "show", "--run", plain, at=62))
    assert (shown["stop"], shown["limit"]) == ("minutes", {"max_minutes": 60, "from": "settings"})
    assert out(go(team, "show", "--run", plain, at=61))["stop"] is None


@pytest.mark.parametrize("unpark", [True, False])
def test_orchestrate_auto_return_path_reruns_and_holds_overlap(settings, team, unpark):
    with_git(settings, team, "parallel")
    build_items(team, "B-1", "C-1", plans={"B-1": ["a/x.py"], "C-1": ["a/x.py"]})
    granted(overlap(team, "B-1"))
    out(team("done", "B-1", "build"))
    out(go(team, "result", "B-1", "parked", "--reason", "tests fail", "--run", RUN))
    out(team("reopen", "B-1", "build", "--note", "tests fail"))  # the template's step 7
    if unpark:
        out(go(team, "unpark", "B-1", "--run", RUN))
        held(overlap(team, "C-1"), "C-1 waits for B-1: both touch a/x.py")
        shown = out(go(team, "show", "--run", RUN))["run"]
        assert "B-1" not in shown["parked"] and "B-1" not in shown["results"]
        found = out(team("next", "B-1"))
        assert (found["action"], found["stage"]) == ("run", "build")
        out(team("done", "B-1", "build"))
        granted(overlap(team, "C-1"))
    else:
        granted(overlap(team, "C-1"))  # still parked: go overlap skips it, the gap go unpark closes


# the refine stage: its reply, its gate, and drop

def refined(readiness="ready", needs=(), problem=None):
    checks = [{"check": name, "result": "problem" if name == problem else "ok", "evidence": f"cited: s1 for {name}"}
              for name in ("sense", "motivation", "fit", "ambiguity", "blockers")]
    return {"readiness": readiness, "checks": checks, "needs": list(needs),
            "constraints": [{"what": "the deploy needs a key", "evidence": "cited: docs/deploy.md:4"}],
            "verdict": "pass" if readiness == "ready" else "fail", "not_checked": [], "scope_check": IN_SCOPE}


def needing(kind):
    return {"kind": kind, "what": f"a {kind}", "evidence": "ran: grep -n flag src/cache.py", "owner": "user",
            "recommendation": "go on"}


def at_refine(team, item="ABC-12", level=4):
    return walk(team, item, ("start", "--level", level), ("done", "situate"), ("done", "scope"))


@pytest.mark.parametrize("readiness, needs, problem", [
    ("ready", [], None), ("ask", [needing("decision"), needing("fact")], "ambiguity"),
    ("blocked", [needing("decision"), needing("prerequisite")], "blockers"),
    ("not-fit", [needing("prerequisite"), needing("fit")], "fit")])
def test_reply_saves_a_refine_reply_whose_readiness_follows_its_needs(team, readiness, needs, problem):
    step = at_refine(team)
    assert (step["stage"], [r["role"] for r in step["roles"]]) == ("refine", ["refine"])
    saved(reply(team, "ABC-12", "refine", "refine", refined(readiness, needs, problem), "--n", step["n"]))


@pytest.mark.parametrize("change, error", [
    (lambda r: r.update(readiness="maybe"), "readiness must be one of ready, ask, blocked, not-fit, not maybe"),
    (lambda r: r.update(readiness="ask", verdict="fail"), "readiness is ask, but its needs make it ready"),
    (lambda r: r.update(verdict="fail"), "verdict is fail, but readiness ready makes it pass"),
    (lambda r: r.update(needs=[needing("fit")], readiness="not-fit", verdict="fail"),
     "needs are listed, but no check found a problem"),
    (lambda r: r.update(needs=[{**needing("decision"), "kind": "taste"}]), "needs: taste is not one of decision"),
    (lambda r: r.update(needs=[{**needing("decision"), "evidence": "it seems so"}]),
     "needs.0.evidence must start with cited: or ran:"),
    (lambda r: r["constraints"].append({"what": "x"}), "constraints.1 must be an object with what, evidence"),
    (lambda r: r["checks"].pop(), "checks has no entry for blockers"),
    (lambda r: r["checks"].append(r["checks"][0]), "checks holds sense twice"),
    (lambda r: r["checks"][0].update(result="fine"), "checks: sense must be ok or problem"),
    (lambda r: r.update(checks="all ok"), "checks must be a list"),
    (lambda r: r["checks"][1].update(result="problem"),
     "each check with a problem needs one entry in needs at least: 1 problems, 0 needs"),
    (lambda r: r.update(note="x"), "unknown field note"),
    (lambda r: r.pop("not_checked"), "not_checked must be a list"),
    (lambda r: r["constraints"][0].update(evidence="ran: "), "constraints.0.evidence must start with cited: or ran: "
                                                             "and say what after it"),
])
def test_reply_refuses_a_malformed_refine_reply(team, change, error):
    step = at_refine(team)
    data = refined()
    change(data)
    reply_refused(reply(team, "ABC-12", "refine", "refine", data, "--n", step["n"]), f"roles: refine: {error}")


def test_the_refine_gate_waits_after_refine_and_passes_by_the_role(team):
    step = at_refine(team)
    saved(reply(team, "ABC-12", "refine", "refine", refined(), "--n", step["n"]))
    step = out(team("done", "ABC-12", "refine", "--n", step["n"], "--note", "ready"))
    assert (step["action"], step["after"], step["who"], step["alignment"]) == ("gate", "refine", "refine", False)
    step = walk(team, "ABC-12", ("gate", "refine", "--by", "refine"))
    assert step["stage"] == "plan" and "passed_by" not in state_of(team)["gates"][0]


@pytest.mark.parametrize("readiness, needs, problem", [
    ("not-fit", [needing("fit")], "fit"), ("ask", [needing("decision")], "ambiguity")])
def test_the_refine_gate_is_not_passed_by_a_role_whose_reply_says_fail(team, readiness, needs, problem):
    step = at_refine(team)
    saved(reply(team, "ABC-12", "refine", "refine", refined(readiness, needs, problem), "--n", step["n"]))
    walk(team, "ABC-12", ("done", "refine"))
    before = state_of(team)
    refused(team("gate", "ABC-12", "refine", "--by", "refine"),
            "roles: refine passes the gate after refine only with verdict pass, and its last reply has verdict fail; "
            "ask the user, then gate ABC-12 refine --by user --who refine")
    assert state_of(team) == before
    step = walk(team, "ABC-12", ("reopen", "refine"))
    saved(reply(team, "ABC-12", "refine", "refine", refined(), "--n", step["n"]))
    step = walk(team, "ABC-12", ("done", "refine"), ("gate", "refine", "--by", "refine"))
    assert step["stage"] == "plan", "the later reply, a pass, is the one read"


def test_the_refine_gate_says_a_reply_saved_before_the_record_must_be_saved_again(team):
    step = at_refine(team)
    saved(reply(team, "ABC-12", "refine", "refine", refined(), "--n", step["n"]))
    walk(team, "ABC-12", ("done", "refine"))
    path = next(team.state.glob("items/ABC-12-*/pipeline.json"))
    state = json.loads(path.read_text(encoding="utf-8"))
    del state["replies"]  # as an earlier roles.py left it
    path.write_text(json.dumps(state), encoding="utf-8")
    refused(team("gate", "ABC-12", "refine", "--by", "refine"),
            "roles: refine passes the gate after refine only with verdict pass, and its reply file was saved before "
            "replies were recorded, so reply must save it again; ask the user, then gate ABC-12 refine --by user --who "
            "refine")


def test_level_5_asks_the_user_after_refine_even_when_it_is_ready(team):
    step = at_refine(team, level=5)
    saved(reply(team, "ABC-12", "refine", "refine", refined(), "--n", step["n"]))
    step = walk(team, "ABC-12", ("done", "refine"), ("gate", "refine", "--by", "refine"))
    assert (step["action"], step["after"], step["who"]) == ("gate", "refine", "user")
    assert walk(team, "ABC-12", ("gate", "refine", "--by", "user", "--who", "user"))["stage"] == "plan"


def test_drop_closes_the_item_and_every_change_after_it_is_refused(team):
    step = at_refine(team)
    missing = team("drop", "ABC-12")
    assert missing.returncode == 2 and "--note" in missing.stderr
    refused(team("drop", "ABC-12", "--note", "cancelled\n"), "roles: --note must be one line, with no line break")
    found = out(team("drop", "ABC-12", "--note", "the export already exists"))
    assert {k: found[k] for k in ("action", "note")} == {"action": "dropped", "note": "the export already exists"}
    assert out(team("next", "ABC-12")) == found
    state = state_of(team)
    assert state["dropped"]["note"] == "the export already exists" and state["log"][-1]["what"] == (
        "dropped: the export already exists")
    for call in (("done", "ABC-12", "refine", "--n", step["n"]), ("reopen", "ABC-12", "scope"), ("resume", "ABC-12"),
                 ("relevel", "ABC-12", "--level", 3), ("gate", "ABC-12", "refine", "--by", "user"),
                 ("drop", "ABC-12", "--note", "again"), ("confidence", "ABC-12", "--repo", ".")):
        refused(team(*call), "roles: ABC-12 was dropped at")
    for result in (reply(team, "ABC-12", "refine", "refine", refined(), "--n", step["n"]), align(team, "ABC-12", PAGE)):
        assert result.returncode == 1 and b"was dropped at" in result.stderr, result.stderr
    assert out(team("status", "ABC-12"))["next"]["action"] == "dropped"


def test_drop_is_refused_once_the_item_is_finished(team):
    walk(team, "ABC-12", ("start", "--level", 1), ("done", "build"), ("done", "review"))
    refused(team("drop", "ABC-12", "--note", "too late"), "roles: ABC-12 is finished; there is nothing left to drop")


def test_a_state_with_a_malformed_dropped_is_refused(team):
    out(team("start", "ABC-12", "--level", 1))
    path = Path(out(team("status", "ABC-12"))["file"])
    state = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps({**state, "dropped": {"at": "now"}}), encoding="utf-8")
    refused(team("next", "ABC-12"), "dropped is neither null nor an object with at and note")
    path.write_text(json.dumps({k: v for k, v in state.items() if k != "dropped"}), encoding="utf-8")
    assert out(team("next", "ABC-12"))["stage"] == "build", "a state written before dropped reads it as null"


def test_go_result_dropped_leaves_the_breaker_and_unparks(team):
    out(go(team, "open", "A-1", "A-2"))
    out(go(team, "result", "A-1", "failed", "--run", RUN))
    out(go(team, "result", "A-2", "parked", "--reason", "waits on a key", "--run", RUN))
    found = out(go(team, "result", "A-2", "dropped", "--run", RUN))["run"]
    assert (found["results"], found["parked"], found["failures_in_row"]) == ({"A-1": "failed", "A-2": "dropped"},
                                                                              {}, 1)


def test_drop_while_stopped_and_with_its_profile_gone_reads_without_writing(settings, team):
    with_profiles(settings, team, {"work": {}})
    walk(team, "ABC-12", ("start", "--level", 3, "--profile", "work"), ("done", "scope", "--fail", "--kind", "auth"))
    assert out(team("next", "ABC-12"))["action"] == "stopped"
    out(team("drop", "ABC-12", "--note", "not needed any more"))
    path = Path(out(team("status", "ABC-12"))["file"])
    before = path.read_bytes()
    with_profiles(settings, team, {})
    assert out(team("next", "ABC-12"))["action"] == "dropped"
    for args in ((), ("--read-only",)):
        assert out(team("status", "ABC-12", *args))["next"]["note"] == "not needed any more"
    assert path.read_bytes() == before


def test_an_item_built_before_the_map_gained_refine_does_not_run_it(team, copy):
    def old(data):
        level = data["levels"]["4"]
        level["stages"] = [stage for stage in level["stages"] if stage["stage"] != "refine"]
        level["gates"] = [gate for gate in level["gates"] if gate["after"] != "refine"]
    path = copy(old)
    walk(team, "ABC-12", ("start", "--level", 4, "--map", path), ("done", "situate", "--map", path),
         ("done", "scope", "--map", path), ("done", "plan", "--map", path), ("done", "plan-review", "--map", path),
         ("gate", "plan-review", "--by", "user", "--map", path), ("done", "build", "--map", path))
    assert out(team("next", "ABC-12"))["stage"] == "review", "the shipped map, with refine, skips it after build"
    step = out(team("done", "ABC-12", "review", "--fail"))
    assert (step["stage"], step["round"]) == ("build", 2), "a failed review keeps it skipped"
    walk(team, "ABC-13", ("start", "--level", 4, "--map", path), ("done", "situate", "--map", path),
         ("done", "scope", "--map", path), ("done", "plan", "--map", path))
    assert out(team("next", "ABC-13"))["stage"] == "refine", "before build it still runs, after the plan"


def test_a_relevel_after_build_runs_the_planning_stages_no_later_stage_ran_past(team):
    walk(team, "ABC-12", ("start", "--level", 1), ("done", "build"))
    assert out(team("relevel", "ABC-12", "--level", 4))["stage"] == "situate", "nothing ran past them"
    walk(team, "ABC-13", ("start", "--level", 3), ("done", "scope"), ("done", "plan"), ("done", "plan-review"),
         ("gate", "plan-review", "--by", "user"), ("done", "build"))
    found = out(team("relevel", "ABC-13", "--level", 4))
    assert found["stage"] == "review", "situate and refine come before stages already done and built on"


def test_reopen_scope_at_a_lower_level_takes_out_the_refine_done_at_a_higher_one(team):
    walk(team, "ABC-12", ("start", "--level", 4), ("done", "situate"), ("done", "scope"), ("done", "refine"),
         ("gate", "refine", "--by", "user"), ("relevel", "--level", 3))
    walk(team, "ABC-12", ("reopen", "scope"), ("done", "scope"))
    state = state_of(team)
    assert [d["stage"] for d in state["done"]] == ["situate", "scope"] and state["gates"] == []
    assert out(team("relevel", "ABC-12", "--level", 4))["stage"] == "refine"


def test_a_plan_done_before_refine_reopens_behind_its_gate(team, copy):
    def old(data):
        level = data["levels"]["4"]
        level["stages"] = [stage for stage in level["stages"] if stage["stage"] != "refine"]
        level["gates"] = [gate for gate in level["gates"] if gate["after"] != "refine"]
    path = copy(old)
    walk(team, "ABC-12", ("start", "--level", 4, "--map", path), ("done", "situate", "--map", path),
         ("done", "scope", "--map", path), ("done", "plan", "--map", path))
    step = out(team("next", "ABC-12"))
    saved(reply(team, "ABC-12", "refine", "refine", refined(), "--n", step["n"]))
    step = walk(team, "ABC-12", ("done", "refine"), ("reopen", "plan"))
    assert (step["action"], step["after"], step["who"]) == ("gate", "refine", "refine")
    step = out(team("gate", "ABC-12", "refine", "--by", "refine"))
    assert step["stage"] == "plan", "the plan runs again, with refine's constraints"


def test_a_dropped_item_reads_with_no_map(team):
    out(team("start", "ABC-12", "--level", 1))
    out(team("drop", "ABC-12", "--note", "not needed"))
    for call in (("next", "ABC-12"), ("status", "ABC-12"), ("status", "ABC-12", "--read-only")):
        result = out(team(*call, "--map", "/nowhere/roles.json"))
        assert (result.get("next") or result)["action"] == "dropped"


def test_a_dropped_item_with_its_page_and_a_changed_profile_is_left_as_it_is(settings, team):
    with_profiles(settings, team, {"work": {}})
    walk(team, "ABC-12", ("start", "--level", 3, "--profile", "work"), ("done", "scope"), ("done", "plan"),
         ("done", "plan-review"))
    aligned(team, "ABC-12", PAGE)
    out(team("drop", "ABC-12", "--note", "the export already exists"))
    path = Path(out(team("status", "ABC-12"))["file"])
    before = path.read_bytes()
    with_profiles(settings, team, {"work": {"review_rounds": 1}})
    for call in (("next", "ABC-12"), ("status", "ABC-12"), ("status", "ABC-12", "--read-only")):
        out(team(*call))
    assert path.read_bytes() == before and json.loads(before)["alignment"] is not None


def test_a_map_whose_refine_role_lacks_a_field_its_reply_needs_is_refused(roles, copy):
    fields = "readiness, checks, needs, constraints, verdict, not_checked, the fields reply takes from refine"
    for change in (lambda d: d["roles"]["refine"]["returns"].remove("verdict"),
                   lambda d: d["roles"]["refine"]["returns"].append("notes"),
                   lambda d: d["roles"]["refine"].update(returns=[*d["roles"]["refine"]["returns"][:-1], {}])):
        refused(roles("check", "--map", copy(change)), f"roles: roles.refine.returns: must be exactly {fields}")
    with_scope_check = copy(lambda d: d["roles"]["refine"]["returns"].append("scope_check"))
    assert roles("check", "--map", with_scope_check).returncode == 0


def test_reply_refuses_a_refine_reply_without_a_verdict(team):
    step = at_refine(team)
    data = refined()
    del data["verdict"]
    reply_refused(reply(team, "ABC-12", "refine", "refine", data, "--n", step["n"]),
                  "roles: refine: verdict is missing")


def test_a_level_2_item_built_then_raised_finds_situate_through_reopen_scope(team):
    walk(team, "ABC-12", ("start", "--level", 2), ("done", "scope"), ("done", "build"), ("relevel", "--level", 4))
    assert out(team("next", "ABC-12"))["stage"] == "refine", "scope ran past situate, so situate is not owed"
    refused(team("reopen", "ABC-12", "situate"), "roles: situate is not a done stage of level 4")
    assert out(team("reopen", "ABC-12", "scope"))["stage"] == "situate", "with build reopened too, situate runs"


def test_help_names_the_reads_of_a_dropped_item_and_reopen_across_levels():
    flat = " ".join(run("--help").stdout.split())
    for part in ("next and status of a dropped item read neither",
                 "every stage the level lacks that another level of the map has after it",
                 "A role named refine returns exactly readiness, checks, needs, constraints, verdict, and not_checked",
                 " drop ITEM --note TEXT"):
        assert part in flat, part


def test_two_problems_need_two_needs(team):
    step = at_refine(team)
    data = refined("ask", [needing("decision")], "ambiguity")
    data["checks"][0]["result"] = "problem"
    reply_refused(reply(team, "ABC-12", "refine", "refine", data, "--n", step["n"]),
                  "each check with a problem needs one entry in needs at least: 2 problems, 1 needs")


def test_a_relevel_below_refine_before_its_gate_leaves_no_gate_and_refine_ignored(team):
    walk(team, "ABC-12", ("start", "--level", 4), ("done", "situate"), ("done", "scope"), ("done", "refine"),
         ("relevel", "--level", 3))
    step = out(team("done", "ABC-12", "plan"))
    assert (step["stage"], step["ignored"]) == ("plan-review", ["situate", "refine"])
    assert state_of(team)["gates"] == [], "no gate after refine passed, so plan-review gets no constraints file"


def test_go_overlap_refuses_a_dropped_item_naming_its_drop(team):
    out(team("start", "ABC-12", "--level", 1))
    out(go(team, "open", "ABC-12"))
    out(team("drop", "ABC-12", "--note", "not needed"))
    refused(go(team, "overlap", "ABC-12", "--run", RUN), "ABC-12 was dropped at")


def test_a_user_pass_names_which_of_two_gates_after_one_stage_it_means(team):
    step = at_refine(team, level=5)
    saved(reply(team, "ABC-12", "refine", "refine", refined("ask", [needing("decision")], "ambiguity"),
                "--n", step["n"]))
    walk(team, "ABC-12", ("done", "refine"))
    refused(team("gate", "ABC-12", "refine", "--by", "user"),
            "roles: 2 gates follow refine at level 5 (refine, user): name the one meant with --who")
    refused(team("gate", "ABC-12", "refine", "--by", "user", "--who", "user"),
            "not the gate after refine (who user) by user")
    assert walk(team, "ABC-12", ("gate", "refine", "--by", "user", "--who", "refine"))["who"] == "user"
    refused(team("gate", "ABC-12", "refine", "--by", "user", "--who", "refine"),
            "not the gate after refine (who refine) by user")
    assert [gate["by"] for gate in state_of(team)["gates"]] == ["refine"], "a repeated pass passes nothing more"


def test_a_refine_reply_refuses_a_not_checked_entry_that_is_not_one_short_line(team):
    step = at_refine(team)
    for entry in (None, {"what": "x"}, "two\nlines", "x" * 401):
        data = {**refined(), "not_checked": ["fine", entry]}
        reply_refused(reply(team, "ABC-12", "refine", "refine", data, "--n", step["n"]),
                      "roles: refine: not_checked[1] ")


def test_the_state_keeps_no_dropped_key_until_drop_sets_it(team):
    out(team("start", "ABC-12", "--level", 1))
    path = Path(out(team("status", "ABC-12"))["file"])
    assert "dropped" not in json.loads(path.read_text(encoding="utf-8"))
    assert out(team("status", "ABC-12"))["dropped"] is None
    out(team("drop", "ABC-12", "--note", "not needed"))
    assert json.loads(path.read_text(encoding="utf-8"))["dropped"]["note"] == "not needed"

# Competing plans

def rubric(count=3):
    return {"rubric": [{"id": f"T{i}", "text": f"Demonstrate acceptance condition number {i}."}
                       for i in range(count)], "scope_check": IN_SCOPE}


def proposal(label="base", n=1):
    files = [f"{label}{i}.py" for i in range(1, n + 1)]
    return {**planned([]), "files": files, "checks": [label],
            "steps": [{"n": i, "title": f"edit {f}", "files": [f], "check": f"test {f}"}
                      for i, f in enumerate(files, 1)]}


def verdict_for(count=2, **changes):
    return {"scores": [{"plan": p, "criterion": c["id"], "score": 4, "reason": "covered by tests"}
                       for p in range(1, count + 1) for c in rubric()["rubric"]],
            "combinable": True, "base": 2, "grafts": [], "divergence": None, "scope_check": IN_SCOPE, **changes}


def contest_reply(team, step, role, data, *flags):
    return reply(team, step["item"], "plan", role, data, "--n", step["n"], "--gen", step["gen"], *flags)


def submit_plans(team, step, *plans):
    saved(contest_reply(team, step, "plan_rubric", rubric()))
    for i, plan in enumerate(plans, 1):
        saved(contest_reply(team, step, "plan", plan, "--candidate", i))


def competed_plan(team, item):
    step = out(team("next", item))
    count = step["candidates"]
    submit_plans(team, step, *(proposal(f"plan{i}") for i in range(count)))
    return saved(contest_reply(team, step, "plan_judge", verdict_for(count)))


def competition(team, item="X", level=5, *options):
    steps = [("start", "--level", level, *options)]
    if level >= 4:
        steps.append(("done", "situate"))
    steps.append(("done", "scope"))
    if level >= 4:
        steps += [("done", "refine"), ("gate", "refine", "--by", "user", "--who", "refine")]
    if level == 5:
        steps.append(("gate", "refine", "--by", "user", "--who", "user"))
    return walk(team, item, *steps)


def contest_brief(team, step, role, *flags, sources=None):
    refs = sources if sources is not None else ["https://example.org/request"]
    return team("brief", role, "--item", step["item"], "--level", step["level"], "--gen", step["gen"],
                "--sources", json.dumps(refs), "--var", "rules=none", *flags)


def contest_dir(step):
    return Path(step["file"]).parent / "compete" / f"{step['n']}-g{step['gen']}"


def test_candidate_map(roles):
    module = load_roles_module()
    data = shipped_map()
    stage = module.plan_stage(data["levels"]["5"])
    for change, message in [
        ({"stage": "build"}, "only allowed on plan"), ({"candidates": 4}, "must be 2 or 3"),
        ({"candidates": 2.0}, "must be 2 or 3"), ({"judge": "missing"}, "no role"),
        ({"judge": "plan"}, "stage's roles"), ({"judge": stage["rubric"]}, "must differ"),
        ({"candidate_models": []}, "non-empty"), ({"candidate_models": ["m", "m"]}, "listed twice"),
        ({"candidate_models": ["a\nb"]}, "model name"),
        ({"roles": ["plan", "reviewer"]}, "runs only the plan role"),
        ({"text_only": ["reviewer"]}, "keeps the plan role for text-only items")
    ]:
        errors, _ = module.check_stage("plan", {**stage, **change}, data["roles"])
        assert message in str(errors)
    for keys in (["judge"], ["rubric"], ["judge", "rubric"]):
        broken = {k: v for k, v in stage.items() if k not in keys}
        errors, _ = module.check_stage("plan", dict(broken, candidate_models=["a"]), data["roles"])
        assert "rubric and judge" in str(errors)
    assert [module.planners(entry, {}) for entry in data["levels"].values()] == [0, 0, 1, 1, 2]
    assert module.planners(data["levels"]["2"], {"competition": {"candidates": 3}}) == 0
    found = module.plan_stage(out(roles("list", "--level", 5)))
    assert found["competition"]["judge"]["display"] == "Plan judge"
    assert found["competition"]["rubric"]["display"] == "Rubric writer"
    assert [r["role"] for r in found["roles"]] == ["plan"]
    assert "competition" not in roles("list", "--level", 1).stdout
    unscoped = {**data["levels"]["5"], "stages": [s for s in data["levels"]["5"]["stages"] if s["stage"] != "scope"]}
    assert "competing plans need a scope stage before plan" in str(module.check_level("5", unscoped, data["roles"]))
    assert not module.check_level("5", data["levels"]["5"], data["roles"])


def test_candidate_state(team, copy):
    refused(team("start", "X", "--level", 2, "--candidates", 2), "level 2 has no plan stage")
    refused(team("start", "X", "--level", 3, "--candidates", 4), "2 or 3")
    module = load_roles_module()
    path = copy(lambda d: [module.plan_stage(d["levels"]["3"]).pop(k) for k in ("judge", "rubric")])
    refused(team("start", "X", "--level", 3, "--candidates", 2, "--map", path), "judge")
    assert not out(team("status", "X"))["started"]
    state_file = Path(out(team("start", "X", "--level", 3, "--candidates", 2))["file"])
    state = json.loads(state_file.read_text())
    assert state["competition"] == {"candidates": 2, "gen": 1, "competed": None}
    state["competition"]["gen"] = 0
    state_file.write_text(json.dumps(state))
    refused(team("next", "X"), "competition.gen")
    refused(team("done", "X", "scope"), "competition.gen")
    assert state_file.read_text() == json.dumps(state)


def test_candidate_flags_without_pipeline(team):
    for role, extra, payload in [("plan_rubric", [], rubric()),
                                 ("plan_judge", ["--var", "plans=a", "--var", "rubric=r"], verdict_for())]:
        args = ["brief", role, "--level", 5, "--stage", "plan", "--item", "X", "--text-only", *VARS, *extra]
        assert out(team(*args))["role"] == role
        for option, value in [("--gen", 1), ("--sources", "[]"), ("--candidate", 1)]:
            refused(team(*args, option, value), "pipeline")
        assert saved(reply(team, "X", "plan", role, payload, "--check", "--level", 5))["file"] is None
        reply_refused(reply(team, "X", "plan", role, payload, "--check", "--level", 5, "--gen", 1), "pipeline")


def test_single_planner_without_candidates(team):
    step = competition(team, "X", 3)
    assert "phase" not in step and [r["role"] for r in step["roles"]] == ["plan"]
    data = {**planned(), "risks": ["old format"]}
    reply_refused(reply(team, "X", "plan", "plan", data, "--n", 2, "--gen", 1), "pipeline")
    path = Path(saved(reply(team, "X", "plan", "plan", data, "--n", 2))["file"])
    assert path.name == "2-plan-plan.json"
    assert out(team("done", "X", "plan"))["stage"] == "plan-review"
    walk(team, "X", ("done", "plan-review", "--fail", "--kind", "base-moved"), ("reopen", "scope"),
         ("relevel", "--level", 4), ("relevel", "--level", 1))
    assert "competition" not in out(team("status", "X"))
    assert not (path.parents[1] / "compete").exists()


def test_rubric_and_three_candidates(team):
    step = competition(team, "X", 3, "--candidates", 3)
    assert (step["phase"], step["saved"], step["gen"]) == ("rubric", [], 1)
    assert step["roles"][0]["vars"] == ["rules"]
    assert out(contest_brief(team, step, "plan_rubric"))["role"] == "plan_rubric"
    refused(contest_brief(team, step, "plan", "--candidate", 1), "phase rubric")
    criteria = rubric()["rubric"]
    for invalid in (rubric(2), rubric(7), {**rubric(), "rubric": [criteria[0]] * 3},
                    {**rubric(), "rubric": [*criteria[:2], {"id": "Z", "text": "too short"}]}):
        reply_refused(contest_reply(team, step, "plan_rubric", invalid), "nothing was saved")
    root = contest_dir(step)
    assert sorted(p.name for p in root.iterdir()) == ["scope.json"], "the rubric brief records the scope only"
    assert Path(saved(contest_reply(team, step, "plan_rubric", rubric()))["file"]) == root / "rubric.json"
    assert stat.S_IMODE(root.stat().st_mode) == 0o700
    reply_refused(contest_reply(team, step, "plan", proposal()), "--candidate")
    reply_refused(contest_reply(team, dict(step, gen=2), "plan", proposal(), "--candidate", 1), "nothing was saved")
    refused(contest_brief(team, dict(step, gen=2), "plan", "--candidate", 1), "--gen")
    refused(contest_brief(team, step, "plan", "--candidate", 1, "--var", "request_source=x"), "filled")
    for i in range(1, 4):
        pending = out(team("next", "X"))
        assert [r["candidate"] for r in pending["roles"]] == list(range(i, 4))
        brief = out(contest_brief(team, step, "plan", "--candidate", i))
        assert brief["description"] == f"plan: X #{i}"
        assert brief["model"] is None and brief["same_model"]
        assert "guarded_by" in brief["prompt"] and "Read only repository" in brief["prompt"]
        assert not any(s in brief["prompt"] for s in ["compete", "rubric.json", *(c["text"] for c in criteria)])
        saved(contest_reply(team, step, "plan", proposal(str(i)), "--candidate", i))
        reply_refused(contest_reply(team, step, "plan", proposal(), "--candidate", i), "already saved")
    assert out(team("next", "X"))["phase"] == "judge"
    prompt = out(contest_brief(team, step, "plan_judge"))["prompt"]
    assert all(str(root / f"{s}.json") in prompt for s in ("rubric", "c1", "c2", "c3"))
    result = saved(contest_reply(team, step, "plan_judge", verdict_for(3)))
    assert json.loads(Path(result["merged"]).read_text()) == proposal("2")
    assert out(team("next", "X"))["phase"] == "merged"
    assert not (root.parents[1] / "stages").exists()


def test_candidate_sources(team):
    step = competition(team, "X", 3, "--candidates", 2)
    submit_plans(team, step, proposal())
    root = contest_dir(step)
    folder = root.parents[1]
    stages = folder / "stages"
    stages.mkdir()
    refs = ["stages/my notes.md", "stages/a,b.md", "stages/1-brief.json"]
    for ref in refs:
        (folder / ref).write_text(rubric()["rubric"][0]["text"])
    link = "https://example.org/a,b"
    brief = out(contest_brief(team, step, "plan", "--candidate", 2, sources=[*refs, link]))
    assert brief["sources"] == [*(str(folder / ref) for ref in refs), link]
    assert json.dumps(brief["sources"]) in brief["prompt"]
    (stages / "hidden").symlink_to(root / "c1.json")
    (stages / "up").symlink_to(folder)
    for bad in ([], {}, ["."], [".."], ["stages/hidden"], ["stages/up"], ["file:///x"], ["missing"],
                ["stages/../compete/2-g1/rubric.json"], [link, link], ["stages/../compete"]):
        refused(contest_brief(team, step, "plan", "--candidate", 2, sources=bad), "--sources")
    for filename in ("notes.md", "decisions.md"):
        for leak in ("compete/1-g2", rubric()["rubric"][0]["text"], str(root.parent)):
            (stages / filename).write_text("safe\n" + leak)
            refused(contest_brief(team, step, "plan", "--candidate", 2, sources=[f"stages/{filename}"]), "--sources")


def test_candidate_models_and_resume(team, settings, copy):
    def configure(own=None, dispatch=None, pin=None, pool=("m2", "m3")):
        def change(data):
            data["roles"]["plan"]["model"] = own
            for stage in data["levels"]["3"]["stages"]:
                if stage["stage"] == "plan":
                    stage["candidate_models"] = list(pool)
        profile = {"models": {"plan": {"model": pin, "effort": "high"}}} if pin else {}
        config = {"map": str(copy(change)), "state_dir": str(team.state), "profiles": {"work": profile}}
        settings({"mods": {"roles": {"settings": config}},
                  **({"dispatch": {"standard": {"model": dispatch}}} if dispatch else {})})

    configure()
    step = competition(team, "X", 3, "--candidates", 3, "--profile", "work")
    submit_plans(team, step)
    for options, expected, source, repeated in [
        ({}, ["m2", "m3", "m2"], "candidates", [True, False, True]),
        ({"dispatch": "m1"}, ["m1", "m2", "m3"], "dispatch", [False] * 3),
        ({"own": "m2", "dispatch": "m1"}, ["m2", "m3", "m2"], "map", [True, False, True]),
        ({"own": "m1", "pin": "m9"}, ["m9"] * 3, "profile", [True] * 3)
    ]:
        configure(**options)
        rows = out(team("next", "X"))["roles"]
        assert [r["model"] for r in rows] == expected
        assert [r["same_model"] for r in rows] == repeated
        assert rows[0]["source"]["model"] == source
        brief = out(contest_brief(team, step, "plan", "--candidate", 2))
        assert brief["model"] == expected[1] and brief["same_model"] == repeated[1]
    saved(contest_reply(team, step, "plan", proposal(), "--candidate", 1))
    path = contest_dir(step) / "models.json"
    assert json.loads(path.read_text()) == {"c1": "m9", "c2": "m9", "c3": "m9"}
    before = path.read_bytes()
    configure(pin="m8")
    reply_refused(contest_reply(team, step, "plan", proposal(), "--candidate", 2), "map or profile changed")
    configure(pin="m9")
    resumed = walk(team, "X", ("done", "plan", "--fail", "--kind", "auth"), ("resume",))
    assert resumed["gen"] == 1 and [r["model"] for r in resumed["roles"]] == ["m9", "m9"]
    saved(contest_reply(team, step, "plan", proposal(), "--candidate", 2))
    assert path.read_bytes() == before


def test_candidate_strikes(team):
    step = competition(team, "X", 3, "--candidates", 2)
    schema = ["done", "X", "plan", "--gen", 1, "--fail", "--kind", "schema", "--role"]
    refused(team(*schema, "plan_rubric", "--candidate", 1), "--candidate")
    refused(team("done", "X", "plan", "--fail", "--kind", "limit", "--candidate", 1), "--candidate")
    out(team(*schema, "plan_rubric"))
    submit_plans(team, step)
    refused(team(*schema, "plan"), "--candidate")
    for i in (1, 2):
        assert out(team(*schema, "plan", "--candidate", i))["phase"] == "plan"
    assert state_of(team, "X")["strikes"] == {
        "schema:plan:plan_rubric@g1": 1, "schema:plan:plan@c1g1": 1, "schema:plan:plan@c2g1": 1}
    path = Path(saved(contest_reply(team, step, "plan", proposal(), "--candidate", 2))["file"])
    before = path.read_bytes()
    refused(team(*schema, "plan", "--candidate", 2), "pending")
    stop = out(team(*schema, "plan", "--candidate", 1))
    assert (stop["action"], stop["role"], stop["candidate"]) == ("stopped", "plan", 1)
    late = contest_reply(team, step, "plan", proposal(), "--candidate", 1)
    err = late.stderr.decode() if isinstance(late.stderr, bytes) else late.stderr
    assert late.returncode == 1 and "stopped" in err and "require a competing plan" not in err
    resumed = out(team("resume", "X"))
    assert resumed["gen"] == 1 and [r["candidate"] for r in resumed["roles"]] == [1]
    assert before == path.read_bytes()
    assert out(team(*schema, "plan", "--candidate", 1))["phase"] == "plan"
    moved = out(team("done", "X", "plan", "--fail", "--kind", "base-moved"))
    assert (moved["phase"], moved["gen"], moved["saved"]) == ("rubric", 2, [])
    assert not state_of(team, "X")["strikes"]


def graft(field, i, source=1):
    return {"field": field, "index": i, "from": source, "why": "covers a gap"}


def test_judge_and_shared_risk_grafts(team, repo):
    step = out(team("start", "X", "--level", 5))
    saved(reply(team, "X", "situate", "situate", situated(ask=[guessed("A"), guessed("B")]), "--n", step["n"]))
    step = walk(team, "X", ("done", "situate"), ("done", "scope"), ("done", "refine"),
                ("gate", "refine", "--by", "user", "--who", "refine"),
                ("gate", "refine", "--by", "user", "--who", "user"))
    root = contest_dir(step)
    submit_plans(team, step)
    for invalid in ({"risks": ["risk"]}, {"risks": [{"text": "risk", "guarded_by": [2]}]},
                    {"steps": ["step"]}, {"steps": [{**proposal()["steps"][0], "check": ""}]},
                    {"steps": [{**proposal()["steps"][0], "files": []}]}, {"rests_on": [{"step": 2, "ids": ["B"]}]}):
        reply_refused(contest_reply(team, step, "plan", proposal() | invalid, "--candidate", 1), "nothing was saved")
    first = proposal("other", 3)
    first.update(risks=[{"text": "loss", "guarded_by": [2, 1]}], questions=["excluded"],
                 rests_on=[{"step": 2, "ids": ["A"]}, {"step": 3, "ids": ["B"]}])
    saved(contest_reply(team, step, "plan", first, "--candidate", 1))
    saved(contest_reply(team, step, "plan", proposal("base", 3), "--candidate", 2))
    refused(team("done", "X", "plan"), "merged")
    out(team("done", "X", "plan", "--gen", 1, "--fail", "--kind", "schema", "--role", "plan_judge"))
    assert state_of(team, "X")["strikes"] == {"schema:plan:plan_judge@g1": 1}
    scores = verdict_for()["scores"]
    bad = [verdict_for(scores=scores[:-1]), verdict_for(scores=scores + scores[:1]), verdict_for(base=4),
           verdict_for(scores=[dict(scores[0], criterion="U"), *scores[1:]]), verdict_for(base=None)]
    bad += [{k: v for k, v in verdict_for().items() if k != field} for field in ("base", "grafts", "scores")]
    bad += [verdict_for(grafts=[g]) for g in (graft("steps", 1, 2), graft("steps", 3), graft("risks", 0),
                                               graft("steps", 0, 3), graft("files", 1))]
    bad.append(verdict_for(grafts=[graft("checks", 0)] * 2))
    for data in bad:
        reply_refused(contest_reply(team, step, "plan_judge", data), "nothing was saved")
    partial = verdict_for(grafts=[graft("steps", 1)])
    reply_refused(contest_reply(team, step, "plan_judge", partial), "graft steps.0 of plan 1 too, or leave steps.1 out")
    assert not (root / "judge.json").exists() and not (root / "merged.json").exists()
    grafts = [graft("steps", 1), graft("checks", 0), graft("steps", 0), graft("risks", 0)]
    result = saved(contest_reply(team, step, "plan_judge", verdict_for(grafts=grafts)))
    merged = json.loads(Path(result["merged"]).read_text())
    assert merged["checks"] == ["base", "other"] and merged["questions"] == []
    assert merged["steps"][3] == dict(first["steps"][1], n=4)
    assert merged["risks"] == [{"text": "loss", "guarded_by": [4, 5]}]
    assert merged["rests_on"] == [{"step": 4, "ids": ["A"]}]
    folder = root.parents[1]
    path = folder / "stages" / "4-plan-plan.json"
    assert not path.exists()
    assert out(team("done", "X", "plan"))["stage"] == "plan-review"
    assert path.read_bytes() == Path(result["merged"]).read_bytes()
    assert "models: c1 conductor's pick" in state_of(team, "X")["log"][-1]["what"]
    check = out(team("done", "X", "plan-review"))
    assert (check["action"], check["plan_n"]) == ("confidence", 4)
    module = load_roles_module()
    assert module.latest_replies(folder, shipped_map()["levels"]["5"], "plan") == (4, [merged])
    judged = module.judge(folder, shipped_map()["levels"]["5"], repo, state_of(team, "X"))
    assert [b["id"] for b in judged["blocking"]] == ["A"]
    out(team("confidence", "X", "--repo", repo, "--clear", "A", "--by", "user", "--note", "confirmed"))
    assert out(team("gate", "X", "plan-review", "--by", "user"))["stage"] == "build"
    files, error = module.item_files(folder, shipped_map(), None)
    assert not error and set(files) == {"base1.py", "base2.py", "base3.py", "other1.py", "other2.py"}
    rerun = out(team("done", "X", "build", "--fail", "--kind", "base-moved"))
    assert (rerun["phase"], rerun["gen"]) == ("rubric", 2)
    assert state_of(team, "X")["competition"]["competed"] is None


def test_divergence_and_private_findings(team):
    step = competition(team)
    submit_plans(team, step, proposal(), proposal())
    root = contest_dir(step)
    line = "Choose between local storage and a shared store."
    finding = {"class": "related", "what": rubric()["rubric"][0]["text"], "where": str(root / "c1.json") + ":3"}
    data = verdict_for(combinable=False, base=None, divergence=line,
                       scope_check={"in_scope": True, "findings": [finding]})
    summary = saved(contest_reply(team, step, "plan_judge", data))
    assert summary["diverged"] == line and not (root / "merged.json").exists()
    assert not (root.parents[1] / "stages" / "4-plan-plan.json").exists()
    found = out(team("next", "X"))
    assert (found["phase"], found["roles"], found["divergence"]) == ("diverged", [], line)
    refused(team("done", "X", "plan"), "roles.py reopen X scope")
    private = "plan_judge g1 " + json.dumps(finding)
    (root / "findings.md").write_text(private)
    notes = root.parents[1] / "stages" / "notes.md"
    notes.parent.mkdir(exist_ok=True)
    notes.write_text(line)
    assert out(team("reopen", "X", "scope", "--note", line))["stage"] == "scope"
    step = walk(team, "X", ("done", "scope"), ("done", "refine"), ("gate", "refine", "--by", "user", "--who", "refine"),
                ("gate", "refine", "--by", "user", "--who", "user"))
    assert (step["phase"], step["gen"], step["saved"]) == ("rubric", 2, [])
    state = state_of(team, "X")
    assert state["rounds"] == 0 and state["sent_back"] == {}
    submit_plans(team, step)
    for i in (1, 2):
        brief = out(contest_brief(team, step, "plan", "--candidate", i, sources=[str(notes)]))
        assert [Path(p).read_text() for p in brief["sources"]] == [line]
    notes.write_text(line + "\n" + private)
    refused(contest_brief(team, step, "plan", "--candidate", 1, sources=[str(notes)]), "competition path")


@pytest.mark.parametrize("reason", ["base-moved", "plan-review", "scope", "blocking"])
def test_generation_changes(team, reason):
    step = competition(team, "X", 3, "--candidates", 2)
    if reason == "blocking":
        submit_plans(team, step, {**proposal(), "scope_check": {"in_scope": False, "findings": FINDINGS[:1]}})
    else:
        submit_plans(team, step, proposal(), proposal())
    root = contest_dir(step)
    before = (root / "c1.json").read_bytes()
    if reason == "plan-review":
        saved(contest_reply(team, step, "plan_judge", verdict_for()))
        again = walk(team, "X", ("done", "plan"), ("done", "plan-review", "--fail"))
    elif reason == "base-moved":
        again = out(team("done", "X", "plan", "--fail", "--kind", "base-moved"))
        assert again["n"] == step["n"]
    else:
        again = walk(team, "X", ("reopen", "scope", "--note", "wider scope"), ("done", "scope"))
    assert (again["phase"], again["gen"], again["saved"]) == ("rubric", 2, [])
    assert (root / "c1.json").read_bytes() == before
    reply_refused(contest_reply(team, dict(again, gen=1), "plan", proposal(), "--candidate", 2), "--gen")
    if again["n"] != step["n"]:
        reply_refused(contest_reply(team, step, "plan", proposal(), "--candidate", 2), "--n")


def test_relevel_into_competition(team):
    competition(team, "X", 3)
    walk(team, "X", ("done", "plan"), ("done", "plan-review"), ("gate", "plan-review", "--by", "user"),
         ("relevel", "--level", 5))
    state = state_of(team, "X")
    assert [d["stage"] for d in state["done"]] == ["scope"] and not state["gates"]
    assert "plan reopened" in state["log"][-1]["what"]
    step = walk(team, "X", ("done", "situate"), ("done", "refine"),
                ("gate", "refine", "--by", "user", "--who", "refine"),
                ("gate", "refine", "--by", "user", "--who", "user"))
    assert step["gen"] == 2 and step["phase"] == "rubric"


def test_relevel_inactive_candidates(team):
    step = competition(team, "X", 5, "--candidates", 3)
    submit_plans(team, step, proposal())
    assert out(team("relevel", "X", "--level", 2))["stage"] == "build"
    assert state_of(team, "X")["competition"] == {"gen": 2, "candidates": 3, "competed": None}
    again = out(team("relevel", "X", "--level", 5))
    assert (again["gen"], again["phase"], again["saved"]) == (3, "rubric", [])


@pytest.mark.parametrize("lower", [2, 3])
def test_relevel_competed_scope_and_resume(team, lower):
    walk(team, "X", ("start", "--level", 5), ("done", "situate"))
    saved(reply(team, "X", "scope", "scope", {"scope_check": IN_SCOPE}, "--n", 2))
    step = walk(team, "X", ("done", "scope"), ("done", "refine"), ("gate", "refine", "--by", "user", "--who", "refine"),
                ("gate", "refine", "--by", "user", "--who", "user"))
    competed_plan(team, "X")
    walk(team, "X", ("done", "plan"), ("done", "plan-review"), ("gate", "plan-review", "--by", "user"))
    scope_file = Path(step["file"]).parent / "stages" / "2-scope-scope.json"
    sha = hashlib.sha256(scope_file.name.encode() + b"\0" + scope_file.read_bytes() + b"\0").hexdigest()
    expected = {"gen": 1, "candidates": None, "competed": {"gen": 1, "scope_n": 2, "scope_sha": sha}}
    assert state_of(team, "X")["competition"] == expected
    out(team("relevel", "X", "--level", lower))
    if lower == 2:
        scope = out(team("reopen", "X", "scope"))
        assert [d["stage"] for d in state_of(team, "X")["done"]] == ["situate"]
        saved(reply(team, "X", "scope", "scope", {"scope_check": IN_SCOPE}, "--n", scope["n"]))
        out(team("done", "X", "scope"))
    back = walk(team, "X", ("done", "build", "--fail", "--kind", "auth"), ("resume",), ("relevel", "--level", 5))
    reply_refused(contest_reply(team, step, "plan", proposal(), "--candidate", 1), "--n")
    if lower == 2:
        assert back["stage"] == "refine"
        new = walk(team, "X", ("done", "refine"), ("gate", "refine", "--by", "user", "--who", "refine"),
                   ("gate", "refine", "--by", "user", "--who", "user"))
        assert new["phase"] == "rubric" and new["gen"] > 1 and new["saved"] == []
    else:
        assert back["stage"] == "build" and state_of(team, "X")["competition"] == expected
        scope = Path(step["file"]).parent / "stages" / "7-scope-scope.json"
        scope.write_text(json.dumps({"scope_check": IN_SCOPE}))
        refused(team("done", "X", "build"), "stage plan")
        assert out(team("next", "X"))["gen"] == 2


def test_candidate_contract_boundaries():
    module = load_roles_module()
    assert not module.rubric_problems(rubric(6))
    for guards in ([True], ["1"], [], [1, 0], [1, 2]):
        assert module.candidate_problems(dict(proposal(), risks=[{"text": "bad guard", "guarded_by": guards}]))
    for guards in ([1], [1, 2]):
        data = dict(proposal(n=2), risks=[{"text": "shared", "guarded_by": guards}])
        assert not module.candidate_problems(data)
    for path in ("/etc", "~/file", "../other", "src/../../other", ""):
        assert module.candidate_problems(dict(proposal(), files=[path]))
    for value in (0, True, 6, 3.5, "2"):
        verdict = verdict_for()
        verdict["scores"][0]["score"] = value
        assert module.judge_shape(verdict)
    for field in ("plan", "reason", "criterion"):
        verdict = verdict_for()
        del verdict["scores"][0][field]
        assert module.judge_shape(verdict)
    for bad in ({"base": 1}, {"divergence": " "}, {"grafts": [graft("checks", 0)]}):
        assert module.judge_shape(verdict_for(combinable=False, **({"divergence": "gap", "base": None} | bad)))
    for check in ([None], [""], [{"what": "x"}], ["two", 3]):
        for field in ("checks", "signals", "questions"):
            assert module.candidate_problems(dict(proposal(), **{field: check})), (field, check)
    assert not module.competition_problems({"gen": 1, "candidates": 2, "competed": {"gen": 1, "scope_n": 2}})
    for bad in ({"gen": True}, {"candidates": 4}, {"competed": 1},
                {"competed": {"gen": 1, "scope_n": False, "scope_sha": None}},
                {"competed": {"gen": 1, "scope_n": 2, "scope_sha": "abc"}}):
        assert module.competition_problems({"gen": 1, "candidates": 2, "competed": None} | bad)


def test_candidate_two_models_and_level_four(team, copy, settings):
    def change(data):
        stage = next(s for s in data["levels"]["4"]["stages"] if s["stage"] == "plan")
        stage["candidate_models"] = ["small", "large"]
    with_profiles(settings, team, {}, map=str(copy(change)))
    step = competition(team, "X", 4, "--candidates", 2)
    submit_plans(team, step, proposal())
    path = contest_dir(step) / "models.json"
    assert json.loads(path.read_text()) == {"c1": "small", "c2": "large"}
    brief = out(contest_brief(team, step, "plan", "--candidate", 2))
    assert brief["model"] == "large" and not brief["same_model"]
    assert out(team("done", "X", "plan", "--fail", "--kind", "limit"))["saved"] == ["rubric", "c1"]
    saved(contest_reply(team, step, "plan", proposal(), "--candidate", 2))
    saved(contest_reply(team, step, "plan_judge", verdict_for()))
    assert out(team("done", "X", "plan"))["stage"] == "plan-review"
    assert "models: c1 small, c2 large" in state_of(team, "X")["log"][-1]["what"]


def test_candidate_help_and_attribution():
    help_text = run("--help").stdout
    for name in ("--candidates", "--sources", "--gen", "--candidate I", "compete/", "{plans}", "{rubric}"):
        assert name in help_text
    root = SKILL.parents[1]
    changelog = (root / "CHANGELOG.md").read_text()
    assert any("competing plans" in line and "--candidates" in line for line in changelog.splitlines())
    assert any(line.startswith("| pstack |") and "roles plan stage" in line and "skills/arena" in line
               for line in (root / "refs/REFS.md").read_text().splitlines())


def contest_var_brief(team, step, value, *flags):
    return team("brief", "plan", "--item", step["item"], "--level", step["level"], "--gen", step["gen"],
                "--sources", json.dumps(["https://example.org/request"]), "--var", f"rules={value}", *flags)


def test_a_competition_brief_refuses_a_var_that_points_into_the_competition(team):
    step = competition(team, "X", 3, "--candidates", 2)
    submit_plans(team, step, proposal())
    root = contest_dir(step)
    folder = root.parents[1]
    (folder / "stages").mkdir()
    (folder / "stages" / "hidden").symlink_to(root / "c1.json")
    (folder / "stages" / "project rules.md").symlink_to(root / "rubric.json")
    (folder / "stages" / "rules[1]").symlink_to(root / "rubric.json")
    (folder / "rules.md").symlink_to(root / "rubric.json")
    for value in (f"compete/./{step['n']}-g1/rubric.json", f"./compete//{step['n']}-g1/c1.json",
                  f"AGENTS.md, {root / 'rubric.json'}", "stages/hidden", str(folder), "stages/../compete",
                  "stages/project rules.md", f"file://{root.parent}/./{step['n']}-g1/./rubric.json",
                  rubric()["rubric"][1]["text"], "stages/rules[1]", '["AGENTS.md", "stages/rules[1]"]',
                  "see stages/rules[1].", "rules.md", '["AGENTS.md", "rules.md"]', "compete"):
        refused(contest_var_brief(team, step, value, "--candidate", 2), "points into the competition files")
    for value in ("AGENTS.md", "src/compete/AGENTS.md", "compete/AGENTS.md", "https://example.org/rules",
                  "file://[invalid"):
        assert out(contest_var_brief(team, step, value, "--candidate", 2))["role"] == "plan"


def test_a_scope_change_during_or_after_the_competition_starts_a_new_generation(team):
    step = out(team("start", "X", "--level", 3, "--candidates", 2))
    scope = Path(saved(reply(team, "X", "scope", "scope", {"scope_check": IN_SCOPE}, "--n", step["n"]))["file"])
    step = out(team("done", "X", "scope"))
    submit_plans(team, step, proposal(), proposal())
    assert out(team("next", "X"))["gen"] == 1
    scope.write_text(json.dumps({"scope_check": IN_SCOPE}, indent=1))
    again = out(team("next", "X"))
    assert (again["phase"], again["gen"], again["saved"]) == ("rubric", 2, [])
    assert "the scope changed during the competition" in state_of(team, "X")["log"][-1]["what"]
    competed_plan(team, "X")
    assert out(team("done", "X", "plan"))["stage"] == "plan-review"
    scope.write_text(json.dumps({"scope_check": IN_SCOPE}, indent=2))
    back = out(team("next", "X"))
    assert (back["phase"], back["gen"]) == ("rubric", 3)


def test_done_schema_in_a_competition_takes_the_generation(team):
    step = competition(team, "X", 3, "--candidates", 2)
    schema = ["done", "X", "plan", "--fail", "--kind", "schema", "--role", "plan_rubric"]
    refused(team(*schema), "expected --gen 1")
    refused(team("done", "X", "plan", "--gen", 1), "--gen on done needs --kind schema")
    out(team(*schema, "--gen", 1))
    moved = out(team("done", "X", "plan", "--fail", "--kind", "base-moved"))
    assert (moved["gen"], moved["n"]) == (2, step["n"])
    refused(team(*schema, "--gen", 1), "expected --gen 2")
    assert not state_of(team, "X")["strikes"]
    walk(team, "Y", ("start", "--level", 3))
    refused(team("done", "Y", "scope", "--gen", 1, "--fail", "--kind", "schema", "--role", "scope"),
            "--gen is only for a competing plan")


def test_the_merged_plan_drops_findings_that_name_competition_files(team):
    step = competition(team, "X", 3, "--candidates", 2)
    root = contest_dir(step)
    hidden = {"what": "c2 differs", "class": "blocking", "where": str(root / "c2.json") + ":1"}
    shown = FINDINGS[1]
    base = {**proposal("one"), "scope_check": {"in_scope": False, "findings": [hidden, shown]}}
    submit_plans(team, step, base, proposal("two"))
    merged = json.loads(Path(saved(contest_reply(team, step, "plan_judge", verdict_for(base=1)))["merged"]).read_text())
    assert merged["scope_check"] == {"in_scope": True, "findings": [shown]}


def test_a_merged_plan_naming_a_competition_file_is_refused(team):
    step = competition(team, "X", 3, "--candidates", 2)
    root = contest_dir(step)
    submit_plans(team, step, {**proposal("one"), "checks": [f"compare with {root / 'c2.json'}"]}, proposal("two"))
    reply_refused(contest_reply(team, step, "plan_judge", verdict_for(base=1)), "names a competition file")
    assert not (root / "merged.json").exists()


def test_done_plan_takes_back_the_published_plan_when_the_state_is_not_written(team, monkeypatch):
    step = competition(team, "X", 3, "--candidates", 2)
    competed_plan(team, "X")
    folder = contest_dir(step).parents[1]
    published = folder / "stages" / f"{step['n']}-plan-plan.json"
    for key in ("JSMD_CONFIG", "XDG_STATE_HOME", "HOME"):
        monkeypatch.setenv(key, team.env[key])
    module = load_roles_module()
    seen = []

    def failing_write(where, state):
        seen.append(published.is_file())
        raise OSError("disk full")

    monkeypatch.setattr(module, "write_state", failing_write)
    assert module.main(["done", "X", "plan"]) == 1
    assert seen == [True], "the plan was published before the state write failed"
    assert not published.exists()
    assert out(team("next", "X"))["phase"] == "merged"


def test_a_refused_start_with_candidates_leaves_no_item_folder(team):
    for options in (("--level", 3, "--candidates", 4), ("--level", 2, "--candidates", 2)):
        refused(team("start", "Z", *options), "--candidates")
        status = out(team("status", "Z"))
        assert status["started"] is False and not Path(status["file"]).parent.exists()


def test_competition_sources_refuse_a_folder(team):
    step = competition(team, "X", 3, "--candidates", 2)
    submit_plans(team, step, proposal())
    stages = contest_dir(step).parents[1] / "stages"
    stages.mkdir()
    (stages / "notes.md").write_text("compete/1-g1 " + rubric()["rubric"][0]["text"])
    refused(contest_brief(team, step, "plan", "--candidate", 2, sources=["stages"]), "takes files, not a folder")
    drive = contest_brief(team, step, "plan", "--candidate", 2, sources=["C:\\repo\\spec.md"])
    assert drive.returncode == 1 and "accepts only http(s) links" not in drive.stderr, "a drive letter is no scheme"


def scoped_competition(team):
    step = out(team("start", "X", "--level", 3, "--candidates", 2))
    scope = Path(saved(reply(team, "X", "scope", "scope", {"scope_check": IN_SCOPE}, "--n", step["n"]))["file"])
    return out(team("done", "X", "scope")), scope


def test_a_competition_brief_records_the_scope_and_refuses_once_it_changed(team):
    step, scope = scoped_competition(team)
    out(contest_brief(team, step, "plan_rubric"))
    assert (contest_dir(step) / "scope.json").is_file()
    (contest_dir(step) / "scope.json").unlink()
    assert out(team("next", "X"))["gen"] == 2, "a generation folder without its scope record is not trusted"
    step = out(team("next", "X"))
    out(contest_brief(team, step, "plan_rubric"))
    scope.write_text(json.dumps({"scope_check": IN_SCOPE}, indent=1))
    refused(contest_brief(team, step, "plan_rubric"), "the scope changed since this generation began")
    again = out(team("next", "X"))
    assert (again["phase"], again["gen"]) == ("rubric", 3)
    refused(contest_brief(team, again, "plan_rubric", sources=[]), "--sources")
    assert not contest_dir(again).exists(), "a refused brief records no scope"


@pytest.mark.parametrize("damage", ["missing", "corrupt"])
def test_a_lost_or_corrupt_scope_record_starts_a_new_generation(team, damage):
    step, _ = scoped_competition(team)
    submit_plans(team, step, proposal())
    record = contest_dir(step) / "scope.json"
    if damage == "missing":
        record.unlink()
    else:
        record.write_text("{")
    again = out(team("next", "X"))
    assert (again["phase"], again["gen"], again["saved"]) == ("rubric", 2, [])


def test_a_criterion_with_escaped_characters_still_counts_as_private(team):
    step = competition(team, "X", 3, "--candidates", 2)
    quoted = 'Must preserve the "saved" flag in every récord.'
    criteria = {**rubric(), "rubric": [*rubric()["rubric"][:2], {"id": "Q", "text": quoted}]}
    saved(contest_reply(team, step, "plan_rubric", criteria))
    saved(contest_reply(team, step, "plan", {**proposal("one"), "checks": [quoted]}, "--candidate", 1))
    notes = contest_dir(step).parents[1] / "stages" / "notes.md"
    notes.parent.mkdir(exist_ok=True)
    for ascii_only in (True, False):
        notes.write_text(json.dumps({"what": quoted}, ensure_ascii=ascii_only))
        refused(contest_brief(team, step, "plan", "--candidate", 2, sources=[str(notes)]), "--sources")
    for ascii_only in (True, False):
        refused(contest_var_brief(team, step, json.dumps(quoted, ensure_ascii=ascii_only), "--candidate", 2),
                "points into the competition files")
    saved(contest_reply(team, step, "plan", proposal("two"), "--candidate", 2))
    scores = [{"plan": p, "criterion": c["id"], "score": 4, "reason": "covered by tests"}
              for p in (1, 2) for c in criteria["rubric"]]
    reply_refused(contest_reply(team, step, "plan_judge", verdict_for(base=1, scores=scores)),
                  "names a competition file or criterion")


def test_a_merged_plan_naming_a_competition_file_through_a_link_is_refused(team):
    step = competition(team, "X", 3, "--candidates", 2)
    root = contest_dir(step)
    submit_plans(team, step, proposal("one"), proposal("two"))
    (root.parent / "latest").symlink_to(root, target_is_directory=True)
    plan = json.loads((root / "c1.json").read_text())
    plan["scope_check"] = {"in_scope": True, "findings": [{"what": "differs", "class": "related",
                                                           "where": "See compete/latest/c2.json:1."}]}
    (root / "c1.json").write_text(json.dumps(plan))
    merged = json.loads(Path(saved(contest_reply(team, step, "plan_judge", verdict_for(base=1)))["merged"]).read_text())
    assert merged["scope_check"]["findings"] == []


def test_publishing_rebuilds_the_merged_plan_instead_of_reading_it_back(team):
    step = competition(team, "X", 3, "--candidates", 2)
    competed_plan(team, "X")
    root = contest_dir(step)
    merged = json.loads((root / "merged.json").read_text())
    (root / "merged.json").write_text(json.dumps({**merged, "checks": [f"read {root / 'rubric.json'}"]}))
    out(team("done", "X", "plan"))
    published = root.parents[1] / "stages" / f"{step['n']}-plan-plan.json"
    assert json.loads(published.read_text()) == merged


def test_a_competed_state_from_before_scope_sha_compares_only_scope_n(team):
    step, _ = scoped_competition(team)
    competed_plan(team, "X")
    out(team("done", "X", "plan"))
    path = Path(step["file"])
    state = json.loads(path.read_text())
    del state["competition"]["competed"]["scope_sha"]
    path.write_text(json.dumps(state))
    assert out(team("next", "X"))["stage"] == "plan-review"


def test_a_note_after_a_plans_path_still_holds_the_path():
    """#168: `Makefile (new)` or `(moved from b/y.py)` in a plan's files held no item that touches the same path."""
    module = load_roles_module()
    for entry, path in (("Makefile (new)", "Makefile"), ("a/x.py (moved from b/y.py)", "a/x.py"),
                        ("a/x.py (moved from ../y.py)", "a/x.py"), ("Makefile  (new: generated)", "Makefile"),
                        ("Makefile (new\nfrom: ../lib)", "Makefile"),
                        ("docs/1) Setup/Makefile (new: copied from ../lib)", "docs/1) Setup/Makefile"),
                        ("assets/Logo (dark).svg (moved from icons/logo.svg)", "assets/Logo (dark).svg"),
                        ("app (old)/Dockerfile (new: copy from ../Dockerfile)", "app (old)/Dockerfile")):
        claimed = module.listed_paths(entry)
        assert module.shared(claimed, [path]), (entry, claimed)
        assert module.touched(entry, listed=True) in claimed, entry  # what was held before still is
    assert "" in module.listed_paths("./ (format all Python files)")
    assert module.listed_paths("(new)") == ["(new)"] and module.listed_paths("a/x.py") == ["a/x.py"]


def test_a_relative_import_in_a_reason_is_not_the_whole_repository():
    """#169: a `../` in a ticket's reason made the item wait for every other build."""
    module = load_roles_module()
    assert module.touched("- [MODIFY] web/app.js: import helper from ../lib/util.js") == "web/app.js*"
    assert module.touched("web/app.js: import ../lib/util.js", listed=True) == "web/app.js*"
    assert module.touched("- [MODIFY] docs/A: b/../c.py") == ""
    assert module.touched("- [MODIFY] docs/..: x") == ""
    assert module.touched("- [MODIFY] src/My Game/.. build: edit") == ""
    assert module.touched("- [MODIFY] docs/Release: notes/..: edit") == ""


@pytest.mark.parametrize("path", ["prompts/situate.md", "templates/alignment-input.md"])
def test_a_reply_with_a_line_limit_says_it(path):
    text = (MOD / path).read_text(encoding="utf-8")
    assert f"at most {load_roles_module().ENTRY_MAX} characters" in " ".join(text.split())
