#!/usr/bin/env python3
__doc__ = """Run a command, save its raw output, and show a shorter view when possible."""

import argparse
from collections import Counter
from itertools import groupby
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile
from typing import BinaryIO


SIGNAL = re.compile(
    r"\b(?:fail(?:s|ed|ing|ures?)?|errors?|exceptions?|traceback|"
    r"panic(?:ked)?|warn(?:s|ings?)?|assert(?:s|ed|ion(?:s|error)?)?|"
    r"fatal|conflict|internalerror|crashed|aborted|segfault|segmentation fault|core dumped|access violation|"
    r"timed out|undefined (?:reference|symbols?)|unresolved external)\b|\b(?-i:\w*(?:Error|Exception))\b|"
    r"\b(?-i:SIG(?:SEGV|ABRT|BUS|ILL|FPE|KILL))\b|\b(?-i:ERR)(?:!|_[A-Z])|\bExitCode=-?[1-9]|"
    r"^make(?:\[\d+\])?: \*\*\*|\*\*\*(?:Timeout|Not Run)|\[E\]\s*$|"  # make, ctest, dart
    r"referenced from:|^\s*[-+]\s{2,}\S|"  # a macOS link's symbols; a changed line of a Jest diff
    r"_test\.go:\d+: |^\s+(?:[-+] )?(?:expected|received)\b(?:[^:]*:\s|\s+[-+] \d)|^\s*>\s*\d+ \||"  # go, jest
    r"^\s*(?:left|right): |^\s*E {3}|^\s*not ok\b|[✕×✖]|[^\s:]:\d+:\d+\b|\S\(\d+,\d+\):",
    re.IGNORECASE,
)
# What a run prints when nothing failed: a warning, a count of zero, or a file named after an error.
HARMLESS = re.compile(
    r"\bwarn(?:s|ings?)?\b|\b(?:0|no|zero) (?:errors?|failures?|failed)\b|\b(?:errors?|failures?|failed)\s*[:=]\s*0\b|"
    r"(?<!\S)(?!\S*:\d)\S*[/\\]\S*|\b(?:errors?|fail\w*|exceptions?|assert\w*|conflict|segfault|crash\w*|"
    r"abort\w*|panic\w*|fatal|traceback|timeout)\.[a-z]{1,4}\b",
    re.IGNORECASE,
)


def visible(line: str) -> str:
    """The line without colour codes and clock times: `12:30:01` is no `<file>:<line>:<column>`."""
    line = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", line)
    return re.sub(r"(?<![\w.:/\\-])(?:\d{4}-\d\d-\d\dT)?\d{1,2}:\d\d:\d\d\b", "", line)


def is_signal(line: str) -> bool:
    """Identify diagnostics and test failures in command output."""
    return bool(SIGNAL.search(visible(line)))


# Lines that show a value or a place, kept for the reader, which a run that passed prints too.
VALUES = re.compile(
    r"_test\.go:\d+: .*|^\s+(?:[-+] )?(?:expected|received)\b(?:[^:]*:\s|\s+[-+] \d).*|^\s+[-+]\s+\S.*|^[-+]\s{2,}\S.*|"
    r"^\s*(?:left|right): .*|(?::\d+(?::\d+)?|\(\d+(?:,\d+)?\)):\s*(?:warning|note)\b.*",
    re.IGNORECASE,
)
DIFF_HEAD = re.compile(r"^\s*[-+] (?:Expected|Received)\s+[-+] \d")
DIFF_LINE = re.compile(r"^\s+[-+](?:\s|$)")


def is_failure(line: str) -> bool:
    """A signal that can explain why the command failed: what is left of the line without its harmless parts and
    without the values and places of VALUES, which never do alone."""
    text = VALUES.sub("", visible(line))
    return bool(SIGNAL.search(text) and SIGNAL.search(HARMLESS.sub("", text)))


def diff_lines(lines: list[str]) -> set[int]:
    """The changed lines of a diff of text, which carry one space after the sign as a list item does: only those
    after a diff's `- Expected` or `+ Received` header, up to the first line that is not indented, where it ends."""
    found, inside = set(), False
    for index, line in enumerate(lines):
        text = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", line)  # with its clock times: a changed line may be one
        if DIFF_HEAD.search(text):
            inside = True
        elif inside and DIFF_LINE.search(text):
            found.add(index)
        elif text.strip() and not text[0].isspace():
            inside = False
    return found


def line_text(line: str) -> str:
    return line.rstrip("\r\n")


def compact_lines(lines: list[str], context: int, tail: int) -> tuple[str, int]:
    """Render selected lines and report how many original lines are printed."""
    selected = bytearray(len(lines))
    end = 0
    in_diff = diff_lines(lines)
    for index, line in enumerate(lines):
        if index in in_diff or is_signal(line):
            start = max(end, index - context)
            end = min(len(lines), index + context + 1)
            selected[start:end] = b"\x01" * (end - start)
    start = max(end, len(lines) - tail)
    selected[start:] = b"\x01" * (len(lines) - start)

    parts = []
    start = kept = omitted = 0
    for _, run in groupby(lines, key=line_text):
        first = next(run)
        count = 1 + sum(1 for _ in run)
        end = start + count
        if 1 in selected[start:end]:
            if omitted:
                parts.append(f"  [... {omitted} lines omitted ...]\n")
                omitted = 0
            parts.append(first)
            kept += 1
            if count > 1:
                parts.append(f"  [repeated {count} times]\n")
        else:
            omitted += count
        start = end
    if omitted:
        parts.append(f"  [... {omitted} lines omitted ...]\n")
    return "".join(parts), kept


def signals_preserved(lines: list[str], compact: str) -> bool:
    """Verify that every run of a diagnostic has a complete output line."""
    signals = Counter(text for text, _ in groupby(map(line_text, lines)) if is_signal(text))
    return signals <= Counter(compact.splitlines())


def render_output(
    raw: str, exit_code: int, path: Path, context: int = 3, tail: int = 15,
    max_lines: int = 40, raw_cap: int = 200,
) -> str:
    """Compact long output; a failing run with no recognised failure line stays raw up to raw_cap lines.
    The header names the log at path only when the command failed or lines were left out."""
    lines = raw.splitlines(keepends=True)
    header = f"[quiet_run] exit={exit_code}"
    location = f"; full output: {path}\n"
    unexplained = exit_code != 0 and not any(is_failure(line) for line in lines)
    if unexplained and len(lines) <= raw_cap:
        return f"{header} raw {len(lines)} lines{location}{raw}"
    warning = (
        f"[quiet_run] warning: exit {exit_code} and no failure line recognised; read the full output\n"
        if unexplained else ""
    )
    if len(lines) > max_lines:
        body, kept = compact_lines(lines, context, tail)
        compact = f"{header} kept {kept}/{len(lines)} lines{location}{warning}{body}"
        if len(compact) < len(raw) and signals_preserved(lines, body):
            return compact
    if exit_code == 0:  # everything is on screen
        location = "\n"
    return f"{header} raw {len(lines)} lines{location}{warning}{raw}"


def run_command(command: list[str], shell: bool, log: BinaryIO) -> int:
    try:
        with subprocess.Popen(
            command[0] if shell else command, shell=shell, stdout=log,
            stderr=subprocess.STDOUT,
        ) as process:
            try:
                code = process.wait()
            except KeyboardInterrupt:
                if os.name == "nt":
                    process.terminate()
                else:
                    process.send_signal(signal.SIGINT)
                try:
                    process.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    process.kill()
                return 130
    except KeyboardInterrupt:
        return 130
    except FileNotFoundError:
        log.write(f"quiet_run: command not found: {command[0]}\n".encode(
            "utf-8", errors="replace",
        ))
        return 127
    except OSError as error:
        log.write(f"quiet_run: cannot run {command[0]}: {error}\n".encode(
            "utf-8", errors="replace",
        ))
        return 126
    return code if code >= 0 else 128 - code


def nonnegative(value: str) -> int:
    count = int(value)
    if count < 0:
        raise argparse.ArgumentTypeError("expected a nonnegative integer")
    return count


def main(argv: list[str] | None = None) -> int:
    # UTF-8 in any locale, as config.py prints: a legacy code page stopped the print of the command's output
    if sys.stdout:  # None when it is closed
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(
        description=__doc__,
        usage="%(prog)s [--context N] [--tail N] [--max-lines N] [--raw-cap N] [--shell] -- COMMAND [ARGS ...]",
    )
    parser.add_argument("--context", type=nonnegative, default=3, metavar="N",
                        help="keep N lines on each side of a diagnostic (default 3)")
    parser.add_argument("--tail", type=nonnegative, default=15, metavar="N",
                        help="keep the final N lines (default 15)")
    parser.add_argument("--max-lines", type=nonnegative, default=40, metavar="N",
                        help="show raw output for N or fewer lines (default 40)")
    parser.add_argument("--raw-cap", type=nonnegative, default=200, metavar="N",
                        help="when the command fails and no line is recognised as a failure, "
                             "show raw output up to N lines, then compact with a warning (default 200)")
    parser.add_argument("--shell", action="store_true",
                        help="run a single command string through the shell")
    parser.add_argument("command", nargs=argparse.REMAINDER,
                        help="command and arguments following --")
    args = parser.parse_args(argv)
    command = args.command
    if command[:1] == ["--"]:
        command = command[1:]
    if not command:
        parser.error("a command is required after --")
    if args.shell and len(command) != 1:
        parser.error("--shell requires a single command string")

    with tempfile.NamedTemporaryFile(prefix="quiet_run-", delete=False) as log:
        path = Path(log.name)
        exit_code = run_command(command, args.shell, log)
    raw = path.read_bytes().decode("utf-8", errors="replace")
    sys.stdout.write(render_output(
        raw, exit_code, path, args.context, args.tail, args.max_lines, args.raw_cap,
    ))
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
