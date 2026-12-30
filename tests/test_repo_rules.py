"""Checks the AGENTS.md rules for mode files and the router, so they hold without a reviewer reading for them."""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from skills.jsmd.scripts import config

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


@pytest.mark.parametrize("path", MODE_FILES, ids=lambda p: str(p.relative_to(SKILL)))
def test_mode_prose_lines_fit_in_120_columns(path):
    wide = [n for n, line in enumerate(lines(path), 1) if len(line) > 120 and not line.lstrip().startswith("|")]
    assert not wide, f"lines over 120 columns: {wide}"


TEMPLATES = sorted(SKILL.glob("templates/**/*.md")) + sorted(SKILL.glob("mods/*/templates/**/*.md"))
# Checklists a mode reads by section, never whole (AGENTS.md); every other template keeps a mode's 120 lines.
LONG_CHECKLISTS = {"templates/security-review.md"}


@pytest.mark.parametrize("path", TEMPLATES, ids=lambda p: str(p.relative_to(SKILL)))
def test_a_template_keeps_the_mode_limits(path):
    text = lines(path)
    if str(path.relative_to(SKILL)) not in LONG_CHECKLISTS:
        assert len(text) <= 120, f"{len(text)} lines, the limit is 120"
    assert not [line for line in text if line.startswith("Next:")], "a template has no `Next:` line"


def test_router_table_and_mode_files_match():
    listed = table_modes(SKILL / "SKILL.md")
    assert len(listed) == len(set(listed)), "a mode is listed twice in the router table"
    assert sorted(listed) == sorted(path.stem for path in SKILL.glob("modes/*.md"))


@pytest.mark.parametrize("mod", sorted(p.parent for p in SKILL.glob("mods/*/modes.md")), ids=lambda p: p.name)
def test_mod_table_and_mode_files_match(mod):
    assert sorted(table_modes(mod / "modes.md")) == sorted(path.stem for path in mod.glob("modes/*.md"))


def test_description_fits_and_names_intents_not_modes():
    description = frontmatter_description((SKILL / "SKILL.md").read_text(encoding="utf-8"))
    assert len(description) <= 1024, f"description has {len(description)} characters, the limit is 1024"
    assert "Modes:" not in description, "the description names intents, not a list of modes"
    assert description.startswith("Use to review a diff or branch")
    for phrase in ("it replaces any other skill for a review (code-review), a PR body (pr), or a skill",
                   "a command with noisy output", "a task or idea for the backlog", "Load it yourself with no argument",
                   "a mode argument comes only from the user typing /jsmd <mode>",
                   "a list of tasks to work through without the user", "watch", "drift", "metrics", "estimate",
                   "retro", "hand off", "triage", "backlog", "settings", "create or edit a skill or prompt",
                   "a topic to learn over many sessions", "another team's request"):
        assert phrase in description, phrase


def test_write_leaves_specs_tickets_and_human_docs_to_other_modes():
    router = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    write_row = re.search(r"^\| `write` \|(.*)$", router, re.MULTILINE).group(1)
    drift_row = re.search(r"^\| `drift` \|(.*)$", router, re.MULTILINE).group(1)
    assert "spec, ticket" not in write_row and "`spec`" in write_row and "`tickets`" in write_row
    assert "spec, ticket" not in lines(SKILL / "modes" / "write.md")[1]
    drift = " ".join((SKILL / "modes" / "drift.md").read_text(encoding="utf-8").split())
    for text in (drift_row, drift):
        assert "new doc goes to `write`" not in text and "new doc: `write`" not in text
        assert "`guide`" in text


def test_a_failure_someone_else_reported_is_routed_by_the_result_asked_for():
    router = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    investigate = re.search(r"^\| `investigate` \|(.*)$", router, re.MULTILINE).group(1).split("|")[1]
    assert "`implement`" in investigate and "`support`" in investigate and "`triage`" in investigate
    joined = " ".join(router.split())
    assert "A failure someone else reported is routed by the result asked for" in joined
    assert "`investigate` does not start by itself when `support` or `triage` fits" in joined
    assert "A request that mixes plain work with a part that asks for a mode's output" in joined
    assert "a mode that merely fits a step of the work does not count" in joined


def test_never_unasked_modes_ask_four_options_on_a_request_to_execute():
    router = " ".join((SKILL / "SKILL.md").read_text(encoding="utf-8").split())
    never = router.split("- **Never unasked:**")[1].split("| Mode |")[0]
    assert "A request asks to execute when it tells the agent to produce, change, send, or run something now" in never
    assert "offering the four options of `templates/router-cases.md` § Four options" in never
    cases = " ".join((SKILL / "templates" / "router-cases.md").read_text(encoding="utf-8").split())
    options = cases.split("## Four options")[1].split("## Roles mod")[0]
    for option in ("type `/jsmd <mode> <args>`", "do it without the mode, as plain work",
                   "delegate it to another agent", "d) cancel", "A plain yes to it picks a)"):
        assert option in options, option
    assert "start no subagent or session" in never and "`conduct.start` lists it" in never
    assert "`conduct.offer: suggest`" in never and "A yes to either is not a start" in never
    assert "`templates/router-cases.md` § Mods and extensions before you pick a mode" in router
    mods = cases.split("## Mods and extensions")[1].split("- A mod or extension mode resolves")[0]
    assert "on a request to execute, ask the four-option question of the never-unasked tier" in mods
    design = " ".join((SKILL.parents[1] / "docs" / "DESIGN.md").read_text(encoding="utf-8").split())
    assert "suggested and never started" not in design and "are only suggested" not in design
    assert design.count("four-option question") >= 2


def test_router_rules_and_unreleased_notes_wrap_at_120():
    router = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    rules = router.split("## Routing", 1)[1].split("\n| Mode |", 1)[0]
    changelog = (SKILL.parents[1] / "CHANGELOG.md").read_text(encoding="utf-8")
    unreleased = changelog.split("## Unreleased", 1)[1].split("\n## ", 1)[0]
    for name, text in (("SKILL.md routing", rules), ("CHANGELOG.md Unreleased", unreleased)):
        long = [line for line in text.splitlines() if len(line) > 120]
        assert not long, f"{name}: {long}"


# What a run loads, in bytes (SKILLS-92). Over a limit: move what only some cases need to a template, with its
# condition left behind, or raise the limit in the same commit and say why there.
ROUTER_BYTES = 19_900  # under the 5,000 tokens the Agent Skills specification recommends, at four bytes each
MOD_BYTES = {"gamedev": 2000, "remote": 1800, "roles": 4400, "taskdocs": 2800}  # what each adds to `config.py modes`
COMMAND_TABLE_BYTES = 4900  # `config.py commands`
MODE_BYTES = {
    "backlog": 7800, "brainstorm": 4000, "brief": 3300, "cite": 2400, "comms": 10200, "compact": 3500, "config":
    9500, "drift": 4400, "estimate": 2800, "explain": 1900, "focus": 4400, "go-on": 10500, "grill": 6000,
    "guide": 2800, "handoff": 2400, "implement": 8200, "investigate": 3400, "lead": 9600, "lean": 3500,
    "memory": 5100, "metrics": 4000, "minutes": 3700, "overview": 3900, "pr": 4600, "quiet": 1100, "retro":
    2600, "review": 9600, "routine": 8900, "spec": 2400, "support": 5000, "teach": 1700, "tickets": 5200,
    "todo": 7600, "triage": 2400, "validate": 4800, "watch": 5700, "wayfind": 1900, "write": 2400, "perf": 3200,
    "playtest": 2900, "orchestrate": 7700, "taskdocs": 7000,
}


def test_the_router_stays_under_its_byte_budget():
    size = len((SKILL / "SKILL.md").read_bytes())
    assert size <= ROUTER_BYTES, f"SKILL.md has {size} bytes, the budget is {ROUTER_BYTES}"


@pytest.mark.parametrize("path", MODE_FILES, ids=lambda p: str(p.relative_to(SKILL)))
def test_a_mode_file_stays_under_its_byte_budget(path):
    assert path.stem in MODE_BYTES, f"give {path.stem} a budget in MODE_BYTES, a little above its size"
    size = len(path.read_bytes())
    assert size <= MODE_BYTES[path.stem], f"{size} bytes, the budget is {MODE_BYTES[path.stem]}"


def printed_bytes(run_script, tmp_path, command, mods):
    """The size of what config.py prints with these mods on, whatever the folder this checkout is in."""
    settings = tmp_path / "config.json"
    settings.write_text(json.dumps({"version": 1, "mods": {name: {} for name in mods}}), encoding="utf-8")
    result = run_script("config.py", "--file", settings, command, "--cwd", tmp_path)
    assert result.returncode == 0, result.stderr
    return len(result.stdout.replace(str(SKILL), "<skill>").replace(str(tmp_path), "<cwd>").encode("utf-8"))


def test_config_modes_output_stays_under_its_byte_budget(run_script, tmp_path, monkeypatch):
    monkeypatch.setenv("JSMD_REMOTE", "1")  # `remote` prints only in a Remote Control session
    assert set(MOD_BYTES) == {path.name for path in (SKILL / "mods").iterdir() if path.is_dir()}
    assert printed_bytes(run_script, tmp_path, "modes", []) == 0
    for mod, budget in MOD_BYTES.items():
        size = printed_bytes(run_script, tmp_path, "modes", [mod])
        assert size <= budget, f"{mod}: {size} bytes, the budget is {budget}"
    everything = printed_bytes(run_script, tmp_path, "modes", MOD_BYTES)
    assert everything <= sum(MOD_BYTES.values()), everything


def test_the_command_table_stays_under_its_byte_budget(run_script, tmp_path):
    size = printed_bytes(run_script, tmp_path, "commands", [])
    assert size <= COMMAND_TABLE_BYTES, f"{size} bytes, the budget is {COMMAND_TABLE_BYTES}"


COMMANDS = SKILL / "templates" / "commands.md"
# The only verb sections that are not verbs of their row: review.md's `## security-review` is invoked as `/jsmd review security`, and
# routine's `week` is a section `start` runs, not a command.
VERB_MAP = {"security-review": "security"}
INTERNAL_SECTIONS = {"week"}
GROUP_LABELS = ["Decide", "Build", "Run without me", "Deliver", "The day and the queues", "Keep context",
                "Talk to people", "Read and learn", "Set up"]


def row_verbs(command, mode):
    """The verbs in a Command cell: the word after `/jsmd <mode> ` in the first token and the first word of each
    later token (after a leading `<mode> `), skipping placeholders, brackets, and numbers."""
    verbs = set()
    for token in re.findall(r"`([^`]*)`", command):
        for prefix in (f"/jsmd {mode}", mode):
            if token == prefix or token.startswith(prefix + " "):
                token = token.removeprefix(prefix).strip()
                break
        match = re.match(r"[a-z][a-z-]*\b(?![<\[])", token)
        if match:
            verbs.add(match.group(0))
    return verbs


def command_rows(text):
    """{mode: (group, verbs, starts)} for each table row whose Command cell starts with `/jsmd <mode>`, with the
    group carried down from the last bold label, plus the commands of the rows that name no mode."""
    rows, others, group = {}, [], None
    for line in text.splitlines():
        if not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if len(cells) != 4:
            continue
        label = re.match(r"\*\*(.+)\*\*$", cells[0])
        group = label.group(1) if label else group
        mode = re.match(r"`/jsmd ([a-z][a-z-]*)\b", cells[1])
        if mode:
            assert mode.group(1) not in rows, f"{mode.group(1)} has two rows"
            rows[mode.group(1)] = (group, row_verbs(cells[1], mode.group(1)), cells[3])
        elif cells[1].startswith("`/jsmd`"):
            others.append(cells[1])
    return rows, others


def mode_files():
    return {path.stem: path for path in MODE_FILES}


def file_verbs(path):
    verbs = config.mode_verbs(path.read_text(encoding="utf-8"), path.stem)
    return {VERB_MAP.get(verb, verb) for verb in verbs} - INTERNAL_SECTIONS


def test_the_command_table_has_one_row_per_mode_and_only_the_help_row_besides():
    rows, others = command_rows(COMMANDS.read_text(encoding="utf-8"))
    assert sorted(rows) == sorted(mode_files()), (set(rows) ^ set(mode_files()))
    assert others == ["`/jsmd` · `/jsmd help`"]


def test_a_row_for_a_mode_that_does_not_exist_fails_the_comparison():
    text = COMMANDS.read_text(encoding="utf-8") + "| | `/jsmd ghost` | Nothing | asks |\n"
    rows, _ = command_rows(text)
    assert "ghost" in rows and sorted(rows) != sorted(mode_files())


def test_a_mode_named_only_in_prose_or_another_rows_cell_is_not_a_row():
    text = "| When | Command | What | Starts |\n|---|---|---|---|\n| **G** | `/jsmd a` | uses `/jsmd b` | asks |\n"
    rows, _ = command_rows("Run `/jsmd c` first.\n\n" + text)
    assert list(rows) == ["a"]


def test_a_row_names_each_verb_of_its_file_and_no_other():
    rows, _ = command_rows(COMMANDS.read_text(encoding="utf-8"))
    for mode, path in mode_files().items():
        assert rows[mode][1] == file_verbs(path), (mode, rows[mode][1] ^ file_verbs(path))


def test_the_routine_row_lists_its_verbs_and_not_the_internal_week_section():
    rows, _ = command_rows(COMMANDS.read_text(encoding="utf-8"))
    assert {"start", "end", "standup"} <= rows["routine"][1] and "week" not in rows["routine"][1]


def test_row_verbs_reads_the_first_token_and_the_later_ones():
    assert row_verbs("`/jsmd review [1-5]` · `review panel` · `review post`", "review") == {"panel", "post"}
    assert row_verbs("`/jsmd go-on start` · `status` · `close <slug>`", "go-on") == {"start", "status", "close"}
    assert row_verbs("`/jsmd orchestrate` · `<item>` · `go <item> ...` · `end`", "orchestrate") == {"go", "end"}


def test_starts_agrees_with_the_router_tiers(tiers):
    _, built_in, starts, never = tiers
    starts.discard("conduct.start")
    rows, _ = command_rows(COMMANDS.read_text(encoding="utf-8"))
    for mode, (_, _, how) in rows.items():
        expected = "itself" if mode in starts else "you" if mode in never or mode not in built_in else "asks"
        assert how == expected, f"{mode}: the table says {how}, the router says {expected}"


ROOT = SKILL.parents[1]
SCRIPTS = [path for path in (*sorted(SKILL.rglob("*.py")), ROOT / "evals/run.py")
           if "__main__" in path.read_text(encoding="utf-8")]


def optimised(path, *args, level, **env):
    """PYTHONOPTIMIZE=2 is `python3 -OO`, for the script and every script it starts."""
    return subprocess.run([sys.executable, str(path), *args], capture_output=True, encoding="utf-8", timeout=20,
                          env={**os.environ, "PYTHONOPTIMIZE": level, "COLUMNS": "80", **env})


@pytest.mark.parametrize("path", SCRIPTS, ids=lambda p: str(p.relative_to(ROOT)))
def test_a_script_prints_the_same_help_with_docstrings_stripped(path):
    """SKILLS-68: `-OO` drops a module's docstring, and a script that built its help from it did not start."""
    plain, stripped = (optimised(path, "--help", level=level) for level in ("", "2"))
    assert plain.returncode == 0 and len(plain.stdout) > 200, plain.stderr
    assert (stripped.returncode, stripped.stdout) == (0, plain.stdout), stripped.stderr


@pytest.mark.parametrize("path, args", [("scripts/config.py", ["modes"]), ("scripts/go_on.py", ["start", "--help"]),
                                        ("mods/roles/scripts/roles.py", ["check"])])
def test_a_command_answers_the_same_with_docstrings_stripped(tmp_path, path, args):
    settings = tmp_path / "config.json"
    settings.write_text('{"version": 1, "mods": {"roles": {}}}', encoding="utf-8")
    plain, stripped = (optimised(SKILL / path, *args, level=level, JSMD_CONFIG=str(settings)) for level in ("", "2"))
    assert plain.returncode == 0 and plain.stdout, plain.stderr
    assert (stripped.returncode, stripped.stdout) == (0, plain.stdout), stripped.stderr


def test_the_command_groups_are_the_nine_labels_in_order():
    assert config.command_groups() == GROUP_LABELS


def test_the_roles_row_sits_in_run_without_me_and_team_has_none():
    rows, _ = command_rows(COMMANDS.read_text(encoding="utf-8"))
    assert rows["orchestrate"][0] == "Run without me" and "team" not in rows


def table_block(path):
    """From the `| When | Command |` header to the table's last line."""
    lines = path.read_text(encoding="utf-8").splitlines()
    start = next(n for n, line in enumerate(lines) if line.startswith("| When | Command |"))
    end = start
    while end + 1 < len(lines) and lines[end + 1].startswith("|"):
        end += 1
    return lines[start:end + 1]


def test_the_readme_holds_the_same_command_table_as_the_template():
    assert table_block(SKILL.parents[1] / "README.md") == table_block(COMMANDS)
    legend = COMMANDS.read_text(encoding="utf-8").split("\n\n")[0]
    assert legend in (SKILL.parents[1] / "README.md").read_text(encoding="utf-8")


@pytest.mark.skipif(os.name != "posix", reason="runs the README's POSIX commands")
def test_the_readme_install_commands_work_with_an_empty_home(tmp_path):
    repo = SKILL.parents[1]
    block = (repo / "README.md").read_text(encoding="utf-8").split("## Install", 1)[1].split("```bash\n", 1)[1]
    commands = [line for line in block.split("```", 1)[0].splitlines() if not line.startswith("git clone ")]
    assert len(commands) == 2
    home, here = tmp_path / "home", tmp_path / "here"
    home.mkdir()
    here.mkdir()
    (here / "jsmd-skills").symlink_to(repo)
    for command in commands:
        result = subprocess.run(command, shell=True, cwd=here, env={**os.environ, "HOME": str(home)},
                                capture_output=True, text=True)
        assert result.returncode == 0, result.stderr
    for agent in (".claude", ".agents"):
        assert (home / agent / "skills" / "jsmd" / "SKILL.md").is_file()


@pytest.mark.parametrize("path", sorted((SKILL.parents[1] / ".github" / "workflows").glob("*.yml")), ids=lambda p: p.name)
def test_every_action_of_a_workflow_is_pinned_to_a_commit(path):
    """#147: release.yml, which may write to the repo, ran actions/checkout by a tag that can move. The other
    workflows already pass on main; the release.yml case is the one that failed."""
    used = re.findall(r"^\s*(?:-\s+)?uses:\s*(\S+)", path.read_text(encoding="utf-8"), re.MULTILINE)
    assert [u for u in used if not re.fullmatch(r"[\w.-]+/[\w./-]+@[0-9a-f]{40}", u)] == []
