from datetime import datetime
import importlib.util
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

    def run(*args, metrics=None, raw=False):
        config = tmp_path / "config.json"
        config.write_text(json.dumps({"version": 1, "routine": {"dir": str(routine), "sources": []},
                                      "metrics": metrics or {}}), encoding="utf-8")
        result = subprocess.run([sys.executable, str(SCRIPT), "--config", str(config), "--transcripts", str(root),
                                 *args], capture_output=True, encoding="utf-8", timeout=20,
                                env={**os.environ, "TZ": "UTC"})
        assert result.returncode == 0, result.stderr
        return result.stdout if raw else json.loads(result.stdout)

    return run


def test_clock_is_the_union_and_idle_gaps_do_not_count(world):
    out = world("day", DAY)
    # api 10:00-10:08 and 10:30-10:35; web with its subagent 10:02-10:12; hobby 11:00-11:05
    assert out["clock_minutes"] == 12 + 5 + 5
    items = {row["item"]: row for row in out["items"]}
    assert items["ABC-12"]["minutes"] == 13
    assert items["XYZ-7"]["minutes"] == 10
    assert out["unassigned"] == [{"project": "hobby", "minutes": 5, "parallel_minutes": 0, "sessions": 1,
                                  "tokens": out["unassigned"][0]["tokens"]}]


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
    assert world("day", DAY)["groups"]["other"] == 10, "the item's group is its last from"
    if hasattr(os, "mkfifo"):
        os.mkfifo(tmp_path / "routine" / "days" / "2026-12-01.md")
        assert world("day", DAY)["groups"]["other"] == 10, "a pipe among the day files is skipped, not waited on"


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
    session(tmp_path, "fff", ("user", slash("skill", "support ABC-79")))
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


TEAM = dict(cwd="/w/team", branch="feat/T-5-x", hour=14)
ONLY_TEAM = {"projects": ["/w/team"]}


def no_usage(minute):
    entry = json.loads(line("assistant", minute, msg_id="nu", **TEAM))
    del entry["message"]["usage"]
    return json.dumps(entry)


@pytest.fixture
def team(world, tmp_path):
    """One session of item T-5 with a lead and seven subagents. Output tokens: lead 200 (l1, l2), reviewer 400
    (r1, r2), implementer 200 (w1), other 100 (f1, x1, x2, x3, y1); every message has input 10, cache_read 1000."""
    base = tmp_path / "projects" / "w-team"
    write(base / "ttt.jsonl", [
        line("user", 0, text="lead secret text", **TEAM),
        line("assistant", 1, msg_id="l1", **TEAM),
        line("assistant", 20, msg_id="l2", **TEAM),
    ])
    agents = base / "ttt" / "subagents"
    write(agents / "agent-a1.jsonl", [
        line("user", 2, text="sub secret prompt", **TEAM),
        line("assistant", 3, msg_id="r1", out=300, **TEAM), line("assistant", 3, msg_id="r1", out=300, **TEAM),
        no_usage(5),
        line("assistant", 6, msg_id="r2", **TEAM),
    ])
    write(agents / "agent-a2.jsonl", [line("assistant", 8, msg_id="w1", out=200, **TEAM),
                                      line("assistant", 9, msg_id="r2", **TEAM)])  # r2 is a1's
    write(agents / "agent-a3.jsonl", [line("assistant", 1, msg_id="l1", **TEAM),  # a fork replays the lead's l1
                                      line("assistant", 15, msg_id="f1", out=50, **TEAM)])
    write(agents / "agent-a4.jsonl", [line("assistant", 10, msg_id="x1", out=10, **TEAM)])
    write(agents / "agent-a5.jsonl", [line("assistant", 11, msg_id="x2", out=10, **TEAM)])
    write(agents / "agent-a6.jsonl", ["", '{"type": "assist', line("assistant", 12, msg_id="x3", out=10, **TEAM)])
    write(agents / "agent-a7.jsonl", [line("assistant", 13, msg_id="y1", out=20, **TEAM)])
    for name, meta in [("a1", {"description": "reviewer: T-5", "agentType": "general-purpose", "toolUseId": "tu1"}),
                       ("a2", {"description": " Implementer : T-5", "agentType": "general-purpose"}),
                       ("a3", {"agentType": "fork"}), ("a5", {"description": 42}),
                       ("a7", {"description": "Look at the code: carefully"})]:
        (agents / f"agent-{name}.meta.json").write_text(json.dumps(meta), encoding="utf-8")
    (agents / "agent-a4.meta.json").write_text("{not json", encoding="utf-8")  # a6 has no meta file at all
    (agents / "agent-a5.meta.json").write_text("[" * 200_000, encoding="utf-8")  # nested too deep to read
    return world


TEAM_TOKENS = {"input": 100, "output": 900, "cache_read": 10000, "cache_write": 0}
TEAM_DAY = {"date": DAY, "clock_minutes": 20, "clock": "0:20", "agent_minutes": 20, "agent": "0:20",
            "parallel_minutes": 0, "groups": {"unknown": 20}, "groups_clock": {"unknown": "0:20"}, "overlap_minutes": 0,
            "items": [{"item": "T-5", "minutes": 20, "parallel_minutes": 0, "sessions": 1, "tokens": TEAM_TOKENS}],
            "unassigned": [],
            "tokens": TEAM_TOKENS, "rework": [], "skipped_lines": 1}  # the line cut short in agent-a6.jsonl
TEAM_ITEM = {"item": "T-5", "minutes": 20,
             "sessions": [{"session": "ttt", "start": f"{DAY}T14:00+00:00", "end": f"{DAY}T14:20+00:00",
                           "minutes": 20, "branch": "feat/T-5-x", "tokens": TEAM_TOKENS}],
             "tokens": TEAM_TOKENS, "rework": [], "skipped_lines": 1}


def test_subagents_change_no_existing_output(team):
    """Captured from the script before per-agent rows existed: totals with subagents, forks, and bad meta files. The
    h:mm and parallel_minutes fields came later (G002, G041), and so did skipped_lines (SKILLS-69)."""
    assert team("day", DAY, metrics=ONLY_TEAM, raw=True) == json.dumps(TEAM_DAY, separators=(",", ":")) + "\n"
    out = team("item", "t-5")
    assert {key: value for key, value in out.items() if key != "by_agent"} == TEAM_ITEM


def agents_of(out):
    return {row["agent"]: row for row in out["by_agent"]}


def test_item_splits_tokens_by_agent_and_the_rows_add_up(team):
    out = team("item", "t-5")
    rows = agents_of(out)
    assert list(rows) == ["lead", "a1", "a2", "a4", "a5", "a6", "a7", "a3"], "lead, then agents by first reply"
    for name in TEAM_TOKENS:
        assert sum(row["tokens"][name] for row in out["by_agent"]) == out["tokens"][name]
    assert rows["a1"] == {"agent": "a1", "role": "reviewer", "description": "reviewer: T-5", "type": "general-purpose",
                          "model": "model-a", "turns": 2,
                          "tokens": {"input": 20, "output": 400, "cache_read": 2000, "cache_write": 0},
                          "first": f"{DAY}T14:03+00:00", "last": f"{DAY}T14:06+00:00", "wall_minutes": 3}
    assert rows["lead"]["turns"] == 2 and rows["lead"]["tokens"]["output"] == 200
    assert rows["a2"]["turns"] == 1 and rows["a2"]["tokens"]["output"] == 200, "r2 belongs to a1, read first"
    assert rows["a2"]["role"] == "implementer"


def test_a_fork_replay_stays_with_the_lead(team):
    rows = agents_of(team("item", "t-5"))
    assert rows["a3"]["type"] == "fork" and rows["a3"]["turns"] == 1
    assert rows["a3"]["first"] == f"{DAY}T14:15+00:00", "the replayed l1 does not move the fork's first"
    assert rows["a3"]["tokens"]["output"] == 50


def test_existing_subagent_without_meta_is_other_and_counted_once(world):
    out = world("item", "xyz-7")
    rows = agents_of(out)
    assert rows["lead"]["tokens"]["output"] == 100 and rows["1"]["tokens"]["output"] == 50
    assert rows["1"]["role"] == "other" and rows["1"]["description"] is None
    assert sum(row["tokens"]["output"] for row in out["by_agent"]) == out["tokens"]["output"] == 150


def test_bad_or_missing_meta_gives_role_other(team):
    rows = agents_of(team("item", "t-5"))
    for name in ("a3", "a4", "a5", "a6", "a7"):
        assert rows[name]["role"] == "other", name
    assert rows["a4"]["description"] is None and rows["a4"]["type"] is None, "meta that is not JSON"
    assert rows["a5"]["description"] is None, "a description that is not a string"
    assert rows["a7"]["description"] == "Look at the code: carefully", "more than one word before the colon"


def test_group_role_adds_shares_of_output(team):
    out = team("day", DAY, "--group", "role", metrics=ONLY_TEAM)
    roles = {row["role"]: row for row in out["by_role"]}
    assert [row["role"] for row in out["by_role"]] == ["reviewer", "implementer", "lead", "other"]
    assert {role: row["output_pct"] for role, row in roles.items()} == {
        "reviewer": 44.4, "implementer": 22.2, "lead": 22.2, "other": 11.1}
    assert {role: row["agents"] for role, row in roles.items()} == {
        "reviewer": 1, "implementer": 1, "lead": 0, "other": 5}
    assert roles["other"]["turns"] == 5 and roles["reviewer"]["first"] == f"{DAY}T14:03+00:00"
    assert {key: value for key, value in out.items() if key != "by_role"} == TEAM_DAY
    item = team("item", "t-5", "--group", "role")
    assert item["by_role"] == out["by_role"]
    assert "by_role" in team("range", DAY, DAY, "--group", "role", metrics=ONLY_TEAM)


def test_no_message_text_in_the_output(team):
    out = team("item", "t-5", "--group", "role", raw=True)
    for text in ("lead secret text", "sub secret prompt", "tu1", "continue"):
        assert text not in out


def test_from_and_to_clip_time_and_tokens(team):
    window = ["--from", f"{DAY}T14:00:00Z", "--to", f"{DAY}T14:10:00Z"]
    out = team("day", DAY, *window, metrics=ONLY_TEAM)
    assert out["clock_minutes"] == 10
    assert out["tokens"]["output"] == 100 + 300 + 100 + 200, "l1, r1, r2, w1; x1 at 14:10 is outside"
    assert out["window"] == {"from": f"{DAY}T14:00+00:00", "to": f"{DAY}T14:10+00:00"}
    item = team("item", "t-5", *window)
    assert item["minutes"] == 10 and item["tokens"] == out["tokens"]
    assert sorted(agents_of(item)) == ["a1", "a2", "lead"]
    later = team("day", DAY, "--from", f"{DAY}T23:00:00Z", metrics=ONLY_TEAM)
    assert later["clock_minutes"] == 0 and later["items"] == []


def test_from_after_to_is_refused(team, tmp_path):
    result = subprocess.run([sys.executable, str(SCRIPT), "--config", str(tmp_path / "config.json"), "--transcripts",
                             str(tmp_path / "projects"), "item", "t-5", "--from", f"{DAY}T15:00", "--to",
                             f"{DAY}T14:00"], capture_output=True, encoding="utf-8", timeout=20)
    assert result.returncode == 1 and "--to is not after --from" in result.stderr


def run_raw(tmp_path, *args):
    return subprocess.run([sys.executable, str(SCRIPT), "--config", str(tmp_path / "config.json"), "--transcripts",
                           str(tmp_path / "projects"), *args], capture_output=True, encoding="utf-8", timeout=20,
                          env={**os.environ, "TZ": "UTC"})


@pytest.mark.parametrize("args, days", [
    (["day", DAY, "--from", "2026-12-02T09:00", "--to", "2026-12-02T10:00"], "2026-11-30 to 2026-11-30"),
    (["day", DAY, "--from", "2026-11-29T09:00", "--to", "2026-11-29T10:00"], "2026-11-30 to 2026-11-30"),
    (["day", DAY, "--from", "2026-12-01T00:00"], "2026-11-30 to 2026-11-30"),
    (["range", DAY, "2026-12-01", "--from", "2026-12-05T09:00", "--to", "2026-12-05T10:00"],
     "2026-11-30 to 2026-12-01"),
])
def test_a_window_outside_the_days_asked_for_is_refused(team, tmp_path, args, days):
    result = run_raw(tmp_path, *args)
    assert result.returncode == 1 and result.stdout == ""
    assert result.stderr == f"refused: --from/--to do not overlap the days asked for ({days})\n"


def test_a_window_inside_the_days_asked_for_is_not_refused(team):
    out = team("range", DAY, "2026-12-01", "--from", f"{DAY}T14:00:00Z", "--to", f"{DAY}T14:10:00Z",
               metrics=ONLY_TEAM)
    assert out["clock_minutes"] == 10


def test_a_subagent_written_in_the_window_counts_when_its_main_transcript_is_older(team, tmp_path):
    """The main transcript was last written before the window; the subagents were written after it."""
    base = tmp_path / "projects" / "w-team"
    before = datetime.fromisoformat(f"{DAY}T14:00:00+00:00").timestamp()
    os.utime(base / "ttt.jsonl", (before, before))
    later = before + 3600
    for path in (base / "ttt" / "subagents").glob("*.jsonl"):
        os.utime(path, (later, later))
    out = team("day", DAY, "--from", f"{DAY}T14:10:00Z", "--to", f"{DAY}T14:16:00Z", metrics=ONLY_TEAM)
    assert out["tokens"]["output"] == 10 + 10 + 10 + 20 + 50, "x1, x2, x3, y1, f1"
    assert out["clock_minutes"] == 6 and out["items"][0]["item"] == "T-5"
    assert out["window"] == {"from": f"{DAY}T14:10+00:00", "to": f"{DAY}T14:16+00:00"}


def test_a_session_older_than_the_window_is_skipped_as_a_whole(team, tmp_path):
    base = tmp_path / "projects" / "w-team"
    old = datetime.fromisoformat(f"{DAY}T14:30:00+00:00").timestamp()
    for path in base.rglob("*.jsonl"):
        os.utime(path, (old, old))
    out = team("day", DAY, "--from", f"{DAY}T15:00:00Z", metrics=ONLY_TEAM)
    assert out["clock_minutes"] == 0 and out["items"] == [] and out["tokens"]["output"] == 0


def test_rows_have_usd_only_with_prices(team):
    out = team("item", "t-5", "--group", "role")
    assert not any("usd" in row["tokens"] for row in out["by_agent"] + out["by_role"])
    out = team("item", "t-5", "--group", "role", metrics={"prices": {"model-a": {"output": 10}}})
    assert all("usd" in row["tokens"] for row in out["by_agent"] + out["by_role"])
    assert agents_of(out)["a1"]["tokens"]["usd"] == round(400 * 10 / 1_000_000, 2)


def test_no_subagents_folder_gives_a_lone_lead(world):
    out = world("item", "abc-12", "--group", "role")
    assert [row["agent"] for row in out["by_agent"]] == ["lead"]
    assert [(row["role"], row["output_pct"]) for row in out["by_role"]] == [("lead", 100.0)]


def test_a_link_to_a_moved_transcript_and_a_line_that_is_not_an_object_are_skipped(team, tmp_path):
    agents = tmp_path / "projects" / "w-team" / "ttt" / "subagents"
    (agents / "agent-gone.jsonl").symlink_to(tmp_path / "nowhere.jsonl")
    write(agents / "agent-b1.jsonl", ["[1, 2]", '"text"', line("assistant", 14, msg_id="z1", out=0, **TEAM)])
    (agents / "agent-b1.meta.json").write_text("[]", encoding="utf-8")
    out = team("item", "t-5")
    assert out["tokens"]["output"] == 900 and agents_of(out)["b1"]["role"] == "other"
    assert "gone" not in agents_of(out)


def test_an_invalid_id_pattern_is_refused_not_a_traceback(tmp_path):
    (tmp_path / "config.json").write_text(json.dumps({"version": 1, "metrics": {"id_pattern": "["}}),
                                          encoding="utf-8")
    (tmp_path / "projects").mkdir()
    result = run_raw(tmp_path, "day", DAY)
    assert result.returncode == 1 and result.stderr.startswith("refused:")
    assert "Traceback" not in result.stderr


def broken(*without, message=None, **changes):
    """A reply at 10:03 in a project no other line is in, changed. `message` changes keys inside it when a dict."""
    entry = json.loads(line("assistant", 3, cwd="/w/other", branch="feature/abc-12-other", msg_id="bad"))
    if isinstance(message, dict):
        message = {**entry["message"], **message}
    entry.update(changes, **({} if message is None else {"message": message}))
    return json.dumps({key: value for key, value in entry.items() if key not in without})


BAD_LINES = {
    "no-time": broken("timestamp"), "null-time": broken(timestamp=None), "not-a-date": broken(timestamp="not a time"),
    "number-time": broken(timestamp=1764500000), "out-of-range": broken(timestamp="0001-01-01T00:00:00+14:00"),
    "message-text": broken(message="text"), "message-list": broken(message=[]), "cwd-number": broken(cwd=5),
    "branch-list": broken(gitBranch=[]), "uuid-list": broken(uuid=[], message={"id": None}),
    "id-list": broken(message={"id": ["x"]}), "model-list": broken(message={"model": []}),
    "usage-text": broken(message={"usage": "bad"}), "token-text": broken(message={"usage": {"output_tokens": ""}}),
    "token-true": broken(message={"usage": {"output_tokens": True}}), "content-number": broken(message={"content": 5}),
    "text-number": broken(type="user", message={"content": [{"type": "text", "text": 5}]}),
    "token-negative": broken(message={"usage": {"output_tokens": -5}}),
    "token-huge": broken(message={"usage": {"output_tokens": 10 ** 400}}),
    "cut": '{"type":"assistant",', "not-an-object": "[]", "digits": "1" * 5000, "nested": "[" * 200_000,
}


@pytest.mark.parametrize("bad", BAD_LINES.values(), ids=BAD_LINES)
@pytest.mark.parametrize("command", [["day", DAY], ["range", DAY, DAY], ["item", "ABC-12"]], ids=lambda c: c[0])
def test_a_line_that_cannot_be_measured_is_left_out_and_counted(world, tmp_path, command, bad):
    """SKILLS-69: one bad timestamp stopped the whole report with a traceback."""
    before = world(*command)
    assert "skipped_lines" not in before
    path = tmp_path / "projects/w-api/aaa.jsonl"
    path.write_text(bad + "\n" + path.read_text(encoding="utf-8") + bad + "\n", encoding="utf-8")
    assert world(*command) == {**before, "skipped_lines": 2}


def test_a_line_with_a_byte_that_is_not_utf8_is_left_out_and_counted(world, tmp_path):
    before = world("day", DAY)
    path = tmp_path / "projects/w-api/aaa.jsonl"
    path.write_bytes(path.read_bytes() + broken(message={"content": "caf?"}).encode().replace(b"?", b"\xff") + b"\n")
    assert world("day", DAY) == {**before, "skipped_lines": 1}


@pytest.mark.parametrize("command", [["day", DAY], ["range", DAY, DAY], ["item", "ABC-12"]], ids=lambda c: c[0])
def test_half_an_emoji_does_not_stop_the_report(tmp_path, command):
    """A harness that cuts a text can leave one: valid JSON, and nothing a UTF-8 output can hold."""
    write(tmp_path / "p/x/aaa.jsonl", [line("assistant", 0, cwd="/w/half \ud83d", branch="abc-12 \ud83d", msg_id="a"),
                                       line("assistant", 3, cwd="/w/half \ud83d", branch="abc-12 \ud83d", msg_id="b")])
    write(tmp_path / "p/x/bbb.jsonl", [line("assistant", 0, cwd="/w/half \ud83d", branch="main", msg_id="c")])
    (tmp_path / "config.json").write_text('{"version": 1}', encoding="utf-8")
    result = subprocess.run([sys.executable, str(SCRIPT), "--config", str(tmp_path / "config.json"), "--transcripts",
                             str(tmp_path / "p"), *command], capture_output=True, encoding="utf-8", timeout=20,
                            env={**os.environ, "TZ": "UTC"})
    assert (result.returncode, result.stderr) == (0, "")
    assert "half \\ud83d" in result.stdout or "abc-12 \\ud83d" in result.stdout  # as JSON writes it, so it reads back
    assert "skipped_lines" not in json.loads(result.stdout)  # the line is measured, its tokens included


def test_two_folders_that_differ_in_half_an_emoji_stay_two_groups(tmp_path):
    """Written as `?`, it gave the key of the folder really named so, and JSON kept one of the two."""
    for name, cwd in (("aaa", "/w/?"), ("bbb", "/w/\ud83d")):
        write(tmp_path / f"p/x/{name}.jsonl", [line("user", 0, cwd=cwd, branch="main"),
                                               line("assistant", 5, cwd=cwd, branch="main", msg_id=name)])
    (tmp_path / "config.json").write_text('{"version": 1}', encoding="utf-8")
    result = subprocess.run([sys.executable, str(SCRIPT), "--config", str(tmp_path / "config.json"), "--transcripts",
                             str(tmp_path / "p"), "day", DAY], capture_output=True, encoding="utf-8", timeout=20,
                            env={**os.environ, "TZ": "UTC"})
    pairs = json.loads(result.stdout, object_pairs_hook=lambda found: found)
    assert "project:?" in result.stdout and "project:\\ud83d" in result.stdout, pairs


def test_a_session_with_no_line_to_measure_still_counts_its_lines(world, tmp_path):
    before = world("day", DAY)
    write(tmp_path / "projects/w-api/ddd.jsonl", [broken(timestamp="x")])
    assert world("day", DAY) == {**before, "skipped_lines": 1}


def test_a_text_block_with_no_text_is_not_the_message_that_names_the_item(world, tmp_path):
    entry = json.loads(line("user", 0, cwd="/w/web"))
    entry["message"]["content"] = [{"type": "text", "text": None}]
    path = tmp_path / "projects/w-web/bbb.jsonl"
    path.write_text(json.dumps(entry) + "\n" + path.read_text(encoding="utf-8"), encoding="utf-8")
    out = world("day", DAY)
    assert [row["minutes"] for row in out["items"] if row["item"] == "XYZ-7"] == [12]  # 10:00 to 10:12: it counts
    assert "skipped_lines" not in out


@pytest.mark.parametrize("bad", ["5", "[]", pytest.param("1" * 5000, id="digits"), '{"ts": 5, "item": "ABC-12", "event": "done"}',
                                 '{"ts": "0001-01-01T00:00:00+14:00", "item": "ABC-12", "event": "done"}',
                                 '{"ts": "2026-11-30T09:00:00", "event": "done"}',
                                 '{"ts": "2026-11-30T09:00:00", "item": 7, "event": "done"}'])
def test_a_bad_event_line_does_not_stop_the_report(world, tmp_path, bad):
    before = world("day", DAY)
    with (tmp_path / "routine/events.jsonl").open("a", encoding="utf-8") as handle:
        handle.write(bad + "\n")
    assert world("day", DAY) == before


def test_an_event_line_that_is_not_utf8_does_not_stop_the_report(world, tmp_path):
    before = world("day", DAY)
    with (tmp_path / "routine/events.jsonl").open("ab") as handle:
        handle.write(b"\xff\n")
    assert world("day", DAY) == before


NOBODY = "~nosuchuser_zz/x"


@pytest.mark.parametrize("settings, args, named", [
    ({"metrics": {"transcripts": NOBODY}}, [], "metrics.transcripts"),
    ({"metrics": {"projects": ["/w/api", NOBODY]}}, ["--transcripts", "projects"], "metrics.projects"),
    ({"routine": {"dir": NOBODY, "sources": []}}, ["--transcripts", "projects"], "routine.dir"),
    ({}, ["--transcripts", NOBODY], "--transcripts"),
])
def test_a_path_of_a_user_that_does_not_exist_is_refused_by_its_setting(world, tmp_path, settings, args, named):
    """A prefix left out in silence would count every project when it is the only one."""
    config = tmp_path / "home.json"
    config.write_text(json.dumps({"version": 1, **settings}), encoding="utf-8")
    result = subprocess.run([sys.executable, str(SCRIPT), "--config", str(config), *args, "day", DAY], cwd=tmp_path,
                            capture_output=True, encoding="utf-8", timeout=20)
    assert (result.returncode, result.stdout) == (1, "")
    assert result.stderr == f"refused: {named}: no home folder for {NOBODY}\n"


@pytest.mark.parametrize("args, env, named", [(["--config", NOBODY], {}, "--config"),
                                              ([], {"JSMD_CONFIG": NOBODY}, "JSMD_CONFIG"),
                                              ([], {"XDG_CONFIG_HOME": NOBODY}, "XDG_CONFIG_HOME")])
def test_a_settings_path_of_a_user_that_does_not_exist_is_refused(args, env, named):
    result = subprocess.run([sys.executable, str(SCRIPT), *args, "day", DAY], capture_output=True, encoding="utf-8",
                            timeout=20, env={**{k: v for k, v in os.environ.items() if k != "JSMD_CONFIG"}, **env})
    assert (result.returncode, result.stdout) == (1, "")
    assert result.stderr.startswith(f"refused: {named}: no home folder for {NOBODY}")


@pytest.mark.parametrize("env", [{"XDG_CONFIG_HOME": "~/conf"}, {"JSMD_CONFIG": "~/conf/jsmd/config.json"}], ids=list)
def test_a_settings_path_under_the_home_folder_is_read(world, tmp_path, env):
    """Taken as it is, the path named no file, and the report went on as with no settings: every project, no prices."""
    write(tmp_path / "conf/jsmd/config.json", [json.dumps({"version": 1, "metrics": {"projects": ["/w/web"]}})])
    clean = {k: v for k, v in os.environ.items() if k != "JSMD_CONFIG"}
    result = subprocess.run([sys.executable, str(SCRIPT), "--transcripts", str(tmp_path / "projects"), "day", DAY],
                            capture_output=True, encoding="utf-8", timeout=20, cwd=tmp_path,
                            env={**clean, "HOME": str(tmp_path), "TZ": "UTC", **env})
    assert (result.returncode, result.stderr) == (0, "")
    assert {row["item"] for row in json.loads(result.stdout)["items"]} == {"XYZ-7"}


def test_a_path_no_user_name_can_hold_is_refused(tmp_path):
    config = tmp_path / "config.json"
    config.write_text('{"version": 1, "metrics": {"transcripts": "~\\ud800/x"}}', encoding="utf-8")
    result = subprocess.run([sys.executable, str(SCRIPT), "--config", str(config), "day", DAY], capture_output=True,
                            encoding="utf-8", timeout=20)
    assert (result.returncode, result.stderr) == (1, "refused: metrics.transcripts: no home folder for ~\\ud800/x\n")


def test_a_session_in_a_linked_worktree_of_a_counted_repo_is_counted(world, tmp_path):
    repo, worktree = tmp_path / "repo", tmp_path / "elsewhere" / "wt"
    repo.mkdir()
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.com", "GIT_CONFIG_GLOBAL": os.devnull}
    for args in (["init", "-q", "-b", "main"], ["commit", "-q", "--allow-empty", "-m", "init"],
                 ["worktree", "add", "-q", "-b", "side", str(worktree)]):
        subprocess.run(["git", *args], cwd=repo, env=env, check=True, capture_output=True)
    there = dict(cwd=str(worktree), branch="side")
    write(tmp_path / "projects" / "wt" / "ddd.jsonl", [line("user", 0, hour=12, **there),
                                                        line("assistant", 5, hour=12, msg_id="w1", **there)])
    out = world("day", DAY, metrics={"projects": [str(repo)]})
    assert out["clock_minutes"] == 5


def test_sessions_in_one_cwd_resolve_its_places_once(tmp_path, monkeypatch):
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "metrics_under_test", Path(__file__).resolve().parents[1] / "skills" / "jsmd" / "scripts" / "metrics.py")
    metrics = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(metrics)
    calls = []

    class Config:
        @staticmethod
        def places(cwd):
            calls.append(cwd)
            return [cwd]

    monkeypatch.setattr(metrics, "config_module", lambda: Config)
    for _ in range(2):
        assert metrics.in_projects(str(tmp_path), [str(tmp_path / "other")]) is False
    assert calls == [tmp_path]


def burst(name, start, seconds, branch="main"):
    """A session of two messages, `seconds` apart, starting `start` seconds after 10:00."""
    def at(offset):
        return f"{DAY}T10:{offset // 60:02d}:{offset % 60:02d}.000Z"
    common = {"cwd": "/w/" + name, "gitBranch": branch, "sessionId": name}
    return [json.dumps({"type": "user", "timestamp": at(start), **common, "message": {"role": "user", "content": "go"}}),
            json.dumps({"type": "assistant", "timestamp": at(start + seconds), **common,
                        "message": {"role": "assistant", "id": name, "model": "m", "usage": {"output_tokens": 1}}})]


def test_two_short_sessions_in_a_row_are_not_parallel(world, tmp_path):
    """G041: each rounds up to one minute and their union rounds down to one, so agent time passed the clock."""
    write(tmp_path / "projects" / "w-p" / "p1.jsonl", burst("p1", 0, 40))
    write(tmp_path / "projects" / "w-p" / "p2.jsonl", burst("p2", 45, 40))
    out = world("day", DAY, metrics={"projects": ["/w/p1", "/w/p2"]})
    assert (out["agent_minutes"], out["clock_minutes"]) == (2, 1)
    assert (out["parallel_minutes"], out["overlap_minutes"]) == (0, 0)


def test_parallel_minutes_count_the_time_two_or_more_sessions_ran_at_once(world, tmp_path):
    for name, start in (("p1", 0), ("p2", 120), ("p3", 180)):  # 0-5, 2-7, 3-8 minutes
        write(tmp_path / "projects" / "w-p" / f"{name}.jsonl", burst(name, start, 300, "feature/abc-12"))
    out = world("day", DAY, metrics={"projects": ["/w/p1", "/w/p2", "/w/p3"]})
    assert (out["clock_minutes"], out["agent_minutes"], out["parallel_minutes"]) == (8, 15, 5)
    assert out["items"][0]["parallel_minutes"] == 5


def test_two_sessions_at_once_on_different_items_are_parallel_for_neither_item(world, tmp_path):
    write(tmp_path / "projects" / "w-p" / "p1.jsonl", burst("p1", 0, 300, "feature/abc-12"))
    write(tmp_path / "projects" / "w-p" / "p2.jsonl", burst("p2", 0, 300, "feature/xyz-7"))
    out = world("day", DAY, metrics={"projects": ["/w/p1", "/w/p2"]})
    assert out["parallel_minutes"] == 5 and [i["parallel_minutes"] for i in out["items"]] == [0, 0]


def test_the_clock_is_printed_in_hours_and_minutes_too(world):
    """G002: the mode shows hours and minutes, and forbids the agent to convert the minutes itself."""
    out = world("range", DAY, "2026-12-01")
    assert out["clock"] == "0:22" and out["days_clock"] == {DAY: "0:22", "2026-12-01": "0:00"}
    assert out["agent"] == f"0:{out['agent_minutes']:02d}"
    assert {name: f"0:{m:02d}" for name, m in out["groups"].items()} == out["groups_clock"]


def test_overlap_minutes_are_rounded_once(world, tmp_path):
    """Codex review: two sessions of 29 seconds at once gave groups of 0, a clock of 0, and an overlap of 1."""
    write(tmp_path / "projects" / "w-p" / "p1.jsonl", burst("p1", 0, 29))
    write(tmp_path / "projects" / "w-p" / "p2.jsonl", burst("p2", 0, 29))
    out = world("day", DAY, metrics={"projects": ["/w/p1", "/w/p2"]})
    assert (out["clock_minutes"], out["overlap_minutes"], out["parallel_minutes"]) == (0, 0, 0)


def test_a_session_active_across_a_window_with_no_message_in_it_counts(world, tmp_path):
    """Codex review: 10:00-10:10 was dropped from 10:03-10:07, and the session beside it did not look parallel."""
    write(tmp_path / "projects" / "w-p" / "p1.jsonl", burst("p1", 0, 600, "feature/abc-12"))
    write(tmp_path / "projects" / "w-p" / "p2.jsonl", burst("p2", 240, 120))
    window = ("--from", f"{DAY}T10:03:00+00:00", "--to", f"{DAY}T10:07:00+00:00")
    only = {"projects": ["/w/p1", "/w/p2"]}
    out = world("day", DAY, *window, metrics=only)
    assert (out["clock_minutes"], out["agent_minutes"], out["parallel_minutes"]) == (4, 6, 2)
    item = world("item", "ABC-12", *window, metrics=only)
    assert [(s["minutes"], s["start"]) for s in item["sessions"]] == [(4, f"{DAY}T10:03+00:00")]


@pytest.mark.parametrize("minutes, shown", [(0, "0:00"), (59, "0:59"), (60, "1:00"), (62, "1:02"), (1501, "25:01")])
def test_a_clock_of_an_hour_or_more_is_shown_in_hours(minutes, shown):
    """Review of #125: every other test stays under an hour, so `0:62` would pass."""
    spec = importlib.util.spec_from_file_location("metrics", SCRIPT)
    metrics = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(metrics)
    assert metrics.hours(minutes) == shown


def at(second, kind, content, msg_id=None, out=10, **fields):
    """A line `second` seconds after 15:00, with content blocks."""
    message = {"role": kind, "content": content}
    if kind == "assistant":
        message.update(id=msg_id, model="model-a", usage={"input_tokens": 1, "output_tokens": out})
    return json.dumps({"type": kind, "timestamp": f"{DAY}T15:{second // 60:02d}:{second % 60:02d}.000Z",
                       "cwd": "/w/steps", "gitBranch": "main", "message": message, **fields})


def call(call_id, name, **given):
    return {"type": "tool_use", "id": call_id, "name": name, "input": given}


def result(call_id, **fields):
    return [{"type": "tool_result", "tool_use_id": call_id, "content": "SECRET result", **fields}]


SKILL = "/opt/kit/helper"  # not under a `skills` folder: only the load message tells it is a skill
REVIEW = {"file_path": f"{SKILL}/modes/review.md"}
STEPS = [
    at(0, "user", "SECRET prompt"),
    at(5, "assistant", [call("c1", "Skill", skill="helper")], "s1"),
    at(6, "user", result("c1")),
    at(6, "user", [{"type": "text", "text": f"Base directory for this skill: {SKILL}\n\nSECRET body"}], isMeta=True),
    at(10, "assistant", [call("c2", "Read", **REVIEW)], "s2"),
    at(11, "user", result("c2")),
    at(20, "assistant", [{"type": "text", "text": "SECRET plan"}], "s3"),
    at(80, "user", "SECRET answer"),                                                # 60 s of waiting for the user
    at(84, "assistant", [call("c3", "Edit", file_path="/w/SECRET.py")], "s4"),      # one reply on two lines, with the
    at(85, "user", result("c3")),                                                   # first result between them
    at(86, "assistant", [call("c4", "Bash", command=f"cat {SKILL}/modes/review.md /w/SECRET.txt")], "s4"),
    at(96, "user", result("c4")),
    at(100, "assistant", [call("c5", "Read", **REVIEW)], "s5"), at(101, "user", result("c5")),
    at(102, "assistant", [call("c6", "Read", **REVIEW, offset=40)], "s6"), at(103, "user", result("c6")),
    at(104, "assistant", [call("c7", "Read", **REVIEW)], "s7"), at(105, "user", result("c7", is_error=True)),
    at(107, "assistant", [call("c8", "Agent", description="reviewer: SECRET", prompt="SECRET")], "s8"),
    at(108, "user", result("c8")),
    at(138, "user", "<task-notification>SECRET</task-notification>"),
    at(140, "assistant", [{"type": "text", "text": "SECRET report"}], "s9", out=20),
]


@pytest.fixture
def steps(world, tmp_path):
    base = tmp_path / "projects" / "w-steps"
    write(base / "sss.jsonl", STEPS)
    agents = base / "sss" / "subagents"
    write(agents / "agent-r1.jsonl", [at(108, "user", "SECRET brief"),
                                      at(118, "assistant", [call("d1", "Read", **REVIEW)], "t1", out=7),
                                      at(119, "user", result("d1")),
                                      at(137, "assistant", [{"type": "text", "text": "SECRET"}], "t2", out=8)])
    (agents / "agent-r1.meta.json").write_text(json.dumps({"description": "reviewer: SECRET", "agentType": "reader"}),
                                               encoding="utf-8")
    write(agents / "agent-r2.jsonl", [at(5, "assistant", [call("c1", "Skill", skill="helper")], "s1"),
                                      at(10, "assistant", [call("c2", "Read", **REVIEW)], "s2"),  # a fork's replay
                                      at(110, "user", "SECRET"), at(115, "assistant", [], "t3", out=1)])
    return world


def test_session_splits_time_and_tokens_by_what_each_reply_did(steps):
    out = steps("session", "sss")
    assert [(r["phase"], r["mode"], r["kind"], r["replies"], r["seconds"], r["reply_seconds"], r["tool_seconds"])
            for r in out["timeline"]] == [
        ("before_first_edit", None, "skill", 2, 11.0, 9.0, 2.0),
        ("before_first_edit", "review", "text", 1, 9.0, 9.0, 0.0),
        ("before_first_edit", "review", "wait:user", 0, 60.0, 0.0, 0.0),
        ("first_to_last_edit", "review", "edit+shell", 1, 16.0, 5.0, 11.0),
        ("after_last_edit", "review", "skill", 3, 9.0, 6.0, 3.0),
        ("after_last_edit", "review", "agent", 1, 3.0, 2.0, 1.0),
        ("after_last_edit", "review", "wait:background", 0, 30.0, 0.0, 0.0),
        ("after_last_edit", "review", "text", 1, 2.0, 2.0, 0.0)]
    assert out["seconds"] == 140
    lead = steps("session", "sss", "--group", "role")["by_role"]
    lead = next(row["tokens"] for row in lead if row["role"] == "lead")
    for rows in (out["by_step"], out["by_phase"], out["timeline"]):
        assert sum(row["seconds"] for row in rows) == out["seconds"]
        assert {name: sum(row["tokens"][name] for row in rows) for name in lead} == lead, "a reply counts once"
    text = next(row for row in out["by_step"] if (row["mode"], row["kind"]) == ("review", "text"))
    assert (text["replies"], text["tokens"]["output"], text["output_pct"], text["seconds_pct"]) == (2, 30, 30.0, 7.9)
    assert lead["output"] + sum(row["tokens"]["output"] for row in out["agents"]) == out["tokens"]["output"]


def test_session_counts_skill_files_read_and_read_again_per_reader(steps):
    out = steps("session", "sss")
    assert out["skill_loads"] == {"helper": 1}
    assert out["skill_files"] == [
        {"file": "helper/modes/review.md", "reader": "lead", "reads": 3, "rereads": 1, "in_shell": 1},
        {"file": "helper/modes/review.md", "reader": "r1", "reads": 1, "rereads": 0, "in_shell": 0}
    ], "another part is no reread, a failed read is no read, and a fork's replay is the lead's"


def test_session_lists_each_subagent_and_the_calls_made(steps):
    out = steps("session", "sss")
    assert out["agent_calls"] == {"made": 1, "failed": 0}
    rows = {row["agent"]: row for row in out["agents"]}
    assert rows["r1"] == {"agent": "r1", "role": "reviewer", "type": "reader", "model": "model-a", "turns": 2,
                          "tokens": {"input": 2, "output": 15, "cache_read": 0, "cache_write": 0}, "seconds": 29.0}
    assert (rows["r2"]["turns"], rows["r2"]["seconds"]) == (1, 5.0), "a fork starts after what it replays"


def test_session_prints_no_text_prompt_command_or_other_path(steps):
    assert "SECRET" not in steps("session", "sss", "--group", "role", raw=True)


def test_session_window_and_unknown_id(steps, tmp_path):
    out = steps("session", "sss", "--from", f"{DAY}T15:01:20Z", "--to", f"{DAY}T15:01:37Z")
    assert (out["seconds"], [row["kind"] for row in out["timeline"]]) == (17, ["edit+shell", "skill"])
    assert [row["replies"] for row in out["timeline"]] == [1, 0], "the second reply was begun, its line is outside"
    assert out["skill_files"] == [
        {"file": "helper/modes/review.md", "reader": "lead", "reads": 0, "rereads": 0, "in_shell": 1}
    ], "the message that names the skill's folder came before the window"
    assert out["skill_loads"] == {}
    for args in (["nope"], ["sss", "--from", f"{DAY}T16:00:00Z"]):
        refused = run_raw(tmp_path, "session", *args)
        assert refused.returncode == 1 and refused.stderr.startswith(f"refused: no session {args[0]} to measure")


def test_a_skill_under_a_skills_folder_needs_no_load_message(world, tmp_path):
    root = "/r/skills/skills/kit"
    write(tmp_path / "projects/w-steps/uuu.jsonl", [
        at(0, "user", "go"), at(1, "assistant", [call("e1", "Read", file_path=f"{root}/SKILL.md")], "u1"),
        at(2, "user", result("e1")),
        at(3, "assistant", [call("e2", "Bash", command=f'python3 "{root}/scripts/x.py"; ls {root}/modes')], "u2")])
    out = world("session", "uuu")
    assert [(r["file"], r["reads"], r["in_shell"]) for r in out["skill_files"]] == [
        ("kit/SKILL.md", 1, 0), ("kit/scripts/x.py", 0, 1)]
    assert [row["kind"] for row in out["timeline"]] == ["skill", "shell"] and out["by_phase"][0]["phase"] == "no_edit"


def test_a_block_the_harness_does_not_write_is_passed_over(world, tmp_path):
    odd = [5, {"type": "tool_use", "id": [], "name": "Read"}, {"type": "tool_use", "id": "o1", "name": {}},
           {"type": "tool_use", "id": "o2", "name": "Read", "input": "x"}, call("o3", "Read", file_path=5),
           call("o4", "Bash", command=["x"])]
    write(tmp_path / "projects/w-steps/ooo.jsonl", [
        at(0, "user", "go"), at(4, "assistant", odd, "o"), at(6, "user", [{"type": "tool_result", "tool_use_id": {}}]),
        at(7, "user", result("gone")), at(9, "user", "SECRET summary", isCompactSummary=True)])
    out = world("session", "ooo")
    assert "skipped_lines" not in out and out["seconds"] == 9 == sum(row["seconds"] for row in out["by_step"])
    assert [row["kind"] for row in out["timeline"]] == ["read+shell", "wait:user", "wait:other"]


def test_a_skills_folder_of_the_project_is_its_code(world, tmp_path):
    write(tmp_path / "projects/w-steps/ppp.jsonl", [
        at(0, "user", "go"),
        at(1, "assistant", [call("p1", "Read", file_path="/w/steps/src/skills/SECRET/a.py")], "p1"),
        at(2, "assistant", [call("p2", "Bash", command="cat src/skills/SECRET/a.py")], "p2"),
        at(3, "assistant", [call("p3", "Read", file_path="/w/steps/.claude/skills/kit/SKILL.md")], "p3")])
    out = world("session", "ppp")
    assert [row["kind"] for row in out["timeline"]] == ["read", "shell", "skill"]
    assert [row["file"] for row in out["skill_files"]] == ["kit/SKILL.md"] and "SECRET" not in json.dumps(out)


def test_time_before_a_line_of_the_harness_is_not_the_last_replys(world, tmp_path):
    write(tmp_path / "projects/w-steps/qqq.jsonl", [
        at(0, "user", "go"), at(5, "assistant", [{"type": "text", "text": "done"}], "q1"),
        at(65, "user", "a reminder", isMeta=True), at(95, "user", "<new-tag>x</new-tag>"),
        at(100, "user", slash("skill", "review"))])
    assert [(row["kind"], row["seconds"]) for row in world("session", "qqq")["timeline"]] == [
        ("text", 5.0), ("wait:other", 90.0), ("wait:user", 5.0)]


def test_a_path_that_leaves_the_skill_folder_is_not_a_skill_file(world, tmp_path):
    """Review of #180: `..` after a skill's name printed the path of another project."""
    out_of = "../../projects/SECRET/notes.md"
    reads = [f"/h/.claude/skills/kit/{out_of}", f"{SKILL}/{out_of}", "/h/.claude/skills/kit/../SECRET.md",
             "C:\\h\\.claude\\skills\\kit\\..\\..\\SECRET\\a.md", "/x/../w/steps/skills/SECRET/a.md",
             "/h/.claude/skills/kit/./modes/../SKILL.md"]
    write(tmp_path / "projects/w-steps/vvv.jsonl", [
        at(0, "user", [{"type": "text", "text": f"Base directory for this skill: {SKILL}"}], isMeta=True),
        *(at(n, "assistant", [call(f"v{n}", "Read", file_path=path)], f"v{n}") for n, path in enumerate(reads, 1)),
        at(20, "assistant", [call("v20", "Bash", command=f"cat ~/.claude/skills/kit/{out_of} {SKILL}/{out_of}")],
           "v20")])
    out = world("session", "vvv")
    assert [(r["file"], r["reads"], r["in_shell"]) for r in out["skill_files"]] == [("kit/SKILL.md", 1, 0)]
    assert "SECRET" not in json.dumps(out) and ".." not in json.dumps(out)


SPLIT = [("--to", f"{DAY}T15:00:20Z"), ("--from", f"{DAY}T15:00:20Z")]


@pytest.mark.parametrize("command", [["day", DAY], ["range", DAY, DAY], ["item", "SP-1"], ["session", "split"]],
                         ids=lambda c: c[0])
def test_a_reply_across_a_window_edge_counts_in_one_window(world, tmp_path, command):
    """Review of #180: its tokens were in both windows, since each saw one of its lines."""
    write(tmp_path / "projects/w-steps/split.jsonl", [
        at(0, "user", "go", gitBranch="SP-1"), at(10, "assistant", [{"type": "text", "text": "a"}], "sp", out=12),
        at(30, "assistant", [call("sp1", "Bash", command="ls")], "sp", out=12), at(40, "user", result("sp1"))])
    only = {"projects": ["/w/steps"]}
    whole = world(*command, metrics=only)["tokens"]["output"]
    assert [world(*command, *window, metrics=only)["tokens"]["output"] for window in SPLIT] == [whole, 0] == [12, 0]


def test_time_that_crosses_a_window_edge_is_cut_there(world, tmp_path):
    """Review of #180: a command that ran past both edges gave no step and no second."""
    write(tmp_path / "projects/w-steps/long.jsonl", [
        at(0, "user", "go"), at(10, "assistant", [call("w1", "Bash", command="make")], "w1"),
        at(1500, "user", result("w1")), at(1510, "assistant", [{"type": "text", "text": "ok"}], "w2")])

    def window(start, end):
        edge = [f"{DAY}T15:{n // 60:02d}:{n % 60:02d}Z" for n in (start, end)]
        out = world("session", "long", "--from", edge[0], "--to", edge[1])
        assert sum(row["seconds"] for row in out["by_step"]) == out["seconds"]
        return out["seconds"], [(r["kind"], r["replies"], r["reply_seconds"], r["tool_seconds"])
                                for r in out["by_step"]]

    assert window(100, 280) == (180, [("shell", 0, 0.0, 180.0)]), "longer than idle_minutes, no line inside"
    assert window(5, 100) == (95, [("shell", 1, 5.0, 90.0)])
    assert window(1400, 1505) == (105, [("shell", 0, 0.0, 100.0), ("text", 0, 5.0, 0.0)])
    assert window(1505, 1560) == (5, [("text", 1, 5.0, 0.0)])


def test_two_windows_side_by_side_add_up_to_the_session(steps):
    whole = steps("session", "sss")
    for second in range(1, 140, 6):
        edge = f"{DAY}T15:{second // 60:02d}:{second % 60:02d}Z"
        parts = [steps("session", "sss", "--to", edge), steps("session", "sss", "--from", edge)]
        assert sum(part["seconds"] for part in parts) == whole["seconds"]
        for agent in whole["agents"]:
            halves = [row for part in parts for row in part["agents"] if row["agent"] == agent["agent"]]
            assert sum(row["seconds"] for row in halves) == agent["seconds"], (agent["agent"], second)
            assert sum(row["turns"] for row in halves) == agent["turns"]
        assert sum(part["tokens"]["output"] for part in parts) == whole["tokens"]["output"]
        for name in ("reads", "rereads", "in_shell"):
            assert sum(row[name] for part in parts for row in part["skill_files"]) == sum(
                row[name] for row in whole["skill_files"]), (name, second)
        for part in parts:
            assert sum(row["seconds"] for row in part["by_step"]) == part["seconds"]


def test_a_mode_opened_before_the_window_still_holds(steps):
    out = steps("session", "sss", "--from", f"{DAY}T15:01:20Z")
    assert {row["mode"] for row in out["by_step"]} == {"review"}


def test_a_read_that_fails_after_the_window_is_no_read(world, tmp_path):
    write(tmp_path / "projects/w-steps/late.jsonl", [
        at(0, "user", "go"), at(5, "assistant", [call("f1", "Read", file_path="/h/.claude/skills/kit/a.md")], "f1"),
        at(9, "user", result("f1", is_error=True))])
    assert world("session", "late", "--to", f"{DAY}T15:00:07Z")["skill_files"] == []


def test_a_notice_the_harness_marks_as_meta_is_a_background_wait(world, tmp_path):
    write(tmp_path / "projects/w-steps/bg.jsonl", [
        at(0, "user", "go"), at(5, "assistant", [call("b1", "Agent")], "b1"), at(6, "user", result("b1")),
        at(66, "user", "<task-notification>x</task-notification>", isMeta=True)])
    assert [(r["kind"], r["seconds"]) for r in world("session", "bg")["by_step"]] == [
        ("agent", 6.0), ("wait:background", 60.0)]


def test_a_subagent_keeps_its_seconds_when_a_window_cuts_it(steps):
    """Second review of #180: 29 seconds whole, 10 and 7 in two windows, since the start was sought inside each."""
    def r1(*window):
        rows = {row["agent"]: row for row in steps("session", "sss", *window)["agents"]}
        return (rows["r1"]["seconds"], rows["r1"]["turns"], rows["r1"]["model"]) if "r1" in rows else None

    edge = f"{DAY}T15:02:10Z"
    assert [r1(), r1("--to", edge), r1("--from", edge)] == [
        (29.0, 2, "model-a"), (22.0, 1, "model-a"), (7.0, 1, "model-a")]
    assert r1("--from", f"{DAY}T15:02:00Z", "--to", edge) == (10.0, 0, None), "it ran, and began no reply there"
    assert r1("--to", f"{DAY}T15:01:40Z") is None, "it had not started"


@pytest.mark.parametrize("idle", [5, 10])
def test_a_window_in_which_only_a_subagent_ran_is_measured(world, tmp_path, idle):
    """Third review of #180: the main transcript was over and the subagent's one command outlasted idle_minutes, so a
    window with no message in it was refused and its seconds were lost."""
    write(tmp_path / "projects/w-steps/tail.jsonl", [
        at(0, "user", "go"), at(5, "assistant", [call("t1", "Agent")], "t1"), at(6, "user", result("t1")),
        at(10, "assistant", [{"type": "text", "text": "started"}], "t2")])
    write(tmp_path / "projects/w-steps/tail/subagents/agent-z.jsonl", [
        at(6, "user", "test it"), at(16, "assistant", [call("z1", "Bash", command="make")], "z1"),
        at(916, "user", result("z1")), at(926, "assistant", [{"type": "text", "text": "ok"}], "z2")])

    def window(*edges):
        out = world("session", "tail", *edges, metrics={"idle_minutes": idle})
        return out["seconds"], out["by_step"] == [], [(row["seconds"], row["turns"]) for row in out["agents"]]

    first, second = f"{DAY}T15:01:00Z", f"{DAY}T15:15:00Z"
    assert window() == (10, False, [(920, 2)])
    assert window("--to", first) == (10, False, [(54, 1)])
    assert window("--from", first, "--to", second) == (0, True, [(840, 0)])
    assert window("--from", second) == (0, True, [(26, 1)])
    refused = run_raw(tmp_path, "session", "tail", "--from", f"{DAY}T15:16:00Z")
    assert refused.returncode == 1 and "no session tail to measure" in refused.stderr, "nothing ran any more"
