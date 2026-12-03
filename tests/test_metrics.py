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


def slash(command, args):
    return (f"<command-message>{command}</command-message>\n<command-name>/{command}</command-name>\n"
            f"<command-args>{args}</command-args>")


def test_a_session_opened_with_a_slash_command_gets_the_item_in_its_arguments(world, tmp_path):
    """A lead opens each item's session as `/skill <mode> <id>`; that first message arrives wrapped in tags and
    was skipped, so every such session counted as unassigned."""
    here = dict(cwd="/w/ops", branch="HEAD")
    write(tmp_path / "projects" / "w-ops" / "ddd.jsonl", [
        line("user", 0, hour=13, text=slash("skill", "todo start ABC-77\nThen: brief it."), **here),
        line("assistant", 4, hour=13, msg_id="d1", **here),
        line("user", 6, hour=13, text="check the risk in the code", **here),
    ])
    write(tmp_path / "projects" / "w-ops" / "eee.jsonl", [
        line("user", 0, hour=14, text=slash("clear", ""), **here),
        line("user", 1, hour=14, text="<local-command-stdout></local-command-stdout>", **here),
        line("user", 2, hour=14, text="look at abc-78 again", **here),
        line("assistant", 5, hour=14, msg_id="e1", **here),
    ])
    items = {row["item"]: row["sessions"] for row in world("day", DAY)["items"]}
    assert items["ABC-77"] == 1, "the id is in the command's arguments"
    assert items["ABC-78"] == 1, "a command with no arguments is skipped, and the next typed text is read"
