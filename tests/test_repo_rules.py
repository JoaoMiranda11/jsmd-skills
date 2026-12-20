"""Checks the AGENTS.md rules for mode files and the router, so they hold without a reviewer reading for them."""
import re
from pathlib import Path

import pytest

SKILL = Path(__file__).resolve().parents[1] / "skills" / "jsmd"
MODE_FILES = sorted(SKILL.glob("modes/*.md")) + sorted(SKILL.glob("mods/*/modes/*.md"))
ROW = re.compile(r"^\| `([a-z][a-z-]*)` \|", re.MULTILINE)


def lines(path):
    return path.read_text(encoding="utf-8").splitlines()


def frontmatter_description(text):
    block = text.split("---", 2)[1]
    match = re.search(r"^description: >-\n((?:  .*\n?)+)", block, re.MULTILINE)
    assert match, "SKILL.md frontmatter has no folded description"
    return " ".join(part.strip() for part in match.group(1).splitlines())


def table_modes(path):
    return ROW.findall(path.read_text(encoding="utf-8"))


@pytest.mark.parametrize("path", MODE_FILES, ids=lambda p: str(p.relative_to(SKILL)))
def test_mode_file_has_the_agents_md_shape(path):
    text = lines(path)
    assert len(text) <= 120, f"{len(text)} lines, the limit is 120"
    assert text[0] == f"# {path.stem}", "the first line must be '# <mode>'"
    sections = [line for line in text if line.startswith("## ")]
    assert "## Stop when" in sections
    # A mode with verbs has one section per verb instead of `## Steps`.
    verbs = [line for line in sections if line not in ("## Stop when", "## Pitfalls")]
    assert "## Steps" in sections or verbs, "the mode needs '## Steps' or a section per verb"
    assert len(sections) == len(set(sections)), "a section heading appears twice"
    content = [line for line in text if line.strip()]
    for first, second in zip(content, content[1:]):
        assert not (first.startswith("## ") and second.startswith(("## ", "Next:"))), f"empty section: {first}"
    # The `Next:` line may wrap, so check the start of the last paragraph.
    last_paragraph = path.read_text(encoding="utf-8").rstrip().split("\n\n")[-1]
    assert last_paragraph.startswith("Next:"), "the mode must end with a 'Next:' line"


def test_router_table_and_mode_files_match():
    listed = table_modes(SKILL / "SKILL.md")
    assert len(listed) == len(set(listed)), "a mode is listed twice in the router table"
    assert sorted(listed) == sorted(path.stem for path in SKILL.glob("modes/*.md"))


@pytest.mark.parametrize("mod", sorted(p.parent for p in SKILL.glob("mods/*/modes.md")), ids=lambda p: p.name)
def test_mod_table_and_mode_files_match(mod):
    assert sorted(table_modes(mod / "modes.md")) == sorted(path.stem for path in mod.glob("modes/*.md"))


def test_description_fits_and_names_every_mode():
    description = frontmatter_description((SKILL / "SKILL.md").read_text(encoding="utf-8"))
    assert len(description) <= 1024, f"description has {len(description)} characters, the limit is 1024"
    named = re.search(r"Modes: ([a-z, -]+)\.$", description).group(1).split(", ")
    assert sorted(named) == sorted(table_modes(SKILL / "SKILL.md"))
