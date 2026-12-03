import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "skills" / "jsmd" / "scripts" / "metrics.py"
DAY = "2026-11-30"


def line(kind, minute, cwd="/w/api", branch="main", text=None, msg_id=None, model="model-a", out=100, hour=10):
    entry = {"type": kind, "timestamp": f"{DAY}T{hour:02d}:{minute:02d}:00.000Z", "cwd": cwd, "gitBranch": branch,
             "sessionId": "x", "message": {"role": kind}}
    if kind == "user":
        entry["message"]["content"] = text or "continue"
    else:
        entry["message"].update(id=msg_id or f"m{hour}{minute}", model=model,
                                usage={"input_tokens": 10, "output_tokens": out, "cache_read_input_tokens": 1000,
                                       "cache_creation_input_tokens": 0})
    return json.dumps(entry)


def write(path, lines):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


@pytest.fixture
def world(tmp_path):
    root = tmp_path / "projects"
    api = dict(cwd="/w/api", branch="feature/abc-12-retry")
    write(root / "w-api" / "aaa.jsonl", [
        '{"type": "mode", "mode": "x"}',
        line("user", 0, text="fix the retry", **api),
        line("assistant", 5, msg_id="a1", **api), line("assistant", 5, msg_id="a1", **api),  # one message, two lines
        line("user", 8, **api),
        line("assistant", 30, msg_id="a2", **api),   # 22 minutes later: idle gap
        line("user", 35, **api),
    ])
    web = dict(cwd="/w/web", branch="main")
    write(root / "w-web" / "bbb.jsonl", [
        line("user", 2, text="iniciar xyz-7 agora", **web),
        line("assistant", 6, msg_id="b1", **web),
    ])
    write(root / "w-web" / "bbb" / "subagents" / "agent-1.jsonl", [
        line("user", 6, text="sub task", **web), line("assistant", 12, msg_id="s1", out=50, **web),
    ])
    hobby = dict(cwd="/home/p/hobby", branch="main")
    write(root / "hobby" / "ccc.jsonl", [line("user", 0, hour=11, **hobby), line("assistant", 5, hour=11, **hobby)])
    routine = tmp_path / "routine"
    write(routine / "todo.md", ["# todo", "## Now", "- [ABC-12](https://t/ABC-12) · next: x · from: team"])
    write(routine / "events.jsonl", [
        json.dumps({"ts": f"{DAY}T08:00:00+00:00", "item": "ABC-12", "event": "done"}),
        json.dumps({"ts": f"{DAY}T08:30:00+00:00", "item": "ABC-12", "event": "start"}),
    ])

    def run(*args, metrics=None):
        config = tmp_path / "config.json"
        config.write_text(json.dumps({"version": 1, "routine": {"dir": str(routine), "sources": []},
                                      "metrics": metrics or {}}), encoding="utf-8")
        result = subprocess.run([sys.executable, str(SCRIPT), "--config", str(config), "--transcripts", str(root),
                                 *args], capture_output=True, encoding="utf-8", timeout=20,
                                env={**os.environ, "TZ": "UTC"})
        assert result.returncode == 0, result.stderr
        return json.loads(result.stdout)

    return run


def test_clock_is_the_union_and_idle_gaps_do_not_count(world):
    out = world("day", DAY)
    # api 10:00-10:08 and 10:30-10:35; web with its subagent 10:02-10:12; hobby 11:00-11:05
    assert out["clock_minutes"] == 12 + 5 + 5
    items = {row["item"]: row for row in out["items"]}
    assert items["ABC-12"]["minutes"] == 13
    assert items["XYZ-7"]["minutes"] == 10
    assert out["unassigned"] == [{"project": "hobby", "minutes": 5, "sessions": 1, "tokens": out["unassigned"][0]["tokens"]}]


def test_groups_use_todo_origin_then_project_and_report_overlap(world):
    out = world("day", DAY)
    assert out["groups"] == {"team": 13, "unknown": 10, "project:hobby": 5}
    assert out["overlap_minutes"] == 28 - 22
    assert out["agent_minutes"] == 13 + 10 + 5


def test_an_item_done_keeps_its_origin_from_the_day_file(world, tmp_path):
    """`todo.py done` moves the line to the day file's Done: its hours keep the group it had on the board."""
    write(tmp_path / "routine" / "days" / f"{DAY}.md",
          [f"# {DAY}", "## Done", "- XYZ-7 · next: y · from: client", "  - a note", "## End", "- ABC-12 · from: x"])
    assert world("day", DAY)["groups"] == {"team": 13, "client": 10, "project:hobby": 5}
    write(tmp_path / "routine" / "days" / "2026-12-02.md", ["# 2026-12-02", "## Done", "- XYZ-7 · from: other"])
    assert world("day", DAY)["groups"]["client"] == 10, "a later day's entry does not regroup earlier work"
    if hasattr(os, "mkfifo"):
        os.mkfifo(tmp_path / "routine" / "days" / "2026-12-01.md")
        assert world("day", DAY)["groups"]["client"] == 10, "a pipe among the day files is skipped, not waited on"


def test_tokens_dedupe_message_lines_and_include_subagents(world):
    out = world("day", DAY)
    items = {row["item"]: row for row in out["items"]}
    assert items["ABC-12"]["tokens"]["output"] == 200      # a1 once, a2 once
    assert items["XYZ-7"]["tokens"]["output"] == 150       # b1 + subagent s1
    assert "usd" not in out["tokens"]


def test_prices_add_cost_and_flag_unpriced_models(world):
    out = world("day", DAY, metrics={"prices": {"model-a": {"input": 1, "output": 10, "cache_read": 0.1}}})
    # 5 messages: input 50, output 450, cache_read 5000 -> 0.00005 + 0.0045 + 0.0005
    assert out["tokens"]["usd"] == round(0.00505, 2)
    out = world("day", DAY, metrics={"prices": {"other": {"input": 1}}})
    assert "usd_note" in out["tokens"]


def test_projects_filter_and_idle_setting(world):
    out = world("day", DAY, metrics={"projects": ["/w"]})
    assert out["unassigned"] == [] and out["clock_minutes"] == 17
    out = world("day", DAY, metrics={"idle_minutes": 30, "projects": ["/w/api"]})
    assert out["clock_minutes"] == 35


def test_rework_counts_reopened_items_and_sessions_after_done(world):
    rework = world("day", DAY)["rework"]
    assert rework == [{"item": "ABC-12", "reopened": 1, "sessions_after_done": ["aaa"]}]


def test_item_lists_its_sessions(world):
    out = world("item", "abc-12")
    assert out["item"] == "ABC-12" and out["minutes"] == 13
    assert [s["session"] for s in out["sessions"]] == ["aaa"]
    assert out["sessions"][0]["branch"] == "feature/abc-12-retry"


def test_range_splits_the_clock_per_day(world):
    out = world("range", DAY, "2026-12-01")
    assert out["days"] == {DAY: 22, "2026-12-01": 0}
    assert out["clock_minutes"] == 22


def test_a_day_with_nothing_is_zero(world):
    out = world("day", "2026-11-29")
    assert (out["clock_minutes"], out["items"], out["groups"]) == (0, [], {})


def test_a_period_across_midnight_counts_on_both_days(world, tmp_path):
    def at(kind, stamp, msg_id=None):
        entry = {"type": kind, "timestamp": stamp, "cwd": "/w/night", "gitBranch": "main", "sessionId": "n",
                 "message": {"role": kind, "content": "go"}}
        if msg_id:
            entry["message"] = {"role": kind, "id": msg_id, "model": "model-a", "usage": {"output_tokens": 1}}
        return json.dumps(entry)
    write(tmp_path / "projects" / "w-night" / "nnn.jsonl", [
        at("user", f"{DAY}T23:58:00.000Z"), at("assistant", "2026-12-01T00:02:00.000Z", "n1")])
    assert world("day", "2026-12-01", metrics={"projects": ["/w/night"]})["clock_minutes"] == 2
    assert world("day", DAY, metrics={"projects": ["/w/night"]})["clock_minutes"] == 2
    assert world("range", DAY, "2026-12-01", metrics={"projects": ["/w/night"]})["clock_minutes"] == 4


def test_local_ids_are_items(world, tmp_path):
    write(tmp_path / "projects" / "w-loc" / "lll.jsonl", [
        line("user", 0, cwd="/w/loc", branch="feat/L-007-work"), line("assistant", 4, cwd="/w/loc", branch="feat/L-007-work")])
    out = world("item", "L-007")
    assert out["item"] == "L-007" and [s["session"] for s in out["sessions"]] == ["lll"]


def slash(command, args, name_first=False):
    tags = [f"<command-message>{command}</command-message>", f"<command-name>/{command}</command-name>"]
    return "\n".join([*(reversed(tags) if name_first else tags), f"<command-args>{args}</command-args>"])


def session(tmp_path, name, *entries):
    """One transcript in the /w/ops project: each entry is (kind, text) or (kind, text, extra fields)."""
    here = dict(cwd="/w/ops", branch="HEAD")
    lines = []
    for minute, (kind, text, *extra) in enumerate(entries):
        entry = json.loads(line("user" if kind == "system" else kind, minute, hour=13, text=text,
                                msg_id=f"{name}{minute}", **here))
        if kind == "system":
            entry = {key: value for key, value in entry.items() if key != "message"} | {"type": "system"}
        entry.update(extra[0] if extra else {})
        lines.append(json.dumps(entry))
    write(tmp_path / "projects" / "w-ops" / f"{name}.jsonl", lines)


LOCAL = ("user", "<local-command-stdout>Set to high</local-command-stdout>")
SKILL_TEXT = ("user", "Base directory for this skill: /x", {"isMeta": True})


def test_a_session_opened_with_a_slash_command_gets_the_item_in_its_arguments(world, tmp_path):
    """A lead opens each item's session as `/skill <mode> <id>`; that first message arrives wrapped in tags and
    was skipped, so every such session counted as unassigned."""
    session(tmp_path, "ddd", ("user", slash("skill", "todo start ABC-77\nThen: brief it.")), SKILL_TEXT,
            ("assistant", None), ("user", "check the risk in the code"))
    session(tmp_path, "eee", ("user", slash("clear", "", name_first=True)),
            ("user", "<local-command-stdout></local-command-stdout>"), ("user", "look at abc-78 again"),
            ("assistant", None))
    session(tmp_path, "fff", ("user", slash("skill", "help ABC-79")))
    items = {row["item"]: row["sessions"] for row in world("day", DAY)["items"]}
    assert items["ABC-77"] == 1, "the id is in the command's arguments"
    assert items["ABC-78"] == 1, "a command with no arguments is skipped, and the next typed text is read"
    assert items["ABC-79"] == 1, "a transcript that ends at the command still counts it"


def test_a_command_the_harness_runs_itself_does_not_hide_the_first_message(world, tmp_path):
    """`/effort high` has arguments too, but it is followed by its own output block and is not the user's ask.
    Read as the first message, it ended the search: sessions that had an item lost it."""
    effort = ("user", slash("effort", "high", name_first=True))
    session(tmp_path, "ggg", effort, LOCAL, ("user", "fix the retry for ABC-80"), ("assistant", None))
    session(tmp_path, "hhh", effort, LOCAL, ("user", slash("skill", "todo start ABC-81")), SKILL_TEXT,
            ("assistant", None))
    session(tmp_path, "iii", ("user", slash("model", "name-opus-4-5", name_first=True)), LOCAL,
            ("user", "tidy the readme"), ("assistant", None))
    session(tmp_path, "jjj", ("user", "ABC-82: why does the log show <command-name>/clear</command-name> "
                                      "<command-args></command-args> twice?"), ("assistant", None))
    out = world("day", DAY)
    items = {row["item"]: row["sessions"] for row in out["items"]}
    assert items["ABC-80"] == 1 and items["ABC-81"] == 1
    assert "OPUS-4" not in items, "an argument of the harness's own command is never an item"
    assert items["ABC-82"] == 1, "a typed message that quotes the tags is typed text"


def test_the_output_of_a_harness_command_may_be_an_entry_of_its_own_kind(world, tmp_path):
    """Some versions write that output as a `system` entry, which is otherwise skipped."""
    output = ("system", None, {"subtype": "local_command",
                               "content": "<local-command-stdout>ok</local-command-stdout>"})
    session(tmp_path, "mmm", ("user", slash("clear", "start over", name_first=True)), output,
            ("user", "fix the retry for ABC-91"), ("assistant", None))
    session(tmp_path, "nnn", ("user", slash("model", "name-opus-4-5", name_first=True)), output,
            ("user", "tidy the readme"), ("assistant", None))
    items = {row["item"] for row in world("day", DAY)["items"]}
    assert "ABC-91" in items and "OPUS-4" not in items


def test_only_the_arguments_of_a_skill_command_are_read_and_the_typed_message_after_it_too(world, tmp_path):
    session(tmp_path, "ooo", ("user", slash("pr-2", "tidy the readme")), SKILL_TEXT, ("assistant", None))
    session(tmp_path, "ppp", ("user", slash("skill", "review")), SKILL_TEXT, ("assistant", None),
            ("user", "review the retry change of ABC-93"), ("assistant", None),
            ("user", "and then look at ABC-94"))
    items = {row["item"] for row in world("day", DAY)["items"]}
    assert "PR-2" not in items, "a command's name is not the user's words"
    assert "ABC-93" in items, "a command that names no item does not end the opening"
    assert "ABC-94" not in items, "the first plain message does"


def test_a_long_message_full_of_command_tags_is_read_in_no_time(world, tmp_path):
    session(tmp_path, "kkk", ("user", "see this log\n" + "<command-name>/clear</command-name>" * 20000),
            ("assistant", None))
    session(tmp_path, "lll", ("user", "<command-name>/x</command-name>" + "<command-args>" * 20000),
            ("assistant", None))
    import time
    started = time.monotonic()
    world("day", DAY)
    assert time.monotonic() - started < 5, "the tags are found by position, not by a pattern that backtracks"
