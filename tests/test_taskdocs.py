import json
import os
from pathlib import Path
import re
import subprocess
import sys

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "skills" / "jsmd" / "mods" / "taskdocs" / "scripts" / "taskdocs.py"


@pytest.fixture
def td(tmp_path):
    settings = tmp_path / "config.json"
    settings.write_text(json.dumps({"version": 1, "mods": {"taskdocs": {"settings": {
        "dir": str(tmp_path / "docs"), "slug_words": 3}}}}), encoding="utf-8")

    def run(*args):
        return subprocess.run([sys.executable, str(SCRIPT), *map(str, args)], capture_output=True,
                              encoding="utf-8", env={**os.environ, "JSMD_CONFIG": str(settings)}, timeout=10)
    run.root = tmp_path / "docs"
    return run


def test_init_builds_the_epic_and_item_folders(td):
    result = td("init", "ABC-12", "--title", "Ação de pagar à vista", "--epic", "ABC-1", "--epic-title",
                "Checkout rework", "--link", "https://tracker.example/ABC-12")
    assert result.returncode == 0, result.stderr
    folder = td.root / "ABC-1-checkout-rework" / "ABC-12-acao-de-pagar"
    assert json.loads(result.stdout)["dir"] == str(folder)
    assert sorted(p.name for p in folder.iterdir()) == ["resume.md", "scope.md", "timeline.md"]
    assert "https://tracker.example/ABC-12" in (folder / "scope.md").read_text(encoding="utf-8")
    assert "folder created" in (folder / "timeline.md").read_text(encoding="utf-8")
    epic = (folder.parent / "epic.md").read_text(encoding="utf-8")
    assert epic.startswith("# ABC-1: Checkout rework")
    assert "| [ABC-12](ABC-12-acao-de-pagar/resume.md) | Ação de pagar à vista | started |" in epic


def test_a_second_item_joins_the_existing_epic_and_init_never_overwrites(td):
    td("init", "ABC-12", "--title", "One", "--epic", "ABC-1", "--epic-title", "Rework")
    assert td("init", "ABC-13", "--title", "Two", "--epic", "ABC-1").returncode == 0
    assert sorted(p.name for p in td.root.iterdir()) == ["ABC-1-rework"]
    again = td("init", "abc-12", "--title", "Other")
    assert again.returncode == 1 and "already has a folder" in again.stderr


def test_an_item_without_epic_goes_to_the_no_epic_folder(td):
    td("init", "ABC-9", "--title", "Loose end")
    assert (td.root / "_no-epic" / "ABC-9-loose-end" / "scope.md").is_file()
    assert "items without an epic" in (td.root / "_no-epic" / "epic.md").read_text(encoding="utf-8")


def test_init_refuses_an_id_ending_in_a_newline(td):
    result = td("init", "ABC-1\n", "--title", "One")
    assert result.returncode == 1 and "not an item id" in result.stderr


def test_log_appends_one_stamped_line(td):
    td("init", "ABC-12", "--title", "One")
    result = td("log", "ABC-12", "PR opened", "--source", "https://git.example/pr/3")
    assert re.fullmatch(r"- \d{4}-\d\d-\d\d \d\d:\d\d · PR opened · https://git.example/pr/3\n", result.stdout)
    lines = (td.root / "_no-epic" / "ABC-12-one" / "timeline.md").read_text(encoding="utf-8").splitlines()
    assert lines[-1] == result.stdout.strip() and "folder created" in lines[-2]
    assert td("log", "ABC-12", "two\nlines").returncode == 1


def test_plan_versions_start_at_one_and_bump(td):
    td("init", "ABC-12", "--title", "One")
    versions = [json.loads(td("plan", "ABC-12", "--bump", bump).stdout)
                for bump in ("minor", "patch", "minor", "major")]
    assert [v["version"] for v in versions] == ["1.0.0", "1.0.1", "1.1.0", "2.0.0"]
    assert versions[0]["previous"] is None and versions[3]["previous"].endswith("plan-v1.1.0.md")
    text = Path(versions[1]["path"]).read_text(encoding="utf-8")
    assert "Previous: plan-v1.0.0.md · Bump: patch" in text
    where = json.loads(td("where", "ABC-12").stdout)
    assert where["latest_plan"].endswith("plan-v2.0.0.md") and len(where["plans"]) == 4


def test_where_and_list(td):
    missing = td("where", "ABC-12")
    assert missing.returncode == 0 and json.loads(missing.stdout) == {"dir": None, "create": False, "older": []}
    assert td("log", "ABC-12", "started").returncode == 1
    td("init", "ABC-12", "--title", "One", "--epic", "ABC-1")
    td("log", "ABC-12", "started")
    rows = json.loads(td("list").stdout)
    assert [(r["epic"], r["item"]) for r in rows] == [("ABC-1", "ABC-12-one")]
    assert rows[0]["last_event"].endswith("· started")
    assert json.loads(td("list", "--epic", "ABC-2").stdout) == []


def test_defaults_without_settings(tmp_path):
    result = subprocess.run([sys.executable, str(SCRIPT), "--dir", tmp_path / "d", "init", "X-1", "--title", "T"],
                            capture_output=True, encoding="utf-8", timeout=10,
                            env={**os.environ, "JSMD_CONFIG": str(tmp_path / "missing.json")})
    assert result.returncode == 0, result.stderr
    assert (tmp_path / "d" / "_no-epic" / "X-1-t" / "resume.md").is_file()


def test_invalid_settings_stop_instead_of_falling_back(tmp_path):
    settings = tmp_path / "config.json"
    settings.write_text(json.dumps({"version": 1, "mods": {"taskdocs": {"settings": {"dir": 3}}}}), encoding="utf-8")
    result = subprocess.run([sys.executable, str(SCRIPT), "list"], capture_output=True, encoding="utf-8",
                            timeout=10, env={**os.environ, "JSMD_CONFIG": str(settings)})
    assert result.returncode == 1 and "could not be read" in result.stderr


def older_run(tmp_path, older, auto=False):
    settings = tmp_path / "config.json"
    settings.write_text(json.dumps({"version": 1, "mods": {"taskdocs": {"settings": {
        "dir": str(tmp_path / "docs"), "auto": auto, "older": older}}}}), encoding="utf-8")

    def run(*args):
        return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, encoding="utf-8",
                              env={**os.environ, "JSMD_CONFIG": str(settings)}, timeout=10)
    return run


def test_where_lists_older_notes_and_says_when_to_create(tmp_path):
    notes = tmp_path / "notes"
    (notes / "history" / "ABC-12-old plan").mkdir(parents=True)
    (notes / "abc-12.md").write_text("hold: only after the call", encoding="utf-8")
    (notes / "abc-12.summary.md").write_text("x", encoding="utf-8")
    (notes / "abc-123.md").write_text("another item", encoding="utf-8")
    run = older_run(tmp_path, [str(notes / "{id}.md"), str(notes / "{id}.*.md"), str(notes / "history" / "{id}-*"),
                               str(notes / "{id}.md"), str(notes / "missing" / "{id}.md")], auto=True)
    found = json.loads(run("where", "ABC-12").stdout)
    assert found["dir"] is None and found["create"] is True
    assert found["older"] == [str(notes / "abc-12.md"), str(notes / "abc-12.summary.md"),
                              str(notes / "history" / "ABC-12-old plan")]
    assert json.loads(run("where", "abc-12").stdout)["older"] == found["older"]
    assert run("init", "ABC-12", "--title", "One").returncode == 0
    after = json.loads(run("where", "ABC-12").stdout)
    assert after["dir"].endswith("ABC-12-one") and "create" not in after and after["older"] == found["older"]
    assert json.loads(run("where", "owner/repo#12").stdout)["older"] == []


@pytest.mark.parametrize("older", ["~/notes", ["~/notes/shared.md"], ["notes/{id}.md"], [3], [""]])
def test_older_must_be_a_list_of_rooted_patterns_that_hold_the_id(tmp_path, older):
    result = older_run(tmp_path, older)("where", "X-1")
    assert result.returncode != 0 and "older" in result.stderr


def test_auto_is_checked_by_the_schema(tmp_path):
    settings = tmp_path / "config.json"
    settings.write_text(json.dumps({"version": 1, "mods": {"taskdocs": {"settings": {"auto": "yes"}}}}),
                        encoding="utf-8")
    result = subprocess.run([sys.executable, str(SCRIPT), "where", "X-1"], capture_output=True, encoding="utf-8",
                            env={**os.environ, "JSMD_CONFIG": str(settings)}, timeout=10)
    assert result.returncode != 0 and "auto" in result.stderr
