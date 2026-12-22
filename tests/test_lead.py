import functools
import json
import os
from pathlib import Path
import subprocess

import pytest

from conftest import InProcess

HEADER = "| Session | Dir | Model · effort | Kind | State | Blocker | Next | Last contact | Nudges | Links |\n"
RULE = "|---|---|---|---|---|---|---|---|---|---|\n"
EMPTY = f"# Lead 2026-12-14\n\n{HEADER}{RULE}\n## Asks for the user\n\n## Decisions today\n"
NAME = "[Billing] ABC-12: retry the export"


@pytest.fixture
def lead(run_script, tmp_path):
    """Run lead.py against a throwaway routine dir; returns (code, parsed stdout, stderr)."""
    config = tmp_path / "config.json"
    config.write_text(json.dumps({"version": 1, "routine": {"dir": str(tmp_path / "routine"), "sources": []}}),
                      encoding="utf-8")

    def run(*args, at="2026-12-14T09:30:00-03:00"):
        result = (run.script or functools.partial(run_script, "lead.py"))("--config", config, "--now", at, *args)
        out = json.loads(result.stdout) if result.stdout.strip() else None
        return result.returncode, out, result.stderr

    run.script = None
    run.config = config
    run.file = tmp_path / "routine" / "lead" / "2026-12-14.md"
    return run


def add(lead, name=NAME, *extra, at="2026-12-14T09:30:00-03:00"):
    return lead("row", "add", name, "--path", "~/src/billing", "--model", "opus · high", "--kind", "agent", *extra,
                at=at)


def write(lead, text):
    lead.file.parent.mkdir(parents=True, exist_ok=True)
    lead.file.write_bytes(text.encode("utf-8") if isinstance(text, str) else text)
    return lead.file


@pytest.mark.parametrize("verb", [[], ["day"], ["row"], ["row", "add"], ["row", "set"], ["decide"]])
def test_help_explains_every_verb(run_script, verb):
    result = run_script("lead.py", *verb, "--help")
    assert result.returncode == 0 and "usage:" in result.stdout
    if not verb:
        assert all(word in result.stdout for word in ("row add", "row set", "decide", "day", "Last contact", "|",
                                                      "checkin_needed", "rollover", "--nudge-limit"))


def test_the_template_shows_the_table_and_headings_the_script_writes():
    template = (Path(__file__).resolve().parents[1] / "skills" / "jsmd" / "templates" / "lead.md").read_text(
        encoding="utf-8")
    assert HEADER + RULE in template
    assert "\n## Asks for the user\n" in template and "\n## Decisions today\n" in template


def test_row_add_creates_the_day_from_the_template_shape_and_appends_one_row(lead):
    code, out, err = add(lead)
    assert (code, err) == (0, "") and out["row"] == {
        "session": NAME, "dir": "~/src/billing", "model": "opus · high", "kind": "agent", "state": "working",
        "blocker": "none", "next": "-", "contact": "09:30", "nudges": "0", "links": "-", "line": 5}
    assert lead.file.read_text(encoding="utf-8") == EMPTY.replace(
        RULE, RULE + f"| {NAME} | ~/src/billing | opus · high | agent | working | none | - | 09:30 | 0 | - |\n")
    assert sorted(p.name for p in lead.file.parent.iterdir()) == [".todo.lock", "2026-12-14.md"]
    code, out, _ = add(lead, "Ação no café", "--state", "needs-user", "--next", "read the spec")
    assert code == 0 and out["row"]["line"] == 6
    assert [row["session"] for row in lead("day")[1]["rows"]] == [NAME, "Ação no café"]


def test_a_draft_left_by_a_killed_create_is_removed_by_the_next_one(lead):
    lead.file.parent.mkdir(parents=True)
    (lead.file.parent / ".lead.x1y2.tmp").write_text("half a ledger", encoding="utf-8")
    assert add(lead)[0] == 0
    assert sorted(p.name for p in lead.file.parent.iterdir()) == [".todo.lock", "2026-12-14.md"]


def test_the_day_flag_and_the_clock_pick_the_file(lead):
    assert add(lead, at="2026-12-15T00:10:00-03:00")[1]["file"].endswith("lead/2026-12-15.md")
    code, out, _ = lead("--day", "2026-12-14", "day", at="2026-12-15T00:10:00-03:00")
    assert code == 0 and out["exists"] is False and out["rows"] == [] and out["file"].endswith("2026-12-14.md")


def test_row_add_refuses_a_name_already_in_the_table_outer_spaces_ignored(lead):
    add(lead)
    before = lead.file.read_bytes()
    code, _, err = add(lead, f"  {NAME} ")
    assert code == 1 and err.startswith("refused: ") and "already in the ledger (line 5)" in err
    assert lead.file.read_bytes() == before


@pytest.mark.parametrize("args", [
    ["row", "add", "a | b", "--path", "x", "--model", "m", "--kind", "you"],
    ["row", "add", "two\nlines", "--path", "x", "--model", "m", "--kind", "you"],
    ["row", "add", "ok", "--path", "x", "--model", "m", "--kind", "you", "--links", "PR 1 | PR 2"],
    ["row", "add", "ok", "--path", "x", "--model", "m", "--kind", "you", "--next", "a\r\nb"],
    ["row", "add", "   ", "--path", "x", "--model", "m", "--kind", "you"],
    ["decide", "two\nlines"],
    ["decide", "ok", "--told", "nobody"],
])
def test_a_value_that_would_break_the_file_is_refused_before_anything_is_written(lead, args):
    code, _, err = lead(*args)
    assert code == 1 and err.startswith("refused: ") and len(err.strip().splitlines()) == 1
    assert not lead.file.parent.exists()


@pytest.mark.parametrize("args", [["--state", "busy"], ["--nudges", "-1"], ["--nudges", "two"], ["--contact", "9:30"]])
def test_an_unknown_state_or_a_bad_number_or_time_exits_with_usage(lead, args):
    add(lead)
    before = lead.file.read_bytes()
    code, _, err = lead("row", "set", NAME, *args)
    assert code == 2 and "error:" in err and lead.file.read_bytes() == before


def test_row_set_replaces_only_the_cells_given_and_stamps_last_contact(lead):
    padded = EMPTY.replace(RULE, RULE + "| other  |  /o | m · e | you | working | none | - | 08:00 | 0 |  - |\n"
                                 f"|  {NAME}   | ~/src/billing  | opus · high | agent | working | none | ship it  "
                                 "| 08:00 | 2 | PR 7 \\| draft |\n")
    write(lead, padded)
    code, out, err = lead("row", "set", NAME, "--state", "blocked", "--blocker", "waits on the API owner",
                          at="2026-12-14T11:05:00-03:00")
    assert (code, err) == (0, "") and out["row"]["contact"] == "11:05" and out["row"]["nudges"] == "2"
    assert lead.file.read_text(encoding="utf-8") == padded.replace(
        "| agent | working | none | ship it  | 08:00 |", "| agent | blocked | waits on the API owner | ship it  | 11:05 |")
    code, out, _ = lead("row", "set", NAME, "--contact", "10:40", "--nudges", "0")
    assert code == 0 and out["row"]["contact"] == "10:40" and out["row"]["nudges"] == "0"
    assert out["row"]["links"] == "PR 7 \\| draft", "an escaped pipe stays inside its cell"


def test_a_nudge_alone_keeps_last_contact_and_a_report_stamps_it(lead):
    ledger_of(lead, row_text("a"))
    code, out, err = lead("row", "set", "a", "--nudges", "1", at="2026-12-14T12:00:00-03:00")
    assert (code, err) == (0, "") and out["row"]["contact"] == "08:00" and out["row"]["nudges"] == "1"
    assert "| 08:00 | 1 |" in lead.file.read_text(encoding="utf-8"), "a silent session is not shown as contacted"
    assert lead("row", "set", "a", "--nudges", "2", "--contact", "11:00")[1]["row"]["contact"] == "11:00"
    assert lead("row", "set", "a", "--nudges", "0", at="2026-12-14T12:10:00-03:00")[1]["row"]["contact"] == "12:10"
    out = lead("row", "set", "a", "--nudges", "1", "--state", "blocked", at="2026-12-14T12:20:00-03:00")[1]
    assert out["row"]["contact"] == "12:20", "a nudge count given with any other cell is a report"


def test_row_add_takes_a_last_contact_for_a_row_carried_from_the_day_before(lead):
    code, out, err = lead("row", "add", "carried", "--path", "/x", "--model", "m · e", "--kind", "agent",
                          "--state", "needs-user", "--nudges", "2", "--contact", "14:10",
                          at="2026-12-14T09:00:00-03:00")
    assert (code, err) == (0, "") and out["row"]["contact"] == "14:10"
    assert "| 14:10 | 2 |" in lead.file.read_text(encoding="utf-8")
    out = lead("row", "set", "carried", "--nudges", "2", "--contact", "2026-12-13 14:10")[1]
    assert out["row"]["contact"] == "2026-12-13 14:10", "a time from another day carries its date"
    assert lead("row", "set", "carried", "--contact", "2026-13-40 14:10")[0] == 2


def test_row_set_matches_the_whole_session_cell_only(lead):
    add(lead)
    add(lead, "ABC-1")
    code, out, _ = lead("row", "set", "ABC-1", "--state", "done")
    assert code == 0 and out["row"]["line"] == 6
    code, _, err = lead("row", "set", "ABC", "--state", "done")
    assert code == 1 and "no row named 'ABC'" in err and NAME in err and "row add" in err


def test_row_set_refuses_two_rows_with_one_name_and_a_row_with_the_wrong_cell_count(lead):
    row = f"| {NAME} | d | m | agent | working | none | - | 08:00 | 0 | - |\n"
    write(lead, EMPTY.replace(RULE, RULE + row + row))
    code, _, err = lead("row", "set", NAME, "--state", "done")
    assert code == 1 and "2 rows are named" in err and "lines 5, 6" in err
    broken = EMPTY.replace(RULE, RULE + row.replace("| 08:00 |", "| 08:00 | 09:00 |"))
    write(lead, broken)
    code, _, err = lead("row", "set", NAME, "--state", "done")
    assert code == 1 and "line 5" in err and "11 cells and the header 10" in err
    assert lead.file.read_text(encoding="utf-8") == broken
    out = lead("day")[1]
    assert out["rows"] == [] and out["broken"] == [{"line": 5, "cells": 11, "session": NAME}]


def test_row_set_without_a_ledger_for_the_day_is_refused_and_creates_nothing(lead):
    code, _, err = lead("row", "set", NAME, "--state", "done")
    assert code == 1 and "no ledger for 2026-12-14" in err and not lead.file.parent.exists()


def test_a_file_without_the_ledger_table_is_refused(lead):
    write(lead, "# Lead\n\n| Session | State |\n|---|---|\n")
    code, _, err = add(lead)
    assert code == 1 and "no table with the header" in err


@pytest.mark.parametrize("after", ["## Asks for the user\n", "\n", "| a | b |\n", "text\n", ""])
def test_a_header_not_followed_by_its_rule_line_is_refused_with_the_line_before_any_write(lead, after):
    text = f"# Lead 2026-12-14\n\n{HEADER}{after}\n## Asks for the user\n\n## Decisions today\n"
    write(lead, text)
    for args in (["row", "add", "x", "--path", "d", "--model", "m", "--kind", "agent"], ["decide", "go"], ["day"]):
        code, _, err = lead(*args)
        assert code == 1 and "line 4: the table's header is not followed by its |---| line" in err, args
        assert lead.file.read_text(encoding="utf-8") == text


def test_decide_puts_the_newest_first_found_by_the_heading(lead):
    add(lead)
    assert lead("decide", "drop ABC-9 today", "--told", NAME, at="2026-12-14T09:40:00-03:00")[0] == 0
    text = lead.file.read_text(encoding="utf-8").replace("· drop ABC-9 today", "· drop ABC-9 (edited by hand)")
    lead.file.write_text(text.replace("## Decisions today\n", "## Decisions today\n\n"), encoding="utf-8")
    code, out, _ = lead("decide", "ship behind the flag", at="2026-12-14T10:15:00-03:00")
    assert code == 0 and out["decision"] == "10:15 · ship behind the flag"
    assert lead("day")[1]["decisions"] == ["10:15 · ship behind the flag",
                                           f"09:40 · drop ABC-9 (edited by hand) · {NAME}"]
    assert lead.file.read_text(encoding="utf-8").endswith(
        f"## Decisions today\n\n- 10:15 · ship behind the flag\n- 09:40 · drop ABC-9 (edited by hand) · {NAME}\n")


def test_decide_refuses_a_ledger_without_its_heading(lead):
    write(lead, EMPTY.replace("## Decisions today\n", ""))
    code, _, err = lead("decide", "x")
    assert code == 1 and "0 `## Decisions today` headings" in err


def test_day_reads_rows_asks_and_decisions(lead):
    add(lead)
    text = lead.file.read_text(encoding="utf-8").replace(
        "## Asks for the user\n", f"## Asks for the user\n- {NAME} · merge PR 7? · since 09:00\n")
    lead.file.write_text(text, encoding="utf-8")
    out = lead("day")[1]
    assert out["exists"] is True and out["asks"] == [f"{NAME} · merge PR 7? · since 09:00"] and out["broken"] == []
    assert out["rows"][0]["session"] == NAME and out["rows"][0]["line"] == 5


def row_text(name, kind="agent", state="working", nudges="0"):
    return f"| {name} | d | m | {kind} | {state} | none | - | 08:00 | {nudges} | - |\n"


def ledger_of(lead, *rows):
    return write(lead, EMPTY.replace(RULE, RULE + "".join(rows)))


def checkin(lead, *args):
    code, out, err = lead("day", *args)
    assert (code, err) == (0, "")
    return out["checkin_needed"]


def earlier(lead, day, end=None, rows=()):
    """An earlier day's ledger with `rows`, and its day file: with `end` None no day file, else that text."""
    ledger = lead.file.parent / f"{day}.md"
    ledger.parent.mkdir(parents=True, exist_ok=True)
    ledger.write_text(EMPTY.replace("2026-12-14", day).replace(RULE, RULE + "".join(rows)) + "\n", encoding="utf-8")
    if end is not None:
        days = lead.file.parent.parent / "days"
        days.mkdir(exist_ok=True)
        (days / f"{day}.md").write_text(end, encoding="utf-8")
    return ledger


START_ONLY = "# 2026-12-13\n\n## Start\nNow:\n1. x · agent · why\n\n## Done\n- ABC-1\n"
CLOSED = START_ONLY + "\n## End\nClock: 6:10\nTomorrow first: x\n"


def test_checkin_is_not_needed_without_a_file_rows_or_an_agent_that_is_working(lead):
    assert checkin(lead) is False and not lead.file.parent.exists()
    ledger_of(lead)
    assert checkin(lead) is False
    ledger_of(lead, row_text("mine", kind="you"), row_text("also mine", kind="you", state="needs-user"))
    assert checkin(lead) is False
    for state in ("done", "failed", "blocked", "needs-user"):
        ledger_of(lead, row_text("a", state=state), row_text("b", kind="you"))
        assert checkin(lead) is False, state


def test_checkin_is_needed_while_one_agent_row_is_working(lead):
    ledger_of(lead, row_text("a"))
    assert checkin(lead) is True
    ledger_of(lead, row_text("a", state="done"), row_text("b", kind="you"), row_text("c"))
    assert checkin(lead) is True
    code, out, _ = lead("row", "set", "c", "--state", "done")
    assert code == 0 and checkin(lead) is False
    code, _, _ = add(lead, "new one")
    assert code == 0 and checkin(lead) is True, "a new session sets the check-in again"
    lead("row", "set", "new one", "--state", "blocked")
    assert checkin(lead) is False
    lead("row", "set", "new one", "--state", "working")
    assert checkin(lead) is True, "a blocked session that goes back to working too"


def test_checkin_stops_once_a_working_agent_is_past_the_nudge_limit_of_two_by_default(lead):
    ledger_of(lead, row_text("a", nudges="2"))
    assert checkin(lead) is True, "two nudges sent: the next silence is the escalation, so one more check-in"
    ledger_of(lead, row_text("a", nudges="3"), row_text("b", state="done"))
    assert checkin(lead) is False
    ledger_of(lead, row_text("a", nudges="3"), row_text("b", nudges="1"))
    assert checkin(lead) is True


def test_the_nudge_limit_comes_from_the_settings_and_a_flag_overrides_it(lead):
    ledger_of(lead, row_text("a", nudges="3"))
    assert checkin(lead) is False
    lead.config.write_text(json.dumps({"version": 1, "lead": {"nudges": 4},
                                       "routine": {"dir": str(lead.file.parent.parent), "sources": []}}),
                           encoding="utf-8")
    assert checkin(lead) is True
    ledger_of(lead, row_text("a", nudges="5"))
    assert checkin(lead) is False
    assert checkin(lead, "--nudge-limit", "5") is True
    ledger_of(lead, row_text("a", nudges="1"))
    assert checkin(lead, "--nudge-limit", "0") is False and checkin(lead, "--nudge-limit", "1") is True


def test_a_nudges_cell_that_is_not_a_number_does_not_stop_the_checkin(lead):
    ledger_of(lead, row_text("a", nudges="?"))
    assert checkin(lead) is True


def test_a_broken_row_keeps_the_checkin_since_its_session_may_be_working(lead):
    broken = row_text("a").replace("| 08:00 |", "| 08:00 | 09:00 |")
    ledger_of(lead, broken, row_text("b", state="done"))
    out = lead("day")[1]
    assert out["broken"] == [{"line": 5, "cells": 11, "session": "a"}] and out["checkin_needed"] is True


def test_day_stays_a_pure_read(lead):
    earlier(lead, "2026-12-13")
    before = sorted(p.name for p in lead.file.parent.parent.rglob("*"))
    assert lead("day")[1]["rollover"] is not None
    assert sorted(p.name for p in lead.file.parent.parent.rglob("*")) == before
    assert not lead.file.exists()
    ledger_of(lead, row_text("a"))
    data = lead.file.read_bytes()
    stamp = lead.file.stat().st_mtime_ns
    lead("day")
    assert lead.file.read_bytes() == data and lead.file.stat().st_mtime_ns == stamp
    assert sorted(p.name for p in lead.file.parent.iterdir()) == ["2026-12-13.md", "2026-12-14.md"]


def test_rollover_names_the_newest_earlier_day_that_was_never_closed(lead):
    assert lead("day")[1]["rollover"] is None, "no earlier ledger"
    older = earlier(lead, "2026-12-11")
    assert lead("day")[1]["rollover"] == {"day": "2026-12-11", "file": str(older), "days": 3, "working": False}, \
        "no day file: not closed"
    earlier(lead, "2026-12-12", end="# 2026-12-12\n\n## Done\n- X-1\n")
    newest = earlier(lead, "2026-12-13", end=START_ONLY)
    earlier(lead, "2026-12-15")
    out = lead("day")[1]
    assert out["rollover"] == {"day": "2026-12-13", "file": str(newest), "days": 1, "working": False}
    assert out["exists"] is False and out["checkin_needed"] is False


def test_a_rollover_from_weeks_ago_says_how_old_it_is(lead):
    earlier(lead, "2026-11-20", rows=[row_text("a")])
    out = lead("day")[1]["rollover"]
    assert (out["day"], out["days"], out["working"]) == ("2026-11-20", 24, False)


def test_an_older_open_day_is_never_working_whatever_its_rows_say(lead):
    earlier(lead, "2026-11-20", rows=[row_text("a")])
    out = lead("day")[1]
    assert out["rollover"]["working"] is False and out["checkin_needed"] is False
    broken = row_text("a").replace("| 08:00 |", "| 08:00 | 09:00 |")
    earlier(lead, "2026-12-12", end=START_ONLY, rows=[broken])
    out = lead("day")[1]
    assert out["rollover"]["days"] == 2 and out["rollover"]["working"] is False and out["checkin_needed"] is False
    for args in (["row", "set", "a", "--state", "done"], ["decide", "ship it"]):
        code, _, err = lead(*args)
        assert code == 1 and "run `end` for 2026-12-12, then `start`" in err and "--day" not in err
    earlier(lead, "2026-12-13", end=START_ONLY, rows=[row_text("a")])
    out = lead("day")[1]
    assert out["rollover"]["working"] is True and out["checkin_needed"] is True, "yesterday's still works"


def test_the_checkin_survives_midnight_while_the_open_days_sessions_still_work(lead):
    earlier(lead, "2026-12-13", end=START_ONLY, rows=[row_text("a", nudges="2"), row_text("b", kind="you")])
    out = lead("day", at="2026-12-14T00:10:00-03:00")[1]
    assert out["rollover"]["working"] is True and out["checkin_needed"] is True and out["exists"] is False
    earlier(lead, "2026-12-13", end=START_ONLY, rows=[row_text("a", nudges="3"), row_text("b", kind="you")])
    out = lead("day")[1]
    assert out["rollover"]["working"] is False and out["checkin_needed"] is False, "same rule as checkin_needed"
    assert lead("day", "--nudge-limit", "3")[1]["rollover"]["working"] is True
    earlier(lead, "2026-12-13", end=START_ONLY, rows=[row_text("a").replace("| 08:00 |", "| 08:00 | 09:00 |")])
    assert lead("day")[1]["rollover"]["working"] is True, "a broken row may be a session at work"
    lead.file.parent.joinpath("2026-12-13.md").write_text("# Lead 2026-12-13\n\nno table\n", encoding="utf-8")
    code, out, err = lead("day")
    assert (code, err) == (0, "") and out["rollover"]["working"] is False, "an old file never breaks today's read"


def test_while_the_open_day_still_works_writes_go_to_its_ledger_with_the_day_flag(lead):
    earlier(lead, "2026-12-13", end=START_ONLY, rows=[row_text("a")])
    for args in (["row", "set", "a", "--state", "done"], ["decide", "ship it"]):
        code, _, err = lead(*args)
        assert code == 1 and "2026-12-13 is still open with a session working" in err
        assert "pass `--day 2026-12-13`" in err and "run `end`" not in err and not lead.file.exists()
    assert lead("--day", "2026-12-13", "decide", "ship it", "--told", "a")[0] == 0
    assert lead("--day", "2026-12-13", "row", "set", "a", "--state", "done")[0] == 0
    code, _, err = lead("decide", "ship it")
    assert code == 1 and "2026-12-13 was never closed" in err and "run `end` for 2026-12-13, then `start`" in err


def test_rollover_is_null_when_the_newest_earlier_day_was_closed(lead):
    earlier(lead, "2026-12-12")
    earlier(lead, "2026-12-13", end=CLOSED.replace("## End", "## End  "))
    assert lead("day")[1]["rollover"] is None, "an older open day is not offered again"
    earlier(lead, "2026-12-13", end=START_ONLY + "\nthe ## End of it\n### End\n")
    assert lead("day")[1]["rollover"]["day"] == "2026-12-13", "only the heading `## End` closes a day"


def test_rollover_is_null_when_the_day_already_has_its_ledger_and_ignores_other_files(lead):
    earlier(lead, "2026-12-13")
    (lead.file.parent / "briefs").mkdir()
    (lead.file.parent / "2026-12-12.md.bak").write_text("x", encoding="utf-8")
    (lead.file.parent / "notes.md").write_text("x", encoding="utf-8")
    (lead.file.parent / "2026-13-45.md").write_text("x", encoding="utf-8")
    assert lead("day")[1]["rollover"]["day"] == "2026-12-13"
    add(lead)
    assert lead("day")[1]["rollover"] is None
    code, out, _ = lead("--day", "2026-12-13", "day")
    assert code == 0 and out["rollover"] is None and out["exists"] is True


def test_row_set_and_decide_with_no_ledger_for_today_say_which_day_is_open_and_create_nothing(lead):
    earlier(lead, "2026-12-13", end=START_ONLY)
    before = sorted(p.name for p in lead.file.parent.parent.rglob("*"))
    for args in (["row", "set", NAME, "--state", "done"], ["decide", "ship it"], ["decide", "ship it", "--told", NAME]):
        code, _, err = lead(*args)
        assert code == 1 and err.startswith("refused: no ledger for 2026-12-14") and len(err.splitlines()) == 1
        assert "2026-12-13 was never closed" in err and "run `end` for 2026-12-13, then `start`" in err
        assert "row add` a session first" not in err
        assert not lead.file.exists() and sorted(p.name for p in lead.file.parent.parent.rglob("*")) == before


def test_the_guard_lifts_when_the_open_day_is_closed_or_there_is_none(lead):
    earlier(lead, "2026-12-13", end=START_ONLY)
    assert lead("decide", "x")[0] == 1
    (lead.file.parent.parent / "days" / "2026-12-13.md").write_text(CLOSED, encoding="utf-8")
    code, _, err = lead("row", "set", NAME, "--state", "done")
    assert code == 1 and "`row add` a session first" in err and "never closed" not in err
    assert lead("decide", "after the end")[0] == 0 and lead.file.is_file()


def test_row_add_starts_the_new_day_while_an_earlier_day_is_open(lead):
    earlier(lead, "2026-12-13", end=START_ONLY)
    code, out, err = add(lead)
    assert (code, err) == (0, "") and out["file"].endswith("2026-12-14.md")
    assert lead("decide", "after start")[0] == 0
    assert lead("row", "set", NAME, "--state", "blocked")[0] == 0


def test_line_endings_and_a_missing_final_newline_are_kept(lead):
    write(lead, EMPTY.replace("\n", "\r\n").rstrip("\r\n").encode("utf-8"))
    assert add(lead)[0] == 0 and lead("decide", "go")[0] == 0
    data = lead.file.read_bytes().decode("utf-8")
    assert "\n" not in data.replace("\r\n", "") and not data.endswith("\n")
    assert data.endswith("## Decisions today\r\n- 09:30 · go")
    assert f"| {NAME} |" in data.split("\r\n")[4]


def test_refusals_from_the_shared_write_path_say_ledger_not_board(lead, tmp_path):
    path = write(lead, EMPTY)
    os.link(path, tmp_path / "other-name.md")
    code, _, err = add(lead)
    assert code == 1 and "has a hard link" in err and "the ledger was not changed" in err and "board" not in err
    (tmp_path / "other-name.md").unlink()
    if os.geteuid() != 0:
        os.chmod(path, 0o444)
        code, _, err = add(lead)
        assert code == 1 and "is read-only; the ledger was not changed" in err
        assert path.read_text(encoding="utf-8") == EMPTY


@pytest.mark.skipif(os.name != "posix", reason="needs flock")
def test_a_lock_held_too_long_is_refused(lead, script_command):
    import fcntl
    lead.script = InProcess(script_command("lead.py")[-1])
    lead.script.module.todo.LOCK_WAIT = 0.2  # in place of 5
    write(lead, EMPTY)
    with (lead.file.parent / ".todo.lock").open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        code, _, err = add(lead)
    assert code == 1 and "another lead.py has held the ledger's lock" in err
    assert lead.file.read_text(encoding="utf-8") == EMPTY


def test_no_routine_directory_is_refused(run_script, tmp_path):
    config = tmp_path / "config.json"
    config.write_text(json.dumps({"version": 1}), encoding="utf-8")
    result = run_script("lead.py", "--config", config, "day")
    assert result.returncode == 1 and result.stderr.startswith("refused: no routine directory")


def finish(running):
    """Wait for each process; the stderr of those that failed."""
    failed = []
    for process in running:
        error = process.stderr.read().decode()
        process.stderr.close()
        if process.wait(timeout=60) != 0:
            failed.append(error)
    return failed


def test_writers_at_the_same_time_all_land(lead, script_command):
    """Sessions reporting at once: every add and every set lands once, and the first writer creates the file."""
    names = [f"s{n} · tarefa {n}" for n in range(10)]
    for round_number in range(3):
        if lead.file.exists():
            lead.file.unlink()
        base = [*script_command("lead.py", "--config", lead.config, "--now", "2026-12-14T09:00:00-03:00")]
        running = [subprocess.Popen(base + ["row", "add", name, "--path", "d", "--model", "m", "--kind", "agent"],
                                    stdout=subprocess.DEVNULL, stderr=subprocess.PIPE) for name in names]
        failed = finish(running)
        running = [subprocess.Popen(base + ["row", "set", name, "--next", f"r{round_number}-{n}"],
                                    stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
                   for n, name in enumerate(names)]
        running.append(subprocess.Popen(base + ["decide", f"d{round_number}"], stdout=subprocess.DEVNULL,
                                        stderr=subprocess.PIPE))
        failed += finish(running)
        assert not failed, failed[:1]
        rows = {row["session"]: row["next"] for row in json.loads(subprocess.run(
            base + ["day"], capture_output=True, encoding="utf-8", check=True).stdout)["rows"]}
        assert rows == {name: f"r{round_number}-{n}" for n, name in enumerate(names)}
        assert lead.file.read_text(encoding="utf-8").count(f"· d{round_number}\n") == 1
