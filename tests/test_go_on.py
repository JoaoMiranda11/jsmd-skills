from datetime import datetime, timedelta, timezone
import importlib.util
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import signal
import subprocess
import sys
import time
from types import SimpleNamespace

import pytest

T0 = datetime(2026, 11, 30, 10, 0, tzinfo=timezone(timedelta(hours=-3)))
PLACEHOLDER = "/work/repo"


def item(iid, check="true", **extra):
    return {"id": iid, "title": f"task {iid}", "dir": PLACEHOLDER, "check": check, **extra}


def plan(*items, limits=None, **top):
    return {"goal": "ship the thing", "items": list(items) or [item("T1")],
            "limits": {"max_minutes": 240, **(limits or {})}, **top}


@pytest.fixture(autouse=True)
def no_settings(tmp_path, monkeypatch):
    """`dispatch` reads git.worktree from the settings: keep the user's own file out of every test."""
    monkeypatch.setenv("JSMD_CONFIG", str(tmp_path / "no-settings.json"))


@pytest.fixture
def go(run_script, tmp_path):
    def run(*args, m=0):
        at = (T0 + timedelta(minutes=m)).isoformat()
        result = run_script("go_on.py", "--dir", tmp_path / "state", "--now", at, *args)
        return result.returncode, json.loads(result.stdout) if result.stdout.strip() else None, result.stderr

    def start(the_plan, name="r1"):
        plain = tmp_path / "plain"
        plain.mkdir(exist_ok=True)
        path = tmp_path / "plan.json"
        path.write_text(json.dumps(the_plan).replace(json.dumps(PLACEHOLDER), json.dumps(str(plain))),
                        encoding="utf-8")
        return run("start", name, "--plan", path)

    def states(name="r1", m=0):
        return {row["id"]: row["state"] for row in run("status", name, m=m)[1]["items"]}

    run.start, run.states = start, states
    return run


@pytest.fixture
def plain(tmp_path):
    path = tmp_path / "plain"
    path.mkdir(exist_ok=True)
    return path


def git(path, *args):
    return subprocess.run(["git", *args], cwd=path, check=True, capture_output=True, text=True).stdout.strip()


def make_repo(path):
    path.mkdir()
    git(path, "init", "-q")
    git(path, "config", "user.email", "test@example.com")
    git(path, "config", "user.name", "Test")
    git(path, "config", "commit.gpgsign", "false")
    commit(path, "ok")
    return path


def commit(repo, name):
    (repo / name).write_text(f"{name}\n", encoding="utf-8")
    git(repo, "add", name)
    git(repo, "commit", "-q", "-m", name)


@pytest.fixture
def repo(tmp_path):
    return make_repo(tmp_path / "repo")


def head(repo):
    return git(repo, "rev-parse", "HEAD")


def events_file(tmp_path, name="r1"):
    return tmp_path / "state" / name / "events.jsonl"


def test_help_explains_usage(run_script):
    result = run_script("go_on.py", "--help")
    assert result.returncode == 0 and "events.jsonl" in result.stdout and "verdict" in result.stdout
    assert "release" in result.stdout and "seen" in result.stdout and "no-command" in result.stdout
    assert "note RUN" in result.stdout and "--kind question|confirmation" in result.stdout
    assert "Reached the user" in result.stdout
    assert "leftovers RUN --in REF" in result.stdout and "squash merge reads as not contained" in result.stdout
    assert "dispatch RUN ITEM" in result.stdout and "worktree_setup" in result.stdout


def test_start_writes_a_normalized_plan_and_prints_next(go, tmp_path):
    code, out, _ = go.start(plan(item("T1"), item("T2", after=["T1"])))
    assert code == 0 and out["ready"] == ["T1"] and out["slots"] == 2 and out["stop"] is None
    assert out["dir"] == str(tmp_path / "state" / "r1")
    saved = json.loads((tmp_path / "state" / "r1" / "plan.json").read_text(encoding="utf-8"))
    assert saved["limits"] == {"max_minutes": 240, "parallel": 2, "attempts": 2, "attempt_minutes": 60, "breaker": 3,
                               "review_rounds": 2}
    assert saved["allow"] == ["commit"] and saved["items"][0]["after"] == [] and saved["final_check"] is None


def test_start_refuses_a_bad_name_and_an_existing_run(go):
    assert "run name" in go.start(plan(), name="Bad_Name")[2]
    assert go.start(plan())[0] == 0
    code, _, err = go.start(plan())
    assert code == 1 and "already exists" in err


@pytest.mark.parametrize(("the_plan", "error"), [
    ({**plan(), "extra": 1}, "unknown top-level key(s): extra"),
    ({**plan(), "goal": ""}, "goal: required"),
    ({k: v for k, v in plan().items() if k != "goal"}, "goal: required"),
    ({**plan(), "items": []}, "items: at least one"),
    ({k: v for k, v in plan().items() if k != "items"}, "items: at least one"),
    (plan(item("T1", owner="x")), "item T1: unknown key(s): owner"),
    (plan(item("a b")), "id must be letters"),
    (plan(item("owner/repo#12")), "becomes owner-repo-12"),
    (plan(item(".hidden")), "id must be letters"),
    (plan(item("a..b")), "id must be letters"),
    (plan(item("final")), "'final' is reserved"),
    (plan(item("T1"), item("T1")), "item T1: duplicate id"),
    (plan({k: v for k, v in item("T1").items() if k != "title"}), "item T1: title is required"),
    (plan(item("T1", dir="")), "item T1: dir is required"),
    (plan({k: v for k, v in item("T1").items() if k != "check"}), "item T1: check is required: a task without a check"),
    (plan(item("T1", check="  ")), "check is required"),
    (plan(item("T1", after=["T9"])), "item T1: after names unknown id 'T9'"),
    (plan(item("T1", after=["T2"]), item("T2", after=["T1"])), "dependency cycle: T1 -> T2 -> T1"),
    (plan(item("T1", after=["T1"])), "dependency cycle: T1 -> T1"),
    (plan(allow=["deploy"]), "allow: only commit, push, pr"),
    ({k: v for k, v in plan().items() if k != "limits"}, "limits: required"),
    ({**plan(), "limits": {"parallel": 2}}, "limits.max_minutes"),
    (plan(limits={"max_minutes": 0}), "limits.max_minutes"),
    (plan(limits={"max_minutes": "240"}), "limits.max_minutes"),
    (plan(limits={"parallel": 9}), "limits.parallel"),
    (plan(limits={"parallel": 0}), "limits.parallel"),
    (plan(limits={"attempts": 4}), "limits.attempts"),
    (plan(limits={"attempt_minutes": 0}), "limits.attempt_minutes"),
    (plan(limits={"breaker": 11}), "limits.breaker"),
    (plan(limits={"review_rounds": 6}), "limits.review_rounds: an integer from 0 to 5"),
    (plan(limits={"review_rounds": -1}), "limits.review_rounds"),
    (plan(limits={"retries": 1}), "limits: unknown key(s): retries"),
    (plan(worktree_setup=""), "worktree_setup: a shell command, or leave it out"),
    (plan(worktree_setup=["npm", "ci"]), "worktree_setup: a shell command"),
])
def test_invalid_plans_are_refused_with_the_reason(go, tmp_path, the_plan, error):
    code, _, err = go.start(the_plan)
    assert code == 1 and error in err
    assert not (tmp_path / "state" / "r1").exists()


def test_an_item_waits_for_its_dependency_then_becomes_ready(go, plain):
    go.start(plan(item("T1"), item("T2", after=["T1"])))
    assert go.states() == {"T1": "ready", "T2": "waiting"}
    assert "T2 is waiting" in go("claim", "r1", "T2")[2]
    go("claim", "r1", "T1")
    go("attach", "r1", "T1@1", "--worker", "w-T1@1")
    assert go.states() == {"T1": "running", "T2": "waiting"}
    code, out, _ = go("check", "r1", "T1@1", "--cwd", plain)
    assert code == 0 and out["item_state"] == "done" and out["sha"] is None
    assert go.states() == {"T1": "done", "T2": "waiting"}
    go("note", "r1", "--text", "dependency level 0 on track at abc123")
    assert go.states() == {"T1": "done", "T2": "ready"}


def done_plain(go, plain, iid, m=0):
    go("claim", "r1", iid, m=m)
    go("attach", "r1", f"{iid}@1", "--worker", f"w-{iid}@1", m=m)
    assert go("check", "r1", f"{iid}@1", "--cwd", plain, m=m)[1]["item_state"] == "done"


def test_an_item_waits_until_every_lower_dependency_level_has_its_check_note(go, plain):
    go.start(plan(item("T1"), item("T2", after=["T1"]), item("T3", after=["T2"]), item("T4")))
    done_plain(go, plain, "T1")
    out = go("status", "r1")[1]
    rows = {r["id"]: r for r in out["items"]}
    assert rows["T2"]["state"] == "waiting" and "dependency level 0" in rows["T2"]["reason"]
    assert out["ready"] == ["T4"]
    assert "T2 is waiting" in go("claim", "r1", "T2")[2] and "dependency level 0" in go("claim", "r1", "T2")[2]
    done_plain(go, plain, "T4")
    go("note", "r1", "--item", "T1", "--text", "dependency level 0 on track at abc123")
    assert go.states()["T2"] == "waiting", "a note on an item is not the level's note"
    go("note", "r1", "--text", "dependency level 0 check started")
    assert go.states()["T2"] == "waiting", "a started checker is not a result"
    go("note", "r1", "--text", "dependency level 0 drift noted at abc123")
    assert go.states()["T2"] == "ready"
    done_plain(go, plain, "T2")
    assert go.states()["T3"] == "waiting"
    go("note", "r1", "--text", "dependency level 1 merged nothing at abc123")
    assert go.states()["T3"] == "ready"


@pytest.mark.parametrize("result", ["on track", "drift noted", "checked by the user", "merged nothing"])
def test_each_level_result_note_opens_the_next_level(go, plain, result):
    go.start(plan(item("T1"), item("T2", after=["T1"])))
    done_plain(go, plain, "T1")
    go("note", "r1", "--text", f"dependency level 0 {result} at abc123")
    assert go.states()["T2"] == "ready"


def test_a_level_result_note_without_a_tip_does_not_open_the_next_level(go, plain):
    go.start(plan(item("T1"), item("T2", after=["T1"])))
    done_plain(go, plain, "T1")
    go("note", "r1", "--text", "dependency level 0 on track at ")
    assert go.states()["T2"] == "waiting"
    go("note", "r1", "--text", "dependency level 0 on track at abc123")
    assert go.states()["T2"] == "ready"


def test_status_keeps_the_level_of_an_ask_open_and_answered(go, plain):
    go.start(plan(item("T1"), item("T2", after=["T1"])))
    done_plain(go, plain, "T1")
    go("ask", "r1", "--level", "0", "--text", "widen the scope?")
    go("ask", "r1", "--text", "a run-wide question?")
    asks = {q["text"]: q for q in go("status", "r1")[1]["asks"]}
    assert asks["widen the scope?"]["level"] == 0 and asks["a run-wide question?"]["level"] is None
    go("answer", "r1", "Q1", "--text", "go on")
    answered = go("status", "r1")[1]["answered"]
    assert [(q["q"], q["level"], q["item"]) for q in answered] == [("Q1", 0, None)]


def test_a_level_result_note_is_refused_until_the_level_is_closed(go, plain, repo):
    go.start(plan(item("T1"), item("T2", after=["T1"]), item("T3", after=["T2"])))
    err = go("note", "r1", "--text", "dependency level 0 on track at abc123")[2]
    assert "dependency level 0 is not closed yet (T1)" in err
    assert "no dependency level 9" in go("note", "r1", "--text", "dependency level 9 on track at abc123")[2]
    done_plain(go, plain, "T1")
    assert "dependency level 1 is not closed yet (T2)" in go("note", "r1", "--text",
                                                             "dependency level 1 on track at abc123")[2]
    assert go("note", "r1", "--text", "dependency level 0 on track at abc123")[0] == 0
    assert go("note", "r1", "--item", "T3", "--text", "dependency level 2 on track: an item's note is free")[0] == 0
    done_plain(go, plain, "T2")
    assert go.states()["T3"] == "waiting"
    assert go("note", "r1", "--text", "dependency level 1 on track at abc123")[0] == 0
    assert go.states()["T3"] == "ready"


def test_a_done_item_in_git_keeps_its_level_open_until_merged(go, repo, tmp_path):
    go.start(plan(item("T1", dir=str(repo)), item("T2", dir=str(repo), after=["T1"])))
    git(repo, "branch", "go-on/r1/run")
    go("claim", "r1", "T1", "--from", "go-on/r1/run")
    side = tmp_path / "side"
    git(repo, "worktree", "add", "-q", "-b", "go-on/r1/T1-1", str(side), "go-on/r1/run")
    go("attach", "r1", "T1@1", "--worker", "w1", "--worktree", side)
    commit(side, "work")
    go("check", "r1", "T1@1")
    assert "dependency level 0 is not closed yet (T1)" in go("note", "r1", "--text",
                                                             "dependency level 0 on track at x")[2]
    git(repo, "branch", "-f", "go-on/r1/run", "go-on/r1/T1-1")
    go("merged", "r1", "T1")
    assert go("note", "r1", "--text", "dependency level 0 on track at x")[0] == 0


def test_a_blocking_level_ask_holds_every_item_until_answered(go, plain):
    go.start(plan(item("T1"), item("T2", after=["T1"]), item("T3"), item("T4", after=["T2"])))
    done_plain(go, plain, "T1")
    assert "--level needs an ask without --item" in go("ask", "r1", "--item", "T3", "--level", "0",
                                                         "--text", "widen?")[2]
    assert "no dependency level 7" in go("ask", "r1", "--level", "7", "--text", "widen?")[2]
    assert go("ask", "r1", "--level", "0", "--text", "level 0 drifts from the goal: widen the scope?")[1]["q"] == "Q1"
    out = go("next", "r1")[1]
    rows = {r["id"]: r for r in go("status", "r1")[1]["items"]}
    assert out["ready"] == [] and out["pause"] == "waiting_user"
    assert rows["T3"]["state"] == "waiting" and "Q1" in rows["T3"]["reason"]
    assert "T3 is waiting" in go("claim", "r1", "T3")[2]
    go("answer", "r1", "Q1", "--text", "go on")
    assert go.states() == {"T1": "done", "T2": "waiting", "T3": "ready", "T4": "waiting"}
    done_plain(go, plain, "T3")
    go("note", "r1", "--text", "dependency level 0 checked by the user at abc123")
    assert go.states() == {"T1": "done", "T2": "ready", "T3": "done", "T4": "waiting"}
    done_plain(go, plain, "T2")
    assert go("ask", "r1", "--level", "1", "--text", "level 1 drifts: widen?")[1]["q"] == "Q2"
    assert go.states()["T4"] == "waiting"
    go("answer", "r1", "Q2", "--text", "go on")
    go("note", "r1", "--text", "dependency level 1 checked by the user at abc123")
    assert go.states()["T4"] == "ready"


def session_file(tmp_path, monkeypatch, sid="0b1c2d3e-aaaa-bbbb-cccc-000000000001"):
    """A Claude Code transcript for session sid under a fake config dir, with the session's env set."""
    config = tmp_path / "claude-config"
    path = config / "projects" / "-work-repo" / f"{sid}.jsonl"
    path.parent.mkdir(parents=True)
    path.write_text("{}\n", encoding="utf-8")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(config))
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", sid)
    return path


def test_start_records_the_managing_session_transcript_and_status_shows_it(go, tmp_path, monkeypatch):
    path = session_file(tmp_path, monkeypatch)
    go.start(plan())
    shown = go("status", "r1")[1]["transcripts"]
    assert shown == [{"at": T0.isoformat(), "path": str(path), "exists": True}]
    path.unlink()
    assert go("status", "r1")[1]["transcripts"][0]["exists"] is False


def test_no_session_records_no_transcript_and_the_verb_takes_a_path(go, tmp_path):
    go.start(plan())
    assert go("status", "r1")[1]["transcripts"] == []
    code, _, err = go("transcript", "r1")
    assert code == 1 and "no transcript found" in err and "--path" in err
    assert "no such file" in go("transcript", "r1", "--path", tmp_path / "missing.jsonl")[2]
    given = tmp_path / "session.jsonl"
    given.write_text("{}\n", encoding="utf-8")
    assert go("transcript", "r1", "--path", given, m=1)[1] == {"path": str(given), "recorded": True}
    assert go("transcript", "r1", "--path", given, m=2)[1] == {"path": str(given), "recorded": False}
    assert [t["path"] for t in go("status", "r1")[1]["transcripts"]] == [str(given)]


def test_a_resume_from_another_session_adds_its_transcript(go, tmp_path, monkeypatch):
    first = session_file(tmp_path, monkeypatch)
    go.start(plan())
    go("stop", "r1", m=1)
    go("resume", "r1", "--ack", m=2)
    assert [t["path"] for t in go("status", "r1")[1]["transcripts"]] == [str(first)]
    second = first.with_name("0b1c2d3e-aaaa-bbbb-cccc-000000000002.jsonl")
    second.write_text("{}\n", encoding="utf-8")
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "0b1c2d3e-aaaa-bbbb-cccc-000000000002")
    go("stop", "r1", m=3)
    go("resume", "r1", "--ack", m=4)
    assert [t["path"] for t in go("status", "r1")[1]["transcripts"]] == [str(first), str(second)]


def test_a_session_id_that_matches_no_file_or_a_pattern_records_nothing(go, tmp_path, monkeypatch):
    session_file(tmp_path, monkeypatch)
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "*")
    go.start(plan())
    assert go("status", "r1")[1]["transcripts"] == []


def test_claim_refusals(go):
    go.start(plan(item("T1"), item("T2", after=["T1"]), item("T3"), limits={"parallel": 1}))
    assert "no item 'T9'" in go("claim", "r1", "T9")[2]
    assert "not ready" in go("claim", "r1", "T2")[2]
    code, out, _ = go("claim", "r1", "T1")
    assert code == 0 and out["attempt"] == "T1@1" and out["item"]["check"] == "true" and out["base"] is None
    assert "no free slot" in go("claim", "r1", "T3")[2]
    go("fail", "r1", "T1@1", "--reason", "tests broke")
    assert "must say what differs" in go("claim", "r1", "T1")[2]
    assert go("claim", "r1", "T1", "--change", "smaller step")[1]["attempt"] == "T1@2"
    go("fail", "r1", "T1@2", "--reason", "still broke")
    code, _, err = go("claim", "r1", "T1", "--change", "third try")
    assert code == 1 and "T1 is failed" in err


def test_claim_records_the_head_of_the_item_repository(go, repo, tmp_path):
    go.start(plan(item("T1", dir=str(repo))))
    code, out, _ = go("claim", "r1", "T1")
    assert code == 0 and out["base"] == head(repo)
    claim = [json.loads(line) for line in events_file(tmp_path).read_text(encoding="utf-8").splitlines()][-1]
    assert claim["event"] == "claim" and claim["base"] == head(repo)


def test_check_refuses_uncommitted_tracked_changes_and_lists_untracked_files(go, repo, tmp_path):
    go.start(plan(item("T1", dir=str(repo), check="test -f ok")))
    go("claim", "r1", "T1")
    go("attach", "r1", "T1@1", "--worker", "w-T1@1", "--worktree", repo)
    commit(repo, "work")
    (repo / "ok").write_text("edited, not committed\n", encoding="utf-8")
    code, _, err = go("check", "r1", "T1@1", "--cwd", repo)
    assert code == 1 and f"uncommitted changes in {repo.resolve()}: commit first" in err
    row = go("status", "r1")[1]["items"][0]
    assert row["state"] == "running" and row["receipt"] is None
    assert not (tmp_path / "state" / "r1" / "receipts").exists()
    subprocess.run(["git", "checkout", "--", "ok"], cwd=repo, check=True)
    (repo / "scratch.txt").write_text("untracked\n", encoding="utf-8")
    code, _, err = go("check", "r1", "T1@1", "--cwd", repo)
    assert code == 1 and "untracked files in" in err and "scratch.txt" in err and "--untracked-ok" in err
    code, out, _ = go("check", "r1", "T1@1", "--cwd", repo, "--untracked-ok")
    assert code == 0 and out["pass"] is True and out["exit"] == 0 and out["item_state"] == "done"
    receipt = json.loads(open(out["receipt"], encoding="utf-8").read())
    assert receipt["sha"] == head(repo) and receipt["cmd"] == "test -f ok" and receipt["attempt"] == "T1@1"
    assert receipt["untracked"] == ["scratch.txt"]
    row = go("status", "r1")[1]["items"][0]
    assert row["state"] == "done" and row["sha"] == head(repo) and row["receipt"] == out["receipt"]


def test_attach_refuses_a_worktree_in_another_repository_or_below_the_top(go, repo, tmp_path):
    other = make_repo(tmp_path / "other")
    (repo / "sub").mkdir()
    go.start(plan(item("T1", dir=str(repo))))
    go("claim", "r1", "T1")
    code, _, err = go("attach", "r1", "T1@1", "--worker", "w1")
    assert code == 1 and "--worktree is required" in err
    code, _, err = go("attach", "r1", "T1@1", "--worker", "w1", "--worktree", other)
    assert code == 1 and f"--worktree {other.resolve()} is not a work tree of {repo.resolve()}" in err
    code, _, err = go("attach", "r1", "T1@1", "--worker", "w1", "--worktree", tmp_path / "plain")
    assert code == 1 and "is not a work tree of" in err
    code, _, err = go("attach", "r1", "T1@1", "--worker", "w1", "--worktree", repo / "sub")
    assert code == 1 and "is not the top of its work tree" in err
    assert go.states() == {"T1": "running"}


def test_check_runs_only_in_the_attached_worktree(go, repo, tmp_path):
    go.start(plan(item("T1", dir=str(repo), check="test -f work")))
    go("claim", "r1", "T1")
    side, other = tmp_path / "side", tmp_path / "other"
    git(repo, "worktree", "add", "-q", "-b", "side", str(side))
    git(repo, "worktree", "add", "-q", "-b", "other", str(other))
    go("attach", "r1", "T1@1", "--worker", "w1", "--worktree", side)
    commit(other, "work")
    code, _, err = go("check", "r1", "T1@1", "--cwd", other)
    assert code == 1 and f"--cwd {other.resolve()} is not the work tree attached to T1@1" in err


def test_check_accepts_a_worktree_of_the_same_repository(go, repo, tmp_path):
    go.start(plan(item("T1", dir=str(repo), check="test -f work")))
    go("claim", "r1", "T1")
    side = tmp_path / "side"
    git(repo, "worktree", "add", "-q", "-b", "side", str(side))
    out = go("attach", "r1", "T1@1", "--worker", "w-T1@1", "--worktree", side)[1]
    assert out["worktree"] == str(side.resolve())
    commit(side, "work")
    code, out, err = go("check", "r1", "T1@1")
    assert code == 0, err
    assert out["pass"] is True and out["sha"] == head(side) and out["item_state"] == "done"
    assert out["cwd"] == str(side.resolve()) and out["worker"] == "w-T1@1"
    assert json.loads(open(out["receipt"], encoding="utf-8").read())["worker"] == "w-T1@1"


def test_check_refuses_when_nothing_was_committed_since_the_claim(go, repo):
    go.start(plan(item("T1", dir=str(repo))))
    go("claim", "r1", "T1")
    go("attach", "r1", "T1@1", "--worker", "w-T1@1", "--worktree", repo)
    code, _, err = go("check", "r1", "T1@1", "--cwd", repo)
    assert code == 1 and f"no commit since the claim in {repo.resolve()}" in err
    commit(repo, "work")
    assert go("check", "r1", "T1@1", "--cwd", repo)[0] == 0


def test_an_item_outside_git_is_checked_only_in_its_dir(go, tmp_path):
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    go.start(plan())
    go("claim", "r1", "T1")
    code, _, err = go("attach", "r1", "T1@1", "--worker", "w1", "--worktree", elsewhere)
    assert code == 1 and f"--worktree must be {(tmp_path / 'plain').resolve()} for an item outside git" in err
    go("attach", "r1", "T1@1", "--worker", "w1")
    code, _, err = go("check", "r1", "T1@1", "--cwd", elsewhere)
    assert code == 1 and "is not the work tree attached to T1@1" in err
    assert go("check", "r1", "T1@1")[1]["sha"] is None


def test_check_refuses_a_missing_worktree(go, repo, tmp_path):
    go.start(plan(item("T1", dir=str(repo))))
    go("claim", "r1", "T1")
    side = tmp_path / "side"
    git(repo, "worktree", "add", "-q", "-b", "side", str(side))
    go("attach", "r1", "T1@1", "--worker", "w1", "--worktree", side)
    git(repo, "worktree", "remove", "--force", str(side))
    assert "not a directory" in go("check", "r1", "T1@1")[2]


def test_a_failing_check_fails_the_attempt_and_the_item_is_ready_again(go, repo):
    go.start(plan(item("T1", dir=str(repo), check="echo nope; test -f missing")))
    go("claim", "r1", "T1")
    go("attach", "r1", "T1@1", "--worker", "w-T1@1", "--worktree", repo)
    commit(repo, "work")
    code, out, _ = go("check", "r1", "T1@1", "--cwd", repo)
    assert code == 0 and out["pass"] is False and out["exit"] == 1 and out["item_state"] == "ready"
    assert "nope" in open(out["log"], encoding="utf-8").read()
    row = go("status", "r1")[1]["items"][0]
    assert row["state"] == "ready" and row["reason"] == "check exit 1" and row["attempts"] == 1


def test_a_second_check_of_the_same_attempt_is_refused_while_one_runs(go, plain, tmp_path):
    fcntl = pytest.importorskip("fcntl")
    go.start(plan())
    go("claim", "r1", "T1")
    go("attach", "r1", "T1@1", "--worker", "w-T1@1")
    receipts = tmp_path / "state" / "r1" / "receipts"
    receipts.mkdir()
    with (receipts / "T1@1.running").open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        code, _, err = go("check", "r1", "T1@1", "--cwd", plain)
    assert code == 1 and "a check of T1@1 is already running" in err
    assert not (receipts / "T1@1.json").exists() and not (receipts / "T1@1.log").exists()
    assert go.states() == {"T1": "running"}
    assert go("check", "r1", "T1@1", "--cwd", plain)[0] == 0


def test_a_check_whose_attempt_ends_while_it_runs_leaves_no_receipt(go, plain, script_command, tmp_path):
    inner = shlex.join(script_command("go_on.py", "--dir", tmp_path / "state", "--now", T0.isoformat(),
                                      "fail", "r1", "T1@1", "--reason", "lost"))
    go.start(plan(item("T1", check=inner)))
    go("claim", "r1", "T1")
    go("attach", "r1", "T1@1", "--worker", "w-T1@1")
    code, _, err = go("check", "r1", "T1@1", "--cwd", plain)
    assert code == 1 and "stopped running while its check ran" in err
    receipts = tmp_path / "state" / "r1" / "receipts"
    assert not (receipts / "T1@1.json").exists() and not (receipts / "T1@1.log").exists()
    row = go("status", "r1")[1]["items"][0]
    assert row["state"] == "ready" and row["reason"] == "lost" and row["receipt"] is None


def test_a_judged_item_needs_a_verdict_from_someone_else(go, plain):
    go.start(plan(item("T1", judge="the message reads well")))
    go("claim", "r1", "T1")
    go("attach", "r1", "T1@1", "--worker", "w1")
    out = go("check", "r1", "T1@1", "--cwd", plain)[1]
    assert out["item_state"] == "judging"
    assert go("next", "r1")[1]["judging"] == ["T1@1"]
    code, _, err = go("verdict", "r1", "T1@1", "--pass", "--by", "w1")
    assert code == 1 and "a worker cannot judge its own attempt" in err
    code, _, err = go("verdict", "r1", "T1@1", "--pass", "--by", " W1 ")
    assert code == 1 and "a worker cannot judge its own attempt" in err
    code, out, _ = go("verdict", "r1", "T1@1", "--pass", "--by", "reviewer")
    assert code == 0 and out["item_state"] == "done"
    assert "not judging" in go("verdict", "r1", "T1@1", "--fail", "--by", "reviewer")[2]


def test_a_check_needs_an_attached_worker(go, plain, tmp_path):
    go.start(plan(item("T1", judge="reads well")))
    go("claim", "r1", "T1")
    code, _, err = go("check", "r1", "T1@1", "--cwd", plain)
    assert code == 1 and "attach the worker of T1@1 first" in err
    assert go.states() == {"T1": "running"}
    assert not (tmp_path / "state" / "r1" / "receipts").exists()
    go("attach", "r1", "T1@1", "--worker", "w1")
    assert go("check", "r1", "T1@1", "--cwd", plain)[1]["item_state"] == "judging"


def judging(go, the_plan=None):
    go.start(the_plan or plan(item("T1", judge="reads well")))
    go("claim", "r1", "T1")
    go("attach", "r1", "T1@1", "--worker", "w1")
    assert go("check", "r1", "T1@1")[1]["item_state"] == "judging"


def findings(tmp_path, text="a.py:3 the error is swallowed\n"):
    path = tmp_path / "findings.md"
    path.write_text(text, encoding="utf-8")
    return path


def test_a_failing_verdict_records_the_judge_note_and_the_findings(go, plain, tmp_path):
    judging(go)
    path = findings(tmp_path)
    code, _, err = go("verdict", "r1", "T1@1", "--fail", "--by", "reviewer", "--note", "too vague", "--findings", path)
    assert code == 0, err
    reason = f"judge: too vague; findings: {path.resolve()}"
    row = go("status", "r1")[1]["items"][0]
    assert row["state"] == "ready" and row["reason"] == reason
    last = go("next", "r1")[1]["last_attempts"]["T1"]
    assert last["reason"] == reason and last["findings"] == "a.py:3 the error is swallowed"
    event = json.loads(events_file(tmp_path).read_text(encoding="utf-8").splitlines()[-1])
    assert event["findings"] == "a.py:3 the error is swallowed" and event["findings_file"] == str(path.resolve())


def test_a_failing_verdict_needs_a_findings_file_with_text(go, plain, tmp_path):
    judging(go)
    before = events_file(tmp_path).read_bytes()
    empty = findings(tmp_path, " \n\n")
    cases = [([], "a failing verdict needs --findings FILE"),
             (["--findings", tmp_path / "missing.md"], "cannot read --findings"),
             (["--findings", plain], "cannot read --findings"),
             (["--findings", empty], "is empty")]
    for extra, error in cases:
        code, _, err = go("verdict", "r1", "T1@1", "--fail", "--by", "rev", *extra)
        assert code == 1 and err.startswith("refused: ") and error in err
        if extra:
            assert error in go("verdict", "r1", "T1@1", "--pass", "--by", "rev", *extra)[2]
    assert events_file(tmp_path).read_bytes() == before
    assert go("verdict", "r1", "T1@1", "--pass", "--by", "rev")[0] == 0
    assert go.states() == {"T1": "done"}


def test_a_findings_file_is_kept_up_to_the_cap(go, plain, tmp_path):
    judging(go)
    go("verdict", "r1", "T1@1", "--fail", "--by", "rev", "--findings", findings(tmp_path, "x" * 5000))
    event = json.loads(events_file(tmp_path).read_text(encoding="utf-8").splitlines()[-1])
    assert event["findings"] == "x" * 4000 + " [cut at 4000 characters]"


def test_a_verdict_event_without_findings_or_sha_replays_as_before(go, plain, tmp_path):
    judging(go)
    log = events_file(tmp_path)
    old = {"at": (T0 + timedelta(minutes=1)).isoformat(), "event": "verdict", "attempt": "T1@1", "pass": False,
           "by": "rev", "note": "vague"}
    with log.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(old) + "\n")
    row = go("status", "r1", m=1)[1]["items"][0]
    assert row["state"] == "ready" and row["reason"] == "judge: vague"
    go("claim", "r1", "T1", "--change", "clearer", m=2)
    go("attach", "r1", "T1@2", "--worker", "w2", m=2)
    go("check", "r1", "T1@2", m=2)
    with log.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps({**old, "at": (T0 + timedelta(minutes=3)).isoformat(), "attempt": "T1@2",
                                 "pass": True, "note": None}) + "\n")
    assert go.states(m=3) == {"T1": "done"}


def test_verdict_sha_refuses_a_stale_report_and_accepts_a_prefix(go, repo, tmp_path):
    go.start(plan(item("T1", dir=str(repo), judge="reads well")))
    go("claim", "r1", "T1")
    go("attach", "r1", "T1@1", "--worker", "w1", "--worktree", repo)
    commit(repo, "one")
    old = head(repo)
    commit(repo, "two")
    sha = head(repo)
    go("check", "r1", "T1@1")
    before = events_file(tmp_path).read_bytes()
    code, _, err = go("verdict", "r1", "T1@1", "--pass", "--by", "rev", "--sha", old)
    assert code == 1 and f"refused: stale report (read {old}, attempt is at {sha[:12]})" in err
    assert "is not a commit id" in go("verdict", "r1", "T1@1", "--pass", "--by", "rev", "--sha", "HEAD")[2]
    assert "is not one commit" in go("verdict", "r1", "T1@1", "--pass", "--by", "rev", "--sha", "0" * 40)[2]
    assert events_file(tmp_path).read_bytes() == before
    code, out, err = go("verdict", "r1", "T1@1", "--pass", "--by", "rev", "--sha", sha[:10].upper())
    assert code == 0 and out["item_state"] == "done", err
    assert json.loads(events_file(tmp_path).read_text().splitlines()[-1])["sha"] == sha


def test_verdict_sha_needs_an_item_in_git(go, plain, tmp_path):
    judging(go)
    code, _, err = go("verdict", "r1", "T1@1", "--pass", "--by", "rev", "--sha", "abcdef1")
    assert code == 1 and "--sha needs an item in git" in err


def test_a_judged_item_goes_back_with_findings_and_merges_the_reviewed_sha(go, repo, tmp_path):
    base = head(repo)
    go.start(plan(item("T1", dir=str(repo), check="test -f fix", judge="a reviewer reads the diff and tests")))
    go("claim", "r1", "T1")
    work = tmp_path / "work"
    git(repo, "worktree", "add", "-q", "-b", "go-on/r1/T1-1", str(work))
    go("attach", "r1", "T1@1", "--worker", "w1", "--worktree", work)
    commit(work, "fix")
    first = head(work)
    assert go("check", "r1", "T1@1")[1]["item_state"] == "judging"
    out = go("next", "r1")[1]
    assert out["judging"] == ["T1@1"] and out["merge"] == []
    assert "T1 is judging, not done" in go("merged", "r1", "T1")[2]

    path = findings(tmp_path, "fix:1 no test covers the fix\n")
    code, _, err = go("verdict", "r1", "T1@1", "--fail", "--by", "rev", "--sha", first, "--findings", path)
    assert code == 0, err
    latest = go("next", "r1")[1]["last_attempts"]["T1"]
    assert latest["sha"] == first and "no test covers the fix" in latest["findings"]

    code, claim, err = go("claim", "r1", "T1", "--change", "cover the fix (review findings)", "--from", first,
                          "--base", latest["base"])
    assert code == 0 and claim["start"] == first and claim["base"] == base, err
    assert go("attach", "r1", "T1@2", "--worker", "w1", "--worktree", work)[0] == 0
    commit(work, "test_fix")
    second = head(work)
    receipt = go("check", "r1", "T1@2")[1]
    assert receipt["item_state"] == "judging" and receipt["sha"] == second
    assert "stale report" in go("verdict", "r1", "T1@2", "--pass", "--by", "rev", "--sha", first)[2]
    assert go("verdict", "r1", "T1@2", "--pass", "--by", "rev", "--sha", second)[1]["item_state"] == "done"

    merge = go("next", "r1")[1]["merge"]
    assert [entry["sha"] for entry in merge] == [second] == [receipt["sha"]]
    git(repo, "branch", "go-on/r1/run", base)
    git(repo, "switch", "-q", "go-on/r1/run")
    git(repo, "merge", "-q", "--no-ff", "-m", "merge T1", merge[0]["sha"])
    assert go("merged", "r1", "T1")[0] == 0 and go.states() == {"T1": "done"}


def test_there_is_no_done_verb(go):
    go.start(plan())
    code, _, err = go("done", "r1", "T1")
    assert code == 2 and "invalid choice" in err


def test_a_crash_between_claim_and_attach_leaves_the_attempt_running(go):
    go.start(plan())
    go("claim", "r1", "T1", m=0)
    status = go("status", "r1", m=5)[1]
    assert status["running"] == [{"attempt": "T1@1", "item": "T1", "worker": None, "minutes": 5, "quiet": 5,
                                  "overdue": False}]
    assert status["items"][0]["state"] == "running" and status["items"][0]["worker"] is None
    assert "T1 is running" in go("claim", "r1", "T1", m=5)[2]


def test_overdue_after_attempt_minutes(go):
    go.start(plan(limits={"attempt_minutes": 10}))
    go("claim", "r1", "T1")
    assert go("next", "r1", m=11)[1]["running"][0]["overdue"] is True


def test_seen_resets_the_quiet_time(go):
    go.start(plan(limits={"attempt_minutes": 60}))
    go("claim", "r1", "T1", m=0)
    assert go("seen", "r1", "T1@1", m=50)[0] == 0
    row = go("next", "r1", m=100)[1]["running"][0]
    assert row["minutes"] == 100 and row["quiet"] == 50 and row["overdue"] is False
    row = go("next", "r1", m=111)[1]["running"][0]
    assert row["quiet"] == 61 and row["overdue"] is True


def test_seen_needs_a_running_attempt(go):
    go.start(plan())
    assert "no attempt 'T1@1'" in go("seen", "r1", "T1@1")[2]
    go("claim", "r1", "T1")
    go("fail", "r1", "T1@1", "--reason", "x")
    assert "T1@1 is failed, not running" in go("seen", "r1", "T1@1")[2]


def test_an_open_ask_keeps_an_attempt_from_being_overdue(go):
    go.start(plan(limits={"attempt_minutes": 10}))
    go("claim", "r1", "T1", m=0)
    go("ask", "r1", "--item", "T1", "--text", "Which format?", m=5)
    row = go("next", "r1", m=30)[1]["running"][0]
    assert row["overdue"] is False and row["quiet"] == 5
    go("answer", "r1", "Q1", "--text", "JSON", m=40)
    row = go("next", "r1", m=45)[1]["running"][0]
    assert row["overdue"] is False and row["quiet"] == 5
    assert go("next", "r1", m=51)[1]["running"][0]["overdue"] is True


def test_late_events_on_an_old_attempt_are_refused(go, plain):
    go.start(plan())
    go("claim", "r1", "T1")
    go("fail", "r1", "T1@1", "--reason", "worker lost")
    go("claim", "r1", "T1", "--change", "fresh worker")
    assert "T1@1 is failed, not running" in go("check", "r1", "T1@1", "--cwd", plain)[2]
    assert "T1@1 is failed" in go("fail", "r1", "T1@1", "--reason", "late")[2]
    assert "T1@1 is failed" in go("release", "r1", "T1@1", "--reason", "late")[2]
    assert "T1@1 is failed" in go("attach", "r1", "T1@1", "--worker", "w9")[2]
    assert "no attempt 'T1@7'" in go("fail", "r1", "T1@7", "--reason", "x")[2]


def test_the_breaker_opens_after_consecutive_failures_and_resume_closes_it(go, plain):
    go.start(plan(item("T1"), item("T2"), item("T3", check="false"), limits={"parallel": 3}))
    go("claim", "r1", "T1")
    go("fail", "r1", "T1@1", "--reason", "a")
    go("claim", "r1", "T2")
    go("fail", "r1", "T2@1", "--reason", "b")
    assert go("next", "r1")[1]["used"]["breaker"] == 2
    go("claim", "r1", "T3")
    go("attach", "r1", "T3@1", "--worker", "w-T3@1")
    go("check", "r1", "T3@1", "--cwd", plain)
    out = go("next", "r1")[1]
    assert out["stop"] == "breaker" and out["used"]["breaker"] == 3
    code, _, err = go("claim", "r1", "T1", "--change", "again")
    assert code == 1 and "breaker" in err
    assert "--ack" in go("resume", "r1")[2]
    out = go("resume", "r1", "--ack")[1]
    assert out["stop"] is None and out["used"]["breaker"] == 0
    assert go("claim", "r1", "T1", "--change", "again")[0] == 0


def test_a_pass_resets_the_breaker(go, plain):
    go.start(plan(item("T1"), item("T2"), limits={"breaker": 2}))
    go("claim", "r1", "T1")
    go("fail", "r1", "T1@1", "--reason", "a")
    go("claim", "r1", "T2")
    go("attach", "r1", "T2@1", "--worker", "w-T2@1")
    go("check", "r1", "T2@1", "--cwd", plain)
    assert go("next", "r1")[1]["used"]["breaker"] == 0


def test_a_released_attempt_does_not_count_toward_attempts(go):
    go.start(plan(limits={"attempts": 1}))
    go("claim", "r1", "T1")
    code, out, _ = go("release", "r1", "T1@1", "--reason", "worker lost before attach")
    assert code == 0 and out["state"] == "released" and out["item_state"] == "ready"
    code, out, err = go("claim", "r1", "T1")
    assert code == 0, err
    assert out["attempt"] == "T1@2"
    go("fail", "r1", "T1@2", "--reason", "broke")
    row = go("status", "r1")[1]["items"][0]
    assert row["state"] == "failed" and row["attempts"] == 2


def test_a_release_neither_adds_to_nor_resets_the_breaker(go):
    go.start(plan(item("T1"), item("T2"), item("T3"), limits={"breaker": 2}))
    go("claim", "r1", "T1")
    go("fail", "r1", "T1@1", "--reason", "a")
    go("claim", "r1", "T2")
    go("release", "r1", "T2@1", "--reason", "user stopped the run")
    assert go("next", "r1")[1]["used"]["breaker"] == 1
    go("claim", "r1", "T3")
    go("fail", "r1", "T3@1", "--reason", "b")
    out = go("next", "r1")[1]
    assert out["used"]["breaker"] == 2 and out["stop"] == "breaker"


def test_a_retry_after_a_release_needs_change_only_after_a_failure(go):
    go.start(plan(limits={"attempts": 3}))
    go("claim", "r1", "T1")
    go("fail", "r1", "T1@1", "--reason", "broke")
    go("claim", "r1", "T1", "--change", "smaller")
    go("release", "r1", "T1@2", "--reason", "manager closed the worker")
    assert "must say what differs" in go("claim", "r1", "T1")[2]
    assert go("claim", "r1", "T1", "--change", "smaller again")[1]["attempt"] == "T1@3"


def test_a_judging_attempt_can_be_released(go, plain):
    go.start(plan(item("T1", judge="reads well")))
    go("claim", "r1", "T1")
    go("attach", "r1", "T1@1", "--worker", "w-T1@1")
    go("check", "r1", "T1@1", "--cwd", plain)
    code, out, _ = go("release", "r1", "T1@1", "--reason", "manager closed the worker")
    assert code == 0 and out["state"] == "released" and out["item_state"] == "ready"


def test_busy_time_counts_a_released_attempt_until_its_release(go):
    go.start(plan())
    go("claim", "r1", "T1", m=0)
    go("release", "r1", "T1@1", "--reason", "lost", m=15)
    assert go("next", "r1", m=100)[1]["used"]["busy_minutes"] == 15


def test_the_budget_counts_busy_time_only_and_resume_adds_minutes(go):
    go.start(plan(item("T1"), item("T2"), limits={"max_minutes": 30}))
    go("claim", "r1", "T1", m=0)
    go("fail", "r1", "T1@1", "--reason", "slow", m=20)
    out = go("next", "r1", m=100)[1]
    assert out["stop"] is None and out["used"]["busy_minutes"] == 20
    go("claim", "r1", "T1", "--change", "smaller", m=100)
    out = go("next", "r1", m=111)[1]
    assert out["stop"] == "budget" and out["used"]["busy_minutes"] == 31
    code, _, err = go("claim", "r1", "T2", m=111)
    assert code == 1 and "budget" in err
    out = go("resume", "r1", "--ack", "--minutes", "60", m=111)[1]
    assert out["stop"] is None and out["used"]["budget_minutes"] == 90
    assert go("claim", "r1", "T2", m=111)[0] == 0


@pytest.mark.parametrize("final_check", [None, "true"])
def test_a_run_done_over_its_budget_reports_final_and_finished_not_budget(go, plain, final_check):
    go.start(plan(limits={"max_minutes": 30}, **({"final_check": final_check} if final_check else {})))
    go("claim", "r1", "T1", m=0)
    go("attach", "r1", "T1@1", "--worker", "w-T1@1", m=0)
    assert go("next", "r1", m=31)[1]["stop"] == "budget"  # still running: the limit holds
    assert go("check", "r1", "T1@1", "--cwd", plain, m=31)[1]["pass"]
    if final_check:
        assert go("next", "r1", m=32)[1]["stop"] == "final"
        assert go("check", "r1", "--final", "--cwd", plain, m=32)[1]["stop"] == "finished"
    out = go("next", "r1", m=33)[1]
    assert out["stop"] == "finished" and out["used"]["busy_minutes"] == 31
    assert out["reached_user"]["budget_stops"] == 0


def test_a_run_whose_last_failure_trips_the_breaker_is_finished(go):
    go.start(plan(limits={"attempts": 1, "breaker": 1}))
    go("claim", "r1", "T1")
    go("fail", "r1", "T1@1", "--reason", "red")
    out = go("next", "r1")[1]
    assert out["stop"] == "finished" and out["reached_user"]["breaker_stops"] == 0


def test_a_done_run_over_its_budget_waits_for_an_open_question_not_for_minutes(go, plain):
    go.start(plan(limits={"max_minutes": 30}))
    go("claim", "r1", "T1", m=0)
    go("attach", "r1", "T1@1", "--worker", "w-T1@1", m=0)
    go("check", "r1", "T1@1", "--cwd", plain, m=31)
    go("ask", "r1", "--text", "Merge where?", m=32)
    assert go("next", "r1", m=33)[1]["stop"] is None  # it waits on the answer, not on more minutes
    go("answer", "r1", "Q1", "--text", "main", m=34)
    assert go("next", "r1", m=35)[1]["stop"] == "finished"


def test_overlapping_attempts_count_once(go):
    go.start(plan(item("T1"), item("T2")))
    go("claim", "r1", "T1", m=0)
    go("claim", "r1", "T2", m=10)
    go("fail", "r1", "T1@1", "--reason", "x", m=30)
    assert go("next", "r1", m=40)[1]["used"]["busy_minutes"] == 40


def test_waiting_on_the_user_is_not_busy_time(go):
    go.start(plan())
    go("claim", "r1", "T1", m=0)
    go("ask", "r1", "--item", "T1", "--text", "Which format?", m=10)
    go("answer", "r1", "Q1", "--text", "JSON", m=600)
    out = go("next", "r1", m=620)[1]
    assert out["used"]["busy_minutes"] == 30 and out["stop"] != "budget"


def test_an_open_ask_holds_its_item_and_pauses_only_when_nothing_else_moves(go, plain):
    go.start(plan(item("T1"), item("T2")))
    assert go("ask", "r1", "--item", "T9", "--text", "?")[0] == 1
    assert go("ask", "r1", "--item", "T1", "--text", "Which format?")[1] == {"q": "Q1"}
    out = go("status", "r1")[1]
    assert {r["id"]: r["state"] for r in out["items"]} == {"T1": "needs-user", "T2": "ready"}
    assert out["ready"] == ["T2"] and out["pause"] is None and out["asks"][0]["text"] == "Which format?"
    assert "needs-user" in go("claim", "r1", "T1")[2]
    go("claim", "r1", "T2")
    go("attach", "r1", "T2@1", "--worker", "w-T2@1")
    assert go("next", "r1")[1]["pause"] is None
    go("check", "r1", "T2@1", "--cwd", plain)
    out = go("next", "r1")[1]
    assert out["pause"] == "waiting_user" and out["stop"] is None
    assert go("answer", "r1", "Q1", "--text", "JSON")[0] == 0
    assert "already answered" in go("answer", "r1", "Q1", "--text", "again")[2]
    assert "no question" in go("answer", "r1", "Q7", "--text", "x")[2]
    out = go("next", "r1")[1]
    assert out["ready"] == ["T1"] and out["pause"] is None and out["asks"] == []


def test_a_failed_item_holds_its_dependents_and_the_run_finishes(go, plain):
    go.start(plan(item("T1"), item("T2", after=["T1"]), item("T3", after=["T2"]), item("T4"),
                  limits={"attempts": 1}))
    go("claim", "r1", "T1")
    go("fail", "r1", "T1@1", "--reason", "cannot be done")
    out = go("status", "r1")[1]
    rows = {r["id"]: r for r in out["items"]}
    assert rows["T1"]["state"] == "failed" and rows["T1"]["reason"] == "cannot be done"
    assert rows["T2"]["state"] == "held" and "T1" in rows["T2"]["reason"]
    assert rows["T3"]["state"] == "held"
    assert out["stop"] is None and out["ready"] == ["T4"]
    go("claim", "r1", "T4")
    go("attach", "r1", "T4@1", "--worker", "w-T4@1")
    go("check", "r1", "T4@1", "--cwd", plain)
    out = go("next", "r1")[1]
    assert out["stop"] == "finished" and out["ready"] == []
    assert out["final"] == "none"
    assert out["counts"]["held"] == 2 and out["counts"]["failed"] == 1 and out["counts"]["done"] == 1
    assert "finished" in go("claim", "r1", "T2")[2]


def test_skip_holds_dependents_and_refuses_a_running_item(go):
    go.start(plan(item("T1"), item("T2", after=["T1"]), item("T3")))
    go("claim", "r1", "T3")
    assert "fail or finish the attempt first" in go("skip", "r1", "T3")[2]
    assert go("skip", "r1", "T1", "--reason", "out of scope")[0] == 0
    assert go.states() == {"T1": "skipped", "T2": "held", "T3": "running"}


def unmerged_item(go, tmp_path, *more, **top):
    """T1 done in its own work tree, its sha not in the run branch; returns the repository and that work tree."""
    repo = dispatch_world(go, tmp_path, item("T1"), *more, **top)
    side = Path(go("dispatch", "r1", "T1")[1]["worktree"])
    go("attach", "r1", "T1@1", "--worker", "w1", "--worktree", side)
    commit(side, "work")
    assert go("check", "r1", "T1@1")[1]["item_state"] == "done"
    return repo, side


def test_a_done_item_that_was_not_merged_can_be_skipped_and_the_run_goes_on(go, tmp_path):
    unmerged_item(go, tmp_path, item("T2"), item("T3", after=["T2"]), item("T4", after=["T1"]), final_check="true")
    assert go("skip", "r1", "T1", "--reason", "conflicts with main")[1] == {"item": "T1", "state": "skipped"}
    assert go.states() == {"T1": "skipped", "T2": "ready", "T3": "waiting", "T4": "held"}
    assert go("next", "r1")[1]["merge"] == []
    assert "already skipped" in go("skip", "r1", "T1")[2]
    assert "T1 is skipped, not done" in go("merged", "r1", "T1")[2]
    go("skip", "r1", "T2")
    code, _, err = go("note", "r1", "--text", "dependency level 0 merged nothing at abc123")
    assert code == 0, err  # the dropped item no longer keeps its dependency level open


def test_a_run_whose_last_unmerged_item_is_skipped_reaches_the_final_check(go, tmp_path):
    repo, _ = unmerged_item(go, tmp_path, final_check="true")
    assert go("next", "r1")[1]["stop"] is None
    go("skip", "r1", "T1")
    assert go("next", "r1")[1]["stop"] == "final"
    git(repo, "switch", "-q", "go-on/r1/run")
    assert go("check", "r1", "--final", "--cwd", repo)[1]["stop"] == "finished"


def test_skip_refuses_a_done_item_whose_work_is_in_the_run_branch_or_that_has_none_to_merge(go, tmp_path, plain):
    repo, side = unmerged_item(go, tmp_path, item("P1", dir=str(plain)))
    git(repo, "branch", "-f", "go-on/r1/run", head(side))  # merged, and not recorded yet
    code, _, err = go("skip", "r1", "T1")
    assert code == 1 and f"T1 is done and {head(side)[:12]} is in go-on/r1/run: record it with merged" in err
    assert go("merged", "r1", "T1")[0] == 0
    assert "item T1 is already done" in go("skip", "r1", "T1")[2]
    go("claim", "r1", "P1")
    go("attach", "r1", "P1@1", "--worker", "w2")
    go("check", "r1", "P1@1")
    assert "item P1 is already done" in go("skip", "r1", "P1")[2]


def test_skip_refuses_a_done_item_whose_repository_is_gone(go, tmp_path):
    repo, side = unmerged_item(go, tmp_path)
    repo.rename(tmp_path / "moved")
    code, _, err = go("skip", "r1", "T1")
    assert code == 1 and "git cannot read the repository" in err and go.states() == {"T1": "done"}
    shutil.rmtree(side)
    code, _, err = go("skip", "r1", "T1")
    assert code == 1 and "cannot check whether" in err and go.states() == {"T1": "done"}


def test_skip_refuses_a_done_item_when_the_run_branch_object_or_ref_is_unreadable(go, tmp_path):
    repo, side = unmerged_item(go, tmp_path)
    sha = head(side)
    git(repo, "branch", "-f", "go-on/r1/run", sha)
    obj = repo / ".git" / "objects" / sha[:2] / sha[2:]
    saved_obj = obj.read_bytes()
    obj.chmod(0o644)
    obj.unlink()
    code, _, err = go("skip", "r1", "T1")
    assert code == 1 and f"T1 is done and {sha[:12]} is in go-on/r1/run" in err and go.states() == {"T1": "done"}
    obj.write_bytes(saved_obj)

    git(repo, "switch", "-q", "go-on/r1/run")
    commit(repo, "more")
    tip = head(repo)
    git(repo, "checkout", "-q", "-")
    tip_obj = repo / ".git" / "objects" / tip[:2] / tip[2:]
    saved_tip = tip_obj.read_bytes()
    tip_obj.chmod(0o644)
    tip_obj.unlink()
    code, _, err = go("skip", "r1", "T1")
    assert code == 1 and "cannot check whether" in err and go.states() == {"T1": "done"}
    tip_obj.write_bytes(saved_tip)

    ref_file = repo / ".git" / "refs" / "heads" / "go-on" / "r1" / "run"
    ref_file.write_text("not-a-sha\n", encoding="utf-8")
    code, _, err = go("skip", "r1", "T1")
    assert code == 1 and "cannot check whether" in err and go.states() == {"T1": "done"}

    ref_file.unlink()
    git(repo, "symbolic-ref", "refs/heads/go-on/r1/run", "refs/heads/unborn")
    code, _, err = go("skip", "r1", "T1")
    assert code == 1 and "cannot check whether" in err and go.states() == {"T1": "done"}


def test_skip_checks_the_repository_when_only_the_item_subfolder_is_missing(go, tmp_path):
    repo = make_repo(tmp_path / "mono")
    (repo / "pkg").mkdir()
    commit(repo, "pkg/keep")
    git(repo, "branch", "go-on/r1/run")
    go.start(plan(item("T1", dir=str(repo / "pkg"), check="test -f work")))
    side = Path(go("dispatch", "r1", "T1")[1]["worktree"])
    go("attach", "r1", "T1@1", "--worker", "w1", "--worktree", side)
    commit(side, "pkg/work")
    sha = head(side)
    assert go("check", "r1", "T1@1")[1]["item_state"] == "done"
    git(repo, "branch", "-f", "go-on/r1/run", sha)
    shutil.rmtree(repo / "pkg")
    code, _, err = go("skip", "r1", "T1")
    assert code == 1 and f"T1 is done and {sha[:12]} is in go-on/r1/run" in err and go.states() == {"T1": "done"}
    git(repo, "worktree", "remove", "--force", str(side))
    code, _, err = go("skip", "r1", "T1")
    assert code == 1 and f"T1 is done and {sha[:12]} is in go-on/r1/run" in err and go.states() == {"T1": "done"}
    git(repo, "branch", "-f", "go-on/r1/run", head(repo))
    assert go("skip", "r1", "T1")[0] == 0 and go.states() == {"T1": "skipped"}


def test_skip_refuses_when_a_missing_repo_falls_back_to_an_unrelated_parent_repo(go, tmp_path):
    outer = make_repo(tmp_path / "outer")
    inner = make_repo(outer / "inner")
    commit(inner, "inner-only")  # else both first commits can have one sha, and the parent looks related
    git(inner, "branch", "go-on/r1/run")
    go.start(plan(item("T1", dir=str(inner))))
    side = Path(go("dispatch", "r1", "T1")[1]["worktree"])
    go("attach", "r1", "T1@1", "--worker", "w1", "--worktree", side)
    commit(side, "work")
    assert go("check", "r1", "T1@1")[1]["item_state"] == "done"
    shutil.rmtree(inner)
    shutil.rmtree(side)
    code, _, err = go("skip", "r1", "T1")
    assert code == 1 and "does not hold the item's commits" in err and go.states() == {"T1": "done"}


def test_skip_refuses_a_done_item_when_git_fails_to_check_the_run_branch(go, go_on_mod, tmp_path, monkeypatch, capsys):
    repo, side = unmerged_item(go, tmp_path)
    sha = head(side)
    git(repo, "branch", "-f", "go-on/r1/run", sha)  # sha == tip
    real_git = go_on_mod.git
    skip_cmd = ["--dir", str(tmp_path / "state"), "--now", T0.isoformat(), "skip", "r1", "T1"]

    def fail_merge_base(cwd, *args, **options):
        if args and args[0] == "merge-base":
            return subprocess.CompletedProcess(["git", *args], 128, "", "fatal: bad object")
        return real_git(cwd, *args, **options)

    monkeypatch.setattr(go_on_mod, "git", fail_merge_base)
    assert go_on_mod.main(skip_cmd) == 1
    assert f"T1 is done and {sha[:12]} is in go-on/r1/run" in capsys.readouterr().err
    assert go.states() == {"T1": "done"}

    git(repo, "switch", "-q", "go-on/r1/run")
    commit(repo, "more")  # sha is an ancestor of tip, and sha != tip
    for result in (subprocess.CompletedProcess(["git"], 128, "", "fatal: bad object"), None):
        monkeypatch.setattr(go_on_mod, "git",
                            lambda cwd, *args, r=result, **kw: r if args and args[0] == "merge-base"
                            else real_git(cwd, *args, **kw))
        assert go_on_mod.main(skip_cmd) == 1
        assert "cannot check whether" in capsys.readouterr().err
        assert go.states() == {"T1": "done"}

    for result in (subprocess.CompletedProcess(["git"], 128, "", "fatal: corrupt"), None):
        monkeypatch.setattr(go_on_mod, "git",
                            lambda cwd, *args, r=result, **kw: r if args[:2] == ("rev-parse", "--verify")
                            else real_git(cwd, *args, **kw))
        assert go_on_mod.main(skip_cmd) == 1
        assert "cannot check whether" in capsys.readouterr().err
        assert go.states() == {"T1": "done"}

    dubious = subprocess.CompletedProcess(["git"], 128, "", "fatal: detected dubious ownership")
    monkeypatch.setattr(go_on_mod, "git",
                        lambda cwd, *args, **kw: dubious if args[:2] == ("rev-parse", "--is-inside-work-tree")
                        else real_git(cwd, *args, **kw))
    assert go_on_mod.main(skip_cmd) == 1
    assert "git cannot read the repository" in capsys.readouterr().err
    assert go.states() == {"T1": "done"}

    monkeypatch.setattr(go_on_mod, "git", real_git)
    git(repo, "checkout", "-q", "-")
    git(repo, "branch", "-D", "go-on/r1/run")
    assert go("skip", "r1", "T1")[0] == 0 and go.states() == {"T1": "skipped"}


def test_the_final_check_runs_once_everything_is_done(go, repo):
    go.start(plan(item("T1", dir=str(repo), check="test -f ok"), final_check="test -f ok"))
    assert "every item done or skipped" in go("check", "r1", "--final", "--cwd", repo)[2]
    go("claim", "r1", "T1")
    go("attach", "r1", "T1@1", "--worker", "w-T1@1", "--worktree", repo)
    git(repo, "switch", "-q", "-c", "go-on/r1/run")
    commit(repo, "work")
    go("check", "r1", "T1@1", "--cwd", repo)
    out = go("next", "r1")[1]
    assert out["stop"] is None and out["merge"] == [{"item": "T1", "sha": head(repo), "dir": str(repo)}]
    assert "every done item merged into the run branch; not yet: T1" in go("check", "r1", "--final", "--cwd", repo)[2]
    assert go("merged", "r1", "T1")[0] == 0
    out = go("next", "r1")[1]
    assert out["stop"] == "final" and out["final"] == "pending" and out["merge"] == []
    assert "needs --cwd" in go("check", "r1", "--final")[2]
    code, out, _ = go("check", "r1", "--final", "--cwd", repo)
    assert code == 0 and out["pass"] is True and out["sha"] == head(repo) and out["final"] == "passed"
    assert out["receipt"].endswith("final.json")
    out = go("next", "r1")[1]
    assert out["stop"] == "finished" and out["final"] == "passed"


def test_a_failing_final_check_finishes_the_run_and_can_run_again(go, repo):
    go.start(plan(item("T1", dir=str(repo), check="test -f ok"), final_check="test -f missing"))
    go("claim", "r1", "T1")
    go("attach", "r1", "T1@1", "--worker", "w-T1@1", "--worktree", repo)
    git(repo, "switch", "-q", "-c", "go-on/r1/run")
    commit(repo, "work")
    go("check", "r1", "T1@1", "--cwd", repo)
    go("merged", "r1", "T1")
    code, out, _ = go("check", "r1", "--final", "--cwd", repo)
    assert code == 0 and out["pass"] is False and out["final"] == "failed" and out["stop"] == "finished"
    out = go("next", "r1")[1]
    assert out["stop"] == "finished" and out["final"] == "failed"
    commit(repo, "missing")
    code, out, _ = go("check", "r1", "--final", "--cwd", repo)
    assert code == 0 and out["pass"] is True and out["final"] == "passed" and out["stop"] == "finished"


def test_a_second_final_check_is_refused_while_one_runs(go, plain, tmp_path):
    fcntl = pytest.importorskip("fcntl")
    go.start(plan(final_check="true"))
    go("claim", "r1", "T1")
    go("attach", "r1", "T1@1", "--worker", "w-T1@1")
    go("check", "r1", "T1@1", "--cwd", plain)
    receipts = tmp_path / "state" / "r1" / "receipts"
    with (receipts / "final.running").open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        code, _, err = go("check", "r1", "--final", "--cwd", plain)
    assert code == 1 and "a check of final is already running" in err
    assert not (receipts / "final.json").exists()


def test_a_failed_item_blocks_the_final_check(go, plain):
    go.start(plan(item("T1"), item("T2"), limits={"attempts": 1}, final_check="true"))
    go("claim", "r1", "T1")
    go("fail", "r1", "T1@1", "--reason", "x")
    go("claim", "r1", "T2")
    go("attach", "r1", "T2@1", "--worker", "w-T2@1")
    go("check", "r1", "T2@1", "--cwd", plain)
    out = go("next", "r1")[1]
    assert out["stop"] == "finished" and out["final"] == "blocked"
    assert "not yet: T1" in go("check", "r1", "--final", "--cwd", plain)[2]


def test_final_check_is_refused_without_one(go, plain):
    go.start(plan())
    assert "no final_check" in go("check", "r1", "--final", "--cwd", plain)[2]
    assert go("next", "r1")[1]["final"] == "none"


def test_stop_blocks_claims_until_resume(go):
    go.start(plan())
    assert go("stop", "r1", "--reason", "user asked")[1]["stop"] == "stopped"
    assert "already stopped" in go("stop", "r1")[2]
    assert "stopped" in go("claim", "r1", "T1")[2]
    go("resume", "r1", "--ack")
    assert go("claim", "r1", "T1")[0] == 0


def test_writing_verbs_refuse_time_running_backwards(go, plain):
    go.start(plan())
    go("claim", "r1", "T1", m=10)
    code, _, err = go("attach", "r1", "T1@1", "--worker", "w1", m=5)
    assert code == 1 and "time cannot run backwards" in err
    code, _, err = go("check", "r1", "T1@1", "--cwd", plain, m=5)
    assert code == 1 and "time cannot run backwards" in err
    assert go("next", "r1", m=5)[0] == 0 and go("status", "r1", m=5)[0] == 0 and go("list", m=5)[0] == 0
    assert go("attach", "r1", "T1@1", "--worker", "w1", m=10)[0] == 0


def test_a_torn_last_line_is_ignored_and_cut_off_before_the_next_append(go, tmp_path):
    go.start(plan())
    go("claim", "r1", "T1")
    events = events_file(tmp_path)
    with events.open("ab") as handle:
        handle.write(b'{"at": "2026-11-30T10:0')
    assert go.states() == {"T1": "running"}
    assert go("attach", "r1", "T1@1", "--worker", "w1")[0] == 0
    text = events.read_text(encoding="utf-8")
    assert text.endswith("\n")
    assert [json.loads(line)["event"] for line in text.splitlines()] == ["start", "claim", "attach"]


def test_a_bad_line_elsewhere_in_the_events_is_refused(go, tmp_path):
    go.start(plan())
    go("claim", "r1", "T1")
    events = events_file(tmp_path)
    lines = events.read_text(encoding="utf-8").splitlines(keepends=True)
    events.write_text(lines[0] + "not json\n" + "".join(lines[1:]), encoding="utf-8")
    code, _, err = go("next", "r1")
    assert code == 1 and "line 2 is not JSON" in err
    events.write_text("".join(lines) + "not json\n", encoding="utf-8")
    code, _, err = go("next", "r1")
    assert code == 1 and "line 3 is not JSON" in err


def test_a_broken_plan_is_refused_and_list_reports_it(go, tmp_path):
    go.start(plan(), name="one")
    go.start(plan(), name="two")
    (tmp_path / "state" / "one" / "plan.json").write_text("{", encoding="utf-8")
    code, _, err = go("next", "one")
    assert code == 1 and "plan.json is not valid JSON" in err and "Traceback" not in err
    code, out, _ = go("list")
    assert code == 0 and out[0]["run"] == "one" and "not valid JSON" in out[0]["error"]
    assert out[1] == {"run": "two", "goal": "ship the thing", "stop": None, "reached_user": {"total": 0}}


def test_list_and_unknown_runs(go):
    go.start(plan(), name="one")
    go.start(plan(), name="two")
    assert go("list")[1] == [{"run": "one", "goal": "ship the thing", "stop": None, "reached_user": {"total": 0}},
                             {"run": "two", "goal": "ship the thing", "stop": None, "reached_user": {"total": 0}}]
    assert "no run 'absent'" in go("next", "absent")[2]
    assert "no run 'absent'" in go("status", "absent")[2]


def test_check_refuses_a_head_that_does_not_build_on_the_base(go, repo, tmp_path):
    old = head(repo)
    commit(repo, "newer")
    go.start(plan(item("T1", dir=str(repo))))
    go("claim", "r1", "T1")
    side = tmp_path / "side"
    git(repo, "worktree", "add", "-q", "-b", "side", str(side), old)
    go("attach", "r1", "T1@1", "--worker", "w1", "--worktree", side)
    code, _, err = go("check", "r1", "T1@1")
    assert code == 1 and f"HEAD {old[:12]} in {side.resolve()} does not build on the attempt's base" in err


def test_a_retry_from_the_last_sha_needs_a_new_commit(go, repo, tmp_path):
    go.start(plan(item("T1", dir=str(repo), check="test -f fixed")))
    go("claim", "r1", "T1")
    one = tmp_path / "one"
    git(repo, "worktree", "add", "-q", "-b", "go-on/T1-1", str(one))
    go("attach", "r1", "T1@1", "--worker", "w1", "--worktree", one)
    commit(one, "half")
    assert go("check", "r1", "T1@1")[1]["pass"] is False
    kept = head(one)
    assert "is not a commit" in go("claim", "r1", "T1", "--change", "x", "--from", "nope")[2]
    out = go("claim", "r1", "T1", "--change", "finish it", "--from", kept[:10])[1]
    assert out["base"] == kept
    log = events_file(tmp_path)
    events = log.read_text(encoding="utf-8").splitlines()
    claim = json.loads(events[-1])
    claim.pop("start", None)  # replay a claim made before checkout start and review base were separate
    log.write_text("\n".join([*events[:-1], json.dumps(claim)]) + "\n", encoding="utf-8")
    two = tmp_path / "two"
    git(repo, "worktree", "add", "-q", "-b", "go-on/T1-2", str(two), kept)
    go("attach", "r1", "T1@2", "--worker", "w2", "--worktree", two)
    assert "no commit since the claim" in go("check", "r1", "T1@2")[2]
    commit(two, "fixed")
    assert go("check", "r1", "T1@2")[1]["item_state"] == "done"


def test_a_retry_mutates_carried_code_and_still_needs_a_new_commit(go, repo, tmp_path):
    base = head(repo)
    go.start(plan(item("T1", dir=str(repo), check=py("import test_lib; test_lib.check()"),
                       judge="the test exercises the implementation")))
    go("claim", "r1", "T1")
    go("attach", "r1", "T1@1", "--worker", "w1", "--worktree", repo)
    commit_all(repo, {"lib.py": "value = 100\n"})
    kept = head(repo)
    assert go("check", "r1", "T1@1")[1]["pass"] is False
    assert go("next", "r1")[1]["last_attempts"]["T1"]["base"] == base

    code, claim, err = go("claim", "r1", "T1", "--change", "add the test", "--from", kept, "--base", base[:12])
    assert code == 0, err
    assert claim["start"] == kept and claim["base"] == base
    event = json.loads(events_file(tmp_path).read_text().splitlines()[-1])
    assert event["base"] == base and event["start"] == kept
    go("attach", "r1", "T1@2", "--worker", "w2", "--worktree", repo)
    assert "no commit since the claim" in go("check", "r1", "T1@2")[2]
    commit_all(repo, {"test_lib.py": "def check():\n    import lib\n    assert lib.value == 100\n"})
    assert go("check", "r1", "T1@2")[1]["item_state"] == "judging"
    latest = go("next", "r1")[1]["last_attempts"]["T1"]
    status = go("status", "r1")[1]["items"][0]
    assert latest["base"] == status["base"] == base
    assert latest["sha"] == status["sha"] == head(repo)
    assert latest["receipt"] == status["receipt"] and latest["attempt"] == "T1@2"
    code, out, err = go("mutate", "r1", "T1@2")
    assert code == 0, err
    assert out["base"] == base and out["caught"] is True and out["reverted"] == ["lib.py"]


def test_claim_refuses_a_review_base_that_is_not_a_commit(go, repo):
    go.start(plan(item("T1", dir=str(repo))))
    code, _, err = go("claim", "r1", "T1", "--base", "HEAD:ok")
    assert code == 1 and err.startswith("refused: --base 'HEAD:ok' is not a commit")
    assert go("next", "r1")[1]["ready"] == ["T1"]


def test_claim_refuses_a_review_base_that_is_not_an_ancestor_of_the_start(go, repo):
    go.start(plan(item("T1", dir=str(repo))))
    first = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True).stdout.strip()
    git(repo, "checkout", "-q", "-b", "other")
    commit(repo, "other.txt")
    other = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True).stdout.strip()
    git(repo, "checkout", "-q", "-")
    code, _, err = go("claim", "r1", "T1", "--from", first, "--base", other)
    assert code == 1 and "is not an ancestor of the start commit" in err
    assert go("next", "r1")[1]["ready"] == ["T1"]


def test_base_needs_an_item_in_git(go):
    go.start(plan())
    code, _, err = go("claim", "r1", "T1", "--base", "HEAD")
    assert code == 1 and err.startswith("refused: --base needs an item in git")


def test_from_needs_an_item_in_git(go):
    go.start(plan())
    assert "--from needs an item in git" in go("claim", "r1", "T1", "--from", "HEAD")[2]


def test_untracked_files_are_found_from_the_top_of_the_worktree(go, repo):
    (repo / "tests").mkdir()
    commit(repo, "tests/keep")
    go.start(plan(item("T1", dir=str(repo)), final_check="true"))
    go("claim", "r1", "T1")
    go("attach", "r1", "T1@1", "--worker", "w1", "--worktree", repo)
    git(repo, "switch", "-q", "-c", "go-on/r1/run")
    commit(repo, "work")
    go("check", "r1", "T1@1", "--cwd", repo)
    go("merged", "r1", "T1")
    (repo / "new_module.py").write_text("x = 1\n", encoding="utf-8")
    code, _, err = go("check", "r1", "--final", "--cwd", repo / "tests")
    assert code == 1 and "new_module.py" in err


def test_an_attempt_is_attached_once_and_names_are_not_blank(go, plain):
    go.start(plan(item("T1", judge="reads well")))
    go("claim", "r1", "T1")
    assert "--worker must name the worker" in go("attach", "r1", "T1@1", "--worker", "  ")[2]
    go("attach", "r1", "T1@1", "--worker", "alice")
    code, _, err = go("attach", "r1", "T1@1", "--worker", "bob")
    assert code == 1 and "already attached to 'alice'" in err
    go("check", "r1", "T1@1")
    assert "--by must name the reviewer" in go("verdict", "r1", "T1@1", "--pass", "--by", " ")[2]
    assert "cannot judge its own attempt" in go("verdict", "r1", "T1@1", "--pass", "--by", "alice")[2]


def test_a_tripped_breaker_stays_open_until_resume(go, plain):
    go.start(plan(item("T1"), item("T2"), item("T3"), limits={"parallel": 2, "breaker": 2}))
    go("claim", "r1", "T1")
    go("claim", "r1", "T2")
    go("attach", "r1", "T2@1", "--worker", "w2")
    go("fail", "r1", "T1@1", "--reason", "a")
    go("claim", "r1", "T1", "--change", "b")
    go("fail", "r1", "T1@2", "--reason", "b")
    assert go("next", "r1")[1]["stop"] == "breaker"
    assert go("check", "r1", "T2@1")[1]["item_state"] == "done"
    out = go("next", "r1")[1]
    assert out["stop"] == "breaker" and out["used"]["breaker"] == 2
    assert "breaker" in go("claim", "r1", "T3")[2]
    go("resume", "r1", "--ack")
    assert go("claim", "r1", "T3")[0] == 0


def test_an_open_ask_on_a_finished_item_does_not_hold_the_run(go):
    go.start(plan(limits={"attempts": 1}))
    go("claim", "r1", "T1")
    go("ask", "r1", "--item", "T1", "--text", "Which format?")
    go("fail", "r1", "T1@1", "--reason", "overdue")
    out = go("next", "r1")[1]
    assert out["stop"] == "finished" and out["pause"] is None and out["asks"] == []


def test_an_open_run_level_ask_still_holds_the_run(go, plain):
    go.start(plan())
    go("claim", "r1", "T1")
    go("attach", "r1", "T1@1", "--worker", "w1")
    go("ask", "r1", "--text", "Push at the end?")
    go("check", "r1", "T1@1")
    out = go("next", "r1")[1]
    assert out["stop"] is None and out["pause"] == "waiting_user"


def test_status_shows_the_last_attempts_change_when_present(go):
    go.start(plan(item("T1"), item("T2")))
    go("claim", "r1", "T1", "--change", "old approach")
    go("fail", "r1", "T1@1", "--reason", "check misses a case")
    go("claim", "r1", "T1", "--change", "cover the missing case")
    go("claim", "r1", "T2")
    retry, first = go("status", "r1")[1]["items"]
    assert retry["attempt"] == "T1@2" and retry["change"] == "cover the missing case"
    assert first["attempt"] == "T2@1" and first.get("change") is None


def test_status_lists_the_answered_questions(go):
    go.start(plan())
    go("ask", "r1", "--text", "Which database?")
    go("answer", "r1", "Q1", "--text", "SQLite")
    out = go("status", "r1")[1]
    assert out["asks"] == [] and out["answered"] == [
        {"q": "Q1", "item": None, "level": None, "kind": "question", "text": "Which database?", "answer": "SQLite"}]


def test_status_carries_the_open_asks_with_item_and_kind(go):
    go.start(plan(item("T1"), item("T2")))
    go("ask", "r1", "--text", "Which database?")
    go("ask", "r1", "--item", "T1", "--kind", "confirmation", "--text", "Drop the old table?")
    out = go("status", "r1")[1]
    assert [{key: ask[key] for key in ("q", "item", "kind", "text")} for ask in out["asks"]] == [
        {"q": "Q1", "item": None, "kind": "question", "text": "Which database?"},
        {"q": "Q2", "item": "T1", "kind": "confirmation", "text": "Drop the old table?"}]
    assert out["answered"] == []


def test_notes_on_an_item_are_listed_in_order_with_the_path_read_from_the_item_dir(go, plain):
    (plain / "spec.md").write_text("spec\n", encoding="utf-8")
    go.start(plan(item("T1"), item("T2")))
    code, out, _ = go("note", "r1", "--item", "T1", "--text", "read step 2 as per-user", "--path", "spec.md:12", m=1)
    assert code == 0 and out == {"note": 1, "item": "T1", "path": f"{plain.resolve() / 'spec.md'}:12"}
    go("note", "r1", "--item", "T1", "--text", "accepted the slower parser", m=2)
    status = go("status", "r1", m=2)[1]
    first, second = status["items"]
    assert first["notes"] == [
        {"at": (T0 + timedelta(minutes=1)).isoformat(), "text": "read step 2 as per-user",
         "path": f"{plain.resolve() / 'spec.md'}:12"},
        {"at": (T0 + timedelta(minutes=2)).isoformat(), "text": "accepted the slower parser", "path": None}]
    assert "notes" not in second and status["notes"] == []


def test_a_note_on_no_item_reads_a_relative_path_from_the_current_dir(go, tmp_path, monkeypatch):
    (tmp_path / "decisions.md").write_text("x\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    go.start(plan())
    go("note", "r1", "--text", "one run branch per repo", "--path", "decisions.md")
    status = go("status", "r1")[1]
    assert status["notes"] == [{"at": T0.isoformat(), "text": "one run branch per repo",
                                "path": str((tmp_path / "decisions.md").resolve())}]
    assert "notes" not in status["items"][0]


@pytest.mark.parametrize(("args", "error"), [
    (("--item", "T9", "--text", "x"), "no item 'T9'"),
    (("--text", "  "), "--text must say the decision"),
    (("--text", "x", "--path", "absent.md:3"), "no file at"),
    (("--item", "T1", "--text", "x", "--path", "here.md"), "no file at"),  # in the current dir, not the item's
    (("--text", "x", "--path", "."), "no file at"),
])
def test_a_refused_note_writes_nothing(go, tmp_path, monkeypatch, args, error):
    (tmp_path / "here.md").write_text("x\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    go.start(plan())
    before = events_file(tmp_path).read_bytes()
    code, _, err = go("note", "r1", *args)
    assert code == 1 and error in err and events_file(tmp_path).read_bytes() == before


def test_a_note_changes_nothing_in_next(go):
    go.start(plan(item("T1"), item("T2"), limits={"max_minutes": 30, "parallel": 1}))
    go("claim", "r1", "T1", m=0)
    go("attach", "r1", "T1@1", "--worker", "w1", m=0)
    before = go("next", "r1", m=29)[1]
    go("note", "r1", "--item", "T1", "--text", "kept the old field name", m=29)
    go("note", "r1", "--text", "run-level decision", m=29)
    assert go("next", "r1", m=29)[1] == before
    after = go("next", "r1", m=31)[1]
    assert after["stop"] == "budget" and after["running"][0]["quiet"] == 31 and after["reached_user"]["total"] == 1


def test_ask_kind_is_recorded_and_shown(go, tmp_path):
    go.start(plan())
    assert go("ask", "r1", "--kind", "confirmation", "--text", "Delete branch x?")[1] == {"q": "Q1"}
    go("ask", "r1", "--item", "T1", "--text", "Which format?")
    events = [json.loads(line) for line in events_file(tmp_path).read_text(encoding="utf-8").splitlines()]
    assert [e["kind"] for e in events if e["event"] == "ask"] == ["confirmation", "question"]
    assert [(a["q"], a["kind"]) for a in go("next", "r1")[1]["asks"]] == [("Q1", "confirmation"), ("Q2", "question")]
    before = events_file(tmp_path).read_bytes()
    code, _, err = go("ask", "r1", "--kind", "approval", "--text", "x")
    assert code == 2 and "invalid choice" in err and events_file(tmp_path).read_bytes() == before


def test_the_ask_helper_records_a_kind_without_the_command_line(go, go_on_mod, tmp_path):
    go.start(plan())
    run = go_on_mod.Run(tmp_path / "state", "r1")
    with run.lock():
        state = run.state(run.plan(), T0)
        with pytest.raises(go_on_mod.Refused, match="ask kind"):
            go_on_mod.open_ask(run, state, T0, "T1", "x", "approval")
        assert go_on_mod.open_ask(run, state, T0, "T1", "Out of review rounds: go on?", "confirmation") == {"q": "Q1"}
    assert go("next", "r1")[1]["asks"][0]["kind"] == "confirmation"


@pytest.mark.parametrize("stop", ["budget", "breaker"])
def test_resume_keeps_the_stop_it_cleared(go, tmp_path, stop):
    go.start(plan(item("T1"), item("T2"), limits={"max_minutes": 30, "breaker": 1}))
    go("claim", "r1", "T1", m=0)
    if stop == "breaker":
        go("fail", "r1", "T1@1", "--reason", "red", m=1)
    m = 31 if stop == "budget" else 1
    assert go("next", "r1", m=m)[1]["stop"] == stop
    assert go("resume", "r1", "--ack", "--minutes", "60", m=m)[0] == 0
    last = json.loads(events_file(tmp_path).read_text(encoding="utf-8").splitlines()[-1])
    assert last["event"] == "resume" and last["was"] == stop
    go("stop", "r1", m=m)
    go("resume", "r1", "--ack", m=m)
    reached = go("next", "r1", m=m)[1]["reached_user"]
    assert reached[f"{stop}_stops"] == 1 and reached["total"] == 1  # the user's own stop is not counted


def test_reached_user_counts_asks_by_kind_and_each_budget_stop_once(go):
    go.start(plan(item("T1"), item("T2"), limits={"max_minutes": 30}))
    go("ask", "r1", "--item", "T1", "--text", "Which format?")
    go("ask", "r1", "--text", "Which database?")
    go("ask", "r1", "--kind", "confirmation", "--text", "Delete branch old?")
    go("claim", "r1", "T2", m=0)
    expected = {"questions": 2, "confirmations": 1, "budget_stops": 1, "breaker_stops": 0, "total": 4}
    assert go("next", "r1", m=31)[1]["reached_user"] == expected
    go("resume", "r1", "--ack", "--minutes", "60", m=31)
    go("answer", "r1", "Q1", "--text", "CSV", m=31)
    status = go("status", "r1", m=31)[1]
    assert status["stop"] is None and status["reached_user"] == expected
    assert go("list", m=31)[1][0]["reached_user"] == {"total": 4}


def test_events_from_before_kinds_and_was_replay_as_questions_and_no_stop(go, tmp_path):
    go.start(plan(item("T1"), item("T2"), limits={"max_minutes": 30}))
    old = [{"event": "claim", "attempt": "T2@1", "item": "T2", "n": 1, "change": None, "base": None, "start": None},
           {"event": "ask", "q": "Q1", "item": "T1", "text": "Which format?"},
           {"event": "answer", "q": "Q1", "text": "CSV"},
           {"event": "resume", "minutes": 60}]
    with events_file(tmp_path).open("a", encoding="utf-8") as handle:
        for minute, event in zip((0, 1, 2, 40), old):
            handle.write(json.dumps({"at": (T0 + timedelta(minutes=minute)).isoformat(), **event}) + "\n")
    status = go("status", "r1", m=40)[1]
    assert status["stop"] is None and status["used"]["budget_minutes"] == 90
    assert status["answered"][0]["kind"] == "question" and status["notes"] == []
    assert status["reached_user"] == {"questions": 1, "confirmations": 0, "budget_stops": 0, "breaker_stops": 0,
                                      "total": 1}


def test_a_check_on_the_clock_is_dated_when_it_ends(run_script, tmp_path):
    plain = tmp_path / "plain"
    plain.mkdir()
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(plan(item("T1", dir=str(plain), check="sleep 2"))), encoding="utf-8")
    state = ["--dir", tmp_path / "state"]
    run_script("go_on.py", *state, "start", "r1", "--plan", path)
    run_script("go_on.py", *state, "claim", "r1", "T1")
    run_script("go_on.py", *state, "attach", "r1", "T1@1", "--worker", "w1")
    out = json.loads(run_script("go_on.py", *state, "check", "r1", "T1@1").stdout)
    events = [json.loads(line) for line in events_file(tmp_path).read_text(encoding="utf-8").splitlines()]
    claimed = datetime.fromisoformat(events[1]["at"])
    checked = datetime.fromisoformat(events[-1]["at"])
    assert events[-1]["event"] == "check" and (checked - claimed).total_seconds() >= 2
    assert checked >= datetime.fromisoformat(out["ended"]) - timedelta(seconds=1)


def test_dependents_wait_until_a_done_item_is_merged(go, repo, tmp_path):
    go.start(plan(item("T1", dir=str(repo)), item("T2", dir=str(repo), after=["T1"])))
    git(repo, "branch", "go-on/r1/run")
    go("claim", "r1", "T1", "--from", "go-on/r1/run")
    side = tmp_path / "side"
    git(repo, "worktree", "add", "-q", "-b", "go-on/r1/T1-1", str(side), "go-on/r1/run")
    go("attach", "r1", "T1@1", "--worker", "w1", "--worktree", side)
    commit(side, "work")
    go("check", "r1", "T1@1")
    status = go("status", "r1")[1]
    assert {row["id"]: (row["state"], row["reason"]) for row in status["items"]}["T2"] == (
        "waiting", "waiting for T1 to be merged into the run branch")
    assert "is not in go-on/r1/run" in go("merged", "r1", "T1")[2]
    assert "not a commit" in go("merged", "r1", "T1", "--into", "no-such-branch")[2]
    assert "is not on go-on/r1/run" in go("merged", "r1", "T1", "--into", "go-on/r1/T1-1")[2]
    assert "T2 is waiting, not done" in go("merged", "r1", "T2")[2]
    git(repo, "branch", "-f", "go-on/r1/run", "go-on/r1/T1-1")
    assert go("merged", "r1", "T1")[0] == 0
    assert go.states() == {"T1": "done", "T2": "waiting"}
    go("note", "r1", "--text", "dependency level 0 on track at abc123")
    assert go.states() == {"T1": "done", "T2": "ready"}


def test_an_item_outside_git_has_nothing_to_merge(go):
    go.start(plan())
    go("claim", "r1", "T1")
    go("attach", "r1", "T1@1", "--worker", "w1")
    go("check", "r1", "T1@1")
    assert go("next", "r1")[1]["merge"] == [] and go("next", "r1")[1]["stop"] == "finished"
    assert "outside git: nothing to merge" in go("merged", "r1", "T1", "--into", "HEAD")[2]


def test_a_run_level_ask_holds_the_final_check(go, plain):
    go.start(plan(final_check="true"))
    go("claim", "r1", "T1")
    go("attach", "r1", "T1@1", "--worker", "w1")
    go("ask", "r1", "--text", "Push at the end?")
    go("check", "r1", "T1@1")
    assert go("next", "r1")[1]["stop"] is None
    assert "waits for the open questions: Q1" in go("check", "r1", "--final", "--cwd", plain)[2]
    go("answer", "r1", "Q1", "--text", "no")
    assert go("next", "r1")[1]["stop"] == "final"


def test_an_ask_on_a_finished_item_is_refused(go):
    go.start(plan())
    go("skip", "r1", "T1")
    assert "item T1 is skipped; ask without --item" in go("ask", "r1", "--item", "T1", "--text", "?")[2]


def test_a_check_in_an_unborn_branch_is_refused(go, repo, tmp_path):
    go.start(plan(item("T1", dir=str(repo))))
    go("claim", "r1", "T1")
    side = tmp_path / "side"
    git(repo, "worktree", "add", "-q", "--detach", str(side))
    git(side, "checkout", "-q", "--orphan", "empty")
    git(side, "rm", "-rq", "--cached", ".")
    for path in side.iterdir():
        if path.name != ".git":
            path.unlink()
    go("attach", "r1", "T1@1", "--worker", "w1", "--worktree", side)
    code, _, err = go("check", "r1", "T1@1")
    assert code == 1 and f"no commit in {side.resolve()}" in err


def test_two_live_attempts_cannot_share_a_worktree(go, repo):
    go.start(plan(item("T1", dir=str(repo)), item("T2", dir=str(repo))))
    go("claim", "r1", "T1")
    go("claim", "r1", "T2")
    go("attach", "r1", "T1@1", "--worker", "w1", "--worktree", repo)
    code, _, err = go("attach", "r1", "T2@1", "--worker", "w2", "--worktree", repo)
    assert code == 1 and "is the work tree of T1@1" in err


def test_an_item_below_the_top_checks_at_the_same_place(go, repo, tmp_path):
    (repo / "pkg").mkdir()
    commit(repo, "pkg/keep")
    go.start(plan(item("T1", dir=str(repo / "pkg"), check="test -f here")))
    go("claim", "r1", "T1")
    side = tmp_path / "side"
    git(repo, "worktree", "add", "-q", "-b", "go-on/T1-1", str(side))
    go("attach", "r1", "T1@1", "--worker", "w1", "--worktree", side)
    commit(side, "pkg/here")
    out = go("check", "r1", "T1@1")[1]
    assert out["pass"] is True and out["cwd"] == str((side / "pkg").resolve())


def test_a_folder_that_does_not_exist_is_refused_at_start_and_before_a_claim(go, repo, tmp_path):
    lost, notes = tmp_path / "typo", tmp_path / "notes.txt"
    notes.write_text("a file\n", encoding="utf-8")
    code, out, err = go.start(plan(item("T1", dir=str(lost)), item("T2", dir=str(notes)), item("T3", dir=str(repo)),
                                   item("T4", dir="~no-such-user-here/x")))
    assert code == 1 and out is None and err.startswith("refused: invalid plan: ")
    assert f"item T1: dir {lost.resolve()} is not an existing folder" in err and "item T2: dir " in err
    assert "T3" not in err and "item T4: no home folder for '~no-such-user-here/x'" in err
    assert not (tmp_path / "state" / "r1").exists()
    lost.mkdir()
    assert go.start(plan(item("T1", dir=str(lost))))[0] == 0
    lost.rmdir()
    for verb in ("claim", "dispatch"):
        code, _, err = go(verb, "r1", "T1")
        assert code == 1 and "is not an existing folder" in err
    assert go.states() == {"T1": "ready"}


def test_a_dir_with_a_nul_character_is_refused_without_a_traceback(go, go_on_mod, tmp_path):
    bad = f"{tmp_path}/a\x00b"
    code, out, err = go.start(plan(item("T1", dir=bad)))
    assert code == 1 and out is None and err.startswith("refused: invalid plan: ")
    assert "NUL" in err and "Traceback" not in err
    assert not (tmp_path / "state" / "r1").exists()
    with pytest.raises(go_on_mod.Refused, match="cannot be used"):
        go_on_mod.item_path({"id": "T1", "dir": bad})
    with pytest.raises(go_on_mod.Refused):
        go_on_mod.item_path({"id": "T1", "dir": "~a\x00b"})


def test_a_symlink_loop_in_dir_is_refused_without_a_traceback(go, go_on_mod, tmp_path, monkeypatch, capsys):
    plan_file = tmp_path / "loop-plan.json"
    loop_dir = tmp_path / "loop"
    plan_file.write_text(json.dumps(plan(item("T1", dir=str(loop_dir)))), encoding="utf-8")
    real_resolve = go_on_mod.Path.resolve

    def loop(self, strict=False):
        if self == loop_dir:
            raise RuntimeError(f"Symlink loop from {str(self)!r}")
        return real_resolve(self, strict=strict)

    monkeypatch.setattr(go_on_mod.Path, "resolve", loop)
    code = go_on_mod.main(["--dir", str(tmp_path / "state"), "--now", T0.isoformat(),
                           "start", "r1", "--plan", str(plan_file)])
    err = capsys.readouterr().err
    assert code == 1 and err.startswith("refused: invalid plan: ")
    assert "cannot be used" in err and "Symlink loop" in err and "Traceback" not in err
    assert not (tmp_path / "state" / "r1").exists()
    monkeypatch.undo()
    if os.name == "posix":
        a, b = tmp_path / "loop-a", tmp_path / "loop-b"
        a.symlink_to(b)
        b.symlink_to(a)
        code, out, err = go.start(plan(item("T1", dir=str(a))))
        assert code == 1 and out is None and err.startswith("refused: invalid plan: ") and "Traceback" not in err
        assert not (tmp_path / "state" / "r1").exists()


def test_a_repository_git_cannot_read_is_refused_with_its_message(go, tmp_path, monkeypatch):
    """A git that refuses the repository as it does when another user owns it (the test cannot change the owner)."""
    repo = dispatch_world(go, tmp_path, name="repo")
    real, bin_dir = shutil.which("git"), tmp_path / "fakebin"
    bin_dir.mkdir()
    (bin_dir / "git").write_text(f"""#!/bin/sh
case "$PWD" in {repo.resolve()}*)
  echo "fatal: detected dubious ownership in repository at '$PWD'" >&2
  echo "To add an exception for this directory, call:" >&2
  exit 128;;
esac
exec {real} "$@"
""", encoding="utf-8")
    (bin_dir / "git").chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    said = "item T1: git cannot read the repository at"
    for args in (("claim", "r1", "T1"), ("dispatch", "r1", "T1"), ("leftovers", "r1", "--in", "HEAD")):
        code, out, err = go(*args)
        assert code == 1 and out is None and said in err and "detected dubious ownership" in err
        assert "To add an exception for this directory, call:" in err
    assert go.states() == {"T1": "ready"}
    code, _, err = go.start(plan(item("T1", dir=str(repo))), name="r2")
    assert code == 1 and said in err and "dubious ownership" in err


def test_a_work_tree_whose_repository_is_gone_is_not_outside_git(go, repo, tmp_path):
    side = tmp_path / "side"
    git(repo, "worktree", "add", "-q", "--detach", str(side))
    repo.rename(tmp_path / "moved")
    code, _, err = go.start(plan(item("T1", dir=str(side))))
    # then git's own message, whose words differ between versions
    assert code == 1 and f"git cannot read the repository at {side.resolve()}: fatal: " in err


def test_outside_git_is_read_from_git_in_english(go_on_mod, plain, tmp_path, monkeypatch):
    bin_dir = tmp_path / "fakebin"
    bin_dir.mkdir()
    (bin_dir / "git").write_text("""#!/bin/sh
echo "warning: unable to access '/root/.config/git/config': Permission denied" >&2
if [ "$LC_ALL" = C ]; then echo "fatal: not a git repository (or any of the parent directories): .git" >&2
else echo "fatal: nao e um repositorio git" >&2; fi
exit 128
""", encoding="utf-8")
    (bin_dir / "git").chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("LC_ALL", "pt_BR.UTF-8")
    assert go_on_mod.in_work_tree(plain) is False


def test_without_git_only_a_folder_below_a_git_folder_is_refused(go_on_mod, plain, repo, monkeypatch):
    (repo / "api").mkdir()
    monkeypatch.setattr(go_on_mod, "git", lambda *args, **options: None)
    assert go_on_mod.in_work_tree(plain) is False
    with pytest.raises(go_on_mod.Refused, match="git did not run in .*api, which is in a repository"):
        go_on_mod.in_work_tree(repo / "api")


def test_an_item_folder_gone_since_the_start_does_not_hold_the_final_check_or_leftovers(go, repo, tmp_path):
    gone = tmp_path / "gone"
    gone.mkdir()
    go.start(plan(item("T1", dir=str(repo)), item("T2", dir=str(gone)), final_check="true"))
    go("skip", "r1", "T1")
    go("skip", "r1", "T2")
    gone.rmdir()
    git(repo, "switch", "-q", "-c", "go-on/r1/run")
    code, out, err = go("leftovers", "r1", "--in", "HEAD")
    assert code == 0 and [row["branch"] for row in out["branches"]] == ["go-on/r1/run"], err
    assert go("check", "r1", "--final", "--cwd", repo)[1]["stop"] == "finished"


def old_shape(tmp_path, name="r1"):
    """Drop review_rounds from a started run's plan, as every run started before that limit has it."""
    path = tmp_path / "state" / name / "plan.json"
    saved = json.loads(path.read_text(encoding="utf-8"))
    del saved["limits"]["review_rounds"]
    path.write_text(json.dumps(saved), encoding="utf-8")


def test_a_failing_verdict_adds_to_the_breaker_in_a_run_without_review_rounds(go, plain, tmp_path):
    go.start(plan(item("T1", judge="reads well"), limits={"breaker": 1}))
    old_shape(tmp_path)
    go("claim", "r1", "T1")
    go("attach", "r1", "T1@1", "--worker", "w1")
    go("check", "r1", "T1@1")
    out = go("verdict", "r1", "T1@1", "--fail", "--by", "rev", "--note", "vague", "--findings", findings(tmp_path))[1]
    assert out["state"] == "failed" and "ask" not in out
    out = go("next", "r1")[1]
    assert out["used"]["breaker"] == 1 and out["stop"] == "breaker"


def test_a_failing_verdict_does_not_add_to_the_breaker(go, plain, tmp_path):
    go.start(plan(item("T1", judge="reads well"), limits={"breaker": 1}))
    go("claim", "r1", "T1")
    go("attach", "r1", "T1@1", "--worker", "w1")
    go("check", "r1", "T1@1")
    out = go("verdict", "r1", "T1@1", "--fail", "--by", "rev", "--note", "vague", "--findings", findings(tmp_path))[1]
    assert out == {"attempt": "T1@1", "state": "rejected", "item_state": "ready", "send_backs": 1}
    out = go("next", "r1")[1]
    assert out["used"]["breaker"] == 0 and out["stop"] is None and out["ready"] == ["T1"]


def review_round(go, tmp_path, n, verdict="--fail", m=0):
    """Claim attempt n of a judged T1 (a retry names its change), check it, and give it a verdict."""
    retry = ["--change", f"fix the findings of round {n - 1}"] if n > 1 else []
    assert go("claim", "r1", "T1", *retry, m=m)[0] == 0
    go("attach", "r1", f"T1@{n}", "--worker", f"w{n}", m=m)
    assert go("check", "r1", f"T1@{n}", m=m)[1]["item_state"] == "judging"
    extra = ["--findings", findings(tmp_path, f"a.py:{n} still wrong\n")] if verdict == "--fail" else []
    code, out, err = go("verdict", "r1", f"T1@{n}", verdict, "--by", "rev", *extra, m=m)
    assert code == 0, err
    return out


def test_a_rejected_attempt_does_not_count_toward_attempts(go, plain, tmp_path):
    go.start(plan(item("T1", judge="reads well"), limits={"attempts": 1, "review_rounds": 2}))
    assert review_round(go, tmp_path, 1)["item_state"] == "ready"
    assert review_round(go, tmp_path, 2)["item_state"] == "ready"
    assert review_round(go, tmp_path, 3, "--pass")["item_state"] == "done"
    status = go("status", "r1")[1]
    row = status["items"][0]
    assert row["state"] == "done" and row["attempts"] == 3 and row["send_backs"] == 2
    assert status["used"]["breaker"] == 0 and status["asks"] == [] and status["reached_user"]["total"] == 0


def test_a_retry_after_a_rejection_needs_change_and_keeps_the_findings(go, plain, tmp_path):
    go.start(plan(item("T1", judge="reads well")))
    review_round(go, tmp_path, 1)
    assert "a retry after a failed or rejected attempt must say what differs" in go("claim", "r1", "T1")[2]
    last = go("next", "r1")[1]["last_attempts"]["T1"]
    assert last["findings"] == "a.py:1 still wrong" and last["reason"].startswith("judge: failed; findings: ")


def test_past_review_rounds_the_verdict_asks_the_user_once_per_rejection(go, plain, tmp_path):
    go.start(plan(item("T1", judge="reads well"), limits={"attempts": 1, "review_rounds": 1}))
    assert "ask" not in review_round(go, tmp_path, 1)
    out = review_round(go, tmp_path, 2)
    assert out == {"attempt": "T1@2", "state": "rejected", "item_state": "needs-user", "send_backs": 2, "ask": "Q1"}
    events = [json.loads(line) for line in events_file(tmp_path).read_text(encoding="utf-8").splitlines()]
    assert [e["event"] for e in events[-2:]] == ["verdict", "ask"] and events[-1]["at"] == events[-2]["at"]
    path = str((tmp_path / "findings.md").resolve())
    assert events[-1] == {"at": events[-1]["at"], "event": "ask", "q": "Q1", "item": "T1", "kind": "question",
                          "text": f"Review sent T1 (task T1) back 2 times, past review_rounds 1. Findings: {path}. "
                                  "Allow one more round, change the item, or skip it?"}
    assert go.states() == {"T1": "needs-user"}
    code, _, err = go("claim", "r1", "T1", "--change", "x")
    assert code == 1 and "T1 is needs-user, not ready" in err
    nxt = go("next", "r1")[1]
    assert nxt["ready"] == [] and nxt["pause"] == "waiting_user" and nxt["reached_user"]["questions"] == 1
    go("answer", "r1", "Q1", "--text", "one more round")
    assert go.states() == {"T1": "ready"}
    assert review_round(go, tmp_path, 3)["ask"] == "Q2"
    asks = [e for e in map(json.loads, events_file(tmp_path).read_text(encoding="utf-8").splitlines())
            if e["event"] == "ask"]
    assert [a["q"] for a in asks] == ["Q1", "Q2"] and "back 3 times, past review_rounds 1" in asks[-1]["text"]
    assert go("status", "r1")[1]["reached_user"] == {"questions": 2, "confirmations": 0, "budget_stops": 0,
                                                     "breaker_stops": 0, "total": 2}


def test_a_question_that_cannot_be_written_says_the_verdict_is_recorded(go, go_on_mod, plain, tmp_path, monkeypatch,
                                                                        capsys):
    go.start(plan(item("T1", judge="reads well"), limits={"review_rounds": 0}))
    go("claim", "r1", "T1")
    go("attach", "r1", "T1@1", "--worker", "w1")
    go("check", "r1", "T1@1")

    def full(*args, **kwargs):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(go_on_mod, "open_ask", full)
    code = go_on_mod.main(["--dir", str(tmp_path / "state"), "--now", T0.isoformat(), "verdict", "r1", "T1@1",
                           "--fail", "--by", "rev", "--findings", str(findings(tmp_path))])
    err = capsys.readouterr().err
    assert code == 1 and "the failing verdict on T1@1 is recorded (T1 is ready)" in err
    assert "No space left on device" in err and "ask it with `ask --item T1`" in err
    assert json.loads(events_file(tmp_path).read_text(encoding="utf-8").splitlines()[-1])["event"] == "verdict"


def test_review_rounds_zero_asks_on_every_rejection(go, plain, tmp_path):
    go.start(plan(item("T1", judge="reads well"), limits={"review_rounds": 0}))
    assert review_round(go, tmp_path, 1)["ask"] == "Q1"
    go("answer", "r1", "Q1", "--text", "go on")
    assert review_round(go, tmp_path, 2)["ask"] == "Q2"
    go("answer", "r1", "Q2", "--text", "go on")
    assert review_round(go, tmp_path, 3, "--pass")["item_state"] == "done"


def test_a_failing_verdict_on_a_run_without_review_rounds_never_asks(go, plain, tmp_path):
    go.start(plan(item("T1", judge="reads well"), limits={"attempts": 3}))
    old_shape(tmp_path)
    for n in (1, 2):
        assert review_round(go, tmp_path, n)["state"] == "failed"
    out = review_round(go, tmp_path, 3)
    assert out["item_state"] == "failed" and "ask" not in out
    row = go("status", "r1")[1]["items"][0]
    assert row["send_backs"] == 3 and row["state"] == "failed"


def test_send_backs_count_failing_verdicts_in_old_and_new_runs(go, plain, tmp_path):
    for name, old in (("r1", True), ("r2", False)):
        go.start(plan(item("T1", judge="reads well"), item("T2")), name=name)
        if old:
            old_shape(tmp_path, name)
        go("claim", name, "T1")
        go("attach", name, "T1@1", "--worker", "w1")
        go("check", name, "T1@1")
        go("verdict", name, "T1@1", "--fail", "--by", "rev", "--findings", findings(tmp_path))
        go("claim", name, "T1", "--change", "fix it")
        go("attach", name, "T1@2", "--worker", "w1")
        go("check", name, "T1@2")
        go("verdict", name, "T1@2", "--pass", "--by", "rev")
        rows = {row["id"]: row["send_backs"] for row in go("status", name)[1]["items"]}
        assert rows == {"T1": 1, "T2": 0}, name


def test_status_gives_the_run_window(go, tmp_path):
    go.start(plan(item("T1"), item("T2")))
    go("claim", "r1", "T1", m=5)
    go("note", "r1", "--text", "read the step as optional", m=17)
    status = go("status", "r1", m=60)[1]
    assert status["from"] == T0.isoformat() and status["to"] == (T0 + timedelta(minutes=17)).isoformat()


def test_a_check_that_outlasts_its_time_is_a_timeout(plain):
    from skills.jsmd.scripts import go_on
    code, _, seconds = go_on.execute("sleep 5", plain, 1)
    assert code == "timeout" and seconds < 5


def test_the_default_dir_follows_xdg_state_home(run_script, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "xdg"))
    result = run_script("go_on.py", "list")
    assert result.returncode == 0
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(plan(item("T1", dir=str(tmp_path)))), encoding="utf-8")
    assert run_script("go_on.py", "start", "r1", "--plan", path).returncode == 0
    assert (tmp_path / "xdg" / "jsmd" / "go-on" / "r1" / "events.jsonl").exists()


def done_on_run_branch(go, repo, final_check="true"):
    go.start(plan(item("T1", dir=str(repo)), final_check=final_check))
    go("claim", "r1", "T1")
    go("attach", "r1", "T1@1", "--worker", "w1", "--worktree", repo)
    git(repo, "switch", "-q", "-c", "go-on/r1/run")
    commit(repo, "work")
    go("check", "r1", "T1@1", "--cwd", repo)
    assert go("merged", "r1", "T1")[0] == 0


def test_the_final_check_runs_only_on_the_run_branch(go, repo, plain):
    done_on_run_branch(go, repo, final_check="pwd")
    assert "outside git" in go("check", "r1", "--final", "--cwd", plain)[2]
    git(repo, "switch", "-q", "-c", "elsewhere")
    assert "is not on go-on/r1/run" in go("check", "r1", "--final", "--cwd", repo)[2]
    git(repo, "switch", "-q", "go-on/r1/run")
    git(repo, "reset", "-q", "--hard", "HEAD~1")
    assert "does not hold the merged work of T1" in go("check", "r1", "--final", "--cwd", repo)[2]
    assert not (repo.parent / "state" / "r1" / "receipts" / "final.json").exists()


def test_a_check_is_not_recorded_when_head_moves_while_it_runs(go, repo):
    go.start(plan(item("T1", dir=str(repo), check="git commit -q --allow-empty -m sneak")))
    go("claim", "r1", "T1")
    go("attach", "r1", "T1@1", "--worker", "w1", "--worktree", repo)
    commit(repo, "work")
    code, _, err = go("check", "r1", "T1@1", "--cwd", repo)
    assert code == 1 and "while the check ran" in err and "not recorded" in err
    assert go.states() == {"T1": "running"}


def test_a_question_opened_during_the_final_check_voids_it(go, repo, script_command, tmp_path):
    ask = shlex.join(script_command("go_on.py", "--dir", tmp_path / "state", "--now",
                                    (T0 + timedelta(minutes=1)).isoformat(), "ask", "r1", "--text", "which?"))
    done_on_run_branch(go, repo, final_check=ask)
    code, _, err = go("check", "r1", "--final", "--cwd", repo, m=2)
    assert code == 1 and "Q1" in err and "not recorded" in err
    assert go("next", "r1", m=2)[1]["final"] == "pending"


def test_a_timed_out_check_takes_its_children_with_it(tmp_path, script_command):
    import importlib.util, os, time
    spec = importlib.util.spec_from_file_location("go_on_mod", script_command("go_on.py")[1])
    go_on = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(go_on)
    pid_file = tmp_path / "child.pid"
    code, _, seconds = go_on.execute(f"sleep 30 & echo $! > {pid_file}; wait", tmp_path, 1)
    assert code == "timeout" and seconds < 10
    pid = int(pid_file.read_text())
    time.sleep(0.2)
    with pytest.raises(ProcessLookupError):
        os.kill(pid, 0)


@pytest.mark.skipif(os.name != "posix", reason="uses POSIX process groups")
def test_a_check_ends_when_its_shell_does_not_when_a_server_it_left_closes_the_output(go, plain):
    go.start(plan(item("T1", check="sleep 60 & echo server $!; echo ready; true"), limits={"attempt_minutes": 1}))
    go("claim", "r1", "T1")
    go("attach", "r1", "T1@1", "--worker", "w-T1@1")
    begun = time.monotonic()
    code, out, err = go("check", "r1", "T1@1", "--cwd", plain)
    assert code == 0, err
    assert time.monotonic() - begun < 30
    assert out["exit"] == 0 and out["pass"] and out["item_state"] == "done"
    log = Path(out["log"]).read_text(encoding="utf-8")
    assert "ready" in log
    pid = int(log.split("server ", 1)[1].split()[0])
    for _ in range(50):  # killed; where nothing reaps orphans it stays listed as a zombie
        state = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
        if not state or state.startswith("Z"):
            break
        time.sleep(0.1)
    assert not state or state.startswith("Z")


def load_go_on(script_command):
    import importlib.util
    spec = importlib.util.spec_from_file_location("go_on_mod", script_command("go_on.py")[1])
    go_on = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(go_on)
    return go_on


@pytest.mark.skipif(os.name != "posix", reason="writes to /dev/stdout")
def test_a_check_that_redirects_to_its_own_stdout_keeps_the_lines_before(script_command, tmp_path):
    found, output, _ = load_go_on(script_command).execute(
        "echo first; echo second > /dev/stdout; echo third", tmp_path, 30)
    assert found == 0 and output == "first\nsecond\nthird\n"


@pytest.mark.skipif(os.name != "posix" or not shutil.which("setsid"), reason="uses setsid")
def test_a_check_ends_even_when_a_process_that_left_its_group_holds_the_output(script_command, tmp_path):
    begun = time.monotonic()
    found, output, _ = load_go_on(script_command).execute(
        "setsid sh -c 'sleep 3; yes | head -c 9000000' & echo ready", tmp_path, 30)
    assert found == 0 and output == "ready\n" and time.monotonic() - begun < 2.5


def test_a_check_keeps_a_line_end_of_each_stream(script_command, tmp_path):
    found, output, _ = load_go_on(script_command).execute("printf 'A\\r'; printf '\\nB' >&2", tmp_path, 30)
    assert found == 0 and output == "A\n\nB"


def test_a_check_gives_its_line_ends_as_one_kind(script_command, tmp_path):
    code = "import sys; sys.stdout.buffer.write(b'a\\r\\nb\\rc\\n')"
    assert load_go_on(script_command).execute(shlex.join([sys.executable, "-c", code]), tmp_path, 30)[1] == "a\nb\nc\n"


def test_a_check_keeps_stdout_before_stderr_and_all_of_a_long_output(script_command, tmp_path):
    import importlib.util
    spec = importlib.util.spec_from_file_location("go_on_mod", script_command("go_on.py")[1])
    go_on = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(go_on)
    code = ("import sys; print('e' * 9, file=sys.stderr); print('x' * 300000, end='', flush=True); "
            "sys.stdout.buffer.write(b'\\xff')")
    found, output, _ = go_on.execute(shlex.join([sys.executable, "-c", code]), tmp_path, 30)
    assert found == 0
    assert output.count("x") == 300000 and output.rstrip().endswith("\ufffd" + "e" * 9)


def test_start_reuses_the_empty_dir_a_crash_left(go, tmp_path):
    (tmp_path / "state" / "r1").mkdir(parents=True)
    code, out, _ = go.start(plan())
    assert code == 0 and out["ready"] == ["T1"]
    assert not [p for p in (tmp_path / "state").iterdir() if p.name.startswith(".")]


def test_merged_needs_the_run_branch(go, repo):
    go.start(plan(item("T1", dir=str(repo))))
    go("claim", "r1", "T1")
    go("attach", "r1", "T1@1", "--worker", "w1", "--worktree", repo)
    commit(repo, "work")
    go("check", "r1", "T1@1", "--cwd", repo)
    assert "create the run branch first" in go("merged", "r1", "T1", "--into", "HEAD")[2]


# mutate

def py(code):
    return shlex.join([sys.executable, "-c", code])


def commit_all(repo, files):
    """Write files (None deletes one) and commit them."""
    for name, text in files.items():
        path = repo / name
        if text is None:
            path.unlink()
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "work")


def delivered(go, repo, check, after, before=None, folder="."):
    """Claim T1 in repo (its dir: `folder` below it), commit `after` on top of `before`, pass the check; return the
    attempt name."""
    if before:
        commit_all(repo, before)
    go.start(plan(item("T1", dir=str(repo / folder), check=check)))
    go("claim", "r1", "T1")
    go("attach", "r1", "T1@1", "--worker", "w1", "--worktree", repo)
    commit_all(repo, after)
    code, out, err = go("check", "r1", "T1@1", "--cwd", repo)
    assert code == 0 and out["pass"] is True, (out, err)
    return "T1@1"


def worktrees(repo):
    return [line for line in git(repo, "worktree", "list", "--porcelain").splitlines() if line.startswith("worktree ")]


def assert_clean(repo, tmp_path):
    assert len(worktrees(repo)) == 1, worktrees(repo)
    assert not list(tmp_path.glob("go-on-mutate-*"))


def mutate(go, repo, tmp_path, *extra):
    code, out, err = go("mutate", "r1", "T1@1", *extra)
    assert_clean(repo, tmp_path)
    return code, out, err


LIB_CHECK = py("import lib; assert lib.f() == 100")


def test_mutate_reports_a_check_failure_without_crediting_the_tests(go, repo, tmp_path):
    delivered(go, repo, LIB_CHECK, {"lib.py": "def f(): return 100\n", "tests/test_lib.py": "x = 1\n"},
              before={"lib.py": "def f(): return 1\n"})
    code, out, err = mutate(go, repo, tmp_path)
    assert code == 0, err
    assert out["caught"] is True and out["reverted"] == ["lib.py"] and out["reason"] is None and out["exit"] == 1
    assert out["sha"] == head(repo)
    assert out["line"] == "Mutation: 1 code files reverted; the check failed after the revert (exit 1)."
    saved = json.loads((tmp_path / "state" / "r1" / "mutations" / "T1@1.json").read_text(encoding="utf-8"))
    assert saved == out and list(out) == ["attempt", "sha", "base", "reverted", "exit", "caught", "last_line",
                                           "reason", "line"]
    assert out["base"] == git(repo, "rev-parse", "HEAD~1")


def test_mutate_reports_when_the_revert_removes_the_check_command(go, repo, tmp_path):
    go.start(plan(item("T1", dir=str(repo), check="./run-check.sh")))
    go("claim", "r1", "T1")
    go("attach", "r1", "T1@1", "--worker", "w1", "--worktree", repo)
    script = repo / "run-check.sh"
    script.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    script.chmod(0o755)
    git(repo, "add", "run-check.sh")
    git(repo, "commit", "-q", "-m", "work")
    code, out, err = go("check", "r1", "T1@1", "--cwd", repo)
    assert code == 0 and out["pass"] is True, (out, err)
    code, out, err = mutate(go, repo, tmp_path)
    assert code == 0, err
    assert out["caught"] is None and out["reason"] == "no-command" and out["exit"] == 127
    assert out["reverted"] == ["run-check.sh"]
    assert out["line"] == "Mutation: the check could not run after the revert (exit 127)."


def test_mutate_reports_no_command_when_the_reverted_script_is_not_executable(go, repo, tmp_path):
    script = repo / "run-check.sh"
    script.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    script.chmod(0o644)
    git(repo, "add", "run-check.sh")
    git(repo, "commit", "-q", "-m", "work")
    go.start(plan(item("T1", dir=str(repo), check="./run-check.sh")))
    go("claim", "r1", "T1")
    go("attach", "r1", "T1@1", "--worker", "w1", "--worktree", repo)
    script.chmod(0o755)
    git(repo, "add", "run-check.sh")
    git(repo, "commit", "-q", "-m", "work")
    code, out, err = go("check", "r1", "T1@1", "--cwd", repo)
    assert code == 0 and out["pass"] is True, (out, err)
    code, out, err = mutate(go, repo, tmp_path)
    assert code == 0, err
    assert out["caught"] is None and out["reason"] == "no-command" and out["exit"] == 126
    assert out["reverted"] == ["run-check.sh"]
    assert out["line"] == "Mutation: the check could not run after the revert (exit 126)."


def test_mutate_reports_a_check_that_passes_without_the_code(go, repo, tmp_path):
    delivered(go, repo, "true", {"lib.py": "def f(): return 100\n"})
    code, out, _ = mutate(go, repo, tmp_path)
    assert code == 0 and out["caught"] is False and out["reverted"] == ["lib.py"] and out["exit"] == 0
    assert out["line"] == "Mutation: 1 code files reverted; the check passed: the tests do not catch the change; " \
                          "check it."


def test_mutate_does_not_run_when_only_tests_and_docs_changed(go, repo, tmp_path):
    ran = tmp_path / "ran"
    delivered(go, repo, f"echo x >> {ran}", {"tests/test_a.py": "x = 1\n", "README.md": "hi\n", "guide.rst": "hi\n"})
    code, out, _ = mutate(go, repo, tmp_path)
    assert code == 0 and out["caught"] is None and out["reason"] == "no-code" and out["reverted"] == []
    assert out["exit"] is None and out["line"] == "Mutation: not run (no-code); prove it yourself."
    assert ran.read_text().count("x") == 1  # only the check verb ran it
    assert (tmp_path / "state" / "r1" / "mutations" / "T1@1.json").is_file()


def test_mutate_reverts_nothing_when_the_control_fails(go, repo, tmp_path):
    ran = tmp_path / "ran"
    check = f"echo x >> {ran}; test -f built.flag && grep -q 100 lib.py"
    (repo / "built.flag").write_text("", encoding="utf-8")  # ignored below: the work tree has it, a copy does not
    delivered(go, repo, check, {"lib.py": "def f(): return 100\n"}, before={".gitignore": "built.flag\n"})
    code, out, _ = mutate(go, repo, tmp_path)
    assert code == 0 and out["caught"] is None and out["reason"] == "no-setup" and out["reverted"] == []
    assert out["exit"] == 1 and out["line"] == "Mutation: not run (no-setup); prove it yourself."
    assert ran.read_text().count("x") == 2  # the check verb, then the control; no mutated run
    code, out, _ = mutate(go, repo, tmp_path, "--setup", "touch built.flag")
    assert out["caught"] is True and out["reverted"] == ["lib.py"]


def test_mutate_reports_a_setup_that_fails_after_the_revert(go, repo, tmp_path):
    delivered(go, repo, "true", {"lib.py": "def f(): return 100\n"}, before={"lib.py": "def f(): return 1\n"})
    code, out, _ = mutate(go, repo, tmp_path, "--setup", "grep -q 100 lib.py")
    assert code == 0 and out["caught"] is None and out["reason"] == "setup-mutated" and out["reverted"] == ["lib.py"]
    assert out["line"] == "Mutation: not run (setup-mutated); prove it yourself."


PIN_MTIME = py("import os; os.utime('lib.py', (1e9, 1e9))")  # the same second, so a stale .pyc looks fresh


@pytest.mark.parametrize("prefix", [False, True])
def test_mutate_catches_a_same_size_python_change_with_ignored_bytecode(go, repo, tmp_path, monkeypatch, prefix):
    monkeypatch.delenv("PYTHONDONTWRITEBYTECODE", raising=False)
    if prefix:  # bytecode kept outside the copy, where `clean -x` does not reach it
        monkeypatch.setenv("PYTHONPYCACHEPREFIX", str(tmp_path / "pycache"))
    else:
        monkeypatch.delenv("PYTHONPYCACHEPREFIX", raising=False)
    delivered(go, repo, py("import lib; assert lib.f(2) == 3"), {"lib.py": "def f(x): return x + 1\n"},
              before={"lib.py": "def f(x): return x - 1\n", ".gitignore": "__pycache__/\n"})
    code, out, _ = mutate(go, repo, tmp_path, "--setup", PIN_MTIME)
    assert code == 0 and out["caught"] is True and out["reverted"] == ["lib.py"]


@pytest.mark.parametrize(("before", "after", "check"), [
    ({"m.py": "old\n"}, {"m.py": "new\n"}, 'test "$(cat m.py)" = new'),
    ({"gone.py": "old\n"}, {"gone.py": None}, "test ! -f gone.py"),
    ({}, {"fresh.py": "new\n"}, "test -f fresh.py"),
])
def test_mutate_puts_back_modified_and_deleted_files_and_removes_added_ones(go, repo, tmp_path, before, after, check):
    delivered(go, repo, check, after, before=before or None)
    code, out, err = mutate(go, repo, tmp_path)
    assert code == 0, err
    assert out["caught"] is True and out["reverted"] == list(after)


def test_mutate_counts_docs_folders_and_text_files_as_code(go, repo, tmp_path):
    delivered(go, repo, "true", {"docs/x.py": "a\n", "data.txt": "a\n", "NOTES.md": "a\n", "guide.rst": "a\n",
                                 "tests/t.py": "a\n"})
    code, out, _ = mutate(go, repo, tmp_path)
    assert code == 0 and sorted(out["reverted"]) == ["data.txt", "docs/x.py"]


def test_mutate_recognizes_test_files_by_their_names(go, repo, tmp_path):
    tests = ["test/a.py", "tests/b.py", "pkg/tests/c.py", "test_d.py", "e_test.py", "f_test.go", "g.spec.ts",
             "h.test.tsx", "i.test.js", "j.spec.js", "e2e/k.js", "testdata/l.json", "conftest.py", "pkg/conftest.py",
             "__tests__/m.js", "spec/n.rb", "spec/models/o_spec.rb", "p_spec.rb", "q.test.jsx", "r.test.mjs",
             "s.test.cjs", "__snapshots__/t.snap", "fixtures/u.json"]
    code_files = ["contest.ts", "latest.py", "src/main.go", "myconftest.py", "inspec.rb", "specs/v.rb"]
    delivered(go, repo, "true", {**{name: "a\n" for name in [*tests, *code_files]}})
    code, out, _ = mutate(go, repo, tmp_path)
    assert code == 0 and sorted(out["reverted"]) == sorted(code_files)


def test_mutate_reverts_a_path_with_glob_characters_literally(go, repo, tmp_path):
    # As a pattern, app/[id]/page.ts also matches app/i/page.ts: removing both would let this check pass.
    delivered(go, repo, "test -f 'app/[id]/page.ts' || test ! -f app/i/page.ts", {"app/[id]/page.ts": "new\n"},
              before={"app/i/page.ts": "old\n"})
    code, out, err = mutate(go, repo, tmp_path)
    assert code == 0, err
    assert out["caught"] is True and out["reverted"] == ["app/[id]/page.ts"]


def test_mutate_reverts_the_right_file_for_an_item_in_a_subfolder_with_relative_diffs(go, repo, tmp_path):
    git(repo, "config", "diff.relative", "true")  # git diff in pkg/ would print lib.py, the top's file
    delivered(go, repo, "grep -q 100 lib.py", {"pkg/lib.py": "100\n"}, before={"pkg/lib.py": "1\n", "lib.py": "1\n"},
              folder="pkg")
    code, out, err = mutate(go, repo, tmp_path)
    assert code == 0, err
    assert out["caught"] is True and out["reverted"] == ["pkg/lib.py"]


def test_mutate_does_not_run_when_the_item_folder_has_no_tracked_file(go, repo, tmp_path):
    (repo / "pkg").mkdir()
    delivered(go, repo, "true", {"lib.py": "100\n"}, folder="pkg")
    code, out, err = mutate(go, repo, tmp_path)
    assert code == 0, err
    assert out["caught"] is None and out["reason"] == "no-dir" and out["reverted"] == [] and out["exit"] is None


def test_mutate_reports_no_dir_when_the_revert_removes_the_item_folder(go, repo, tmp_path):
    (repo / "pkg").mkdir()
    delivered(go, repo, "true", {"pkg/lib.py": "100\n"}, folder="pkg")
    code, out, err = mutate(go, repo, tmp_path)
    assert code == 0, err
    assert out["caught"] is None and out["reason"] == "no-dir" and out["reverted"] == ["pkg/lib.py"]


def test_mutate_reverts_a_path_with_a_carriage_return(go, repo, tmp_path):
    delivered(go, repo, py("assert 'new' in open('a\\r.py').read()"), {"a\r.py": "new\n"},
              before={"a\r.py": "old\n", "a\n.py": "old\n"})
    code, out, err = mutate(go, repo, tmp_path)
    assert code == 0, err
    assert out["caught"] is True and out["reverted"] == ["a\r.py"]


@pytest.mark.skipif(os.name != "posix", reason="POSIX file names can contain non-UTF-8 bytes")
def test_mutate_escapes_non_utf8_paths_in_the_file_and_stdout(go, repo, tmp_path, run_script):
    raw_name = b"lib-\xff.py"
    name = os.fsdecode(raw_name)
    if not any(0xDC80 <= ord(char) <= 0xDCFF for char in name):
        pytest.skip("the filesystem encoding decodes byte 0xff without surrogateescape")
    path = repo / name
    try:
        path.write_text("old\n", encoding="utf-8")
    except OSError as error:
        pytest.skip(f"the filesystem rejected a non-UTF-8 file name: {error}")
    delivered(go, repo, py(f"assert open({raw_name!r}).read() == 'new\\n'"), {name: "new\n"},
              before={name: "old\n"})
    root = tmp_path / "state"
    process = run_script("go_on.py", "--dir", root, "mutate", "r1", "T1@1")
    assert process.returncode == 0, process.stderr
    saved = (root / "r1" / "mutations" / "T1@1.json").read_text(encoding="ascii")
    assert r"\udcff" in saved and r"\udcff" in process.stdout
    expected = json.loads(saved)
    assert expected == json.loads(process.stdout) and expected["caught"] is True
    assert os.fsencode(expected["reverted"][0]) == raw_name
    assert_clean(repo, tmp_path)


def test_mutate_saves_no_git_for_an_item_outside_git(go, plain, tmp_path):
    go.start(plan(item("T1", judge="reads well")))
    go("claim", "r1", "T1")
    go("attach", "r1", "T1@1", "--worker", "w1")
    assert go("check", "r1", "T1@1", "--cwd", plain)[1]["item_state"] == "judging"
    code, out, err = go("mutate", "r1", "T1@1")
    assert code == 0, err
    assert out["caught"] is None and out["reason"] == "no-git" and out["line"] == "Mutation: not run (no-git); " \
                                                                                  "prove it yourself."


def test_a_refusal_saved_by_mutate_stays_on_one_line(go, repo, tmp_path):
    delivered(go, repo, "true", {"lib.py": "100\n"})
    path = tmp_path / "state" / "r1" / "receipts" / "T1@1.json"
    gone = tmp_path / "gone\nVERDICT pass"
    path.write_text(path.read_text(encoding="utf-8").replace(json.dumps(str(repo)), json.dumps(str(gone))),
                    encoding="utf-8")
    assert go("mutate", "r1", "T1@1")[0] == 1
    saved = json.loads((tmp_path / "state" / "r1" / "mutations" / "T1@1.json").read_text(encoding="utf-8"))
    assert "\n" not in saved["reason"] and "\n" not in saved["line"]


def test_a_control_that_times_out_is_reported_as_a_timeout(go, go_on_mod, repo, tmp_path, monkeypatch):
    delivered(go, repo, "true", {"lib.py": "def f(): return 100\n"})
    monkeypatch.setattr(go_on_mod, "execute", lambda cmd, cwd, timeout, env=None: ("timeout", "still going\n", 1.0))
    run = go_on_mod.Run(tmp_path / "state", "r1")
    result = go_on_mod.mutate(run, run.plan(), "T1@1", None, T0)
    assert result["caught"] is None and result["reason"] == "timeout" and result["reverted"] == []
    assert len(worktrees(repo)) == 1 and not list(tmp_path.glob("go-on-mutate-*"))


def test_a_mutate_refused_after_the_receipt_is_saved_as_not_run(go, repo, tmp_path):
    delivered(go, repo, "true", {"lib.py": "100\n"})
    path = tmp_path / "state" / "r1" / "receipts" / "T1@1.json"
    path.write_text(path.read_text(encoding="utf-8").replace(str(repo), str(tmp_path / "gone")), encoding="utf-8")
    code, _, err = go("mutate", "r1", "T1@1")
    assert code == 1 and err.startswith("refused: the work tree of the receipt is gone")
    saved = json.loads((tmp_path / "state" / "r1" / "mutations" / "T1@1.json").read_text(encoding="utf-8"))
    assert saved["caught"] is None and saved["reason"].startswith("refused: the work tree of the receipt is gone")
    assert saved["line"].startswith("Mutation: not run (refused: ")


@pytest.mark.skipif(os.name != "posix", reason="flock")
def test_a_second_mutate_of_an_attempt_is_refused_while_one_runs(go, go_on_mod, repo, tmp_path):
    delivered(go, repo, "true", {"lib.py": "100\n"})
    run = go_on_mod.Run(tmp_path / "state", "r1")
    with go_on_mod.check_lock(run, "T1@1", "mutate"):
        code, _, err = go("mutate", "r1", "T1@1")
    assert code == 1 and "a mutate of T1@1 is already running" in err
    assert not (tmp_path / "state" / "r1" / "mutations").exists()
    code, out, _ = mutate(go, repo, tmp_path)
    assert code == 0 and out["caught"] is False


def test_mutate_if_missing_reuses_a_result_and_an_explicit_rerun_replaces_it(go, repo, tmp_path):
    runs = tmp_path / "runs"
    delivered(go, repo, f"echo x >> {runs}", {"lib.py": "100\n"})
    code, first, err = mutate(go, repo, tmp_path, "--if-missing")
    assert code == 0, err
    assert first["caught"] is False and runs.read_text().splitlines() == ["x"] * 3
    code, cached, err = mutate(go, repo, tmp_path, "--if-missing", "--setup", "exit 7")
    assert code == 0, err
    assert cached == first and runs.read_text().splitlines() == ["x"] * 3
    code, rerun, err = mutate(go, repo, tmp_path, "--setup", "exit 7")
    assert code == 0, err
    assert rerun["reason"] == "no-setup" and rerun["exit"] == 7
    assert mutate(go, repo, tmp_path, "--if-missing")[1] == rerun


@pytest.mark.skipif(os.name != "posix", reason="flock")
def test_mutate_if_missing_reads_the_result_after_taking_a_blocking_lock(go, go_on_mod, repo, tmp_path, monkeypatch):
    delivered(go, repo, "true", {"lib.py": "100\n"})
    run = go_on_mod.Run(tmp_path / "state", "r1")
    result = {"attempt": "T1@1", "caught": None, "reason": "no-code"}
    flock = go_on_mod.fcntl.flock

    def lock(fd, operation):
        assert operation == go_on_mod.fcntl.LOCK_EX
        flock(fd, operation)
        go_on_mod.save_mutation(run, result)  # simulate another process finishing while this caller waited

    monkeypatch.setattr(go_on_mod.fcntl, "flock", lock)
    assert go_on_mod.mutate(run, run.plan(), "T1@1", None, T0, if_missing=True) == result


def test_mutate_needs_a_passing_check_of_that_attempt(go, repo, tmp_path):
    go.start(plan(item("T1", dir=str(repo), check="test -f work")))
    go("claim", "r1", "T1")
    go("attach", "r1", "T1@1", "--worker", "w1", "--worktree", repo)
    assert "no check receipt for T1@1" in go("mutate", "r1", "T1@1")[2]
    commit(repo, "other")
    assert go("check", "r1", "T1@1", "--cwd", repo)[1]["pass"] is False
    code, _, err = go("mutate", "r1", "T1@1")
    assert code == 1 and "did not pass" in err
    assert "no attempt 'T9@1'" in go("mutate", "r1", "T9@1")[2]
    assert not (tmp_path / "state" / "r1" / "mutations").exists()
    assert_clean(repo, tmp_path)


@pytest.fixture
def spy_git(tmp_path, monkeypatch):
    """A git on PATH that logs every call; returns the log's path."""
    real, log, bin_dir = shutil.which("git"), tmp_path / "git.log", tmp_path / "fakebin"
    bin_dir.mkdir()
    (bin_dir / "git").write_text(f'#!/bin/sh\necho "$@" >> {log}\nexec {real} "$@"\n', encoding="utf-8")
    (bin_dir / "git").chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    return log


@pytest.mark.parametrize("where", ["receipt", "claim"])
def test_mutate_refuses_an_id_that_is_not_hex_before_running_git(go, repo, tmp_path, spy_git, where):
    delivered(go, repo, "true", {"lib.py": "def f(): return 100\n"})
    forged = "--upload-pack=x"
    if where == "receipt":
        path = tmp_path / "state" / "r1" / "receipts" / "T1@1.json"
        path.write_text(path.read_text(encoding="utf-8").replace(head(repo), forged), encoding="utf-8")
    else:
        path = events_file(tmp_path)
        base = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()][1]["base"]
        path.write_text(path.read_text(encoding="utf-8").replace(base, forged), encoding="utf-8")
    spy_git.unlink(missing_ok=True)
    code, _, err = go("mutate", "r1", "T1@1")
    assert code == 2 and err.startswith("refused: ") and forged in err
    assert not spy_git.exists()
    assert not (tmp_path / "state" / "r1" / "mutations").exists()
    assert_clean(repo, tmp_path)


@pytest.fixture
def go_on_mod(script_command):
    spec = importlib.util.spec_from_file_location("go_on_mutate_mod", script_command("go_on.py")[1])
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_a_failing_worktree_remove_keeps_the_result_and_still_cleans_up(
        go, go_on_mod, repo, tmp_path, monkeypatch, capsys):
    delivered(go, repo, "true", {"lib.py": "def f(): return 100\n"})
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    monkeypatch.setattr("tempfile.tempdir", str(scratch))
    real = go_on_mod.git_text

    def broken(cwd, *args, **options):
        if args[:2] == ("worktree", "remove"):
            raise go_on_mod.Refused("boom")
        return real(cwd, *args, **options)

    monkeypatch.setattr(go_on_mod, "git_text", broken)
    run = go_on_mod.Run(tmp_path / "state", "r1")
    before = signal.signal(signal.SIGTERM, lambda *_: None)
    try:
        marker = signal.getsignal(signal.SIGTERM)
        result = go_on_mod.mutate(run, run.plan(), "T1@1", None, T0)
        assert signal.getsignal(signal.SIGTERM) is marker
    finally:
        signal.signal(signal.SIGTERM, before)
    assert result["caught"] is False and result["line"].startswith("Mutation: 1 code files reverted")
    saved = json.loads((tmp_path / "state" / "r1" / "mutations" / "T1@1.json").read_text(encoding="utf-8"))
    assert saved == result
    assert "warning: cleanup: git worktree remove: boom" in capsys.readouterr().err
    assert list(scratch.iterdir()) == []
    assert len(worktrees(repo)) == 1  # the second removal, after the folder was gone, dropped the entry


def test_mutate_leaves_the_entries_of_other_work_trees_alone(go, repo, tmp_path):
    away = tmp_path / "unmounted"
    git(repo, "worktree", "add", "-q", "-b", "elsewhere", str(away))
    away.rename(tmp_path / "unmounted-moved")  # a work tree whose folder is missing
    delivered(go, repo, "true", {"lib.py": "def f(): return 100\n"})
    assert go("mutate", "r1", "T1@1")[0] == 0
    listed = git(repo, "worktree", "list", "--porcelain")
    assert str(away) in listed and len(worktrees(repo)) == 2
    assert not list(tmp_path.glob("go-on-mutate-*"))


def test_a_mutated_check_that_times_out_is_not_a_catch(go, go_on_mod, repo, tmp_path, monkeypatch):
    delivered(go, repo, "true", {"lib.py": "def f(): return 100\n"})
    real, calls = go_on_mod.execute, []

    def execute(cmd, cwd, timeout, env=None):
        calls.append(cmd)
        return ("timeout", "still going\n", 1.0) if len(calls) == 2 else real(cmd, cwd, timeout, env)

    monkeypatch.setattr(go_on_mod, "execute", execute)
    run = go_on_mod.Run(tmp_path / "state", "r1")
    result = go_on_mod.mutate(run, run.plan(), "T1@1", None, T0)
    assert result["caught"] is None and result["reason"] == "timeout" and result["exit"] == "timeout"
    assert result["reverted"] == ["lib.py"]
    assert result["line"] == "Mutation: not run (timeout); prove it yourself."
    assert len(worktrees(repo)) == 1 and not list(tmp_path.glob("go-on-mutate-*"))


def test_mutate_runs_every_command_with_the_attempt_timeout(go, go_on_mod, repo, tmp_path, monkeypatch):
    go.start(plan(item("T1", dir=str(repo), check="true"), limits={"attempt_minutes": 7}))
    go("claim", "r1", "T1")
    go("attach", "r1", "T1@1", "--worker", "w1", "--worktree", repo)
    commit(repo, "work")
    assert go("check", "r1", "T1@1", "--cwd", repo)[0] == 0
    seen, real = [], go_on_mod.execute
    monkeypatch.setattr(go_on_mod, "execute",
                        lambda cmd, cwd, timeout, env=None: seen.append(timeout) or real(cmd, cwd, timeout, env))
    run = go_on_mod.Run(tmp_path / "state", "r1")
    go_on_mod.mutate(run, run.plan(), "T1@1", "true", T0)
    assert seen == [420] * 4  # setup and check, control and mutated


@pytest.mark.skipif(os.name != "posix", reason="process groups")
def test_sigterm_during_mutate_cleans_up_and_kills_the_check(go, repo, tmp_path, script_command):
    pids, lines = tmp_path / "sleeper.pid", tmp_path / "runs"
    check = f'echo x >> {lines}; if [ "$(wc -l < {lines})" -ge 2 ]; then sleep 60 & echo $! > {pids}; wait; fi'
    delivered(go, repo, check, {"lib.py": "def f(): return 100\n"})
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    process = subprocess.Popen(
        script_command("go_on.py", "--dir", tmp_path / "state", "--now", T0.isoformat(), "mutate", "r1", "T1@1"),
        env={**os.environ, "TMPDIR": str(scratch)}, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        for _ in range(100):
            if pids.exists() and pids.read_text().strip():
                break
            time.sleep(0.1)
        else:
            pytest.fail("the control run never started")
        process.send_signal(signal.SIGTERM)
        process.communicate(timeout=20)
    finally:
        process.kill()
    assert process.returncode == 143
    assert len(worktrees(repo)) == 1 and list(scratch.iterdir()) == []
    pid = int(pids.read_text())
    time.sleep(0.3)
    with pytest.raises(ProcessLookupError):
        os.kill(pid, 0)
    assert not (tmp_path / "state" / "r1" / "mutations").exists()


@pytest.mark.skipif(os.name != "posix", reason="SIGTERM delivery")
def test_sigterm_during_cleanup_exits_only_after_removing_the_copy(go, go_on_mod, repo, tmp_path, monkeypatch):
    delivered(go, repo, "true", {"lib.py": "100\n"})
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path))
    run = go_on_mod.Run(tmp_path / "state", "r1")
    steps = []
    real_remove = go_on_mod.remove_copy

    def previous(*_):
        steps.append("previous handler ran")

    def remove(repo, parent, copy):
        steps.append(signal.getsignal(signal.SIGTERM) is not previous)
        os.kill(os.getpid(), signal.SIGTERM)
        real_remove(repo, parent, copy)
        steps.append("copy removed")

    monkeypatch.setattr(go_on_mod, "remove_copy", remove)
    original = signal.signal(signal.SIGTERM, previous)
    try:
        with pytest.raises(SystemExit) as error:
            go_on_mod.mutate(run, run.plan(), "T1@1", None, T0)
        assert error.value.code == 143 and signal.getsignal(signal.SIGTERM) is previous
    finally:
        signal.signal(signal.SIGTERM, original)
    assert steps == [True, "copy removed"]
    assert not (run.dir / "mutations").exists()
    assert_clean(repo, tmp_path)


@pytest.mark.skipif(os.name != "posix", reason="SIGINT delivery")
def test_sigint_during_cleanup_exits_only_after_removing_the_copy(go, go_on_mod, repo, tmp_path, monkeypatch):
    delivered(go, repo, "true", {"lib.py": "100\n"})
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path))
    run = go_on_mod.Run(tmp_path / "state", "r1")
    steps = []
    real_remove = go_on_mod.remove_copy

    def previous(*_):
        steps.append("previous handler ran")

    def remove(repo, parent, copy):
        steps.append(signal.getsignal(signal.SIGINT) is not previous)
        os.kill(os.getpid(), signal.SIGINT)
        real_remove(repo, parent, copy)
        steps.append("copy removed")

    monkeypatch.setattr(go_on_mod, "remove_copy", remove)
    original = signal.signal(signal.SIGINT, previous)
    try:
        with pytest.raises(SystemExit) as error:
            go_on_mod.mutate(run, run.plan(), "T1@1", None, T0)
        assert error.value.code == 130 and signal.getsignal(signal.SIGINT) is previous
    finally:
        signal.signal(signal.SIGINT, original)
    assert steps == [True, "copy removed"]
    assert not (run.dir / "mutations").exists()
    assert_clean(repo, tmp_path)


def test_an_interrupt_in_one_cleanup_step_still_removes_the_copy(
        go, go_on_mod, repo, tmp_path, monkeypatch, capsys):
    delivered(go, repo, "true", {"lib.py": "def f(): return 100\n"})
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    monkeypatch.setattr("tempfile.tempdir", str(scratch))
    real = go_on_mod.git_text
    raised = {"done": False}

    def broken(cwd, *args, **options):
        if args[:2] == ("worktree", "remove") and not raised["done"]:
            raised["done"] = True
            raise SystemExit(130)
        return real(cwd, *args, **options)

    monkeypatch.setattr(go_on_mod, "git_text", broken)
    run = go_on_mod.Run(tmp_path / "state", "r1")
    result = go_on_mod.mutate(run, run.plan(), "T1@1", None, T0)
    assert result["caught"] is False and result["reverted"] == ["lib.py"]
    assert "warning: cleanup: git worktree remove:" in capsys.readouterr().err
    assert list(scratch.iterdir()) == []
    assert len(worktrees(repo)) == 1


@pytest.mark.skipif(os.name != "posix", reason="process groups")
def test_sigterm_still_exits_143_when_the_cleanup_fails(go, repo, tmp_path, script_command, monkeypatch):
    real, bin_dir = shutil.which("git"), tmp_path / "failbin"
    bin_dir.mkdir()
    (bin_dir / "git").write_text(
        f'#!/bin/sh\ncase "$*" in *"worktree remove"*) echo nope >&2; exit 1;; esac\nexec {real} "$@"\n', encoding="utf-8")
    (bin_dir / "git").chmod(0o755)
    pids, lines = tmp_path / "sleeper.pid", tmp_path / "runs"
    check = f'echo x >> {lines}; if [ "$(wc -l < {lines})" -ge 2 ]; then sleep 60 & echo $! > {pids}; wait; fi'
    delivered(go, repo, check, {"lib.py": "def f(): return 100\n"})
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    (tmp_path / "scratch").mkdir()
    process = subprocess.Popen(
        script_command("go_on.py", "--dir", tmp_path / "state", "--now", T0.isoformat(), "mutate", "r1", "T1@1"),
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, env={**os.environ, "TMPDIR": str(tmp_path / "scratch")})
    try:
        for _ in range(100):
            if pids.exists() and pids.read_text().strip():
                break
            time.sleep(0.1)
        else:
            pytest.fail("the control run never started")
        process.send_signal(signal.SIGTERM)
        _, err = process.communicate(timeout=20)
    finally:
        process.kill()
    assert process.returncode == 143 and "warning: cleanup" in err.decode() and "Traceback" not in err.decode()
    assert not (tmp_path / "state" / "r1" / "mutations").exists()


def main_of(repo):
    return git(repo, "symbolic-ref", "--short", "HEAD")


def leftover_world(tmp_path, repo, run="r1"):
    """A repository with a run branch and four attempt branches; T1-1 and the run are merged into the main branch."""
    place = tmp_path / "wt dir"  # a space in the path on purpose
    place.mkdir()
    git(repo, "worktree", "add", "-q", "-b", f"go-on/{run}/run", str(place / "run"))
    for name in ("T1-1", "T2-1", "T3-1"):
        git(repo, "worktree", "add", "-q", "-b", f"go-on/{run}/{name}", str(place / name), f"go-on/{run}/run")
    git(repo, "branch", f"go-on/{run}/T4-1", f"go-on/{run}/run")
    commit(place / "T1-1", "one")
    git(place / "run", "merge", "-q", "--no-ff", "-m", "merge T1", f"go-on/{run}/T1-1")
    git(repo, "merge", "-q", "--ff-only", f"go-on/{run}/run")
    (place / "T2-1" / "scratch.txt").write_text("x\n", encoding="utf-8")  # untracked, not ignored
    commit(place / "T3-1", "three")
    return place


def leftovers_by_branch(out):
    return {row["branch"]: row for row in out["branches"]}


def test_leftovers_lists_each_branch_with_its_worktree_and_what_may_go(go, repo, tmp_path):
    go.start(plan(item("T1", dir=str(repo))))
    place = leftover_world(tmp_path, repo)
    code, out, err = go("leftovers", "r1", "--in", main_of(repo))
    assert code == 0, err
    rows = leftovers_by_branch(out)
    assert out["run"] == "r1" and out["in"] == main_of(repo)
    assert sorted(rows) == ["go-on/r1/T1-1", "go-on/r1/T2-1", "go-on/r1/T3-1", "go-on/r1/T4-1", "go-on/r1/run"]
    clean = rows["go-on/r1/T1-1"]
    assert clean == {"repo": str(repo.resolve()), "branch": "go-on/r1/T1-1", "kind": "attempt",
                     "tip": git(repo, "rev-parse", "go-on/r1/T1-1"), "worktree": str((place / "T1-1").resolve()),
                     "dirty": False, "contained": True, "offer": True, "reason": None}
    dirty = rows["go-on/r1/T2-1"]
    assert (dirty["contained"], dirty["dirty"], dirty["offer"]) == (True, True, False)
    assert "uncommitted" in dirty["reason"]
    unmerged = rows["go-on/r1/T3-1"]
    assert (unmerged["contained"], unmerged["dirty"], unmerged["offer"]) == (False, False, False)
    assert unmerged["reason"] == f"not contained in {main_of(repo)}"
    bare = rows["go-on/r1/T4-1"]
    assert (bare["worktree"], bare["dirty"], bare["contained"], bare["offer"]) == (None, None, True, True)
    run_row = rows["go-on/r1/run"]
    assert (run_row["kind"], run_row["contained"], run_row["offer"]) == ("run", True, True)
    assert run_row["worktree"] == str((place / "run").resolve())


def test_leftovers_does_not_offer_a_run_branch_that_is_not_merged(go, repo, tmp_path):
    go.start(plan(item("T1", dir=str(repo))))
    leftover_world(tmp_path, repo)
    commit(tmp_path / "wt dir" / "run", "later")  # the run branch moved on: a PR may still be open
    rows = leftovers_by_branch(go("leftovers", "r1", "--in", main_of(repo))[1])
    assert rows["go-on/r1/run"]["kind"] == "run" and rows["go-on/r1/run"]["offer"] is False
    assert rows["go-on/r1/T1-1"]["offer"] is True


def test_leftovers_does_not_offer_the_branch_of_the_main_work_tree(go, repo):
    go.start(plan(item("T1", dir=str(repo))))
    git(repo, "switch", "-q", "-c", "go-on/r1/run")
    row = leftovers_by_branch(go("leftovers", "r1", "--in", "go-on/r1/run")[1])["go-on/r1/run"]
    assert row["contained"] is True and row["offer"] is False and "main work tree" in row["reason"]


def test_leftovers_reports_a_worktree_that_is_gone_from_disk_and_does_not_offer_it(go, repo, tmp_path):
    go.start(plan(item("T1", dir=str(repo))))
    place = leftover_world(tmp_path, repo)
    shutil.rmtree(place / "T1-1")
    row = leftovers_by_branch(go("leftovers", "r1", "--in", main_of(repo))[1])["go-on/r1/T1-1"]
    assert row["worktree"] == str((place / "T1-1").resolve())
    assert (row["dirty"], row["offer"], row["contained"]) == (None, False, True) and "missing" in row["reason"]


def test_leftovers_does_not_offer_a_locked_worktree(go, repo, tmp_path):
    go.start(plan(item("T1", dir=str(repo))))
    place = leftover_world(tmp_path, repo)
    git(repo, "worktree", "lock", str(place / "T1-1"))
    row = leftovers_by_branch(go("leftovers", "r1", "--in", main_of(repo))[1])["go-on/r1/T1-1"]
    assert row["offer"] is False and "locked" in row["reason"]


def test_leftovers_is_read_only(go, repo, tmp_path):
    go.start(plan(item("T1", dir=str(repo))))
    place = leftover_world(tmp_path, repo)
    os.utime(repo / "ok", (1_000_000_000, 1_000_000_000))  # a stale index entry that `git status` would refresh
    os.utime(place / "T1-1" / "one", (1_000_000_000, 1_000_000_000))

    def snapshot():
        files = {str(f.relative_to(repo / ".git")): f.read_bytes() for f in sorted((repo / ".git").rglob("*"))
                 if f.is_file()}
        return (events_file(tmp_path).read_bytes(), git(repo, "for-each-ref"), git(repo, "worktree", "list", "--porcelain"),
                files, sorted(p.name for p in (tmp_path / "state" / "r1").iterdir()))

    before = snapshot()
    assert go("leftovers", "r1", "--in", main_of(repo))[0] == 0
    assert snapshot() == before


def test_leftovers_covers_every_repository_of_the_run_and_skips_items_outside_git(go, repo, tmp_path, plain):
    other = make_repo(tmp_path / "other")
    go.start(plan(item("T1", dir=str(repo)), item("T2", dir=str(other)), item("T3", dir=str(plain)),
                  item("T4", dir=str(repo))))
    git(repo, "branch", "go-on/r1/T1-1")
    git(other, "branch", "go-on/r1/T2-1")
    git(other, "branch", "go-on/other-run/T2-1")  # another run's branch is not listed
    git(other, "branch", "go-on/r1-x/T2-1")  # neither is a run whose name starts the same
    code, out, err = go("leftovers", "r1", "--in", main_of(repo))
    assert code == 0, err
    assert sorted((row["repo"], row["branch"]) for row in out["branches"]) == sorted([
        (str(repo.resolve()), "go-on/r1/T1-1"), (str(other.resolve()), "go-on/r1/T2-1")])


def test_leftovers_resolves_the_ref_in_each_repository(go, repo, tmp_path):
    other = make_repo(tmp_path / "other")
    go.start(plan(item("T1", dir=str(repo)), item("T2", dir=str(other))))
    git(repo, "branch", "go-on/r1/T1-1")
    git(other, "branch", "go-on/r1/T2-1")
    git(other, "branch", "-m", "elsewhere")
    git(repo, "branch", "-m", "elsewhere")
    code, out, _ = go("leftovers", "r1", "--in", "elsewhere")
    assert code == 0 and all(row["contained"] and row["offer"] for row in out["branches"])
    code, out, err = go("leftovers", "r1", "--in", "refs/heads/no-such")
    assert code == 1 and out is None and "refused: --in 'refs/heads/no-such' is not a commit" in err


def test_leftovers_refuses_an_unknown_ref_and_needs_one(go, repo):
    go.start(plan(item("T1", dir=str(repo))))
    code, out, err = go("leftovers", "r1", "--in", "origin/main")
    assert code == 1 and out is None and "not a commit" in err
    code, _, err = go("leftovers", "r1")
    assert code == 2 and "--in" in err


def test_leftovers_with_no_go_on_branch_is_an_empty_list(go, repo, plain):
    go.start(plan(item("T1", dir=str(repo))))
    code, out, _ = go("leftovers", "r1", "--in", main_of(repo))
    assert code == 0 and out["branches"] == []
    go.start(plan(item("T1", dir=str(plain))), name="r2")
    code, out, _ = go("leftovers", "r2", "--in", "anything")
    assert code == 0 and out["branches"] == []


def test_leftovers_of_an_unknown_run_is_refused(go):
    code, _, err = go("leftovers", "nope", "--in", "main")
    assert code == 1 and "no run 'nope'" in err


def dispatch_world(go, tmp_path, *items, name="my repo", **top):
    """A repository (a space in its path) with the run branch, and a run whose items live in it."""
    repo = make_repo(tmp_path / name)
    git(repo, "branch", "go-on/r1/run")
    commit(repo, "later")  # the main branch moves on: dispatch starts from the run branch, not from HEAD
    rows = [{**row, "dir": str(repo) if row["dir"] == PLACEHOLDER else row["dir"]} for row in items or [item("T1")]]
    assert go.start(plan(*rows, **top))[0] == 0
    return repo


def brief_of(tmp_path, attempt="T1@1"):
    return (tmp_path / "state" / "r1" / "briefs" / f"{attempt}.md").read_text(encoding="utf-8")


def place_of(repo, n=1, iid="T1"):
    return (repo.parent / f"{repo.name}-worktrees" / f"go-on-r1-{iid}-{n}").resolve()


def worktree_count(repo):
    return git(repo, "worktree", "list", "--porcelain").count("worktree ")


def branch_exists(repo, branch):
    return subprocess.run(["git", "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}"], cwd=repo,
                          capture_output=True).returncode == 0


def test_dispatch_claims_adds_the_worktree_at_the_run_branch_tip_and_writes_the_brief(go, go_on_mod, tmp_path,
                                                                                       monkeypatch):
    settings = tmp_path / "settings.json"  # a dispatch.<class> setting that differs from the row must not win
    settings.write_text(json.dumps({"version": 1, "dispatch": {"standard": {"model": "m-settings",
                                                                            "effort": "low"}}}), encoding="utf-8")
    monkeypatch.setenv("JSMD_CONFIG", str(settings))
    repo = dispatch_world(go, tmp_path, item("T1", **{"class": "standard", "model": "m-row", "effort": "high"}))
    tip = git(repo, "rev-parse", "go-on/r1/run")
    code, out, err = go("dispatch", "r1", "T1")
    assert code == 0, err
    where = place_of(repo)
    assert out == {"attempt": "T1@1", "item": "T1", "base": tip, "start": tip, "branch": "go-on/r1/T1-1",
                   "worktree": str(where), "setup": None,
                   "brief": str(tmp_path / "state" / "r1" / "briefs" / "T1@1.md"),
                   "fill": ["<goal>", "<done when>", "<spec>", "<decisions>"], "description": "implementer: T1",
                   "kept": None}
    assert git(where, "symbolic-ref", "--short", "HEAD") == "go-on/r1/T1-1" and head(where) == tip
    assert go.states() == {"T1": "running"}
    text = brief_of(tmp_path)
    assert "CLASS:     standard · MODEL: m-row · EFFORT: high" in text and "m-settings" not in text
    assert f"WORKTREE: {where} · BRANCH: go-on/r1/T1-1" in text and f"BASE:      {tip}" in text
    assert "attempt T1@1" in text and "STATUS T1@1 state=" in text and "to the lead, in your final message" in text
    assert "NOTES:     none" in text and "KEPT" not in text and "git switch" not in text and "<only" not in text
    skill = Path(re.search(r"read `(.+?)/SKILL\.md`", text).group(1))  # a `builder` has no Skill tool
    assert skill.is_absolute() and (skill / "SKILL.md").is_file() and (skill / "modes" / "implement.md").is_file()
    left = sorted(f"<{name}>" for name in go_on_mod.SLOT.findall(text))
    assert left == sorted(out["fill"])  # the brief holds no other slot
    code, _, err = go("attach", "r1", "T1@1", "--worker", "implementer: T1", "--worktree", out["worktree"])
    assert code == 0, err


def test_dispatch_model_and_effort_override_the_row_in_the_brief(go, tmp_path):
    repo = dispatch_world(go, tmp_path, item("T1", **{"class": "trivial", "model": "small-model", "effort": "low"}),
                          limits={"attempts": 3})
    trees = worktree_count(repo)
    code, _, err = go("dispatch", "r1", "T1", "--model", "big-model")
    assert code == 1 and err.startswith("refused:") and "pass --change saying why" in err
    assert worktree_count(repo) == trees and go.states() == {"T1": "ready"}
    first = go("dispatch", "r1", "T1")[1]
    assert "MODEL: small-model · EFFORT: low" in brief_of(tmp_path)
    go("attach", "r1", "T1@1", "--worker", "w1", "--worktree", first["worktree"])
    go("fail", "r1", "T1@1", "--reason", "check failed")
    trees = worktree_count(repo)
    code, _, err = go("dispatch", "r1", "T1", "--model", "big-model", "--fresh")
    assert code == 1 and err.startswith("refused:") and "--change" in err
    assert worktree_count(repo) == trees and go.states() == {"T1": "ready"}
    for flag in ("--model", "--effort"):
        code, _, err = go("dispatch", "r1", "T1", flag, " ", "--change", "x", "--fresh")
        assert code == 1 and err.startswith("refused:") and "must not be empty" in err, flag
        assert worktree_count(repo) == trees and go.states() == {"T1": "ready"}
    code, _, err = go("dispatch", "r1", "T1", "--effort", "high", "--fresh")
    assert code == 1 and err.startswith("refused:") and "--change" in err
    assert worktree_count(repo) == trees and go.states() == {"T1": "ready"}
    code, out, err = go("dispatch", "r1", "T1", "--fresh", "--change", "two failed attempts", "--effort", "high")
    assert code == 0, err
    assert "MODEL: small-model · EFFORT: high" in brief_of(tmp_path, "T1@2")  # the row's model stays
    go("attach", "r1", "T1@2", "--worker", "w2", "--worktree", out["worktree"])
    go("fail", "r1", "T1@2", "--reason", "check failed")
    code, out, err = go("dispatch", "r1", "T1", "--fresh", "--change", "the user asked for big-model",
                        "--model", "big-model", "--effort", "high")
    assert code == 0, err
    text = brief_of(tmp_path, "T1@3")
    assert "MODEL: big-model · EFFORT: high" in text and "the user asked for big-model" in text
    row = next(row for row in go("status", "r1")[1]["items"] if row["id"] == "T1")
    saved = json.loads((tmp_path / "state" / "r1" / "plan.json").read_text(encoding="utf-8"))
    assert saved["items"][0]["model"] == "small-model" and saved["items"][0]["effort"] == "low"
    assert row["state"] == "running"


def test_dispatch_places_the_worktree_where_the_git_settings_say(go, tmp_path, monkeypatch):
    settings = tmp_path / "settings.json"
    settings.write_text(json.dumps({"version": 1, "git": {"worktree": {"use": "always", "dir": "../placed/{branch}"}}}),
                        encoding="utf-8")
    monkeypatch.setenv("JSMD_CONFIG", str(settings))
    repo = dispatch_world(go, tmp_path)
    code, out, err = go("dispatch", "r1", "T1")
    assert code == 0, err
    assert out["worktree"] == str((tmp_path / "placed" / "go-on-r1-T1-1").resolve())


@pytest.mark.parametrize("name", ["JSMD_CONFIG", "XDG_CONFIG_HOME"])
def test_dispatch_refuses_a_settings_path_of_a_user_that_does_not_exist(go, tmp_path, monkeypatch, name):
    """SKILLS-71: JSMD_CONFIG gave a traceback, and XDG_CONFIG_HOME a work tree in the default place, without a word."""
    repo = dispatch_world(go, tmp_path)
    monkeypatch.delenv("JSMD_CONFIG")
    monkeypatch.setenv(name, "~nosuchuser_zz/x")
    code, out, err = go("dispatch", "r1", "T1")
    assert (code, out) == (1, None)
    assert err == f"refused: {name}: no home folder for ~nosuchuser_zz/x\n"
    assert go.states()["T1"] == "ready" and worktree_count(repo) == 1


@pytest.mark.parametrize("name, path", [("JSMD_CONFIG", "~/conf/jsmd/config.json"), ("XDG_CONFIG_HOME", "~/conf")])
def test_dispatch_reads_the_settings_under_the_home_folder(go, tmp_path, monkeypatch, name, path):
    """With XDG_CONFIG_HOME the `~` was taken as written, and git.worktree.dir ignored."""
    settings = tmp_path / "conf" / "jsmd" / "config.json"
    settings.parent.mkdir(parents=True)
    settings.write_text(json.dumps({"version": 1, "git": {"worktree": {"use": "always", "dir": "../placed/{branch}"}}}),
                        encoding="utf-8")
    dispatch_world(go, tmp_path)
    monkeypatch.delenv("JSMD_CONFIG")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv(name, path)
    code, out, err = go("dispatch", "r1", "T1")
    assert code == 0, err
    assert out["worktree"] == str((tmp_path / "placed" / "go-on-r1-T1-1").resolve())


def test_dispatch_from_and_base_keep_work_on_a_retry(go, tmp_path):
    repo = dispatch_world(go, tmp_path)
    first = go("dispatch", "r1", "T1")[1]
    commit(Path(first["worktree"]), "work")
    sha = head(Path(first["worktree"]))
    go("fail", "r1", "T1@1", "--reason", "check broke")
    assert "must say what differs" in go("dispatch", "r1", "T1", "--from", sha)[2]
    code, out, err = go("dispatch", "r1", "T1", "--change", "add the missing step", "--from", sha,
                        "--base", first["base"])
    assert code == 0, err
    assert out["attempt"] == "T1@2" and out["branch"] == "go-on/r1/T1-2" and out["base"] == first["base"]
    assert out["start"] == sha and head(Path(out["worktree"])) == sha
    assert out["fill"] == ["<goal>", "<done when>", "<spec>", "<decisions>", "<kept>"]
    text = brief_of(tmp_path, "T1@2")
    assert "KEPT:      <kept>" in text and "NOTES:     This retry changes: add the missing step" in text


def test_a_retry_after_a_rejection_points_to_the_findings(go, tmp_path):
    repo = dispatch_world(go, tmp_path, item("T1", judge="a code review"))
    first = go("dispatch", "r1", "T1")[1]
    go("attach", "r1", "T1@1", "--worker", "w1", "--worktree", first["worktree"])
    commit(Path(first["worktree"]), "work")
    go("check", "r1", "T1@1")
    found = findings(tmp_path)
    go("verdict", "r1", "T1@1", "--fail", "--by", "reviewer", "--findings", found)
    code, out, err = go("dispatch", "r1", "T1", "--change", "fix the findings")
    assert code == 0, err
    assert f"Fix every finding in {found.resolve()}." in brief_of(tmp_path, "T1@2")


def test_dispatch_runs_the_plan_setup_in_the_worktree_and_setup_overrides_it(go, tmp_path):
    repo = dispatch_world(go, tmp_path, item("T1"), item("T2"), worktree_setup="pwd > setup.txt")
    code, out, err = go("dispatch", "r1", "T1")
    assert code == 0 and out["setup"] == "pwd > setup.txt", err
    where = Path(out["worktree"])
    assert Path((where / "setup.txt").read_text(encoding="utf-8").strip()).resolve() == where
    assert not (repo / "setup.txt").exists()
    code, out, err = go("dispatch", "r1", "T2", "--setup", "touch other.txt")
    assert code == 0 and out["setup"] == "touch other.txt", err
    assert (Path(out["worktree"]) / "other.txt").exists() and not (Path(out["worktree"]) / "setup.txt").exists()


def test_a_failing_setup_undoes_the_dispatch_and_releases_the_attempt(go, tmp_path):
    repo = dispatch_world(go, tmp_path, worktree_setup="echo half installed; exit 3", limits={"attempts": 1})
    code, out, err = go("dispatch", "r1", "T1")
    assert code == 1 and out is None
    assert err.startswith("failed: dispatch of T1@1: the setup failed (exit 3: half installed)")
    assert "the attempt was released" in err
    assert not place_of(repo).exists() and worktree_count(repo) == 1 and not branch_exists(repo, "go-on/r1/T1-1")
    status = go("status", "r1")[1]
    assert status["items"][0]["state"] == "ready" and status["used"]["breaker"] == 0
    release = json.loads(events_file(tmp_path).read_text(encoding="utf-8").splitlines()[-1])
    assert release["event"] == "release" and "half installed" in release["reason"]
    code, out, err = go("dispatch", "r1", "T1", "--setup", "true")  # attempts is 1: the release spent none
    assert code == 0 and out["attempt"] == "T1@2", err


def test_a_branch_that_got_a_commit_before_the_failure_is_kept(go, tmp_path):
    repo = dispatch_world(go, tmp_path, worktree_setup="git commit -q --allow-empty -m setup && exit 4")
    code, _, err = go("dispatch", "r1", "T1")
    assert code == 1 and "kept: the branch go-on/r1/T1-1 (it has commits)" in err and "released" in err
    assert branch_exists(repo, "go-on/r1/T1-1") and not place_of(repo).exists()
    assert go.states() == {"T1": "ready"}


def test_a_release_that_fails_prints_a_command_safe_to_paste(go, go_on_mod, tmp_path, monkeypatch, capsys):
    repo = dispatch_world(go, tmp_path, worktree_setup="echo 'bad `touch tick` $(touch pwned)'; exit 3")
    real = go_on_mod.change

    def change(run, the_plan, args, now, **options):
        if args.command == "release":
            raise go_on_mod.Refused("the disk is full")
        return real(run, the_plan, args, now, **options)

    monkeypatch.setattr(go_on_mod, "change", change)
    state = tmp_path / "state"
    code = go_on_mod.main(["--dir", str(state), "--now", T0.isoformat(), "dispatch", "r1", "T1"])
    err = capsys.readouterr().err
    assert code == 1 and "the attempt may still be reserved" in err and "was released" not in err
    assert "Releasing it failed too (the disk is full)" in err
    command = err.split("Release it with: ", 1)[1].strip()
    words = shlex.split(command)
    assert words[:7] == [sys.executable, str(Path(go_on_mod.__file__).resolve()), "--dir", str(state), "release",
                         "r1", "T1@1"]
    reason = words[8]
    assert words[7] == "--reason" and len(words) == 9 and len(reason) <= 300
    assert "`touch tick`" in reason and "$(touch pwned)" in reason and "\n" not in reason
    assert not place_of(repo).exists() and not branch_exists(repo, "go-on/r1/T1-1")
    assert go.states() == {"T1": "running"}  # still reserved, as the message says
    pasted = subprocess.run(["sh", "-c", command], cwd=tmp_path, capture_output=True, text=True)
    assert not (tmp_path / "pwned").exists() and not (tmp_path / "tick").exists()
    assert pasted.returncode == 0, pasted.stderr
    assert go.states() == {"T1": "ready"}


@pytest.mark.parametrize("case", ["unknown item", "no run branch", "branch taken", "path taken", "path listed",
                                  "unreadable notes", "worktree outside git", "bad from"])
def test_a_refusal_before_the_claim_writes_nothing(go, tmp_path, plain, case):
    repo = dispatch_world(go, tmp_path, item("T1"), item("P1", dir=str(plain)))
    if case == "worktree outside git":
        args, error = ["P1", "--worktree", tmp_path / "elsewhere"], "--worktree needs an item in git"
    elif case == "bad from":
        args, error = ["T1", "--from", "no-such-ref"], "--from 'no-such-ref' is not a commit"
    elif case == "unknown item":
        args, error = ["T9"], "no item 'T9'"
    elif case == "no run branch":
        git(repo, "branch", "-D", "go-on/r1/run")
        args, error = ["T1"], "no branch go-on/r1/run"
    elif case == "branch taken":
        git(repo, "branch", "go-on/r1/T1-1")
        args, error = ["T1"], "branch go-on/r1/T1-1 already exists"
    elif case == "path taken":
        place_of(repo).mkdir(parents=True)
        (place_of(repo) / "keep.txt").write_text("mine\n", encoding="utf-8")
        args, error = ["T1"], f"the work tree path {place_of(repo)} is taken"
    elif case == "path listed":
        git(repo, "worktree", "add", "-q", "--detach", str(tmp_path / "listed"))
        shutil.rmtree(tmp_path / "listed")  # gone from disk, still in git's list
        args, error = ["T1", "--worktree", tmp_path / "listed"], "is taken"
    else:
        args, error = ["T1", "--notes", tmp_path / "no such notes.md"], "cannot read the run notes"
    before = events_file(tmp_path).read_bytes()
    trees = worktree_count(repo)
    code, out, err = go("dispatch", "r1", *args)
    assert code == 1 and out is None and err.startswith("refused: ") and error in err
    assert events_file(tmp_path).read_bytes() == before and worktree_count(repo) == trees
    assert not (tmp_path / "state" / "r1" / "briefs").exists()


def test_no_free_slot_leaves_no_worktree(go, tmp_path):
    repo = dispatch_world(go, tmp_path, item("T1"), item("T2"), limits={"parallel": 1})
    assert go("dispatch", "r1", "T1")[0] == 0
    code, _, err = go("dispatch", "r1", "T2")
    assert code == 1 and "no free slot" in err
    assert not place_of(repo, iid="T2").exists() and not branch_exists(repo, "go-on/r1/T2-1")
    assert worktree_count(repo) == 2


def test_dispatch_includes_the_run_notes_and_notes_overrides_them(go, tmp_path):
    dispatch_world(go, tmp_path, item("T1"), item("T2"))
    (tmp_path / "state" / "r1" / "notes.md").write_text("No tracker issue.\nGuide: docs/style.md\n", encoding="utf-8")
    go("dispatch", "r1", "T1")
    assert "Run notes" in brief_of(tmp_path) and "No tracker issue.\nGuide: docs/style.md\n" in brief_of(tmp_path)
    other = tmp_path / "run notes" / "other.md"
    other.parent.mkdir()
    other.write_text("Only this one.\n", encoding="utf-8")
    code, _, err = go("dispatch", "r1", "T2", "--notes", other)
    assert code == 0, err
    text = brief_of(tmp_path, "T2@1")
    assert f"Run notes ({other}):\nOnly this one." in text and "No tracker issue." not in text


def test_dispatch_outside_git_claims_and_writes_the_brief_only(go, plain, tmp_path):
    go.start(plan(item("P1", dir=str(plain)), worktree_setup="touch setup-ran"))
    code, out, err = go("dispatch", "r1", "P1")
    assert code == 0, err
    assert out["worktree"] is None and out["branch"] is None and out["base"] is None and out["setup"] is None
    assert not (plain / "setup-ran").exists() and go.states() == {"P1": "running"}
    text = brief_of(tmp_path, "P1@1")
    assert f"WORKTREE: {plain.resolve()} · BRANCH: none" in text and "BASE:      none" in text


@pytest.mark.parametrize("session", [False, True])
def test_the_brief_names_the_folder_the_check_runs_in_below_the_top(go, tmp_path, session):
    repo = make_repo(tmp_path / "mono")
    (repo / "apps" / "web app").mkdir(parents=True)
    commit(repo, "apps/web app/keep")
    git(repo, "branch", "go-on/r1/run")
    go.start(plan(item("T1", dir=str(repo / "apps" / "web app"), check="test -f built.txt"), item("T2", dir=str(repo))))
    out = go("dispatch", "r1", "T1", *(["--no-worktree"] if session else []))[1]
    text = brief_of(tmp_path)
    assert ("CHECK:     test -f built.txt; the lead runs it in the folder `apps/web app` of your worktree, not at its "
            "top, after you report done.") in text
    go("dispatch", "r1", "T2")
    assert "CHECK:     true; the lead runs it in your worktree after you report done." in brief_of(tmp_path, "T2@1")
    if not session:  # a worker that follows the brief passes
        side = Path(out["worktree"])
        go("attach", "r1", "T1@1", "--worker", "w1", "--worktree", side)
        commit(side, "apps/web app/built.txt")
        assert go("check", "r1", "T1@1")[1]["pass"] is True


@pytest.mark.parametrize("minutes, seconds", [(1, 600), (30, 1800)])
def test_git_worktree_add_gets_the_setup_time_or_the_attempt_minutes(go, go_on_mod, tmp_path, monkeypatch, minutes,
                                                                     seconds):
    dispatch_world(go, tmp_path, limits={"attempt_minutes": minutes})
    side, waits, real = place_of(tmp_path / "my repo"), {}, subprocess.Popen.communicate

    def communicate(self, *args, timeout=None, **options):
        waits[" ".join(map(str, self.args[1:3]))] = timeout
        return real(self, *args, timeout=timeout, **options)

    monkeypatch.setattr(go_on_mod.subprocess.Popen, "communicate", communicate)
    command = ["--dir", str(tmp_path / "state"), "--now", T0.isoformat()]
    assert go_on_mod.main([*command, "dispatch", "r1", "T1"]) == 0
    assert waits.pop("worktree add") == seconds
    go("attach", "r1", "T1@1", "--worker", "w1", "--worktree", side)
    commit(side, "work.py")
    go("check", "r1", "T1@1")
    assert go_on_mod.main([*command, "mutate", "r1", "T1@1"]) == 0
    assert waits["worktree add"] == seconds


@pytest.mark.skipif(os.name != "posix", reason="process groups")
def test_a_worktree_add_past_its_limit_says_the_limit_and_is_undone(go, go_on_mod, tmp_path, monkeypatch, capsys):
    repo = dispatch_world(go, tmp_path)
    slow_post_checkout(repo, tmp_path / "hook.pid")
    monkeypatch.setattr(go_on_mod, "checkout_seconds", lambda the_plan: 1)
    code = go_on_mod.main(["--dir", str(tmp_path / "state"), "--now", T0.isoformat(), "dispatch", "r1", "T1"])
    err = capsys.readouterr().err
    assert code == 1 and "the work tree failed (git worktree had no end in 1 seconds)" in err and "released" in err
    assert worktree_count(repo) == 1 and not place_of(repo).exists() and go.states() == {"T1": "ready"}


def test_dispatch_without_a_worktree_briefs_the_session_to_make_its_branch(go, go_on_mod, tmp_path):
    repo = dispatch_world(go, tmp_path, worktree_setup="make deps")
    tip = git(repo, "rev-parse", "go-on/r1/run")
    code, out, err = go("dispatch", "r1", "T1", "--no-worktree")
    assert code == 0, err
    assert out["worktree"] is None and out["setup"] is None and out["branch"] == "go-on/r1/T1-1"
    assert worktree_count(repo) == 1 and not branch_exists(repo, "go-on/r1/T1-1")
    text = brief_of(tmp_path)
    assert text.startswith(f"First run `git switch -c go-on/r1/T1-1 {tip}`.\nThen run `make deps` in your worktree.\n")
    assert out["fill"] == ["<goal>", "<done when>", "<spec>", "<decisions>", "<reply>"]
    assert sorted(f"<{name}>" for name in go_on_mod.SLOT.findall(text)) == sorted(out["fill"])


def test_an_old_plan_without_worktree_setup_still_dispatches(go, tmp_path):
    repo = dispatch_world(go, tmp_path)
    path = tmp_path / "state" / "r1" / "plan.json"
    saved = json.loads(path.read_text(encoding="utf-8"))
    del saved["worktree_setup"]
    path.write_text(json.dumps(saved), encoding="utf-8")
    code, out, err = go("dispatch", "r1", "T1")
    assert code == 0 and out["setup"] is None, err
    assert go.states() == {"T1": "running"}


# plan --tickets

TEMPLATE = Path(__file__).resolve().parents[1] / "skills" / "jsmd" / "templates" / "ticket.md"


def write_ticket(folder, name, number, title, status="todo", check=None, blockers=(), touches=()):
    """A ticket file in the shape of templates/ticket.md."""
    folder.mkdir(exist_ok=True)
    text = f"# Ticket {number}: {title}\n\nStatus: {status}\nSpec: docs/spec.md\n\n## Goal\nA visible result.\n\n"
    text += "## Blocked by\n" + "".join(f"- {blocker}\n" for blocker in blockers) + "\n"
    text += "## Starting state\nA clean checkout.\n\n"
    if touches:
        text += "## Touches\n" + "".join(f"- {line}\n" for line in touches) + "\n"
    text += "## Acceptance criteria\n- [ ] Given a, when b, then c.\n"
    if check is not None:
        text += f"\nCheck: {check}\n"
    (folder / name).write_text(text, encoding="utf-8")


@pytest.fixture
def tickets(tmp_path):
    folder = tmp_path / "tickets"
    write_ticket(folder, "01-schema.md", "01", "Add the schema", check="python3 -m pytest -q tests/test_schema.py")
    write_ticket(folder, "02-api.md", "02", "Expose the API", blockers=["01"])
    write_ticket(folder, "03-ui.md", "03", "Build the screen", check="test -f ui.txt", blockers=["#02", "OPS-9"])
    write_ticket(folder, "00-setup.md", "00", "Set up the repo", status="done", check="true")
    return folder


def test_plan_drafts_the_items_of_a_tickets_folder(go, tickets):
    (tickets / "README.md").write_text("# Tickets\n\nThe index.\n", encoding="utf-8")
    code, out, _ = go("plan", "--tickets", tickets)
    assert code == 0
    assert out["items"] == [
        {"id": "01-schema", "title": "Add the schema", "check": "python3 -m pytest -q tests/test_schema.py",
         "after": []},
        {"id": "02-api", "title": "Expose the API", "check": None, "after": ["01-schema"]},
        {"id": "03-ui", "title": "Build the screen", "check": "test -f ui.txt", "after": ["02-api"]},
    ]
    assert out["missing_check"] == ["02-api"]
    assert out["skipped"] == [{"id": "00-setup", "reason": "Status: done"}]
    assert out["unresolved_blockers"] == {
        "03-ui": [{"blocker": "OPS-9", "reason": "names no ticket in the folder"}]}
    assert out["ignored"] == [{"file": "README.md", "reason": "no 'Status:' line"}]
    assert out["blocker_conditions"] == {} and out["suggestions"] == {}
    assert set(out) == {"items", "missing_check", "checks_to_confirm", "skipped", "unresolved_blockers",
                        "blocker_conditions", "ignored", "suggestions"}


def test_plan_invents_nothing_and_writes_nothing(go, tickets, tmp_path):
    before = sorted(path.name for path in tickets.iterdir())
    code, out, _ = go("plan", "--tickets", tickets)
    assert code == 0 and all(set(row) == {"id", "title", "check", "after"} for row in out["items"])
    assert sorted(path.name for path in tickets.iterdir()) == before
    assert not (tmp_path / "state").exists()


def test_plan_items_pass_the_plan_check_once_given_a_dir_and_a_check(go, tickets, plain):
    items = go("plan", "--tickets", tickets)[1]["items"]
    rows = [{**row, "dir": str(plain), "check": row["check"] or "true"} for row in items]
    the_plan = {"goal": "ship the tickets", "items": rows, "limits": {"max_minutes": 60}}
    code, out, err = go.start(the_plan)
    assert code == 0, err
    assert out["ready"] == ["01-schema"]
    assert go.states() == {"01-schema": "ready", "02-api": "waiting", "03-ui": "waiting"}


def test_plan_start_refuses_an_item_whose_check_is_still_missing(go, tickets, plain):
    items = go("plan", "--tickets", tickets)[1]["items"]
    rows = [{**row, "dir": str(plain)} for row in items]
    code, _, err = go.start({"goal": "g", "items": rows, "limits": {"max_minutes": 60}})
    assert code == 1 and "item 02-api: check is required" in err


def test_plan_only_keeps_the_named_ids(go, tickets):
    code, out, _ = go("plan", "--tickets", tickets, "--only", "01-schema", "02-api")
    assert code == 0 and [row["id"] for row in out["items"]] == ["01-schema", "02-api"]
    assert out["items"][1]["after"] == ["01-schema"] and out["skipped"] == []
    code, out, _ = go("plan", "--tickets", tickets, "--only", "03-ui")
    assert out["items"][0]["after"] == []
    assert out["unresolved_blockers"]["03-ui"] == [
        {"blocker": "#02", "reason": "02-api is left out by --only"},
        {"blocker": "OPS-9", "reason": "names no ticket in the folder"}]
    code, out, _ = go("plan", "--tickets", tickets, "--only", "00-setup")
    assert out["items"] == [] and out["skipped"] == [{"id": "00-setup", "reason": "Status: done"}]


def test_plan_only_refuses_an_id_that_matches_no_ticket(go, tickets):
    (tickets / "README.md").write_text("# Tickets\n", encoding="utf-8")
    for bad in ("09-missing", "README"):
        code, out, err = go("plan", "--tickets", tickets, "--only", "01-schema", bad)
        assert code == 1 and out is None and f"--only names no ticket: {bad}" in err


def test_plan_of_an_empty_folder_is_empty_and_a_missing_one_is_refused(go, tmp_path):
    (tmp_path / "none").mkdir()
    code, out, _ = go("plan", "--tickets", tmp_path / "none")
    assert code == 0 and out == {"items": [], "missing_check": [], "checks_to_confirm": [], "skipped": [],
                                 "unresolved_blockers": {}, "blocker_conditions": {}, "ignored": [],
                                 "suggestions": {}}
    code, out, err = go("plan", "--tickets", tmp_path / "absent")
    assert code == 1 and out is None and "no such tickets folder" in err
    (tmp_path / "file.md").write_text("# Ticket 1: x\n\nStatus: todo\n", encoding="utf-8")
    assert go("plan", "--tickets", tmp_path / "file.md")[0] == 1


def test_plan_lists_the_files_it_does_not_read_as_tickets(go, tickets):
    (tickets / "notes.md").write_text("# Notes\n\nStatus is fine.\n", encoding="utf-8")
    (tickets / "empty.md").write_text("", encoding="utf-8")
    (tickets / "binary.md").write_bytes(b"# T\n\nStatus: todo\n\xff\xfe\n")
    (tickets / "untitled.md").write_text("# Ticket 7:\n\nStatus: todo\n", encoding="utf-8")
    (tickets / "image.png").write_bytes(b"\x89PNG")
    (tickets / ".hidden.md").write_text("# Ticket 8: h\n\nStatus: todo\n", encoding="utf-8")
    (tickets / "sub").mkdir()
    code, out, _ = go("plan", "--tickets", tickets)
    assert code == 0 and [row["id"] for row in out["items"]] == ["01-schema", "02-api", "03-ui"]
    assert out["ignored"] == [{"file": "binary.md", "reason": "not readable as UTF-8 text"},
                              {"file": "empty.md", "reason": "no '# ' heading"},
                              {"file": "notes.md", "reason": "no 'Status:' line"},
                              {"file": "untitled.md", "reason": "the heading has no title"}]


def test_plan_keeps_non_ascii_titles_and_makes_the_id_branch_safe(go, tmp_path, plain):
    folder = tmp_path / "t"
    write_ticket(folder, "01-ação rápida.md", "01", "Ação rápida: exportação para café", check="true")
    write_ticket(folder, "02_Fix..the  bug (v2).md", "02", "日本語のタイトル", check="true", blockers=["01-ação rápida"])
    code, out, _ = go("plan", "--tickets", folder)
    assert code == 0
    assert [row["id"] for row in out["items"]] == ["01-acao-rapida", "02_Fix.the-bug-v2"]
    assert [row["title"] for row in out["items"]] == ["Ação rápida: exportação para café", "日本語のタイトル"]
    assert out["items"][1]["after"] == ["01-acao-rapida"]
    rows = [{**row, "dir": str(plain)} for row in out["items"]]
    assert go.start({"goal": "g", "items": rows, "limits": {"max_minutes": 60}})[0] == 0


def test_plan_refuses_two_files_with_one_id_and_the_reserved_id(go, tmp_path):
    folder = tmp_path / "t"
    write_ticket(folder, "a b.md", "1", "one")
    write_ticket(folder, "a-b.md", "2", "two")
    code, _, err = go("plan", "--tickets", folder)
    assert code == 1 and "id 'a-b' comes from a b.md, a-b.md" in err
    (folder / "a b.md").unlink()
    (folder / "a-b.md").rename(folder / "final.md")
    assert "final is reserved" in go("plan", "--tickets", folder)[2]


def test_plan_treats_only_status_todo_as_to_do(go, tmp_path):
    folder = tmp_path / "t"
    statuses = ["TODO", " to  do ", "in progress", "cancelled", "", "<todo | in progress | done>"]
    for number, status in enumerate(statuses):
        write_ticket(folder, f"{number}-t.md", str(number), f"t{number}", status=status, check="true")
    (folder / "6-t.md").write_text("# Ticket 6: two\n\nStatus: todo\nStatus: done\n", encoding="utf-8")
    code, out, _ = go("plan", "--tickets", folder)
    assert [row["id"] for row in out["items"]] == ["0-t"]
    assert out["skipped"] == [{"id": "1-t", "reason": "Status: to do"},
                              {"id": "2-t", "reason": "Status: in progress"},
                              {"id": "3-t", "reason": "Status: cancelled"},
                              {"id": "4-t", "reason": "Status: (empty)"},
                              {"id": "5-t", "reason": "Status: <todo | in progress | done>"},
                              {"id": "6-t", "reason": "more than one Status: line"}]


def test_plan_reads_the_check_line_strictly(go, tmp_path):
    folder = tmp_path / "t"
    cases = {"a": "make test", "b": "`make test`", "c": "<a shell command that fails until this ticket is done>",
             "d": "", "e": "`a` && `b`", "f": "test -n \"$(date)\"  "}
    for name, check in cases.items():
        write_ticket(folder, f"{name}.md", name, name, check=check)
    write_ticket(folder, "g.md", "g", "g")
    (folder / "g.md").write_text((folder / "g.md").read_text() + "\n```\nCheck: not this\n```\n\nCheck: one\nCheck: two\n")
    write_ticket(folder, "h.md", "h", "h")
    (folder / "h.md").write_text((folder / "h.md").read_text() + "\n    Check: indented\nThe Check: in prose.\n"
                                 "```sh\nCheck: fenced\n```\n")
    out = go("plan", "--tickets", folder)[1]
    checks = {row["id"]: row["check"] for row in out["items"]}
    assert checks == {"a": "make test", "b": "make test", "c": None, "d": None, "e": "`a` && `b`",
                      "f": 'test -n "$(date)"', "g": None, "h": None}
    assert out["missing_check"] == ["c", "d", "g", "h"]


def test_plan_resolves_blockers_by_number_or_id_only(go, tmp_path):
    folder = tmp_path / "t"
    write_ticket(folder, "01-a.md", "01", "a", check="true")
    write_ticket(folder, "02-b.md", "2", "b", check="true", blockers=["01", "1", "#1", "01-a"])
    write_ticket(folder, "03-c.md", "03", "c", check="true", blockers=["02", "02 deployed to prod, checked by `x`",
                                                                         "03", "https://tracker.example/issues/4", "9"])
    write_ticket(folder, "04-d.md", "04", "d", check="true", status="in progress")
    write_ticket(folder, "05-e.md", "05", "e", check="true", blockers=["04"])
    write_ticket(folder, "06-f.md", "05", "f", check="true", blockers=["5"])
    write_ticket(folder, "07-g.md", "07", "g", check="true", status="done")
    (folder / "08-h.md").write_text("# Ticket 8: h\n\nStatus: todo\n\n## Blocked by\nnone\n- 07\n\n## Notes\n- 01\n"
                                    "* 02\n", encoding="utf-8")
    out = go("plan", "--tickets", folder)[1]
    after = {row["id"]: row["after"] for row in out["items"]}
    assert after == {"01-a": [], "02-b": ["01-a"], "03-c": ["02-b"], "05-e": [], "06-f": [], "08-h": []}
    assert out["unresolved_blockers"] == {
        "03-c": [{"blocker": "03", "reason": "is the ticket itself"},
                 {"blocker": "https://tracker.example/issues/4", "reason": "names no ticket in the folder"},
                 {"blocker": "9", "reason": "names no ticket in the folder"}],
        "05-e": [{"blocker": "04", "reason": "04-d is Status: in progress, not done"}],
        "06-f": [{"blocker": "5", "reason": "matches 05-e, 06-f"}]}
    assert out["blocker_conditions"] == {"03-c": [{
        "blocker": "02 deployed to prod, checked by `x`", "ticket": "02-b",
        "reason": "in after; the merge of 02-b alone does not meet the rest of the line"}]}


def test_plan_help_and_a_missing_folder_argument(run_script):
    result = run_script("go_on.py", "--help")
    assert "plan --tickets DIR [--only ID ...]" in result.stdout and "Tickets: `plan` reads" in result.stdout
    assert run_script("go_on.py", "plan", "--help").returncode == 0
    assert run_script("go_on.py", "plan").returncode == 2


def test_the_ticket_template_is_read_by_the_plan(go_on_mod):
    found = go_on_mod.read_ticket(TEMPLATE.read_text(encoding="utf-8"))
    assert found["title"] == "<short title>" and found["number"] == "<NN>"
    assert found["status"] == ["<todo | in progress | done>"]
    assert found["check"] == ["<a shell command that fails until this ticket is done>"]
    assert go_on_mod.ticket_command(found["check"]) is None
    assert len(found["blockers"]) == 2 and found["blockers"][1].startswith("<ticket number> deployed to")
    assert "for a parent, one bullet per child" in found["blockers"][0]
    assert go_on_mod.ticket_suggestion(found) is None  # the template's placeholders suggest nothing
    template = TEMPLATE.read_text(encoding="utf-8")
    for field in ("Parent: <", "Model: <", "Effort: <"):
        line = next(line for line in template.splitlines() if line.startswith(field))
        assert line.endswith(", or none>") and line.count("<") == line.count(">") == 1, line
    touches = template.split("## Touches\n")[1].split("\n## ")[0]
    assert "- [NEW|MODIFY|DELETE] <path>: <short reason" in touches and "only when the path is ambiguous or shared" in touches
    criteria = " ".join(template.split("## Acceptance criteria\n")[1].split())
    assert "the observation or result that decides it" in criteria and "for the reason it states" in criteria


def test_plan_reports_a_ticket_model_and_effort_as_a_suggestion(go, tmp_path):
    folder = tmp_path / "t"
    write_ticket(folder, "01-leaf.md", "01", "leaf", check="true")
    write_ticket(folder, "02-half.md", "02", "half", check="true")
    write_ticket(folder, "03-twice.md", "03", "twice", check="true")
    write_ticket(folder, "04-none.md", "04", "none", check="true")
    write_ticket(folder, "05-copy.md", "05", "copy", check="true")
    lines = {"01-leaf.md": "Model: small-model\nEffort: low\n", "02-half.md": "Effort: medium\n",
             "03-twice.md": "Model: a\nModel: b\n", "04-none.md": "Model: none\nEffort: None\n"}
    template = TEMPLATE.read_text(encoding="utf-8")
    lines["05-copy.md"] = "".join(line + "\n" for line in template.splitlines()
                                  if line.startswith(("Parent:", "Model:", "Effort:")))
    for name, extra in lines.items():
        path = folder / name
        path.write_text(path.read_text(encoding="utf-8").replace("Spec: docs/spec.md\n",
                                                                 "Spec: docs/spec.md\n" + extra), encoding="utf-8")
    code, out, _ = go("plan", "--tickets", folder)
    assert code == 0
    assert out["suggestions"] == {"01-leaf": {"model": "small-model", "effort": "low"},
                                  "02-half": {"model": None, "effort": "medium"}}
    assert all(set(row) == {"id", "title", "check", "after"} for row in out["items"])  # never a row value


def test_a_ticket_tree_runs_leaves_together_and_the_parent_after_them(go, tmp_path, plain):
    folder = tmp_path / "tree"
    write_ticket(folder, "01-parent.md", "01", "wire the parts", check="true", blockers=["02", "03"])
    write_ticket(folder, "02-left.md", "02", "left leaf", check="true")
    write_ticket(folder, "03-right.md", "03", "right leaf", check="true")
    fields = {"01-parent.md": "Parent: none\nModel: none\nEffort: none\n",
              "02-left.md": "Parent: 01\nModel: small-model\nEffort: low\n",
              "03-right.md": "Parent: 01\nModel: small-model\nEffort: medium\n"}
    for name, extra in fields.items():
        path = folder / name
        path.write_text(path.read_text(encoding="utf-8").replace("Spec: docs/spec.md\n",
                                                                 "Spec: docs/spec.md\n" + extra), encoding="utf-8")
    plan = go("plan", "--tickets", folder)[1]
    assert plan["suggestions"] == {"02-left": {"model": "small-model", "effort": "low"},
                                   "03-right": {"model": "small-model", "effort": "medium"}}
    items = plan["items"]
    assert {row["id"]: row["after"] for row in items}["01-parent"] == ["02-left", "03-right"]
    rows = [{**row, "dir": str(plain)} for row in items]
    assert go.start({"goal": "g", "items": rows, "limits": {"max_minutes": 60, "parallel": 2}})[0] == 0
    out = go("next", "r1")[1]
    assert sorted(out["ready"]) == ["02-left", "03-right"] and out["slots"] == 2
    for leaf in ("02-left", "03-right"):
        assert go("claim", "r1", leaf)[0] == 0
    assert go.states()["01-parent"] == "waiting"
    go("attach", "r1", "02-left@1", "--worker", "w-left")
    go("check", "r1", "02-left@1", "--cwd", plain)
    assert go.states()["01-parent"] == "waiting"  # one child done is not enough
    go("attach", "r1", "03-right@1", "--worker", "w-right")
    go("check", "r1", "03-right@1", "--cwd", plain)
    assert go.states()["01-parent"] == "waiting"  # the leaves' level is not checked yet
    go("note", "r1", "--text", "dependency level 0 on track at abc123")
    assert go.states()["01-parent"] == "ready"


def test_a_ticket_plans_the_same_with_or_without_touches(go, tmp_path):
    shapes = {}
    with_touches = {"01": ["[MODIFY] 01: x", "[NEW] 02"], "02": ["[DELETE] 01"], "03": ["[MODIFY] 02: shared"]}
    for name, touches in (("bare", {}), ("touches", with_touches)):
        folder = tmp_path / name
        write_ticket(folder, "01-a.md", "01", "a", check="true", touches=touches.get("01", ()))
        write_ticket(folder, "02-b.md", "02", "b", check="true", blockers=["01"], touches=touches.get("02", ()))
        write_ticket(folder, "03-c.md", "03", "c", touches=touches.get("03", ()))
        out = go("plan", "--tickets", folder)[1]
        shapes[name] = {key: out.get(key) for key in ("items", "unresolved_blockers", "missing_check")}
    assert shapes["bare"] == shapes["touches"]
    assert {row["id"]: row["after"] for row in shapes["touches"]["items"]}["03-c"] == []


# Findings of the v0.6.0 review

MODE = Path(__file__).resolve().parents[1] / "skills" / "jsmd" / "modes" / "go-on.md"


def test_plan_lists_each_check_taken_from_a_ticket_file_for_the_user_to_see(go, tickets):
    out = go("plan", "--tickets", tickets)[1]
    assert out["checks_to_confirm"] == [{"id": "01-schema", "file": "01-schema.md"},
                                        {"id": "03-ui", "file": "03-ui.md"}]
    out = go("plan", "--tickets", tickets, "--only", "02-api")[1]
    assert out["checks_to_confirm"] == [] and out["missing_check"] == ["02-api"]


def test_the_mode_names_every_list_the_lead_must_act_on(go, tickets):
    text = MODE.read_text(encoding="utf-8")
    out = go("plan", "--tickets", tickets)[1]
    for key in ("missing_check", "checks_to_confirm", "unresolved_blockers", "blocker_conditions", "suggestions"):
        assert key in out and f"`{key}`" in text, key
    terms = (MODE.parent.parent / "templates" / "go-on-terms.md").read_text(encoding="utf-8")
    assert "§ Retries" in text and "`--fresh`" in terms.split("## Retries")[1]


def test_a_blocker_written_as_the_template_teaches_resolves_to_its_ticket(go, tmp_path):
    folder = tmp_path / "t"
    write_ticket(folder, "01-a.md", "01", "a", check="true", status="done")
    write_ticket(folder, "02-b.md", "02", "b", check="true")
    write_ticket(folder, "03-c.md", "03", "c", check="true", blockers=[
        "02 deployed to staging, checked by `curl -sf https://staging.example/health`",
        "01-a, deployed to prod", "the 02 API is stable", "9 deployed to prod", "03 deployed to prod"])
    out = go("plan", "--tickets", folder)[1]
    assert {row["id"]: row["after"] for row in out["items"]} == {"02-b": [], "03-c": ["02-b"]}
    conditions = out["blocker_conditions"]["03-c"]
    assert [(c["blocker"], c["ticket"]) for c in conditions] == [
        ("02 deployed to staging, checked by `curl -sf https://staging.example/health`", "02-b"),
        ("01-a, deployed to prod", "01-a")]
    assert "02-b" in conditions[0]["reason"] and "merge" in conditions[0]["reason"]
    assert "done" in conditions[1]["reason"]
    unresolved = {u["blocker"]: u["reason"] for u in out["unresolved_blockers"]["03-c"]}
    assert unresolved == {"the 02 API is stable": "does not start with a ticket number or id of the folder",
                          "9 deployed to prod": "does not start with a ticket number or id of the folder",
                          "03 deployed to prod": "is the ticket itself"}
    assert all(u["reason"] != "names no ticket in the folder" for u in out["unresolved_blockers"]["03-c"])


def test_prose_that_starts_with_a_number_or_id_is_asked_about_not_taken_as_a_ticket(go, tmp_path):
    folder = tmp_path / "t"
    write_ticket(folder, "01-a.md", "01", "a", check="true")
    write_ticket(folder, "02-b.md", "02", "b", check="true")
    lines = ["2 weeks of soak on staging", "#2: smoke test green", "01-a reviewed by ops", "02, then a sign-off",
             "2 Deployed to staging"]
    write_ticket(folder, "03-c.md", "03", "c", check="true", blockers=lines)
    out = go("plan", "--tickets", folder)[1]
    assert {row["id"]: row["after"] for row in out["items"]}["03-c"] == ["02-b"]  # only the deployed-to form
    assert [c["blocker"] for c in out["blocker_conditions"]["03-c"]] == ["2 Deployed to staging"]
    unresolved = {u["blocker"]: u["reason"] for u in out["unresolved_blockers"]["03-c"]}
    form = "which looks like a ticket, but is not the form `<NN> deployed to <env>, ...`"
    assert unresolved == {"2 weeks of soak on staging": f"starts with '2', {form}",
                          "#2: smoke test green": f"starts with '#2', {form}",
                          "01-a reviewed by ops": f"starts with '01-a', {form}",
                          "02, then a sign-off": f"starts with '02', {form}"}


def kept_world(go, tmp_path, check="true"):
    """A run whose T1@1 passed its check and was rejected by its reviewer."""
    repo = dispatch_world(go, tmp_path, item("T1", check=check, judge="a code review"))
    first = go("dispatch", "r1", "T1")[1]
    go("attach", "r1", "T1@1", "--worker", "w1", "--worktree", first["worktree"])
    commit(Path(first["worktree"]), "work")
    go("check", "r1", "T1@1")
    go("verdict", "r1", "T1@1", "--fail", "--by", "reviewer", "--findings", findings(tmp_path))
    return repo, first, head(Path(first["worktree"]))


def test_a_retry_after_a_rejection_keeps_the_reviewed_work(go, tmp_path):
    repo, first, sha = kept_world(go, tmp_path)
    code, out, err = go("dispatch", "r1", "T1", "--change", "fix the findings")
    assert code == 0, err
    assert (out["start"], out["base"], out["kept"]) == (sha, first["base"], "T1@1")
    assert head(Path(out["worktree"])) == sha and "<kept>" in out["fill"]
    assert "KEPT:      <kept>" in brief_of(tmp_path, "T1@2")
    go("release", "r1", "T1@2", "--reason", "worker lost")  # a release in between keeps nothing of its own
    code, out, err = go("dispatch", "r1", "T1", "--change", "again")
    assert code == 0 and (out["start"], out["kept"]) == (sha, "T1@1"), err


def test_a_kept_retry_that_fails_before_committing_does_not_lose_the_reviewed_work(go, tmp_path):
    repo, first, sha = kept_world(go, tmp_path)
    found = (tmp_path / "findings.md").resolve()
    go("dispatch", "r1", "T1", "--change", "fix the findings")
    go("fail", "r1", "T1@2", "--reason", "worker crashed before its first commit")
    code, out, err = go("dispatch", "r1", "T1", "--change", "fix the findings again")
    assert code == 0, err
    assert (out["start"], out["base"], out["kept"]) == (sha, first["base"], "T1@1")
    assert head(Path(out["worktree"])) == sha
    text = brief_of(tmp_path, "T1@3")
    assert "KEPT:      <kept>" in text and f"Fix every finding in {found}." in text


def test_a_later_attempt_with_its_own_sha_keeps_nothing_and_the_notes_say_so(go, tmp_path):
    repo, first, sha = kept_world(go, tmp_path, check="test ! -f broken")
    found = (tmp_path / "findings.md").resolve()
    tip = git(repo, "rev-parse", "go-on/r1/run")
    second = go("dispatch", "r1", "T1", "--change", "fix the findings")[1]
    go("attach", "r1", "T1@2", "--worker", "w2", "--worktree", second["worktree"])
    commit(Path(second["worktree"]), "broken")
    assert go("check", "r1", "T1@2")[0] == 0 and go.states() == {"T1": "ready"}  # failed, with a sha
    code, out, err = go("dispatch", "r1", "T1", "--change", "start from the run branch")
    assert code == 0, err
    assert (out["start"], out["kept"]) == (tip, None) and "<kept>" not in out["fill"]
    text = brief_of(tmp_path, "T1@3")
    assert "KEPT" not in text and "Fix every finding" not in text
    assert f"T1@1 was rejected, and its work is not in this tree; its findings are in {found}." in text
    go("release", "r1", "T1@3", "--reason", "redo")
    code, out, err = go("dispatch", "r1", "T1", "--change", "on the reviewed work", "--from", sha,
                        "--base", first["base"])
    assert code == 0 and out["kept"] is None, err
    assert f"Fix every finding in {found}." in brief_of(tmp_path, "T1@4")


def test_an_explicit_from_without_the_rejected_work_does_not_say_to_fix_it_in_place(go, tmp_path):
    repo, first, sha = kept_world(go, tmp_path)
    found = (tmp_path / "findings.md").resolve()
    tip = git(repo, "rev-parse", "go-on/r1/run")
    code, out, err = go("dispatch", "r1", "T1", "--change", "from the run branch", "--from", tip)
    assert code == 0 and out["start"] == tip and out["kept"] is None, err
    text = brief_of(tmp_path, "T1@2")
    assert "Fix every finding in" not in text
    assert f"T1@1 was rejected, and its work is not in this tree; its findings are in {found}." in text


def test_a_fresh_attempt_that_fails_before_committing_does_not_bring_the_rejected_work_back(go, tmp_path):
    repo, first, sha = kept_world(go, tmp_path)
    found = (tmp_path / "findings.md").resolve()
    tip = git(repo, "rev-parse", "go-on/r1/run")
    second = go("dispatch", "r1", "T1", "--change", "a new design", "--fresh")[1]
    assert second["start"] == tip
    go("attach", "r1", "T1@2", "--worker", "w2", "--worktree", second["worktree"])
    assert go("fail", "r1", "T1@2", "--reason", "worker crashed")[0] == 0
    code, out, err = go("dispatch", "r1", "T1", "--change", "retry the new design")
    assert code == 0, err
    assert (out["start"], out["kept"]) == (tip, None)
    assert f"T1@1 was rejected, and its work is not in this tree; its findings are in {found}." in brief_of(tmp_path, "T1@3")


def test_a_retry_that_built_on_the_rejected_work_and_failed_before_committing_still_keeps_it(go, tmp_path):
    repo, first, sha = kept_world(go, tmp_path)
    work = Path(first["worktree"])
    commit(work, "one more by the lead")
    above = head(work)
    second = go("dispatch", "r1", "T1", "--change", "on top of the lead's commit", "--from", above,
                "--base", first["base"])[1]
    assert second["start"] == above
    go("attach", "r1", "T1@2", "--worker", "w2", "--worktree", second["worktree"])
    assert go("fail", "r1", "T1@2", "--reason", "worker crashed")[0] == 0
    code, out, err = go("dispatch", "r1", "T1", "--change", "again")
    assert code == 0, err
    assert (out["start"], out["kept"]) == (above, "T1@1")  # the lead's commit on top is not dropped
    assert out["base"] == first["base"]


def test_a_kept_retry_takes_the_base_the_lead_gave_the_attempt_it_continues(go, tmp_path):
    repo, first, sha = kept_world(go, tmp_path)
    work = Path(first["worktree"])
    commit(work, "one more by the lead")
    above = head(work)
    second = go("dispatch", "r1", "T1", "--change", "reviewed from the rejected sha on", "--from", above,
                "--base", sha)[1]
    assert (second["start"], second["base"]) == (above, sha)
    go("attach", "r1", "T1@2", "--worker", "w2", "--worktree", second["worktree"])
    assert go("fail", "r1", "T1@2", "--reason", "worker crashed")[0] == 0
    code, out, err = go("dispatch", "r1", "T1", "--change", "again")
    assert code == 0, err
    assert (out["start"], out["base"], out["kept"]) == (above, sha, "T1@1")


def test_fresh_starts_a_rejected_item_over_and_explicit_refs_still_win(go, tmp_path):
    repo, first, sha = kept_world(go, tmp_path)
    found = (tmp_path / "findings.md").resolve()
    tip = git(repo, "rev-parse", "go-on/r1/run")
    assert "--fresh" in go("dispatch", "r1", "T1", "--change", "x", "--fresh", "--from", sha)[2]
    code, out, err = go("dispatch", "r1", "T1", "--change", "start over", "--fresh")
    assert code == 0, err
    assert (out["start"], out["base"], out["kept"]) == (tip, tip, None) and "<kept>" not in out["fill"]
    text = brief_of(tmp_path, "T1@2")
    assert "KEPT" not in text and "Fix every finding in" not in text
    assert f"T1@1 was rejected, and its work is not in this tree; its findings are in {found}." in text
    go("release", "r1", "T1@2", "--reason", "redo")
    code, out, err = go("dispatch", "r1", "T1", "--change", "from the tip", "--from", tip)
    assert code == 0 and (out["start"], out["base"], out["kept"]) == (tip, tip, None), err


def test_a_release_after_a_failed_dispatch_is_dated_after_events_written_meanwhile(go, tmp_path, script_command):
    later = (T0 + timedelta(minutes=5)).isoformat()
    meanwhile = shlex.join(script_command("go_on.py", "--dir", tmp_path / "state", "--now", later, "note", "r1",
                                          "--text", "written during the setup"))
    repo = dispatch_world(go, tmp_path, worktree_setup=f"{meanwhile} >/dev/null && exit 3")
    code, _, err = go("dispatch", "r1", "T1")
    assert code == 1 and "the attempt was released" in err and "may still be reserved" not in err
    assert go.states(m=5) == {"T1": "ready"}
    release = json.loads(events_file(tmp_path).read_text(encoding="utf-8").splitlines()[-1])
    assert release["event"] == "release" and release["at"] == later


def test_the_brief_of_a_session_worker_outside_git_has_no_setup_line(go, plain, tmp_path):
    go.start(plan(item("P1", dir=str(plain)), worktree_setup="make deps"))
    code, out, err = go("dispatch", "r1", "P1", "--no-worktree")
    assert code == 0 and out["setup"] is None, err
    text = brief_of(tmp_path, "P1@1")
    assert "make deps" not in text and "git switch" not in text


def wait_for(path):
    for _ in range(100):
        if path.exists() and path.read_text().strip():
            return int(path.read_text())
        time.sleep(0.1)
    pytest.fail(f"{path} never appeared")


def assert_gone(pid):
    time.sleep(0.3)
    with pytest.raises(ProcessLookupError):
        os.kill(pid, 0)


@pytest.mark.skipif(os.name != "posix", reason="process groups")
def test_sigterm_during_the_dispatch_setup_kills_it_and_undoes_the_dispatch(go, tmp_path, script_command):
    pids = tmp_path / "setup.pid"
    repo = dispatch_world(go, tmp_path, worktree_setup=f"sleep 60 & echo $! > {shlex.quote(str(pids))}; wait")
    process = subprocess.Popen(
        script_command("go_on.py", "--dir", tmp_path / "state", "--now", T0.isoformat(), "dispatch", "r1", "T1"),
        stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        pid = wait_for(pids)
        process.send_signal(signal.SIGTERM)
        _, err = process.communicate(timeout=20)
    finally:
        process.kill()
    assert process.returncode == 143 and "the attempt was released" in err.decode()
    assert_gone(pid)
    assert worktree_count(repo) == 1 and not branch_exists(repo, "go-on/r1/T1-1") and not place_of(repo).exists()
    assert go.states() == {"T1": "ready"}


def slow_post_checkout(repo, pids):
    """A post-checkout hook that leaves a child running and waits for it, so `git worktree add` hangs in it."""
    hook = repo / ".git" / "hooks" / "post-checkout"
    hook.write_text(f"#!/bin/sh\nsleep 60 &\necho $! > {shlex.quote(str(pids))}\nwait\n", encoding="utf-8")
    hook.chmod(0o755)


@pytest.mark.skipif(os.name != "posix", reason="process groups")
def test_sigterm_during_git_worktree_add_removes_the_listed_worktree_and_kills_the_hook(go, tmp_path,
                                                                                         script_command):
    pids = tmp_path / "hook.pid"
    repo = dispatch_world(go, tmp_path)
    slow_post_checkout(repo, pids)
    process = subprocess.Popen(
        script_command("go_on.py", "--dir", tmp_path / "state", "--now", T0.isoformat(), "dispatch", "r1", "T1"),
        stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        pid = wait_for(pids)
        assert worktree_count(repo) == 2  # git already lists the new work tree
        process.send_signal(signal.SIGTERM)
        _, err = process.communicate(timeout=20)
    finally:
        process.kill()
    assert process.returncode == 143 and "the attempt was released" in err.decode() and "kept:" not in err.decode()
    assert_gone(pid)
    assert worktree_count(repo) == 1 and not place_of(repo).exists() and not branch_exists(repo, "go-on/r1/T1-1")
    assert go.states() == {"T1": "ready"}


def test_an_interrupted_worktree_add_that_cannot_be_removed_is_named(go, go_on_mod, tmp_path, monkeypatch, capsys):
    repo = dispatch_world(go, tmp_path)
    real_text, real_git = go_on_mod.git_text, go_on_mod.git

    def git_text(cwd, *args, **options):
        out = real_text(cwd, *args, **options)
        if args[:2] == ("worktree", "add"):
            raise KeyboardInterrupt  # after git registered the work tree
        return out

    def git(cwd, *args, **options):
        return None if args[:2] == ("worktree", "remove") else real_git(cwd, *args, **options)

    monkeypatch.setattr(go_on_mod, "git_text", git_text)
    monkeypatch.setattr(go_on_mod, "git", git)
    with pytest.raises(KeyboardInterrupt):
        go_on_mod.main(["--dir", str(tmp_path / "state"), "--now", T0.isoformat(), "dispatch", "r1", "T1"])
    err = capsys.readouterr().err
    assert f"kept: the work tree {place_of(repo)}, the branch go-on/r1/T1-1" in err and "was released" in err
    assert worktree_count(repo) == 2 and place_of(repo).exists()


@pytest.mark.skipif(os.name != "posix", reason="process groups")
def test_sigterm_during_a_check_kills_its_process_group_and_records_nothing(go, plain, tmp_path, script_command):
    pids = tmp_path / "check.pid"
    go.start(plan(item("P1", dir=str(plain), check=f"sleep 60 & echo $! > {shlex.quote(str(pids))}; wait")))
    go("claim", "r1", "P1")
    go("attach", "r1", "P1@1", "--worker", "w1")
    before = events_file(tmp_path).read_bytes()
    process = subprocess.Popen(
        script_command("go_on.py", "--dir", tmp_path / "state", "--now", T0.isoformat(), "check", "r1", "P1@1"),
        stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        pid = wait_for(pids)
        process.send_signal(signal.SIGTERM)
        process.communicate(timeout=20)
    finally:
        process.kill()
    assert process.returncode == 143
    assert_gone(pid)
    assert events_file(tmp_path).read_bytes() == before
    assert not (tmp_path / "state" / "r1" / "receipts" / "P1@1.json").exists()


@pytest.mark.skipif(os.name != "posix", reason="signals")
def test_dispatch_and_check_restore_the_sigterm_handler(go, go_on_mod, plain, tmp_path):
    go.start(plan(item("P1", dir=str(plain))))
    marker = lambda *_: None  # noqa: E731
    original = signal.signal(signal.SIGTERM, marker)
    try:
        state = str(tmp_path / "state")
        assert go_on_mod.main(["--dir", state, "--now", T0.isoformat(), "dispatch", "r1", "P1"]) == 0
        assert signal.getsignal(signal.SIGTERM) is marker
        assert go_on_mod.main(["--dir", state, "--now", T0.isoformat(), "attach", "r1", "P1@1", "--worker", "w"]) == 0
        assert go_on_mod.main(["--dir", state, "--now", T0.isoformat(), "check", "r1", "P1@1"]) == 0
        assert signal.getsignal(signal.SIGTERM) is marker
    finally:
        signal.signal(signal.SIGTERM, original)


def test_leftovers_lists_a_repository_where_the_ref_does_not_resolve(go, repo, tmp_path):
    other = make_repo(tmp_path / "other")
    go.start(plan(item("T1", dir=str(repo)), item("T2", dir=str(other))))
    git(repo, "branch", "go-on/r1/T1-1")
    git(other, "branch", "go-on/r1/T2-1")
    git(repo, "branch", "develop")
    code, out, err = go("leftovers", "r1", "--in", "develop")
    assert code == 0, err
    rows = leftovers_by_branch(out)
    mine, theirs = rows["go-on/r1/T1-1"], rows["go-on/r1/T2-1"]
    assert (mine["contained"], mine["offer"], mine["reason"]) == (True, True, None)
    assert (theirs["contained"], theirs["offer"]) == (None, False) and theirs["repo"] == str(other.resolve())
    assert theirs["reason"] == "develop is not a commit in this repository"


def test_findings_given_with_a_passing_verdict_are_shown_by_next_and_status(go, plain, tmp_path):
    judging(go)
    path = findings(tmp_path, "a.py:9 a nit, not blocking\n")
    code, _, err = go("verdict", "r1", "T1@1", "--pass", "--by", "reviewer", "--findings", path)
    assert code == 0, err
    assert go("next", "r1")[1]["last_attempts"]["T1"]["findings"] == "a.py:9 a nit, not blocking"
    status = go("status", "r1")[1]
    assert status["last_attempts"]["T1"]["findings"] == "a.py:9 a nit, not blocking"
    assert status["items"][0]["state"] == "done"


def test_a_v060_event_log_with_a_passing_verdict_with_findings_replays(go, plain, tmp_path):
    go.start(plan(item("T1", judge="reads well")))
    at = [(T0 + timedelta(minutes=m)).isoformat() for m in range(5)]
    events = [  # what v0.6.0 wrote, by hand
        {"at": at[1], "event": "claim", "attempt": "T1@1", "item": "T1", "n": 1, "change": None, "base": None,
         "start": None},
        {"at": at[2], "event": "attach", "attempt": "T1@1", "worker": "w1", "worktree": str(plain.resolve())},
        {"at": at[3], "event": "check", "attempt": "T1@1", "exit": 0, "pass": True, "sha": None,
         "receipt": str(tmp_path / "state" / "r1" / "receipts" / "T1@1.json")},
        {"at": at[4], "event": "verdict", "attempt": "T1@1", "pass": True, "by": "rev", "note": None,
         "findings_file": "/reviews/T1@1.md", "findings": "a.py:1 nit"},
    ]
    with events_file(tmp_path).open("a", encoding="utf-8") as handle:
        handle.write("".join(json.dumps(event) + "\n" for event in events))
    status = go("status", "r1", m=5)[1]
    assert status["items"][0]["state"] == "done" and status["stop"] == "finished"
    assert status["used"]["breaker"] == 0 and status["items"][0]["send_backs"] == 0
    assert status["last_attempts"]["T1"]["findings"] == "a.py:1 nit"


def test_start_help_prints_the_plan_shape(run_script):
    """G061: the shape was only in the full help, 271 lines long."""
    out = run_script("go_on.py", "start", "--help").stdout
    assert "Plan file given to `start` (JSON):" in out and '"items"' in out
    assert "Commands (" not in out and len(out.splitlines()) < 70
    shape = out[out.index('{"goal"'):]
    plan, _ = json.JSONDecoder().raw_decode(shape)
    ids = {item["id"] for item in plan["items"]}  # G108: the example named a dependency the list did not hold
    assert all(set(item.get("after", [])) <= ids for item in plan["items"]) and any(i.get("after") for i in plan["items"])


def test_a_condition_holds_its_item_until_it_is_noted_met(go, plain):
    """G051: the script called the item ready, and only the agent's own reading of the notes held the dispatch."""
    go.start(plan(item("T1"), item("T2")))
    line = "deployed to staging: 2"
    go("note", "r1", "--item", "T1", "--text", f"condition: {line}")
    out = go("next", "r1")[1]
    assert out["ready"] == ["T2"] and out["stop"] is None
    assert out["conditions"] == [{"item": "T1", "lines": [line], "asked": []}]
    code, _, err = go("claim", "r1", "T1")
    assert code == 1 and f"waiting for a condition: {line}" in err
    go("note", "r1", "--item", "T1", "--text", "condition met: another line")
    go("note", "r1", "--item", "T2", "--text", f"condition met: {line}")  # on another item: does not count
    assert go("next", "r1")[1]["ready"] == ["T2"]
    go("note", "r1", "--item", "T1", "--text", f"condition wait: {line}")
    assert go("next", "r1")[1]["conditions"] == [{"item": "T1", "lines": [line], "asked": [line]}]
    go("note", "r1", "--item", "T1", "--text", f"condition met: {line}")
    out = go("next", "r1")[1]
    assert out["ready"] == ["T1", "T2"] and out["conditions"] == []


def test_a_condition_is_listed_only_once_nothing_else_holds_the_item(go, plain):
    go.start(plan(item("T1"), item("T2", after=["T1"])))
    go("note", "r1", "--item", "T2", "--text", "condition: the flag is on")
    assert go("next", "r1")[1]["conditions"] == []
    go("skip", "r1", "T2", "--reason", "not now")
    assert go("next", "r1")[1]["conditions"] == []


def test_a_run_left_with_only_a_held_item_is_not_finished(go, plain):
    go.start(plan(item("T1")))
    go("note", "r1", "--item", "T1", "--text", "condition: the flag is on")
    out = go("next", "r1")[1]
    assert out["stop"] is None and out["ready"] == [] and out["counts"]["waiting"] == 1
    assert out["conditions"][0]["item"] == "T1"


@pytest.mark.skipif(os.name != "posix", reason="shell syntax; takes the other branch by name")
def test_off_posix_a_check_ends_with_its_shell_not_with_what_it_left_running(script_command, tmp_path, monkeypatch):
    """#170: off POSIX a background process that held the pipes kept the check waiting."""
    module = load_go_on(script_command)
    monkeypatch.setattr(module, "os", SimpleNamespace(**{**vars(os), "name": "nt"}))
    code, output, seconds = module.execute("sleep 5 & echo out; echo err >&2; exit 3", tmp_path, 30)
    assert (code, output) == (3, "out\nerr\n") and seconds < 4
    assert module.execute("echo begun; sleep 5", tmp_path, 1)[:2] == ("timeout", "begun\n")


@pytest.mark.parametrize("line", [
    [], {"a": 1}, {"at": "yesterday", "event": "stop"}, {"at": 5, "event": "stop"},
    {"at": "2026-12-01T10:00:00", "event": "stop"}, {"at": "2026-12-01T10:00:00+00:00", "event": "note"},
    {"at": "2026-12-01T10:00:00+00:00", "event": "note", "text": 5},
    {"at": "2026-12-01T10:00:00+00:00", "event": "seen", "attempt": "T1@9"},
    {"at": "2026-12-01T10:00:00+00:00", "event": "ask", "q": "q1", "text": "x", "item": "T99"},
])
def test_an_event_the_replay_cannot_read_is_refused_with_its_line(go, tmp_path, line):
    go.start(plan())
    path = events_file(tmp_path)
    with path.open("a", encoding="utf-8") as handle:
        handle.write("\n" + json.dumps(line) + "\n")
    number = len(path.read_bytes().split(b"\n")) - 1
    said = f"line {number} is not a go-on event; repair it by hand"
    for command in ("status", "next"):
        code, _, err = go(command, "r1")
        assert code == 1 and said in err and "Traceback" not in err
    code, runs, _ = go("list")
    assert code == 0 and said in runs[0]["error"]
