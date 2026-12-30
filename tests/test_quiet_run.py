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
    _, named, path = header.partition("full output: ")
    return header, Path(path) if named else None, body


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


@pytest.mark.parametrize(("count", "code", "named"), [(3, 0, False), (3, 1, True), (90, 0, True), (90, 1, True)])
def test_the_header_names_the_log_only_when_the_run_failed_or_the_view_was_cut(tmp_path, count, code, named):
    raw = "".join(f"step {index} of the long build is done\n" for index in range(count))
    header, path, body = split_output(quiet_run.render_output(raw, code, tmp_path / "log", raw_cap=10))
    assert path == (tmp_path / "log" if named else None)
    assert ("omitted" in body) == (count == 90)
    if not named:
        assert header == "[quiet_run] exit=0 raw 3 lines" and body == raw


def test_a_long_output_shown_whole_names_no_log_when_the_run_passed(tmp_path):
    raw = "x\ny\n" * 25  # compacting it would not shrink it
    header, path, body = split_output(quiet_run.render_output(raw, 0, tmp_path / "log"))
    assert (header, path, body) == ("[quiet_run] exit=0 raw 50 lines", None, raw)


def test_help_names_the_raw_cap(run_script):
    result = run_script("quiet_run.py", "--help")
    assert "--raw-cap N" in result.stdout.splitlines()[0]


@pytest.mark.parametrize("line", [
    "\x1b[31mE   1 != 2\x1b[0m", "--- FAIL: TestName", "✕ opens the panel",
    "× opens the panel", "thread 'test' panicked", "src/x.js:14:7", "x.ts(2,3):",
    "fatal: bad revision", "WARNING: stale result", "ValueError: bad value",
    "not ok 3 - x", "main.cpp:(.text+0x5): undefined reference to `f()'",
    'Undefined symbols for architecture arm64:', "x.obj : unresolved external symbol f",
    "    > 12 |   expect(x).toBe(1);",
    "handle_crash: Program crashed with signal 11", "Segmentation fault (core dumped)",
    "Aborted", "received SIGSEGV", "npm ERR! code ELIFECYCLE", "ERR_PNPM_NO_MATCHING_VERSION  none",
    "make: *** No rule to make target 'x'", "3/9 Test #3: slow ...***Timeout 10.01 sec", "the job timed out",
    "00:02 +1 -1: adds [E]", "AutomationTool exiting with ExitCode=25",
])
def test_signal_formats(line):
    assert quiet_run.is_signal(line)
    assert quiet_run.is_failure(line) or "WARNING" in line


@pytest.mark.parametrize("line", [
    "    demo_test.go:12: got 1, want 2", "    Expected: 10", "    Received: 0", "    Expected number of calls: 1",
    "  - Expected  - 1", '    -   "value": 5,', '    Expected: "aborted"', '    Received: "timed out"',
    "    demo_test.go:9: retry timed out", "src/a.c:3:5: warning: 'fail' may fail", "  left: 1", " right: 2",
    "    - timed out",
])
def test_a_value_is_kept_and_is_no_reason_for_a_failure(line):
    # a run that passed logs such lines too; the runner's own line (`--- FAIL`, `FAIL file`, a ✕) is the reason
    assert quiet_run.is_signal(line) and not quiet_run.is_failure(line)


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


def test_every_missing_symbol_of_a_macos_link_is_kept(tmp_path):
    missing = [f'  "_f{i}", referenced from:\n      _main in main.o\n' for i in range(14)]
    raw = progress(40) + "Undefined symbols for architecture arm64:\n" + "".join(missing) \
        + "ld: symbol(s) not found for architecture arm64\n" + progress(30)
    shown = quiet_run.render_output(raw, 1, tmp_path / "log")
    _, _, body = split_output(shown)
    assert shown.startswith("[quiet_run] exit=1 kept ")  # the raw output would hold them whatever the filter does
    assert [line for line in missing if line.split("\n")[0] + "\n" not in body] == []


def test_the_changed_lines_of_a_jest_object_diff_are_kept(tmp_path):
    same = "".join(f'        "k{i}": {i},\n' for i in range(8))
    raw = progress(40) + "FAIL src/a.test.js\n    expect(received).toEqual(expected) // deep equality\n\n" \
        "    - Expected  - 1\n" \
        "    + Received  + 1\n\n      Object {\n" + same + '    -   "value": 5,\n    +   "value": 6,\n      }\n' \
        + progress(30)
    shown = quiet_run.render_output(raw, 1, tmp_path / "log")
    _, _, body = split_output(shown)
    assert shown.startswith("[quiet_run] exit=1 kept ")
    assert '    -   "value": 5,\n    +   "value": 6,\n' in body


def test_a_compiler_warning_with_its_place_is_no_reason_for_a_failure(tmp_path):
    raw = "".join(f"src/a.c:{i}:5: warning: unused variable 'x{i}' [-Wunused-variable]\n" for i in range(1, 4)) \
        + progress(60)
    assert quiet_run.render_output(raw, 2, tmp_path / "log").split("\n")[0].startswith("[quiet_run] exit=2 raw ")
    assert not quiet_run.is_failure("Received: 128 bytes")
    assert not quiet_run.is_failure("cc -c src/segfault.c -o segfault.o")
    assert quiet_run.is_failure("thread 'main' panicked at src/main.rs:4:5:")
    assert quiet_run.is_failure("FAIL src/cart.test.js")
    assert not quiet_run.is_failure("    Expected finish: 10:30")
    assert not quiet_run.is_failure("    demo_test.go:9: warmup complete")
    assert quiet_run.is_signal("    demo_test.go:12: got 1, want 2")
    assert quiet_run.is_failure("--- FAIL: TestDemo (0.00s)")


def test_a_cause_after_a_value_line_of_a_run_that_logs_is_not_hidden(tmp_path):
    for value in ("    demo_test.go:9: warmup complete\nPASS\n", "    Expected finish: 10:30\n"):
        raw = value + progress(60) + "the widget is upside down\n" + progress(40)
        shown = quiet_run.render_output(raw, 1, tmp_path / "log")
        assert shown.startswith("[quiet_run] exit=1 raw ") and "the widget is upside down\n" in shown, value


def test_the_changed_lines_of_a_jest_text_diff_are_kept(tmp_path):
    same = "".join(f"      line {i}\n" for i in range(5))
    raw = progress(40) + "FAIL tests/fruit.test.js\n    - Expected  - 1\n    + Received  + 1\n\n" + same \
        + "    - apple\n    + orange\n" + same + progress(30)
    shown = quiet_run.render_output(raw, 1, tmp_path / "log")
    assert shown.startswith("[quiet_run] exit=1 kept ") and "    - apple\n    + orange\n" in shown
    assert not quiet_run.diff_lines(["notes:\n", "  - apple\n"])
    long = ["    - Expected  - 1\n", "    + Received  + 1\n", "\n"] + ["      same\n"] * 90 + ["    - old\n"]
    assert quiet_run.diff_lines(long + ["done\n", "  - a list item\n"]) == {93}
    assert quiet_run.diff_lines(["  - Expected  - 1\n", "  + Received  + 1\n", "  - Expected result\n"]) == {2}
    head = ["    - Expected  - 1\n", "    + Received  + 1\n", "\n"]
    assert quiet_run.diff_lines(head + ["      12:30:19\n", "    - 12:30:20\n", "    + 12:31:20\n", "    +\n"]) == {4, 5, 6}


def test_a_long_line_with_no_space_costs_no_more_than_its_length(tmp_path):
    import time
    begun = time.monotonic()
    quiet_run.render_output("x" * 200_000 + "\n", 1, tmp_path / "log")
    assert time.monotonic() - begun < 1
    assert not quiet_run.is_failure("src/a.c:3:5: warning: unused variable 'x'")
    assert not quiet_run.is_failure("src/a.c:4:6: note: declared here")
    assert not quiet_run.is_failure("-   copied 1 file")
    assert not quiet_run.is_failure('-   "failed": false,')
    assert not quiet_run.is_failure("x.cpp(7,5): warning C4101: unused variable")
    assert not quiet_run.is_failure("tests/cart.js: Expected: 5")  # no signal with its path, so none without it
    assert quiet_run.is_signal('      -     "deep": 5,')
    assert quiet_run.is_failure("src/a.c:3:5: error: 'y' undeclared")


def test_a_crash_after_a_harmless_warning_is_shown(tmp_path):
    raw = "WARNING: optional thing is off\n" + progress(60) + "handle_crash: Program crashed with signal 11\n" \
        + "".join(f"[{i}] /opt/engine/bin() [0x{i:x}]\n" for i in range(1, 25))
    shown = quiet_run.render_output(raw, 134, tmp_path / "log")
    _, _, body = split_output(shown)
    assert shown.startswith("[quiet_run] exit=134 kept ")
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
                        f"import os; os.write(1, {payload!r}); raise SystemExit(3)")

    _, path, body = split_output(result.stdout)
    assert result.returncode == 3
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


def test_prints_a_character_outside_the_code_page(tmp_path):
    """#139: under cp1252 the output of a command that printed `→` stopped quiet_run with UnicodeEncodeError."""
    code = "import os; os.write(1, '→ failed\\n'.encode('utf-8')); raise SystemExit(17)"
    result = subprocess.run([sys.executable, quiet_run.__file__, "--", sys.executable, "-c", code],
                            capture_output=True, timeout=10,
                            env={**os.environ, "PYTHONIOENCODING": "cp1252", "TMPDIR": str(tmp_path)})

    assert result.returncode == 17, result.stderr
    assert not result.stderr
    assert "→ failed" in result.stdout.decode("utf-8")
