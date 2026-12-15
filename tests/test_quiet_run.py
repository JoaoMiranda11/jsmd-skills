import os
from pathlib import Path
import signal
import subprocess
import sys
import time

import pytest

from skills.jsmd.scripts import quiet_run


def split_output(output):
    header, _, body = output.partition("\n")
    path = Path(header.split("full output: ", 1)[1])
    return header, path, body


def test_exit_code_and_combined_raw_output(run_script):
    code = (
        "import os; os.write(1, b'first\\n'); os.write(2, b'second\\n'); "
        "os.write(1, b'last'); raise SystemExit(17)"
    )
    result = run_script("quiet_run.py", "--", sys.executable, "-c", code)

    header, path, body = split_output(result.stdout)
    assert result.returncode == 17
    assert not result.stderr
    assert header.startswith("[quiet_run] exit=17 raw 3 lines;")
    assert path.name.startswith("quiet_run-")
    assert body == "first\nsecond\nlast"
    assert path.read_bytes() == b"first\nsecond\nlast"


def test_raw_fallback_at_line_limit(tmp_path):
    raw = "long noise line " + "x" * 200 + "\n"
    header, _, body = split_output(quiet_run.render_output(
        raw, 0, tmp_path / "log", tail=0, max_lines=1,
    ))
    assert "raw 1 lines" in header
    assert body == raw


def test_raw_fallback_when_header_makes_compaction_longer(tmp_path):
    raw = "x\ny\n" * 25
    header, _, body = split_output(quiet_run.render_output(raw, 0, tmp_path / "log"))
    assert "raw 50 lines" in header
    assert body == raw


def test_long_output_keeps_failure_context_and_tail(run_script):
    lines = [f"build progress item {index}" for index in range(100)]
    lines[50] = "FAILED test_sample"
    raw = "\n".join(lines) + "\n"
    result = run_script("quiet_run.py", "--", sys.executable, "-c", f"print({raw!r}, end='')")

    header, path, body = split_output(result.stdout)
    assert result.returncode == 0
    assert "kept 22/100 lines" in header
    assert "\n".join(lines[47:54]) in body
    assert body.endswith("\n".join(lines[-15:]) + "\n")
    assert "  [... 47 lines omitted ...]" in body
    assert lines[46] not in body
    assert path.read_text() == raw


def test_identical_lines_collapse_across_tail_boundary(tmp_path):
    raw = "working on the next item\n" * 90
    header, _, body = split_output(quiet_run.render_output(raw, 0, tmp_path / "log"))

    assert "kept 1/90 lines" in header
    assert body == "working on the next item\n  [repeated 90 times]\n"


def test_raw_fallback_when_compaction_drops_a_signal(monkeypatch, tmp_path):
    diagnostic = "error: missing data\n"
    raw = diagnostic + "ordinary output line\n" * 80 + diagnostic
    monkeypatch.setattr(quiet_run, "compact_lines", lambda *args: (diagnostic, 1))

    header, _, body = split_output(quiet_run.render_output(raw, 1, tmp_path / "log"))
    assert "raw 82 lines" in header
    assert body == raw


def test_a_tap_not_ok_line_survives_80_lines_of_progress(tmp_path):
    raw = "not ok 1 - sample\n" + "".join(f"ok progress {index}\n" for index in range(80))
    header, _, body = split_output(quiet_run.render_output(raw, 1, tmp_path / "log"))

    assert "not ok 1 - sample\n" in body


def test_a_failing_run_with_no_recognised_line_is_raw_up_to_the_cap(tmp_path):
    raw = "".join(f"step {index} done\n" for index in range(60))
    header, _, body = split_output(quiet_run.render_output(raw, 2, tmp_path / "log"))

    assert "raw 60 lines" in header
    assert body == raw


def test_above_the_raw_cap_it_compacts_with_a_warning(tmp_path):
    raw = "".join(f"step {index} done\n" for index in range(300))
    output = quiet_run.render_output(raw, 2, tmp_path / "log")

    header, second = output.splitlines()[:2]
    assert "kept" in header
    assert second.startswith("[quiet_run] warning: exit 2 and no failure line recognised")


def test_the_warning_is_printed_when_compaction_falls_back_to_raw(tmp_path):
    raw = "".join(f"s{index}\n" for index in range(41))
    output = quiet_run.render_output(raw, 2, tmp_path / "log", tail=41, raw_cap=0)

    header, second, rest = output.split("\n", 2)
    assert "raw 41 lines" in header
    assert second.startswith("[quiet_run] warning: exit 2 and no failure line recognised")
    assert rest == raw


def test_an_exit_0_run_has_no_warning(tmp_path):
    raw = "".join(f"step {index} done\n" for index in range(300))
    assert "warning:" not in quiet_run.render_output(raw, 0, tmp_path / "log")


def test_help_names_the_raw_cap(run_script):
    result = run_script("quiet_run.py", "--help")
    assert "--raw-cap N" in result.stdout.splitlines()[0]


@pytest.mark.parametrize("line", [
    "\x1b[31mE   1 != 2\x1b[0m", "--- FAIL: TestName", "✕ opens the panel",
    "× opens the panel", "thread 'test' panicked", "src/x.js:14:7", "x.ts(2,3):",
    "fatal: bad revision", "WARNING: stale result", "ValueError: bad value",
    "not ok 3 - x",
])
def test_signal_formats(line):
    assert quiet_run.is_signal(line)


def test_missing_command(run_script, tmp_path):
    result = run_script("quiet_run.py", "--", tmp_path / "missing-command")

    _, path, body = split_output(result.stdout)
    assert result.returncode == 127
    assert "command not found" in body
    assert path.read_text() == body


@pytest.mark.parametrize(("payload", "display"), [(b"", ""), (b"x\xff\n", "x\ufffd\n")])
def test_raw_log_uses_original_bytes(run_script, payload, display):
    result = run_script("quiet_run.py", "--", sys.executable, "-c",
                        f"import os; os.write(1, {payload!r})")

    _, path, body = split_output(result.stdout)
    assert result.returncode == 0
    assert path.read_bytes() == payload
    assert body == display


@pytest.mark.skipif(os.name != "posix", reason="uses POSIX shell syntax")
def test_shell_runs_single_string(run_script):
    result = run_script("quiet_run.py", "--shell", "--", "printf '%s' 'hello world'; exit 9")

    assert result.returncode == 9
    assert split_output(result.stdout)[2] == "hello world"


@pytest.mark.skipif(os.name != "posix", reason="sends a POSIX signal")
def test_interrupt_returns_130_and_reports_partial_output(script_command, tmp_path):
    ready = tmp_path / "ready"
    code = (
        "from pathlib import Path; import time; "
        f"print('started', flush=True); Path({str(ready)!r}).touch(); time.sleep(60)"
    )
    with subprocess.Popen(
        script_command("quiet_run.py", "--", sys.executable, "-c", code),
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8",
        env={**os.environ, "TMPDIR": str(tmp_path)},
    ) as process:
        try:
            deadline = time.monotonic() + 5
            while not ready.exists() and time.monotonic() < deadline:
                time.sleep(0.01)
            assert ready.exists()
            process.send_signal(signal.SIGINT)
            output, _ = process.communicate(timeout=5)
        finally:
            if process.poll() is None:
                process.terminate()

    header, path, body = split_output(output)
    assert process.returncode == 130
    assert "exit=130" in header
    assert body.startswith("started\n")
    assert path.read_text() == body
