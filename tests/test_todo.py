import json

import pytest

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
        result = run_script("todo.py", "--config", config, *extra, *args)
        out = json.loads(result.stdout) if result.stdout.strip() else None
        return result.returncode, out, result.stderr

    run.dir = tmp_path / "routine"
    return run


def test_workdays_skip_weekends_and_holidays(todo):
    assert todo("workdays", "2026-11-27", "2026-12-01")[1] == {"workdays": 2}  # Fri -> Tue
    assert todo("workdays", "2026-12-24", "2026-12-28")[1] == {"workdays": 1}  # Christmas, weekend


def test_start_stop_and_a_second_start_is_refused(todo):
    assert todo("start", "L-001", at="2026-11-30T09:00:00")[0] == 0
    code, _, err = todo("start", "L-001", at="2026-11-30T09:05:00")
    assert code == 1 and "already started" in err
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
    assert rows["ABC-1"]["why"] == ["your-turn", "due-soon"] and rows["ABC-1"]["due_workdays"] == 2
    assert rows["ABC-1"]["url"] == "https://tracker.example/ABC-1"
    assert rows["L-001"]["why"] == ["your-turn", "late"] and rows["L-001"]["due_workdays"] == -2
    assert rows["L-003"]["why"] == ["nudge"]
    assert rows["L-004"]["why"] == ["blocked"]
    assert rows["L-002"]["action"] is False and rows["L-002"]["why"] == []
    assert "L-005" not in rows
    assert [row["item"] for row in out["rows"]] == ["L-001", "ABC-1", "L-004", "L-003", "L-002"]
    assert out["count"] == {"rows": 5, "action": 4, "late": 1}


def test_overview_reads_sections_and_due_soon_from_settings(board, tmp_path):
    config = tmp_path / "config.json"
    settings = json.loads(config.read_text(encoding="utf-8"))
    settings["routine"]["overview"] = {"sections": ["next", "later"], "due_soon": 7}
    config.write_text(json.dumps(settings), encoding="utf-8")
    code, out, _ = board("overview", at="2026-12-01T10:00:00")
    assert code == 0
    rows = {row["item"]: row for row in out["rows"]}
    assert set(rows) == {"L-002", "L-003", "L-005"}
    assert rows["L-002"]["why"] == ["due-soon"]


def test_overview_lists_done_items_still_in_the_file(board):
    board("done", "L-001", at="2026-12-01T09:00:00")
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
