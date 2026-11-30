import json
from pathlib import Path

import pytest

from skills.joao.scripts import config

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


def test_example_is_valid(run_script):
    result = run_script("config.py", "--file", EXAMPLE, "check")
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize(("data", "error"), [
    ({"version": 1, "colour": "blue"}, "/: unknown key colour"),
    ({"version": 2}, "/version: must be 1"),
    ({"reply": {}}, "/: missing version"),
    ({"version": 1, "reply": {"language": "Portuguese"}}, "/reply/language: does not match"),
    ({"version": 1, "audiences": {"Client": {}}}, "/audiences/Client (name): does not match"),
    ({"version": 1, "audiences": {"x": {"like": "boss"}}}, "/audiences/x/like: must be one of"),
    ({"version": 1, "routine": {"dir": "d", "sources": [{"name": "t", "kind": "mcp"}]}},
     "/routine/sources/0: missing server"),
    ({"version": 1, "routine": {"dir": "d", "sources": [{"name": "t", "kind": "command"}]}},
     "/routine/sources/0: missing command"),
    ({"version": 1, "reply": {"focus": "yes"}}, "/reply/focus: expected boolean"),
    ({"version": 1, "routine": {"dir": "d", "sources": [], "todo": {"columns": ["owner"]}}},
     "/routine/todo/columns/0: must be one of"),
    ({"version": 1, "routine": {"dir": "d", "sources": [], "todo": {"local_prefix": "l-"}}},
     "/routine/todo/local_prefix: does not match"),
])
def test_invalid_settings_name_the_failing_path(run_script, tmp_path, data, error):
    result = run_script("config.py", "--file", write(tmp_path, data), "check")
    assert result.returncode == 1
    assert error in result.stderr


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


def test_session_is_silent_when_nothing_is_always_on(run_script, tmp_path):
    path = write(tmp_path, {"version": 1, "reply": {"focus": False}})
    result = run_script("config.py", "--file", path, "session")
    assert (result.returncode, result.stdout) == (0, "")
