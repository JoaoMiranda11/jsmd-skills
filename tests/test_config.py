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


def test_example_matches_the_schema():
    data, errors = config.load(EXAMPLE)
    assert data and errors == []
    assert set(config.load_schema()["properties"]) <= set(data), "the example shows every section"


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
])
def test_broken_extension_fails_check_and_is_skipped_by_modes(run_script, tmp_path, build, error):
    ext = build(tmp_path / "ext")
    path = write(tmp_path, {"version": 1, "extensions": [{"dir": str(ext)}]})
    check = run_script("config.py", "--file", path, "check")
    assert check.returncode == 1 and error in check.stderr
    modes = run_script("config.py", "--file", path, "modes", "--cwd", tmp_path)
    assert modes.returncode == 0
    assert modes.stdout.startswith("joao extension skipped:") and error in modes.stdout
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
