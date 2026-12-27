#!/usr/bin/env python3
__doc__ = """Find exact quotes in text files and report their original locations."""

import argparse
from bisect import bisect_right
from collections.abc import Iterator
from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
import re
import stat
import sys


@dataclass(frozen=True)
class Match:
    path: str
    line: int
    end_line: int
    column: int
    text: str


def quote_pattern(quote: str, strict: bool) -> re.Pattern[str]:
    if strict:
        return re.compile(re.escape(quote))

    parts = re.split(r"(\s+)", quote)
    literal = r"\s+".join(re.escape(part) for part in parts[::2])
    if quote and quote[0].isspace():
        literal = r"(?<!\s)" + literal
    if quote and quote[-1].isspace():
        literal += r"(?!\s)"
    return re.compile(literal)


def find_matches(path: Path, text: str, pattern: re.Pattern[str]) -> Iterator[Match]:
    """Report exact locations in the input text, including overlapping matches."""
    found = pattern.search(text)
    if found is None:
        return
    line_starts = [0, *(newline.end() for newline in re.finditer(r"\r\n?|\n", text))]
    while found is not None:
        start, end = found.span()
        line = bisect_right(line_starts, start)
        yield Match(
            path=str(path),
            line=line,
            end_line=bisect_right(line_starts, max(start, end - 1)),
            column=start - line_starts[line - 1] + 1,
            text=" ".join(found.group().split())[:160],
        )
        if start == len(text):
            return
        found = pattern.search(text, start + 1)


def skip_directory(name: str) -> bool:
    return name in {".git", "node_modules"} or name.startswith(".private-")


def skip_path(path: Path) -> bool:
    return path.name in {".git", "node_modules"} or any(
        skip_directory(part) for part in path.parent.parts
    )


def walk_error(error: OSError) -> None:
    raise error


def candidate_files(path: Path, resolved: Path) -> Iterator[Path]:
    mode = path.stat().st_mode
    if stat.S_ISREG(mode):
        yield path
    elif stat.S_ISDIR(mode):
        if skip_directory(path.name) or skip_directory(resolved.name):
            return
        for root, directories, files in os.walk(path, onerror=walk_error):
            directories[:] = sorted(name for name in directories if not skip_directory(name))
            for name in sorted(files):
                yield Path(root) / name
    else:
        raise OSError(f"expected a regular file or directory: {path}")


def iter_files(paths: list[Path]) -> Iterator[Path]:
    seen = set()
    for path in paths:
        if skip_path(path.absolute()):
            continue
        resolved_path = path.resolve()
        if skip_path(resolved_path):
            continue
        for candidate in candidate_files(path, resolved_path):
            if candidate != path and not candidate.exists():  # a broken link found while walking: skip it
                continue
            resolved = candidate.resolve()
            if resolved in seen or skip_path(resolved):
                continue
            if stat.S_ISREG(candidate.stat().st_mode):
                seen.add(resolved)
                yield candidate


def read_text(path: Path) -> str | None:
    with path.open("rb") as source:
        prefix = source.read(8192)
        if prefix.startswith((b"\xff\xfe", b"\xfe\xff")):  # UTF-16 text, which holds NUL bytes; the mark is dropped
            return (prefix + source.read()).decode("utf-16", errors="replace")
        if b"\0" in prefix:
            return None
        return (prefix + source.read()).decode("utf-8", errors="surrogateescape")


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        self.print_usage(sys.stderr)
        self.exit(5, f"{self.prog}: error: {message}\n")


def main(argv: list[str] | None = None) -> int:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--all", action="store_true", help="accept multiple matches")
    parser.add_argument("--strict", action="store_true", help="match whitespace exactly")
    parser.add_argument("--json", action="store_true", help="print matches as a JSON list")
    parser.add_argument("--min-length", type=int, default=12, metavar="N",
                        help="require N characters after whitespace normalization (default 12)")
    parser.add_argument("quote", metavar="QUOTE", help="exact text to find")
    parser.add_argument("paths", nargs="+", type=Path, metavar="PATH",
                        help="text files or directories to search recursively")
    args = parser.parse_args(argv)
    # a byte that is not UTF-8, of a name or of the text, is a lone surrogate here, printed as `\udcXX`
    if sys.stdout:  # None when it is closed
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")  # UTF-8 in any locale, as config.py
    if args.min_length < 0:
        parser.error("--min-length requires a nonnegative integer")
    if len(" ".join(args.quote.split())) < args.min_length:
        print(f"find_quote: quote needs at least {args.min_length} characters after "
              "whitespace normalization", file=sys.stderr)
        return 4

    pattern = quote_pattern(args.quote, args.strict)
    matches = []
    try:
        for path in iter_files(args.paths):
            text = read_text(path)
            if text is not None:
                matches.extend(find_matches(path, text, pattern))
    except (OSError, RuntimeError) as error:
        print(f"find_quote: {error}", file=sys.stderr)
        return 5

    if args.json:
        print(json.dumps([asdict(match) for match in matches]))
    else:
        for match in matches:
            location = f"{match.path}:{match.line}"
            if match.end_line != match.line:
                location += f"-{match.end_line}"
            print(f"{location}\t{match.text}")

    if not matches:
        return 2
    if len(matches) > 1 and not args.all:
        print("find_quote: the quote is ambiguous. Lengthen it to get a unique match.",
              file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
