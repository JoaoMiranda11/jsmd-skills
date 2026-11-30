import os
from pathlib import Path
import subprocess
import sys

import pytest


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
