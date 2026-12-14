import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

import pytest

SKILL = Path(__file__).resolve().parents[1] / "skills" / "jsmd"
MOD = SKILL / "mods" / "roles"
SCRIPT = MOD / "scripts" / "roles.py"
CONFIG = SKILL / "scripts" / "config.py"
PROMPTS = sorted((MOD / "prompts").glob("*.md"))
VARS = ["--var", "request_source=docs/specs/item.md", "--var", "rules=AGENTS.md"]
DEV_VARS = [*VARS, "--var", "workdir=/work/item"]  # the dev prompt also takes the worktree it works in

sys.path.insert(0, str(SKILL / "scripts"))
import metrics  # noqa: E402


def run(*args, settings=None):
    """roles.py with a settings file of its own: never the user's."""
    return subprocess.run([sys.executable, str(SCRIPT), *map(str, args)], capture_output=True, encoding="utf-8",
                          env={**os.environ, "JSMD_CONFIG": str(settings)}, timeout=20)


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
    assert result.stdout.strip() == f"ok: 9 roles, levels 1-5, map {MOD / 'roles.json'}"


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
    "text_only_unknown_role": (set_in("levels", "3", "stages", 3, "text_only", value=["auditor"]),
                               "levels.3.stages.review.text_only: no role auditor"),
    "text_only_not_subset": (set_in("levels", "3", "stages", 3, "text_only", value=["dev"]),
                             "levels.3.stages.review.text_only: dev is not in the stage's roles"),
    "panel_not_boolean": (set_in("levels", "5", "stages", 4, "panel", value="yes"),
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
    assert [s["stage"] for s in four["stages"]] == ["situate", "scope", "plan", "build", "review", "ship", "watch",
                                                    "close"]
    assert (one["review_rounds"], four["review_rounds"]) == (1, 3)
    assert one["gates"] == [] and four["gates"] == [{"after": "plan", "who": "user"}, {"after": "ship", "who": "user"}]


def test_list_class_picks_the_level_the_class_starts_at(roles):
    found = out(roles("list", "--class", "standard"))
    assert (found["level"], found["class"]) == (3, "standard")


def test_list_gives_a_level_the_class_that_reaches_it(roles):
    assert out(roles("list", "--level", 2))["class"] == "trivial"
    assert out(roles("list", "--level", 5))["class"] == "critical"


def test_list_without_level_prints_every_level(roles):
    assert [level["level"] for level in out(roles("list"))["levels"]] == [1, 2, 3, 4, 5]


def test_list_text_only_keeps_only_the_text_only_roles(roles):
    review = out(roles("list", "--level", 3, "--text-only"))["stages"][3]
    assert [r["role"] for r in review["roles"]] == ["reviewer"]


def test_list_without_text_only_keeps_every_role_and_shows_text_only(roles):
    review = out(roles("list", "--level", 3))["stages"][3]
    assert [r["role"] for r in review["roles"]] == ["reviewer", "qa"]
    assert review["text_only"] == ["reviewer"] and review["panel"] is False


def test_list_a_stage_without_text_only_runs_every_role_for_text_only_items(roles):
    review = out(roles("list", "--level", 5, "--text-only"))["stages"][4]
    assert [r["role"] for r in review["roles"]] == ["reviewer", "qa"] and review["panel"] is True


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
    assert found["returns"] == ["findings", "verdict", "not_checked"] and found["writes"] == []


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
    assert dev.endswith("\n\nYou may write: code, tests, docs in the repository. Nothing else.\n\nReply with one "
                        "JSON object with exactly these fields and nothing else: done, commits, checks_run, "
                        "deviations, not_verified.\n")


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
    "text_only_empty": (set_in("levels", "3", "stages", 3, "text_only", value=[]),
                        "levels.3.stages.review.text_only: must be a non-empty list of role ids"),
    "text_only_twice": (set_in("levels", "3", "stages", 3, "text_only", value=["reviewer", "reviewer"]),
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
    "text_only_entry_blank": (set_in("levels", "3", "stages", 3, "text_only", value=[" "]),
                              "levels.3.stages.review.text_only: entry 0 (' ') must be a role id"),
    "returns_entry_blank": (set_in("roles", "qa", "returns", value=[" "]),
                            "roles.qa.returns: entry 0 (' ') is not a field name"),
    "writes_entry_blank": (set_in("roles", "dev", "writes", value=[" "]),
                           "roles.dev.writes: entry 0 (' ') must be one non-blank line"),
    "prompt_with_a_nul_byte": (set_in("roles", "dev", "prompt", value="prompts/dev\u0000.md"),
                               "roles.dev.prompt: prompt path holds a NUL byte"),
    "stage_roles_nested_list": (set_in("levels", "1", "stages", 0, "roles", value=[["dev"]]),
                                "levels.1.stages.build.roles: entry 0 (a list) must be a role id"),
    "text_only_an_object": (set_in("levels", "3", "stages", 3, "text_only", value={"reviewer": True}),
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
    "role_twice_in_a_stage": (set_in("levels", "3", "stages", 3, "roles", value=["reviewer", "qa", "qa"]),
                              "levels.3.stages.review.roles: qa is listed twice"),
    "returns_entry_empty": (set_in("roles", "qa", "returns", value=["verdict", ""]),
                            "roles.qa.returns: entry 1 ('') is not a field name"),
    "writes_entry_empty": (set_in("roles", "dev", "writes", value=[""]), "roles.dev.writes: entry 0 ('')"),
    "roles_entry_empty": (set_in("levels", "1", "stages", 1, "roles", value=[""]),
                          "levels.1.stages.review.roles: entry 0 ('') must be a role id"),
    "text_only_entry_empty": (set_in("levels", "3", "stages", 3, "text_only", value=[""]),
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


def test_brief_peers_is_none_for_a_reviewer_alone(roles):
    assert "Other reviewers at this stage: none." in review_brief(roles, 1)


def test_brief_peers_names_the_other_roles_of_the_stage(roles):
    assert "Other reviewers at this stage: QA." in review_brief(roles, 3)


def test_brief_peers_follows_the_text_only_set(roles):
    assert "Other reviewers at this stage: none." in review_brief(roles, 3, "--text-only")


def test_brief_peers_names_a_shared_display_once(roles, copy):
    path = copy(both(add_role("qa_two", "QA"),
                     set_in("levels", "3", "stages", 3, "roles", value=["reviewer", "qa", "qa_two"])))
    assert "Other reviewers at this stage: QA." in review_brief(roles, 3, "--map", path)


def test_brief_refuses_a_var_for_peers(roles):
    refused(roles("brief", "reviewer", "--level", 1, "--item", "ABC-12", *VARS, "--var", "diff=a..b",
                  "--var", "peers=QA"), "--var peers is filled by brief itself")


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

    def call(*args, env=None):
        return subprocess.run([sys.executable, str(SCRIPT), *map(str, args)], capture_output=True, encoding="utf-8",
                              env={**call.env, **(env or {})}, timeout=20)
    call.state = state
    call.env = {**os.environ, "JSMD_CONFIG": str(path), "XDG_STATE_HOME": str(tmp_path / "xdg"),
                "HOME": str(tmp_path / "home")}
    return call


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
    found = walk(team, "ABC-12", ("done", "scope"), ("done", "plan"))
    assert {k: found[k] for k in ("action", "after", "who")} == {"action": "gate", "after": "plan", "who": "user"}
    refused(team("done", "ABC-12", "build"), "next for ABC-12 is the gate after plan, passed by user, not done build")
    found = out(team("gate", "ABC-12", "plan", "--by", "user"))
    assert (found["action"], found["stage"], found["round"]) == ("run", "build", 1)


def test_gate_refuses_a_wrong_who(team):
    walk(team, "ABC-12", ("start", "--level", 3), ("done", "scope"), ("done", "plan"))
    refused(team("gate", "ABC-12", "plan", "--by", "qa"),
            "the gate after plan, passed by user, not the gate after plan by qa")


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
    found = walk(team, "ABC-12", ("start", "--level", 3), ("done", "scope"), ("done", "plan"), ("gate", "plan",
                 "--by", "user"), ("done", "build"), ("done", "review"), ("done", "ship"),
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
         ("gate", "scope", "--by", "user"), ("done", "plan"), ("gate", "plan", "--by", "user"))
    for _ in range(3):
        walk(team, "ABC-12", ("done", "build"), ("done", "review", "--fail"))
    assert out(team("relevel", "ABC-12", "--level", 1))["action"] == "rounds-exhausted"
    found = out(team("relevel", "ABC-12", "--more-rounds", 1))
    assert (found["action"], found["stage"], found["round"]) == ("run", "build", 4), "the yes gives a real round"
    walk(team, "ABC-12", ("done", "build"), ("done", "review", "--fail"))
    assert out(team("next", "ABC-12"))["action"] == "rounds-exhausted", "and only that one"


def test_a_passed_gate_stays_in_the_log_when_its_stage_is_reopened(team):
    walk(team, "ABC-12", ("start", "--level", 3), ("done", "scope"), ("done", "plan"), ("gate", "plan", "--by", "user"),
         ("reopen", "plan", "--note", "a smaller plan"))
    assert state_of(team)["gates"] == []
    lines = [entry["what"] for entry in state_of(team)["log"]]
    assert "gate after plan passed by user" in lines and lines[-1] == "reopened plan: a smaller plan"


def test_fail_on_a_stage_other_than_review_is_refused(team):
    out(team("start", "ABC-12", "--level", 1))
    refused(team("done", "ABC-12", "build", "--fail"), "--fail is only for the stage named review, not build")


def test_a_text_only_item_is_reviewed_by_the_text_only_roles(team):
    found = walk(team, "ABC-12", ("start", "--level", 3, "--text-only"), ("done", "scope"), ("done", "plan"),
                 ("gate", "plan", "--by", "user"), ("done", "build"))
    assert found["stage"] == "review" and found["text_only"] is True
    assert [r["role"] for r in found["roles"]] == ["reviewer"]


def test_relevel_code_brings_the_other_reviewers_back(team):
    walk(team, "ABC-12", ("start", "--level", 3, "--text-only"), ("done", "scope"), ("done", "plan"),
         ("gate", "plan", "--by", "user"), ("done", "build"))
    found = out(team("relevel", "ABC-12", "--code"))
    assert [r["role"] for r in found["roles"]] == ["reviewer", "qa"] and found["text_only"] is False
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
    walk(team, "ABC-12", ("start", "--level", 3), ("done", "scope"), ("done", "plan"), ("gate", "plan", "--by", "user"))
    found = out(team("relevel", "ABC-12", "--level", 4))
    assert (found["level"], found["stage"]) == (4, "situate")
    found = out(team("done", "ABC-12", "situate"))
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
    assert [row["vars"] for row in found["roles"]] == [["diff", "request_source", "rules"]]


def test_next_at_build_asks_for_workdir(team):
    assert out(team("start", "ABC-12", "--level", 1))["roles"][0]["vars"] == ["request_source", "rules", "workdir"]


def test_next_at_watch_asks_for_signals(team):
    found = walk(team, "ABC-12", ("start", "--level", 4), ("done", "situate"), ("done", "scope"), ("done", "plan"),
                 ("gate", "plan", "--by", "user"), ("done", "build"), ("done", "review"), ("done", "ship"),
                 ("gate", "ship", "--by", "user"))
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
    walk(team, "ABC-12", ("start", "--level", 3), ("done", "scope"), ("done", "plan"), ("gate", "plan", "--by", "user"),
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
    path = copy(set_in("levels", "1", "gates", value=[{"after": "build", "who": "reviewer"}]))
    walk(team, "ABC-12", ("start", "--level", 1, "--map", path), ("done", "build", "--map", path),
         ("gate", "build", "--by", "reviewer", "--map", path))
    assert "passed_by" not in state_of(team)["gates"][0]
    refused(team("gate", "ABC-12", "build", "--by", "dev", "--map", path), "not the gate after build by dev")


def test_relevel_text_only_on_a_code_item_keeps_only_the_text_only_reviewers(team):
    walk(team, "ABC-12", ("start", "--level", 3), ("done", "scope"), ("done", "plan"), ("gate", "plan", "--by", "user"),
         ("done", "build"))
    found = out(team("relevel", "ABC-12", "--text-only"))
    assert found["text_only"] is True and [r["role"] for r in found["roles"]] == ["reviewer"]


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
    """The calls modes/team.md makes, on level 5 of the shipped map: four failed reviews, one more round after
    the rounds run out, and a no at the gate after review, up to finished."""
    assert out(team("status", "ABC-12"))["started"] is False
    step = out(team("start", "ABC-12", "--level", 5))
    ran, fails, said_no = [], 4, False
    while step["action"] != "finished":
        assert out(team("next", "ABC-12")) == step
        if step["action"] == "run":
            ran.append((step["stage"], step["n"]))
            fail = step["stage"] == "review" and fails > 0
            fails -= fail
            step = out(team("done", "ABC-12", step["stage"], "--n", step["n"], *(["--fail"] if fail else []),
                            "--note", f"{step['stage']} replied"))
        elif step["action"] == "rounds-exhausted":
            assert (step["rounds"], step["review_rounds"], step["after_last_round"]) == (4, 3, "ask-user")
            step = out(team("relevel", "ABC-12", "--more-rounds", 1))
        elif step["after"] == "review" and not said_no:
            said_no = True
            step = out(team("reopen", "ABC-12", "build", "--note", "the user wants the error message changed"))
        else:
            step = out(team("gate", "ABC-12", step["after"], "--by", "user"))
    stages = [stage for stage, _ in ran]
    assert stages == ["situate", "scope", "plan"] + ["build", "review"] * 6 + ["ship", "watch", "close"]
    assert [n for _, n in ran] == list(range(1, 19))
    assert said_no and "reopened build: the user wants the error message changed" in [
        line["what"] for line in state_of(team)["log"]]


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
