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
    refused(roles("check", "--map", path), "roles: levels.3.gates.1.after: the level has no stage deploy")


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
    found = out(roles("brief", "dev", "--level", 1, "--item", "ABC-12", *VARS))
    assert found["description"] == "dev: ABC-12"
    assert metrics.role_of(found["description"]) == "dev"


def test_brief_fills_the_variables_the_script_owns(roles):
    prompt = out(roles("brief", "dev", "--level", 1, "--item", "ABC-12", *VARS))["prompt"]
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
                      "--var", "rules=AGENTS.md"))
    assert "The request and its sources are at: {rules};" in found["prompt"]


def test_brief_turns_doubled_braces_into_one(roles, copy):
    path = copy()
    (copy.folder / "prompts" / "dev.md").write_text("Write {{\"done\": true}} for {item}. {request_source} {rules}",
                                                    encoding="utf-8")
    found = out(roles("brief", "dev", "--level", 1, "--item", "ABC-12", *VARS, "--map", path))
    assert found["prompt"].startswith('Write {"done": true} for ABC-12. docs/specs/item.md AGENTS.md')


def test_brief_appends_what_the_role_may_write_and_the_reply_shape(roles):
    dev = out(roles("brief", "dev", "--level", 1, "--item", "ABC-12", *VARS))["prompt"]
    assert dev.endswith("\n\nYou may write: code, tests, docs in the repository. Nothing else.\n\nReply with one "
                        "JSON object with exactly these fields and nothing else: done, commits, checks_run, "
                        "deviations, not_verified.\n")


def test_brief_marks_a_role_with_no_writes_read_only(roles):
    prompt = out(roles("brief", "scope", "--level", 2, "--item", "ABC-12", *VARS))["prompt"]
    assert "\n\nRead only: change nothing.\n\n" in prompt


def test_brief_reads_the_prompt_file_at_every_call(roles, copy):
    path = copy()
    first = out(roles("brief", "dev", "--level", 1, "--item", "ABC-12", *VARS, "--map", path))["prompt"]
    (copy.folder / "prompts" / "dev.md").write_text("New text for {item}. {request_source} {rules}", encoding="utf-8")
    second = out(roles("brief", "dev", "--level", 1, "--item", "ABC-12", *VARS, "--map", path))["prompt"]
    assert first != second and second.startswith("New text for ABC-12.")


def two_build_stages(data):
    data["levels"]["2"]["stages"].append({"stage": "fix", "roles": ["dev"]})


def test_brief_needs_stage_for_a_role_in_two_stages(roles, copy):
    path = copy(two_build_stages)
    refused(roles("brief", "dev", "--level", 2, "--item", "ABC-12", *VARS, "--map", path),
            "dev runs in more than one stage of level 2 (build, fix); pass --stage")
    assert out(roles("brief", "dev", "--level", 2, "--item", "ABC-12", "--stage", "fix", *VARS, "--map", path)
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
    found = out(roles("brief", "dev", "--level", 5, "--item", "ABC-12", *VARS))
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
