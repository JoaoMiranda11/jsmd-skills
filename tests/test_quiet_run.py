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
    "not ok 3 - x", "    demo_test.go:12: got 1, want 2", "main.cpp:(.text+0x5): undefined reference to `f()'",
    'Undefined symbols for architecture arm64:', "x.obj : unresolved external symbol f", "    Expected: 10",
    "    Received: 0", "    Expected number of calls: 1", "  - Expected  - 1", "    > 12 |   expect(x).toBe(1);",
    "  left: 1", " right: 2", "handle_crash: Program crashed with signal 11", "Segmentation fault (core dumped)",
    "Aborted", "received SIGSEGV", "npm ERR! code ELIFECYCLE", "ERR_PNPM_NO_MATCHING_VERSION  none",
    "make: *** No rule to make target 'x'", "3/9 Test #3: slow ...***Timeout 10.01 sec", "the job timed out",
    "00:02 +1 -1: adds [E]", "AutomationTool exiting with ExitCode=25",
])
def test_signal_formats(line):
    assert quiet_run.is_signal(line)
    assert quiet_run.is_failure(line) or "WARNING" in line


@pytest.mark.parametrize("line", [
    "building item 12 of 40", "Expected finish at 10:30", "ok 3 - x", "PASS src/a.test.js", "timeout=30", "ExitCode=0",
    "*** Starting the server ***", "[12:30:01] step done", "2026-01-02T12:30:01Z step done",
    "12:30:01.250 step done", "a > b",
])
def test_ordinary_lines_are_no_signal(line):
    assert not quiet_run.is_signal(line)


@pytest.mark.parametrize("line", [
    "WARNING: optional thing is off", "2 warnings generated.", "0 errors, 0 warnings", "Errors: 0", "no failures",
    "[12/40] cc -c src/error.c -o build/error.o", "compiling failure.cpp",
])
def test_a_signal_that_explains_no_failure(line):
    assert quiet_run.is_signal(line) and not quiet_run.is_failure(line)


def progress(count, name="step"):
    return "".join(f"{name} {index} done\n" for index in range(count))


def test_every_failed_assertion_of_one_go_test_is_kept(tmp_path):
    asserts = [f"    demo_test.go:12: case {i}: got {i}, want {i + 1}\n" for i in range(11)]
    raw = "=== RUN   TestTable\n" + "".join(asserts) + progress(60) + "--- FAIL: TestTable (0.00s)\nFAIL\n"
    header, _, body = split_output(quiet_run.render_output(raw, 1, tmp_path / "log"))
    assert "kept" in header
    assert [line for line in asserts if line not in body] == []


def test_the_values_of_every_failed_jest_test_are_kept(tmp_path):
    raw = progress(40) + "".join(
        f"  ● cart › case {i}\n\n    expect(received).toBe(expected) // Object.is equality\n\n"
        f"    Expected: {i}\n    Received: {i + 100}\n\n      10 |   a();\n      11 |   b();\n"
        f"    > 12 |   expect(x).toBe({i});\n         |             ^\n      13 | }});\n      14 |\n      15 | c();\n\n"
        f"      at Object.toBe (src/cart.test.js:12:24)\n\n" for i in range(3)) + progress(30)
    _, _, body = split_output(quiet_run.render_output(raw, 1, tmp_path / "log"))
    for i in range(3):
        assert f"    Expected: {i}\n    Received: {i + 100}\n" in body and f"expect(x).toBe({i});" in body


def test_every_missing_symbol_of_a_link_is_kept(tmp_path):
    missing = [f"/usr/bin/ld: main.cpp:(.text+0x{i:x}): undefined reference to `f{i}()'\n" for i in range(14)]
    raw = progress(40) + "".join(missing) + "collect2: error: ld returned 1 exit status\n" + progress(30)
    _, _, body = split_output(quiet_run.render_output(raw, 1, tmp_path / "log"))
    assert [line for line in missing if line not in body] == []


def test_a_crash_after_a_harmless_warning_is_shown(tmp_path):
    raw = "WARNING: optional thing is off\n" + progress(60) + "handle_crash: Program crashed with signal 11\n" \
        + "".join(f"[{i}] /opt/engine/bin() [0x{i:x}]\n" for i in range(1, 25))
    _, _, body = split_output(quiet_run.render_output(raw, 134, tmp_path / "log"))
    assert "Program crashed with signal 11\n" in body


@pytest.mark.parametrize("harmless", ["WARNING: optional thing is off", "0 errors", "cc -c src/error.c -o error.o"])
def test_a_harmless_line_does_not_stand_for_an_unknown_failure(tmp_path, harmless):
    raw = f"{harmless}\n" + progress(60) + "the widget is upside down\n" + progress(40)
    header, _, body = split_output(quiet_run.render_output(raw, 3, tmp_path / "log"))
    assert "raw 102 lines" in header and body == raw
    raw = f"{harmless}\n" + progress(300)
    header, second = quiet_run.render_output(raw, 3, tmp_path / "log").splitlines()[:2]
    assert "kept" in header and second.startswith("[quiet_run] warning: exit 3 and no failure line recognised")


def test_a_warning_in_a_run_that_passed_changes_nothing(tmp_path):
    raw = "WARNING: optional thing is off\n" + progress(100)
    output = quiet_run.render_output(raw, 0, tmp_path / "log")
    assert "kept" in output.splitlines()[0] and "[quiet_run] warning:" not in output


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
