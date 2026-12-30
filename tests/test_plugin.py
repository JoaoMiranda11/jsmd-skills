"""The Claude Code plugin: manifests that agree with each other and with the releases, and hooks that run."""

import json
import os
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def test_the_plugin_version_is_the_last_release():
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    released = re.search(r"^## (\d+\.\d+\.\d+)", changelog, re.MULTILINE).group(1)
    assert load(".claude-plugin/plugin.json")["version"] == released


def test_the_marketplace_lists_the_one_plugin_at_the_root():
    plugin, market = load(".claude-plugin/plugin.json"), load(".claude-plugin/marketplace.json")
    [entry] = market["plugins"]
    assert (entry["name"], entry["source"]) == (plugin["name"], "./")
    assert entry["description"] and market["metadata"]["description"] and "version" not in entry


@pytest.mark.skipif(os.name != "posix", reason="runs the hooks' POSIX commands")
@pytest.mark.parametrize("event", ["SessionStart", "UserPromptSubmit"])
def test_a_plugin_hook_runs_from_a_plugin_root_with_a_space(tmp_path, event):
    root = tmp_path / "a plugin"
    root.symlink_to(ROOT)
    [group] = load("hooks/hooks.json")["hooks"][event]
    [hook] = group["hooks"]
    settings = tmp_path / "config.json"
    env = {**os.environ, "CLAUDE_PLUGIN_ROOT": str(root), "JSMD_CONFIG": str(settings)}

    def run():
        return subprocess.run(hook["command"], shell=True, env=env, cwd=tmp_path, capture_output=True, text=True)

    silent = run()
    assert (silent.returncode, silent.stdout, silent.stderr) == (0, "", "")
    settings.write_text('{"version": 1, "reply": {"language": "nl"}}', encoding="utf-8")
    output = json.loads(run().stdout)["hookSpecificOutput"]
    assert output["hookEventName"] == event and "Reply in nl." in output["additionalContext"]
