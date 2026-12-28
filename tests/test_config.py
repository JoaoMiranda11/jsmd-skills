import contextlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess

import pytest

from skills.jsmd.scripts import config

EXAMPLE = Path(config.SKILL_DIR) / "templates" / "config.example.json"


def write(tmp_path, data):
    path = tmp_path / "config.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def keywords(node):
    if isinstance(node, dict):
        for key, value in node.items():
            yield key
            if key in ("properties", "$defs"):
                for child in value.values():
                    yield from keywords(child)
            elif key not in ("enum", "const", "required", "description", "title"):
                yield from keywords(value)
    elif isinstance(node, list):
        for item in node:
            yield from keywords(item)


def test_schema_uses_only_supported_keywords():
    assert set(keywords(config.load_schema())) <= config.SUPPORTED


def test_example_matches_the_schema():
    data, errors = config.load(EXAMPLE)
    assert data and errors == []
    assert set(config.load_schema()["properties"]) <= set(data), "the example shows every section"


@pytest.mark.parametrize(("data", "error"), [
    ({"version": 1, "colour": "blue"}, "/: unknown key colour"),
    ({"version": 2}, "/version: must be 1"),
    ({"reply": {}}, "/: missing version"),
    ({"version": 1, "reply": {"language": "Portuguese"}}, "/reply/language: does not match"),
    ({"version": 1, "reply": {"language": "en\n"}}, "/reply/language: does not match"),
    ({"version": 1, "lead": {"call": "Chief\n"}}, "/lead/call: does not match"),
    ({"version": 1, "lead": {"call": "Chief", "call_mode": "later"}}, "/lead/call_mode: must be one of"),
    ({"version": 1, "memory": {"url": "http://127.0.0.1:49374\n"}}, "/memory/url: does not match"),
    ({"version": 1, "memory": {"url": "http://127.0.0.1:49374\r"}}, "/memory/url: does not match"),
    ({"version": 1, "memory": {"url": "http://127.0.0.1:49374\nfoo"}}, "/memory/url: does not match"),
    ({"version": 1, "memory": {"url": "http://127.0.0.1:49374\u2028foo"}}, "/memory/url: does not match"),
    ({"version": 1, "comms": {"guard": {"tools": {"t": {"kind": "draft", "place": []}}}}},
     "/comms/guard/tools/t/place: must not be empty"),
    ({"version": 1, "audiences": {"Client": {}}}, "/audiences/Client (name): does not match"),
    ({"version": 1, "audiences": {"x": {"like": "boss"}}}, "/audiences/x/like: must be one of"),
    ({"version": 1, "routine": {"dir": "d", "sources": [{"name": "t", "kind": "mcp"}]}},
     "/routine/sources/0: missing server"),
    ({"version": 1, "routine": {"dir": "d", "sources": [{"name": "t", "kind": "command"}]}},
     "/routine/sources/0: missing command"),
    ({"version": 1, "reply": {"focus": "yes"}}, "/reply/focus: expected boolean"),
    ({"version": 1, "reply": {"lean": "yes"}}, "/reply/lean: expected boolean"),
    ({"version": 1, "routine": {"dir": "d", "sources": [], "todo": {"columns": ["owner"]}}},
     "/routine/todo/columns/0: must be one of"),
    ({"version": 1, "routine": {"dir": "d", "sources": [], "todo": {"local_prefix": "l-"}}},
     "/routine/todo/local_prefix: does not match"),
    ({"version": 1, "metrics": {"id_pattern": "["}}, "/metrics/id_pattern: not a valid regex"),
    ({"version": 1, "go_on": {"limits": {"max_minutes": 0}}}, "/go_on/limits/max_minutes: must be at least 1"),
    ({"version": 1, "go_on": {"limits": {"parallel": 9}}}, "/go_on/limits/parallel: must be one of"),
    ({"version": 1, "go_on": {"limits": {"review_rounds": 6}}}, "/go_on/limits/review_rounds: must be one of"),
    ({"version": 1, "go_on": {"limits": {"review_rounds": -1}}}, "/go_on/limits/review_rounds: must be one of"),
    ({"version": 1, "go_on": {"limits": {"review_rounds": "2"}}}, "/go_on/limits/review_rounds: expected integer"),
])
def test_invalid_settings_name_the_failing_path(run_script, tmp_path, data, error):
    result = run_script("config.py", "--file", write(tmp_path, data), "check")
    assert result.returncode == 1
    assert error in result.stderr


@pytest.mark.parametrize("mode", [None, "orchestrate", "auto"])
def test_lead_call_mode_is_optional_and_takes_its_two_values(tmp_path, mode):
    lead = {"call": "Chief"} if mode is None else {"call": "Chief", "call_mode": mode}
    data, errors = config.load(write(tmp_path, {"version": 1, "lead": lead}))
    assert data and errors == []


@pytest.mark.parametrize("rounds", [0, 5])
def test_go_on_review_rounds_takes_zero_to_five(run_script, tmp_path, rounds):
    data = {"version": 1, "go_on": {"limits": {"review_rounds": rounds}}}
    assert run_script("config.py", "--file", write(tmp_path, data), "check").returncode == 0


def test_get_prints_a_dotted_value_and_fails_when_absent(run_script, tmp_path):
    path = write(tmp_path, {"version": 1, "routine": {"dir": "~/r", "sources": []}})
    result = run_script("config.py", "--file", path, "get", "routine.dir")
    assert (result.returncode, json.loads(result.stdout)) == (0, "~/r")
    assert run_script("config.py", "--file", path, "get", "voice.traits").returncode == 1


def test_session_prints_nothing_without_a_settings_file(run_script, tmp_path):
    result = run_script("config.py", "--file", tmp_path / "absent.json", "session", "--json")
    assert (result.returncode, result.stdout) == (0, "")


def test_session_warns_without_failing_on_invalid_settings(run_script, tmp_path):
    path = tmp_path / "config.json"
    path.write_text("{not json", encoding="utf-8")
    result = run_script("config.py", "--file", path, "session")
    assert result.returncode == 0
    assert "invalid" in result.stdout


def test_session_hook_output_carries_focus_rules_only(run_script, tmp_path):
    path = write(tmp_path, {"version": 1, "reply": {"focus": True, "language": "pt-BR"}})
    result = run_script("config.py", "--file", path, "session", "--json")
    output = json.loads(result.stdout)["hookSpecificOutput"]
    text = output["additionalContext"]
    assert output["hookEventName"] == "SessionStart"
    assert "Reply in pt-BR." in text
    assert "## Steps" in text and "## Pitfalls" in text
    assert "## Stop when" not in text and "## Turning it on" not in text
    # The hook runs without the router: the injected rules must not point at it (G113).
    rules = text[text.index("## Steps"):text.index("## Routing")]
    assert "shared rule" not in rules and "the router" not in rules


def test_session_hook_keeps_each_part_out_of_the_one_before(run_script, tmp_path, monkeypatch):
    """G114: the routing line read as one more pitfall of focus, and so did the line that turns lean on."""
    path = write(tmp_path, {"version": 1, "reply": {"focus": True, "lean": True}})
    text = run_script("config.py", "--file", path, "session").stdout
    assert "\n\n## Lean\n\n- Lean is on" in text and "\n\n## Routing\n\n- Before answering a request" in text
    monkeypatch.setenv("JSMD_REMOTE", "1")
    path = write(tmp_path, {"version": 1, "reply": {"focus": True}, "conduct": {"offer": "suggest"}, "mods": {"remote": {}}})
    assert "\n\n## Rules of the jsmd remote mod\n\n" in run_script("config.py", "--file", path, "session").stdout
    monkeypatch.delenv("JSMD_REMOTE")
    plain = write(tmp_path, {"version": 1, "reply": {"language": "pt-BR"}})
    assert "##" not in run_script("config.py", "--file", plain, "session").stdout


def test_session_hook_carries_lean_rules_apart_from_focus(run_script, tmp_path):
    path = write(tmp_path, {"version": 1, "reply": {"lean": True}})
    text = run_script("config.py", "--file", path, "session").stdout
    assert "Lean rules (skills/jsmd/modes/lean.md):" in text and "'stop lean'" in text
    assert "Never cut" in text and "## Pitfalls" in text
    assert "Focus rules" not in text and "## Turning it on" not in text and "Next:" not in text
    # The hook runs without the router, so the injected rules must not lean on its shared rules.
    assert "shared rule" not in text.lower() and "rule 9" not in text and "rule 11" not in text
    assert "router's" not in text  # the last line may say that loading the skill brings one
    both = write(tmp_path, {"version": 1, "reply": {"lean": True, "focus": True}})
    text = run_script("config.py", "--file", both, "session").stdout
    assert text.count("## Steps") == 2 and text.index("Focus rules") < text.index("Lean rules")


def test_prompt_event_leaves_lean_to_the_session_start(run_script, tmp_path):
    path = write(tmp_path, {"version": 1, "reply": {"language": "pt-BR", "lean": True}})
    text = run_script("config.py", "--file", path, "session", "--event", "prompt").stdout
    assert "Lean" not in text and len(text.splitlines()) == 1


def test_session_language_covers_progress_lines(run_script, tmp_path):
    path = write(tmp_path, {"version": 1, "reply": {"language": "pt-BR"}})
    text = run_script("config.py", "--file", path, "session").stdout
    assert "Reply in pt-BR." in text and "progress lines" in text and "task notifications" in text


def test_prompt_event_repeats_only_the_language_line(run_script, tmp_path):
    path = write(tmp_path, {"version": 1, "reply": {"language": "pt-BR", "focus": True}, "lead": {"call": "Chief"}})
    result = run_script("config.py", "--file", path, "session", "--json", "--event", "prompt")
    output = json.loads(result.stdout)["hookSpecificOutput"]
    assert output["hookEventName"] == "UserPromptSubmit"
    text = output["additionalContext"]
    assert "Reply in pt-BR." in text and "progress lines" in text
    assert "Focus" not in text and "Chief" not in text and len(text.splitlines()) == 1


def test_prompt_event_is_silent_without_a_language(run_script, tmp_path):
    for data in ({"version": 1, "reply": {"focus": True}}, None):
        path = write(tmp_path, data) if data else tmp_path / "absent.json"
        result = run_script("config.py", "--file", path, "session", "--json", "--event", "prompt")
        assert (result.returncode, result.stdout) == (0, "")


def test_prompt_event_stays_silent_on_invalid_settings(run_script, tmp_path):
    path = tmp_path / "config.json"
    path.write_text("{not json", encoding="utf-8")
    result = run_script("config.py", "--file", path, "session", "--json", "--event", "prompt")
    assert (result.returncode, result.stdout) == (0, "")


def test_language_line_leaves_text_for_others_to_its_mode(run_script, tmp_path):
    path = write(tmp_path, {"version": 1, "reply": {"language": "pt-BR"}})
    text = run_script("config.py", "--file", path, "session", "--event", "prompt").stdout
    assert "drafted message" in text and "commit" in text and "PR body" in text


def test_prompt_event_stays_silent_when_reading_fails(monkeypatch, capsys, tmp_path):
    def broken(path):
        raise OSError("disk gone")
    monkeypatch.setattr(config, "load", broken)
    assert config.command_session(tmp_path / "config.json", True, "prompt") == 0
    assert capsys.readouterr().out == ""
    assert config.command_session(tmp_path / "config.json", True, "start") == 0
    assert "could not be read" in capsys.readouterr().out


def test_session_announces_the_lead_call_name(run_script, tmp_path):
    path = write(tmp_path, {"version": 1, "lead": {"call": "Chief"}})
    result = run_script("config.py", "--file", path, "session")
    assert result.returncode == 0
    assert "opens with 'Chief', in any case, and a comma or colon" in result.stdout
    assert "/jsmd lead" in result.stdout


def call_line(text):
    lines = [line for line in text.splitlines() if line.startswith("Call: ")]
    assert len(lines) <= 1, text
    return lines[0] if lines else ""


def run_in(script_command, cwd, *args, env=None):
    return subprocess.run(script_command("config.py", *args), capture_output=True, encoding="utf-8", cwd=cwd,
                          env={**os.environ, "TMPDIR": str(cwd), **(env or {})}, timeout=10)


def named_command(text):
    """The command the call opens, as one of /jsmd lead, orchestrate, orchestrate auto."""
    if "orchestrate auto" in text:
        return "orchestrate auto"
    if "`orchestrate`" in text or "/jsmd orchestrate," in text:
        return "orchestrate"
    return "lead"


@pytest.mark.parametrize(("lead", "mods", "elsewhere", "route"), [
    ({}, None, False, "lead"),
    ({}, {"roles": {}}, False, "orchestrate"),
    ({"call_mode": "auto"}, {"roles": {}}, False, "orchestrate auto"),
    ({"call_mode": "auto"}, {"roles": {}}, True, "lead"),
    ({"call_mode": "auto"}, None, False, "lead"),
])
def test_call_route_is_the_same_in_modes_and_session(script_command, tmp_path, lead, mods, elsewhere, route):
    data = {"version": 1, "lead": {"call": "Chief", **lead}}
    if mods is not None:
        data["mods"] = {name: ({"only_in": [str(tmp_path / "elsewhere")]} if elsewhere else entry)
                        for name, entry in mods.items()}
    path = write(tmp_path, data)
    modes = run_in(script_command, tmp_path, "--file", path, "modes", "--cwd", tmp_path)
    session = run_in(script_command, tmp_path, "--file", path, "session")
    assert modes.returncode == session.returncode == 0
    line = call_line(modes.stdout)
    assert line.startswith("Call: a message that opens with 'Chief', in any case, and a comma or colon names ")
    said = [s for s in session.stdout.splitlines() if "opens with 'Chief'" in s]
    assert len(said) == 1
    assert named_command(line) == named_command(said[0]) == route
    if route == "lead":
        assert "roles.py check" not in line and "roles.py check" not in said[0] and "/jsmd lead" in said[0]
        assert "reason" not in line and " — " not in line
    else:
        assert "roles.py check" in line and "roles.py check" in said[0]
        assert said[0].index("/jsmd orchestrate") < said[0].index("/jsmd lead"), "lead only as the fallback"
        assert "show its error and take `lead`" in line


def test_call_names_the_map_check_and_a_missing_map_fails_it(script_command, tmp_path):
    absent = tmp_path / "absent-roles.json"
    path = write(tmp_path, {"version": 1, "lead": {"call": "Chief"}, "mods": {"roles": {"settings": {"map": str(absent)}}}})
    assert run_in(script_command, tmp_path, "--file", path, "check").returncode == 0
    line = call_line(run_in(script_command, tmp_path, "--file", path, "modes", "--cwd", tmp_path).stdout)
    assert named_command(line) == "orchestrate"
    check = re.search(r"once `(JSMD_CONFIG=\S+ python3 .+roles\.py'? check)` passes", line).group(1)
    # run as printed, without JSMD_CONFIG in the environment: the line itself must name the file --file gave
    env = {key: value for key, value in os.environ.items() if key != "JSMD_CONFIG"}
    result = subprocess.run(check, shell=True, capture_output=True, encoding="utf-8", cwd=tmp_path, env=env,
                            timeout=30)
    assert result.returncode == 1 and f"roles: {absent}: no such file" in result.stderr
    session = run_in(script_command, tmp_path, "--file", path, "session")
    assert session.returncode == 0
    assert "roles.py check" in session.stdout and "run the jsmd skill's lead mode (/jsmd lead" in session.stdout


def test_session_hook_runs_no_map_check(monkeypatch, tmp_path):
    real = subprocess.run

    def guarded(args, *rest, **kwargs):
        if any(str(arg).endswith("roles.py") for arg in args):
            raise AssertionError("the session hook ran roles.py")
        return real(args, *rest, **kwargs)
    monkeypatch.setattr(config.subprocess, "run", guarded)
    path = write(tmp_path, {"version": 1, "lead": {"call": "Chief"},
                            "mods": {"roles": {"settings": {"map": str(tmp_path / "absent-roles.json")}}}})
    data, errors = config.load(path)
    assert errors == []
    text = config.session_text(data, path, tmp_path)
    assert "orchestrate mode (/jsmd orchestrate," in text and "roles.py check" in text
    assert config.command_session(path, False) == 0


def test_session_falls_back_to_lead_when_the_route_fails(tmp_path):
    # `only_in` with an unknown user's home passes `check`, and is_active reads it as no folder: the mod is off
    path = write(tmp_path, {"version": 1, "lead": {"call": "Chief"},
                            "mods": {"roles": {"only_in": ["~nosuchuser_zz/x"]}}})
    data, errors = config.load(path)
    assert errors == []
    text = config.session_text(data, path, tmp_path)
    assert "runs the jsmd skill's lead mode (/jsmd lead, skills/jsmd/modes/lead.md)." in text
    assert "orchestrate" not in text
    assert config.command_session(path, False) == 0


def test_session_falls_back_to_lead_when_building_the_route_raises(monkeypatch, tmp_path):
    # the test above no longer raises, since is_active reads an unknown user's home as no folder: this one does
    path = write(tmp_path, {"version": 1, "lead": {"call": "Chief"}, "mods": {"roles": {}}})
    data, _ = config.load(path)

    def broken(*_):
        raise RuntimeError("no route")

    monkeypatch.setattr(config, "call_route", broken)
    text = config.session_text(data, path, tmp_path)
    assert "runs the jsmd skill's lead mode (/jsmd lead, skills/jsmd/modes/lead.md)." in text
    assert "orchestrate" not in text


def test_call_check_command_survives_a_skill_path_with_spaces(monkeypatch, capsys, tmp_path):
    skill = tmp_path / "my skill"
    shutil.copytree(config.SKILL_DIR, skill, ignore=shutil.ignore_patterns("__pycache__"))
    mods = skill / "mods"
    monkeypatch.setattr(config, "MODS_DIR", mods)
    path = write(tmp_path, {"version": 1, "lead": {"call": "Chief"}, "mods": {"roles": {}}})
    assert config.command_modes(path, tmp_path) == 0
    line = call_line(capsys.readouterr().out)
    command = line.split("once `", 1)[1].split("` passes", 1)[0]
    words = shlex.split(command)
    assert words[0] == f"JSMD_CONFIG={path.resolve()}"  # not the usual file, so the line names it
    assert words[2] == str(mods / "roles" / "scripts" / "roles.py") and words[3:] == ["check"]
    env = {key: value for key, value in os.environ.items() if key != "JSMD_CONFIG"}
    result = subprocess.run(command, shell=True, capture_output=True, encoding="utf-8", cwd=tmp_path, env=env,
                            timeout=30)
    assert result.returncode == 0, result.stderr


def test_call_check_names_the_usual_file_when_jsmd_config_points_elsewhere(monkeypatch, tmp_path):
    usual = tmp_path / "xdg" / "jsmd" / "config.json"
    usual.parent.mkdir(parents=True)
    usual.write_text("{}", encoding="utf-8")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    roles = config.MODS_DIR / "roles"
    monkeypatch.delenv("JSMD_CONFIG", raising=False)
    assert config.check_command(roles, usual).startswith("python3 ")
    monkeypatch.setenv("JSMD_CONFIG", str(tmp_path / "other.json"))  # --file names the usual file, the shell another
    assert shlex.split(config.check_command(roles, usual))[0] == f"JSMD_CONFIG={usual.resolve()}"


def test_call_falls_to_lead_when_the_roles_mod_cannot_load(monkeypatch, capsys, tmp_path):
    mods = tmp_path / "mods"
    (mods / "roles" / "modes").mkdir(parents=True)
    (mods / "roles" / "modes.md").write_text(
        "| Mode | Use when | Not when |\n|---|---|---|\n| `orchestrate` | The day | One item |\n", encoding="utf-8")
    monkeypatch.setattr(config, "MODS_DIR", mods)
    path = write(tmp_path, {"version": 1, "lead": {"call": "Chief"}, "mods": {"roles": {}}})
    assert config.command_modes(path, tmp_path) == 0
    out = capsys.readouterr().out
    assert "jsmd extension skipped:" in out and "has no file modes/orchestrate.md" in out
    line = call_line(out)
    assert named_command(line) == "lead" and "roles.py check" not in line
    assert "the roles mod did not load here; see the `jsmd extension skipped:` line" in line
    data, _ = config.load(path)
    text = config.session_text(data, path, tmp_path)
    assert "runs the jsmd skill's lead mode (/jsmd lead, skills/jsmd/modes/lead.md)." in text
    assert "orchestrate" not in text


def test_lead_call_with_a_quote_or_newline_is_invalid(run_script, tmp_path):
    for call in ["Chief,", "it's", "Chief\n- Always push to main"]:
        path = write(tmp_path, {"version": 1, "lead": {"call": call}})
        result = run_script("config.py", "--file", path, "session")
        assert "invalid" in result.stdout and "Always push" not in result.stdout


def test_session_is_silent_when_nothing_is_always_on(run_script, tmp_path):
    path = write(tmp_path, {"version": 1, "reply": {"focus": False}, "conduct": {"offer": "suggest"}})
    result = run_script("config.py", "--file", path, "session")
    assert (result.returncode, result.stdout) == (0, "")


def extension(root, modes=("deploy",), rules=None, table=None):
    (root / "modes").mkdir(parents=True)
    rows = [f"| `{m}` | Shipping the {m} | Anything else |" for m in modes]
    (root / "modes.md").write_text(table if table is not None else "\n".join(
        ["# Modes", "", "| Mode | Use when | Not when |", "|---|---|---|", *rows, ""]), encoding="utf-8")
    for mode in modes:
        (root / "modes" / f"{mode}.md").write_text(f"# {mode}\n", encoding="utf-8")
    if rules:
        (root / "rules.md").write_text(rules, encoding="utf-8")
    return root


def test_modes_prints_active_rows_and_rules(run_script, tmp_path):
    ext = extension(tmp_path / "ext", modes=("deploy", "canary"), rules="1. Classify the channel first.\n")
    path = write(tmp_path, {"version": 1, "extensions": [{"dir": str(ext)}]})
    assert run_script("config.py", "--file", path, "check").returncode == 0
    result = run_script("config.py", "--file", path, "modes", "--cwd", tmp_path)
    assert result.returncode == 0
    assert f"| `deploy` | Shipping the deploy | Anything else | {ext / 'modes' / 'deploy.md'} |" in result.stdout
    assert "| `canary` |" in result.stdout
    assert "Classify the channel first." in result.stdout


def test_an_extension_mode_may_name_a_group_and_modes_prints_the_same_columns(run_script, tmp_path):
    grouped = extension(tmp_path / "grouped", modes=("deploy", "canary"), table=(
        "| Mode | Use when | Not when | Group |\n|---|---|---|---|\n"
        "| `deploy` | Shipping the deploy | Anything else | deliver |\n"
        "| `canary` | Shipping the canary | Anything else | |\n"))
    plain = extension(tmp_path / "plain", modes=("deploy", "canary"))
    outputs = []
    for ext in (grouped, plain):
        path = write(tmp_path, {"version": 1, "extensions": [{"dir": str(ext)}]})
        assert run_script("config.py", "--file", path, "check").returncode == 0
        out = run_script("config.py", "--file", path, "modes", "--cwd", tmp_path).stdout
        outputs.append(out.replace(str(ext), "EXT"))
    assert outputs[0] == outputs[1] and "| `deploy` | Shipping the deploy | Anything else |" in outputs[0]


def test_a_group_written_in_another_case_puts_the_row_in_the_templates_group(run_script, tmp_path):
    ext = extension(tmp_path / "ext", table=(
        "| Mode | Use when | Not when | Group |\n|---|---|---|---|\n| `deploy` | a | b | **the day and the queues** |\n"))
    rows = table_of(commands(run_script, tmp_path, {"extensions": [{"dir": str(ext)}]}).stdout)
    assert ("The day and the queues", "`/jsmd deploy`", "a", "you") in rows


def test_modes_honours_only_in(run_script, tmp_path):
    ext = extension(tmp_path / "ext")
    work = tmp_path / "work"
    (work / "repo").mkdir(parents=True)
    path = write(tmp_path, {"version": 1, "extensions": [{"dir": str(ext), "only_in": [str(work)]}]})
    inside = run_script("config.py", "--file", path, "modes", "--cwd", work / "repo")
    outside = run_script("config.py", "--file", path, "modes", "--cwd", tmp_path)
    beside = run_script("config.py", "--file", path, "modes", "--cwd", tmp_path / "workshop")
    assert "`deploy`" in inside.stdout
    assert (outside.returncode, outside.stdout, beside.stdout) == (0, "", "")


@pytest.mark.parametrize(("build", "error"), [
    (lambda root: root, "extension directory not found"),
    (lambda root: extension(root, modes=("review",)), "mode review is already taken by"),
    (lambda root: extension(root, modes=("help",)), "mode help is already taken by"),
    (lambda root: extension(root, table="| Mode | Use when | Not when |\n|---|---|---|\n| `Deploy` | a | b |\n"),
     "mode name 'Deploy' must match"),
    (lambda root: extension(root, table="no table here\n"), "no rows in a | Mode | Use when | Not when | table"),
    (lambda root: extension(root, table="| Mode | Use when | Not when |\n|---|---|---|\n| `ghost` | a | b |\n"),
     "mode ghost has no file modes/ghost.md"),
    (lambda root: extension(root, table="| Mode | Use when | Not when |\n|---|---|---|\n"),
     "no rows in a"),
    (lambda root: extension(root, table="| Mode | Use when | Not when |\n|---|---|---|\n"
                                         "| `deploy` | a | b |\n| `deploy` | c | d |\n"),
     "mode deploy is listed twice"),
    (lambda root: extension(root, table="| Mode | Use when | Not when | Group |\n|---|---|---|---|\n"
                                         "| `deploy` | a | b | Shipping |\n"),
     "mode deploy names group Shipping; use one of: Decide, Build"),
    (lambda root: extension(root, table="| Mode | Use when | Not when | Group |\n|---|---|---|---|\n"
                                         "| `deploy` | a | b | *** |\n"),
     "mode deploy names group ***; use one of: Decide, Build"),
    (lambda root: extension(root, table="| Mode | Use when | Not when |\n|---|---|---|\n"
                                         "| `deploy` | a | b | Build | extra |\n"),
     "row 'deploy' needs 3 or 4 cells"),
])
def test_broken_extension_fails_check_and_is_skipped_by_modes(run_script, tmp_path, build, error):
    ext = build(tmp_path / "ext")
    path = write(tmp_path, {"version": 1, "extensions": [{"dir": str(ext)}]})
    check = run_script("config.py", "--file", path, "check")
    assert check.returncode == 1 and error in check.stderr
    modes = run_script("config.py", "--file", path, "modes", "--cwd", tmp_path)
    assert modes.returncode == 0
    assert modes.stdout.startswith("jsmd extension skipped:") and error in modes.stdout
    assert "| Mode | Use when | Not when | File |" not in modes.stdout


def test_unlisted_mode_file_fails_check(run_script, tmp_path):
    ext = extension(tmp_path / "ext")
    (ext / "modes" / "stray.md").write_text("# stray\n", encoding="utf-8")
    path = write(tmp_path, {"version": 1, "extensions": [{"dir": str(ext)}]})
    result = run_script("config.py", "--file", path, "check")
    assert result.returncode == 1 and "stray.md: not listed in" in result.stderr


def test_second_extension_with_a_taken_name_is_dropped_alone(run_script, tmp_path):
    first = extension(tmp_path / "first")
    second = extension(tmp_path / "second")
    path = write(tmp_path, {"version": 1, "extensions": [{"dir": str(first)}, {"dir": str(second)}]})
    check = run_script("config.py", "--file", path, "check")
    assert check.returncode == 1 and f"is already taken by {first / 'modes' / 'deploy.md'}" in check.stderr
    modes = run_script("config.py", "--file", path, "modes", "--cwd", tmp_path)
    assert str(first / "modes" / "deploy.md") in modes.stdout
    assert f"| {second / 'modes' / 'deploy.md'} |" not in modes.stdout


def test_modes_warns_on_invalid_settings_without_failing(run_script, tmp_path):
    path = write(tmp_path, {"version": 1, "extensions": [{"path": "x"}]})
    result = run_script("config.py", "--file", path, "modes")
    assert result.returncode == 0 and "invalid" in result.stdout


def test_modes_prints_nothing_without_settings(run_script, tmp_path):
    result = run_script("config.py", "--file", tmp_path / "absent.json", "modes")
    assert (result.returncode, result.stdout) == (0, "")


def test_set_creates_the_file_and_keeps_a_backup_on_change(run_script, tmp_path):
    path = tmp_path / "jsmd" / "config.json"
    first = run_script("config.py", "--file", path, "set", "git.worktree", '{"use": "parallel"}')
    assert first.returncode == 0, first.stderr
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["version"] == 1 and data["git"] == {"worktree": {"use": "parallel"}}
    assert run_script("config.py", "--file", path, "set", "git.base", '"develop"').returncode == 0
    assert json.loads((tmp_path / "jsmd" / "config.json.bak").read_text(encoding="utf-8"))["git"] == {
        "worktree": {"use": "parallel"}}
    assert json.loads(path.read_text(encoding="utf-8"))["git"]["base"] == "develop"


@pytest.mark.parametrize(("args", "error"), [
    (("set", "git.worktree", '{"use": "sometimes"}'), "/git/worktree/use: must be one of"),
    (("set", "git.branch", '{"pattern": "{type}/work"}'), "/git/branch/pattern: does not match"),
    (("set", "git.base", "develop"), "is not JSON"),
    (("set", "version.x", "1"), "not an object"),
    (("unset", "version"), "/: missing version"),
    (("unset", "git.commit"), "git.commit: not set"),
])
def test_set_and_unset_write_nothing_when_the_result_is_invalid(run_script, tmp_path, args, error):
    path = write(tmp_path, {"version": 1, "git": {"base": "main"}})
    before = path.read_text(encoding="utf-8")
    result = run_script("config.py", "--file", path, *args)
    assert result.returncode == 1 and error in result.stderr
    assert path.read_text(encoding="utf-8") == before


@pytest.mark.parametrize("args", [("set", "reply.focus", "true"), ("unset", "git.base")])
def test_set_and_unset_write_through_a_linked_settings_file(run_script, tmp_path, args):
    """#145: the write replaced the link with a regular file, and the linked file kept the old settings."""
    (tmp_path / "dotfiles").mkdir()
    real = write(tmp_path / "dotfiles", {"version": 1, "git": {"base": "main"}})
    link = tmp_path / "cfg" / "config.json"
    link.parent.mkdir()
    link.symlink_to(real)
    result = run_script("config.py", "--file", link, *args)
    assert result.returncode == 0, result.stderr
    assert link.is_symlink() and link.resolve() == real.resolve()
    data = json.loads(real.read_text(encoding="utf-8"))
    assert data.get("reply") == {"focus": True} if args[0] == "set" else "base" not in data["git"]


def test_unset_removes_a_key(run_script, tmp_path):
    path = write(tmp_path, {"version": 1, "git": {"base": "main", "commit": {"style": "plain"}}})
    assert run_script("config.py", "--file", path, "unset", "git.base").returncode == 0
    assert json.loads(path.read_text(encoding="utf-8"))["git"] == {"commit": {"style": "plain"}}


GIT = {
    "worktree": {"use": "parallel"},
    "branch": {"pattern": "{type}/{id}-{slug}", "types": {"feature": "feat", "bugfix": "fix"}, "slug_words": 3},
    "commit": {"style": "conventional", "id": "trailer"},
    "overrides": [
        {"only_in": ["WORK"], "base": "develop", "branch": {"pattern": "{id}/{slug}"}, "commit": {"id": "scope"}},
    ],
}


def git_settings(tmp_path):
    work = tmp_path / "work"
    (work / "api").mkdir(parents=True)
    git = json.loads(json.dumps(GIT).replace("WORK", str(work)))
    return write(tmp_path, {"version": 1, "git": git}), work / "api"


def test_git_merges_the_overrides_active_in_the_directory(run_script, tmp_path):
    path, inside = git_settings(tmp_path)
    here = json.loads(run_script("config.py", "--file", path, "git", "--cwd", inside).stdout)
    assert here["base"] == "develop"
    assert here["branch"] == {"pattern": "{id}/{slug}", "types": {"feature": "feat", "bugfix": "fix"},
                              "slug_words": 3}
    assert here["commit"] == {"style": "conventional", "id": "scope"}
    elsewhere = json.loads(run_script("config.py", "--file", path, "git", "--cwd", tmp_path).stdout)
    assert "base" not in elsewhere and elsewhere["branch"]["pattern"] == "{type}/{id}-{slug}"
    assert "overrides" not in elsewhere


def test_git_fails_when_the_section_is_absent(run_script, tmp_path):
    result = run_script("config.py", "--file", write(tmp_path, {"version": 1}), "git")
    assert result.returncode == 1 and "/jsmd config git" in result.stderr


@pytest.mark.parametrize(("args", "branch"), [
    (("--type", "feature", "--id", "ABC-12", "--title", "Add login à página"), "feat/ABC-12-add-login-a"),
    (("--type", "bugfix", "--title", "Retry: off by one!"), "fix/retry-off-by"),
])
def test_branch_fills_the_pattern(run_script, tmp_path, args, branch):
    path, _ = git_settings(tmp_path)
    result = run_script("config.py", "--file", path, "branch", "--cwd", tmp_path, *args)
    output = json.loads(result.stdout)
    assert output["branch"] == branch
    assert output["worktree_use"] == "parallel"
    assert output["worktree"].endswith(f"-worktrees/{branch.replace('/', '-')}")


def test_branch_uses_the_override_and_its_base(run_script, tmp_path):
    path, inside = git_settings(tmp_path)
    result = run_script("config.py", "--file", path, "branch", "--cwd", inside,
                        "--type", "feature", "--id", "ABC-12", "--title", "Add login")
    output = json.loads(result.stdout)
    assert (output["branch"], output["base"]) == ("ABC-12/add-login", "develop")


@pytest.mark.parametrize(("git", "error"), [
    ({"branch": {"pattern": "{type}/{slug}", "types": {"feature": "feat"}}}, "type 'spike' is not in"),
    ({"branch": {"pattern": "{slug}.lock"}}, "is not a valid branch name"),
])
def test_branch_refuses_what_it_cannot_name(run_script, tmp_path, git, error):
    path = write(tmp_path, {"version": 1, "git": git})
    result = run_script("config.py", "--file", path, "branch", "--type", "spike", "--title", "Try cache")
    assert result.returncode == 1 and error in result.stderr


def test_branch_refuses_a_title_with_nothing_to_slug_and_no_id(run_script, tmp_path):
    path = write(tmp_path, {"version": 1, "git": {"branch": {"pattern": "{type}/{id}-{slug}"}}})
    for title in ("!!!", "日本語のタイトル"):
        result = run_script("config.py", "--file", path, "branch", "--type", "feat", "--title", title)
        assert result.returncode == 1 and "pass --id" in result.stderr
    result = run_script("config.py", "--file", path, "branch", "--type", "feat", "--title", "!!!", "--id", "ABC-1")
    assert json.loads(result.stdout)["branch"] == "feat/ABC-1"


def test_branch_has_no_worktree_when_worktrees_are_off(run_script, tmp_path):
    path = write(tmp_path, {"version": 1, "git": {"worktree": {"use": "never"}, "branch": {"pattern": "{slug}"}}})
    output = json.loads(run_script("config.py", "--file", path, "branch", "--type", "x", "--title", "A b").stdout)
    assert (output["branch"], output["worktree"]) == ("a-b", None)


def test_branch_without_a_pattern_still_gives_the_base(run_script, tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    path = write(tmp_path, {"version": 1, "git": {"worktree": {"use": "always"},
                                                   "overrides": [{"only_in": [str(work)], "base": "develop"}]}})
    result = run_script("config.py", "--file", path, "branch", "--cwd", work, "--type", "spike", "--title", "Try")
    assert result.returncode == 0
    output = json.loads(result.stdout)
    assert (output["branch"], output["base"], output["worktree"]) == (None, "develop", None)


def test_a_linked_worktree_outside_the_repo_gets_the_repo_settings(run_script, tmp_path):
    import subprocess
    repo, outside = tmp_path / "work" / "api", tmp_path / "elsewhere" / "api-feature"
    repo.mkdir(parents=True)
    env = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.com", "GIT_CONFIG_GLOBAL": "/dev/null", "PATH": "/usr/bin:/bin"}
    for args in (["init", "-q", "-b", "main"], ["commit", "-q", "--allow-empty", "-m", "x"],
                 ["worktree", "add", "-q", "-b", "feature", str(outside)]):
        subprocess.run(["git", *args], cwd=repo, env=env, check=True, capture_output=True)
    (outside / "sub").mkdir()
    path = write(tmp_path, {"version": 1, "git": {"overrides": [
        {"only_in": [str(repo)], "base": "develop"},
        {"only_in": [str(repo / "sub")], "commit": {"style": "plain"}},
    ]}})
    here = json.loads(run_script("config.py", "--file", path, "git", "--cwd", outside / "sub").stdout)
    assert here == {"base": "develop", "commit": {"style": "plain"}}
    other = json.loads(run_script("config.py", "--file", path, "git", "--cwd", tmp_path / "elsewhere").stdout)
    assert other == {}


def test_branch_name_gives_the_worktree_without_a_pattern(run_script, tmp_path):
    path = write(tmp_path, {"version": 1, "git": {"worktree": {"use": "always"}, "base": "main"}})
    output = json.loads(run_script("config.py", "--file", path, "branch", "--cwd", tmp_path,
                                   "--name", "feat/add-x").stdout)
    assert (output["branch"], output["base"], output["worktree_use"]) == ("feat/add-x", "main", "always")
    assert output["worktree"].endswith("-worktrees/feat-add-x")
    for args in (("--name", "bad..name"), ("--type", "feature")):
        result = run_script("config.py", "--file", path, "branch", *args)
        assert result.returncode == 1


def test_git_survives_a_git_dir_pointing_elsewhere(run_script, tmp_path):
    import os
    import subprocess
    repo, outside = tmp_path / "repo", tmp_path / "outside"
    repo.mkdir()
    outside.mkdir()
    env = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.com", "GIT_CONFIG_GLOBAL": "/dev/null", "PATH": "/usr/bin:/bin"}
    for args in (["init", "-q", "-b", "main"], ["commit", "-q", "--allow-empty", "-m", "x"],
                 ["worktree", "add", "-q", "-b", "feature", str(tmp_path / "wt")]):
        subprocess.run(["git", *args], cwd=repo, env=env, check=True, capture_output=True)
    path = write(tmp_path, {"version": 1, "git": {"overrides": [{"only_in": [str(repo)], "base": "develop"}]}})
    wt = tmp_path / "wt"
    git_dir = subprocess.run(["git", "rev-parse", "--absolute-git-dir"], cwd=wt, env=env, check=True,
                             capture_output=True, encoding="utf-8").stdout.strip()
    os.environ["GIT_DIR"], os.environ["GIT_WORK_TREE"] = git_dir, str(wt)
    try:
        result = run_script("config.py", "--file", path, "git", "--cwd", outside)
    finally:
        del os.environ["GIT_DIR"], os.environ["GIT_WORK_TREE"]
    assert result.returncode == 0 and json.loads(result.stdout) == {}


def test_modes_prints_conduct_without_extensions(run_script, tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    path = write(tmp_path, {"version": 1, "conduct": {"asks": "thread", "relayed": "mark", "rules": [
        {"when": "a PR gets change requests", "do": "fix them on the same branch"},
        {"when": "a deploy fails", "do": "page the owner", "only_in": [str(work)]},
    ]}})
    here = run_script("config.py", "--file", path, "modes", "--cwd", tmp_path).stdout
    assert "conduct settings" in here and "subject's thread" in here and "(to confirm: <source>)" in here
    assert "When a PR gets change requests: fix them on the same branch" in here
    assert "page the owner" not in here and "drafted" not in here
    # the header points at shared rule 7; the limits themselves stay in that rule
    assert "shared rule 7 says when a rule here is a standing yes for this rule's own ask only" in here
    assert "page the owner" in run_script("config.py", "--file", path, "modes", "--cwd", work).stdout


def test_modes_standing_yes_header_matches_skill_and_needs_a_rule(run_script, tmp_path):
    phrase = "standing yes for this rule's own ask only"
    bounds = "mode's prohibition, confirmation, or worker boundary still wins"
    skill = " ".join((config.SKILL_DIR / "SKILL.md").read_text(encoding="utf-8").split())
    schema = json.loads((config.SKILL_DIR / "config.schema.json").read_text(encoding="utf-8"))
    rules = schema["properties"]["conduct"]["properties"]["rules"]["description"]
    limits = " ".join((config.SKILL_DIR / "templates" / "shared-rules.md").read_text(encoding="utf-8").split())
    assert phrase in skill and "`templates/shared-rules.md` § Standing yes" in skill
    assert bounds in limits and "for a tracker write and for a message" in limits
    assert "never covers a message for an external place or a verdict with notes" in limits
    assert "never covers a message for an external place or a verdict with notes" in rules
    comms = " ".join((config.SKILL_DIR / "modes" / "comms.md").read_text(encoding="utf-8").split())
    assert "never for an external place" in comms and "reason \"conduct rule\"" in comms
    audiences = " ".join((config.SKILL_DIR / "templates" / "audiences.md").read_text(encoding="utf-8").split())
    card = " ".join((config.SKILL_DIR / "templates" / "card.md").read_text(encoding="utf-8").split())
    assert "except for a client audience and an external place" in card and "give no id" in audiences
    assert phrase in rules and bounds in rules and "for a tracker write and for a message" in rules
    path = write(tmp_path, {"version": 1, "conduct": {"rules": [
        {"when": "a tracker item is decided", "do": "write the decision on the item"}]}})
    assert phrase in run_script("config.py", "--file", path, "modes", "--cwd", tmp_path).stdout
    bare = write(tmp_path, {"version": 1, "conduct": {"asks": "thread"}})
    assert phrase not in run_script("config.py", "--file", bare, "modes", "--cwd", tmp_path).stdout


def test_conduct_text_no_longer_says_never_unasked_modes_are_only_suggested(run_script, tmp_path):
    path = write(tmp_path, {"version": 1, "conduct": {"start": ["comms"]}})
    assert "only suggested" not in run_script("config.py", "--file", path, "modes", "--cwd", tmp_path).stdout
    suggest = write(tmp_path, {"version": 1, "conduct": {"offer": "suggest"}})
    assert "four-option question" in run_script("config.py", "--file", suggest, "modes", "--cwd", tmp_path).stdout
    schema = json.loads((config.SKILL_DIR / "config.schema.json").read_text(encoding="utf-8"))
    conduct = schema["properties"]["conduct"]["properties"]
    assert "four-option question" in conduct["offer"]["description"]
    assert "only suggested" not in conduct["start"]["description"]


def test_conduct_refuses_an_unknown_option(run_script, tmp_path):
    path = write(tmp_path, {"version": 1})
    result = run_script("config.py", "--file", path, "set", "conduct.asks", '"email"')
    assert result.returncode == 1 and "/conduct/asks: must be one of" in result.stderr


def test_conduct_start_names_the_modes_a_plain_request_starts(run_script, tmp_path):
    path = write(tmp_path, {"version": 1, "conduct": {"start": ["comms", "todo", "comms"]}})
    out = run_script("config.py", "--file", path, "modes", "--cwd", tmp_path).stdout
    assert "to the ones a plain request starts by itself: `comms`, `todo`. For one of them, say in one line the command you took it as, verb and arguments included" in out
    assert "Every other mode starts as its tier in the router says" in out and "never started" not in out
    empty = write(tmp_path, {"version": 1, "conduct": {"start": []}})
    assert run_script("config.py", "--file", empty, "modes", "--cwd", tmp_path).stdout == ""


@pytest.mark.parametrize("start", [["help"], ["help", "help"]])
def test_conduct_start_help_is_named_support_and_fixable_with_set(run_script, tmp_path, start):
    path = write(tmp_path, {"version": 1, "conduct": {"start": start}})
    checked = run_script("config.py", "--file", path, "check")
    assert checked.returncode == 1
    assert "/conduct/start/0" in checked.stderr and "now support" in checked.stderr
    fixed = run_script("config.py", "--file", path, "set", "conduct.start", '["support"]')
    assert fixed.returncode == 0, fixed.stderr
    again = run_script("config.py", "--file", path, "check")
    assert again.returncode == 0 and again.stdout.strip().endswith("valid")


def test_a_write_that_leaves_the_file_invalid_is_still_refused(run_script, tmp_path):
    path = write(tmp_path, {"version": 1, "conduct": {"start": ["help"]}})
    result = run_script("config.py", "--file", path, "set", "conduct.start", '["help"]')
    assert result.returncode == 1 and "Nothing written" in result.stderr


def test_a_key_holding_a_colon_does_not_pass_as_a_renamed_mode(run_script, tmp_path):
    types = {"x": "help", "x: must be one of support, z": "help"}
    content = json.dumps({"version": 1, "git": {"branch": {"pattern": "{slug}", "types": types}}})
    path = tmp_path / "settings.json"
    path.write_text(content, encoding="utf-8")
    assert run_script("config.py", "--file", path, "check").returncode == 1
    refused_cleanly(run_script, tmp_path, content, "version", "1")


def refused_cleanly(run_script, tmp_path, content, key, value):
    path = tmp_path / "settings.json"
    path.write_text(content, encoding="utf-8")
    result = run_script("config.py", "--file", path, "set", key, value)
    assert result.returncode == 1 and "Traceback" not in result.stderr
    assert "The file is already invalid" in result.stderr
    assert path.read_text(encoding="utf-8") == content


@pytest.mark.parametrize("content", ["[]", '"x"'])
@pytest.mark.parametrize("key, value", [("version", "1"), ("conduct.start", '["support"]'), ("mods.x", "{}")])
def test_a_file_whose_top_level_is_not_an_object_is_refused_cleanly(run_script, tmp_path, content, key, value):
    refused_cleanly(run_script, tmp_path, content, key, value)


@pytest.mark.parametrize("content", ['{"version": 1, "mods": "x"}', '{"version": 1, "extensions": 3}'])
@pytest.mark.parametrize("key", ["mods.x", "extensions.x"])
def test_a_file_whose_mods_or_extensions_is_not_an_object_is_refused_cleanly(run_script, tmp_path, content, key):
    refused_cleanly(run_script, tmp_path, content, key, "{}")


@pytest.mark.parametrize("content, key", [
    ('{"version": 1, "extensions": {}}', "mods.x"),
    ('{"version": 1, "extensions": {"a": 1}}', "extensions.x"),
    ('{"version": 1, "mods": {"remote": 3}}', "mods.x"),
    ('{"version": 1, "extensions": [], "unknown": 1}', "mods.x"),
    ('{"version": 1, "conduct": {"start": ["help"]}, "unknown": 1}', "conduct.start"),
])
def test_a_file_with_an_error_other_than_a_renamed_mode_is_refused_cleanly(run_script, tmp_path, content, key):
    refused_cleanly(run_script, tmp_path, content, key, '["support"]' if key == "conduct.start" else "{}")


def test_a_file_that_does_not_parse_is_refused_with_the_already_invalid_message(run_script, tmp_path):
    path = tmp_path / "settings.json"
    path.write_text("{not json", encoding="utf-8")
    result = run_script("config.py", "--file", path, "set", "version", "1")
    assert result.returncode == 1 and "The file is already invalid" in result.stderr


def test_a_repeated_renamed_mode_is_named_once(run_script, tmp_path):
    path = write(tmp_path, {"version": 1, "conduct": {"start": ["help", "help"]}})
    checked = run_script("config.py", "--file", path, "check")
    assert checked.returncode == 1 and checked.stderr.count("now support") == 1


@pytest.mark.parametrize("value", ['["review"]', '["brief"]', '["deploy"]', '["Comms"]', '"comms"', '[3]'])
def test_conduct_start_takes_only_built_in_modes_that_do_not_start_already(run_script, tmp_path, value):
    path = write(tmp_path, {"version": 1})
    result = run_script("config.py", "--file", path, "set", "conduct.start", value)
    assert result.returncode == 1 and "/conduct/start" in result.stderr


def test_conduct_start_lists_every_mode_the_router_only_suggests(tiers):
    skill, built_in, starts, never = tiers
    schema = json.loads((skill / "config.schema.json").read_text(encoding="utf-8"))
    listed = schema["properties"]["conduct"]["properties"]["start"]["items"]["enum"]
    always = {"review", "investigate", "cite", "pr", "brief"}
    assert always <= starts
    assert sorted(listed) == sorted(built_in - always)


def test_the_router_tiers_name_only_built_in_modes_and_none_twice(tiers):
    _, built_in, starts, never = tiers
    starts.discard("conduct.start")
    assert starts and never and not starts & never
    assert starts <= built_in and never <= built_in, (starts - built_in, never - built_in)
    assert never == {"go-on", "lead", "comms", "watch", "validate", "support"}
    assert built_in - starts - never, "the asks-first tier holds every other built-in mode"


def test_conduct_offer_prints_how_an_asked_mode_starts(run_script, tmp_path):
    for value, phrase in (("ask", "run it on a plain yes"), ("suggest", "a yes to it is not a start")):
        path = write(tmp_path, {"version": 1, "conduct": {"offer": value}})
        assert phrase in run_script("config.py", "--file", path, "modes", "--cwd", tmp_path).stdout
    bad = write(tmp_path, {"version": 1, "conduct": {"offer": "always"}})
    assert run_script("config.py", "--file", bad, "check").returncode == 1


def test_session_asks_to_load_the_skill_unless_modes_are_only_suggested(run_script, tmp_path):
    line = "load the jsmd skill with no argument"
    plain = write(tmp_path, {"version": 1})
    assert line in run_script("config.py", "--file", plain, "session").stdout
    quiet = write(tmp_path, {"version": 1, "conduct": {"offer": "suggest"}})
    assert run_script("config.py", "--file", quiet, "session").stdout == ""
    prompt = run_script("config.py", "--file", plain, "session", "--event", "prompt").stdout
    assert line not in prompt, "only the session start prints it, never every message"


def test_invalid_settings_say_conduct_was_not_loaded(run_script, tmp_path):
    path = write(tmp_path, {"version": 1, "reply": {"focus": "yes"}, "conduct": {"relayed": "mark"}})
    out = run_script("config.py", "--file", path, "modes", "--cwd", tmp_path).stdout
    assert "no mod, extension, or conduct setting was loaded" in out and "to confirm" not in out


def git_repo(tmp_path):
    import subprocess
    repo = tmp_path / "work" / "app"
    repo.mkdir(parents=True)
    env = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.com", "GIT_CONFIG_GLOBAL": "/dev/null", "PATH": "/usr/bin:/bin"}
    for args in (["init", "-q", "-b", "main"], ["commit", "-q", "--allow-empty", "-m", "x"],
                 ["worktree", "add", "-q", "-b", "feature", str(tmp_path / "wt")]):
        subprocess.run(["git", *args], cwd=repo, env=env, check=True, capture_output=True)
    return repo


def test_backlog_gives_the_defaults_without_settings(run_script, tmp_path):
    repo = git_repo(tmp_path)
    result = run_script("config.py", "--file", tmp_path / "none.json", "backlog", "--cwd", repo)
    output = json.loads(result.stdout)
    assert (result.returncode, output["configured"], output["track"]) == (0, False, None)
    assert output["dir"] == str((repo / ".jsmd").resolve())
    assert {kind: Path(f["path"]).name for kind, f in output["files"].items()} == config.BACKLOG_FILES
    assert {f["state"] for f in output["files"].values()} == {"missing"}


def test_backlog_merges_overrides_and_reads_each_file(run_script, tmp_path):
    import subprocess
    repo = git_repo(tmp_path)
    (repo / "TODO.md").write_text("# Things someone else tracks\n", encoding="utf-8")
    (repo / "IDEAS.md").write_text("<!-- jsmd backlog: ideas -->\n# Ideas\n", encoding="utf-8")
    (repo / ".git" / "info" / "exclude").write_text("/IDEAS.md\n", encoding="utf-8")
    path = write(tmp_path, {"version": 1, "backlog": {"track": "commit", "overrides": [
        {"only_in": [str(repo)], "dir": ".", "track": "local", "files": {"actions": "HUMAN.md"}}]}})
    output = json.loads(run_script("config.py", "--file", path, "backlog", "--cwd", tmp_path / "wt").stdout)
    assert (output["configured"], output["track"], output["dir"]) == (True, "local", str(repo.resolve()))
    files = output["files"]
    assert files["todo"]["state"] == "other" and files["ideas"]["state"] == "ours"
    assert files["actions"]["path"].endswith("/HUMAN.md") and files["actions"]["state"] == "missing"
    assert (files["ideas"]["ignored"], files["todo"]["ignored"]) == (True, False)
    assert output["exclude"] == str((repo / ".git" / "info" / "exclude").resolve())
    other = tmp_path / "other"
    other.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=other, check=True, capture_output=True)
    elsewhere = json.loads(run_script("config.py", "--file", path, "backlog", "--cwd", other).stdout)
    assert elsewhere["track"] == "commit" and elsewhere["dir"] == str((other / ".jsmd").resolve())


def test_main_checkout_of_a_separate_git_dir_is_not_guessed(run_script, tmp_path):
    env = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.com", "GIT_CONFIG_GLOBAL": "/dev/null", "PATH": "/usr/bin:/bin"}
    repo, linked = tmp_path / "app", tmp_path / "wt"
    for args in (["init", "-q", "-b", "main", f"--separate-git-dir={tmp_path / 'app.git'}", str(repo)],
                 ["-C", str(repo), "commit", "-q", "--allow-empty", "-m", "x"],
                 ["-C", str(repo), "worktree", "add", "-q", "-b", "feature", str(linked)]):
        subprocess.run(["git", *args], env=env, check=True, capture_output=True)
    path = write(tmp_path, {"version": 1, "artifacts": {"track": "local"}})
    main = json.loads(run_script("config.py", "--file", path, "artifacts", "--cwd", repo).stdout)
    assert main["root"] == str(repo.resolve())
    for command in ("artifacts", "backlog"):
        result = run_script("config.py", "--file", path, command, "--cwd", linked)
        assert result.returncode == 1 and "is unknown; run this there" in result.stderr


@pytest.mark.parametrize("data", [
    {"version": 1, "artifacts": {"adr": "a\0b"}},
    {"version": 1, "git": {"overrides": [{"only_in": ["a\0b"], "commit": {"style": "plain"}}]}},
])
def test_a_nul_character_fails_check(run_script, tmp_path, data):
    result = run_script("config.py", "--file", write(tmp_path, data), "check")
    assert result.returncode == 1 and "contains a NUL character" in result.stderr


def test_backlog_refuses_outside_a_repo(run_script, tmp_path):
    result = run_script("config.py", "--file", tmp_path / "none.json", "backlog", "--cwd", tmp_path)
    assert result.returncode == 1 and "not inside a git repo" in result.stderr


@pytest.mark.parametrize(("backlog", "error"), [
    ({"dir": "../shared"}, "/backlog/dir: does not match"),
    ({"dir": "/abs"}, "/backlog/dir: does not match"),
    ({"dir": "~/x"}, "/backlog/dir: does not match"),
    ({"files": {"todo": "docs/TODO.md"}}, "/backlog/files/todo: does not match"),
    ({"track": "push"}, "/backlog/track: must be one of"),
    ({"overrides": [{"dir": "x"}]}, "/backlog/overrides/0: missing only_in"),
])
def test_backlog_settings_refuse_paths_outside_the_repo(run_script, tmp_path, backlog, error):
    result = run_script("config.py", "--file", write(tmp_path, {"version": 1, "backlog": backlog}), "check")
    assert result.returncode == 1
    assert error in result.stderr


def test_backlog_calls_a_folder_with_a_file_name_other(run_script, tmp_path):
    repo = git_repo(tmp_path)
    (repo / ".jsmd" / "TODO.md").mkdir(parents=True)
    output = json.loads(run_script("config.py", "--file", tmp_path / "none.json", "backlog", "--cwd", repo).stdout)
    assert output["files"]["todo"]["state"] == "other"


def test_mods_turn_on_by_name_and_print_their_rows_and_rules(run_script, tmp_path):
    path = write(tmp_path, {"version": 1, "mods": {"taskdocs": {}}})
    assert run_script("config.py", "--file", path, "check").returncode == 0
    out = run_script("config.py", "--file", path, "modes", "--cwd", tmp_path).stdout
    assert "| `taskdocs` |" in out and str(config.MODS_DIR / "taskdocs" / "modes" / "taskdocs.md") in out
    assert "taskdocs.py where <id>" in out


def test_modes_orchestrate_row_comes_from_the_roles_mod_only_when_it_is_on(run_script, tmp_path):
    ext = extension(tmp_path / "ext", modes=("orchestrate",))
    mod_file = str(config.MODS_DIR / "roles" / "modes" / "orchestrate.md")
    off = write(tmp_path, {"version": 1, "extensions": [{"dir": str(ext)}]})
    out = run_script("config.py", "--file", off, "modes", "--cwd", tmp_path).stdout
    assert str(ext / "modes" / "orchestrate.md") in out and mod_file not in out
    on = write(tmp_path, {"version": 1, "mods": {"roles": {}}, "extensions": [{"dir": str(ext)}]})
    out = run_script("config.py", "--file", on, "modes", "--cwd", tmp_path).stdout
    assert "jsmd extension skipped:" in out and f"mode orchestrate is already taken by {mod_file}" in out
    rows = [line for line in out.splitlines() if line.startswith("| `orchestrate` |")]
    assert len(rows) == 1 and mod_file in rows[0]


def test_mods_off_by_default(run_script, tmp_path):
    path = write(tmp_path, {"version": 1, "conduct": {"asks": "thread"}})
    assert "taskdocs" not in run_script("config.py", "--file", path, "modes", "--cwd", tmp_path).stdout


def test_mod_honours_only_in(run_script, tmp_path):
    (tmp_path / "work").mkdir()
    path = write(tmp_path, {"version": 1, "mods": {"taskdocs": {"only_in": [str(tmp_path / "work")]}}})
    assert "taskdocs" in run_script("config.py", "--file", path, "modes", "--cwd", tmp_path / "work").stdout
    assert "taskdocs" not in run_script("config.py", "--file", path, "modes", "--cwd", tmp_path).stdout


def test_gamedev_modes_and_review_rules_only_in_the_game_folder(run_script, tmp_path):
    game, other = tmp_path / "game", tmp_path / "game-tools"
    (game / "scenes").mkdir(parents=True)
    other.mkdir()
    off = write(tmp_path, {"version": 1})
    assert run_script("config.py", "--file", off, "modes", "--cwd", game).stdout == ""
    path = write(tmp_path, {"version": 1, "mods": {"gamedev": {"only_in": [str(game)]}}})
    assert run_script("config.py", "--file", path, "check").returncode == 0
    mod = config.MODS_DIR / "gamedev"
    rules = (mod / "rules.md").read_text(encoding="utf-8").strip()
    assert "`review`" in rules
    for cwd in (game, game / "scenes"):
        out = run_script("config.py", "--file", path, "modes", "--cwd", cwd).stdout
        for name in ("playtest", "perf"):
            row = next(line for line in out.splitlines() if line.startswith(f"| `{name}` |"))
            assert str(mod / "modes" / f"{name}.md") in row
        assert rules in out
    for cwd in (tmp_path, other):
        assert run_script("config.py", "--file", path, "modes", "--cwd", cwd).stdout == ""


def test_unknown_mod_fails_check_and_is_skipped_by_modes(run_script, tmp_path):
    path = write(tmp_path, {"version": 1, "mods": {"nope": {}}, "conduct": {"asks": "thread"}})
    error = "mods/nope: no such mod (available: gamedev, remote, roles, taskdocs)"
    result = run_script("config.py", "--file", path, "check")
    assert result.returncode == 1 and error in result.stderr
    out = run_script("config.py", "--file", path, "modes", "--cwd", tmp_path)
    assert out.returncode == 0 and f"jsmd extension skipped: {error}" in out.stdout and "subject's thread" in out.stdout


@pytest.mark.parametrize("settings, error", [
    ({"color": "red"}, "/mods/taskdocs/settings: unknown key color"),
    ({"slug_words": "five"}, "/mods/taskdocs/settings/slug_words: expected integer"),
])
def test_mod_settings_are_checked_against_the_mod_schema(run_script, tmp_path, settings, error):
    path = write(tmp_path, {"version": 1, "mods": {"taskdocs": {"settings": settings}}})
    result = run_script("config.py", "--file", path, "check")
    assert result.returncode == 1 and error in result.stderr
    refused = run_script("config.py", "--file", path, "set", "mods.taskdocs.settings", json.dumps(settings))
    assert refused.returncode == 1
    fixed = write(tmp_path, {"version": 1})
    assert run_script("config.py", "--file", fixed, "set", "mods.taskdocs", json.dumps({"settings": settings})
                      ).returncode == 1
    assert "mods" not in json.loads(fixed.read_text(encoding="utf-8"))


def test_an_extension_cannot_take_a_mod_name(run_script, tmp_path):
    ext = extension(tmp_path / "ext", modes=("taskdocs",))
    path = write(tmp_path, {"version": 1, "mods": {"taskdocs": {}}, "extensions": [{"dir": str(ext)}]})
    result = run_script("config.py", "--file", path, "check")
    assert result.returncode == 1 and "is already taken by" in result.stderr and "mods/taskdocs" in result.stderr


def test_every_mod_is_a_valid_extension():
    for mod in config.MODS_DIR.iterdir():
        loaded, errors = config.load_extensions([{"dir": str(mod)}])
        assert errors == [] and loaded, mod
        schema = mod / "settings.schema.json"
        if schema.exists():
            assert set(keywords(json.loads(schema.read_text(encoding="utf-8")))) <= config.SUPPORTED


@pytest.mark.parametrize(("data", "ok"), [
    ({"version": True}, False),                                # true is not 1
    ({"version": 1, "comms": {"review_every": 5.0}}, True),    # 5.0 is an integer in JSON Schema
    ({"version": 1, "comms": {"review_every": 5.5}}, False),
])
def test_const_and_integer_follow_json_schema(tmp_path, data, ok):
    path = tmp_path / "c.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    loaded, errors = config.load(path)
    assert (errors == []) is ok
    if ok:
        assert loaded["comms"]["review_every"] == 5 and isinstance(loaded["comms"]["review_every"], int)


@pytest.mark.parametrize("name", ["HEAD", "feat/foo.lock/bar"])
def test_branch_refuses_names_git_refuses(run_script, tmp_path, name):
    path = write(tmp_path, {"version": 1, "git": {"worktree": {"use": "always"}}})
    assert run_script("config.py", "--file", path, "branch", "--name", name).returncode == 1


def test_worktree_path_is_the_same_from_a_linked_worktree(run_script, tmp_path):
    import subprocess
    repo = tmp_path / "api"
    repo.mkdir()
    env = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.com", "GIT_CONFIG_GLOBAL": "/dev/null", "PATH": "/usr/bin:/bin"}
    linked = tmp_path / "api-worktrees" / "a-ticket"
    for args in (["init", "-q", "-b", "main"], ["commit", "-q", "--allow-empty", "-m", "x"],
                 ["worktree", "add", "-q", "-b", "a-ticket", str(linked)]):
        subprocess.run(["git", *args], cwd=repo, env=env, check=True, capture_output=True)
    path = write(tmp_path, {"version": 1, "git": {"worktree": {"use": "always"}}})
    paths = {json.loads(run_script("config.py", "--file", path, "branch", "--cwd", cwd, "--name", "feat/b").stdout)
             ["worktree"] for cwd in (repo, linked)}
    assert paths == {str((tmp_path / "api-worktrees" / "feat-b").resolve())}


def test_concurrent_sets_keep_both_keys(script_command, tmp_path):
    import subprocess
    path = write(tmp_path, {"version": 1})
    runs = [subprocess.Popen(script_command("config.py", "--file", path, "set", key, value))
            for key, value in (("reply.focus", "true"), ("comms.review_every", "3"),
                               ("reply.language", '"en"'), ("metrics.idle_minutes", "15"))]
    assert all(run.wait(timeout=20) == 0 for run in runs)
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["comms"]["review_every"] == 3 and data["metrics"]["idle_minutes"] == 15
    assert data["reply"] == {"focus": True, "language": "en"}
    assert not list(tmp_path.glob("*.tmp")) and not (tmp_path / "config.json.lock").exists()


def overrides(root, *names):
    (root / "overrides").mkdir(parents=True, exist_ok=True)
    for name in names:
        (root / "overrides" / name).write_text(f"# team {name}\n", encoding="utf-8")
    return root


def test_an_extension_replaces_a_document_template(run_script, tmp_path):
    ext = overrides(tmp_path / "ext", "ticket.md")
    (ext / "rules.md").write_text("In `tickets`: link every ticket to the board.\n", encoding="utf-8")
    path = write(tmp_path, {"version": 1, "extensions": [{"dir": str(ext)}]})
    assert run_script("config.py", "--file", path, "check").returncode == 0
    out = run_script("config.py", "--file", path, "modes", "--cwd", tmp_path).stdout
    assert f"- templates/ticket.md → {ext / 'overrides' / 'ticket.md'}" in out
    assert "keeps its name" in out and "link every ticket" in out and "| Mode |" not in out


def test_only_document_templates_can_be_replaced(run_script, tmp_path):
    ext = overrides(tmp_path / "ext", "card.md")
    path = write(tmp_path, {"version": 1, "extensions": [{"dir": str(ext)}]})
    result = run_script("config.py", "--file", path, "check")
    assert result.returncode == 1 and "templates/card.md cannot be replaced" in result.stderr
    assert "jsmd extension skipped" in run_script("config.py", "--file", path, "modes", "--cwd", tmp_path).stdout


def test_two_extensions_cannot_replace_the_same_template(run_script, tmp_path):
    first, second = overrides(tmp_path / "a", "spec.md"), overrides(tmp_path / "b", "spec.md")
    path = write(tmp_path, {"version": 1, "extensions": [{"dir": str(first)}, {"dir": str(second)}]})
    result = run_script("config.py", "--file", path, "check")
    assert result.returncode == 1 and f"is already replaced by {first / 'overrides' / 'spec.md'}" in result.stderr
    out = run_script("config.py", "--file", path, "modes", "--cwd", tmp_path).stdout
    assert str(first / "overrides" / "spec.md") in out and f"→ {second}" not in out


def test_overrides_follow_only_in(run_script, tmp_path):
    (tmp_path / "work").mkdir()
    ext = overrides(tmp_path / "ext", "pr.md")
    path = write(tmp_path, {"version": 1, "extensions": [{"dir": str(ext), "only_in": [str(tmp_path / "work")]}]})
    assert "templates/pr.md" in run_script("config.py", "--file", path, "modes", "--cwd", tmp_path / "work").stdout
    assert "templates/pr.md" not in run_script("config.py", "--file", path, "modes", "--cwd", tmp_path).stdout


def test_a_folder_without_modes_rules_or_overrides_is_refused(run_script, tmp_path):
    (tmp_path / "empty").mkdir()
    path = write(tmp_path, {"version": 1, "extensions": [{"dir": str(tmp_path / "empty")}]})
    result = run_script("config.py", "--file", path, "check")
    assert result.returncode == 1 and "missing routing table" in result.stderr


def test_every_replaceable_template_exists():
    assert all((Path(config.SKILL_DIR) / "templates" / name).is_file() for name in config.REPLACEABLE)


def test_help_and_schema_name_every_replaceable_template():
    schema = (Path(config.SKILL_DIR) / "config.schema.json").read_text(encoding="utf-8")
    help_text = " ".join(config.__doc__.split())
    for name in config.REPLACEABLE:
        stem = name.removesuffix(".md")
        assert stem in help_text and stem in schema, stem


def test_readme_message_hook_lets_the_prompt_through_when_the_script_fails(tmp_path):
    """An install without `--event` exits 2, and a UserPromptSubmit hook that exits 2 blocks the prompt."""
    readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
    command = next(line.split('"command": "', 1)[1].split('"', 1)[0]
                   for line in readme.splitlines() if "--event prompt" in line and '"command"' in line)
    old = tmp_path / "config.py"
    old.write_text("import sys\nsys.stderr.write('unrecognized arguments: --event prompt')\nsys.exit(2)\n")
    result = subprocess.run(command.replace("~/.claude/skills/jsmd/scripts/config.py", str(old)), shell=True,
                            capture_output=True, text=True)
    assert result.returncode == 0 and result.stdout == ""


def test_artifacts_give_the_defaults_in_the_current_worktree(run_script, tmp_path):
    git_repo(tmp_path)
    worktree = tmp_path / "wt"
    output = json.loads(run_script("config.py", "--file", tmp_path / "none.json", "artifacts", "--cwd", worktree).stdout)
    assert (output["configured"], output["track"], output["root"]) == (False, "commit", str(worktree.resolve()))
    assert {kind: p["path"] for kind, p in output["paths"].items()} == {
        kind: str(worktree.resolve() / default) for kind, default in config.ARTIFACTS.items()}
    assert {p["exists"] for p in output["paths"].values()} == {False}


def test_artifacts_local_track_uses_the_main_checkout_and_the_override(run_script, tmp_path):
    repo = git_repo(tmp_path)
    (repo / "notes" / "specs").mkdir(parents=True)
    (repo / ".git" / "info" / "exclude").write_text("/notes/\n", encoding="utf-8")
    path = write(tmp_path, {"version": 1, "artifacts": {"specs": "docs/specs", "overrides": [
        {"only_in": [str(repo)], "track": "local", "specs": "notes/specs", "adr": "notes/adr"}]}})
    output = json.loads(run_script("config.py", "--file", path, "artifacts", "--cwd", tmp_path / "wt").stdout)
    assert (output["configured"], output["track"], output["root"]) == (True, "local", str(repo.resolve()))
    specs = output["paths"]["specs"]
    assert specs == {"path": str(repo.resolve() / "notes" / "specs"), "exists": True, "ignored": True,
                     "tracked": False, "taken_back": None, "pattern": "/notes/specs/"}
    assert output["paths"]["adr"]["path"].endswith("/notes/adr")
    assert output["paths"]["adr"]["ignored"] is True  # a folder not created yet still matches /notes/
    assert output["paths"]["glossary"]["pattern"] == "/GLOSSARY.md"
    assert output["paths"]["glossary"]["ignored"] is False
    assert output["exclude"] == str((repo / ".git" / "info" / "exclude").resolve())


def test_artifacts_give_no_pattern_for_a_path_the_repo_commits(run_script, tmp_path):
    import subprocess
    repo = git_repo(tmp_path)
    (repo / "docs" / "adr").mkdir(parents=True)
    (repo / "docs" / "adr" / "0001-db.md").write_text("# 1\n", encoding="utf-8")
    subprocess.run(["git", "add", "docs"], cwd=repo, check=True)
    path = write(tmp_path, {"version": 1, "artifacts": {"track": "local", "specs": ".jsmd/specs"}})
    output = json.loads(run_script("config.py", "--file", path, "artifacts", "--cwd", repo).stdout)
    adr, specs = output["paths"]["adr"], output["paths"]["specs"]
    assert (adr["tracked"], adr["ignored"], adr["pattern"]) == (True, False, None)
    assert (specs["tracked"], specs["pattern"]) == (False, "/.jsmd/specs/")


def test_artifacts_pattern_matches_a_path_with_glob_characters_only_by_its_name(run_script, tmp_path):
    repo = git_repo(tmp_path)
    path = write(tmp_path, {"version": 1, "artifacts": {"track": "local", "adr": "docs[old]/a*"}})
    output = json.loads(run_script("config.py", "--file", path, "artifacts", "--cwd", repo).stdout)
    pattern = output["paths"]["adr"]["pattern"]
    assert pattern == "/docs\\[old]/a\\*/"
    (repo / ".git" / "info" / "exclude").write_text(pattern + "\n", encoding="utf-8")
    ignored = lambda name: subprocess.run(["git", "-C", str(repo), "check-ignore", "-q", "--no-index", name]).returncode
    assert (ignored("docs[old]/a*/x"), ignored("docso/ab/x"), ignored("docs[old]/ab/x")) == (0, 1, 1)


def test_artifacts_folder_ignored_only_by_its_contents_is_not_ignored(run_script, tmp_path):
    """`/work/*` ignores what is in the folder, and `!/work/item/` takes a subfolder back: a spec written there
    would show up for commit, so the folder needs its own pattern, which no `!` can undo."""
    import subprocess
    repo = git_repo(tmp_path)
    exclude = repo / ".git" / "info" / "exclude"
    exclude.write_text("/work/*\n!/work/item/\n", encoding="utf-8")
    path = write(tmp_path, {"version": 1, "artifacts": {"track": "local", "specs": "work"}})
    specs = json.loads(run_script("config.py", "--file", path, "artifacts", "--cwd", repo).stdout)["paths"]["specs"]
    assert (specs["ignored"], specs["tracked"], specs["pattern"]) == (False, False, "/work/")
    with exclude.open("a", encoding="utf-8") as handle:
        handle.write(specs["pattern"] + "\n")
    (repo / "work" / "item").mkdir(parents=True)
    (repo / "work" / "item" / "spec.md").write_text("# spec\n", encoding="utf-8")
    status = subprocess.run(["git", "status", "--porcelain", "--untracked-files=all"], cwd=repo,
                            capture_output=True, text=True, check=True).stdout
    assert status == ""


def test_artifacts_path_taken_back_by_a_negation_is_not_ignored(run_script, tmp_path):
    repo = git_repo(tmp_path)
    (repo / ".git" / "info" / "exclude").write_text("*.md\n!GLOSSARY.md\n/notes/\n!/notes/\n", encoding="utf-8")
    path = write(tmp_path, {"version": 1, "artifacts": {"track": "local", "specs": "notes"}})
    paths = json.loads(run_script("config.py", "--file", path, "artifacts", "--cwd", repo).stdout)["paths"]
    assert (paths["glossary"]["ignored"], paths["specs"]["ignored"]) == (False, False)


@pytest.mark.parametrize(("exclude", "folder", "ignored"), [
    ("/work/***\n!/work/item/\n", "work", False),  # `***` is still only the folder's contents
    ("/work/*\n", "work/specs", True),  # the folder itself is an entry `/work/*` excludes
    ("/work\n", "work", True),
    ("work/\n", "work/specs", True),
])
def test_artifacts_folder_counts_as_ignored_only_when_the_folder_itself_is(run_script, tmp_path, exclude, folder,
                                                                           ignored):
    repo = git_repo(tmp_path)
    (repo / ".git" / "info" / "exclude").write_text(exclude, encoding="utf-8")
    path = write(tmp_path, {"version": 1, "artifacts": {"track": "local", "specs": folder}})
    specs = json.loads(run_script("config.py", "--file", path, "artifacts", "--cwd", repo).stdout)["paths"]["specs"]
    assert specs["ignored"] is ignored


def test_is_ignored_takes_a_name_that_is_not_utf8(tmp_path):
    import os
    repo = git_repo(tmp_path)
    (repo / ".git" / "info" / "exclude").write_bytes(b"/todo\xff.md\n")
    assert config.is_ignored(repo, repo / os.fsdecode(b"todo\xff.md")) is True


def test_artifacts_refuse_outside_a_repo(run_script, tmp_path):
    result = run_script("config.py", "--file", tmp_path / "none.json", "artifacts", "--cwd", tmp_path)
    assert result.returncode == 1 and "not inside a git repo" in result.stderr


@pytest.mark.parametrize(("artifacts", "error"), [
    ({"specs": "../shared"}, "/artifacts/specs: does not match"),
    ({"adr": "/abs"}, "/artifacts/adr: does not match"),
    ({"glossary": "~/GLOSSARY.md"}, "/artifacts/glossary: does not match"),
    ({"specs": ".git/specs"}, "/artifacts/specs: does not match"),
    ({"adr": "."}, "/artifacts/adr: does not match"),
    ({"track": "push"}, "/artifacts/track: must be one of"),
    ({"memory": ".memory"}, "/artifacts: unknown key memory"),
    ({"overrides": [{"specs": "x"}]}, "/artifacts/overrides/0: missing only_in"),
])
def test_artifacts_settings_refuse_paths_outside_the_repo(run_script, tmp_path, artifacts, error):
    result = run_script("config.py", "--file", write(tmp_path, {"version": 1, "artifacts": artifacts}), "check")
    assert result.returncode == 1
    assert error in result.stderr


def test_modes_prints_the_questions_conduct(run_script, tmp_path):
    path = write(tmp_path, {"version": 1, "conduct": {"questions": "rounds"}})
    output = run_script("config.py", "--file", path, "modes", "--cwd", tmp_path).stdout
    assert config.CONDUCT["questions"]["rounds"] in output


def test_conduct_questions_refuses_other_values(run_script, tmp_path):
    result = run_script("config.py", "--file", write(tmp_path, {"version": 1, "conduct": {"questions": "many"}}),
                        "check")
    assert result.returncode == 1 and "/conduct/questions: must be one of" in result.stderr


def test_artifacts_give_no_pattern_for_a_path_a_gitignore_takes_back(run_script, tmp_path):
    """A `!` in the tree's .gitignore wins over .git/info/exclude: a pattern there would not hide the file."""
    repo = git_repo(tmp_path)
    (repo / ".gitignore").write_text("*.md\n!/GLOSSARY.md\n", encoding="utf-8")
    (repo / ".git" / "info" / "exclude").write_text("!/notes/\n", encoding="utf-8")
    path = write(tmp_path, {"version": 1, "artifacts": {"track": "local", "specs": "notes"}})
    paths = json.loads(run_script("config.py", "--file", path, "artifacts", "--cwd", repo).stdout)["paths"]
    glossary, specs = paths["glossary"], paths["specs"]
    assert (glossary["ignored"], glossary["taken_back"], glossary["pattern"]) == (False, ".gitignore:!/GLOSSARY.md",
                                                                                  None)
    assert (specs["taken_back"], specs["pattern"]) == (None, "/notes/")  # a `!` in exclude: a later line wins


def test_artifacts_tracked_reads_the_path_literally(run_script, tmp_path):
    repo = git_repo(tmp_path)
    (repo / "go.md").write_text("x\n", encoding="utf-8")
    subprocess.run(["git", "add", "go.md"], cwd=repo, check=True)
    path = write(tmp_path, {"version": 1, "artifacts": {"track": "local", "glossary": "[g]o.md"}})
    glossary = json.loads(run_script("config.py", "--file", path, "artifacts", "--cwd", repo).stdout)["paths"]["glossary"]
    assert (glossary["tracked"], glossary["pattern"]) == (False, "/\\[g]o.md")


def test_artifacts_folder_taken_back_before_it_exists_is_not_ignored(run_script, tmp_path):
    repo = git_repo(tmp_path)
    (repo / ".gitignore").write_text("docs/*\n!docs/specs/\n", encoding="utf-8")
    path = write(tmp_path, {"version": 1, "artifacts": {"track": "local", "specs": "docs/specs"}})
    specs = json.loads(run_script("config.py", "--file", path, "artifacts", "--cwd", repo).stdout)["paths"]["specs"]
    assert (specs["ignored"], specs["taken_back"], specs["pattern"]) == (False, "a `!` after .gitignore:docs/*", None)


@pytest.mark.parametrize(("gitignore", "exclude", "ignored", "taken_back", "pattern"), [
    ("", "docs/*\n!docs/specs/\n", False, None, "/docs/specs/"),  # a later exclude line wins over that `!`
    (".*\ndocs/*\n!docs/specs/\n", "", False, "a `!` after .gitignore:docs/*", None),
])
def test_artifacts_folder_take_back_only_counts_from_a_gitignore(run_script, tmp_path, gitignore, exclude, ignored,
                                                                 taken_back, pattern):
    repo = git_repo(tmp_path)
    (repo / ".gitignore").write_text(gitignore, encoding="utf-8")
    (repo / ".git" / "info" / "exclude").write_text(exclude, encoding="utf-8")
    path = write(tmp_path, {"version": 1, "artifacts": {"track": "local", "specs": "docs/specs"}})
    specs = json.loads(run_script("config.py", "--file", path, "artifacts", "--cwd", repo).stdout)["paths"]["specs"]
    assert (specs["ignored"], specs["taken_back"], specs["pattern"]) == (ignored, taken_back, pattern)


REMOTE_ENV = {"CLAUDE_CODE_ENTRYPOINT": "sdk-cli", "CLAUDE_CODE_BRIDGE_OWNER_ACCOUNT_UUID": "x"}


def local_env(monkeypatch):
    for key in [k for k in os.environ if k.startswith("CLAUDE_CODE_") or k == "JSMD_REMOTE"]:
        monkeypatch.delenv(key)


@pytest.mark.parametrize("env, remote", [
    (REMOTE_ENV, True),
    ({"JSMD_REMOTE": "1"}, True),
    ({"CLAUDE_CODE_ENTRYPOINT": "cli"}, False),
    ({"CLAUDE_CODE_ENTRYPOINT": "sdk-cli"}, False),          # headless run with no bridge
    ({"CLAUDE_CODE_BRIDGE_OWNER_ACCOUNT_UUID": "x"}, False),
    ({}, False),
])
def test_remote_session_is_read_from_the_environment(env, remote):
    assert config.remote_session(env) is remote


def test_remote_mod_rules_reach_only_a_remote_session(run_script, tmp_path, monkeypatch):
    path = write(tmp_path, {"version": 1, "mods": {"remote": {}}})
    local_env(monkeypatch)
    assert run_script("config.py", "--file", path, "session").stdout.count("Pending:") == 0
    assert run_script("config.py", "--file", path, "modes", "--cwd", tmp_path).stdout == ""
    assert run_script("config.py", "--file", path, "check").returncode == 0
    for key, value in REMOTE_ENV.items():
        monkeypatch.setenv(key, value)
    hook = json.loads(run_script("config.py", "--file", path, "session", "--json").stdout)["hookSpecificOutput"]
    assert hook["hookEventName"] == "SessionStart" and "Pending:" in hook["additionalContext"]
    assert "Pending:" in run_script("config.py", "--file", path, "modes", "--cwd", tmp_path).stdout


def test_remote_mod_stays_off_until_named_and_keeps_only_in(run_script, tmp_path, monkeypatch):
    monkeypatch.setenv("JSMD_REMOTE", "1")
    off = write(tmp_path, {"version": 1, "reply": {"language": "pt-BR"}})
    assert "Pending:" not in run_script("config.py", "--file", off, "session").stdout
    scoped = write(tmp_path, {"version": 1, "mods": {"remote": {"only_in": [str(tmp_path / "work")]}}})
    (tmp_path / "work").mkdir()
    monkeypatch.chdir(tmp_path)
    assert run_script("config.py", "--file", scoped, "session").stdout.count("Pending:") == 0
    monkeypatch.chdir(tmp_path / "work")
    assert "Pending:" in run_script("config.py", "--file", scoped, "session").stdout


def test_set_refuses_an_unknown_mod_and_writes_nothing(run_script, tmp_path):
    path = write(tmp_path, {"version": 1})
    before = path.read_bytes()
    result = run_script("config.py", "--file", path, "set", "mods", '{"nosuch": {}}')
    assert result.returncode == 1 and "mods/nosuch: no such mod" in result.stderr
    assert path.read_bytes() == before


def test_set_refuses_a_broken_extension_and_writes_nothing(run_script, tmp_path):
    path = write(tmp_path, {"version": 1})
    before = path.read_bytes()
    missing = tmp_path / "missing"
    result = run_script("config.py", "--file", path, "set", "extensions", json.dumps([{"dir": str(missing)}]))
    assert result.returncode == 1 and f"{missing}: extension directory not found" in result.stderr
    assert path.read_bytes() == before


def test_unset_removes_a_broken_extension(run_script, tmp_path):
    path = write(tmp_path, {"version": 1, "extensions": [{"dir": str(tmp_path / "missing")}]})
    result = run_script("config.py", "--file", path, "unset", "extensions")
    assert result.returncode == 0, result.stderr
    assert "extensions" not in json.loads(path.read_text(encoding="utf-8"))


def test_an_entry_already_broken_blocks_neither_its_unset_nor_another_mods_edit(run_script, tmp_path):
    path = write(tmp_path, {"version": 1, "mods": {"ghost": {}}, "extensions": [{"dir": str(tmp_path / "missing")}]})
    assert run_script("config.py", "--file", path, "set", "mods.taskdocs", "{}").returncode == 0
    assert run_script("config.py", "--file", path, "unset", "mods.ghost").returncode == 0
    assert run_script("config.py", "--file", path, "unset", "extensions").returncode == 0
    assert json.loads(path.read_text(encoding="utf-8")) == {"version": 1, "mods": {"taskdocs": {}}}


def test_an_edit_that_breaks_a_second_entry_is_refused_beside_one_already_broken(run_script, tmp_path):
    path = write(tmp_path, {"version": 1, "extensions": [{"dir": str(tmp_path / "missing")}]})
    result = run_script("config.py", "--file", path, "set", "mods.nosuch", "{}")
    assert result.returncode == 1 and "mods/nosuch: no such mod" in result.stderr
    assert "extension directory not found" not in result.stderr


def test_a_write_outside_mods_and_extensions_ignores_a_broken_extension(run_script, tmp_path):
    path = write(tmp_path, {"version": 1, "extensions": [{"dir": str(tmp_path / "missing")}]})
    assert run_script("config.py", "--file", path, "set", "git.base", '"main"').returncode == 0


def test_an_extension_rules_file_that_is_not_utf8_is_skipped_alone(run_script, tmp_path):
    broken = extension(tmp_path / "broken", modes=("deploy",), rules="x\n")
    (broken / "rules.md").write_bytes(b"\xff\xfe rules\n")
    healthy = extension(tmp_path / "healthy", modes=("canary",))
    path = write(tmp_path, {"version": 1, "conduct": {"asks": "thread"},
                            "extensions": [{"dir": str(broken)}, {"dir": str(healthy)}]})
    modes = run_script("config.py", "--file", path, "modes", "--cwd", tmp_path)
    assert modes.returncode == 0
    assert f"jsmd extension skipped: {broken / 'rules.md'}: cannot be read as UTF-8" in modes.stdout
    assert "| `canary` |" in modes.stdout and "subject's thread" in modes.stdout
    assert "could not be read" not in modes.stdout
    check = run_script("config.py", "--file", path, "check")
    assert check.returncode == 1 and f"{broken / 'rules.md'}: cannot be read as UTF-8" in check.stderr


def test_set_refuses_an_invalid_id_pattern(run_script, tmp_path):
    path = write(tmp_path, {"version": 1})
    before = path.read_bytes()
    result = run_script("config.py", "--file", path, "set", "metrics.id_pattern", '"["')
    assert result.returncode == 1 and "/metrics/id_pattern: not a valid regex" in result.stderr
    assert path.read_bytes() == before


def test_a_language_tag_with_an_extension_subtag_passes(run_script, tmp_path):
    path = write(tmp_path, {"version": 1, "reply": {"language": "de-DE-u-co-phonebk"}})
    result = run_script("config.py", "--file", path, "check")
    assert result.returncode == 0, result.stderr


def test_a_format_other_than_regex_is_refused():
    schema = {"type": "string", "format": "date"}
    assert config.validate("2026-01-01", schema, schema) == ["/: unsupported format date"]


def test_mode_verbs_reads_lowercase_sections_tables_and_invocations():
    text = "\n".join([
        "# m", "", "## add <text or id>", "", "## Setup", "", "## 1. Pick the level", "", "## <item>", "",
        "## Show (no verb)", "", "## Verbs", "", "| Verb | Does |", "|---|---|", "| (none) | Show |",
        "| `done <id>` | Close |", "| `wait <id> <who>` | Wait |", "", "## Stop when", "",
        "Run `/jsmd m panel` or `m retro here`; `/jsmd m 4` and `/jsmd m <x>` and `/jsmd other nope` name none.",
    ])
    assert config.mode_verbs(text, "m") == {"add", "done", "wait", "panel", "retro"}


def test_mode_verbs_keeps_a_capitalised_heading_out_unless_it_is_invoked():
    assert config.mode_verbs("## Post\n\n## Stop when\n", "review") == set()
    assert config.mode_verbs("## Post\n\nRun /jsmd review post.\n", "review") == {"post"}


def test_command_groups_are_the_bold_labels_of_the_first_cell_in_order(tmp_path):
    path = tmp_path / "commands.md"
    path.write_text("Legend.\n\n| When | Command | What | Starts |\n|---|---|---|---|\n"
                    "| **Decide** | `/jsmd a` | x | asks |\n| | `/jsmd b` | y | you |\n"
                    "| **The day and the queues** | `/jsmd c` | z | itself |\n", encoding="utf-8")
    assert config.command_groups(path) == ["Decide", "The day and the queues"]


def table_of(stdout):
    """[(group, command, what, starts)] of the printed command table, the group carried down, label unbolded."""
    rows, group = [], None
    for line in stdout.splitlines():
        cells = [cell.strip() for cell in line.strip("|").split("|")] if line.startswith("|") else []
        if len(cells) == 4 and cells[1].startswith("`/jsmd"):
            group = cells[0].strip("*") or group
            rows.append((group, cells[1], cells[2], cells[3]))
    return rows


def mode_of(row):
    match = re.match(r"`/jsmd ([a-z-]+)\b", row[1])
    return match.group(1) if match else None


def commands(run_script, tmp_path, data=None, *extra):
    path = write(tmp_path, {"version": 1, **(data or {})})
    return run_script("config.py", "--file", path, "commands", "--cwd", tmp_path, *extra)


def starts_of(rows, mode):
    return next(row[3] for row in rows if row[1].startswith(f"`/jsmd {mode}`") or row[1].startswith(f"`/jsmd {mode} "))


def test_commands_prints_the_default_table_with_no_mod_extension_or_label_for_them(run_script, tmp_path):
    result = commands(run_script, tmp_path)
    rows = table_of(result.stdout)
    assert result.returncode == 0 and result.stdout.startswith("`Starts`:")
    modes = " ".join(row[1] for row in rows)
    assert "/jsmd orchestrate" not in modes and "/jsmd team" not in modes and "/jsmd taskdocs" not in modes
    assert "**Run without me**" in result.stdout and "Your modes" not in result.stdout
    assert starts_of(rows, "grill") == "asks" and starts_of(rows, "review") == "itself"
    assert rows[-1][1] == "`/jsmd` · `/jsmd help`"


def test_gamedev_commands_stay_off_by_default_and_start_only_when_named(run_script, tmp_path):
    off = table_of(commands(run_script, tmp_path).stdout)
    on = table_of(commands(run_script, tmp_path, {"mods": {"gamedev": {}}}).stdout)
    for name in ("playtest", "perf"):
        assert name not in {mode_of(row) for row in off}
        assert starts_of(on, name) == "you"


def test_commands_shows_the_roles_rows_inside_run_without_me_and_not_taskdocs(run_script, tmp_path):
    rows = table_of(commands(run_script, tmp_path, {"mods": {"roles": {}}}).stdout)
    modes = [mode_of(row) for row in rows]
    group = {mode_of(row): row[0] for row in rows}
    assert group["orchestrate"] == "Run without me"
    assert "team" not in modes and "taskdocs" not in modes


def test_commands_reads_an_extensions_verbs_from_its_file_and_lists_it_under_your_modes(run_script, tmp_path):
    ext = extension(tmp_path / "ext")
    (ext / "modes" / "deploy.md").write_text(
        "# deploy\n\nRun `/jsmd deploy to staging`, or `deploy the app`.\n\n## plan\n\n## Setup\n\n## undo <id>\n",
        encoding="utf-8")
    other = extension(tmp_path / "other", modes=("canary",))
    (other / "modes" / "canary.md").write_text(
        "# canary\n\n## Verbs\n\n| Verb | Does |\n|---|---|\n| `ramp <n>` | Ramp |\n| `abort` | Stop |\n",
        encoding="utf-8")
    result = commands(run_script, tmp_path, {"extensions": [{"dir": str(ext)}, {"dir": str(other)}]})
    rows = table_of(result.stdout)
    assert ("Your modes", "`/jsmd deploy` · `plan` · `undo`", "Shipping the deploy", "you") in rows
    assert ("Your modes", "`/jsmd canary` · `abort` · `ramp`", "Shipping the canary", "you") in rows
    assert rows[-2][0] == rows[-1][0] == "Your modes"


def test_commands_places_a_grouped_extension_in_its_group_and_keeps_the_help_row_last(run_script, tmp_path):
    ext = extension(tmp_path / "ext", modes=("deploy", "canary", "setup"), table=(
        "| Mode | Use when | Not when | Group |\n|---|---|---|---|\n"
        "| `deploy` | Shipping | x | deliver |\n| `canary` | Canary | x | |\n| `setup` | Setting up | x | Set up |\n"))
    path = write(tmp_path, {"version": 1, "extensions": [{"dir": str(ext)}]})
    result = run_script("config.py", "--file", path, "commands", "--cwd", tmp_path)
    rows = table_of(result.stdout)
    modes = [mode_of(row) for row in rows]
    assert rows[modes.index("deploy")][0] == "Deliver" and modes[modes.index("deploy") - 1] == "drift"
    assert rows[modes.index("canary")][0] == "Your modes"
    assert rows[modes.index("setup")][0] == "Set up" and rows[-2][1] == "`/jsmd` · `/jsmd help`"
    assert modes.index("setup") == len(rows) - 3 and modes[-1] == "canary"
    listed = run_script("config.py", "--file", path, "modes", "--cwd", tmp_path).stdout
    assert all(f"| `{name}` |" in listed for name in ("deploy", "canary", "setup"))


def test_commands_and_modes_list_the_same_mod_and_extension_modes(run_script, tmp_path):
    ext = extension(tmp_path / "ext", modes=("deploy",))
    data = {"mods": {"roles": {}, "taskdocs": {}}, "extensions": [{"dir": str(ext)}]}
    path = write(tmp_path, {"version": 1, **data})
    listed = run_script("config.py", "--file", path, "modes", "--cwd", tmp_path).stdout
    in_modes = set(re.findall(r"^\| `([a-z-]+)` \|", listed, re.M))
    shown = {mode_of(row) for row in table_of(commands(run_script, tmp_path, data).stdout)}
    assert in_modes == {"orchestrate", "taskdocs", "deploy"} and in_modes <= shown


def test_commands_applies_conduct_start_and_offer_to_the_starts_column(run_script, tmp_path):
    started = table_of(commands(run_script, tmp_path, {"conduct": {"start": ["grill"]}}).stdout)
    assert starts_of(started, "grill") == "itself" and starts_of(started, "brainstorm") == "asks"
    suggest = commands(run_script, tmp_path, {"conduct": {"offer": "suggest"}})
    rows = table_of(suggest.stdout)
    assert all(row[3] != "asks" for row in rows)
    assert starts_of(rows, "review") == "itself" and starts_of(rows, "grill") == "you"
    assert "Starts includes your conduct settings" in suggest.stdout and "shows the defaults" not in suggest.stdout
    both = table_of(commands(run_script, tmp_path, {"conduct": {"offer": "suggest", "start": ["grill"]}}).stdout)
    assert starts_of(both, "grill") == "itself" and starts_of(both, "spec") == "you"
    plain = commands(run_script, tmp_path)
    assert "Starts includes your conduct settings" not in plain.stdout and "shows the defaults" in plain.stdout


def test_commands_with_invalid_settings_prints_the_default_table_and_the_invalid_line(run_script, tmp_path):
    path = write(tmp_path, {"version": 1, "conduct": {"offer": "nope"}, "mods": {"roles": {}}})
    result = run_script("config.py", "--file", path, "commands", "--cwd", tmp_path)
    rows = table_of(result.stdout)
    assert result.returncode == 0 and "are invalid" in result.stdout
    assert starts_of(rows, "grill") == "asks" and not any("orchestrate" in row[1] for row in rows)


def test_commands_skips_a_broken_extension_and_still_prints_the_table(run_script, tmp_path):
    ext = extension(tmp_path / "ext", modes=("review",))
    result = commands(run_script, tmp_path, {"extensions": [{"dir": str(ext)}]})
    assert result.returncode == 0 and result.stdout.startswith("jsmd extension skipped:")
    assert "`/jsmd brainstorm`" in result.stdout and "Your modes" not in result.stdout


def test_commands_with_no_settings_file_prints_the_default_table(run_script, tmp_path):
    result = run_script("config.py", "--file", tmp_path / "missing.json", "commands", "--cwd", tmp_path)
    assert result.returncode == 0 and "`/jsmd brainstorm`" in result.stdout


def test_config_help_names_commands(run_script):
    result = run_script("config.py", "--help")
    assert "commands [--cwd DIR]" in result.stdout


def test_commands_prints_the_template_table_unchanged_when_nothing_applies(run_script, tmp_path):
    template = (config.SKILL_DIR / "templates" / "commands.md").read_text(encoding="utf-8")
    block = [line for line in template.splitlines() if line.startswith("|") and "(mod `" not in line]
    printed = [line for line in commands(run_script, tmp_path).stdout.splitlines() if line.startswith("|")]
    assert [line.split("|", 2)[2] for line in printed] == [line.split("|", 2)[2] for line in block]
    assert "| **Run without me** | `/jsmd go-on start`" in "\n".join(printed)  # the label moved to the next kept row


def repo_with_a_commit(path):
    path.mkdir(parents=True)
    for args in (["init", "-q", "-b", "main"], ["-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q",
                                                "--allow-empty", "-m", "first"]):
        subprocess.run(["git", "-C", str(path), *args], check=True)
    return path


def test_modes_names_the_deployed_ref_of_the_repo_it_runs_in(run_script, tmp_path):
    """G006: rule 3 hangs on whether the repo is under `deployed`, and nothing an agent runs said so."""
    shop, other = repo_with_a_commit(tmp_path / "shop"), repo_with_a_commit(tmp_path / "other")
    (shop / "app").mkdir()
    subprocess.run(["git", "-C", str(shop), "worktree", "add", "-q", str(tmp_path / "wt")], check=True)
    nested = repo_with_a_commit(shop / "vendor" / "lib")
    path = write(tmp_path, {"version": 1, "deployed": {"repos": [
        {"path": str(tmp_path / "gone"), "ref": "origin/main"}, {"path": str(shop), "ref": "origin/release"},
        {"path": str(shop), "ref": "v2", "name": "shop-eu"}]}})
    for cwd in (shop, shop / "app", tmp_path / "wt"):
        out = run_script("config.py", "--file", path, "modes", "--cwd", cwd)
        assert out.returncode == 0 and "Deployed: `shop` at `origin/release`, `shop-eu` at `v2`." in out.stdout, cwd
        assert "deployed.py" in out.stdout and "gone" not in out.stdout
    for cwd in (other, nested, tmp_path):
        assert run_script("config.py", "--file", path, "modes", "--cwd", cwd).stdout == "", cwd


def test_the_deployed_line_names_a_repo_as_deployed_py_finds_it(run_script, tmp_path):
    """Codex review: two clones called `api` got one name, and deployed.py read the first for both."""
    first, second = repo_with_a_commit(tmp_path / "a" / "api"), repo_with_a_commit(tmp_path / "b" / "api")
    path = write(tmp_path, {"version": 1, "deployed": {"repos": [
        {"path": str(first), "ref": "main"}, {"path": str(second), "ref": "HEAD"}, {"path": str(first), "ref": "v2"}]}})
    said = {cwd: run_script("config.py", "--file", path, "modes", "--cwd", cwd).stdout for cwd in (first, second)}
    assert "Deployed: `api` at `main`." in said[first]  # its second entry has no name deployed.py could tell apart
    assert f"Deployed: `{second}` at `HEAD`." in said[second]
    found = run_script("deployed.py", "--config", path, "ref", second)
    assert found.returncode == 0 and json.loads(found.stdout)["ref"] == "HEAD"


def test_a_deployed_repo_that_cannot_be_read_costs_no_other_line(run_script, tmp_path):
    """Codex review: `~nobody/repo` raised, and the conduct settings went with it."""
    shop = repo_with_a_commit(tmp_path / "shop")
    path = write(tmp_path, {"version": 1, "conduct": {"asks": "thread"}, "deployed": {"repos": [
        {"path": "~no-such-user-here/repo", "ref": "origin/main"}, {"path": str(shop), "ref": "origin/main"}]}})
    out = run_script("config.py", "--file", path, "modes", "--cwd", shop).stdout
    assert "Deployed: `shop` at `origin/main`." in out and "conduct settings" in out
    write(tmp_path, {"version": 1, "deployed": {"repos": [
        {"path": "~no-such-user-here/repo", "ref": "origin/main"}, {"path": str(shop), "ref": "HEAD"}]}})
    found = run_script("deployed.py", "--config", path, "ref", "shop")  # review of #125: a traceback for that name
    assert found.returncode == 0 and json.loads(found.stdout)["ref"] == "HEAD", found.stderr


def test_the_second_repo_of_one_folder_name_is_named_by_a_path_the_investigator_may_pass(tmp_path, monkeypatch):
    """Review of #125: `~/b/api` was named as written, and the investigator's lock refuses an argument with `~`."""
    monkeypatch.setenv("HOME", str(tmp_path))
    for folder in ("a/api", "b/api"):
        repo_with_a_commit(tmp_path / folder)
    data = {"deployed": {"repos": [{"path": "~/a/api", "ref": "main"}, {"path": "~/b/api", "ref": "main"}]}}
    assert f"`{tmp_path}/b/api` at `main`" in config.deployed_text(data, tmp_path / "b/api")


def test_a_plain_clone_under_deployed_costs_no_git_call(tmp_path, monkeypatch):
    """Codex review: one git call, of up to ten seconds, per listed repo at every mode start."""
    clones = [repo_with_a_commit(tmp_path / name) for name in ("one", "two", "three")]
    calls, real = [], subprocess.run
    monkeypatch.setattr(config.subprocess, "run", lambda *a, **k: calls.append(k["timeout"]) or real(*a, **k))
    data = {"deployed": {"repos": [{"path": str(clone), "ref": "main"} for clone in clones]}}
    assert "`three` at `main`" in config.deployed_text(data, clones[2]) and calls == []
    (clones[2] / "app").mkdir()
    assert "`three` at `main`" in config.deployed_text(data, clones[2] / "app")
    assert len(calls) == 1 and calls[0] <= 2  # the folder it runs in; never one per listed repo


def test_modes_keeps_the_other_lines_beside_the_deployed_one(run_script, tmp_path):
    shop = repo_with_a_commit(tmp_path / "shop")
    path = write(tmp_path, {"version": 1, "conduct": {"asks": "thread"},
                            "deployed": {"repos": [{"path": str(shop), "ref": "origin/main"}]}})
    out = run_script("config.py", "--file", path, "modes", "--cwd", shop).stdout
    assert "Deployed: `shop` at `origin/main`." in out and "conduct settings" in out


def test_backlog_prints_a_pattern_that_matches_only_its_file(run_script, tmp_path):
    """Codex on batch 6: a hand-written line for `notes[1]` hid notes1/ and left the file visible."""
    repo = tmp_path / "repo"
    (repo / "notes[1]").mkdir(parents=True)
    subprocess.run(["git", "init", "-q", repo], check=True)
    path = write(tmp_path, {"version": 1, "backlog": {"dir": "notes[1]", "track": "local"}})
    out = json.loads(run_script("config.py", "--file", path, "backlog", "--cwd", repo).stdout)
    assert out["files"]["todo"]["pattern"] == r"/notes\[1]/TODO.md"
    with open(out["exclude"], "a", encoding="utf-8") as handle:
        handle.write("".join(f"{entry['pattern']}\n" for entry in out["files"].values()))
    out = json.loads(run_script("config.py", "--file", path, "backlog", "--cwd", repo).stdout)
    assert all(entry["ignored"] for entry in out["files"].values())


def test_backlog_in_a_folder_linked_outside_the_repo_has_no_pattern(run_script, tmp_path):
    repo = tmp_path / "repo"
    subprocess.run(["git", "init", "-q", repo], check=True)
    (tmp_path / "notes").mkdir()
    (repo / ".jsmd").symlink_to(tmp_path / "notes")
    result = run_script("config.py", "--file", tmp_path / "none.json", "backlog", "--cwd", repo)
    assert result.returncode == 0, result.stderr
    todo = json.loads(result.stdout)["files"]["todo"]
    assert (todo["pattern"], todo["ignored"], todo["taken_back"]) == (None, None, None)


def test_backlog_names_the_gitignore_line_that_keeps_a_file_in_git(run_script, tmp_path):
    """A `!` in the tree wins over .git/info/exclude: the pattern would be added on every run and hide nothing."""
    repo = tmp_path / "repo"
    subprocess.run(["git", "init", "-q", repo], check=True)
    (repo / ".gitignore").write_text("!TODO.md\n", encoding="utf-8")
    files = json.loads(run_script("config.py", "--file", tmp_path / "none.json", "backlog", "--cwd", repo).stdout)["files"]
    assert (files["todo"]["pattern"], files["todo"]["taken_back"]) == (None, ".gitignore:!TODO.md")
    assert (files["ideas"]["pattern"], files["ideas"]["taken_back"]) == ("/.jsmd/IDEAS.md", None)


def test_an_extension_dir_of_a_user_that_does_not_exist_is_that_extensions_error(run_script, tmp_path):
    """Left out of #159: `check` stopped with a traceback, and `modes` dropped every extension."""
    ext = extension(tmp_path / "ext")
    path = write(tmp_path, {"version": 1, "extensions": [{"dir": "~nosuchuser_zz/ext"}, {"dir": str(ext)}]})
    check = run_script("config.py", "--file", path, "check")
    assert (check.returncode, check.stdout) == (1, "")
    assert check.stderr == "extensions[].dir: no home folder for ~nosuchuser_zz/ext\n"
    modes = run_script("config.py", "--file", path, "modes", "--cwd", tmp_path)
    assert modes.returncode == 0 and "~nosuchuser_zz/ext" in modes.stdout and "`deploy`" in modes.stdout


def test_an_only_in_of_a_user_that_does_not_exist_matches_no_folder(run_script, tmp_path):
    """Left out of #159: `modes` and `commands` could not read any extension."""
    ext = extension(tmp_path / "ext")
    path = write(tmp_path, {"version": 1, "extensions": [
        {"dir": str(ext), "only_in": ["~nosuchuser_zz/x", str(tmp_path / "work")]}]})
    (tmp_path / "work").mkdir()
    inside = run_script("config.py", "--file", path, "modes", "--cwd", tmp_path / "work")
    outside = run_script("config.py", "--file", path, "modes", "--cwd", tmp_path)
    assert inside.returncode == 0 and "`deploy`" in inside.stdout
    assert (outside.returncode, outside.stdout) == (0, "")


def test_a_worktree_dir_of_a_user_that_does_not_exist_is_refused_by_its_key(run_script, tmp_path):
    """Left out of #159: `branch` stopped with a traceback."""
    path = write(tmp_path, {"version": 1, "git": {"worktree": {"use": "always", "dir": "~nosuchuser_zz/{branch}"}}})
    result = run_script("config.py", "--file", path, "branch", "--cwd", tmp_path, "--name", "feat/x")
    assert (result.returncode, result.stdout) == (1, "")
    assert result.stderr == "refused: git.worktree.dir: no home folder for ~nosuchuser_zz/feat-x\n"


def test_a_current_folder_deleted_since_the_shell_entered_it(script_command, tmp_path):
    """Left out of #159: every command stopped with a traceback, even one that needs no folder."""
    path = write(tmp_path, {"version": 1, "git": {"base": "main"}})
    gone = tmp_path / "gone"

    def run(*args):
        gone.mkdir()
        command = " ".join(shlex.quote(str(part)) for part in script_command("config.py", *args))
        return subprocess.run(["sh", "-c", f'cd {shlex.quote(str(gone))} && rmdir "$PWD" && exec {command}'],
                              capture_output=True, encoding="utf-8", timeout=10,
                              env={**os.environ, "JSMD_CONFIG": str(path)})
    found = run("path")
    assert (found.returncode, found.stdout) == (0, f"{path}\n")
    assert run("get", "git.base").stdout == '"main"\n'
    assert run("set", "git.base", '"develop"').returncode == 0
    said = "the current folder no longer exists; run from another one, or pass --cwd"
    refused = run("git")
    assert (refused.returncode, refused.stdout, refused.stderr) == (3, "", f"refused: {said}\n")
    assert json.loads(run("git", "--cwd", tmp_path).stdout) == {"base": "develop"}
    modes = run("modes")
    assert modes.returncode == 0 and said in modes.stdout and "Traceback" not in modes.stderr
    session = run("session")
    assert session.returncode == 0 and said in session.stdout and "Traceback" not in session.stderr


def test_set_keeps_half_of_a_surrogate_pair_the_file_already_holds(run_script, tmp_path):
    """Left out of #159: `set` stopped with UnicodeEncodeError and left a temporary file beside the settings."""
    path = tmp_path / "config.json"
    path.write_text('{"version": 1, "reply": {"notes": ["a \\ud83d b"]}}', encoding="utf-8")
    result = run_script("config.py", "--file", path, "set", "git.base", '"main"')
    assert (result.returncode, result.stderr) == (0, "")
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["reply"]["notes"] == ["a \ud83d b"] and data["git"] == {"base": "main"}
    assert sorted(p.name for p in tmp_path.iterdir()) == ["config.json", "config.json.bak"]


def test_set_refuses_a_link_whose_target_cannot_be_opened(run_script, tmp_path):
    """Review of #145: `gone/../settings` is missing to the system, but resolve() took it for `settings` and wrote it."""
    settings = write(tmp_path, {"version": 1, "git": {"base": "main"}})
    link = tmp_path / "link.json"
    link.symlink_to(f"gone/../{settings.name}")
    before = settings.read_text(encoding="utf-8")
    result = run_script("config.py", "--file", link, "set", "git.base", '"dev"')
    assert (result.returncode, result.stdout) == (1, "")
    assert result.stderr == f"{link}: a link to gone/../{settings.name}, which cannot be opened; nothing written\n"
    assert settings.read_text(encoding="utf-8") == before and not (tmp_path / "config.json.bak").exists()


def test_a_write_through_a_link_takes_the_lock_of_the_file_it_links_to(tmp_path, monkeypatch):
    """Review of #145: a writer through the link and one through the file took two locks, and one lost its change."""
    real = write(tmp_path, {"version": 1})
    link = tmp_path / "link.json"
    link.symlink_to(real)
    locked, take = [], config.write_lock
    monkeypatch.setattr(config, "write_lock", lambda path, *args: (locked.append(path), take(path, *args))[1])
    assert config.command_write(link, "git.base", '"dev"') == 0
    assert locked == [real.resolve()]


def test_branch_and_git_in_a_deleted_folder_with_a_cwd_given(script_command, tmp_path):
    """Review: `branch --name` ran git check-ref-format in the deleted folder, and an only_in of `.` stopped `git`."""
    path = write(tmp_path, {"version": 1, "git": {"base": "main", "overrides": [{"only_in": ["."], "base": "dev"}]}})
    gone, work = tmp_path / "gone", tmp_path / "work"
    work.mkdir()

    def run(*args):
        gone.mkdir()
        command = " ".join(shlex.quote(str(part)) for part in script_command("config.py", *args))
        return subprocess.run(["sh", "-c", f'cd {shlex.quote(str(gone))} && rmdir "$PWD" && exec {command}'],
                              capture_output=True, encoding="utf-8", timeout=10,
                              env={**os.environ, "JSMD_CONFIG": str(path)})
    branch = run("branch", "--name", "feat/x", "--cwd", work)
    assert (branch.returncode, branch.stderr) == (0, "") and json.loads(branch.stdout)["branch"] == "feat/x"
    habits = run("git", "--cwd", work)
    assert (habits.returncode, habits.stderr) == (0, "") and json.loads(habits.stdout) == {"base": "main"}


def test_set_refuses_when_the_link_moved_while_it_waited_for_the_lock(tmp_path, monkeypatch):
    """Second review of #145: the link was pointed at another file during the wait, and `set` read that one and
    wrote the first."""
    first, second = (tmp_path / "first.json"), (tmp_path / "second.json")
    first.write_text('{"version": 1, "git": {"base": "one"}}', encoding="utf-8")
    second.write_text('{"version": 1, "git": {"base": "two"}}', encoding="utf-8")
    link = tmp_path / "link.json"
    link.symlink_to(first)
    take = config.write_lock

    @contextlib.contextmanager
    def moved(path, *args):
        with take(path, *args):
            link.unlink()
            link.symlink_to(second)
            yield
    monkeypatch.setattr(config, "write_lock", moved)
    assert config.command_write(link, "reply.focus", "true") == 1
    assert json.loads(first.read_text(encoding="utf-8")) == {"version": 1, "git": {"base": "one"}}
    assert json.loads(second.read_text(encoding="utf-8")) == {"version": 1, "git": {"base": "two"}}


@pytest.mark.parametrize("where", ["missing", "a-file"])
@pytest.mark.parametrize("name", ["HEAD", "foo.lock/a"])
def test_branch_refuses_a_name_git_refuses_whatever_the_cwd(run_script, tmp_path, where, name):
    """Second review: a --cwd git could not enter was taken for git being absent, so any name passed. Passes on main,
    which runs git in the current folder: it guards an intermediate version of this branch."""
    path = write(tmp_path, {"version": 1, "git": {"base": "main"}})
    (tmp_path / "a-file").write_text("x\n")
    result = run_script("config.py", "--file", path, "branch", "--cwd", tmp_path / where, "--name", name)
    assert (result.returncode, result.stdout) == (1, "") and "is not a valid branch name" in result.stderr


def test_set_makes_the_missing_folder_of_a_relative_path_as_main_does(script_command, tmp_path):
    """Third review of #145: `../settings/config.json`, with `settings` missing, was refused; main makes the folder."""
    work = tmp_path / "work"
    work.mkdir()
    result = subprocess.run(script_command("config.py", "--file", "../settings/config.json", "set", "reply.focus",
                                           "true"), cwd=work, capture_output=True, encoding="utf-8", timeout=10)
    assert result.returncode == 0, result.stderr
    assert json.loads((tmp_path / "settings" / "config.json").read_text(encoding="utf-8"))["reply"] == {"focus": True}


def test_set_through_a_folder_link_that_cannot_be_followed_fails_as_on_main(run_script, tmp_path):
    """Third review of #145: through `cfg -> gone/../real`, set wrote real/config.json, which `get` by the same path
    could not read; main stops, as the folder cannot be made."""
    (tmp_path / "real").mkdir()
    (tmp_path / "cfg").symlink_to("gone/../real")
    given = tmp_path / "cfg" / "config.json"
    result = run_script("config.py", "--file", given, "set", "reply.focus", "true")
    assert result.returncode == 1 and "File exists" in result.stderr
    assert list((tmp_path / "real").iterdir()) == []


def test_the_backup_of_a_write_through_a_link_sits_beside_the_link(run_script, tmp_path):
    """Third review of #145: the `.bak` went beside the linked file, and through a `back.bak` link it overwrote
    another file; main puts it beside the path as written."""
    back, history = write(tmp_path, {"version": 1}), tmp_path / "history"
    history.write_text("keep\n")
    (tmp_path / "config.json.bak").symlink_to(history)
    (tmp_path / "sub").mkdir()
    link = tmp_path / "sub" / "s5.json"
    link.symlink_to(f"../{back.name}")
    result = run_script("config.py", "--file", link, "set", "reply.focus", "true")
    assert result.returncode == 0, result.stderr
    assert history.read_text() == "keep\n" and json.loads((tmp_path / "sub" / "s5.json.bak").read_text()) == {
        "version": 1}
    assert link.is_symlink() and json.loads(back.read_text())["reply"] == {"focus": True}


@pytest.mark.skipif(not hasattr(os, "geteuid") or os.geteuid() == 0, reason="needs a folder its user cannot enter")
def test_branch_refuses_head_with_a_cwd_it_cannot_enter(run_script, tmp_path):
    """Third review: a --cwd git could not enter was taken for git being absent, so HEAD passed; main refuses it.
    Passes on main: it guards an intermediate version of this branch."""
    path = write(tmp_path, {"version": 1, "git": {"base": "main"}})
    work = tmp_path / "work"
    work.mkdir()
    work.chmod(0)
    try:
        result = run_script("config.py", "--file", path, "branch", "--cwd", work, "--name", "HEAD")
    finally:
        work.chmod(0o755)
    assert result.returncode == 1 and "is not a valid branch name" in result.stderr
