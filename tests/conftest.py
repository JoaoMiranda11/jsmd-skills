import os
from pathlib import Path
import re
import subprocess
import sys

import pytest


@pytest.fixture(autouse=True)
def no_session(monkeypatch):
    """Scripts that record the managing session's transcript read these: keep the real session out of every test."""
    for name in ("CLAUDE_CODE_SESSION_ID", "CLAUDE_CONFIG_DIR"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def script_command():
    scripts = Path(__file__).resolve().parents[1] / "skills" / "jsmd" / "scripts"

    def command(name, *args):
        return [sys.executable, str(scripts / name), *map(str, args)]

    return command


@pytest.fixture
def run_script(script_command, tmp_path):
    def run(name, *args):
        return subprocess.run(
            script_command(name, *args), capture_output=True, encoding="utf-8",
            env={**os.environ, "TMPDIR": str(tmp_path)}, timeout=10,
        )

    return run


@pytest.fixture
def tiers():
    """(skill dir, built-in modes, the router's 'Starts by itself' set, its 'Never unasked' set)."""
    skill = Path(__file__).resolve().parents[1] / "skills" / "jsmd"
    router = (skill / "SKILL.md").read_text(encoding="utf-8")

    def named(label):
        block = re.search(rf"- \*\*{label}:\*\*(.*?)(?=\n- \*\*|\n\n)", router, re.S).group(1)
        return set(re.findall(r"`([a-z-]+)`", block.split(" and ")[0] if label == "Never unasked" else block))

    built_in = {path.stem for path in (skill / "modes").glob("*.md")}
    return skill, built_in, named("Starts by itself"), named("Never unasked")
