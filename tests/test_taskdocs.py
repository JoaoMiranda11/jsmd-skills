import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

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
    assert sorted(p.name for p in folder.iterdir() if p.is_file()) == [".id", "resume.md", "scope.md", "timeline.md"]
    assert (folder / ".id").read_text(encoding="utf-8") == "ABC-12\n"
    assert sorted(p.name for p in folder.iterdir() if p.is_dir()) == ["drafts", "evidence"], "a write there works"
    assert "https://tracker.example/ABC-12" in (folder / "scope.md").read_text(encoding="utf-8")
    assert "folder created" in (folder / "timeline.md").read_text(encoding="utf-8")
    epic = (folder.parent / "epic.md").read_text(encoding="utf-8")
    assert epic.startswith("# ABC-1: Checkout rework")
    assert "| [ABC-12](ABC-12-acao-de-pagar/resume.md) | Ação de pagar à vista | started |" in epic


def test_where_gives_an_older_folder_its_evidence_and_drafts(td):
    """A folder made before init created them: `where` prints both paths, so a write to one must not fail."""
    made = json.loads(td("init", "ABC-12", "--title", "One").stdout)
    for name in ("evidence", "drafts"):
        Path(made[name]).rmdir()
    found = json.loads(td("where", "ABC-12").stdout)
    assert Path(found["evidence"]).is_dir() and Path(found["drafts"]).is_dir()
    assert json.loads(td("where", "ABC-99").stdout)["dir"] is None and not list(td.root.glob("*/ABC-99*"))


def test_where_read_only_creates_nothing(td):
    """overview reads an item with --read-only: a read must leave the folder as it found it."""
    made = json.loads(td("init", "ABC-12", "--title", "One").stdout)
    for name in ("evidence", "drafts"):
        Path(made[name]).rmdir()
    found = json.loads(td("where", "ABC-12", "--read-only").stdout)
    assert found["dir"] == made["dir"]
    assert not Path(found["evidence"]).exists() and not Path(found["drafts"]).exists()


@pytest.mark.skipif(os.name != "posix" or os.geteuid() == 0, reason="needs a folder the user cannot write to")
def test_where_still_answers_for_a_folder_it_cannot_write_to(td):
    made = json.loads(td("init", "ABC-12", "--title", "One").stdout)
    for name in ("evidence", "drafts"):
        Path(made[name]).rmdir()
    os.chmod(made["dir"], 0o555)
    try:
        result = td("where", "ABC-12")
    finally:
        os.chmod(made["dir"], 0o755)
    assert result.returncode == 0 and json.loads(result.stdout)["dir"] == made["dir"]
    assert not Path(made["evidence"]).exists()


def test_a_second_item_joins_the_existing_epic_and_init_never_overwrites(td):
    td("init", "ABC-12", "--title", "One", "--epic", "ABC-1", "--epic-title", "Rework")
    assert td("init", "ABC-13", "--title", "Two", "--epic", "ABC-1").returncode == 0
    assert sorted(p.name for p in td.root.iterdir() if p.is_dir()) == ["ABC-1-rework"]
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
    assert found["older"] == [{"path": str(path), "state": "new"} for path in (
        notes / "abc-12.md", notes / "abc-12.summary.md", notes / "history" / "ABC-12-old plan")]
    assert json.loads(run("where", "abc-12").stdout)["older"] == found["older"]
    assert run("init", "ABC-12", "--title", "One").returncode == 0
    after = json.loads(run("where", "ABC-12").stdout)
    assert after["dir"].endswith("ABC-12-one") and "create" not in after and after["older"] == found["older"]
    assert json.loads(run("where", "owner/repo#12").stdout)["older"] == []


def test_each_older_note_is_read_until_the_scope_cites_it_and_again_when_it_changes(tmp_path):
    notes = tmp_path / "notes"
    (notes / "history" / "ABC-12-plan").mkdir(parents=True)
    state, inside = notes / "abc-12.md", notes / "history" / "ABC-12-plan" / "v1.md"
    for path in (state, inside):
        path.write_text("hold: only after the call", encoding="utf-8")
    run = older_run(tmp_path, [str(notes / "{id}.md"), str(notes / "history" / "{id}-*")])
    scope = Path(json.loads(run("init", "ABC-12", "--title", "One").stdout)["files"]["scope.md"])

    def states():
        return [note["state"] for note in json.loads(run("where", "ABC-12").stdout)["older"]]

    def stamp(path, seconds):
        os.utime(path, (time.time() + seconds,) * 2)

    assert states() == ["new", "new"]
    scope.write_text(scope.read_text(encoding="utf-8") + f"\n| hold | {state}:1 |\n", encoding="utf-8")
    stamp(state, -60)
    assert states() == ["in scope", "new"], "one citation settles that note only"
    scope.write_text(scope.read_text(encoding="utf-8") + f"| plan | {inside.parent} |\n", encoding="utf-8")
    stamp(inside, -60)
    stamp(inside.parent, -60)
    assert states() == ["in scope", "in scope"]
    stamp(inside, 60)
    assert states() == ["in scope", "changed"], "a file changed inside a cited folder"
    stamp(state, 60)
    assert states() == ["changed", "changed"]
    stamp(scope, 120)
    assert states() == ["in scope", "in scope"], "the scope written again is newer"


def test_a_file_inside_an_older_folder_does_not_settle_the_folder(tmp_path):
    folder = tmp_path / "notes" / "ABC-12-plan"
    folder.mkdir(parents=True)
    (folder / "a.md").write_text("x", encoding="utf-8")
    run = older_run(tmp_path, [str(tmp_path / "notes" / "{id}-*")])
    scope = Path(json.loads(run("init", "ABC-12", "--title", "One").stdout)["files"]["scope.md"])
    for cited in (f"`{folder}/a.md:1`", f"| plan | {folder}/a.md:1 |"):
        scope.write_text(cited, encoding="utf-8")
        for path in (folder, folder / "a.md"):
            os.utime(path, (time.time() - 60,) * 2)
        os.utime(scope, (time.time() + 60,) * 2)
        assert json.loads(run("where", "ABC-12").stdout)["older"] == [{"path": str(folder), "state": "new"}], cited


def test_a_folder_cited_with_tilde_settles_it(tmp_path):
    folder = tmp_path / "notes" / "ABC-12-plan"
    folder.mkdir(parents=True)
    (folder / "a.md").write_text("x", encoding="utf-8")
    settings = tmp_path / "config.json"
    settings.write_text(json.dumps({"version": 1, "mods": {"taskdocs": {"settings": {
        "dir": str(tmp_path / "docs"), "older": ["~/notes/{id}-*"]}}}}), encoding="utf-8")

    def run(*args):
        return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, encoding="utf-8",
                              env={**os.environ, "JSMD_CONFIG": str(settings), "HOME": str(tmp_path)}, timeout=10)
    scope = Path(json.loads(run("init", "ABC-12", "--title", "One").stdout)["files"]["scope.md"])
    scope.write_text("| plan | ~/notes/ABC-12-plan |", encoding="utf-8")
    for path in (folder, folder / "a.md"):
        os.utime(path, (time.time() - 60,) * 2)
    os.utime(scope, (time.time() + 60,) * 2)
    assert json.loads(run("where", "ABC-12").stdout)["older"] == [{"path": str(folder), "state": "in scope"}]
    os.utime(folder / "a.md", (time.time() + 120,) * 2)
    assert json.loads(run("where", "ABC-12").stdout)["older"] == [{"path": str(folder), "state": "changed"}]


def test_a_citation_of_a_longer_or_nested_path_does_not_settle_a_note(tmp_path):
    notes = tmp_path / "notes"
    for name in ("ABC-12-plan", "ABC-12-plan-v2"):
        (notes / name).mkdir(parents=True)
    for name in ("abc-12.md", "abc-12.md.bak", "abc-12.txt"):
        (notes / name).write_text("x", encoding="utf-8")
    run = older_run(tmp_path, [str(notes / "{id}-*"), str(notes / "{id}.*")])
    scope = Path(json.loads(run("init", "ABC-12", "--title", "One").stdout)["files"]["scope.md"])

    def settled(cited):
        scope.write_text(cited, encoding="utf-8")
        os.utime(scope, (time.time() + 60,) * 2)
        found = json.loads(run("where", "ABC-12").stdout)["older"]
        return [Path(note["path"]).name for note in found if note["state"] == "in scope"]

    assert settled(f"| hold | {notes}/ABC-12-plan-v2/a.md:3 |") == [], "a file inside does not cite the folder"
    assert settled(f"see `{notes}/abc-12.md.bak`") == ["abc-12.md.bak"]
    assert settled(f"copy at /backup{notes}/abc-12.md") == []
    assert settled(f"read `{notes}/abc-12.md`, ({notes}/abc-12.txt) and {notes}/ABC-12-plan.") == [
        "ABC-12-plan", "abc-12.md", "abc-12.txt"]


def test_where_survives_a_broken_link_inside_a_cited_folder(tmp_path):
    folder = tmp_path / "notes" / "ABC-12-plan"
    folder.mkdir(parents=True)
    (folder / "gone.md").symlink_to(folder / "missing.md")
    run = older_run(tmp_path, [str(tmp_path / "notes" / "{id}-*")])
    scope = Path(json.loads(run("init", "ABC-12", "--title", "One").stdout)["files"]["scope.md"])
    scope.write_text(f"| plan | {folder} |", encoding="utf-8")
    os.utime(scope, (time.time() + 60,) * 2)
    result = run("where", "ABC-12")
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["older"] == [{"path": str(folder), "state": "in scope"}]


def test_inits_started_together_keep_every_row_and_never_crash(tmp_path):
    run = older_run(tmp_path, [])
    items = [f"ABC-{n}" for n in range(10, 16)] + ["ABC-10", "ABC-10"]
    settings = {**os.environ, "JSMD_CONFIG": str(tmp_path / "config.json")}
    started = [subprocess.Popen([sys.executable, str(SCRIPT), "init", item, "--title", "One", "--epic", "ABC-1"],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8", env=settings)
               for item in items]
    results = [(process.wait(timeout=60), process.communicate()[1]) for process in started]
    assert sorted(code for code, _ in results) == [0] * 6 + [1] * 2, results
    assert all("already has a folder" in error for code, error in results if code), results
    rows = (tmp_path / "docs" / "ABC-1" / "epic.md").read_text(encoding="utf-8")
    assert all(rows.count(f"| [ABC-{n}](") == 1 for n in range(10, 16)), rows
    assert run("init", "ABC-16", "--title", "One").returncode == 0, "the lock is released"


def load_taskdocs():
    import importlib.util
    spec = importlib.util.spec_from_file_location("taskdocs_mod", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_init_waits_thirty_seconds_for_the_lock():
    assert load_taskdocs().LOCK_WAIT == 30


@pytest.mark.skipif(os.name != "posix", reason="holds the lock with fcntl")
def test_init_gives_up_when_another_init_holds_the_lock(tmp_path, monkeypatch, capsys):
    import fcntl
    import threading
    taskdocs = load_taskdocs()
    monkeypatch.setattr(taskdocs, "LOCK_WAIT", 0.3)
    monkeypatch.setenv("JSMD_CONFIG", str(tmp_path / "missing.json"))
    root = tmp_path / "docs"
    root.mkdir()
    result = {}
    with (root / ".init.lock").open("a") as holder:
        fcntl.flock(holder, fcntl.LOCK_EX)
        started = time.monotonic()
        waiting = threading.Thread(target=lambda: result.update(rc=taskdocs.main(
            ["--dir", str(root), "init", "ABC-12", "--title", "One", "--epic", "ABC-1"])), daemon=True)
        waiting.start()
        waiting.join(10)
        elapsed = time.monotonic() - started
        assert not waiting.is_alive(), "init still waits for the lock"
    assert result["rc"] == 1 and elapsed >= 0.3
    error = capsys.readouterr().err
    assert "another taskdocs.py init" in error and "0.3 s" in error, error
    assert not list(root.glob("**/ABC-12*")) and not list(root.glob("**/epic.md"))


@pytest.mark.skipif(os.name != "posix", reason="holds the lock with fcntl")
def test_init_waits_for_a_lock_freed_before_the_deadline(tmp_path):
    root = tmp_path / "docs"
    root.mkdir()
    holder = subprocess.Popen([sys.executable, "-c", (
        "import fcntl, sys, time\n"
        "handle = open(sys.argv[1], 'a')\n"
        "fcntl.flock(handle, fcntl.LOCK_EX)\n"
        "print('held', flush=True)\n"
        "time.sleep(1)\n"), str(root / ".init.lock")], stdout=subprocess.PIPE, encoding="utf-8")
    try:
        assert holder.stdout.readline().strip() == "held"
        result = subprocess.run([sys.executable, str(SCRIPT), "--dir", str(root), "init", "ABC-12", "--title", "One",
                                 "--epic", "ABC-1"], capture_output=True, encoding="utf-8", timeout=20,
                                env={**os.environ, "JSMD_CONFIG": str(tmp_path / "missing.json")})
    finally:
        holder.wait(timeout=10)
    assert result.returncode == 0, result.stderr
    assert (root / "ABC-1" / "ABC-12-one").is_dir()
    assert "| [ABC-12](" in (root / "ABC-1" / "epic.md").read_text(encoding="utf-8")


def test_init_goes_on_where_the_filesystem_cannot_lock(tmp_path, monkeypatch):
    import errno
    from types import SimpleNamespace
    taskdocs = load_taskdocs()

    def refuse(handle, operation):
        raise OSError(errno.ENOLCK, "No locks available")
    monkeypatch.setattr(taskdocs, "fcntl", SimpleNamespace(LOCK_EX=2, LOCK_NB=4, LOCK_UN=8, flock=refuse))
    monkeypatch.setattr(taskdocs, "msvcrt", None, raising=False)
    monkeypatch.setenv("JSMD_CONFIG", str(tmp_path / "missing.json"))
    root = tmp_path / "docs"
    assert taskdocs.main(["--dir", str(root), "init", "ABC-12", "--title", "One"]) == 0
    assert (root / "_no-epic" / "ABC-12-one" / "scope.md").is_file()


FAKE_MSVCRT = """
import errno, fcntl, runpy, subprocess, sys, types  # subprocess picks Windows when msvcrt imports
calls = sys.argv.pop(1)
def locking(fd, mode, size):
    if mode == msvcrt.LK_UNLCK:
        fcntl.flock(fd, fcntl.LOCK_UN)
        return
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise OSError(errno.EACCES, "busy") from None
    with open(calls, "a") as handle:
        handle.write("locked\\n")
msvcrt = types.SimpleNamespace(LK_NBLCK=2, LK_UNLCK=0, locking=locking)
sys.modules["msvcrt"] = msvcrt
sys.modules["fcntl"] = None
sys.argv[0] = sys.argv.pop(1)
runpy.run_path(sys.argv[0], run_name="__main__")
"""


@pytest.mark.skipif(os.name != "posix", reason="backs the fake msvcrt with fcntl")
def test_inits_lock_with_msvcrt_where_there_is_no_fcntl(tmp_path):
    wrapper, calls = tmp_path / "no_fcntl.py", tmp_path / "calls"
    wrapper.write_text(FAKE_MSVCRT, encoding="utf-8")
    env = {**os.environ, "JSMD_CONFIG": str(tmp_path / "missing.json")}
    started = [subprocess.Popen([sys.executable, str(wrapper), str(calls), str(SCRIPT), "--dir", str(tmp_path / "docs"),
                                 "init", f"ABC-{n}", "--title", "One", "--epic", "ABC-1"],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8", env=env)
               for n in range(10, 16)]
    results = [(process.wait(timeout=60), process.communicate()[1]) for process in started]
    assert [code for code, _ in results] == [0] * 6, results
    rows = (tmp_path / "docs" / "ABC-1" / "epic.md").read_text(encoding="utf-8")
    assert all(rows.count(f"| [ABC-{n}](") == 1 for n in range(10, 16)), rows
    assert calls.is_file() and len(calls.read_text(encoding="utf-8").splitlines()) >= 6, "init did not lock"


@pytest.mark.skipif(os.name != "nt", reason="needs the real msvcrt")
def test_init_gives_up_on_a_held_msvcrt_lock_and_goes_on_once_freed(tmp_path, monkeypatch, capsys):
    taskdocs = load_taskdocs()
    monkeypatch.setattr(taskdocs, "LOCK_WAIT", 0.3)
    monkeypatch.setenv("JSMD_CONFIG", str(tmp_path / "missing.json"))
    root = tmp_path / "docs"
    root.mkdir()
    holder = subprocess.Popen([sys.executable, "-c", (
        "import msvcrt, sys\n"
        "handle = open(sys.argv[1], 'a')\n"
        "handle.seek(0)\n"
        "msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)\n"
        "print('held', flush=True)\n"
        "sys.stdin.readline()\n"), str(root / ".init.lock")],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, encoding="utf-8")
    try:
        assert holder.stdout.readline().strip() == "held"
        assert taskdocs.main(["--dir", str(root), "init", "ABC-12", "--title", "One"]) == 1
        assert "another taskdocs.py init" in capsys.readouterr().err
        assert not list(root.glob("**/ABC-12*"))
    finally:
        holder.communicate("\n", timeout=10)
    assert taskdocs.main(["--dir", str(root), "init", "ABC-12", "--title", "One"]) == 0


def test_log_keeps_a_last_line_that_has_no_line_break(td):
    timeline = Path(json.loads(td("init", "ABC-12", "--title", "One").stdout)["files"]["timeline.md"])
    timeline.write_text(timeline.read_text(encoding="utf-8").rstrip("\n") + "\n- by hand", encoding="utf-8")
    td("log", "ABC-12", "started")
    assert re.search(r"\n- by hand\n- \S+ \S+ · started\n$", timeline.read_text(encoding="utf-8"))


@pytest.mark.parametrize("older", ["~/notes", ["~/notes/shared.md"], ["notes/{id}.md"], [3], [""],
                                   ["~notes/{id}.md"], ["~/notes/{id}*"], ["~/notes/{id}?.md"],
                                   ["~/notes/{id}[0-9].md"], ["~/notes/{id}*/{id}.md"], ["~/notes/*{id}.md"],
                                   ["~/notes/?{id}.md"], ["~/notes/[a-z]{id}.md"], ["~/**/{id}.md"],
                                   ["/**/{id}.md"], ["~/notes/**/{id}.md"]])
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


def test_older_finds_notes_under_the_id_as_written_and_as_a_slug(tmp_path):
    notes = tmp_path / "notes"
    (notes / "owner").mkdir(parents=True)
    (notes / "owner" / "repo#12.md").write_text("as written", encoding="utf-8")
    (notes / "owner-repo-12.md").write_text("as a slug", encoding="utf-8")
    run = older_run(tmp_path, [str(notes / "{id}.md")])
    found = json.loads(run("where", "owner/repo#12").stdout)["older"]
    assert [entry["path"] for entry in found] == [str(notes / "owner" / "repo#12.md"), str(notes / "owner-repo-12.md")]


def test_a_cited_path_inside_backticks_is_the_whole_span():
    import importlib.util
    spec = importlib.util.spec_from_file_location("taskdocs_mod", SCRIPT)
    taskdocs = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(taskdocs)
    assert not taskdocs.cites("Source: `/notes/ABC-1.md backup`", "/notes/ABC-1.md")
    assert taskdocs.cites("Source: `/notes/ABC-1.md`", "/notes/ABC-1.md")
    assert taskdocs.cites("Source: `/notes/ABC-1.md:12-20`", "/notes/ABC-1.md")
    assert not taskdocs.cites("Source: `/notes/ABC-1/plan.md`", "/notes/ABC-1")
    assert taskdocs.cites("Source: `/notes/ABC-1`", "/notes/ABC-1")
    assert taskdocs.cites("Source: `/notes/ABC-1/`", "/notes/ABC-1")
    assert taskdocs.cites("see /notes/ABC-1 and", "/notes/ABC-1")
    assert taskdocs.cites("see /notes/ABC-1/ and", "/notes/ABC-1")
    assert taskdocs.cites("see /notes/ABC-1/.", "/notes/ABC-1")
    assert taskdocs.cites("| plan | /notes/ABC-1/|", "/notes/ABC-1")
    assert not taskdocs.cites("see /notes/ABC-1/plan.md and", "/notes/ABC-1")
    assert not taskdocs.cites("see /notes/ABC-1/.hidden", "/notes/ABC-1")
    assert not taskdocs.cites("see /notes/ABC-1/../x/a.md", "/notes/ABC-1")
    assert not taskdocs.cites("see /notes/ABC-1/[d].md", "/notes/ABC-1")
    assert not taskdocs.cites("see /notes/ABC-1/(a).md", "/notes/ABC-1")
    assert taskdocs.cites("(see /notes/ABC-1/)", "/notes/ABC-1")
    assert taskdocs.cites("Source: /notes/ABC-1.md, read", "/notes/ABC-1.md")


def test_older_never_follows_dot_dot_in_an_id(tmp_path):
    notes = tmp_path / "notes" / "old"
    (notes / "owner").mkdir(parents=True)
    (tmp_path / "secret.md").write_text("not a note", encoding="utf-8")
    run = older_run(tmp_path, [str(notes / "{id}.md")])
    assert json.loads(run("where", "owner/../../../secret").stdout)["older"] == []


def test_ids_that_reduce_to_the_same_folder_never_share_it(td):
    first = json.loads(td("init", "part/a#3", "--title", "One").stdout)
    timeline = Path(first["dir"]) / "timeline.md"
    before = timeline.read_text(encoding="utf-8")
    second = td("init", "part-a-3", "--title", "One")
    assert second.returncode == 1
    assert "already holds part/a#3; both ids give the folder name part-a-3" in second.stderr
    log = td("log", "part-a-3", "not mine")
    assert log.returncode == 1 and "has no folder" in log.stderr
    assert timeline.read_text(encoding="utf-8") == before
    assert td("log", "part/a#3", "mine").returncode == 0


def test_an_old_folder_without_the_id_file_is_owned_by_its_scope_heading(td):
    first = json.loads(td("init", "part/a#3", "--title", "One").stdout)
    (Path(first["dir"]) / ".id").unlink()
    assert td("init", "part-a-3", "--title", "Two").returncode == 1
    assert json.loads(td("where", "part-a-3").stdout)["dir"] is None
    assert json.loads(td("where", "part/a#3").stdout)["dir"] == first["dir"]


@pytest.mark.parametrize("blank", ["", "  \n"])
def test_a_blank_id_file_falls_back_to_the_scope_heading(td, blank):
    first = json.loads(td("init", "part/a#3", "--title", "One").stdout)
    (Path(first["dir"]) / ".id").write_text(blank, encoding="utf-8")
    assert td("init", "part-a-3", "--title", "Two").returncode == 1
    assert json.loads(td("where", "part-a-3").stdout)["dir"] is None
    assert json.loads(td("where", "part/a#3").stdout)["dir"] == first["dir"]


def test_an_id_that_prefixes_another_finds_its_own_folder(td):
    longer = json.loads(td("init", "ABC-1-2", "--title", "x", "--epic", "E-1").stdout)
    made = td("init", "ABC-1", "--title", "title", "--epic", "E-1")
    assert made.returncode == 0, made.stderr
    own = json.loads(made.stdout)["dir"]
    assert td("log", "ABC-1", "hello").returncode == 0
    assert "hello" in (Path(own) / "timeline.md").read_text(encoding="utf-8")
    assert "hello" not in (Path(longer["dir"]) / "timeline.md").read_text(encoding="utf-8")
    assert json.loads(td("where", "ABC-1-2").stdout)["dir"] == longer["dir"]


def test_an_epic_is_not_found_by_the_start_of_another_epics_name(td):
    """#147: epics matched by name prefix, so an item of epic `combat` was filed inside `combat-ai`."""
    assert td("init", "A-1", "--title", "One", "--epic", "combat-ai").returncode == 0
    made = td("init", "B-1", "--title", "Two", "--epic", "combat")
    assert made.returncode == 0, made.stderr
    assert json.loads(made.stdout)["epic_dir"] == str(td.root / "combat")
    assert [r["item"] for r in json.loads(td("list", "--epic", "combat").stdout)] == ["B-1-two"]
    assert [r["item"] for r in json.loads(td("list", "--epic", "combat-ai").stdout)] == ["A-1-one"]
    assert td("init", "B-2", "--title", "Three", "--epic", "combat").returncode == 0  # finds its own folder again
    assert sorted(p.name for p in (td.root / "combat").iterdir() if p.is_dir()) == ["B-1-two", "B-2-three"]


def test_an_epic_whose_folder_name_another_epic_holds_is_refused(td):
    assert td("init", "A-1", "--title", "One", "--epic", "combat", "--epic-title", "AI").returncode == 0
    refused = td("init", "B-1", "--title", "Two", "--epic", "combat-ai")
    assert refused.returncode == 1 and "combat-ai" in refused.stderr and "holds epic combat" in refused.stderr
    assert not list(td.root.glob("**/B-1*"))
    assert td("init", "A-2", "--title", "Two", "--epic", "combat").returncode == 0
    assert sorted(p.name for p in (td.root / "combat-ai").iterdir() if p.is_dir()) == ["A-1-one", "A-2-two"]


@pytest.mark.parametrize("heading", ["# combat-ai:\n", "\ufeff# combat-ai: AI\n"])
def test_an_epic_made_before_its_id_file_is_told_by_a_bare_or_marked_heading(td, heading):
    """Review of #147: `# combat-ai:` with nothing after it, or a byte order mark, hid the owner, and the `.id` then
    written gave the folder to epic `combat` for good."""
    old = td.root / "combat-ai"
    old.mkdir(parents=True)
    (old / "epic.md").write_text(heading + "\n## Goal\n", encoding="utf-8")
    made = td("init", "B-1", "--title", "Two", "--epic", "combat")
    assert made.returncode == 0, made.stderr
    assert json.loads(made.stdout)["epic_dir"] == str(td.root / "combat")
    assert not (old / ".id").exists() and not list(old.glob("B-1*"))


def test_a_new_epic_keeps_its_id_and_is_found_by_it_after_its_heading_changes(td):
    """Second review of #147: nothing showed the `.id` was written or read; the heading alone made the tests pass."""
    assert td("init", "A-1", "--title", "One", "--epic", "combat", "--epic-title", "AI").returncode == 0
    epic = td.root / "combat-ai"
    assert (epic / ".id").read_text(encoding="utf-8") == "combat\n"
    (epic / "epic.md").write_text("# Renamed by hand: x\n", encoding="utf-8")
    again = td("init", "A-2", "--title", "Two", "--epic", "combat")
    assert again.returncode == 0, again.stderr
    assert json.loads(again.stdout)["epic_dir"] == str(epic)
    assert [r["item"] for r in json.loads(td("list", "--epic", "combat").stdout)] == ["A-1-one", "A-2-two"]


def test_an_epic_named_with_spaces_around_it_is_found_again(td):
    """Second review of #147: the `.id` held the id trimmed and the argument was not, so a second init was refused.
    Passes on main, which has no `.id`: it guards an intermediate version of this branch."""
    assert td("init", "A-1", "--title", "One", "--epic", " combat ").returncode == 0
    again = td("init", "A-2", "--title", "Two", "--epic", " combat ")
    assert again.returncode == 0, again.stderr
    assert [r["item"] for r in json.loads(td("list", "--epic", " combat ").stdout)] == ["A-1-one", "A-2-two"]


def test_an_old_epic_whose_id_holds_a_colon_is_told_by_its_whole_heading(td):
    """Second review of #147: `# combat: ai: ` was read as epic `combat`, so `combat: ai` lost its folder."""
    old = td.root / "combat-ai"
    old.mkdir(parents=True)
    (old / "epic.md").write_text("# combat: ai: \n\n## Goal\n", encoding="utf-8")
    made = td("init", "A-1", "--title", "One", "--epic", "combat: ai")
    assert made.returncode == 0, made.stderr
    assert json.loads(made.stdout)["epic_dir"] == str(old)
    assert [r["item"] for r in json.loads(td("list", "--epic", "combat: ai").stdout)] == ["A-1-one"]
    other = td("init", "B-1", "--title", "Two", "--epic", "combat")
    assert other.returncode == 0 and json.loads(other.stdout)["epic_dir"] == str(td.root / "combat")


def test_an_epic_made_before_its_id_file_is_told_by_its_items(td):
    """Third review of #147: a title ending in `:` (`AI :robot_face:`) made the heading read as part of the id, so the
    epic's item was lost and a second `combat` folder was made. The item's scope.md says `Epic: combat`. The folder
    is laid out as main's taskdocs.py made it. Passes on main: it guards an intermediate version of this branch."""
    epic = td.root / "combat-ai-robot-face"
    (epic / "A-1-one").mkdir(parents=True)
    (epic / "epic.md").write_text("# combat: AI :robot_face:\n\n## Goal\n", encoding="utf-8")
    (epic / "A-1-one" / ".id").write_text("A-1\n", encoding="utf-8")
    (epic / "A-1-one" / "scope.md").write_text("# A-1: One\n\nTracker: none · Epic: combat · Opened: 2026-12-01\n",
                                               encoding="utf-8")
    assert [r["item"] for r in json.loads(td("list", "--epic", "combat").stdout)] == ["A-1-one"]
    again = td("init", "A-2", "--title", "Two", "--epic", "combat")
    assert again.returncode == 0 and json.loads(again.stdout)["epic_dir"] == str(epic)
    assert sorted(p.name for p in td.root.iterdir() if p.is_dir()) == ["combat-ai-robot-face"]
