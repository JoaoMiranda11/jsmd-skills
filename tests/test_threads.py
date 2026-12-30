import datetime
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import stat
import subprocess
import sys

import pytest

MOD = Path(__file__).resolve().parents[1] / "skills" / "jsmd" / "mods" / "roles"
SCRIPT = MOD / "scripts" / "threads.py"
PLACE = "#team-example / thread about the release date"
MARKER = "zq-private-words"
posix_modes = pytest.mark.skipif(os.name != "posix", reason="needs POSIX file modes")
needs_lock = pytest.mark.skipif(importlib.util.find_spec("fcntl") is None,
                                reason="two puts at once keep every entry only where the script can lock")


def invoke(tmp_path, args, stdin=None, config=None, env=None, cwd=None):
    environment = {**os.environ, "HOME": str(tmp_path / "home"), "XDG_STATE_HOME": str(tmp_path / "state"),
                   "JSMD_CONFIG": str(config or tmp_path / "no-settings.json"), **(env or {})}
    words = [arg if isinstance(arg, bytes) else str(arg) for arg in args]
    return subprocess.run([sys.executable, str(SCRIPT), *words], capture_output=True, encoding="utf-8",
                          input=json.dumps(stdin) if isinstance(stdin, (dict, list)) else stdin or "",
                          env=environment, timeout=20, cwd=cwd)


@pytest.fixture
def th(tmp_path):
    root = tmp_path / "threads"

    def run(*args, stdin=None):
        return invoke(tmp_path, [*args, "--dir", root], stdin)

    def put(place=PLACE, read="full", **content):
        result = run("put", place, "--read", read, stdin=content)
        assert result.returncode == 0, result.stderr
        return json.loads(result.stdout)

    def get(place=PLACE, *extra):
        result = run("get", place, *extra)
        assert result.returncode == 0, result.stderr
        return json.loads(result.stdout)

    def path(place=PLACE):
        return root / (hashlib.sha256(place.encode("utf-8")).hexdigest()[:32] + ".json")

    def set_read_at(minutes_ago, place=PLACE):
        record = json.loads(path(place).read_text(encoding="utf-8"))
        when = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=minutes_ago)
        record["read_at"] = when.strftime("%Y-%m-%dT%H:%M:%SZ")
        path(place).write_text(json.dumps(record), encoding="utf-8")
        return record["read_at"]

    run.root, run.put, run.get, run.path, run.set_read_at = root, put, get, path, set_read_at
    return run


def test_get_without_a_record_asks_for_a_full_read(th):
    assert th.get() == {"found": False, "action": "full-read", "record": None}
    assert not th.root.exists(), "get never writes"


def test_a_second_draft_on_the_same_thread_within_the_cache_age_makes_no_full_re_read_only_a_check_for_new_replies(th):
    stored = th.put(link="https://chat.example/t/1", last_reply="1700000000.0002",
                    said=["asked the payments owner for the date"],
                    pending=[{"what": "the release date", "from": "the payments owner"}])
    found = th.get()
    assert found["found"] is True and found["action"] == "check-new-replies" and found["age_minutes"] == 0
    assert found["record"] == {"version": 1, "place": PLACE, "link": "https://chat.example/t/1",
                               "read_at": stored["read_at"], "last_reply": "1700000000.0002",
                               "said": ["asked the payments owner for the date"],
                               "pending": [{"what": "the release date", "from": "the payments owner"}]}


def test_a_record_past_the_max_age_asks_for_a_full_read(th):
    th.put(said=["one point"], last_reply="m-1")
    assert th.get(PLACE, "--max-age", "0")["action"] == "full-read"
    th.set_read_at(241)
    found = th.get()
    assert found["found"] is True and found["action"] == "full-read" and found["age_minutes"] == 241
    assert th.get(PLACE, "--max-age", "300")["action"] == "check-new-replies"


def test_a_read_at_in_the_future_asks_for_a_full_read(th):
    th.put(last_reply="m-1")
    assert th.get()["action"] == "check-new-replies"
    th.set_read_at(-30)
    found = th.get()
    assert found["action"] == "full-read" and found["age_minutes"] < 0


def test_put_new_appends_said_without_repeating(th):
    th.put(said=["first point", "second point"])
    result = th.put(read="new", last_reply="m-2", said=["second point", "third point", "third point"])
    assert result["said"] == 3
    assert th.get()["record"]["said"] == ["first point", "second point", "third point"]


def test_put_new_replaces_pending_only_when_given(th):
    th.put(pending=[{"what": "a review", "from": "the platform team"}])
    th.put(read="new", last_reply="m-2", said=["a new point"])
    assert th.get()["record"]["pending"] == [{"what": "a review", "from": "the platform team"}]
    th.put(read="new", last_reply="m-3", pending=[{"what": "a date", "from": "the payments owner"}])
    assert th.get()["record"]["pending"] == [{"what": "a date", "from": "the payments owner"}]
    th.put(read="new", last_reply="m-4", pending=[])
    assert th.get()["record"]["pending"] == []


def test_put_new_keeps_read_at_and_replaces_link_and_last_reply(th):
    th.put(link="https://chat.example/t/1", last_reply="m-1")
    before = th.set_read_at(10)
    result = th.put(read="new", last_reply="m-7")
    record = th.get()["record"]
    assert result["read_at"] == before and record["read_at"] == before
    assert record["last_reply"] == "m-7" and record["link"] == "https://chat.example/t/1"
    th.put(read="new", last_reply="m-8", link="https://chat.example/t/2")
    assert th.get()["record"]["link"] == "https://chat.example/t/2"


def test_put_full_makes_the_record_exactly_what_stdin_holds(th):
    th.put(link="https://chat.example/t/1", said=["old point"], pending=[{"what": "x", "from": "y"}])
    th.set_read_at(100)
    th.put(said=["new point"])
    found = th.get()
    assert found["age_minutes"] == 0
    assert {k: found["record"][k] for k in ("link", "last_reply", "said", "pending")} == {
        "link": None, "last_reply": None, "said": ["new point"], "pending": []}


def test_put_new_without_a_record_is_refused(th):
    result = th("put", PLACE, "--read", "new", stdin={"said": ["a point"], "last_reply": "m-1"})
    assert result.returncode == 1 and "full" in result.stderr
    assert not th.path().exists()


def test_put_new_on_an_unreadable_record_is_refused(th):
    th.root.mkdir()
    th.path().write_text("{not json", encoding="utf-8")
    result = th("put", PLACE, "--read", "new", stdin={"said": ["a point"], "last_reply": "m-1"})
    assert result.returncode == 1 and "full" in result.stderr
    assert th.path().read_text(encoding="utf-8") == "{not json"


LONG = MARKER + "x" * 300
OVER_LIMIT = [
    ({"said": [f"point {n}" for n in range(51)]}, "said: at most 50"),
    ({"pending": [{"what": f"item {n}", "from": "someone"} for n in range(51)]}, "pending: at most 50"),
    ({"said": [LONG]}, "said[0]: at most 300"),
    ({"said": ["fine", MARKER + "\nsecond line"]}, "said[1]: must be one line"),
    ({"pending": [{"what": LONG, "from": "someone"}]}, "pending[0].what: at most 300"),
    ({"pending": [{"what": "a date", "from": LONG}]}, "pending[0].from: at most 300"),
    ({"pending": [{"what": MARKER + "\r\nmore", "from": "someone"}]}, "pending[0].what: must be one line"),
    ({"link": "https://chat.example/" + MARKER + "a" * 2000}, "link: at most 2000"),
    ({"last_reply": LONG}, "last_reply: at most 300"),
]


@pytest.mark.parametrize("content,error", OVER_LIMIT, ids=[error for _, error in OVER_LIMIT])
@pytest.mark.parametrize("read", ["full", "new"])
def test_each_limit_is_refused_with_nothing_written(th, content, error, read):
    th.put(said=["kept point"])
    before = th.path().read_bytes()
    result = th("put", PLACE, "--read", read, stdin=content)
    assert result.returncode == 1 and error in result.stderr
    assert MARKER not in result.stderr, "an error names the key and the limit, never the value"
    assert th.path().read_bytes() == before
    assert [p.name for p in th.root.iterdir() if p.name.startswith(".tmp")] == []


def test_appending_past_the_said_limit_is_refused(th):
    th.put(said=[f"point {n}" for n in range(50)])
    before = th.path().read_bytes()
    result = th("put", PLACE, "--read", "new", stdin={"said": ["point 0", "one more"], "last_reply": "m-2"})
    assert result.returncode == 1 and "said: at most 50" in result.stderr
    assert th.path().read_bytes() == before


@pytest.mark.parametrize("stdin,error", [
    ({"text": MARKER}, "unknown key text"),
    ({"said": [MARKER], "read_at": "2026-01-02T03:04:05Z"}, "unknown key read_at"),
    ({"pending": [{"what": "x", "from": "y", "note": MARKER}]}, "pending[0]: unknown key note"),
    ({"said": MARKER}, "said: expected a list"),
    ({"said": [3]}, "said[0]: expected text"),
    ({"pending": [MARKER]}, "pending[0]: expected an object"),
    ({"pending": [{"what": MARKER}]}, "pending[0]: from is missing"),
    ({"link": 3}, "link: expected text"),
    ([MARKER], "expected one JSON object"),
    ("{" + MARKER, "expected one JSON object"),
], ids=["unknown", "read_at", "pending-key", "said-type", "said-item", "pending-item", "pending-from", "link",
        "list", "not-json"])
def test_unknown_key_and_wrong_type_are_refused(th, stdin, error):
    result = th("put", PLACE, "--read", "full", stdin=stdin)
    assert result.returncode == 1 and error in result.stderr
    assert MARKER not in result.stderr
    assert not th.path().exists()


@pytest.mark.parametrize("place", ["", "a\nb", "tab\there", "x" * 501], ids=["empty", "newline", "tab", "long"])
def test_a_place_must_be_short_plain_text(th, place):
    result = th("put", place, "--read", "full", stdin={})
    assert result.returncode == 1 and "place" in result.stderr
    assert not th.root.exists()


@posix_modes
def test_the_folder_is_0700_and_the_file_0600(th):
    th.put()
    assert stat.S_IMODE(th.root.stat().st_mode) == 0o700
    assert stat.S_IMODE(th.path().stat().st_mode) == 0o600


@posix_modes
def test_wider_modes_are_tightened_on_write(th):
    th.put()
    os.chmod(th.root, 0o755)
    os.chmod(th.path(), 0o644)
    th.put(read="new", last_reply="m-2", said=["a point"])
    assert stat.S_IMODE(th.root.stat().st_mode) == 0o700
    assert stat.S_IMODE(th.path().stat().st_mode) == 0o600


def test_the_file_name_holds_no_part_of_the_place(th):
    place = "#team-example"
    th.put(place)
    names = [p.name for p in th.root.iterdir() if not p.name.startswith(".")]
    assert len(names) == 1 and names[0].endswith(".json") and len(names[0]) == 37
    assert "team" not in names[0] and "example" not in names[0]
    assert names[0] == hashlib.sha256(place.encode("utf-8")).hexdigest()[:32] + ".json"


def write_raw(th, text, place=PLACE):
    th.root.mkdir(exist_ok=True)
    th.path(place).write_text(text, encoding="utf-8")


@pytest.mark.parametrize("change,problem", [
    (lambda r: "{broken", "not valid JSON"),
    (lambda r: json.dumps({**r, "version": 2}), "not version 1"),
    (lambda r: json.dumps({**r, "place": "#team-other"}), "another place"),
    (lambda r: json.dumps({**r, "said": "one"}), "said: expected a list"),
    (lambda r: json.dumps({**r, "read_at": "yesterday"}), "read_at"),
], ids=["corrupt", "version", "place", "said", "read_at"])
def test_an_unusable_record_gives_a_full_read_with_a_problem(th, change, problem):
    th.put(said=[MARKER])
    record = json.loads(th.path().read_text(encoding="utf-8"))
    write_raw(th, change(record))
    found = th.get()
    assert found["found"] is False and found["action"] == "full-read" and found["record"] is None
    assert problem in found["problem"] and MARKER not in found["problem"]


def test_list_is_newest_first_with_fresh_and_unreadable_files(th):
    th.put("#team-old", said=["a"])
    th.set_read_at(500, "#team-old")
    th.put("#team-new", link="https://chat.example/t/9", pending=[{"what": "x", "from": "y"}])
    th.put("#team-mid")
    th.set_read_at(5, "#team-mid")
    write_raw(th, "{broken", "#team-broken")
    (th.root / "notes.txt").write_text("not a record", encoding="utf-8")
    result = th("list")
    assert result.returncode == 0, result.stderr
    rows = json.loads(result.stdout)["threads"]
    assert [row.get("place") for row in rows] == ["#team-new", "#team-mid", "#team-old", None]
    assert [row.get("fresh") for row in rows[:3]] == [True, True, False]
    assert rows[0] == {"place": "#team-new", "link": "https://chat.example/t/9", "read_at": rows[0]["read_at"],
                       "age_minutes": 0, "fresh": True, "said": 0, "pending": 1}
    assert rows[3] == {"file": th.path("#team-broken").name, "problem": "the file is not valid JSON"}
    assert [row.get("fresh") for row in json.loads(th("list", "--max-age", "1").stdout)["threads"][:3]] == [
        True, False, False]


def test_list_without_a_folder_is_empty(th):
    result = th("list")
    assert result.returncode == 0 and json.loads(result.stdout) == {"threads": []}


def test_drop_one_record(th):
    th.put("#team-one")
    th.put("#team-two")
    result = th("drop", "#team-one")
    assert json.loads(result.stdout) == {"dropped": 1}
    assert not th.path("#team-one").exists() and th.path("#team-two").exists()


def test_drop_a_place_without_a_record(th):
    result = th("drop", "#team-none")
    assert result.returncode == 0 and json.loads(result.stdout) == {"dropped": 0}
    th.put("#team-one")
    assert json.loads(th("drop", "#team-none").stdout) == {"dropped": 0}


def test_drop_older_than_leaves_newer_records_and_stray_files(th):
    for place, minutes in (("#team-a", 3 * 1440), ("#team-b", 1441), ("#team-c", 60)):
        th.put(place)
        th.set_read_at(minutes, place)
    write_raw(th, "{broken", "#team-broken")
    os.utime(th.path("#team-broken"), (0, 0))
    strays = ["notes.txt", "abc.json", th.path("#team-a").name + ".bak", "0" * 31 + ".json"]
    for name in strays:
        (th.root / name).write_text("{}", encoding="utf-8")
    result = th("drop", "--older-than", "1")
    assert json.loads(result.stdout) == {"dropped": 2}
    assert [th.path(p).exists() for p in ("#team-a", "#team-b", "#team-c", "#team-broken")] == [
        False, False, True, True]
    assert all((th.root / name).exists() for name in strays)


@pytest.mark.skipif(not hasattr(os, "symlink") or os.name != "posix", reason="needs symbolic links")
def test_drop_never_follows_a_link_out_of_the_folder(th, tmp_path):
    outside = tmp_path / "outside.json"
    th.put("#team-a")
    th.set_read_at(5 * 1440, "#team-a")
    outside.write_bytes(th.path("#team-a").read_bytes())
    kept = outside.read_bytes()
    th.path("#team-a").unlink()
    th.path("#team-a").symlink_to(outside)
    assert json.loads(th("drop", "--older-than", "1").stdout) == {"dropped": 0}, "the old record behind it is unread"
    assert th.path("#team-a").is_symlink() and outside.read_bytes() == kept
    assert json.loads(th("drop", "#team-a").stdout) == {"dropped": 1}
    assert outside.exists() and not th.path("#team-a").is_symlink()


def test_drop_needs_a_place_or_an_age(th):
    assert th("drop").returncode == 1
    assert th("drop", "#team-a", "--older-than", "1").returncode == 1


def settings_file(tmp_path, settings):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"version": 1, "mods": {"roles": {"settings": settings}}}), encoding="utf-8")
    return path


def test_settings_choose_the_folder_and_the_max_age(tmp_path):
    config = settings_file(tmp_path, {"threads_dir": str(tmp_path / "chosen"), "threads_max_age": 30})
    put = invoke(tmp_path, ["put", PLACE, "--read", "full"], {"said": ["a"], "last_reply": "m-1"}, config)
    assert put.returncode == 0, put.stderr
    assert Path(json.loads(put.stdout)["file"]).parent == tmp_path / "chosen"
    path = Path(json.loads(put.stdout)["file"])
    record = json.loads(path.read_text(encoding="utf-8"))
    when = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=45)
    path.write_text(json.dumps({**record, "read_at": when.strftime("%Y-%m-%dT%H:%M:%SZ")}), encoding="utf-8")
    assert json.loads(invoke(tmp_path, ["get", PLACE], config=config).stdout)["action"] == "full-read"
    flag = invoke(tmp_path, ["get", PLACE, "--max-age", "60"], config=config)
    assert json.loads(flag.stdout)["action"] == "check-new-replies", "--max-age overrides the settings"
    other = invoke(tmp_path, ["get", PLACE, "--dir", tmp_path / "elsewhere"], config=config)
    assert json.loads(other.stdout)["found"] is False, "--dir overrides the settings"


def test_without_settings_the_records_go_under_the_state_folder(tmp_path):
    put = invoke(tmp_path, ["put", PLACE, "--read", "full"], {})
    assert put.returncode == 0, put.stderr
    assert Path(json.loads(put.stdout)["file"]).parent == tmp_path / "state" / "jsmd" / "threads"
    home = invoke(tmp_path, ["put", PLACE, "--read", "full"], {}, env={"XDG_STATE_HOME": ""})
    assert Path(json.loads(home.stdout)["file"]).parent == tmp_path / "home" / ".local" / "state" / "jsmd" / "threads"


def test_unreadable_settings_stop_instead_of_falling_back(tmp_path):
    config = tmp_path / "config.json"
    config.write_text("{not json", encoding="utf-8")
    result = invoke(tmp_path, ["list"], config=config)
    assert result.returncode == 1 and "could not be read" in result.stderr


def test_help_exits_zero_and_names_every_command(tmp_path):
    result = invoke(tmp_path, ["--help"])
    assert result.returncode == 0
    for command in ("get", "put", "list", "drop", "--read", "--max-age", "--older-than", "--dir"):
        assert command in result.stdout


@needs_lock
def test_puts_started_together_keep_every_entry(th, tmp_path):
    th.put(said=["start"], last_reply="m-1")
    env = {**os.environ, "HOME": str(tmp_path / "home"), "JSMD_CONFIG": str(tmp_path / "no-settings.json")}
    started = [subprocess.Popen([sys.executable, str(SCRIPT), "put", PLACE, "--read", "new", "--dir", str(th.root)],
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                encoding="utf-8", env=env) for _ in range(8)]
    for n, process in enumerate(started):
        process.stdin.write(json.dumps({"said": [f"point {n}"], "last_reply": f"m-{n}"}))
        process.stdin.close()
    results = [(process.wait(timeout=60), process.stderr.read()) for process in started]
    for process in started:
        process.stdout.close()
        process.stderr.close()
    assert [code for code, _ in results] == [0] * 8, results
    assert sorted(th.get()["record"]["said"]) == sorted(["start"] + [f"point {n}" for n in range(8)])


# The folder.

def snapshot(folder):
    """The folder's mode and entries, to show a refused command changed nothing."""
    return stat.S_IMODE(folder.stat().st_mode), sorted(p.name for p in folder.iterdir())


@pytest.mark.parametrize("folder", ["", "   "], ids=["empty", "spaces"])
def test_an_empty_dir_is_refused_never_the_current_directory(tmp_path, folder):
    cwd = tmp_path / "cwd"
    cwd.mkdir()
    for args, stdin in ((["put", PLACE, "--read", "full", "--dir", folder], {}), (["list", "--dir", folder], None)):
        result = invoke(tmp_path, args, stdin, cwd=cwd)
        assert result.returncode == 1 and "folder" in result.stderr
    assert list(cwd.iterdir()) == []


@posix_modes
@pytest.mark.parametrize("args,stdin", [
    (["get", PLACE], None), (["put", PLACE, "--read", "full"], {}), (["list"], None), (["drop", PLACE], None),
    (["drop", "--older-than", "0"], None),
], ids=["get", "put", "list", "drop", "drop-older"])
def test_a_folder_that_is_a_symbolic_link_is_refused_on_every_command(tmp_path, args, stdin):
    real, link = tmp_path / "real", tmp_path / "link"
    real.mkdir()
    os.chmod(real, 0o755)
    link.symlink_to(real)
    result = invoke(tmp_path, [*args, "--dir", link], stdin)
    assert result.returncode == 1 and "symbolic link" in result.stderr
    assert snapshot(real) == (0o755, [])


@posix_modes
def test_put_refuses_a_folder_that_holds_other_files(th):
    th.root.mkdir()
    os.chmod(th.root, 0o755)
    (th.root / "notes.txt").write_text("someone's file", encoding="utf-8")
    result = th("put", PLACE, "--read", "full", stdin={"said": ["a"]})
    assert result.returncode == 1 and "folder of their own" in result.stderr
    assert snapshot(th.root) == (0o755, ["notes.txt"])


@posix_modes
def test_get_list_and_drop_in_a_shared_folder_touch_only_records(th, tmp_path):
    th.put("#team-a", last_reply="m-1")
    th.set_read_at(3 * 1440, "#team-a")
    shared = tmp_path / "shared"
    shared.mkdir()
    os.chmod(shared, 0o755)
    (shared / "notes.txt").write_text("someone's file", encoding="utf-8")
    th.path("#team-a").rename(shared / th.path("#team-a").name)
    for args in (["get", "#team-a"], ["list"], ["drop", "#team-none"]):
        assert invoke(tmp_path, [*args, "--dir", shared]).returncode == 0
    assert snapshot(shared) == (0o755, sorted(["notes.txt", th.path("#team-a").name]))
    assert json.loads(invoke(tmp_path, ["drop", "--older-than", "1", "--dir", shared]).stdout) == {"dropped": 1}
    assert snapshot(shared) == (0o755, ["notes.txt"])


@posix_modes
def test_put_takes_an_existing_empty_folder(th):
    th.root.mkdir()
    os.chmod(th.root, 0o755)
    th.put()
    assert stat.S_IMODE(th.root.stat().st_mode) == 0o700


def test_a_refused_put_new_creates_no_folder_and_no_lock(th):
    result = th("put", PLACE, "--read", "new", stdin={"last_reply": "m-1"})
    assert result.returncode == 1 and not th.root.exists()
    th.root.mkdir()
    assert th("put", PLACE, "--read", "new", stdin={"last_reply": "m-1"}).returncode == 1
    assert list(th.root.iterdir()) == []


@posix_modes
def test_a_lock_that_is_a_link_is_refused_and_not_followed(th, tmp_path):
    th.put()
    (th.root / ".lock").unlink()
    (th.root / ".lock").symlink_to(tmp_path / "elsewhere.lock")
    result = th("put", PLACE, "--read", "full", stdin={"said": ["a"]})
    assert result.returncode == 1 and ".lock" in result.stderr
    assert not (tmp_path / "elsewhere.lock").exists() and th.get()["record"]["said"] == []


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="needs FIFOs")
def test_a_lock_that_is_a_fifo_is_refused_without_waiting(th):
    th.root.mkdir()
    os.mkfifo(th.root / ".lock")
    result = th("put", PLACE, "--read", "full", stdin={})
    assert result.returncode == 1 and ".lock" in result.stderr
    assert not th.path().exists()


# Records and input.

@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="needs FIFOs")
def test_a_record_that_is_a_fifo_or_a_folder_is_a_problem_and_nothing_hangs(th):
    th.root.mkdir()
    os.mkfifo(th.path("#team-fifo"))
    th.path("#team-folder").mkdir()
    for place in ("#team-fifo", "#team-folder"):
        found = th.get(place)
        assert found["found"] is False and found["action"] == "full-read"
        assert found["problem"] == "the file is not a regular file"
        refused = th("put", place, "--read", "new", stdin={"last_reply": "m-1"})
        assert refused.returncode == 1 and "not a regular file" in refused.stderr
    rows = json.loads(th("list").stdout)["threads"]
    assert sorted(rows, key=lambda r: r["file"]) == sorted(
        [{"file": th.path(p).name, "problem": "the file is not a regular file"} for p in ("#team-fifo", "#team-folder")],
        key=lambda r: r["file"])


@pytest.mark.skipif(not hasattr(os, "symlink") or os.name != "posix", reason="needs symbolic links")
def test_a_record_that_is_a_link_is_a_problem_for_get_list_and_put_new(th, tmp_path):
    th.put(last_reply="m-1", said=["a"])
    outside = tmp_path / "outside.json"
    outside.write_bytes(th.path().read_bytes())
    th.path().unlink()
    th.path().symlink_to(outside)
    found = th.get()
    assert found["found"] is False and found["problem"] == "the file is a symbolic link"
    assert json.loads(th("list").stdout)["threads"] == [
        {"file": th.path().name, "problem": "the file is a symbolic link"}]
    refused = th("put", PLACE, "--read", "new", stdin={"last_reply": "m-2", "said": ["b"]})
    assert refused.returncode == 1 and "symbolic link" in refused.stderr
    assert th.path().is_symlink() and json.loads(outside.read_text(encoding="utf-8"))["said"] == ["a"]


def test_a_record_without_last_reply_asks_for_a_full_read(th):
    th.put(said=["a point"])
    found = th.get()
    assert found["found"] is True and found["action"] == "full-read" and found["record"]["said"] == ["a point"]
    assert found["record"]["last_reply"] is None


def test_put_new_needs_last_reply(th):
    th.put(last_reply="m-1")
    before = th.path().read_bytes()
    for stdin in ({"said": ["b"]}, {"said": ["b"], "last_reply": None}):
        result = th("put", PLACE, "--read", "new", stdin=stdin)
        assert result.returncode == 1 and "last_reply" in result.stderr
    assert th.path().read_bytes() == before


def test_lone_surrogates_are_refused_in_the_place_and_on_stdin(th):
    place = th(b"get", b"#team-\xff")
    assert place.returncode == 1 and "place" in place.stderr and "Traceback" not in place.stderr
    for stdin in ('{"said": ["\\ud800"]}', '{"pending": [{"what": "x", "from": "\\udc00"}]}',
                  '{"link": "https://chat.example/\\ud83d"}', '{"\\ud800": 1}'):
        result = th("put", PLACE, "--read", "full", stdin=stdin)
        assert result.returncode == 1 and "Traceback" not in result.stderr
    assert not th.root.exists()


def test_a_lone_surrogate_in_a_record_is_a_problem(th):
    th.put(last_reply="m-1", said=["a"])
    th.path().write_text(th.path().read_text(encoding="utf-8").replace('"a"', '"\\ud800"'), encoding="utf-8")
    found = th.get()
    assert found["found"] is False and "said[0]" in found["problem"]
    assert json.loads(th("list").stdout)["threads"][0]["problem"] == found["problem"]


def test_deep_nesting_is_refused_on_stdin_and_a_problem_in_a_record(th):
    result = th("put", PLACE, "--read", "full", stdin="[" * 200000)
    assert result.returncode == 1 and "nested too deep" in result.stderr and "Traceback" not in result.stderr
    th.put()
    th.path().write_text("[" * 200000, encoding="utf-8")
    assert "nested too deep" in th.get()["problem"]


@pytest.mark.parametrize("stdin", ['{"said": ["a"], "said": ["b"]}',
                                   '{"pending": [{"what": "x", "what": "y", "from": "z"}]}'], ids=["top", "nested"])
def test_a_key_given_twice_is_refused(th, stdin):
    result = th("put", PLACE, "--read", "full", stdin=stdin)
    assert result.returncode == 1 and "given twice" in result.stderr
    assert not th.root.exists()


def test_drop_older_than_takes_0_to_36500_days(th):
    th.put()
    assert json.loads(th("drop", "--older-than", "36500").stdout) == {"dropped": 0}
    for days in ("36501", "1e308", "-1", "nan"):
        result = th("drop", "--older-than", days)
        assert result.returncode == 1 and "Traceback" not in result.stderr
    assert th.path().exists()


def one_line_error(result):
    lines = result.stderr.strip().splitlines()
    return result.returncode == 1 and len(lines) == 1 and "Traceback" not in result.stderr


def test_a_folder_that_is_a_file_is_one_line_naming_the_path(th, tmp_path):
    blocker = tmp_path / "a-file"
    blocker.write_text("x", encoding="utf-8")
    for args, stdin in ((["put", PLACE, "--read", "full"], {}), (["get", PLACE], None)):
        result = invoke(tmp_path, [*args, "--dir", blocker], stdin)
        assert one_line_error(result) and str(blocker) in result.stderr, result.stderr


def test_an_unknown_home_is_one_line_naming_the_folder(tmp_path):
    result = invoke(tmp_path, ["list", "--dir", "~no-such-user-zq/threads"])
    assert one_line_error(result) and "~no-such-user-zq/threads" in result.stderr, result.stderr


def test_help_says_how_to_pass_a_place_that_starts_with_a_dash(th, tmp_path):
    assert "after `--`" in invoke(tmp_path, ["--help"]).stdout
    put = invoke(tmp_path, ["put", "--read", "full", "--dir", th.root, "--", "-dash-place"], {"last_reply": "m-1"})
    assert put.returncode == 0, put.stderr
    result = invoke(tmp_path, ["get", "--dir", th.root, "--", "-dash-place"])
    assert json.loads(result.stdout)["action"] == "check-new-replies"


# Gaps the reviews found.

def load_script():
    import importlib.util
    spec = importlib.util.spec_from_file_location("threads_script", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_a_record_exactly_at_the_max_age_is_stale_and_one_second_younger_fresh(monkeypatch):
    threads = load_script()
    fixed = datetime.datetime(2026, 1, 2, 3, 4, 5, tzinfo=datetime.timezone.utc)
    monkeypatch.setattr(threads, "now", lambda: fixed)

    def fresh(seconds_ago):
        read_at = (fixed - datetime.timedelta(seconds=seconds_ago)).strftime("%Y-%m-%dT%H:%M:%SZ")
        return threads.freshness({"read_at": read_at}, 10)[1]

    assert fresh(10 * 60) is False
    assert fresh(10 * 60 - 1) is True
    assert fresh(0) is True and fresh(-1) is False


def test_the_stdin_size_is_capped(th):
    result = th("put", PLACE, "--read", "full", stdin=" " * ((1 << 20) + 1))
    assert result.returncode == 1 and "at most 1048576 bytes" in result.stderr
    assert not th.root.exists()


def test_an_unknown_key_that_holds_text_is_not_echoed(th):
    result = th("put", PLACE, "--read", "full", stdin={f"{MARKER} said this to the team": 1})
    assert result.returncode == 1 and "unknown key" in result.stderr and MARKER not in result.stderr


@pytest.mark.parametrize("stdin,error", [
    ({"said": [MARKER + " more"]}, "said[0]: must be one line"),
    ({"link": "https://chat.example/" + MARKER + "\nx"}, "link: must be one line"),
    ({"link": " "}, "link: must not be empty"),
    ({"last_reply": MARKER + " x"}, "last_reply: must be one line"),
    ({"last_reply": ""}, "last_reply: must not be empty"),
    ({"pending": [{"what": "x", "from": MARKER + "\nx"}]}, "pending[0].from: must be one line"),
    ({"pending": [{"what": "x", "from": ""}]}, "pending[0].from: must not be empty"),
    ("", "expected one JSON object"),
], ids=["said-u2028", "link-line", "link-empty", "last-reply-line", "last-reply-empty", "from-line", "from-empty",
        "empty-stdin"])
def test_one_line_and_non_empty_checks(th, stdin, error):
    result = th("put", PLACE, "--read", "full", stdin=stdin)
    assert result.returncode == 1 and error in result.stderr and MARKER not in result.stderr
    assert not th.root.exists()


def test_list_reports_a_file_whose_name_is_not_its_places_hash(th):
    th.put("#team-a")
    th.path("#team-a").rename(th.path("#team-b"))
    assert json.loads(th("list").stdout)["threads"] == [
        {"file": th.path("#team-b").name, "problem": "the file name does not match the record's place"}]


def test_list_uses_threads_max_age_from_the_settings(tmp_path):
    root = tmp_path / "threads"
    config = settings_file(tmp_path, {"threads_dir": str(root), "threads_max_age": 30})
    assert invoke(tmp_path, ["put", PLACE, "--read", "full"], {}, config).returncode == 0
    path = next(root.glob("*.json"))
    record = json.loads(path.read_text(encoding="utf-8"))
    when = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=45)
    path.write_text(json.dumps({**record, "read_at": when.strftime("%Y-%m-%dT%H:%M:%SZ")}), encoding="utf-8")
    assert json.loads(invoke(tmp_path, ["list"], config=config).stdout)["threads"][0]["fresh"] is False
    assert json.loads(invoke(tmp_path, ["list", "--max-age", "60"], config=config).stdout)["threads"][0]["fresh"]


def test_the_threads_rule_names_what_the_script_prints_and_takes(tmp_path):
    rules = " ".join((MOD / "rules.md").read_text(encoding="utf-8").split())
    trigger = rules[rules.index("**Threads.**"):]
    assert "Before `comms` step 2 reads a place that is one thread" in trigger
    assert "before you brief a subagent to run `comms` steps 1 to 7, read" in trigger
    assert "read `mods/roles/templates/threads.md` and follow it" in trigger and "threads.py" not in rules
    rule = (MOD / "templates" / "threads.md").read_text(encoding="utf-8")
    help_text = invoke(tmp_path, ["--help"]).stdout
    for word in ("threads.py get", "put <place> --read full", "--read new", "full-read", "check-new-replies",
                 "last_reply", "said", "pending"):
        assert word in rule, f"the Threads rule no longer names {word}"
    for word in ("get", "put", "--read", "full-read", "check-new-replies", "last_reply", "said", "pending"):
        assert word in help_text, f"--help no longer names {word}"


CONFIG = Path(__file__).resolve().parents[1] / "skills" / "jsmd" / "scripts" / "config.py"


@pytest.mark.parametrize("bad, where", [
    ({"threads_dir": "relative/folder"}, "threads_dir"),
    ({"threads_dir": ""}, "threads_dir"),
    ({"threads_max_age": -1}, "threads_max_age"),
    ({"threads_max_age": "240"}, "threads_max_age"),
])
def test_config_check_refuses_a_bad_threads_setting(tmp_path, bad, where):
    config = settings_file(tmp_path, bad)
    result = subprocess.run([sys.executable, str(CONFIG), "--file", str(config), "check"], capture_output=True,
                            encoding="utf-8", timeout=20)
    assert result.returncode == 1 and where in result.stderr


def test_a_bad_max_age_in_the_settings_stops_the_script(tmp_path):
    config = settings_file(tmp_path, {"threads_max_age": -5})
    result = invoke(tmp_path, ["get", PLACE, "--dir", tmp_path / "threads"], config=config)
    assert result.returncode == 1 and "Traceback" not in result.stderr
    assert json.loads(invoke(tmp_path, ["get", PLACE, "--dir", tmp_path / "threads"]).stdout)["found"] is False


@pytest.mark.parametrize("value", ["-1", "1.5", "soon", ""])
def test_max_age_must_be_a_whole_number_of_minutes(th, value):
    result = th("get", PLACE, "--max-age", value)
    assert result.returncode == 1 and "Traceback" not in result.stderr


def test_a_home_path_in_threads_dir_is_expanded(tmp_path):
    config = settings_file(tmp_path, {"threads_dir": "~/notes/threads"})
    put = invoke(tmp_path, ["put", PLACE, "--read", "full"], {"last_reply": "m-1"}, config)
    assert put.returncode == 0, put.stderr
    assert Path(json.loads(put.stdout)["file"]).parent == tmp_path / "home" / "notes" / "threads"


def test_help_says_one_thread_in_one_form(tmp_path):
    text = invoke(tmp_path, ["--help"]).stdout
    assert "<channel id>/<thread id>" in text and "permalink" in text
