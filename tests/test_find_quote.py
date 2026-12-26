import json
import os

import pytest

from skills.jsmd.scripts import find_quote


def test_single_match_keeps_indentation_and_blank_first_line(tmp_path):
    path = tmp_path / "source.txt"
    text = "\n    an introductory line\n\t  use the exact wording here\n"
    pattern = find_quote.quote_pattern("use the exact wording here", strict=False)

    assert list(find_quote.find_matches(path, text, pattern)) == [
        find_quote.Match(str(path), 3, 3, 4, "use the exact wording here"),
    ]


def test_a_name_or_a_text_that_is_not_utf8_is_printed_escaped(run_script, tmp_path):
    """SKILLS-76: `UnicodeEncodeError: surrogates not allowed`, but for `--json`."""
    if os.name != "posix" or os.fsdecode(b"\xe9") != "\udce9":
        pytest.skip("needs file names that can hold bytes that are not UTF-8")
    path = tmp_path / os.fsdecode(b"caf\xe9.md")
    try:
        path.write_bytes(b"the caf\xe9 opens at nine\n")
    except OSError as error:
        pytest.skip(f"the file system refused the name: {error}")
    result = run_script("find_quote.py", "opens at nine", path)
    assert (result.returncode, result.stderr) == (0, "")
    assert result.stdout == rf"{tmp_path}/caf\udce9.md:1" + "\topens at nine\n"
    result = run_script("find_quote.py", os.fsdecode(b"the caf\xe9 opens"), path)
    assert (result.returncode, result.stderr) == (0, "")
    assert result.stdout == rf"{tmp_path}/caf\udce9.md:1" + "\t" + r"the caf\udce9 opens" + "\n"


def test_multiline_match_json_uses_original_coordinates(run_script, tmp_path):
    path = tmp_path / "source.txt"
    path.write_bytes(b"\r\n    code preserves\r\n\t  the original lines and columns\r\n")
    quote = "code preserves the original lines and columns"
    result = run_script("find_quote.py", "--json", quote, path)

    assert result.returncode == 0
    assert json.loads(result.stdout) == [{
        "path": str(path), "line": 2, "end_line": 3, "column": 5, "text": quote,
    }]
    plain = run_script("find_quote.py", quote, path)
    assert plain.stdout == f"{path}:2-3\t{quote}\n"


def test_strict_requires_exact_whitespace(run_script, tmp_path):
    path = tmp_path / "source.txt"
    quote = "an exact quote\n    continues here"
    path.write_bytes((quote + "\n").encode())

    assert run_script("find_quote.py", "an exact quote continues here", path).returncode == 0
    assert run_script("find_quote.py", "--strict", "an exact quote continues here", path).returncode == 2
    result = run_script("find_quote.py", "--strict", quote, path)
    assert result.returncode == 0
    assert result.stdout == f"{path}:1-2\tan exact quote continues here\n"


def test_ambiguous_results_include_every_location(run_script, tmp_path):
    quote = "identical text in both places"
    path = tmp_path / "source.txt"
    path.write_text(f"{quote}\n{quote}\n")

    result = run_script("find_quote.py", quote, path)
    assert result.returncode == 3
    assert result.stdout == f"{path}:1\t{quote}\n{path}:2\t{quote}\n"
    assert "ambiguous" in result.stderr
    assert "lengthen" in result.stderr.lower()

    accepted = run_script("find_quote.py", "--all", quote, path)
    assert accepted.returncode == 0
    assert accepted.stdout == result.stdout
    assert not accepted.stderr


def test_overlapping_matches_count_as_ambiguous(run_script, tmp_path):
    path = tmp_path / "source.txt"
    path.write_text("echo echo echo echo")
    result = run_script("find_quote.py", "--json", "echo echo echo", path)

    assert result.returncode == 3
    assert [match["column"] for match in json.loads(result.stdout)] == [1, 6]


def test_not_found_returns_empty_json(run_script, tmp_path):
    path = tmp_path / "source.txt"
    path.write_text("the original passage\n")
    result = run_script("find_quote.py", "--json", "The original passage", path)

    assert result.returncode == 2
    assert json.loads(result.stdout) == []


def test_min_length_after_normalizing_whitespace(run_script, tmp_path):
    path = tmp_path / "source.txt"
    path.write_text("small                quote\n")
    quote = "small                quote"

    assert run_script("find_quote.py", "--strict", quote, path).returncode == 4
    assert run_script("find_quote.py", "--min-length", 11, quote, path).returncode == 0


@pytest.mark.parametrize("quote", ['"quote" — exact punctuation', "“quote” - exact punctuation"])
def test_typographic_punctuation_remains_exact(run_script, tmp_path, quote):
    path = tmp_path / "source.txt"
    path.write_text("“quote” — exact punctuation", encoding="utf-8")

    assert run_script("find_quote.py", quote, path).returncode == 2
    assert run_script("find_quote.py", "“quote” — exact punctuation", path).returncode == 0


def test_search_skips_binary_and_excluded_directories(run_script, tmp_path):
    quote = "a source worth citing"
    path = tmp_path / "visible" / "source.txt"
    path.parent.mkdir()
    path.write_text(quote)
    binary = tmp_path / "binary.dat"
    binary.write_bytes(quote.encode() + b"\0")
    excluded_dirs = []
    for name in (".git", "node_modules", ".private-codex"):
        directory = path.parent / name
        directory.mkdir()
        (directory / "source.txt").write_text(quote)
        excluded_dirs.append(directory)

    result = run_script("find_quote.py", quote, tmp_path, path, binary, *excluded_dirs)

    assert result.returncode == 0
    assert result.stdout == f"{path}:1\t{quote}\n"


def test_preview_is_collapsed_and_truncated(run_script, tmp_path):
    path = tmp_path / "source.txt"
    quote = " ".join(f"word{index}" for index in range(30))
    path.write_text(quote.replace(" ", "\t  "))
    result = run_script("find_quote.py", "--json", quote, path)

    assert result.returncode == 0
    assert json.loads(result.stdout)[0]["text"] == quote[:160]


def test_usage_and_io_errors_return_five(run_script, tmp_path):
    bad_usage = run_script("find_quote.py", "--unknown")
    missing = tmp_path / "missing.txt"
    io_error = run_script("find_quote.py", "a long enough quote", missing)

    assert bad_usage.returncode == io_error.returncode == 5
    assert "usage:" in bad_usage.stderr
    assert str(missing) in io_error.stderr


def test_a_broken_link_inside_a_folder_does_not_stop_the_search(run_script, tmp_path):
    (tmp_path / "doc.txt").write_text("the quoted words\n", encoding="utf-8")
    (tmp_path / "gone.txt").symlink_to(tmp_path / "missing.txt")
    result = run_script("find_quote.py", "the quoted words", tmp_path)
    assert result.returncode == 0 and "doc.txt:1" in result.stdout


@pytest.mark.parametrize("encoding", ["utf-16-le", "utf-16-be"])
def test_a_utf16_file_is_read_by_its_byte_order_mark(run_script, tmp_path, encoding):
    """#147: a UTF-16 file was taken for binary, so its text came back as not found."""
    (tmp_path / "notes.txt").write_bytes("\ufefffirst line\nthe quote we want here\n".encode(encoding))
    result = run_script("find_quote.py", "--json", "the quote we want", tmp_path)
    assert result.returncode == 0, result.stderr
    assert [(m["line"], m["column"]) for m in json.loads(result.stdout)] == [(2, 1)]
