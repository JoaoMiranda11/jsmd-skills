import functools
import importlib.util
import json
import os
import subprocess

import pytest

from conftest import InProcess

TZ = "-03:00"


@pytest.fixture
def todo(run_script, tmp_path):
    """Run todo.py against a throwaway routine dir and settings file; returns (code, parsed stdout, stderr)."""
    holidays = tmp_path / "holidays.txt"
    holidays.write_text("# national\n2026-12-25\n", encoding="utf-8")
    settings = {"version": 1, "routine": {
        "dir": str(tmp_path / "routine"), "sources": [],
        "calendar": {"holidays": str(holidays)},
        "limits": {"now": 2, "p1": 1, "from": {"other-team": 1}},
    }}
    config = tmp_path / "config.json"
    config.write_text(json.dumps(settings), encoding="utf-8")

    def run(*args, at=None):
        extra = ["--now", f"{at}{TZ}"] if at else []
        result = (run.script or functools.partial(run_script, "todo.py"))("--config", config, *extra, *args)
        out = json.loads(result.stdout) if result.stdout.strip() else None
        return result.returncode, out, result.stderr

    run.script = None
    run.dir = tmp_path / "routine"
    run.config = config
    return run


def test_workdays_skip_weekends_and_holidays(todo):
    assert todo("workdays", "2026-11-27", "2026-12-01")[1] == {"workdays": 2}  # Fri -> Tue
    assert todo("workdays", "2026-12-24", "2026-12-28")[1] == {"workdays": 1}  # Christmas, weekend


def test_start_stop_and_a_second_start_records_nothing(todo):
    assert todo("start", "L-001", at="2026-11-30T09:00:00")[0] == 0
    code, out, err = todo("start", "L-001", at="2026-11-30T09:05:00")
    assert (code, err) == (0, "") and out == [{"item": "L-001", "state": "active",
                                              "open_since": "2026-11-30T09:00:00-03:00",
                                              "note": "already active; nothing recorded"}]
    code, out, _ = todo("stop", "L-001", at="2026-11-30T10:30:00")
    assert (code, out[0]["state"]) == (0, "idle") and "minutes" not in out[0]
    lines = (todo.dir / "events.jsonl").read_text(encoding="utf-8").splitlines()
    assert [json.loads(line)["event"] for line in lines] == ["start", "stop"]


def test_stop_without_item_closes_every_open_period(todo):
    todo("start", "L-001", at="2026-11-30T09:00:00")
    todo("start", "ABC-12", at="2026-11-30T09:00:00")
    code, out, _ = todo("stop", at="2026-11-30T09:30:00")
    assert code == 0 and sorted(i["item"] for i in out) == ["ABC-12", "L-001"]
    assert todo("stop", at="2026-11-30T09:40:00")[1] == []


def test_wait_closes_the_open_period(todo):
    todo("start", "L-001", at="2026-11-30T09:00:00")
    code, out, _ = todo("wait", "L-001", "--by", "qa team", at="2026-11-30T09:20:00")
    assert (code, out[0]["state"]) == (0, "waiting")
    assert "open_since" not in out[0]


@pytest.mark.parametrize(("day", "nudges", "propose"), [
    ("2026-12-01", 0, "none"),          # 1 working day
    ("2026-12-02", 0, "nudge"),         # 2
    ("2026-12-09", 0, "nudge"),         # 7, never skips a step
    ("2026-12-04", 1, "nudge-again"),   # 4
    ("2026-12-04", 2, "none"),          # step 2 already done
    ("2026-12-09", 2, "escalate"),      # 7
    ("2026-12-15", 3, "none"),          # every step done
])
def test_nudge_ladder(todo, day, nudges, propose):
    todo("wait", "L-001", "--by", "qa team", at="2026-11-30T10:00:00")
    for n in range(nudges):
        assert todo("nudge", "L-001", at=f"2026-11-30T11:0{n}:00")[0] == 0
    waiting = todo("status", "L-001", at=f"{day}T10:00:00")[1][0]["waiting"]
    assert (waiting["nudges_done"], waiting["propose"]) == (nudges, propose)


def test_back_resets_the_wait_and_nudge_needs_a_wait(todo):
    todo("wait", "L-001", "--by", "qa team", at="2026-11-30T10:00:00")
    todo("back", "L-001", at="2026-12-01T10:00:00")
    code, _, err = todo("nudge", "L-001", at="2026-12-09T10:00:00")
    assert code == 1 and "not waiting" in err
    assert todo("status", "L-001", at="2026-12-09T10:00:00")[1][0]["state"] == "idle"


def test_block_needs_a_note_and_counts_workdays(todo):
    assert todo("block", "L-002", at="2026-11-30T10:00:00")[0] != 0
    todo("block", "L-002", "--note", "staging down", at="2026-11-30T10:00:00")
    blocked = todo("status", "L-002", at="2026-12-02T10:00:00")[1][0]["blocked"]
    assert (blocked["note"], blocked["workdays"]) == ("staging down", 2)
    assert todo("unblock", "L-002", at="2026-12-02T11:00:00")[1][0]["state"] == "idle"


def test_status_hides_done_items_unless_asked(todo):
    todo("start", "L-001", at="2026-11-30T09:00:00")
    todo("done", "L-001", at="2026-11-30T09:10:00")
    todo("start", "L-002", at="2026-11-30T09:10:00")
    assert [i["item"] for i in todo("status", at="2026-11-30T09:20:00")[1]] == ["L-002"]
    assert len(todo("status", "--all", at="2026-11-30T09:20:00")[1]) == 2
    assert todo("done", "L-001", at="2026-11-30T09:30:00")[0] == 1


def test_bad_event_line_is_refused_with_its_line_number(todo):
    todo.dir.mkdir()
    (todo.dir / "events.jsonl").write_text('{"ts": "x", "item": "L-1", "event": "start"}\n', encoding="utf-8")
    code, _, err = todo("status")
    assert code == 1 and "events.jsonl:1" in err


def test_limits_count_now_p1_and_origin(todo):
    todo.dir.mkdir()
    (todo.dir / "todo.md").write_text("\n".join([
        "# todo", "## Now",
        "- [ABC-1](https://tracker/ABC-1) · next: reply · from: other-team",
        "- L-001 · name: draft · prio: P1 · next: write · from: personal",
        "- L-002 · name: fix · prio: P1 · next: test · from: team",
        "## Next", "- [ABC-2](https://tracker/ABC-2) · next: read · from: other-team",
        "## Later", "- [ABC-3](https://tracker/ABC-3) · next: x · from: other-team", "",
    ]), encoding="utf-8")
    code, out, _ = todo("limits", "--p1", "ABC-1")
    assert code == 0
    assert out["now"] == {"count": 3, "limit": 2}
    assert out["p1"] == {"count": 3, "limit": 1}
    assert out["from"]["other-team"] == {"count": 2, "limit": 1}
    assert out["over"] == ["now: 3 > 2", "p1: 3 > 1", "from other-team: 2 > 1"]


def test_missing_routine_dir_is_refused(run_script, tmp_path):
    config = tmp_path / "config.json"
    config.write_text(json.dumps({"version": 1}), encoding="utf-8")
    result = run_script("todo.py", "--config", config, "status")
    assert result.returncode == 1 and "no routine directory" in result.stderr


BOARD = """# todo

## Now
- [ABC-1](https://tracker.example/ABC-1) · next: open the PR · from: team
- L-001 · name: deploy doc · next: write rollback · due: 2026-11-27 · from: personal

## Next
- L-002 · name: cache tweak · next: wait for the QA result · due: 2026-12-10 · from: personal
- L-003 · name: schema · next: chase the reviewer · from: team

## Waiting
- L-004 · name: export · next: ask infra for access · due: 2026-12-09 · from: team

## Later
- L-005 · name: someday · next: think · from: personal
"""


@pytest.fixture
def board(todo):
    todo.dir.mkdir(parents=True, exist_ok=True)
    (todo.dir / "todo.md").write_text(BOARD, encoding="utf-8")
    todo("start", "ABC-1", at="2026-11-30T09:00:00")
    todo("wait", "L-002", "--by", "qa", at="2026-11-30T09:00:00")
    todo("wait", "L-003", "--by", "reviewer", at="2026-11-25T09:00:00")
    todo("block", "L-004", "--note", "no bucket access", at="2026-11-30T09:00:00")
    return todo


def test_overview_flags_what_needs_the_user_and_puts_it_first(board):
    code, out, _ = board("overview", "--due", "ABC-1=2026-12-03", at="2026-12-01T10:00:00")
    assert code == 0
    rows = {row["item"]: row for row in out["rows"]}
    assert rows["ABC-1"]["why"] == ["your-turn", "still-open", "due-soon"] and rows["ABC-1"]["due_workdays"] == 2
    assert rows["ABC-1"]["url"] == "https://tracker.example/ABC-1"
    assert rows["L-001"]["why"] == ["your-turn", "late"] and rows["L-001"]["due_workdays"] == -2
    assert rows["L-003"]["why"] == ["nudge"]
    assert rows["L-004"]["why"] == ["blocked"]
    assert rows["L-002"]["action"] is False and rows["L-002"]["why"] == []
    assert "L-005" not in rows
    assert [row["item"] for row in out["rows"]] == ["L-001", "ABC-1", "L-004", "L-003", "L-002"]
    assert out["count"] == {"rows": 5, "action": 4, "late": 1}


def test_overview_asks_only_for_now_and_for_a_period_left_open(todo):
    """On a real board of 23 items, 22 needed the user: every idle item in Next was `your-turn`, and eight items
    were still active from earlier days because no end of day had stopped them."""
    todo.dir.mkdir(parents=True, exist_ok=True)
    (todo.dir / "todo.md").write_text(
        "## Now\n- L-1 · next: a\n\n## Next\n- L-2 · next: b\n- L-3 · next: c\n- L-4 · next: d\n", encoding="utf-8")
    todo("start", "L-3", at="2026-11-30T09:00:00")
    todo("start", "L-4", at="2026-12-01T08:00:00")
    out = todo("overview", at="2026-12-01T10:00:00")[1]
    rows = {row["item"]: row for row in out["rows"]}
    assert rows["L-1"]["why"] == ["your-turn"]
    assert rows["L-2"]["action"] is False, "idle outside Now: nothing to do yet"
    assert rows["L-3"]["why"] == ["still-open"] and rows["L-3"]["stale"] is True
    assert rows["L-4"]["action"] is False and "stale" not in rows["L-4"], "opened today"
    status = {row["item"]: row for row in todo("status", at="2026-12-01T10:00:00")[1]}
    assert status["L-3"]["stale"] is True and "stale" not in status["L-4"]
    todo("stop", "L-3", at="2026-12-01T10:05:00")
    assert todo("overview", at="2026-12-01T10:10:00")[1]["count"]["action"] == 1



def test_an_item_back_under_waiting_without_a_wait_is_the_users_turn(todo):
    """A `back` that could not move the line leaves it under Waiting with no wait running."""
    todo.dir.mkdir(parents=True, exist_ok=True)
    (todo.dir / "todo.md").write_text("## Now\n\n## Waiting\n- L-1 · next: a\n", encoding="utf-8")
    todo("wait", "L-1", "--by", "qa", at="2026-11-30T09:00:00")
    todo("back", "L-1", at="2026-12-01T09:00:00")
    row = todo("overview", at="2026-12-01T10:00:00")[1]["rows"][0]
    assert row["section"] == "waiting" and row["why"] == ["your-turn"]


def test_stale_reads_the_day_on_the_clock_of_the_start(todo):
    """A routine run in UTC, or a clock change, must not make an item started today look stale."""
    todo.dir.mkdir(parents=True, exist_ok=True)
    (todo.dir / "todo.md").write_text("## Now\n- L-1 · next: a\n- L-2 · next: b\n", encoding="utf-8")
    todo("--now", "2026-11-30T20:00:00-03:00", "start", "L-1")
    todo("--now", "2026-11-01T00:30:00-04:00", "start", "L-2")
    rows = {r["item"]: r for r in todo("--now", "2026-12-01T01:00:00+00:00", "status", "L-1")[1]}
    assert "stale" not in rows["L-1"], "still 30 November on the clock it was started on"
    rows = {r["item"]: r for r in todo("--now", "2026-11-01T10:00:00-05:00", "status", "L-2")[1]}
    assert "stale" not in rows["L-2"], "same local day across a clock change"
    rows = {r["item"]: r for r in todo("--now", "2026-12-01T09:00:00-03:00", "status", "L-1")[1]}
    assert rows["L-1"]["stale"] is True


@pytest.mark.skipif(__import__("os").name != "posix", reason="sets TZ")
def test_an_item_started_before_summer_time_ends_is_not_stale_that_evening(todo, monkeypatch):
    monkeypatch.setenv("TZ", "America/New_York")
    todo.dir.mkdir(parents=True, exist_ok=True)
    (todo.dir / "todo.md").write_text("## Now\n- L-1 · next: a\n", encoding="utf-8")
    todo("--now", "2026-11-01T00:30:00-04:00", "start", "L-1")
    assert "stale" not in todo("--now", "2026-11-01T23:00:00-05:00", "status", "L-1")[1][0], "same local day"
    assert todo("--now", "2026-11-02T09:00:00-05:00", "status", "L-1")[1][0]["stale"] is True


def test_overview_reads_sections_and_due_soon_from_settings(board, tmp_path):
    config = tmp_path / "config.json"
    settings = json.loads(config.read_text(encoding="utf-8"))
    settings["routine"]["overview"] = {"sections": ["waiting", "later"], "due_soon": 7}
    config.write_text(json.dumps(settings), encoding="utf-8")
    code, out, _ = board("overview", at="2026-12-01T10:00:00")
    assert code == 0
    rows = {row["item"]: row for row in out["rows"]}
    assert set(rows) == {"L-002", "L-003", "L-004", "L-005"}, "the two waits moved their lines to Waiting"
    assert rows["L-002"]["why"] == ["due-soon"]


def test_overview_lists_done_items_still_in_the_file(board):
    board("done", "L-001", at="2026-12-01T09:00:00")
    (board.dir / "todo.md").write_text(BOARD, encoding="utf-8")  # put back by hand after done moved it out
    out = board("overview", at="2026-12-01T10:00:00")[1]
    assert out["done_but_listed"] == ["L-001"]
    assert "L-001" not in [row["item"] for row in out["rows"]]


def test_overview_refuses_a_bad_due_date(board):
    code, _, err = board("overview", "--due", "ABC-1=soon", at="2026-12-01T10:00:00")
    assert code == 1 and "ABC-1" in err


def test_overview_keeps_every_repeated_due(board):
    code, out, _ = board("overview", "--due", "ABC-1=2026-12-03", "--due", "L-002=2026-11-28",
                         at="2026-12-01T10:00:00")
    assert code == 0
    rows = {row["item"]: row for row in out["rows"]}
    assert rows["ABC-1"]["due"] == "2026-12-03"
    assert rows["L-002"]["due"] == "2026-11-28" and "late" in rows["L-002"]["why"]


def section_ids(todo, name):
    text = (todo.dir / "todo.md").read_text(encoding="utf-8")
    body = text.split(f"## {name}\n", 1)[1].split("\n## ", 1)[0]
    return [line[2:].split(" · ")[0].strip("[]").split("](")[0] for line in body.splitlines() if line.startswith("- ")]


@pytest.fixture
def plain(todo):
    """The board with no event recorded, so every line is where BOARD puts it."""
    todo.dir.mkdir(parents=True, exist_ok=True)
    (todo.dir / "todo.md").write_text(BOARD, encoding="utf-8")
    return todo


@pytest.fixture
def hurried(plain, script_command):
    """`plain`, giving up on a held lock after 0.2 s in place of the 5 a user waits."""
    plain.script = InProcess(script_command("todo.py")[-1])
    assert plain.script.module.LOCK_WAIT == 5
    plain.script.module.LOCK_WAIT = 0.2
    return plain


def test_move_puts_one_line_in_a_section_and_leaves_the_rest_alone(plain):
    code, out, _ = plain("move", "L-003", "now")
    assert code == 0 and out == {"item": "L-003", "from": "next", "section": "now", "position": 3, "moved": True}
    assert section_ids(plain, "Now") == ["ABC-1", "L-001", "L-003"] and section_ids(plain, "Next") == ["L-002"]
    assert plain("move", "L-005", "Now", "--top")[1]["position"] == 1
    assert plain("move", "L-002", "now", "--before", "L-001")[1]["position"] == 3
    assert plain("move", "L-004", "now", "--after", "ABC-1")[1]["position"] == 3
    assert section_ids(plain, "Now") == ["L-005", "ABC-1", "L-004", "L-002", "L-001", "L-003"]
    assert section_ids(plain, "Next") == [] == section_ids(plain, "Later")
    assert plain("move", "L-003", "later")[1]["position"] == 1, "an empty section takes the line under its heading"
    after = (plain.dir / "todo.md").read_text(encoding="utf-8")
    assert sorted(after.splitlines()) == sorted(BOARD.splitlines()), "no line was changed, added, or lost"
    assert plain("move", "L-003", "later")[1]["moved"] is False


@pytest.mark.parametrize(("args", "reason"), [
    (("move", "L-404", "now"), "L-404 is not listed in todo.md"),
    (("move", "L-001", "soon"), "'soon' is not a section"),
    (("move", "L-001", "next", "--before", "L-004"), "L-004 is not in next"),
    (("move", "L-001", "now", "--after", "L-001"), "cannot be placed before or after itself"),
    (("next", "L-404", "x"), "L-404 is not listed in todo.md"),
    (("next", "L-001", "a · b"), "cannot hold ' · '"),
    (("next", "L-001", "  "), "next takes one line of text"),
])
def test_board_edits_refuse_what_they_cannot_place(plain, args, reason):
    code, _, err = plain(*args)
    assert code == 1 and reason in err
    assert (plain.dir / "todo.md").read_text(encoding="utf-8") == BOARD, "a refusal writes nothing"


def test_move_refuses_an_item_listed_twice(plain):
    with (plain.dir / "todo.md").open("a", encoding="utf-8") as handle:
        handle.write("- L-001 · name: again · from: personal\n")
    code, _, err = plain("move", "L-001", "next")
    assert code == 1 and "L-001 is listed 2 times in todo.md (lines 5, 16)" in err


def test_next_sets_the_field_and_adds_it_before_the_origin_when_missing(plain):
    code, out, _ = plain("next", "ABC-1", "ask for the second review")
    assert code == 0 and out == {"item": "ABC-1", "next": "ask for the second review", "was": "open the PR",
                                 "changed": True}
    lines = (plain.dir / "todo.md").read_text(encoding="utf-8").splitlines()
    assert lines[3] == "- [ABC-1](https://tracker.example/ABC-1) · next: ask for the second review · from: team"
    with (plain.dir / "todo.md").open("a", encoding="utf-8") as handle:
        handle.write("- L-009 · name: no next yet · from: team · cx: S\n- L-010 · name: bare\n")
    assert plain("next", "L-009", "start")[1]["was"] is None
    assert plain("next", "L-010", "start")[0] == 0
    text = (plain.dir / "todo.md").read_text(encoding="utf-8")
    assert "- L-009 · name: no next yet · next: start · from: team · cx: S\n" in text
    assert "- L-010 · name: bare · next: start\n" in text


def test_wait_moves_the_line_to_waiting_and_says_so(plain):
    code, out, _ = plain("wait", "ABC-1", "--by", "reviewer", at="2026-11-30T09:00:00")
    assert code == 0 and out[0]["state"] == "waiting"
    assert out[0]["board"] == {"moved": True, "section": "waiting", "from": "now"}
    assert section_ids(plain, "Now") == ["L-001"] and section_ids(plain, "Waiting") == ["L-004", "ABC-1"]


def test_wait_for_an_item_off_the_board_is_recorded_and_reported(plain):
    code, out, _ = plain("wait", "L-404", "--by", "qa", at="2026-11-30T09:00:00")
    assert code == 0 and out[0]["state"] == "waiting", "the event is the record; the board only follows it"
    assert out[0]["board"]["moved"] is False
    assert out[0]["board"]["why"].startswith("L-404 is not listed in todo.md. The event is recorded: do not run")
    assert (plain.dir / "todo.md").read_text(encoding="utf-8") == BOARD


def test_wait_without_a_board_still_records_and_says_why_nothing_moved(todo):
    code, out, _ = todo("wait", "L-001", "--by", "qa", at="2026-11-30T09:00:00")
    assert code == 0 and out[0]["state"] == "waiting"
    assert out[0]["board"]["moved"] is False and "todo file not found" in out[0]["board"]["why"]


def test_status_and_stop_take_an_item_nothing_was_recorded_for(todo):
    """A session that never ran `start` is asked to stop, or asked for its state: neither is an error."""
    assert todo("status", "L-777") == (0, [{"item": "L-777", "state": "idle", "recorded": False}], "")
    code, out, _ = todo("stop", "L-777", at="2026-11-30T09:00:00")
    assert code == 0 and out == [{"item": "L-777", "state": "idle", "recorded": False,
                                  "note": "no open work period; nothing recorded"}]
    assert not (todo.dir / "events.jsonl").exists() or (todo.dir / "events.jsonl").read_text() == ""
    todo("start", "L-001", at="2026-11-30T09:00:00")
    todo("wait", "L-001", "--by", "qa", at="2026-11-30T09:10:00")
    code, out, _ = todo("stop", "L-001", at="2026-11-30T09:20:00")
    assert code == 0 and out[0]["state"] == "waiting" and "nothing recorded" in out[0]["note"]
    assert "recorded" not in todo("status", "L-001")[1][0], "only an id with no event at all says recorded: false"
    events = [json.loads(line)["event"] for line in (todo.dir / "events.jsonl").read_text().splitlines()]
    assert events == ["start", "wait"], "a stop after a wait adds no event"


def test_edits_made_at_the_same_time_all_land(plain, run_script, tmp_path):
    """Sessions that share one board each change their own line; none may write over another's."""
    import subprocess
    import sys
    from pathlib import Path
    script = Path(__file__).resolve().parents[1] / "skills" / "jsmd" / "scripts" / "todo.py"
    listed = ["ABC-1", "L-001", "L-002", "L-003", "L-005"]
    jobs = [("next", item, f"step {n} for {item}") for n, item in enumerate(listed)]
    jobs += [("move", "L-004", "now"), ("move", "L-005", "next")]
    for _ in range(8):
        (plain.dir / "todo.md").write_text(BOARD, encoding="utf-8")
        running = [subprocess.Popen([sys.executable, str(script), "--config", str(tmp_path / "config.json"), *job],
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE) for job in jobs]
        assert [process.wait(timeout=20) for process in running] == [0] * len(jobs)
        for process in running:
            process.stdout.close()
            process.stderr.close()
        text = (plain.dir / "todo.md").read_text(encoding="utf-8")
        assert all(f"next: step {n} for {item}" in text for n, (_, item, _) in enumerate(jobs[:5]))
        assert "L-004" in section_ids(plain, "Now") and "L-005" in section_ids(plain, "Next")
        assert len([line for line in text.splitlines() if line.startswith("- ")]) == 6


# ---- what the level 5 review broke: every case below lost or misplaced a line, or failed after recording

def write_board(todo, text):
    todo.dir.mkdir(parents=True, exist_ok=True)
    data = text if isinstance(text, bytes) else text.encode("utf-8")
    (todo.dir / "todo.md").write_bytes(data)
    return todo.dir / "todo.md"


def events(todo):
    path = todo.dir / "events.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


NOTES = """# todo

## Now
- L-1 · name: deploy · next: ship
  - the staging key rotates on Friday
\t- ask the owner first
- L-2 · name: cache

## Next

## Waiting
- L-3 · name: export · next: ask infra
  - ticket opened last week

## Later
"""


def test_notes_indented_under_an_item_travel_with_it(todo):
    path = write_board(todo, NOTES)
    assert todo("wait", "L-1", "--by", "qa", at="2026-11-30T09:00:00")[1][0]["board"]["moved"] is True
    text = path.read_text(encoding="utf-8")
    assert "## Now\n- L-2 · name: cache\n" in text, "nothing of L-1 stays behind"
    assert ("- L-3 · name: export · next: ask infra\n  - ticket opened last week\n"
            "- L-1 · name: deploy · next: ship\n  - the staging key rotates on Friday\n"
            "\t- ask the owner first\n") in text
    assert todo("move", "L-3", "now", "--before", "L-2")[0] == 0
    moved = "## Now\n- L-3 · name: export · next: ask infra\n  - ticket opened last week\n- L-2"
    assert moved in path.read_text("utf-8")
    assert sorted(path.read_text("utf-8").splitlines()) == sorted(NOTES.splitlines())


def test_a_heading_that_is_not_one_of_the_four_ends_the_section(todo):
    path = write_board(todo, "## Now\n- L-1 · name: a\n\n## Next (this week)\n- L-2 · name: b\n\n## Waiting\n\n"
                             "## Later\n- L-3 · name: c\n\n# Archive\n- L-9 · name: old\n\n### Notes\n- a note\n")
    code, _, err = todo("move", "L-1", "next")
    assert code == 1 and "todo.md has no `## Next` section" in err
    assert todo("move", "L-2", "now")[0] == 1, "a line under a heading that is no section is on no section"
    assert todo("move", "L-9", "now")[0] == 1
    assert todo("move", "L-1", "later")[1] == {"item": "L-1", "from": "now", "section": "later", "position": 2,
                                               "moved": True}
    assert "## Later\n- L-3 · name: c\n- L-1 · name: a\n\n# Archive\n- L-9 · name: old\n" in path.read_text("utf-8")
    assert todo("limits")[1]["now"]["count"] == 0
    assert todo("overview")[1]["rows"] == [], "Later is not shown, and the archive is no section"


def test_a_board_that_is_a_link_stays_one_and_the_real_file_gets_the_edit(todo, tmp_path):
    real = tmp_path / "synced" / "todo.md"
    real.parent.mkdir()
    real.write_text(BOARD, encoding="utf-8")
    todo.dir.mkdir(parents=True)
    (todo.dir / "todo.md").symlink_to(real)
    assert todo("move", "L-002", "now")[0] == 0 and todo("next", "L-001", "review it")[0] == 0
    assert (todo.dir / "todo.md").is_symlink()
    assert "next: review it" in real.read_text(encoding="utf-8")
    assert section_ids(todo, "Now") == ["ABC-1", "L-001", "L-002"]
    assert sorted(p.name for p in real.parent.iterdir()) == [".todo.lock", "todo.md"], (
        "the lock sits beside the real file, and no draft is left there")
    assert [p.name for p in todo.dir.iterdir()] == ["todo.md"]


def test_the_board_keeps_its_permissions_and_a_read_only_one_is_refused(todo):
    import os
    import stat
    path = write_board(todo, BOARD)
    for mode in (0o640, 0o600):  # neither is what a new file gets by default
        os.chmod(path, mode)
        assert todo("next", "L-001", f"x{mode}")[0] == 0
        assert stat.S_IMODE(path.stat().st_mode) == mode
    if os.geteuid() != 0:
        os.chmod(path, 0o444)
        before = path.read_bytes()
        code, _, err = todo("next", "L-001", "y")
        assert code == 1 and "is read-only; the board was not changed" in err and path.read_bytes() == before
        assert stat.S_IMODE(path.stat().st_mode) == 0o444


def test_line_endings_and_a_missing_final_newline_are_kept(todo):
    crlf = BOARD.replace("\n", "\r\n").encode("utf-8")
    path = write_board(todo, crlf)
    assert todo("move", "L-002", "now")[0] == 0 and todo("next", "L-003", "ping")[0] == 0
    after = path.read_bytes()
    assert after.count(b"\r\n") == crlf.count(b"\r\n") and after.count(b"\n") == crlf.count(b"\n")
    assert b"next: ping \xc2\xb7 from: team\r\n" in after
    lone = ("## Now\n- L-1 · desc: a\rb · next: x\n- L-2 · name: b\n## Next\n## Waiting\n## Later\n"
            "- L-3 · name: last")
    path = write_board(todo, lone)
    assert todo("move", "L-2", "next")[0] == 0
    assert "- L-1 · desc: a\rb · next: x\n" in path.read_bytes().decode("utf-8"), "a lone CR stays a lone CR"
    assert path.read_bytes().endswith(b"- L-3 \xc2\xb7 name: last"), "the file still has no final newline"
    assert todo("move", "L-3", "now")[0] == 0 and todo("move", "L-1", "later")[0] == 0
    text = path.read_bytes().decode("utf-8")
    assert text.endswith("## Later\n- L-1 · desc: a\rb · next: x") and "## Now\n- L-3 · name: last\n## Next" in text
    crlf_open = b"## Now\r\n- L-1 \xc2\xb7 name: a\r\n## Next\r\n## Waiting\r\n## Later\r\n- L-2 \xc2\xb7 name: b"
    path = write_board(todo, crlf_open)
    assert todo("move", "L-2", "now")[0] == 0
    assert path.read_bytes() == (b"## Now\r\n- L-1 \xc2\xb7 name: a\r\n- L-2 \xc2\xb7 name: b\r\n## Next\r\n"
                                 b"## Waiting\r\n## Later")


@pytest.mark.parametrize("text", ["call Ana - GHOST-1", "one\x0ctwo", "first\nsecond", "ship ·", "· ship", "a\rb"])
def test_next_refuses_a_text_that_would_break_the_line(plain, text):
    code, _, err = plain("next", "L-001", text)
    assert code == 1 and ("one line of text" in err or "separates the fields" in err)
    assert (plain.dir / "todo.md").read_text(encoding="utf-8") == BOARD


def test_next_fills_an_empty_next_field_instead_of_adding_a_second(todo):
    path = write_board(todo, "## Now\n- L-2 · name: b · next: · from: team\n## Next\n## Waiting\n## Later\n")
    assert todo("next", "L-2", "go")[1] == {"item": "L-2", "next": "go", "was": "", "changed": True}
    assert "- L-2 · name: b · next: go · from: team\n" in path.read_text(encoding="utf-8")


def test_a_separator_typed_by_hand_inside_a_line_is_not_a_line_break_for_the_readers(todo):
    write_board(todo, "## Now\n- L-1 · name: a · next: call - GHOST-1 · due: 2026-12-03\n## Next\n## Waiting\n"
                      "## Later\n")
    rows = todo("overview", at="2026-12-10T10:00:00")[1]["rows"]
    assert [row["item"] for row in rows] == ["L-1"] and rows[0]["late"] is True


def test_wait_reports_a_board_it_cannot_follow_and_records_once(todo):
    """The event is written first. A board step that fails must not look like a failed command: the retry would
    record a second wait and restart the nudge clock."""
    write_board(todo, b"## Now\n- L-1 \xc2\xb7 name: caf\xe9 \xc2\xb7 next: x\n## Next\n## Waiting\n## Later\n")
    code, out, err = todo("wait", "L-1", "--by", "qa", at="2026-11-30T09:00:00")
    assert code == 0 and err == "" and out[0]["state"] == "waiting"
    assert out[0]["board"]["moved"] is False and "is not valid UTF-8" in out[0]["board"]["why"]
    assert [event["event"] for event in events(todo)] == ["wait"]
    code, _, err = todo("move", "L-1", "next")
    assert code == 1 and err.startswith("refused:") and "is not valid UTF-8" in err, "no traceback from an edit"


def test_back_returns_the_line_to_the_section_the_wait_took_it_from(plain):
    plain("wait", "L-002", "--by", "qa", at="2026-11-30T09:00:00")
    plain("wait", "ABC-1", "--by", "reviewer", at="2026-11-30T09:00:00")
    assert [event.get("from") for event in events(plain)] == ["next", "now"]
    code, out, _ = plain("back", "L-002", at="2026-12-01T09:00:00")
    assert code == 0 and out[0]["board"] == {"moved": True, "section": "next", "from": "waiting"}
    assert plain("back", "ABC-1", at="2026-12-01T09:00:00")[1][0]["board"]["section"] == "now"
    assert section_ids(plain, "Now") == ["L-001", "ABC-1"] and section_ids(plain, "Next") == ["L-003", "L-002"]
    assert section_ids(plain, "Waiting") == ["L-004"]


def test_back_leaves_a_line_it_has_no_place_for_and_says_why(plain):
    plain("wait", "L-004", "--by", "infra", at="2026-11-30T09:00:00")  # already under Waiting: no place recorded
    out = plain("back", "L-004", at="2026-12-01T09:00:00")[1][0]
    assert out["state"] == "idle" and out["board"]["moved"] is False and "no section is recorded" in out["board"]["why"]
    plain("wait", "L-001", "--by", "qa", at="2026-11-30T09:00:00")
    plain("move", "L-001", "later")
    out = plain("back", "L-001", at="2026-12-01T09:00:00")[1][0]
    assert out["board"] == {"moved": False, "why": "the line is not under Waiting"}
    assert section_ids(plain, "Later") == ["L-005", "L-001"]


def test_an_item_already_in_place_is_not_moved_and_the_file_is_not_rewritten(todo):
    path = write_board(todo, "## Now\n\n## Next\n\n## Waiting\n\n- L-1 · name: a\n\n## Later\n- L-2 · name: b\n")
    before, inode = path.read_bytes(), path.stat().st_ino
    out = todo("wait", "L-1", "--by", "qa", at="2026-11-30T09:00:00")[1][0]
    assert out["board"] == {"moved": False, "section": "waiting", "from": "waiting", "why": "already under Waiting"}
    assert todo("move", "L-2", "later")[1]["moved"] is False
    assert todo("move", "L-2", "later", "--top")[1]["moved"] is False
    assert todo("next", "L-2", "x")[0] == 0 and todo("next", "L-2", "x")[1]["changed"] is False
    assert path.read_bytes() == before.replace(b"name: b", b"name: b \xc2\xb7 next: x")
    inode = path.stat().st_ino
    todo("next", "L-2", "x")
    assert path.stat().st_ino == inode, "an edit that changes nothing writes nothing"


def load_todo():
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location(
        "todo_script", Path(__file__).resolve().parents[1] / "skills" / "jsmd" / "scripts" / "todo.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_an_edit_by_hand_between_the_read_and_the_rename_is_not_lost(todo, monkeypatch):
    module, path = load_todo(), write_board(todo, BOARD)
    real, done = module.shutil.copymode, []

    def copymode(source, target):
        if not done:  # another writer, which takes no lock, adds an item after this edit read the file
            done.append(path.write_text(path.read_text(encoding="utf-8") + "- L-900 · name: added by hand\n", "utf-8"))
        return real(source, target)

    monkeypatch.setattr(module.shutil, "copymode", copymode)
    assert module.set_next(path, "L-001", "y")["changed"] is True
    text = path.read_text(encoding="utf-8")
    assert "- L-900 · name: added by hand\n" in text and "next: y" in text

    monkeypatch.setattr(module.shutil, "copymode", lambda source, target: path.write_text(
        path.read_text(encoding="utf-8") + "- again\n", "utf-8"))
    with pytest.raises(module.Refused, match="kept changing"):
        module.set_next(path, "L-001", "z")
    assert "next: z" not in path.read_text(encoding="utf-8")
    assert sorted(p.name for p in todo.dir.iterdir()) == [".todo.lock", "todo.md"], "no draft is left"


def test_an_interrupted_edit_leaves_the_board_whole_and_no_draft(todo, monkeypatch):
    module, path = load_todo(), write_board(todo, BOARD)

    def interrupted(source, target):
        raise KeyboardInterrupt

    monkeypatch.setattr(module.os, "replace", interrupted)
    with pytest.raises(KeyboardInterrupt):
        module.move(path, "L-001", "later")
    assert path.read_text(encoding="utf-8") == BOARD
    assert sorted(p.name for p in todo.dir.iterdir()) == [".todo.lock", "todo.md"]


@pytest.mark.skipif(__import__("os").name != "posix", reason="needs flock")
def test_a_lock_held_too_long_is_refused_and_a_wait_is_still_recorded_once(hurried):
    import fcntl
    import time
    with (hurried.dir / ".todo.lock").open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        started = time.monotonic()
        code, _, err = hurried("move", "L-001", "later")
        assert code == 1 and "has held the board's lock" in err and time.monotonic() - started < 2
        code, out, _ = hurried("wait", "L-001", "--by", "qa", at="2026-11-30T09:00:00")
        assert code == 0 and out[0]["board"]["moved"] is False and "lock" in out[0]["board"]["why"]
    assert (hurried.dir / "todo.md").read_text(encoding="utf-8") == BOARD
    assert [event["event"] for event in events(hurried)] == ["wait"]


@pytest.mark.skipif(__import__("os").name != "posix", reason="needs flock")
def test_a_back_recorded_while_a_wait_waits_for_the_lock_keeps_the_line_out_of_waiting(plain, script_command):
    """Both record, then wait for the lock; whichever moves first, the line ends where the last event puts it."""
    import fcntl
    import subprocess
    import time

    def start(*args):
        return subprocess.Popen(script_command("todo.py", "--config", plain.config, *args), stdout=subprocess.PIPE,
                                encoding="utf-8")

    def recorded(count):
        deadline = time.monotonic() + 4
        while len(events(plain)) < count and time.monotonic() < deadline:
            time.sleep(0.05)

    with (plain.dir / ".todo.lock").open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        waiting = start("wait", "L-001", "--by", "qa")
        recorded(1)
        back = start("back", "L-001")
        recorded(2)
    boards = [json.loads(process.communicate(timeout=10)[0])[0]["board"] for process in (waiting, back)]
    assert [board["moved"] for board in boards] == [False, False], boards
    assert (plain.dir / "todo.md").read_text(encoding="utf-8") == BOARD


# ---- second review

def test_a_note_paragraph_after_a_blank_line_and_an_unindented_line_belong_to_the_item(todo):
    path = write_board(todo, "## Now\n- L-1 · name: a\n  steps:\n\n  1. rotate the key\n  2. run the job\n"
                             "- L-2 · name: b\ncontinues on the next line\n\n## Next\n- L-3 · name: c\n"
                             "  owner said:\n\n  wait for the audit\n\nloose text of the section\n"
                             "## Waiting\n## Later\n")
    assert todo("move", "L-1", "next")[0] == 0
    text = path.read_text(encoding="utf-8")
    assert text.startswith("## Now\n- L-2 · name: b\ncontinues on the next line\n\n## Next\n")
    assert ("- L-3 · name: c\n  owner said:\n\n  wait for the audit\n"
            "- L-1 · name: a\n  steps:\n\n  1. rotate the key\n  2. run the job\n\n"
            "loose text of the section\n") in text
    assert todo("move", "L-2", "later")[0] == 0
    assert path.read_text("utf-8").endswith("## Later\n- L-2 · name: b\ncontinues on the next line\n")


def test_a_deeper_heading_stays_inside_its_section(todo):
    """Groups under `###` are part of Now; the first fix ended the section there and the readers lost the items."""
    path = write_board(todo, "## Now\n### Payments\n- L-1 · name: a · prio: P1\n- L-2 · name: b\n### Tooling\n"
                             "- L-3 · name: c\n\n## Now\n- L-4 · name: again under a repeated heading\n\n## Next\n"
                             "## Waiting\n## Later\n")
    assert todo("limits")[1]["now"]["count"] == 4
    assert todo("move", "L-2", "next")[0] == 0 and todo("move", "L-2", "now")[1]["position"] == 4
    moved = "### Tooling\n- L-3 · name: c\n\n## Now\n- L-4 · name: again under a repeated heading\n- L-2"
    assert moved in path.read_text("utf-8")


def test_a_board_with_old_style_line_ends_is_still_read_and_kept(todo):
    board = b"## Now\r- L-1 \xc2\xb7 name: a\r- L-2 \xc2\xb7 name: b\r## Next\r## Waiting\r## Later\r"
    path = write_board(todo, board)
    assert todo("limits")[1]["now"]["count"] == 2
    assert todo("move", "L-1", "later")[0] == 0
    assert path.read_bytes() == (b"## Now\r- L-2 \xc2\xb7 name: b\r## Next\r## Waiting\r## Later\r"
                                 b"- L-1 \xc2\xb7 name: a\r")


def test_a_second_wait_keeps_the_place_to_go_back_to_and_the_order_under_waiting(plain):
    plain("wait", "ABC-1", "--by", "qa", at="2026-11-30T09:00:00")
    plain("wait", "L-002", "--by", "qa", at="2026-11-30T09:01:00")
    assert section_ids(plain, "Waiting") == ["L-004", "ABC-1", "L-002"]
    out = plain("wait", "ABC-1", "--by", "infra", at="2026-11-30T10:00:00")[1][0]
    assert out["board"]["why"] == "already under Waiting" and out["waiting"]["by"] == "infra"
    assert section_ids(plain, "Waiting") == ["L-004", "ABC-1", "L-002"], "the line keeps its place in the section"
    assert plain("back", "ABC-1", at="2026-12-01T09:00:00")[1][0]["board"]["section"] == "now"
    assert section_ids(plain, "Now") == ["L-001", "ABC-1"]


def test_a_board_with_a_hard_link_is_refused(todo, tmp_path):
    import os
    path = write_board(todo, BOARD)
    os.link(path, tmp_path / "other-name.md")
    code, _, err = todo("next", "L-001", "x")
    assert code == 1 and "has a hard link" in err and "the board was not changed" in err
    assert (tmp_path / "other-name.md").read_text(encoding="utf-8") == BOARD == path.read_text(encoding="utf-8")


def test_a_draft_left_by_a_killed_edit_is_removed_by_the_next_one(plain):
    left = plain.dir / ".todo.x1y2z3.tmp"
    left.write_text("half a board", encoding="utf-8")
    assert plain("next", "L-001", "x")[0] == 0
    assert sorted(p.name for p in plain.dir.iterdir()) == [".todo.lock", "todo.md"]


def test_every_path_to_one_board_takes_the_same_lock(todo, tmp_path):
    """A link and the file it points to are one board: edits through both must not write over each other."""
    import subprocess
    import sys
    from pathlib import Path
    script = Path(__file__).resolve().parents[1] / "skills" / "jsmd" / "scripts" / "todo.py"
    real = tmp_path / "real"
    real.mkdir()
    items = [f"L-{n:03d}" for n in range(24)]
    todo.dir.mkdir(parents=True)
    (todo.dir / "todo.md").symlink_to(real / "todo.md")
    for round_number in range(4):
        (real / "todo.md").write_text("## Now\n" + "".join(f"- {item} · name: n\n" for item in items)
                                      + "## Next\n## Waiting\n## Later\n", encoding="utf-8")
        running = [subprocess.Popen([sys.executable, str(script), "--config", str(tmp_path / "config.json"), "--dir",
                                     str(real if number % 2 else todo.dir), "next", item, f"r{round_number}-{item}"],
                                    stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
                   for number, item in enumerate(items)]
        failed = [process.stderr.read().decode() for process in running if process.wait(timeout=60) != 0]
        for process in running:
            process.stderr.close()
        text = (real / "todo.md").read_text(encoding="utf-8")
        missing = [item for item in items if f"- {item} · name: n · next: r{round_number}-{item}\n" not in text]
        assert not failed and not missing, (failed[:1], missing)


def test_wait_with_a_lock_file_it_cannot_open_is_still_one_recorded_event(plain):
    import os
    if os.geteuid() == 0:
        pytest.skip("needs a file the user cannot open")
    (plain.dir / ".todo.lock").touch()
    os.chmod(plain.dir / ".todo.lock", 0)
    code, out, err = plain("wait", "L-001", "--by", "qa", at="2026-11-30T09:00:00")
    assert code == 0 and err == "" and out[0]["board"]["moved"] is False
    why = out[0]["board"]["why"]
    assert "cannot lock the board" in why and "do not run the command again" in why
    assert [event["event"] for event in events(plain)] == ["wait"]
    code, _, err = plain("move", "L-001", "later")
    assert code == 1 and err.startswith("refused: cannot lock the board")


def test_an_edit_that_cannot_write_beside_the_board_is_refused_with_a_reason(todo, tmp_path):
    import os
    if os.geteuid() == 0:
        pytest.skip("needs a folder the user cannot write to")
    real = tmp_path / "real"
    real.mkdir()
    (real / "todo.md").write_text(BOARD, encoding="utf-8")
    (real / ".todo.lock").touch()
    todo.dir.mkdir(parents=True)
    (todo.dir / "todo.md").symlink_to(real / "todo.md")
    os.chmod(real, 0o555)
    try:
        code, _, err = todo("next", "L-001", "x")
    finally:
        os.chmod(real, 0o755)
    assert code == 1 and err.startswith("refused: cannot write beside") and "Traceback" not in err
    os.chmod(real / "todo.md", 0o444)
    code, _, err = todo("next", "L-001", "x")
    assert code == 1 and "is read-only" in err, "the file behind the link is the one checked"


# ---- done moves the item to the day file; a second start records nothing

DAY_WITH_START = """# 2026-11-30

## Start
Now:
1. L-001 · you · due today

## End
Clock: 0:00
"""


def test_done_moves_the_item_and_its_notes_to_the_day_file(todo):
    write_board(todo, NOTES)
    code, out, err = todo("done", "L-1", at="2026-11-30T18:00:00")
    assert (code, err) == (0, "") and out[0]["state"] == "done"
    day = todo.dir / "days" / "2026-11-30.md"
    assert out[0]["board"] == {"moved": True, "from": "now", "to": str(day)}
    assert (todo.dir / "todo.md").read_text(encoding="utf-8") == NOTES.replace(
        "- L-1 · name: deploy · next: ship\n  - the staging key rotates on Friday\n\t- ask the owner first\n", "")
    assert day.read_text(encoding="utf-8") == ("# 2026-11-30\n\n## Done\n- L-1 · name: deploy · next: ship\n"
                                               "  - the staging key rotates on Friday\n\t- ask the owner first\n")
    assert [event["event"] for event in events(todo)] == ["done"]


def test_done_puts_the_section_where_the_day_file_has_room_for_it(todo):
    write_board(todo, BOARD)
    day = todo.dir / "days" / "2026-11-30.md"
    day.parent.mkdir(parents=True)
    day.write_text(DAY_WITH_START, encoding="utf-8")
    assert todo("done", "L-001", at="2026-11-30T18:00:00")[0] == 0
    assert todo("done", "L-003", at="2026-11-30T18:05:00")[0] == 0
    text = day.read_text(encoding="utf-8")
    assert text == DAY_WITH_START.replace("\n## End", "\n## Done\n" + BOARD.splitlines()[4] + "\n"
                                          + BOARD.splitlines()[8] + "\n\n## End")
    crlf = todo.dir / "days" / "2026-12-01.md"
    crlf.write_bytes(b"# 2026-12-01\r\n\r\n## Done\r\n- L-9 \xc2\xb7 name: z\r\n\r\n## End")
    assert todo("done", "L-002", at="2026-12-01T18:00:00")[0] == 0
    assert crlf.read_bytes() == ("# 2026-12-01\r\n\r\n## Done\r\n- L-9 · name: z\r\n"
                                 + BOARD.splitlines()[7] + "\r\n\r\n## End").encode("utf-8")
    loose = todo.dir / "days" / "2026-12-02.md"
    loose.write_text("# 2026-12-02\n\nnotes with no end", encoding="utf-8")
    assert todo("done", "L-004", at="2026-12-02T18:00:00")[0] == 0
    assert loose.read_text(encoding="utf-8") == ("# 2026-12-02\n\nnotes with no end\n\n## Done\n"
                                                 + BOARD.splitlines()[11] + "\n")


def test_done_for_an_item_off_the_board_is_recorded_and_moves_nothing(plain):
    code, out, _ = plain("done", "L-404", at="2026-11-30T18:00:00")
    assert code == 0 and out[0]["state"] == "done"
    assert out[0]["board"] == {"moved": False, "why": "L-404 is not listed in todo.md; nothing to move"}
    assert not (plain.dir / "days").exists() and (plain.dir / "todo.md").read_text(encoding="utf-8") == BOARD
    code, _, err = plain("done", "L-404", at="2026-11-30T18:01:00")
    assert code == 1 and "already done" in err


def test_done_that_cannot_write_the_day_file_leaves_the_board_and_runs_again_without_a_second_event(plain):
    import os
    if os.geteuid() == 0:
        pytest.skip("root writes anywhere")
    days = plain.dir / "days"
    days.mkdir()
    os.chmod(days, 0o555)
    try:
        code, out, err = plain("done", "L-001", at="2026-11-30T18:00:00")
        assert (code, err) == (0, "") and out[0]["state"] == "done"
        assert out[0]["board"]["moved"] is False and "run done again" in out[0]["board"]["why"]
        assert (plain.dir / "todo.md").read_text(encoding="utf-8") == BOARD, "neither file changed"
    finally:
        os.chmod(days, 0o755)
    code, out, _ = plain("done", "L-001", at="2026-11-30T18:05:00")
    assert code == 0 and out[0]["note"] == "already done; nothing recorded" and out[0]["board"]["moved"] is True
    assert "L-001" not in (plain.dir / "todo.md").read_text(encoding="utf-8")
    assert (days / "2026-11-30.md").read_text(encoding="utf-8").count("L-001") == 1
    assert [event["event"] for event in events(plain)] == ["done"]


def test_done_does_not_add_a_line_the_day_file_already_has(plain):
    day = plain.dir / "days" / "2026-11-30.md"
    day.parent.mkdir()
    day.write_text("# 2026-11-30\n\n## Done\n" + BOARD.splitlines()[4] + "\n", encoding="utf-8")
    assert plain("done", "L-001", at="2026-11-30T18:00:00")[1][0]["board"]["moved"] is True
    assert day.read_text(encoding="utf-8").count("L-001") == 1
    assert "L-001" not in (plain.dir / "todo.md").read_text(encoding="utf-8")


def test_done_keeps_a_linked_day_file_a_link_and_its_permissions(plain, tmp_path):
    import os
    import stat
    real = tmp_path / "synced" / "2026-11-30.md"
    real.parent.mkdir()
    real.write_text("# 2026-11-30\n", encoding="utf-8")
    os.chmod(real, 0o640)
    (plain.dir / "days").mkdir()
    (plain.dir / "days" / "2026-11-30.md").symlink_to(real)
    assert plain("done", "L-001", at="2026-11-30T18:00:00")[1][0]["board"]["moved"] is True
    assert (plain.dir / "days" / "2026-11-30.md").is_symlink()
    assert real.read_text(encoding="utf-8") == "# 2026-11-30\n\n## Done\n" + BOARD.splitlines()[4] + "\n"
    assert stat.S_IMODE(real.stat().st_mode) == 0o640
    assert sorted(p.name for p in real.parent.iterdir()) == ["2026-11-30.md"], "no draft left"


def test_done_under_a_held_lock_is_recorded_once_and_changes_no_file(hurried):
    import fcntl
    with (hurried.dir / ".todo.lock").open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        code, out, _ = hurried("done", "L-001", at="2026-11-30T18:00:00")
    assert code == 0 and out[0]["board"]["moved"] is False and "lock" in out[0]["board"]["why"]
    assert (hurried.dir / "todo.md").read_text(encoding="utf-8") == BOARD and not (hurried.dir / "days").exists()
    assert [event["event"] for event in events(hurried)] == ["done"]


def test_done_again_with_other_notes_keeps_them_in_the_day_file(plain):
    """An item done, put back with the same first line and a new note, and done again: the note was in neither
    file, as only the first line was compared."""
    line = BOARD.splitlines()[4]
    assert plain("done", "L-001", at="2026-11-30T10:00:00")[0] == 0
    board = plain.dir / "todo.md"
    board.write_text(board.read_text(encoding="utf-8").replace(
        "## Next\n", "## Next\n" + line + "\n  - reopened: the rollback missed a step\n"), encoding="utf-8")
    assert plain("start", "L-001", at="2026-11-30T11:00:00")[0] == 0
    code, out, _ = plain("done", "L-001", at="2026-11-30T12:00:00")
    assert code == 0 and out[0]["board"]["moved"] is True
    day = (plain.dir / "days" / "2026-11-30.md").read_text(encoding="utf-8")
    assert day == f"# 2026-11-30\n\n## Done\n{line}\n{line}\n  - reopened: the rollback missed a step\n"
    assert "L-001" not in board.read_text(encoding="utf-8")


FENCED = """# todo

## Now
- L-1 · next: run it
  ```
  # setup
  make
- L-2 · prio: P1 · next: after
  ```bash was missing from the README

## Next
- L-3 · next: later
"""


def test_a_fence_is_not_tracked_and_an_indented_comment_ends_no_section(todo):
    """An indented `# setup` is a note, and a fence that never closes swallows nothing: an earlier version tracked
    fences, and one left open under an item took every section after it into the day file."""
    write_board(todo, FENCED)
    code, out, _ = todo("limits")
    assert code == 0 and (out["now"]["count"], out["p1"]["count"]) == (2, 1)
    assert todo("move", "L-3", "now", "--top")[0] == 0
    assert todo("done", "L-2", at="2026-11-30T18:00:00")[1][0]["board"]["moved"] is True
    assert (todo.dir / "days" / "2026-11-30.md").read_text(encoding="utf-8") == (
        "# 2026-11-30\n\n## Done\n- L-2 · prio: P1 · next: after\n  ```bash was missing from the README\n")
    assert (todo.dir / "todo.md").read_text(encoding="utf-8") == (
        "# todo\n\n## Now\n- L-3 · next: later\n- L-1 · next: run it\n  ```\n  # setup\n  make\n\n## Next\n")


def test_a_heading_needs_text_after_its_marks(todo):
    module = load_todo()
    lines = module.split_lines("## Now\n- L-1\n#\n#\t\n- L-2\n##Next\n- L-3\n# Archive\n- L-4\n")
    assert [line_[0] for line_ in module.blocks_of(lines)["Now"]["items"]] == [1, 4, 6]


def test_a_hand_edit_while_the_day_file_is_written_is_not_lost(plain, monkeypatch):
    module, board = load_todo(), plain.dir / "todo.md"
    real, done = module.write_whole, []

    def write_whole(path, text, mode_from, **options):
        if not done:  # a writer that takes no lock adds an item while done writes the day file
            done.append(board.write_text(board.read_text(encoding="utf-8") + "- L-099 · name: by hand\n", "utf-8"))
        return real(path, text, mode_from, **options)

    monkeypatch.setattr(module, "write_whole", write_whole)
    day = plain.dir / "days" / "2026-11-30.md"
    assert module.finish(board, "L-001", day, module.date(2026, 11, 30))["moved"] is True
    text = board.read_text(encoding="utf-8")
    assert "- L-099 · name: by hand\n" in text and "L-001" not in text
    assert day.read_text(encoding="utf-8").count("L-001") == 1


def test_a_hand_edit_to_the_day_file_while_done_writes_it_is_kept(plain, monkeypatch):
    """`routine end` writes its section with no lock; done reads the day file again before its rename."""
    module, board = load_todo(), plain.dir / "todo.md"
    day = plain.dir / "days" / "2026-11-30.md"
    day.parent.mkdir()
    day.write_text("# 2026-11-30\n", encoding="utf-8")
    real, done = module.shutil.copymode, []

    def copymode(source, target):
        if str(source) == str(day.resolve()) and not done:
            done.append(day.write_text(day.read_text(encoding="utf-8") + "\n## End\nClock: 6:10\n", "utf-8"))
        return real(source, target)

    monkeypatch.setattr(module.shutil, "copymode", copymode)
    assert module.finish(board, "L-001", day, module.date(2026, 11, 30))["moved"] is True
    text = day.read_text(encoding="utf-8")
    assert "## End\nClock: 6:10\n" in text and text.count("L-001") == 1 and text.index("## Done") < text.index("## End")


def test_done_stops_when_both_files_change_after_it_wrote_the_day_file(plain, monkeypatch):
    """A redo would have to guess which lines of the edited day file are its own: it stops with the item in both."""
    module, board = load_todo(), plain.dir / "todo.md"
    board.write_text("## Now\n- L-001 · next: a\n  - old note\n", encoding="utf-8")
    day = plain.dir / "days" / "2026-11-30.md"
    real, done = module.os.replace, []

    def replace(source, target):
        result = real(source, target)
        if str(target) == str(day.resolve()) and not done:
            done.append(board.write_text(board.read_text(encoding="utf-8").replace("old", "new"), "utf-8"))
            day.write_text(day.read_text(encoding="utf-8") + "\n## End\nClock: 6:10\n", "utf-8")
        return result

    monkeypatch.setattr(module.os, "replace", replace)
    with pytest.raises(module.Refused, match="L-001 is still on the board"):
        module.finish(board, "L-001", day, module.date(2026, 11, 30))
    assert "new note" in board.read_text(encoding="utf-8")
    assert day.read_text(encoding="utf-8").endswith("- L-001 · next: a\n  - old note\n\n## End\nClock: 6:10\n")


def test_a_note_changed_by_hand_while_the_day_file_is_written_is_filed_once(plain, monkeypatch):
    """The redo starts again from the day file as it was, so the item is filed once, with the note it has now."""
    module, board = load_todo(), plain.dir / "todo.md"
    board.write_text("## Now\n- L-001 · next: a\n  - old note\n- L-002 · next: b\n", encoding="utf-8")
    real, done = module.write_whole, []

    def write_whole(path, text, mode_from, **options):
        result = real(path, text, mode_from, **options)
        if not done:
            done.append(board.write_text(board.read_text(encoding="utf-8").replace("old note", "new note"), "utf-8"))
        return result

    monkeypatch.setattr(module, "write_whole", write_whole)
    day = plain.dir / "days" / "2026-11-30.md"
    assert module.finish(board, "L-001", day, module.date(2026, 11, 30))["moved"] is True
    assert day.read_text(encoding="utf-8") == "# 2026-11-30\n\n## Done\n- L-001 · next: a\n  - new note\n"
    assert board.read_text(encoding="utf-8") == "## Now\n- L-002 · next: b\n"


def test_done_run_again_after_midnight_files_the_item_under_the_day_it_was_done(hurried):
    import fcntl
    with (hurried.dir / ".todo.lock").open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        assert hurried("done", "L-001", at="2026-11-30T23:50:00")[1][0]["board"]["moved"] is False
    code, out, _ = hurried("done", "L-001", at="2026-12-01T00:10:00")
    assert code == 0 and out[0]["board"]["moved"] is True
    assert out[0]["board"]["to"].endswith("2026-11-30.md")
    assert not (hurried.dir / "days" / "2026-12-01.md").exists()
    with (hurried.dir / ".todo.lock").open("a") as handle:  # a retry from another offset keeps the event's day
        fcntl.flock(handle, fcntl.LOCK_EX)
        assert hurried("--now", "2026-12-01T22:30:00-03:00", "done", "L-002")[1][0]["board"]["moved"] is False
    out = hurried("--now", "2026-12-02T10:00:00+00:00", "done", "L-002")[1]
    assert out[0]["board"]["to"].endswith("2026-12-01.md")


def event_kinds(todo):
    return [json.loads(line)["event"] for line in (todo.dir / "events.jsonl").read_text(encoding="utf-8").splitlines()]


def test_a_repeated_wait_on_the_same_person_keeps_since_and_nudges(todo):
    todo("wait", "L-001", "--by", "qa", at="2026-11-30T09:00:00")
    todo("nudge", "L-001", at="2026-12-01T09:00:00")
    code, out, _ = todo("wait", "L-001", "--by", "qa", at="2026-12-02T09:00:00")
    assert code == 0 and out[0]["note"] == "already waiting on qa; nothing recorded"
    waiting = todo("status", "L-001", at="2026-12-02T10:00:00")[1][0]["waiting"]
    assert (waiting["since"], waiting["nudges_done"], waiting["workdays"]) == ("2026-11-30T09:00:00-03:00", 1, 2)
    assert event_kinds(todo) == ["wait", "nudge"]


def test_a_wait_after_work_between_two_waits_starts_again(todo):
    todo("wait", "L-001", "--by", "qa", at="2026-11-30T09:00:00")
    todo("nudge", "L-001", at="2026-11-30T10:00:00")
    todo("start", "L-001", at="2026-12-01T09:00:00")
    todo("wait", "L-001", "--by", "qa", at="2026-12-02T09:00:00")
    waiting = todo("status", "L-001", at="2026-12-02T10:00:00")[1][0]["waiting"]
    assert (waiting["since"], waiting["nudges_done"]) == ("2026-12-02T09:00:00-03:00", 0)


def test_a_replayed_duplicate_wait_keeps_since(todo):
    todo.dir.mkdir(parents=True)
    (todo.dir / "events.jsonl").write_text("".join(json.dumps(e) + "\n" for e in [
        {"ts": "2026-11-30T09:00:00-03:00", "item": "L-001", "event": "wait", "by": "qa"},
        {"ts": "2026-12-01T09:00:00-03:00", "item": "L-001", "event": "nudge"},
        {"ts": "2026-12-02T09:00:00-03:00", "item": "L-001", "event": "wait", "by": "qa"},
    ]), encoding="utf-8")
    waiting = todo("status", "L-001", at="2026-12-02T10:00:00")[1][0]["waiting"]
    assert (waiting["since"], waiting["nudges_done"]) == ("2026-11-30T09:00:00-03:00", 1)


def test_a_repeated_block_with_the_same_note_keeps_since(todo):
    todo("block", "L-001", "--note", "no access", at="2026-11-30T09:00:00")
    code, out, _ = todo("block", "L-001", "--note", "no access", at="2026-12-02T09:00:00")
    assert code == 0 and out[0]["note"] == "already blocked for that reason; nothing recorded"
    assert out[0]["blocked"]["since"] == "2026-11-30T09:00:00-03:00"
    assert event_kinds(todo) == ["block"]


def test_a_block_with_a_new_note_keeps_since_and_shows_the_new_note(todo):
    todo("block", "L-001", "--note", "no access", at="2026-11-30T09:00:00")
    out = todo("block", "L-001", "--note", "server down", at="2026-12-02T09:00:00")[1][0]
    assert out["blocked"] == {"note": "server down", "since": "2026-11-30T09:00:00-03:00", "workdays": 2}
    assert event_kinds(todo) == ["block", "block"]


def test_edits_keep_the_next_id_marker_above_the_sections(todo):
    marker = "<!-- jsmd todo · next id: X-004 -->\n"
    path = write_board(todo, marker + BOARD)
    assert todo("move", "L-003", "now")[0] == 0
    assert todo("next", "L-001", "check the marker")[0] == 0
    assert todo("done", "L-002", at="2026-11-30T09:00:00")[0] == 0
    text = path.read_text(encoding="utf-8")
    assert text.startswith(marker) and text.count("next id:") == 1
    assert section_ids(todo, "Now") == ["ABC-1", "L-001", "L-003"]
    assert section_ids(todo, "Next") == []


LATER_BOARD = """# todo

## Now
## Next
## Waiting
## Later
- L-001 · name: old idea · from: personal
- L-002 · name: new idea · from: personal
- L-003 · name: idea from before the add event · from: personal
"""


def test_later_flags_an_item_untouched_for_30_days(todo):
    write_board(todo, LATER_BOARD)
    assert todo("add", "L-001", at="2026-10-30T09:00:00")[0] == 0
    assert todo("add", "L-002", at="2026-11-29T09:00:00")[0] == 0
    code, out, _ = todo("later", at="2026-11-30T10:00:00")
    assert code == 0
    assert out == [
        {"item": "L-001", "last_event": "2026-10-30T09:00:00-03:00", "days": 31, "stale": True},
        {"item": "L-002", "last_event": "2026-11-29T09:00:00-03:00", "days": 1, "stale": False},
        {"item": "L-003", "last_event": None, "why": "no date"},
    ]
    assert [row["stale"] for row in todo("later", "--days", "40", at="2026-11-30T10:00:00")[1][:2]] == [False, False]


def test_an_item_with_only_an_add_event_is_still_unrecorded(todo):
    code, out, _ = todo("add", "L-009", at="2026-11-30T09:00:00")
    assert code == 0 and out == [{"item": "L-009", "state": "idle", "recorded": False, "note": "add recorded"}]
    assert todo("status", "L-009")[1] == [{"item": "L-009", "state": "idle", "recorded": False}]
    assert todo("status")[1] == []


def test_a_later_event_resets_the_age(todo):
    write_board(todo, LATER_BOARD)
    todo("add", "L-001", at="2026-10-20T09:00:00")
    todo("block", "L-001", "--note", "needs a decision", at="2026-11-29T09:00:00")
    assert todo("later", at="2026-11-30T10:00:00")[1][0]["stale"] is False


def test_add_help_says_what_the_add_event_is_for(run_script):
    out = run_script("todo.py", "add", "--help").stdout
    assert "date a new item in events.jsonl" in out and "record a add event" not in out


@pytest.fixture
def todo_mod(script_command):
    spec = importlib.util.spec_from_file_location("todo_mod", script_command("todo.py")[-1])
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def is_locked(path):
    fcntl = pytest.importorskip("fcntl")
    with path.open("a") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
    return False


@pytest.mark.parametrize("args", [("start", "L-001"), ("add", "--name", "a", "--section", "now")])
def test_a_verb_holds_the_log_from_its_read_to_its_append(todo, todo_mod, monkeypatch, capsys, args):
    """G101: a second start read the log before the first had written to it, and both were recorded. Review of batch 6:
    an `add` took the id of an item whose first event was about to be written."""
    write_board(todo, BOARD)
    held, read, append = [], todo_mod.read_events, todo_mod.append
    lock = todo.dir / ".events.lock"

    def reading(path):
        held.append(("read", is_locked(lock)))
        return read(path)

    def appending(path, records):
        held.append(("append", is_locked(lock)))
        append(path, records)

    monkeypatch.setattr(todo_mod, "read_events", reading)
    monkeypatch.setattr(todo_mod, "append", appending)
    assert todo_mod.main(["--config", str(todo.config), *args]) == 0
    before = held[:held.index(("append", True))]
    assert before[-1] == ("read", True) and before.count(("read", False)) == 1, held  # the one that opens every command


def test_a_log_reached_by_a_link_has_one_lock(todo, todo_mod, tmp_path):
    todo("start", "L-001", at="2026-11-30T09:00:00")
    other = tmp_path / "other"
    other.mkdir()
    (other / "events.jsonl").symlink_to(todo.dir / "events.jsonl")
    with todo_mod.events_lock(other / "events.jsonl"):
        assert is_locked(todo.dir / ".events.lock")


def test_an_add_that_cannot_lock_the_log_leaves_the_board(todo, todo_mod, monkeypatch, capsys):
    pytest.importorskip("fcntl")
    path = write_board(todo, BOARD)
    monkeypatch.setattr(todo_mod, "LOCK_WAIT", 0.1)
    with todo_mod.events_lock(todo.dir / "events.jsonl"):
        assert todo_mod.main(["--config", str(todo.config), "add", "--name", "a", "--section", "now"]) == 1
    assert "the log" in capsys.readouterr().err and path.read_text(encoding="utf-8") == BOARD


def test_an_add_stopped_before_the_board_changes_only_skips_a_number(todo, todo_mod, monkeypatch, capsys):
    """The event goes first: with the line first, a run killed between the two left an undated item, and the retry a
    second one."""
    path = write_board(todo, BOARD)
    real = todo_mod.os.replace
    monkeypatch.setattr(todo_mod.os, "replace", lambda *a: (_ for _ in ()).throw(OSError(5, "I/O error")))
    assert todo_mod.main(["--config", str(todo.config), "add", "--name", "a", "--section", "now"]) == 1
    assert path.read_text(encoding="utf-8") == BOARD
    monkeypatch.setattr(todo_mod.os, "replace", real)
    assert todo("add", "--name", "a", "--section", "now")[1][0]["item"] == "L-007"
    assert section_ids(todo, "Now").count("L-007") == 1 and "L-006" not in path.read_text(encoding="utf-8")


def test_a_wait_after_a_back_whose_line_stayed_keeps_the_section_to_go_back_to(todo):
    write_board(todo, BOARD)
    todo("wait", "L-001", "--by", "qa", at="2026-11-30T09:00:00")
    with (todo.dir / "events.jsonl").open("a", encoding="utf-8") as handle:  # a back that has not moved the line yet
        handle.write(json.dumps({"ts": "2026-11-30T10:00:00-03:00", "item": "L-001", "event": "back"}) + "\n")
    todo("wait", "L-001", "--by", "infra", at="2026-11-30T10:00:01")
    assert events(todo)[-1]["from"] == "now"
    assert todo("back", "L-001", at="2026-11-30T11:00:00")[1][0]["board"]["section"] == "now"


def test_add_with_a_name_takes_the_next_id_and_raises_the_marker(todo):
    """G067: the agent read and raised the marker by hand, so two sessions could take one id."""
    path = write_board(todo, "<!-- jsmd todo · next id: L-007 -->\n" + BOARD)
    code, out, err = todo("add", "--name", "renew the domain", "--section", "next", "--next", "open the registrar",
                          "--from", "personal", "--due", "2026-12-20", at="2026-11-30T09:00:00")
    assert (code, err) == (0, "")
    assert out[0]["item"] == "L-007" and out[0]["section"] == "next" and out[0]["note"] == "add recorded"
    text = path.read_text(encoding="utf-8")
    assert text.startswith("<!-- jsmd todo · next id: L-008 -->\n") and text.count("next id:") == 1
    assert ("- L-007 · name: renew the domain · next: open the registrar · from: personal · due: 2026-12-20\n") in text
    assert section_ids(todo, "Next") == ["L-002", "L-003", "L-007"]
    assert [(e["event"], e["item"]) for e in events(todo)] == [("add", "L-007")]


@pytest.mark.parametrize(("day", "log", "item"), [("L-041", "L-043", "L-044"), ("L-051", "L-043", "L-052")])
def test_add_with_no_marker_starts_past_every_id_ever_used(todo, day, log, item):
    write_board(todo, BOARD)
    (todo.dir / "days").mkdir()
    (todo.dir / "days/2026-11-02.md").write_text(f"# 2026-11-02\n\n## Done\n- {day} · name: old\n", encoding="utf-8")
    todo("start", log, at="2026-11-03T09:00:00")  # removed from the board by hand since
    out = todo("add", "--name", "a", "--section", "later")[1]
    assert out[0]["item"] == item and "from: to-confirm" in out[0]["line"]
    text = (todo.dir / "todo.md").read_text(encoding="utf-8")
    assert text.startswith(f"<!-- jsmd todo · next id: L-0{int(item[2:]) + 1} -->\n# todo\n")


def test_add_reads_only_the_marker_comment_and_the_prefix_in_the_settings(todo):
    path = write_board(todo, "# plans, next id: Y-090\n" + BOARD)
    assert todo("add", "--name", "a", "--section", "now")[1][0]["item"] == "L-006"
    assert "\n# plans, next id: Y-090\n" in path.read_text(encoding="utf-8")
    config = json.loads(todo.config.read_text(encoding="utf-8"))
    config["routine"]["todo"] = {"local_prefix": "HOME"}
    todo.config.write_text(json.dumps(config), encoding="utf-8")
    assert todo("add", "--name", "b", "--section", "now")[1][0]["item"] == "HOME-001"
    text = path.read_text(encoding="utf-8")
    assert text.startswith("<!-- jsmd todo · next id: HOME-002 -->\n") and text.count("jsmd todo · next id") == 1


@pytest.mark.parametrize("verb", ["add", "move", "top"])
def test_an_item_goes_after_the_text_that_opens_an_empty_section(todo, verb):
    """Before it, the text became the item's notes, and `done` took it to the day file."""
    path = write_board(todo, "## Now\nThree at most.\n\n## Next\n- L-001 · name: a\n## Waiting\n## Later\n")
    item = "L-002" if verb == "add" else "L-001"
    assert todo(*(("add", "--name", "b", "--section", "now") if verb == "add" else
                  ("move", item, "now", *(["--top"] if verb == "top" else []))))[0] == 0
    todo("done", item, at="2026-11-30T09:00:00")
    assert "## Now\nThree at most.\n\n## Next" in path.read_text(encoding="utf-8")


def test_add_never_reuses_an_id_the_marker_fell_behind(todo):
    write_board(todo, "<!-- jsmd todo · next id: L-002 -->\n" + BOARD)
    assert todo("add", "--name", "a", "--section", "now")[1][0]["item"] == "L-006"


def test_add_creates_the_board_and_keeps_its_line_endings(todo):
    assert todo("add", "--name", "a", "--section", "now")[1][0]["item"] == "L-001"
    assert section_ids(todo, "Now") == ["L-001"]
    write_board(todo, "")  # an empty file is a board with nothing yet
    assert todo("add", "--name", "a", "--section", "now")[0] == 0 and section_ids(todo, "Now") == ["L-002"]
    path = write_board(todo, b"## Now\r\n## Next\r\n## Waiting\r\n## Later")
    assert todo("add", "--name", "b", "--section", "later")[0] == 0
    assert b"\n" not in path.read_bytes().replace(b"\r\n", b"")


def test_adds_at_once_take_different_ids(todo, script_command):
    pytest.importorskip("fcntl")
    write_board(todo, "<!-- jsmd todo · next id: L-010 -->\n" + BOARD)
    runs = [subprocess.Popen(script_command("todo.py", "--config", todo.config, "add", "--name", f"n{n}", "--section", "later"),
                             stdout=subprocess.PIPE, text=True) for n in range(6)]
    ids = [json.loads(run.communicate(timeout=30)[0])[0]["item"] for run in runs]
    assert sorted(ids) == [f"L-{n:03d}" for n in range(10, 16)] and set(ids) < set(section_ids(todo, "Later"))


@pytest.mark.parametrize(("args", "why"), [
    (("add",), "--name"), (("add", "L-009", "--name", "a", "--section", "now"), "takes its id from the marker"),
    (("add", "--name", "a"), "--section"), (("add", "--name", "a · b", "--section", "now"), "' · '"),
    (("add", "--name", "a\nb", "--section", "now"), "one line"), (("add", "--name", " ", "--section", "now"), "empty"),
    (("add", "--name", "a", "--section", "soon"), "not a section"),
    (("add", "--name", "a", "--section", "now", "--due", "Friday"), "YYYY-MM-DD"),
    (("add", "ABC-9", "--section", "now"), "only with --name"),
    (("add", "--name", "a", "--section", "now", "--due", "2026-12-011"), "YYYY-MM-DD"),
    (("add", "--name", "a", "--section", "now", "--prio", "p1"), "P1 to P4"),
    (("add", "--name", "a", "--section", "now", "--from", "me"), "team, personal, other-team, or to-confirm"),
    (("add", "--name", "a", "--section", "now", "--cx", "huge"), "S, M, L, or XL"),
    (("add", "--name", "a", "--section", "now", "--pct", "half"), "40 or ~40"),
    (("add", "--name", "a", "--section", "now", "--pct", "101"), "40 or ~40"),
])
def test_add_refuses_what_would_break_the_line(todo, args, why):
    path = write_board(todo, BOARD)
    code, _, err = todo(*args)
    assert code == 1 and err.startswith("refused: ") and why in err
    assert path.read_text(encoding="utf-8") == BOARD and events(todo) == []


def test_an_event_after_a_log_with_no_last_newline_goes_on_its_own_line(todo):
    """Glued to the line before, it made the whole log unreadable, `status` included."""
    todo("start", "L-001", at="2026-11-30T09:00:00")
    log = todo.dir / "events.jsonl"
    log.write_text(log.read_text(encoding="utf-8").rstrip("\n"), encoding="utf-8")
    assert todo("stop", "L-001", at="2026-11-30T10:00:00")[0] == 0
    assert [event["event"] for event in events(todo)] == ["start", "stop"]


def test_an_add_redone_because_the_board_changed_records_one_event(todo, todo_mod, monkeypatch, capsys):
    path = write_board(todo, BOARD)
    append = todo_mod.append

    def and_edit_by_hand(log, records):
        append(log, records)
        if "by hand" not in path.read_text(encoding="utf-8"):
            path.write_text(path.read_text(encoding="utf-8") + "- ABC-1 · name: by hand\n", encoding="utf-8")

    monkeypatch.setattr(todo_mod, "append", and_edit_by_hand)
    assert todo_mod.main(["--config", str(todo.config), "add", "--name", "a", "--section", "now"]) == 0
    assert [event["item"] for event in events(todo)] == ["L-006"] and "L-006" in section_ids(todo, "Now")
    assert "by hand" in path.read_text(encoding="utf-8")


def test_a_wait_long_after_a_back_does_not_take_its_old_section(todo):
    """The section of an earlier wait went into the new one, and `back` moved the item there without a word."""
    write_board(todo, BOARD)
    todo("wait", "L-001", "--by", "a", at="2026-11-30T09:00:00")
    todo("back", "L-001", at="2026-11-30T10:00:00")
    todo("start", "L-001", at="2026-11-30T11:00:00")
    assert todo("move", "L-001", "waiting")[0] == 0
    todo("wait", "L-001", "--by", "b", at="2026-11-30T12:00:00")
    assert "from" not in events(todo)[-1]
    assert todo("back", "L-001", at="2026-11-30T13:00:00")[1][0]["board"]["moved"] is False


def test_a_wait_reads_the_section_once(todo, todo_mod, monkeypatch, capsys):
    """Another wait moved the line between two reads, and the event said it came from Waiting."""
    write_board(todo, BOARD)
    answers = iter(["now", "waiting"])
    monkeypatch.setattr(todo_mod, "section_on_board", lambda *a: next(answers, "waiting"))
    assert todo_mod.main(["--config", str(todo.config), "wait", "L-001", "--by", "a"]) == 0
    assert events(todo)[-1]["from"] == "now"


@pytest.mark.parametrize("before", ["# todo\n", "\ufeff"])
def test_a_marker_below_the_first_line_is_the_marker(todo, before):
    path = write_board(todo, before + "<!-- jsmd todo · next id: L-040 -->\n" + BOARD)
    assert todo("add", "--name", "a", "--section", "now")[1][0]["item"] == "L-040"
    text = path.read_text(encoding="utf-8")
    assert text.startswith(before + "<!-- jsmd todo · next id: L-041 -->\n") and text.count("next id:") == 1


def test_pct_takes_the_percent_sign_and_leaves_it_out(todo):
    write_board(todo, BOARD)
    assert todo("add", "--name", "a", "--section", "now", "--pct", "~40%")[1][0]["line"].endswith(" · pct: ~40")


def test_a_refused_add_creates_no_board(todo, tmp_path):
    (todo.dir / "days").mkdir(parents=True)
    (todo.dir / "days/2026-11-02.md").write_bytes(b"## Done\n- L-001 \xff\n")
    code, _, err = todo("add", "--name", "a", "--section", "now")
    assert code == 1 and "refused" in err and not (todo.dir / "todo.md").exists()
    (todo.dir / "todo.md").symlink_to(tmp_path / "gone/todo.md")
    code, _, err = todo("add", "--name", "a", "--section", "now")
    assert code == 1 and "refused" in err and "Traceback" not in err


def test_add_prints_utf8_whatever_the_code_page(script_command, tmp_path):
    """#139: under a legacy code page `add` wrote the item and then stopped while printing, so a retry added it twice."""
    command = script_command("todo.py", "--dir", tmp_path / "rt", "add", "--name", "Fix save → load", "--section", "now")
    env = {**os.environ, "PYTHONIOENCODING": "cp1252"}
    result = subprocess.run(command, capture_output=True, timeout=10, env=env)
    assert result.returncode == 0, result.stderr
    assert "Fix save → load" in json.dumps(json.loads(result.stdout.decode("utf-8")), ensure_ascii=False)
