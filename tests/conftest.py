import contextlib
import importlib.util
import io
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import traceback
import types
from unittest import mock

import pytest


@pytest.fixture(autouse=True)
def no_session(monkeypatch):
    """Scripts that record the managing session's transcript read these: keep the real session out of every test."""
    for name in ("CLAUDE_CODE_SESSION_ID", "CLAUDE_CONFIG_DIR"):
        monkeypatch.delenv(name, raising=False)


@contextlib.contextmanager
def time_limit(seconds):
    """Fail the test by name when a script hangs, as the timeout of a process does. Past an `except Exception`:
    pytest's failure is a BaseException. Inside another limit, that one holds for both."""
    if not hasattr(signal, "SIGALRM") or signal.getitimer(signal.ITIMER_REAL)[0]:
        yield
        return

    def stop(*_):
        pytest.fail(f"the script did not end in {seconds} s")
    before = signal.signal(signal.SIGALRM, stop)
    signal.alarm(seconds)
    try:
        yield
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, before)


class InProcess:
    """A script's main(), run in this process: the exit code, stdout, and stderr a run of its own gives, without the
    start of an interpreter. Not for a test about the process itself (a signal, two runs at once, `--help`)."""

    def __init__(self, path, *children):
        """`children` are scripts it runs as processes of their own: they run in this one too."""
        spec = importlib.util.spec_from_file_location(f"in_process_{Path(path).stem}", path)
        self.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)
        self.module.__spec__ = None  # as in a script: argparse takes the program's name from argv[0]
        if children:
            self.module.subprocess = types.SimpleNamespace(**{**vars(subprocess), "run": self.run_child})
            self.children = {str(child): InProcess(child) for child in children}

    def run_child(self, command, **options):
        child = self.children.get(command[1]) if command[0] == sys.executable else None
        # as roles.py calls config.py; with any other option a real run may answer differently, so it is one
        env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
        if child is None or options != {"capture_output": True, "encoding": "utf-8", "timeout": 10, "env": env}:
            return subprocess.run(command, **options)
        return child(*command[2:], env=env)

    def __call__(self, *args, env=None, input=None):
        args = list(map(str, args))
        streams = {"stdin": io.BytesIO((input or "").encode("utf-8")), "stdout": io.BytesIO(), "stderr": io.BytesIO()}
        texts = {name: io.TextIOWrapper(raw, encoding="utf-8", write_through=True,
                                        errors="backslashreplace" if name == "stderr" else "strict")
                 for name, raw in streams.items()}
        for value in list(vars(self.module).values()):  # a new process starts with no cache
            if hasattr(value, "cache_clear"):
                value.cache_clear()
        env = {**(os.environ if env is None else env), "COLUMNS": "80"}  # argparse wraps to it, as when piped
        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.dict(os.environ, env, clear=True))
            stack.enter_context(mock.patch.object(sys, "argv", [self.module.__file__, *args]))
            stack.enter_context(mock.patch.dict(sys.modules, {"__main__": self.module}))
            for name, stream in texts.items():
                stack.enter_context(mock.patch.object(sys, name, stream))
            stack.enter_context(time_limit(20))
            try:
                code = self.module.main(args)
            except SystemExit as stop:
                code = stop.code
                if isinstance(code, str):  # what the interpreter does with sys.exit("message")
                    print(code, file=sys.stderr)
                    code = 1
            except Exception:  # a crash is an exit 1 with its traceback, as it is for the test's reader
                traceback.print_exc()
                code = 1
        out, err = (re.sub("\r\n?", "\n", streams[name].getvalue().decode("utf-8")) for name in ("stdout", "stderr"))
        return subprocess.CompletedProcess(args, code or 0, out, err)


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
