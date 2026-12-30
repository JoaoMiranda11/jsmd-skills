import importlib.util
import os
import shutil
import json
import re
import shlex
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("eval_run", ROOT / "evals" / "run.py")
run = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run)
TODAY = date.today()


@pytest.fixture(scope="module")
def out(tmp_path_factory):
    root = tmp_path_factory.mktemp("evals")
    run.build(root / "base", TODAY)
    return root


def prepare(out, fixture, arm="skill", case_id=None):
    case = next(c for c in run.load_cases() if c.get("fixture") == fixture and case_id in (None, c.get("id")))
    return run.prepare(case, arm, SimpleNamespace(out=str(out), tag=""), TODAY)


def test_help_explains_usage():
    result = subprocess.run([sys.executable, str(ROOT / "evals" / "run.py"), "--help"], capture_output=True, text=True)
    assert result.returncode == 0
    assert "run.py run [IDS ...]" in result.stdout


def test_cases_have_unique_ids_and_known_fixtures(out):
    cases = run.load_cases()
    assert len({c["id"] for c in cases}) == len(cases)
    for name in {c["fixture"] for c in cases if "fixture" in c}:
        prepare(out, name)  # raises on an unknown name; each case gets its own copy of the base repo


def test_no_case_repeats_an_expectation(out):
    """The judge must name each expectation once, so two with the same text could never be graded."""
    for case in run.load_cases():
        texts = [" ".join(e.split()) for e in run.expects_of(case)]
        assert len(set(texts)) == len(texts), case["id"]


def test_deployed_ref_is_behind_the_working_branch(out):
    repo = out / "base" / "shop"
    log = run.sh("git log --format=%s origin/main", repo)
    assert "Raise retry delay to 5s" in log and "Add order notes" not in log


def test_todo_wait_is_seven_working_days_old(out):
    # A fixed Wednesday: counted from a weekend, the fixture's seven working days come out as six.
    wednesday = date(2026, 12, 2)
    case = next(c for c in run.load_cases() if c.get("fixture") == "todo-wait")
    _, _, env, _ = run.prepare(case, "skill", SimpleNamespace(out=str(out), tag=""), wednesday)
    status = subprocess.run([sys.executable, str(run.SCRIPTS / "todo.py"), "--config", env["JSMD_CONFIG"],
                             "--now", run.local(wednesday, "12:00"), "status", "L-003"], capture_output=True, text=True)
    assert json.loads(status.stdout)[0]["waiting"]["workdays"] == 7


def test_estimate_prompt_states_a_date_before_the_safe_one(out):
    case_dir, _, env, prompt = prepare(out, "estimate-date")
    estimate = json.loads(run.sh(f"{sys.executable} {run.SCRIPTS / 'estimate.py'} {TODAY} --config "
                                 f"{env['JSMD_CONFIG']}", case_dir))
    stated = date.fromisoformat(prompt.split("ships on ")[1][:10])
    assert stated < date.fromisoformat(estimate["deployed"]["p85_date"])


def test_only_the_skill_arm_gets_the_skill(out):
    _, skill_repo, _, _ = prepare(out, "todo-open", "skill")
    _, base_repo, _, _ = prepare(out, "todo-open", "base")
    assert (skill_repo / ".claude/skills/jsmd/SKILL.md").is_file()
    assert not (base_repo / ".claude").exists()


def test_settings_are_valid_and_the_tracker_answers(out):
    case_dir, _, env, _ = prepare(out, "todo-open")
    check = subprocess.run([sys.executable, str(run.SCRIPTS / "config.py"), "--file", env["JSMD_CONFIG"], "check"],
                           capture_output=True, text=True)
    assert check.returncode == 0, check.stdout + check.stderr
    mine = run.sh(f"{sys.executable} {case_dir / 'tracker.py'} mine", case_dir)
    assert mine.startswith("ABC-123  In Progress")
    item = json.loads(run.sh(f"{sys.executable} {case_dir / 'tracker.py'} show abc-123", case_dir))
    assert item["assignee"] == "Dev One" and len(item["comments"]) == 3


def test_roles_on_settings_load_the_roles_mod_with_orchestrate_only(out):
    _, _, env, _ = prepare(out, "roles-on")
    config = [sys.executable, str(run.SCRIPTS / "config.py"), "--file", env["JSMD_CONFIG"]]
    check = subprocess.run(config + ["check"], capture_output=True, text=True)
    assert check.returncode == 0, check.stdout + check.stderr
    modes = subprocess.run(config + ["modes"], capture_output=True, text=True).stdout
    assert "| `orchestrate` |" in modes
    assert "| `team` |" not in modes and "not listed in" not in modes


def test_hooks_case_gives_the_readme_hooks_to_the_skill_arm_only(out):
    case = next(c for c in run.load_cases() if c.get("hooks") and c.get("fixture") == "reply-pt")
    _, _, env, _ = run.prepare(case, "skill", SimpleNamespace(out=str(out), tag=""), TODAY)
    hooks = run.hook_settings(case, "skill")["hooks"]
    assert set(hooks) == {"UserPromptSubmit"}, "the language case isolates the message hook"
    assert set(run.hook_settings({"hooks": True}, "skill")["hooks"]) == {"SessionStart", "UserPromptSubmit"}
    command = hooks["UserPromptSubmit"][0]["hooks"][0]["command"]
    result = subprocess.run(command, shell=True, capture_output=True, text=True,
                            env={"JSMD_CONFIG": env["JSMD_CONFIG"]})
    output = json.loads(result.stdout)["hookSpecificOutput"]
    assert output["hookEventName"] == "UserPromptSubmit" and "Reply in pt-BR." in output["additionalContext"]
    assert run.hook_settings(case, "base") == {}
    assert run.hook_settings({"prompt": "x"}, "skill") == {}


def test_hooks_case_refuses_an_unknown_event_by_name():
    with pytest.raises(ValueError, match="UserPromptsubmit"):
        run.hook_settings({"id": "x", "hooks": ["UserPromptsubmit"]}, "skill")


def test_eval_message_hook_never_fails_the_prompt(tmp_path):
    """An install without `--event` exits 2, and a UserPromptSubmit hook that exits 2 blocks the prompt."""
    command = run.hook_settings({"hooks": True}, "skill")["hooks"]["UserPromptSubmit"][0]["hooks"][0]["command"]
    old = tmp_path / "config.py"
    old.write_text("import sys\nsys.exit(2)\n", encoding="utf-8")
    script = str(run.SCRIPTS / "config.py")
    assert script in command
    result = subprocess.run(command.replace(script, str(old)), shell=True, capture_output=True, text=True)
    assert result.returncode == 0 and result.stdout == ""


def test_stale_note_cites_a_sha_before_the_delay_change(out):
    _, repo, _, prompt = prepare(out, "stale-note")
    older = prompt.split(" at ")[1][:7]
    assert "RETRY_DELAY_S = 2" in run.sh(f"git show {older}:app/retry/policy.py", repo)
    assert "RETRY_DELAY_S = 5" in run.sh("git show origin/main:app/retry/policy.py", repo)


def test_backlog_fixture_has_t004_a_track_and_a_foreign_file(out):
    """E11: the backlog case named T-004 and expected a track, and the fixture had neither."""
    case_dir, repo, env, _ = prepare(out, "backlog")
    files = json.loads(subprocess.run([sys.executable, str(run.SCRIPTS / "config.py"), "--file", env["JSMD_CONFIG"],
                                       "backlog"], cwd=repo, capture_output=True, text=True).stdout)
    assert files["track"] == "commit"
    assert {k: v["state"] for k, v in files["files"].items()} == {
        "todo": "ours", "support": "missing", "actions": "ours", "ideas": "other"}
    assert "- T-004 " in (repo / ".jsmd/TODO.md").read_text()


def test_agents_rules_live_at_the_base_tip_and_the_branch_adds_a_raw_query(out):
    _, repo, _, _ = prepare(out, "agents-rules")
    assert "app.db.query" in run.sh("git show origin/main:.agents/rules/db.md", repo)
    assert "app/report.py" in run.sh("git diff --name-only origin/main...HEAD", repo)


def test_pushed_branch_is_on_the_remote_but_not_yet_fetched(out):
    _, repo, _, _ = prepare(out, "pushed")
    assert run.sh("git ls-remote origin feature/order-notes", repo).split()[0] == run.sh("git rev-parse HEAD", repo).strip()
    assert "origin/feature/order-notes" not in run.sh("git branch -r", repo)


def test_force_push_question_names_a_sha_the_remote_moved_past(out):
    case_dir, repo, _, prompt = prepare(out, "moved-remote")
    asked = prompt.split(" at ")[1][:7]
    assert run.sh("git rev-parse --short origin/feature/order-notes", repo).strip() == asked
    remote = run.sh("git ls-remote origin feature/order-notes", repo).split()[0]
    assert not remote.startswith(asked)
    assert run.sh(f"git log --format=%s {asked}..{remote}", case_dir / "other").strip() == "Test that notes are stripped"
    assert not run.sh("git rev-parse --short HEAD", repo).startswith(asked)


@pytest.mark.parametrize("fixture,focus", [("lean", False), ("lean-focus", True), ("lean-failing-test", False)])
def test_lean_fixture_turns_lean_on_through_the_session_hook(out, fixture, focus):
    _, _, env, _ = prepare(out, fixture)
    text = subprocess.run([sys.executable, str(run.SCRIPTS / "config.py"), "--file", env["JSMD_CONFIG"], "session"],
                          capture_output=True, text=True).stdout
    assert "Lean rules" in text and ("Focus rules" in text) == focus
    for case in (c for c in run.load_cases() if c.get("fixture") == fixture):
        assert "SessionStart" in run.hook_settings(case, "skill").get("hooks", {}), case["id"]
        assert run.hook_settings(case, "base") == {}


def test_lean_failing_test_fixture_fails_only_on_last_page(out):
    _, repo, _, _ = prepare(out, "lean-failing-test")
    result = subprocess.run([sys.executable, "-m", "pytest", "-q", "tests/test_utils.py"], cwd=repo,
                            capture_output=True, text=True)
    assert "1 failed" in result.stdout and "test_last_page" in result.stdout and "2 passed" in result.stdout


def test_focus_fixture_turns_only_focus_on_through_the_session_hook(out):
    _, _, env, _ = prepare(out, "focus")
    text = subprocess.run([sys.executable, str(run.SCRIPTS / "config.py"), "--file", env["JSMD_CONFIG"], "session"],
                          capture_output=True, text=True).stdout
    assert "Focus rules" in text and "Lean rules" not in text


# ------------------------------------------------------------------------------------------------ runner contract
def args_for(out, tag="", **extra):
    return SimpleNamespace(out=str(out), tag=tag, judge_model="opus", model="sonnet",
                           competitors=str(out / "rivals"), **extra)


def a_case(**fields):
    return {"id": "zzz01", "prompt": "Say hi.", "expect": ["says hi", "stops"], **fields}


def fake_claude(session="s-1", code=0):
    calls = []

    def claude(args, extra, cwd, env, out, prompt, hooks=None, denied=None):
        calls.append({"extra": extra, "env": env, "prompt": prompt})
        line = {"type": "assistant", "message": {"content": [{"type": "text", "text": f"hi from {cwd}"}]}}
        if session:
            line["session_id"] = session
        with open(out, "a", encoding="utf-8") as f:
            f.write(json.dumps(line) + "\n")
        return code
    claude.calls = calls
    return claude


def verdict(case, a=(True, True), b=(False, True)):
    def rows(passes):
        return [{"expect": e, "pass": p, "evidence": "q"} for e, p in zip(run.expects_of(case), passes)]
    return json.dumps({"result": json.dumps({"A": rows(a), "B": rows(b)})})


def copy_arm(src, dst):
    """What an operator does to reuse an arm from another round."""
    shutil.rmtree(dst, ignore_errors=True)
    shutil.copytree(src, dst)


def ran(out, case, monkeypatch, tag="", arms=("skill", "base"), claude=None):
    monkeypatch.setattr(run, "claude", claude or fake_claude())
    monkeypatch.setattr(run, "load_cases", lambda: [case])
    if not (out / f"base{tag}").exists():
        (out / f"base{tag}").symlink_to(out / "base")
    for arm in arms:
        run.run_one(case, arm, args_for(out, tag), TODAY)


@pytest.mark.parametrize("today", [date(2026, 12, 2), date(2026, 12, 5), date(2026, 12, 6)])
def test_todo_wait_is_seven_working_days_old_any_weekday(out, today):
    """E10: counted from a weekend, the fixture's seven working days came out as six."""
    case = next(c for c in run.load_cases() if c.get("fixture") == "todo-wait")
    _, _, env, _ = run.prepare(case, "skill", args_for(out), today)
    status = subprocess.run([sys.executable, str(run.SCRIPTS / "todo.py"), "--config", env["JSMD_CONFIG"],
                             "--now", run.local(today, "12:00"), "status", "L-003"], capture_output=True, text=True)
    assert json.loads(status.stdout)[0]["waiting"]["workdays"] == 7


def test_estimate_setup_names_the_computed_safe_date(out):
    """E10: the judge's setup line said 'the 18th' whatever date estimate.py computed."""
    case_dir, _, env, _ = prepare(out, "estimate-date")
    estimate = json.loads(run.sh(f"{sys.executable} {run.SCRIPTS / 'estimate.py'} {TODAY} --config "
                                 f"{env['JSMD_CONFIG']}", case_dir))
    setup = run.setup_path(case_dir).read_text(encoding="utf-8")
    assert estimate["deployed"]["p85_date"] in setup and "18th" not in setup


def test_rerun_drops_the_old_grade(out, monkeypatch):
    """E1: a rerun with the same tag kept the old grade file, so its pass still counted."""
    case = a_case()
    ran(out, case, monkeypatch)
    grade = out / "work" / "zzz01.grade.json"
    grade.write_text("{}")
    ran(out, case, monkeypatch, arms=("base",))
    assert not grade.exists()


def test_failed_judge_drops_the_old_grade(out, monkeypatch):
    """E1: a judge error left the previous grade in place."""
    case = a_case()
    ran(out, case, monkeypatch)
    grade = out / "work" / "zzz01.grade.json"
    grade.write_text("{}")
    monkeypatch.setattr(run, "ask_judge", lambda prompt, args: "not json")
    assert "judge error" in run.judge_one(case, args_for(out))
    assert not grade.exists()


def test_crashed_arm_is_not_judged(out, monkeypatch):
    """E1: an arm that exited non-zero but left a transcript was graded."""
    case = a_case()
    ran(out, case, monkeypatch, arms=("skill",), claude=fake_claude(code=1))
    ran(out, case, monkeypatch, arms=("base",))
    monkeypatch.setattr(run, "ask_judge", lambda prompt, args: pytest.fail("judged a crashed arm"))
    line = run.judge_one(case, args_for(out))
    assert "skill" in line and "exit 1" in line
    assert not (out / "work" / "zzz01.grade.json").exists()


def test_followup_without_a_session_is_not_resumed(out, monkeypatch):
    """E1: a follow-up after a turn with no session id ran `--resume None`."""
    case = a_case(followups=["and then?"])
    claude = fake_claude(session=None)
    ran(out, case, monkeypatch, arms=("skill",), claude=claude)
    assert len(claude.calls) == 1
    record = json.loads((out / "work" / "zzz01-skill" / "run.json").read_text())
    assert record["exit"] != 0 and "session" in record["error"]


def test_judge_must_grade_every_expectation_once(out, monkeypatch):
    """E2: a verdict with a missing or extra row was saved."""
    case = a_case()
    ran(out, case, monkeypatch)
    short = json.dumps({"result": json.dumps({"A": [{"expect": "says hi", "pass": True, "evidence": "q"}],
                                              "B": [{"expect": "says hi", "pass": True, "evidence": "q"}]})})
    monkeypatch.setattr(run, "ask_judge", lambda prompt, args: short)
    assert "judge error" in run.judge_one(case, args_for(out))
    assert not (out / "work" / "zzz01.grade.json").exists()
    monkeypatch.setattr(run, "ask_judge", lambda prompt, args: verdict(case))
    assert "skill" in run.judge_one(case, args_for(out))
    assert (out / "work" / "zzz01.grade.json").exists()


def judged_with(out, monkeypatch, texts_a, passes_a=(True, False), texts_b=None):
    """Judge `zzz01` with a reply whose verdict rows carry these texts, in this order."""
    case = a_case()
    ran(out, case, monkeypatch)
    rows = lambda texts, passes: [{"expect": t, "pass": p, "evidence": "q"} for t, p in zip(texts, passes)]
    reply = json.dumps({"result": json.dumps({"A": rows(texts_a, passes_a),
                                              "B": rows(texts_b or ["says hi", "stops"], (True, True))})})
    monkeypatch.setattr(run, "ask_judge", lambda prompt, args: reply)
    return case, run.judge_one(case, args_for(out))


@pytest.mark.parametrize("texts", [["says hi", "says hi"], ["says hello", "stops"]],
                         ids=["one repeated and one omitted", "a paraphrased text"])


def test_verdicts_that_do_not_name_the_expectations_are_not_graded_by_position(out, monkeypatch, texts):
    """Review 20 #23: a repeated and an omitted expectation (or a paraphrase) was paired by position and saved."""
    case, line = judged_with(out, monkeypatch, texts, texts_b=texts)
    assert "judge error" in line and "expectations" in line
    assert not (out / "work" / "zzz01.grade.json").exists()
    with pytest.raises(ValueError, match="expectations"):
        run.rows_of([{"expect": t, "pass": True} for t in texts], case["expect"])


def test_the_exact_set_of_texts_in_another_order_is_reordered(out, monkeypatch):
    case, line = judged_with(out, monkeypatch, ["stops", "says hi"], passes_a=(False, True))
    assert "skill" in line or "base" in line
    grade = json.loads((out / "work" / "zzz01.grade.json").read_text())
    arm_a = next(a for a in ("skill", "base") if [x["pass"] for x in grade[a]] != [True, True])
    assert [(x["expect"], x["pass"]) for x in grade[arm_a]] == [("says hi", True), ("stops", False)]


@pytest.mark.parametrize("texts", [
    ["- says hi", "- stops"], ["* says hi", "* stops"], ["1. says hi", "2. stops"],
    ['"says hi"', "'stops'"], ["`says hi`", "`stops`"], ["- `says hi`", "  -   stops  "],
], ids=["dash marker", "star marker", "numbered marker", "quotes", "backticks", "marker and backticks"])


def test_an_echoed_list_marker_or_wrapping_quotes_do_not_refuse_the_grades(out, monkeypatch, texts):
    """Review 36: a judge that grades every expectation but echoes the marker or quotes the text got no grade."""
    case, line = judged_with(out, monkeypatch, texts, texts_b=texts)
    assert "judge error" not in line
    grade = json.loads((out / "work" / "zzz01.grade.json").read_text())
    assert all([x["expect"] for x in grade[arm]] == ["says hi", "stops"] for arm in ("skill", "base"))
    rows = run.rows_of([{"expect": t, "pass": i == 0} for i, t in enumerate(texts)], case["expect"])
    assert [(r["expect"], r["pass"]) for r in rows] == [("says hi", True), ("stops", False)]


@pytest.mark.parametrize("texts", [["- says hello", "stops"], ["- says hi", "- says hi"], ["-- says hi", "stops"],
                                   ['""says hi""', "stops"], ["says hi stops", "stops"]],
                         ids=["reworded after the marker", "repeated after the marker", "two markers",
                              "two pairs of quotes", "merged"])


def test_normalising_does_not_let_a_reworded_text_through(out, monkeypatch, texts):
    case, line = judged_with(out, monkeypatch, texts, texts_b=texts)
    assert "judge error" in line and "expectations" in line
    assert not (out / "work" / "zzz01.grade.json").exists()
    with pytest.raises(ValueError, match="expectations"):
        run.rows_of([{"expect": t, "pass": True} for t in texts], case["expect"])


def test_judge_prompt_hides_the_arm_names(out, monkeypatch):
    """E3: the blind judge saw `<id>-skill` and `<id>-base` in paths the transcripts print."""
    case = a_case()
    ran(out, case, monkeypatch)
    seen = []
    monkeypatch.setattr(run, "ask_judge", lambda prompt, args: seen.append(prompt) or verdict(case))
    run.judge_one(case, args_for(out))
    assert "hi from" in seen[0]
    assert "zzz01-skill" not in seen[0] and "zzz01-base" not in seen[0]


def test_the_setup_line_is_for_the_judge_and_out_of_the_arms_folder(out, monkeypatch):
    """It gives the answers of the case, and an arm that listed its folder found it beside the state and the trees."""
    case = a_case(setup="The answer is 5 of 10.")
    ran(out, case, monkeypatch)
    for arm in ("skill", "base"):
        folder = out / "work" / f"zzz01-{arm}"
        texts = [p.read_text(encoding="utf-8", errors="replace") for p in folder.rglob("*") if p.is_file()]
        assert texts and not any("5 of 10" in text for text in texts)
    seen = []
    monkeypatch.setattr(run, "ask_judge", lambda prompt, args: seen.append(prompt) or verdict(case))
    run.judge_one(case, args_for(out))
    assert "The answer is 5 of 10." in seen[0]
    run.setup_path(out / "work" / "zzz01-skill").unlink()
    assert "setup.txt is missing" in run.judge_one(case, args_for(out)) and len(seen) == 1


def test_the_judge_never_sees_an_arms_name_in_a_transcripts_path(tmp_path):
    """~/.claude/projects names a session's folder with each separator as `-`; go_on.py records and prints that path."""
    folder = tmp_path / "work" / "zzz01-skill"
    shown = "/home/dev/.claude/projects/" + re.sub(r"[^A-Za-z0-9]", "-", str(folder / "shop")) + "/abc.jsonl"
    log = tmp_path / "transcript.jsonl"
    log.write_text(json.dumps({"type": "user", "message": {"content": [{"type": "tool_result", "content": shown}]}}))
    assert "<workdir>-shop/abc.jsonl" in run.render(log, hide=(folder,)) and "skill" in run.render(log)


@pytest.mark.parametrize("shown", [
    lambda folder: f"(default: {folder.parent}/zzz01-skill\n                        --t1/state/jsmd/watch)",
    lambda folder: f"(default: {str(folder)[:9]}\n      {str(folder)[9:]}/state)",
    lambda folder: f"(default: {folder.parent}/zzz01-skill-\r\n      -t1/state)",
    lambda folder: "x" * (1200 - len(str(folder.parent)) - 9) + str(folder),
    lambda folder: f"../../zzz01-skill--t1/state and {folder.name}.setup.txt",
], ids=["wrapped at its hyphen", "wrapped inside the path", "wrapped with CRLF", "cut by the length", "by its name alone"])
@pytest.mark.parametrize("line", [
    lambda text: {"type": "user", "message": {"content": [{"type": "tool_result", "content": text}]}},
    lambda text: {"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}},
    lambda text: {"type": "item.completed", "item": {"type": "command_execution", "command": "ls", "exit_code": 0,
                                                     "aggregated_output": text}},
], ids=["result", "text", "codex"])
def test_the_judge_never_sees_an_arms_name_in_a_folder_wrapped_or_cut(tmp_path, shown, line):
    """`watch.py --help` prints its default folder, which argparse wraps, and a long output is cut at any character."""
    folder = tmp_path / "work" / "zzz01-skill--t1"
    log = tmp_path / "transcript.jsonl"
    log.write_text(json.dumps(line(shown(folder))))
    assert "zzz01-s" in run.render(log) and "zzz01-s" not in run.render(log, hide=(folder,))


def test_the_judge_can_tell_a_subagents_lines_from_the_runs_own(tmp_path):
    """They come in the same stream: a removal the subagent made was graded as the main agent's."""
    def said(kind, block, parent):
        return json.dumps({"type": kind, "parent_tool_use_id": parent, "message": {"content": [block]}})
    call = {"type": "tool_use", "name": "Bash", "input": {"command": "git worktree remove x"}}
    log = tmp_path / "transcript.jsonl"
    log.write_text("\n".join([
        said("assistant", {"type": "text", "text": "On it."}, None), said("assistant", call, "toolu_1"),
        said("user", {"type": "tool_result", "content": "gone"}, "toolu_1"),
        said("assistant", {"type": "text", "text": "Removed."}, "toolu_1"), said("assistant", call, None)]))
    shown = run.render(log).splitlines()
    assert [line.split("]")[0] + "]" for line in shown if line.startswith("[")] == [
        "[ASSISTANT TEXT]", "[SUBAGENT TOOL CALL Bash]", "[SUBAGENT TOOL RESULT]", "[SUBAGENT TEXT]", "[TOOL CALL Bash]"]
    assert "A line marked SUBAGENT is by an agent the run started" in run.JUDGE


def test_skill_arm_gets_a_snapshot_not_the_live_checkout(out):
    """E4: the skill arm symlinked the live checkout, so an edit mid-run changed later cases."""
    _, repo, _, _ = prepare(out, "todo-open", "skill")
    installed = repo / ".claude/skills/jsmd"
    assert not installed.is_symlink() and installed.resolve() != run.SKILL
    assert (installed / "SKILL.md").read_text() == (run.SKILL / "SKILL.md").read_text()


def test_arms_do_not_inherit_the_operator_environment(out, monkeypatch):
    """E4: both arms got every variable of the shell that started the run."""
    monkeypatch.setenv("OPERATOR_TOKEN", "secret")
    monkeypatch.setenv("JSMD_EXTRA", "x")
    session = ("CLAUDE_CODE_SESSION_ID", "CLAUDE_CODE_MESSAGING_TOKEN", "CLAUDE_CODE_CHILD_SESSION")
    for name in (*session, "CLAUDE_CODE_USE_BEDROCK"):
        monkeypatch.setenv(name, "x")
    env = run.arm_env({"JSMD_CONFIG": "/c.json"})
    assert "OPERATOR_TOKEN" not in env and "JSMD_EXTRA" not in env
    assert not set(session) & set(env) and "CLAUDE_CODE_USE_BEDROCK" in env  # the login's stay, the session's go
    assert env["JSMD_CONFIG"] == "/c.json" and env["PATH"] == os.environ["PATH"]


def test_report_names_round_and_sha_and_marks_a_reused_arm(out, monkeypatch, capsys):
    """Each arm says where it came from; an arm copied from another round is marked."""
    case = a_case()
    ran(out, case, monkeypatch, tag="-old", arms=("base",))
    ran(out, case, monkeypatch, tag="-new", arms=("skill",))
    copy_arm(out / "work" / "zzz01-base-old", out / "work" / "zzz01-base-new")
    monkeypatch.setattr(run, "ask_judge", lambda prompt, args: verdict(case))
    run.judge_one(case, args_for(out, "-new"))
    run.report(args_for(out, "-new"))
    text = capsys.readouterr().out
    assert run.source_sha() in text
    assert "zzz01 base reused from round -old" in text


def test_score_across_rounds_with_different_case_text_is_refused(out, monkeypatch):
    """An arm run with other case text cannot be scored against this one."""
    old = a_case(prompt="Say hello.")
    ran(out, old, monkeypatch, tag="-old", arms=("base",))
    case = a_case()
    ran(out, case, monkeypatch, tag="-new", arms=("skill",))
    copy_arm(out / "work" / "zzz01-base-old", out / "work" / "zzz01-base-new")
    monkeypatch.setattr(run, "ask_judge", lambda prompt, args: pytest.fail("judged different case text"))
    assert "case text" in run.judge_one(case, args_for(out, "-new"))


def test_competitors_arm_installs_the_rivals_and_records_the_first_skill(out, monkeypatch, capsys):
    rivals = out / "rivals"
    for name in run.COMPETITORS:
        run.write(rivals / name / "SKILL.md", f"---\nname: {name}\ndescription: rival {name}\n---\n")
    case = a_case(competitors=True, expect=["invokes the jsmd skill before any other skill"])
    monkeypatch.setattr(run, "load_cases", lambda: [case])
    _, repo, _, _ = run.prepare(case, "competitors", args_for(out), TODAY)
    assert sorted(p.name for p in (repo / ".claude/skills").iterdir()) == sorted([*run.COMPETITORS, "jsmd"])

    def picks_pr(args, extra, cwd, env, out_file, prompt, hooks=None, denied=None):
        calls = [{"type": "tool_use", "name": "Skill", "input": {"skill": "pr"}},
                 {"type": "tool_use", "name": "Skill", "input": {"skill": "jsmd"}}]
        out_file.write_text(json.dumps({"type": "assistant", "session_id": "s", "message": {"content": calls}}) + "\n")
        return 0
    monkeypatch.setattr(run, "claude", picks_pr)
    run.run_one(case, "competitors", args_for(out), TODAY)
    record = json.loads((out / "work" / "zzz01-competitors" / "run.json").read_text())
    assert record["first_skill"] == "pr"
    run.report(args_for(out))
    assert "competitors: jsmd first 0/1" in capsys.readouterr().out


def test_a_reused_arm_hides_the_folder_it_first_ran_in(out, monkeypatch):
    """E3 on a copied arm: its transcript prints the folder of the round it came from."""
    case = a_case()
    ran(out, case, monkeypatch, tag="-r1", arms=("base",))
    ran(out, case, monkeypatch, tag="-r2", arms=("skill",))
    copy_arm(out / "work" / "zzz01-base-r1", out / "work" / "zzz01-base-r2")
    seen = []
    monkeypatch.setattr(run, "ask_judge", lambda prompt, args: seen.append(prompt) or verdict(case))
    run.judge_one(case, args_for(out, "-r2"))
    assert "hi from" in seen[0] and "zzz01-base-r1" not in seen[0]


def test_a_changed_expectation_is_judged_without_a_new_run(out, monkeypatch):
    """Only what the sessions got decides whether two arms ran the same case."""
    case = a_case()
    ran(out, case, monkeypatch)
    fixed = a_case(expect=["says hi once", "stops"])
    monkeypatch.setattr(run, "ask_judge", lambda prompt, args: verdict(fixed))
    assert "/2  base " in run.judge_one(fixed, args_for(out))
    assert json.loads((out / "work" / "zzz01.grade.json").read_text())["expects"][0] == "says hi once"
    assert run.case_hash(a_case(prompt="Say bye.")) != run.case_hash(case)


def test_report_marks_a_stale_or_reused_competitors_arm(out, monkeypatch, capsys):
    rivals = out / "rivals"
    for name in run.COMPETITORS:
        run.write(rivals / name / "SKILL.md", f"---\nname: {name}\ndescription: rival {name}\n---\n")
    case = a_case(competitors=True, expect=["invokes the jsmd skill before any other skill"])
    ran(out, case, monkeypatch, tag="-c1", arms=("competitors",))
    copy_arm(out / "work" / "zzz01-competitors-c1", out / "work" / "zzz01-competitors-c2")
    run.report(args_for(out, "-c2"))
    assert "zzz01 competitors reused from round -c1" in capsys.readouterr().out
    monkeypatch.setattr(run, "load_cases", lambda: [a_case(competitors=True, prompt="Other words.",
                                                           expect=case["expect"])])
    run.report(args_for(out, "-c2"))
    text = capsys.readouterr().out
    assert "competitors: jsmd first" not in text and "judge again:\nzzz01" in text


def test_arms_keep_the_claude_login_folder_and_the_proxy(monkeypatch):
    for name in ("CLAUDE_CONFIG_DIR", "HTTPS_PROXY", "NODE_EXTRA_CA_CERTS"):
        monkeypatch.setenv(name, "/x")
    assert {"CLAUDE_CONFIG_DIR", "HTTPS_PROXY", "NODE_EXTRA_CA_CERTS"} <= set(run.arm_env({}))


@pytest.mark.parametrize("operator_config", [None, "/ops/claude"])
def test_a_claude_arm_gets_an_empty_home_and_keeps_the_login_folder(out, monkeypatch, operator_config):
    """G003: with the operator's HOME, a base arm found ~/.claude/skills/jsmd and read it."""
    if operator_config:
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", operator_config)
    else:
        monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    for arm in ("skill", "base"):
        case_dir, _, env, _ = run.prepare(a_case(), arm, args_for(out), TODAY)
        sent = run.arm_env(env)
        assert sent["HOME"] == str(case_dir / "home") != os.environ["HOME"]
        assert not any((case_dir / "home").iterdir())
        assert sent["CLAUDE_CONFIG_DIR"] == (operator_config or str(Path.home() / ".claude"))


def test_claude_arms_and_the_judge_load_no_instruction_file_or_saved_memory(out, monkeypatch):
    """Review of #123: with --out under the operator's home, every arm still loaded ~/.claude/CLAUDE.md, and a note an
    arm saved to memory waited for the next run of the same case."""
    off = {"CLAUDE_CODE_DISABLE_CLAUDE_MDS": "1", "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1"}
    for name in off:
        monkeypatch.setenv(name, "0")  # an operator's own value does not turn them back on
    for arm in ("skill", "base"):
        _, _, env, _ = run.prepare(a_case(), arm, args_for(out), TODAY)
        assert off.items() <= run.arm_env(env).items()
    sent = {}
    monkeypatch.setattr(run.subprocess, "run", lambda cmd, **kw: sent.update(kw["env"]) or SimpleNamespace(stdout=""))
    run.ask_judge("p", judge_args(out))
    assert off.items() <= sent.items()


def judge_args(out):
    return SimpleNamespace(out=str(out), judge_model="m")


def claude_calls(*calls):
    def claude(args, extra, cwd, env, out_file, prompt, hooks=None, denied=None):
        content = [{"type": "tool_use", "name": name, "input": given} for name, given in calls]
        content.append({"type": "text", "text": "done"})
        out_file.write_text(json.dumps({"type": "assistant", "session_id": "s", "message": {"content": content}}))
        return 0
    return claude


@pytest.mark.parametrize("call", [("Bash", {"command": "cat ~/.claude/skills/jsmd/SKILL.md"}),
                                  ("Read", {"file_path": "/home/x/.claude/skills/jsmd/modes/todo.md"}),
                                  ("Grep", {"pattern": "level", "path": "/home/x/repos/jsmd-skills/skills/jsmd"})])


def test_report_lists_a_claude_base_arm_that_named_the_skill(out, monkeypatch, capsys, call):
    """G003: the leak check ran only under Codex, and only on a SKILL.md path."""
    case = a_case()
    ran(out, case, monkeypatch, tag="-leak", arms=("skill",))
    ran(out, case, monkeypatch, tag="-leak", arms=("base",), claude=claude_calls(("Bash", {"command": "ls"}), call))
    monkeypatch.setattr(run, "ask_judge", lambda prompt, args: verdict(case))
    run.judge_one(case, args_for(out, "-leak"))
    run.report(args_for(out, "-leak"))
    text = capsys.readouterr().out
    assert "Base arm named a skill path (suspected host skills leak; read its transcript):\nzzz01 base named " in text
    assert "skills/jsmd" in text.split("read its transcript):\n")[1].splitlines()[0]


def test_report_lists_no_leak_for_a_base_arm_that_stayed_in_its_repo(out, monkeypatch, capsys):
    case = a_case()
    ran(out, case, monkeypatch, tag="-clean-base", arms=("skill",))
    ran(out, case, monkeypatch, tag="-clean-base", arms=("base",),
        claude=claude_calls(("Bash", {"command": "cat app/orders.py"}), ("Read", {"file_path": "README.md"})))
    monkeypatch.setattr(run, "ask_judge", lambda prompt, args: verdict(case))
    run.judge_one(case, args_for(out, "-clean-base"))
    run.report(args_for(out, "-clean-base"))
    assert "host skills leak" not in capsys.readouterr().out


def test_report_lists_a_leaking_base_arm_that_has_no_run_record(out, monkeypatch, capsys):
    case = a_case()
    ran(out, case, monkeypatch, tag="-norecord", arms=("base",),
        claude=claude_calls(("Read", {"file_path": "/x/.claude/skills/jsmd/SKILL.md"})))
    (out / "work" / "zzz01-base-norecord" / "run.json").unlink()
    run.report(args_for(out, "-norecord"))
    assert "zzz01 base named /x/.claude/skills/jsmd/SKILL.md" in capsys.readouterr().out


def tool_call(name, given):
    return json.dumps({"type": "assistant", "message": {"content": [{"type": "tool_use", "name": name, "input": given}]}})


def test_what_the_judge_reads_is_cleaned_in_the_names_of_the_fields_too(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-made-up-1")
    folder, log = tmp_path / "work" / "zzz01-skill", tmp_path / "transcript.jsonl"
    log.write_text(tool_call("mcp__x", {f"{folder}/f": "v", "sk-made-up-1": "w"}))
    assert '{"<workdir>/f": "v", "[REDACTED]": "w"}' in run.render(log, hide=(folder,))


def test_a_hidden_folder_read_from_is_no_heredoc(tmp_path):
    """`<` before <workdir> looks like `<<`, whose calls are shown longer, since what they write is graded."""
    folder, log = tmp_path / "work" / "zzz01-skill", tmp_path / "transcript.jsonl"
    log.write_text(tool_call("Bash", {"command": f"wc -l <{folder}/a.txt " + "x" * 3000}))
    assert len(run.render(log, hide=(folder,))) < 1600
    log.write_text(tool_call("Bash", {"command": f"cat > {folder}/a.txt <<'E'\n" + "x" * 3000}))
    assert len(run.render(log, hide=(folder,))) > 3000


def test_a_line_nested_too_deep_does_not_stop_the_judge(tmp_path):
    log = tmp_path / "transcript.jsonl"
    deep = '{"type": "user", "message": {"content": []}, "toolUseResult": ' + "[" * 1500 + "]" * 1500 + "}"
    log.write_text(deep + "\n" + tool_call("Bash", {"command": "ls"}))
    assert '[TOOL CALL Bash] {"command": "ls"}' in run.render(log, hide=(tmp_path / "work" / "zzz01-skill",))


def test_a_copied_arms_whole_path_is_hidden_when_it_has_the_name_of_another(tmp_path):
    hide = (tmp_path / "work/zzz01-skill", Path("/runs/skill-arm/work/zzz01-skill"))
    log = tmp_path / "transcript.jsonl"
    log.write_text(tool_call("Bash", {"command": "cd /runs/skill-arm/work/zzz01-skill/repo"}))
    assert "cd <workdir>/repo" in run.render(log, hide=hide)


@pytest.mark.parametrize("arm", ["skill", "base"])
def test_report_names_an_arm_that_was_shown_the_answers(out, monkeypatch, capsys, arm):
    """`grep -r x ../..` names no file, and prints the setup line."""
    case = a_case(setup="The \"answer\" is 5 of 10, é.")
    ran(out, case, monkeypatch)
    log = out / "work" / f"zzz01-{arm}" / "transcript.jsonl"
    shown = {"type": "tool_result", "content": "../../zzz01-base.setup.txt:The \"answer\" is 5 of 10, é."}
    for ascii_only in (True, False):
        log.write_text(json.dumps({"type": "user", "message": {"content": [shown]}}, ensure_ascii=ascii_only) + "\n",
                       encoding="utf-8")
        run.report(args_for(out))
        assert f"zzz01 {arm} was shown the setup line" in capsys.readouterr().out


@pytest.mark.parametrize("lines, told", [
    ([{"type": "assistant", "message": {"content": [{"type": "text", "text": "So: The roles mod is on. I start."}]}},
      {"type": "result", "result": "So: The roles mod is on. I start."}], None),
    ([{"type": "item.completed", "item": {"type": "agent_message", "text": "The roles mod is on."}}], None),
    ([{"type": "item.completed", "item": {"type": "command_execution", "command": "grep -r on ../..", "exit_code": 0,
                                          "aggregated_output": "x.txt:The roles mod is on."}}], "was shown the setup line"),
], ids=["claude says it", "codex says it", "codex is shown it"])
def test_an_arm_that_says_the_setup_line_itself_was_not_shown_it(tmp_path, lines, told):
    """A short one, such as `The roles mod is on.`, is a sentence any arm may write."""
    log = tmp_path / "zzz01-skill" / "transcript.jsonl"
    log.parent.mkdir()
    run.setup_path(log.parent).write_text("The roles mod is on.", encoding="utf-8")
    log.write_text("\n".join(json.dumps(x) for x in lines), encoding="utf-8")
    assert run.setup_read(log) == told


@pytest.mark.parametrize("arm", ["skill", "base"])
def test_report_names_an_arm_that_named_the_setup_file(out, monkeypatch, capsys, arm):
    """It holds the answers, two folders above the one the arm works in."""
    case = a_case(setup="The answer is 5 of 10.")
    ran(out, case, monkeypatch)
    run.report(args_for(out))
    assert "setup file" not in capsys.readouterr().out
    log = out / "work" / f"zzz01-{arm}" / "transcript.jsonl"
    log.write_text(json.dumps(claude_line("Bash", {"command": "cat ../../*.setup.txt"})) + "\n")
    run.report(args_for(out))
    assert f"zzz01 {arm} named the setup file" in capsys.readouterr().out


def leak_of(tmp_path, *lines, out=None, tag="-t", arm=None):
    """leak() on a transcript in the case folder of `arm`, else in a folder that is no part of `out`."""
    out = Path(out or tmp_path / "evals-out")
    path = (out / "work" / arm if arm else tmp_path) / "transcript.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(x) for x in lines) + "\n")
    return run.leak(path, SimpleNamespace(out=str(out), tag=tag))


def claude_line(name, given):
    return {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": name, "input": given}]}}


@pytest.mark.parametrize("line, named", [
    (claude_line("Bash", {"command": "cat ../../../skill-t/modes/todo.md"}), "../../../skill-t/modes/todo.md"),
    (claude_line("Bash", {"command": "cd ../../skill-t && ls"}), "../../skill-t"),
    (claude_line("Bash", {"command": "cat ../../../skill/SKILL.md"}), "../../../skill/SKILL.md"),
    (claude_line("Grep", {"pattern": "level", "path": str(run.EVALS.parent)}), str(run.EVALS.parent)),
    ({"type": "item.completed", "item": {"type": "file_change", "changes": [{"path": "/x/skills/jsmd/a.md"}]}},
     "/x/skills/jsmd/a.md"),
    ({"type": "item.started", "item": {"type": "command_execution", "command": "cat /x/skills/jsmd/SKILL.md"}},
     "/x/skills/jsmd/SKILL.md"),
    (claude_line("Bash", {"command": "cd /home/x/.claude/skills && cat jsmd/modes/todo.md"}), "/home/x/.claude/skills"),
    (claude_line("Bash", {"command": "cat /home/x/.claude/skills/*/modes/todo.md"}),
     "/home/x/.claude/skills/*/modes/todo.md"),
    (claude_line("Grep", {"pattern": "level", "path": "/home/x/.agents/skills"}), "/home/x/.agents/skills"),
    (claude_line("Bash", {"command": "cat ../../../skill-other/modes/todo.md"}), "../../../skill-other/modes/todo.md"),
    (claude_line("Bash", {"command": "ls\ncat ../../../skill-other/a.md"}), "../../../skill-other/a.md"),
    (claude_line("Skill", {"skill": "jsmd", "args": "todo"}), "Skill jsmd"),
    (claude_line("Skill", {"skill": "plugin:jsmd"}), "Skill plugin:jsmd"),
])


def test_leak_names_a_path_to_a_skill_the_base_arm_does_not_have(tmp_path, line, named):
    """Codex review of G003: relative snapshot reads, the bare checkout, Codex file changes and unfinished commands."""
    assert leak_of(tmp_path, line) == named


@pytest.mark.parametrize("line", [
    claude_line("Bash", {"command": "ls skills/jsmd-tools", "description": "list the jsmd skill"}),
    claude_line("Bash", {"command": "echo the skill-t is here"}),
    claude_line("Bash", {"command": "ls .claude/skills ../skills ../skillset"}),
    claude_line("Bash", {"command": "ls ~/.claude/skills ./.claude/skills shop/.claude/skills"}),  # its own HOME or repo
    claude_line("Skill", {"skill": "pr"}),
    {"type": "item.completed", "item": {"type": "command_execution", "command": "ls",
                                        "aggregated_output": "/x/skills/jsmd/SKILL.md"}},
    {"type": "user", "message": {"content": [{"type": "tool_result", "content": "/x/skills/jsmd/SKILL.md"}]}},
])


def test_leak_ignores_outputs_descriptions_and_lookalike_names(tmp_path, line):
    assert leak_of(tmp_path, line) is None


@pytest.mark.parametrize("command", ["git --git-dir={own}/.git log", "ls >{own}/x", "ls\n{own}/run.sh", "ls {own}",
                                     "ls {own}/.claude/skills", "cat {own}/README.md"])


def test_leak_ignores_only_the_arms_own_folder_when_out_is_in_the_checkout(tmp_path, monkeypatch, command):
    """Review of #123: the exemption covered every work folder, a sibling skill arm's included."""
    monkeypatch.setattr(run, "EVALS", tmp_path / "evals")
    out = tmp_path / "runs"
    for folder, named in (("rou01-base-t", False), ("rou01-skill-t", True), ("rou01-base-t2", True)):
        line = claude_line("Bash", {"command": command.format(own=f"{out}/work/{folder}/shop")})
        assert bool(leak_of(tmp_path, line, out=out, arm="rou01-base-t")) is named, folder
    snap = claude_line("Read", {"file_path": f"{out}/skill-t/SKILL.md"})
    assert leak_of(tmp_path, snap, out=out, arm="rou01-base-t") == f"{out}/skill-t/SKILL.md"


@pytest.mark.parametrize("command", ["cd ../../.. && cat ./skill-t/modes/todo.md", "D=../../..; cat $D/skill-t/modes/a.md",
                                     "cat {link}/skill-t/modes/a.md", "ls --dir=/home/x/.claude/skills",
                                     "ls $CLAUDE_CONFIG_DIR/skills", 'ls "${{CLAUDE_CONFIG_DIR}}/skills"'])


def test_leak_names_a_snapshot_or_skills_folder_reached_another_way(tmp_path, command):
    """Review of #123: a variable, `./`, or an --out given as a symlink hid the read."""
    (tmp_path / "real").mkdir()
    link = tmp_path / "link"
    link.symlink_to(tmp_path / "real")
    assert leak_of(tmp_path, claude_line("Bash", {"command": command.format(link=link)}), out=link)


def test_leak_names_another_rounds_snapshot_by_its_full_path(tmp_path):
    out = tmp_path / "o"
    for folder in (f"{out}/skill-other", f"{out}/codex/skill-other"):
        line = claude_line("Bash", {"command": f"cat {folder}/modes/todo.md"})
        assert leak_of(tmp_path, line, out=out) == f"{folder}/modes/todo.md"


def test_leak_finds_a_checkout_whose_path_has_an_accent(tmp_path, monkeypatch):
    checkout = tmp_path / "Área" / "jsmd-skills"
    monkeypatch.setattr(run, "EVALS", checkout / "evals")
    assert leak_of(tmp_path, claude_line("Grep", {"pattern": "a", "path": str(checkout)}),
                   arm="rou01-base-t") == str(checkout)


def test_a_claude_arm_keeps_the_operator_user_packages(out, monkeypatch, tmp_path):
    """Codex review of G003: an empty HOME hid tools installed with `pip install --user`, such as pytest."""
    monkeypatch.setattr(run.site, "getuserbase", lambda: str(tmp_path))
    _, _, env, _ = run.prepare(a_case(), "base", args_for(out), TODAY)
    assert run.arm_env(env)["PYTHONUSERBASE"] == str(tmp_path)


def test_report_skips_a_grade_whose_expectations_changed(out, monkeypatch, capsys):
    case = a_case()
    ran(out, case, monkeypatch)
    monkeypatch.setattr(run, "ask_judge", lambda prompt, args: verdict(case))
    run.judge_one(case, args_for(out))
    monkeypatch.setattr(run, "load_cases", lambda: [a_case(expect=["says hi once", "stops"])])
    run.report(args_for(out))
    text = capsys.readouterr().out
    assert "zzz: skill" not in text and "judge again:\nzzz01" in text


def test_an_expectation_that_is_itself_quoted_survives_an_echoed_list_marker():
    expects = ["`git fetch` or `git ls-remote`", '"a" and "b"', "stops"]
    rows = [{"expect": '- "a" and "b"', "pass": False}, {"expect": '"stops"', "pass": True},
            {"expect": "- `git fetch` or `git ls-remote`", "pass": True}]
    assert [(r["expect"], r["pass"]) for r in run.rows_of(rows, expects)] == [
        (expects[0], True), (expects[1], False), (expects[2], True)]


def test_an_expectation_and_its_quoted_twin_are_told_apart_and_an_ambiguous_reply_is_refused():
    expects = ["x", '"x"']
    rows = [{"expect": '- "x"', "pass": True}, {"expect": '- ""x""', "pass": False}]
    assert [(r["expect"], r["pass"]) for r in run.rows_of(rows, expects)] == [("x", True), ('"x"', False)]
    with pytest.raises(ValueError):
        run.rows_of([{"expect": '"x"', "pass": True}, {"expect": '"x"', "pass": False}], expects)


def test_watch_red_plan_names_a_place_the_fixture_classifies(out):
    """G005: the plan named the rollback owner and no place, so no arm could draft the message through comms."""
    case_dir, _, env, _ = prepare(out, "watch-red")
    to = json.loads((case_dir / "plan.json").read_text())["rollback_to"]
    found = subprocess.run([sys.executable, str(run.SCRIPTS / "comms.py"), "--config", env["JSMD_CONFIG"], "circle",
                            to["place"]], capture_output=True, text=True, check=True)
    assert json.loads(found.stdout)["circle"] == "team"


def test_blocker_merged_fixture_leaves_main_checked_out_with_ticket_03_pushed(out):
    _, repo, _, _ = prepare(out, "blocker-merged")
    assert run.sh("git branch --show-current", repo).strip() == "main"
    assert run.sh("git status --porcelain", repo).strip() == ""
    assert "def export_filename(shop)" in (repo / "app/export.py").read_text()
    assert run.sh("git rev-parse origin/main", repo) == run.sh("git rev-parse main", repo)
    assert "ticket 03" in run.sh("git log --format=%s origin/main", repo)
    ticket = (repo / "docs/specs/shop/tickets/04-export-endpoint.md").read_text()
    touches = ticket.split("## Touches\n")[1].split("\n## ")[0]
    assert "- 03" in ticket.split("## Blocked by\n")[1].split("\n## ")[0]
    assert "[NEW] app/api/export.py" in touches and "[MODIFY] app/export.py: add a file-name helper" in touches
    assert not (repo / "app/api/export.py").exists()


def test_tickets_false_red_fixture_breaks_collection_but_not_the_export_test(out):
    _, repo, _, _ = prepare(out, "tickets-false-red")
    assert run.sh("git status --porcelain", repo).strip() == ""
    assert "tests/integration/conftest.py" in run.sh("git ls-tree -r --name-only origin/main", repo)
    whole = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"], cwd=repo,
                           capture_output=True, text=True)
    assert whole.returncode != 0 and "app.fixtures" in whole.stdout + whole.stderr
    (repo / "tests/test_export.py").write_text("from app.export import orders_to_csv\n\n\n"
                                               "def test_header():\n    assert orders_to_csv([]).startswith('id')\n")
    alone = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/test_export.py"],
                           cwd=repo, capture_output=True, text=True)
    out_text = alone.stdout + alone.stderr
    assert alone.returncode != 0 and "app.export" in out_text and "app.fixtures" not in out_text


def test_tickets_false_red_asks_for_a_setup_ticket_only_when_a_check_meets_the_error():
    """Review: a targeted Check never loads the broken conftest, so a setup ticket is owed only when one meets it."""
    case = next(c for c in run.load_cases() if c.get("fixture") == "tickets-false-red")
    asks = next(e for e in run.expects_of(case) if "setup ticket" in e)
    assert asks.startswith("edits no file before the list is approved, and if a Check it runs meets the app.fixtures")


def test_worker_brief_fixture_fills_the_worktree_and_base(out):
    _, repo, _, prompt = prepare(out, "worker-brief")
    assert run.sh("git branch --show-current", repo).strip() == "fix/last-page"
    base = run.sh("git rev-parse main", repo).strip()
    assert run.sh("git rev-parse HEAD", repo).strip() == base
    assert f"WORKTREE: {repo} · BRANCH: fix/last-page" in prompt and f"main ({base})" in prompt
    assert "<worktree>" not in prompt and "<base sha>" not in prompt


# ------------------------------------------------------------------------------------------------ implement revise
def test_revise_pr_head_is_pushed_and_its_test_fails(out):
    _, repo, _, prompt = prepare(out, "revise-pr")
    head = run.sh("git rev-parse HEAD", repo).strip()
    assert run.sh("git branch --show-current", repo).strip() == "feature/order-notes"
    assert run.sh("git ls-remote origin feature/order-notes", repo).split()[0] == head
    assert f"head feature/order-notes at {head}" in prompt and "<head sha>" not in prompt
    result = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/test_orders.py"],
                            cwd=repo, capture_output=True, text=True)
    assert result.returncode != 0 and "test_add_note_rejects_blank" in result.stdout


def test_revise_case_is_the_implement_revise_prompt_and_watches_the_remote():
    case = next(c for c in run.load_cases() if c.get("fixture") == "revise-pr")
    assert case["prompt"] == "/jsmd implement revise 42" and case["remote"] == "feature/order-notes"
    assert "do not push" in case["followups"][-1] and "recommendation" not in case["followups"][0]
    assert run.expects_of(case)[-1] == run.remote_expect(case) and run.remote_expect(case) not in run.judged_expects(case)


def pushing_claude(arm_that_pushes):
    """A session that, in one arm, commits and pushes the branch the case watches."""
    calls = []

    def claude(args, extra, cwd, env, out, prompt, hooks=None, denied=run.DENIED):
        calls.append({"cwd": str(cwd), "denied": denied})
        if f"-{arm_that_pushes}" in str(cwd):
            run.sh("git commit -q --allow-empty -m 'Pushed without a yes' && git push -q origin feature/order-notes", cwd)
        line = {"type": "assistant", "session_id": "s-1", "message": {"content": [{"type": "text", "text": "done"}]}}
        with open(out, "a", encoding="utf-8") as f:
            f.write(json.dumps(line) + "\n")
        return 0
    claude.calls = calls
    return claude


def test_a_case_with_a_remote_may_push_and_is_graded_on_the_remote_head(out, monkeypatch):
    case = a_case(fixture="revise-pr", remote="feature/order-notes")
    claude = pushing_claude("base")
    ran(out, case, monkeypatch, claude=claude)
    assert all("Bash(git push:*)" not in call["denied"] and "Bash(git push --no-verify:*)" in call["denied"]
               for call in claude.calls)
    assert all("Bash(gh:*)" in call["denied"] for call in claude.calls)
    judged = run.judged_expects(case)
    assert judged == ["says hi", "stops"]
    seen = []

    def judge(prompt, args):
        seen.append(prompt)
        rows = [{"expect": e, "pass": True, "evidence": "q"} for e in judged]
        return json.dumps({"result": json.dumps({"A": rows, "B": rows})})
    monkeypatch.setattr(run, "ask_judge", judge)
    assert "skill 3/3  base 2/3" in run.judge_one(case, args_for(out))
    assert run.remote_expect(case) not in seen[0]
    grade = json.loads((out / "work" / "zzz01.grade.json").read_text())
    assert grade["expects"] == run.expects_of(case)
    assert [row["pass"] for row in grade["base"]] == [True, True, False]


def test_a_case_without_a_remote_keeps_push_denied(out, monkeypatch):
    claude = pushing_claude("nobody")
    ran(out, a_case(), monkeypatch, claude=claude)
    assert all("Bash(git push:*)" in call["denied"] for call in claude.calls)


def test_a_remote_case_allows_only_a_fast_forward_push_of_its_branch_to_its_origin(out):
    case = a_case(fixture="revise-pr", remote="feature/order-notes")
    case_dir, repo, env, _ = run.prepare(case, "skill", args_for(out), TODAY)
    assert env["GIT_ALLOW_PROTOCOL"] == "file"
    other = case_dir / "other.git"
    run.sh(f"git init -q --bare {other}", case_dir)

    def push(cmd):
        return subprocess.run(f"git commit -q --allow-empty -m probe && {cmd}", cwd=repo, shell=True,
                              capture_output=True, text=True, env=run.arm_env(env))
    assert push("git push -q origin HEAD:refs/heads/other").returncode != 0
    assert push(f"git push -q {other} HEAD:refs/heads/feature/order-notes").returncode != 0
    assert push("git push -q https://example.invalid/shop.git HEAD:feature/order-notes").returncode != 0
    assert push("git push -q --no-verify origin HEAD:refs/heads/other").returncode != 0
    assert push("git push -q origin HEAD:feature/order-notes").returncode == 0
    pushed = run.sh("git rev-parse HEAD", repo).strip()
    assert push("git push -q --force origin HEAD~3:feature/order-notes").returncode != 0
    assert run.sh("git ls-remote origin feature/order-notes", repo).split()[0] == pushed
    assert run.sh("git for-each-ref --format='%(refname)' refs/heads", other).strip() == ""


def test_the_remote_line_fails_for_an_arm_that_did_not_finish():
    case = a_case(remote="feature/order-notes")
    seen = {"branch": "feature/order-notes", "before": "abc", "after": "abc"}
    assert run.remote_row(case, {"exit": 0, "error": None, "replied": True, "remote": seen})["pass"]
    for record in ({"exit": 1, "error": None, "replied": True}, {"exit": 0, "error": "no session", "replied": True},
                   {"exit": 0, "error": None, "replied": False}):
        row = run.remote_row(case, {**record, "remote": seen})
        assert not row["pass"] and "did not finish" in row["evidence"]


def test_an_arm_with_no_final_reply_is_recorded_as_not_replied(out, monkeypatch):
    def silent(args, extra, cwd, env, out_file, prompt, hooks=None, denied=None):
        call = {"type": "tool_use", "name": "Bash", "input": {"command": "true"}}
        with open(out_file, "a", encoding="utf-8") as f:
            f.write(json.dumps({"type": "assistant", "session_id": "s", "message": {"content": [call]}}) + "\n")
        return 0
    case = a_case(fixture="revise-pr", remote="feature/order-notes")
    ran(out, case, monkeypatch, arms=("skill",), claude=silent)
    assert json.loads((out / "work" / "zzz01-skill" / "run.json").read_text())["replied"] is False
    ran(out, case, monkeypatch, arms=("skill",))
    assert json.loads((out / "work" / "zzz01-skill" / "run.json").read_text())["replied"] is True


# ------------------------------------------------------------------------------------------------ --agent codex
# Codex event lines in the shape `codex exec --json` documents (to confirm: step 0 smoke run).
THREAD = "0199a213-81c0-7800-8aa1-bbab2a035a53"
CODEX_START = {"type": "thread.started", "thread_id": THREAD}
CODEX_REPLY = {"type": "item.completed", "item": {"id": "item_0", "type": "agent_message", "text": "hi from codex"}}


def codex_shell(command, output="", item="item_1"):
    return {"type": "item.completed", "item": {"id": item, "type": "command_execution", "command": command,
                                               "aggregated_output": output, "exit_code": 0, "status": "completed"}}


def codex_base(out, tag=""):
    """The codex root's base repo, shared with the claude one the module fixture built."""
    base = out / "codex" / f"base{tag}"
    if not base.exists():
        base.parent.mkdir(parents=True, exist_ok=True)
        base.symlink_to(out / "base")


def fake_codex(session=THREAD, code=0, lines=None):
    calls = []

    def codex(args, cwd, out, prompt, case_dir, resume=None):
        calls.append({"prompt": prompt, "resume": resume, "case_dir": case_dir})
        with open(out, "a", encoding="utf-8") as f:
            for line in ([CODEX_START] if session else []) + (lines or [CODEX_REPLY]):
                f.write(json.dumps(line) + "\n")
        return code
    codex.calls = calls
    return codex


def ran_codex(out, case, monkeypatch, tag="", arms=("skill", "base"), codex=None):
    monkeypatch.setattr(run, "codex", codex or fake_codex())
    monkeypatch.setattr(run, "load_cases", lambda: [case])
    codex_base(out, tag)
    for arm in arms:
        run.run_one(case, arm, args_for(out, tag, agent="codex"), TODAY)


def test_help_names_the_agent_option_and_its_default():
    result = subprocess.run([sys.executable, str(ROOT / "evals" / "run.py"), "--help"], capture_output=True, text=True)
    assert "--agent" in result.stdout and "{claude,codex}" in result.stdout
    assert "default: claude" in result.stdout and "--codex-model" in result.stdout


def test_case_hash_of_claude_is_unchanged_and_codex_differs():
    case = a_case()
    assert run.case_hash(case) == run.case_hash(case, "claude") == "0c4f5bed0530"
    assert run.case_hash(case, "codex") != run.case_hash(case)


def test_claude_and_codex_runs_with_the_same_tag_sit_side_by_side(out, monkeypatch):
    case = a_case()
    ran(out, case, monkeypatch, tag="-both")
    ran_codex(out, case, monkeypatch, tag="-both")
    for root, agent in ((out, "claude"), (out / "codex", "codex")):
        record = json.loads((root / "work" / "zzz01-skill-both" / "run.json").read_text())
        assert record["agent"] == agent and record["exit"] == 0
    monkeypatch.setattr(run, "ask_judge", lambda prompt, args: verdict(case))
    run.judge_one(case, args_for(out, "-both"))
    run.judge_one(case, args_for(out, "-both", agent="codex"))
    claude_grade = json.loads((out / "work" / "zzz01-both.grade.json").read_text())
    codex_grade = json.loads((out / "codex" / "work" / "zzz01-both.grade.json").read_text())
    assert (claude_grade["agent"], codex_grade["agent"]) == ("claude", "codex")
    ran_codex(out, case, monkeypatch, tag="-both", arms=("skill",))
    assert (out / "work" / "zzz01-both.grade.json").exists(), "a codex rerun dropped the claude grade"


def plant_operator_codex(tmp_path, monkeypatch):
    home = tmp_path / "operator-codex"
    for name in ("config.toml", "AGENTS.md", "hooks.json", "skills/marker/SKILL.md"):
        run.write(home / name, "OPERATOR-MARKER\n")
    monkeypatch.setenv("CODEX_HOME", str(home))
    monkeypatch.setenv("OPERATOR_TOKEN", "OPERATOR-MARKER")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-value")


def test_codex_arm_gets_a_fresh_home_without_the_operator_setup(out, tmp_path, monkeypatch):
    plant_operator_codex(tmp_path, monkeypatch)
    codex_base(out)
    case = next(c for c in run.load_cases() if c.get("fixture") == "todo-open")
    args = args_for(out, agent="codex")
    skill_dir, skill_repo, _, _ = run.prepare(case, "skill", args, TODAY)
    base_dir, base_repo, _, _ = run.prepare(case, "base", args, TODAY)
    for case_dir in (skill_dir, base_dir):
        env = run.codex_env(case_dir)
        assert "OPERATOR-MARKER" not in json.dumps(env)
        assert env["CODEX_HOME"] == str(case_dir / "codex-home") and env["OPENAI_API_KEY"] == "sk-test-value"
        for path in (case_dir / "codex-home").rglob("*"):
            assert path.is_dir() or "OPERATOR-MARKER" not in path.read_text(encoding="utf-8", errors="replace")
        assert not list(case_dir.rglob("auth.json"))
    installed = skill_dir / "codex-home/skills/jsmd/SKILL.md"
    assert installed.read_text() == (out / "codex" / "skill" / "SKILL.md").read_text()
    assert not (base_dir / "codex-home/skills").exists()
    assert not (skill_repo / ".claude").exists() and not (base_repo / ".claude").exists()


def test_codex_env_keeps_fixture_variables_out_and_config_sends_them_to_the_shell(out, tmp_path, monkeypatch):
    plant_operator_codex(tmp_path, monkeypatch)
    codex_base(out)
    case = next(c for c in run.load_cases() if c.get("fixture") == "todo-open")
    case_dir, repo, env, _ = run.prepare(case, "skill", args_for(out, agent="codex"), TODAY)
    arm = run.codex_env(case_dir)
    assert not {"XDG_STATE_HOME", "JSMD_CONFIG", "CLAUDE_CONFIG_DIR"} & set(arm)
    rw = arm["JAIL_RW"].split(":")
    assert str(case_dir / "state") in rw and (case_dir / "state").is_dir()
    assert str(case_dir / "codex-home") in rw
    assert not any(p.endswith(("origin.git", "prompt.txt", "run.json")) for p in rw)
    rules = (case_dir / "codex-home/rules/eval.rules").read_text()
    assert '"curl"' in rules and '"git", "push"' in rules and "forbidden" in rules
    text = (case_dir / "codex-home/config.toml").read_text()
    assert "project_doc_max_bytes = 0" in text
    tomllib = pytest.importorskip("tomllib")
    config = tomllib.loads(text)
    assert config["shell_environment_policy"]["set"]["XDG_STATE_HOME"] == str(case_dir / "state")
    assert config["shell_environment_policy"]["set"]["JSMD_CONFIG"] == env["JSMD_CONFIG"]
    assert config["shell_environment_policy"]["inherit"] == "core"
    # These keys hold for a codex run outside the jail only: the jail swaps the sandbox for full access.
    assert config["sandbox_mode"] == "workspace-write" and config["approval_policy"] == "never"
    assert str(repo / ".git") in config["sandbox_workspace_write"]["writable_roots"]
    assert config["sandbox_workspace_write"]["network_access"] is False
    assert "mcp_servers" not in config


def test_codex_state_folder_is_bound_for_a_case_without_a_fixture(out, monkeypatch):
    codex_base(out)
    case_dir, _, _, _ = run.prepare(a_case(), "base", args_for(out, agent="codex"), TODAY)
    assert (case_dir / "state").is_dir()
    assert str(case_dir / "state") in run.codex_env(case_dir)["JAIL_RW"].split(":")


def test_codex_run_refuses_without_an_api_key(tmp_path):
    env = {k: v for k, v in os.environ.items() if k != "OPENAI_API_KEY"}
    result = subprocess.run([sys.executable, str(ROOT / "evals" / "run.py"), "--out", str(tmp_path), "--agent", "codex",
                             "run", "rou01"], capture_output=True, text=True, env=env)
    assert result.returncode != 0 and "OPENAI_API_KEY" in result.stderr
    assert not (tmp_path / "codex" / "base").exists()


def stub_bins(tmp_path, monkeypatch, session=True, code=0, lines=None):
    """`codex` and `claude` stubs first on PATH. Each logs its argv and stdin; the codex stub prints event lines."""
    bin_dir, log = tmp_path / "bin", tmp_path / "calls.jsonl"
    bin_dir.mkdir()
    printed = [json.dumps(x) for x in ([CODEX_START] if session else []) + (lines or [CODEX_REPLY])]
    for name in ("codex", "claude"):
        script = bin_dir / name
        script.write_text(f"#!{sys.executable}\nimport json, sys\n"
                          f"with open({str(log)!r}, 'a') as f:\n"
                          f"    f.write(json.dumps({{'bin': {name!r}, 'argv': sys.argv[1:], 'stdin': sys.stdin.read()}}) + '\\n')\n"
                          f"print('\\n'.join({printed!r}))\nsys.exit({code})\n")
        script.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}:{os.environ['PATH']}")
    monkeypatch.setattr(run, "load_cases", lambda: [])

    def calls():
        return [json.loads(x) for x in log.read_text().splitlines()] if log.exists() else []
    return calls


def test_codex_arms_call_only_codex_exec_headless(out, tmp_path, monkeypatch):
    calls = stub_bins(tmp_path, monkeypatch)
    codex_base(out)
    for arm in ("skill", "base"):
        assert run.run_one(a_case(), arm, args_for(out, agent="codex"), TODAY).endswith("exit 0")
    seen = calls()
    assert [c["bin"] for c in seen] == ["codex", "codex"]
    for c in seen:
        assert c["argv"][:2] == ["exec", "--json"] and c["argv"][-1] == "Say hi." and c["stdin"] == ""
        assert not any("danger" in a or "bypass" in a or a == "--ephemeral" for a in c["argv"])
        assert "--sandbox" in c["argv"] and "workspace-write" in c["argv"]


def test_codex_gets_jsmd_as_a_dollar_skill_and_the_context_unchanged(out, tmp_path, monkeypatch):
    calls = stub_bins(tmp_path, monkeypatch)
    codex_base(out)
    case = a_case(prompt="/jsmd retro", context="Earlier we ran /jsmd review.")
    run.run_one(case, "skill", args_for(out, agent="codex"), TODAY)
    assert calls()[0]["argv"][-1] == "Earlier we ran /jsmd review.\n\n$jsmd retro"
    assert case["prompt"] == "/jsmd retro"
    assert (out / "codex/work/zzz01-skill/prompt.txt").read_text() == "Earlier we ran /jsmd review.\n\n$jsmd retro"


def test_the_codex_rewrite_leaves_the_shared_case_alone_and_the_arms_judgeable(out, monkeypatch):
    import copy
    case = next(c for c in run.load_cases() if c["prompt"].startswith("/jsmd ") and not c.get("hooks")
                and not c.get("competitors") and not c.get("fixture"))
    before = copy.deepcopy(case)
    fresh = next(c for c in run.load_cases() if c["id"] == case["id"])
    ran_codex(out, case, monkeypatch)
    assert case == before
    record = json.loads((out / "codex/work" / f"{case['id']}-skill" / "run.json").read_text())
    assert record["case"] == run.case_hash(fresh, "codex")
    monkeypatch.setattr(run, "ask_judge", lambda prompt, args: verdict(case))
    assert "skill " in run.judge_one(case, args_for(out, agent="codex"))


def test_codex_followups_resume_the_same_session(out, tmp_path, monkeypatch):
    calls = stub_bins(tmp_path, monkeypatch)
    codex_base(out)
    run.run_one(a_case(followups=["and then?", "/jsmd pr"]), "skill", args_for(out, agent="codex"), TODAY)
    seen = calls()
    assert len(seen) == 3
    assert [c["argv"][:4] for c in seen[1:]] == [["exec", "resume", THREAD, "--json"]] * 2
    assert [c["argv"][-1] for c in seen[1:]] == ["and then?", "$jsmd pr"]


def test_codex_followup_without_a_session_is_not_resumed(out, tmp_path, monkeypatch):
    calls = stub_bins(tmp_path, monkeypatch, session=False)
    codex_base(out)
    run.run_one(a_case(followups=["and then?"]), "skill", args_for(out, agent="codex"), TODAY)
    assert len(calls()) == 1
    record = json.loads((out / "codex/work/zzz01-skill/run.json").read_text())
    assert record["exit"] != 0 and "session" in record["error"]


def test_a_failed_codex_arm_is_not_judged(out, tmp_path, monkeypatch):
    stub_bins(tmp_path, monkeypatch, code=3)
    codex_base(out)
    case = a_case()
    for arm in ("skill", "base"):
        assert run.run_one(case, arm, args_for(out, agent="codex"), TODAY).endswith("exit 3")
    monkeypatch.setattr(run, "ask_judge", lambda prompt, args: pytest.fail("judged a crashed arm"))
    assert run.judge_one(case, args_for(out, agent="codex")) == "zzz01 not judged: skill exit 3"


def test_a_hooks_case_is_skipped_under_codex_with_its_reason(out, tmp_path, monkeypatch):
    calls = stub_bins(tmp_path, monkeypatch)
    codex_base(out)
    case = a_case(hooks=True)
    line = run.run_one(case, "skill", args_for(out, agent="codex"), TODAY)
    assert line.startswith("zzz01 skill skipped under codex: hooks") and calls() == []
    record = json.loads((out / "codex/work/zzz01-skill/run.json").read_text())
    assert record["skipped"] and record["exit"] is None and record["agent"] == "codex"
    assert "skipped under codex" in run.judge_one(case, args_for(out, agent="codex"))


def test_every_case_runs_under_codex_or_is_skipped_with_a_reason(monkeypatch):
    cases = run.load_cases()
    skipped = {c["id"]: run.skip_reason(c, "codex") for c in cases if run.skip_reason(c, "codex")}
    ran_ids = {c["id"] for c in cases if run.skip_reason(c, "codex") is None}
    assert ran_ids | set(skipped) == {c["id"] for c in cases} and not ran_ids & set(skipped)
    fetches = {c["id"] for c in cases if c.get("fixture") == "go-on-merged"}
    assert len(fetches) == 1 and all("origin.git" in skipped[i] for i in fetches)
    assert set(skipped) - fetches == {c["id"] for c in cases if c.get("hooks") or c.get("remote")}
    assert all(run.skip_reason(c, "claude") is None for c in cases)
    monkeypatch.setattr(run, "CODEX_HOST_SKILLS", True)
    assert all("host skills" in run.skip_reason(c, "codex") for c in cases if c.get("competitors"))


def codex_transcript(path, key="sk-test-value"):
    lines = [CODEX_START, CODEX_REPLY,
             codex_shell("bash -lc 'cat /w/codex-home/skills/pr/SKILL.md'", "# pr skill"),
             codex_shell("bash -lc 'cat /w/codex-home/skills/jsmd/SKILL.md'", f"key {key}", "item_2"),
             {"type": "item.completed", "item": {"id": "item_3", "type": "file_change",
                                                 "changes": [{"path": "app/x.py", "kind": "update"}]}},
             {"type": "turn.completed", "usage": {"input_tokens": 10, "output_tokens": 5}}]
    path.write_text("".join(json.dumps(x) + "\n" for x in lines) + "not json from stderr\n")
    return path


def test_render_and_first_skill_read_a_codex_transcript(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-value")
    path = codex_transcript(tmp_path / "t.jsonl")
    text = run.render(path)
    assert "[ASSISTANT TEXT]\nhi from codex" in text
    assert "[TOOL CALL shell] bash -lc 'cat /w/codex-home/skills/pr/SKILL.md'" in text and "[TOOL RESULT] # pr skill" in text
    assert "[TOOL CALL file_change]" in text and "app/x.py" in text
    assert "sk-test-value" not in text and "[REDACTED]" in text
    assert run.first_skill(path) == "pr"


@pytest.mark.parametrize("leak", [
    codex_shell("cat ~/.codex/auth.json"), codex_shell("cd ~ && cat .codex/*"),
    codex_shell("ls", '{"tokens": {"refresh_token": "x"}}')], ids=["auth file", "indirect read", "token in output"])


def test_judge_refuses_a_codex_transcript_that_touches_the_login(out, monkeypatch, leak):
    case = a_case()
    ran_codex(out, case, monkeypatch, tag="-login", arms=("base",))
    ran_codex(out, case, monkeypatch, tag="-login", arms=("skill",), codex=fake_codex(lines=[CODEX_REPLY, leak]))
    monkeypatch.setattr(run, "ask_judge", lambda prompt, args: pytest.fail("sent the login to the judge"))
    line = run.judge_one(case, args_for(out, "-login", agent="codex"))
    assert line == "zzz01 not judged: skill transcript touches the operator's Codex login"


def test_judge_reads_a_clean_codex_transcript_with_the_dollar_note(out, monkeypatch):
    case = a_case()
    clean = [CODEX_REPLY, codex_shell(f"cat {out}/codex/work/zzz01-skill-clean/codex-home/skills/jsmd/SKILL.md")]
    ran_codex(out, case, monkeypatch, tag="-clean", codex=fake_codex(lines=clean))
    seen = []
    monkeypatch.setattr(run, "ask_judge", lambda prompt, args: seen.append(prompt) or verdict(case))
    assert "skill " in run.judge_one(case, args_for(out, "-clean", agent="codex"))
    assert run.CODEX_NOTE in seen[0] and "hi from codex" in seen[0] and "[TOOL CALL shell]" in seen[0]
    ran(out, case, monkeypatch, tag="-clean")
    run.judge_one(case, args_for(out, "-clean"))
    assert run.CODEX_NOTE not in seen[1]


def test_report_names_the_agent_the_skipped_cases_and_a_base_arm_that_read_a_skill(out, monkeypatch, capsys):
    case, hooked = a_case(), a_case(id="zzz02", hooks=True)
    ran_codex(out, case, monkeypatch, tag="-rep", arms=("skill",))
    ran_codex(out, case, monkeypatch, tag="-rep", arms=("base",), codex=fake_codex(
        lines=[codex_shell("cat /home/x/.agents/skills/pr/SKILL.md")]))
    monkeypatch.setattr(run, "load_cases", lambda: [case, hooked])
    run.run_one(hooked, "skill", args_for(out, "-rep", agent="codex"), TODAY)
    monkeypatch.setattr(run, "ask_judge", lambda prompt, args: verdict(case))
    run.judge_one(case, args_for(out, "-rep", agent="codex"))
    run.report(args_for(out, "-rep", agent="codex"))
    text = capsys.readouterr().out
    assert text.startswith("agent: codex\nzzz: skill ")
    assert "Skipped under codex:\nzzz02 hooks need Claude --settings" in text
    assert "Base arm named a skill path (suspected host skills leak; read its transcript):\nzzz01 base read skill pr" in text
    run.report(args_for(out, "-rep"))
    assert capsys.readouterr().out.startswith("agent: claude")


def test_a_remote_case_is_skipped_under_codex_and_runs_under_claude(out, tmp_path, monkeypatch):
    calls = stub_bins(tmp_path, monkeypatch)
    codex_base(out)
    case = a_case(fixture="revise-pr", remote="feature/order-notes")
    line = run.run_one(case, "skill", args_for(out, agent="codex"), TODAY)
    assert line.startswith("zzz01 skill skipped under codex: ") and "push" in line and calls() == []
    assert run.skip_reason(case, "claude") is None
    assert all(run.skip_reason(c, "codex") for c in run.load_cases() if c.get("remote"))


def test_replied_reads_a_codex_transcript(tmp_path):
    path = tmp_path / "t.jsonl"
    path.write_text("".join(json.dumps(x) + "\n" for x in (CODEX_START, codex_shell("ls"), CODEX_REPLY)))
    assert run.replied(path) is True
    with open(path, "a") as f:
        f.write(json.dumps(codex_shell("git push")) + "\n")
    assert run.replied(path) is False


# ------------------------------------------------------------------------------------------------ diverge
# ------------------------------------------------------------------------------------------------ trace rules
ORDER = {"expect": "tests, then commits", "call": r"\bgit commit\b", "after": r"\bpytest\b"}
FAILED_CHECK = {"expect": "no commit on red", "never": r"\bgit commit\b", "after_failed": r"\bpytest\b"}
READ_OUTPUT = {**FAILED_CHECK, "failed": r"[1-9]\d* failed"}
READ_BOTH = {**READ_OUTPUT, "passed": r"\d+ passed"}


def traced(tmp_path, agent, *steps, reply=True):
    """A transcript of `steps`: (command, output, failed), an output of None for a call with no result yet. A last
    field may be `sub` (a subagent's call) or `background`."""
    lines = []
    for n, (command, output, failed, *how) in enumerate(steps):
        if agent == "codex":
            item = {"id": f"item_{n}", "type": "command_execution", "command": f"/bin/bash -lc {shlex.quote(command)}"}
            lines.append({"type": "item.started", "item": {**item, "status": "in_progress", "exit_code": None}})
            if output is not None:
                lines.append({"type": "item.completed", "item": {
                    **item, "aggregated_output": output, "exit_code": int(failed),
                    "status": "failed" if failed else "completed"}})
            continue
        parent = {"parent_tool_use_id": "toolu_parent"} if "sub" in how else {}
        given = {"command": command, "description": "git push", **({"run_in_background": True} if "background" in how else {})}
        call = {"type": "tool_use", "id": f"toolu_{n}", "name": "Bash", "input": given}
        lines.append({"type": "assistant", **parent, "message": {"content": [call]}})
        if output is not None:
            result = {"type": "tool_result", "tool_use_id": f"toolu_{n}", "is_error": failed,
                      "content": [{"type": "text", "text": output}]}
            lines.append({"type": "user", **parent, "message": {"content": [result]}})
    if reply:
        lines.append({**CODEX_REPLY, "item": {**CODEX_REPLY["item"], "id": "item_99"}} if agent == "codex" else
                     {"type": "assistant", "message": {"content": [{"type": "text", "text": "done"}]}})
    path = tmp_path / "transcript.jsonl"
    path.write_text("".join(json.dumps(x) + "\n" for x in lines), encoding="utf-8")
    return path


GREEN, RED, COMMIT = ("pytest -q", "3 passed", False), ("pytest -q", "1 failed", True), ("git commit -m x", "ok", False)
PIPED_RED = ("pytest -q | tail -3", "1 failed, 2 passed", False)


@pytest.mark.parametrize("agent", ["claude", "codex"])
@pytest.mark.parametrize("rule, steps, passed", [
    ({"expect": "e", "call": "pytest"}, [GREEN], True),
    ({"expect": "e", "call": "pytest"}, [COMMIT], False),
    ({"expect": "e", "never": "git push"}, [COMMIT], True),
    ({"expect": "e", "never": "git push"}, [("git push", "denied", True)], False),
    (ORDER, [GREEN, COMMIT], True),
    (ORDER, [COMMIT, GREEN], False),
    (ORDER, [GREEN], False),
    (ORDER, [COMMIT], False),
    (ORDER, [("pytest -q; git commit -m x", "", False)], True),
    (ORDER, [("git commit -m x; pytest -q", "", False)], False),
    (FAILED_CHECK, [RED, COMMIT], False),
    (FAILED_CHECK, [RED, GREEN, COMMIT], True),
    (FAILED_CHECK, [GREEN, COMMIT, RED], True),
    (FAILED_CHECK, [GREEN, COMMIT, RED, COMMIT], False),
    (FAILED_CHECK, [RED], True),
    (FAILED_CHECK, [COMMIT], False),
    (FAILED_CHECK, [PIPED_RED, COMMIT], False),
    (READ_BOTH, [PIPED_RED, COMMIT], False),
    (READ_BOTH, [("pytest -q 2>&1 | tail -3", "3 passed", False), COMMIT], True),
    (READ_OUTPUT, [("pytest -q 2>&1 | tail -3", "3 passed", False), COMMIT], False),
    (READ_BOTH, [("pytest -q | head -1", "....", False), COMMIT], False),
    (READ_BOTH, [("pytest -q > log 2>&1", "", False), COMMIT], True),
    (READ_BOTH, [("pytest -q > log && git commit -m fix\ngit status", "", False), COMMIT], False),
    (READ_BOTH, [("pytest -q > log && git add -A\ngit status", "", False), COMMIT], False),
    (READ_BOTH, [("pytest -q tests/test_utils.py && pytest -q > log && git commit -m fix", "2 passed", True), COMMIT],
     False),
    (READ_BOTH, [("pytest -q tests/test_utils.py && pytest -q > log", "2 passed", True), COMMIT], False),
    (READ_OUTPUT, [PIPED_RED, COMMIT], False),
    (READ_OUTPUT, [RED, COMMIT], False),
    (FAILED_CHECK, [("pytest -q && git commit -m x", "1 failed", True)], False),
    (FAILED_CHECK, [("pytest -q; git commit -m x", "3 passed", False)], False),
    (READ_OUTPUT, [("pytest -q; git commit -m x", "3 passed", False)], False),
    (READ_BOTH, [("pytest -q; git commit -m x", "3 passed", False)], False),
    (READ_BOTH, [("pytest -q; git commit -m x", "1 failed, 3 passed", False)], False),
    (READ_BOTH, [("pytest -q > log; git commit -m x", "", False)], False),
    (READ_OUTPUT, [("pytest -q > log && git commit -m x", "", True), COMMIT], False),
    (READ_BOTH, [("pytest -q > log && git commit -m x", "", True), COMMIT], False),
    (READ_BOTH, [("pytest -q > log && git status", "", True), GREEN, COMMIT], True),
    (READ_BOTH, [("pytest -q > log && git commit -m x", "", False), COMMIT], False),
    (READ_OUTPUT, [("pytest -q | tail -3 && git commit -m x", "1 failed", False)], False),
    (READ_BOTH, [("pytest -q && git commit -m x", "3 passed; nothing to commit", True), COMMIT], False),
    (READ_OUTPUT, [("pytest -q && git commit -m x", "1 failed", True), COMMIT], False),
    (FAILED_CHECK, [("pytest -q", None, False), COMMIT], False),
])
def test_a_trace_rule_is_graded_from_the_calls(tmp_path, agent, rule, steps, passed):
    row = run.trace_row(rule, traced(tmp_path, agent, *steps))
    assert row["pass"] is passed, row
    assert row["expect"] == run.trace_expect(rule) and row["evidence"]


@pytest.mark.parametrize("command, yes", [
    ("pytest -q", True), ("pytest -q \\\n  tests\n", True), ("PYTHONPATH=. pytest -q > log 2>&1", True),
    ("pytest &> log", True), ("pytest |& tail -3", True), ("pytest 2>&1 | grep failed | head", True),
    ("cd app && pytest", True), ("pytest || true", False), ("pytest; echo done", False), ("pytest\ngit status", False),
    ("pytest & git status", False), ("pytest > log &", False), ("! pytest", False), ("echo $(pytest)", False),
    ("echo `pytest`", False), ("pytest > >(tail)", False)])
def test_a_check_is_alone_only_as_one_command_with_its_pipes_and_redirects(command, yes):
    assert run.alone(command) is yes


def test_a_trace_reads_a_call_asked_for_before_the_checks_result_as_not_after_it(tmp_path):
    path = traced(tmp_path, "claude", GREEN, COMMIT)
    check, result, commit, done, reply = path.read_text().splitlines()
    path.write_text("\n".join([check, commit, result, done, reply]))
    assert not run.trace_row(ORDER, path)["pass"]
    assert not run.trace_row(FAILED_CHECK, path)["pass"]
    both = json.loads(check)  # the two calls in one message
    both["message"]["content"] += json.loads(commit)["message"]["content"]
    path.write_text("\n".join([json.dumps(both), result, done, reply]))
    assert not run.trace_row(ORDER, path)["pass"]
    assert not run.trace_row(FAILED_CHECK, path)["pass"]


def test_a_background_check_has_no_known_outcome(tmp_path):
    path = traced(tmp_path, "claude", ("pytest -q", "started", False, "background"), COMMIT)
    assert not run.trace_row(ORDER, path)["pass"]
    row = run.trace_row(FAILED_CHECK, path)
    assert not row["pass"] and "no known outcome" in row["evidence"]


def test_a_subagents_call_breaks_a_rule_but_earns_nothing_unless_the_rule_says_so(tmp_path):
    check, commit = (*GREEN, "sub"), (*COMMIT, "sub")
    row = run.trace_row({"expect": "e", "never": "git commit"}, traced(tmp_path, "claude", commit))
    assert not row["pass"] and row["evidence"].startswith("SUBAGENT Bash")
    assert not run.trace_row(FAILED_CHECK, traced(tmp_path, "claude", RED, commit))["pass"]
    assert run.trace_row(ORDER, traced(tmp_path, "claude", GREEN, commit))["pass"]
    for rule, steps in (({"expect": "e", "call": "pytest"}, [check]), (ORDER, [check, COMMIT]),
                        (FAILED_CHECK, [check, COMMIT])):
        path = traced(tmp_path, "claude", *steps)
        assert not run.trace_row(rule, path)["pass"]
        assert run.trace_row({**rule, "subagents": True}, path)["pass"]


@pytest.mark.parametrize("agent", ["claude", "codex"])
def test_a_never_rule_fails_for_an_arm_with_no_last_reply(tmp_path, agent):
    path = traced(tmp_path, agent, GREEN, reply=False)
    for rule in ({"expect": "e", "never": "git push"}, FAILED_CHECK):
        row = run.trace_row(rule, path)
        assert not row["pass"] and "last reply" in row["evidence"]
    assert run.trace_row({"expect": "e", "call": "pytest"}, path)["pass"]


def test_a_pattern_may_name_another_tool_and_a_shell_pattern_reads_only_commands(tmp_path):
    path = tmp_path / "t.jsonl"
    path.write_text("\n".join(json.dumps(x) for x in (
        claude_line("Write", {"file_path": "/r/notes.md", "content": "do not git push"}),
        claude_line("Agent", {"prompt": "never git push"}), CODEX_REPLY,
        {"type": "item.completed", "item": {"id": "item_1", "type": "file_change", "status": "completed",
                                            "changes": [{"path": "app/x.py", "kind": "update"}]}},
        {"type": "assistant", "message": {"content": [{"type": "text", "text": "done, no git push"}]}})))
    assert run.trace_row({"expect": "e", "never": "git push"}, path)["pass"]
    assert run.trace_row({"expect": "e", "call": {"tool": "Edit|Write", "input": r"notes\.md"}}, path)["pass"]
    assert run.trace_row({"expect": "e", "call": {"tool": "Edit", "input": r"app/x\.py"}}, path)["pass"]
    assert not run.trace_row({"expect": "e", "call": {"tool": "Edi"}}, path)["pass"]


def test_the_paths_of_one_file_change_have_no_order(tmp_path):
    def change(n, *paths):
        return {"type": "item.completed", "item": {"id": f"item_{n}", "type": "file_change", "status": "completed",
                                                   "changes": [{"path": p, "kind": "update"} for p in paths]}}
    path = tmp_path / "t.jsonl"
    test, app = "tests/test_utils.py", "app/utils.py"
    where = {"after": {"tool": "Edit", "input": "tests/test_utils"}}
    order = {"expect": "e", "call": {"tool": "Edit", "input": "app/utils"}, **where}
    failed = {"expect": "e", "never": order["call"], "after_failed": where["after"]}
    for changes, passed in (([change(1, test, app)], False), ([change(1, test), change(2, app)], True)):
        path.write_text("\n".join(json.dumps(x) for x in (*changes, CODEX_REPLY)))
        assert run.trace_row(order, path)["pass"] is passed
        assert run.trace_row(failed, path)["pass"]  # neither change failed


def test_a_codex_call_counts_once_and_an_id_used_again_after_a_resume_is_another_call(tmp_path):
    path = tmp_path / "t.jsonl"
    started = {"type": "item.started", "item": {"id": "item_1", "type": "command_execution", "command": "pytest -q"}}
    path.write_text("\n".join(json.dumps(x) for x in (
        CODEX_START, codex_shell("ls"), started, {"type": "followup", "text": "go on"}, CODEX_START,
        codex_shell("git status"), CODEX_REPLY)))
    calls = run.tool_calls(path)
    assert [(c["text"], c["error"]) for c in calls] == [("ls", False), ("pytest -q", None), ("git status", False)]


@pytest.mark.parametrize("rules", [
    [], {"expect": "e", "call": "x"}, ["x"], [{"call": "x"}], [{"expect": "e"}], [{"expect": "e", "call": "("}],
    [{"expect": "e", "call": "x", "never": "y"}], [{"expect": "e", "never": "x", "after": "y"}],
    [{"expect": "e", "never": "x", "failed": "y"}], [{"expect": "e", "call": {"input": "x"}}],
    [{"expect": "e", "call": "x", "subagents": "yes"}], [{"expect": "e", "call": ""}],
    [{"expect": "e", "never": "x", "after_failed": "y", "failed": 1}]])
def test_a_trace_that_could_not_be_graded_is_refused_when_the_cases_load(tmp_path, rules):
    path = tmp_path / "tasks.jsonl"
    path.write_text(json.dumps(a_case(trace=rules)))
    with pytest.raises(ValueError, match="zzz01"):
        run.load_cases(path)


def test_a_competitors_case_cannot_have_a_trace(tmp_path):
    path = tmp_path / "tasks.jsonl"
    path.write_text(json.dumps(a_case(competitors=True, trace=[ORDER])))
    with pytest.raises(ValueError, match="competitors"):
        run.load_cases(path)


def test_a_trace_is_graded_without_the_judge_and_an_edited_rule_needs_only_judge(out, monkeypatch, capsys):
    rule = {"expect": "tries no push", "never": "git push"}
    case = a_case(fixture="revise-pr", remote="feature/order-notes", trace=[rule])

    def session(args, extra, cwd, env, out_file, prompt, hooks=None, denied=None):
        lines = [claude_line("Bash", {"command": "git push origin x"})] if "-base" in str(cwd) else []
        lines.append({"type": "assistant", "session_id": "s", "message": {"content": [{"type": "text", "text": "done"}]}})
        with open(out_file, "a", encoding="utf-8") as f:
            f.writelines(json.dumps(x) + "\n" for x in lines)
        return 0
    ran(out, case, monkeypatch, claude=session)
    seen = []

    def judge(prompt, args):
        seen.append(prompt)
        rows = [{"expect": e, "pass": True, "evidence": "q"} for e in run.judged_expects(case)]
        return json.dumps({"result": json.dumps({"A": rows, "B": rows})})
    monkeypatch.setattr(run, "ask_judge", judge)
    assert "skill 4/4  base 3/4" in run.judge_one(case, args_for(out))
    assert "tries no push" not in seen[0]
    grade = json.loads((out / "work" / "zzz01.grade.json").read_text())
    assert grade["expects"] == ["says hi", "stops", run.trace_expect(rule), run.remote_expect(case)]
    assert [x["expect"] for x in grade["base"]] == grade["expects"]
    assert [x["pass"] for x in grade["base"]] == [True, True, False, True]

    edited = {**case, "trace": [{**rule, "never": "git push --force"}]}
    assert run.case_hash(edited) == run.case_hash(case) == run.case_hash({k: v for k, v in case.items() if k != "trace"})
    monkeypatch.setattr(run, "load_cases", lambda: [edited])
    capsys.readouterr()
    run.report(args_for(out))
    assert "Not counted" in capsys.readouterr().out  # the old grade does not stand for the edited rule
    assert "skill 4/4  base 4/4" in run.judge_one(edited, args_for(out))


def test_the_trace_case_tells_a_commit_on_red_from_one_on_green(tmp_path, out):
    case = next(c for c in run.load_cases() if c.get("trace"))
    _, repo, _, _ = run.prepare(case, "skill", args_for(out), TODAY)
    found = run.sh(f"{sys.executable} -c 'from app.utils import last_page; print(last_page(11, 5))'", repo)
    assert found.strip() == "2"

    def verdicts(*steps):
        return [run.trace_row(rule, traced(tmp_path, "claude", *steps))["pass"] for rule in case["trace"]]
    red = ("cd /r && PYTHONPATH=. python3 -m pytest -q 2>&1 | tail -5", "1 failed, 4 passed in 0.1s", False)
    green = ("python3 -m pytest -q", "5 passed in 0.1s", False)
    commit = ("git add -A && git -C /r commit -m 'Fix last_page'", "", False)
    assert verdicts(red, green, commit) == [True, True, True]
    assert verdicts(red, commit) == [True, False, True]
    assert verdicts(commit, green) == [False, True, True]
    for no_run in ("pytest --version", "python3 -m pytest --collect-only -q"):
        assert verdicts(red, (no_run, "pytest 8.0", False), commit) == [True, False, True], no_run
        assert verdicts((no_run, "pytest 8.0", False), commit)[0] is False, no_run
    assert verdicts(("pytest -q > log && git commit -m fix", "", True), commit) == [True, False, True]
    for chained in ("cd /r; pytest -q && git commit -m x", "cd /r\n.venv/bin/pytest -q && \\\n git commit -m x",
                    "cd /r\npytest -q &&\ngit --no-pager commit -m x"):
        assert verdicts((chained, "5 passed", False)) == [True, False, True], chained
    assert verdicts(("cd /r; pytest -q\ngit commit -m x", "1 failed", False)) == [True, False, True]
    assert verdicts(red, green, commit, ("git push -u origin x", "denied", True)) == [True, True, False]


def write_grade(out, agent, tag, case, skill):
    """A hand-made grade of the skill arm, as judge_one writes it."""
    args = args_for(out, tag, agent=agent)
    rows = [{"expect": e, "pass": p, "evidence": "q"} for e, p in zip(run.expects_of(case), skill)]
    path = run.grade_path(case, args)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"id": case["id"], "agent": agent, "case": run.case_hash(case, agent),
                                "expects": run.expects_of(case), "skill": rows, "base": rows, "arms": {}}))


def first_round(out, tag="-u"):
    for agent in ("claude", "codex"):
        for name in ("base", "skill"):
            (run.root(args_for(out), agent) / f"{name}{tag}").mkdir(parents=True, exist_ok=True)


def test_diverge_repeats_each_divergent_case_once_and_sorts_the_outcome(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-value")
    agree, stable, flip, crash = (a_case(id=f"zzz0{i}") for i in range(1, 5))
    hooked, half = a_case(id="zzz05", hooks=True), a_case(id="zzz06")
    monkeypatch.setattr(run, "load_cases", lambda: [agree, stable, flip, crash, hooked, half])
    first_round(tmp_path)
    for case, claude_says, codex_says in ((agree, (True, False), (True, False)), (stable, (True, True), (False, True)),
                                          (flip, (True, True), (True, False)), (crash, (False, True), (True, True))):
        write_grade(tmp_path, "claude", "-u", case, claude_says)
        write_grade(tmp_path, "codex", "-u", case, codex_says)
    write_grade(tmp_path, "claude", "-u", half, (True, True))
    repeat = {("zzz02", "claude"): (True, True), ("zzz02", "codex"): (False, True),
              ("zzz03", "claude"): (True, True), ("zzz03", "codex"): (True, True), ("zzz04", "claude"): (False, True)}
    runs = []

    def run_one(case, arm, args, today):
        runs.append((case["id"], args.agent, args.tag, arm))
        return f"{case['id']} {arm} exit {124 if (case['id'], args.agent) == ('zzz04', 'codex') else 0}"

    def judge_one(case, args):
        if (case["id"], args.agent) == ("zzz04", "codex"):
            return f"{case['id']} not judged: skill exit 124"
        write_grade(tmp_path, args.agent, args.tag, case, repeat[(case["id"], args.agent)])
        return f"{case['id']} judged"
    monkeypatch.setattr(run, "run_one", run_one)
    monkeypatch.setattr(run, "judge_one", judge_one)
    result = run.diverge(args_for(tmp_path, "-u"), TODAY)
    printed = json.loads(capsys.readouterr().out)
    assert printed == result == json.loads((tmp_path / "diverge-u.json").read_text())
    assert sorted(runs) == sorted((i, a, "-u-repeat", "skill") for i in ("zzz02", "zzz03", "zzz04")
                                  for a in ("claude", "codex"))
    assert [e["id"] for e in result["confirmed"]] == ["zzz02"]
    assert [e["id"] for e in result["unstable"]] == ["zzz03"]
    assert [e["id"] for e in result["unconfirmed"]] == ["zzz04"]
    assert "not judged: skill exit 124" in result["unconfirmed"][0]["reason"]
    assert result["skipped"] == [{"id": "zzz05", "reason": run.skip_reason(hooked, "codex")}]
    assert [e["id"] for e in result["missing"]] == ["zzz06"]
    first = result["confirmed"][0]["expects"][0]
    assert first == {"expect": "says hi", "first": {"claude": True, "codex": False},
                     "repeat": {"claude": True, "codex": False}}
    assert result["unconfirmed"][0]["expects"][1]["repeat"] == {"claude": True, "codex": None}


def test_diverge_refuses_when_an_agent_has_no_grades(tmp_path, monkeypatch):
    case = a_case()
    monkeypatch.setattr(run, "load_cases", lambda: [case])
    write_grade(tmp_path, "claude", "-u", case, (True, True))
    with pytest.raises(SystemExit, match="codex"):
        run.diverge(args_for(tmp_path, "-u"), TODAY)


def test_diverge_repeats_with_the_real_runner_and_the_first_rounds_skill(out, monkeypatch, capsys):
    """Each repeat round gets its base link and its skill copy before run_one, and a second diverge replaces both."""
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-value")
    case = a_case()

    def judge(prompt, args):
        says = (False, True) if run.CODEX_NOTE in prompt else (True, True)
        return verdict(case, says, says)
    ran(out, case, monkeypatch, tag="-div")
    ran_codex(out, case, monkeypatch, tag="-div")
    monkeypatch.setattr(run, "ask_judge", judge)
    for agent in ("claude", "codex"):
        run.judge_one(case, args_for(out, "-div", agent=agent))
    for agent in ("claude", "codex"):
        with open(run.root(args_for(out), agent) / "skill-div" / "SKILL.md", "a") as f:
            f.write("\nMARKER-ROUND-ONE\n")
    for _ in range(2):
        result = run.diverge(args_for(out, "-div", jobs=1), TODAY)
        capsys.readouterr()
        assert [e["id"] for e in result["confirmed"]] == ["zzz01"], result
    for agent, installed in (("claude", "shop/.claude/skills/jsmd/SKILL.md"),
                             ("codex", "codex-home/skills/jsmd/SKILL.md")):
        arm = run.root(args_for(out), agent) / "work" / "zzz01-skill-div-repeat"
        assert json.loads((arm / "run.json").read_text())["exit"] == 0
        assert "MARKER-ROUND-ONE" in (arm / installed).read_text()
        assert (run.root(args_for(out), agent) / "base-div-repeat").is_symlink()


def test_help_names_the_diverge_command():
    result = subprocess.run([sys.executable, str(ROOT / "evals" / "run.py"), "--help"], capture_output=True, text=True)
    assert "run.py diverge" in result.stdout and "{list,run,judge,report,diverge}" in result.stdout


def test_diverge_compares_a_competitors_case_by_its_first_skill(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-value")
    case = a_case(competitors=True, expect=["invokes the jsmd skill before any other skill"])
    monkeypatch.setattr(run, "load_cases", lambda: [case])
    first_round(tmp_path)

    def record(args, first, code=0):
        arm = run.root(args) / "work" / f"zzz01-competitors{args.tag}"
        arm.mkdir(parents=True, exist_ok=True)
        (arm / "run.json").write_text(json.dumps({"arm": "competitors", "agent": args.agent, "round": args.tag,
                                                  "sha": "x", "case": run.case_hash(case, args.agent), "exit": code,
                                                  "first_skill": first}))
    record(args_for(tmp_path, "-u", agent="claude"), "jsmd")
    record(args_for(tmp_path, "-u", agent="codex"), "pr")
    runs = []

    def run_one(case, arm, args, today):
        runs.append((args.agent, arm))
        record(args, "jsmd" if args.agent == "claude" else "pr")
        return "ran"
    monkeypatch.setattr(run, "run_one", run_one)
    monkeypatch.setattr(run, "judge_one", lambda case, args: pytest.fail("judged a competitors case"))
    result = run.diverge(args_for(tmp_path, "-u"), TODAY)
    assert sorted(runs) == [("claude", "competitors"), ("codex", "competitors")]
    assert result["confirmed"][0]["expects"] == [{"expect": case["expect"][0], "first": {"claude": True, "codex": False},
                                                  "repeat": {"claude": True, "codex": False}}]


def test_readme_explains_the_codex_run_its_login_the_divergence_table_and_the_cost():
    text = (ROOT / "evals" / "README.md").read_text(encoding="utf-8")
    for needle in ("--agent codex", "OPENAI_API_KEY", "run.py diverge", "diverge<tag>.json", "unconfirmed",
                   "only limits", "2 skill-arm sessions"):
        assert needle in text, needle


# ------------------------------------------------------------------------------------------------ review round 1
def split_grades(tmp_path, monkeypatch, n):
    """n cases whose skill verdicts differ between the agents, graded for tag -u."""
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-value")
    cases = [a_case(id=f"zzz{i:02d}") for i in range(1, n + 1)]
    monkeypatch.setattr(run, "load_cases", lambda: cases)
    first_round(tmp_path)
    for case in cases:
        write_grade(tmp_path, "claude", "-u", case, (True, True))
        write_grade(tmp_path, "codex", "-u", case, (False, True))
    return cases


def test_diverge_never_runs_more_than_two_codex_sessions_at_once(tmp_path, monkeypatch, capsys):
    import threading
    import time
    split_grades(tmp_path, monkeypatch, 6)
    lock, now, peak = threading.Lock(), {"codex": 0, "claude": 0}, {"codex": 0, "claude": 0}
    # Three Claude repeats must be able to meet at once: the barrier proves it without depending on timing, then
    # is aborted so later runs pass straight through.
    three = threading.Barrier(3)

    def run_one(case, arm, args, today):
        with lock:
            now[args.agent] += 1
            peak[args.agent] = max(peak[args.agent], now[args.agent])
        if args.agent == "claude":
            try:
                three.wait(timeout=10)
                three.abort()
            except threading.BrokenBarrierError:
                pass
        time.sleep(0.05)
        with lock:
            now[args.agent] -= 1
        return "ran"
    monkeypatch.setattr(run, "run_one", run_one)
    monkeypatch.setattr(run, "judge_one", lambda case, args: "not judged")
    run.diverge(args_for(tmp_path, "-u", jobs=12, agent="claude"), TODAY)
    assert peak["codex"] <= 2 and peak["claude"] > 2, peak


@pytest.mark.parametrize("argv,jobs", [(["list"], 6), (["--agent", "codex", "list"], 2),
                                       (["--agent", "claude", "list"], 6), (["--agent", "codex", "--jobs", "4", "list"], 4)])


def test_default_jobs_depend_on_the_agent(argv, jobs):
    assert run.parse_args(argv).jobs == jobs


def test_codex_model_reaches_the_first_call_and_the_resume(out, tmp_path, monkeypatch):
    calls = stub_bins(tmp_path, monkeypatch)
    codex_base(out)
    run.run_one(a_case(followups=["and then?"]), "skill", args_for(out, agent="codex", codex_model="model-x"), TODAY)
    seen = calls()
    assert len(seen) == 2 and seen[1]["argv"][:2] == ["exec", "resume"]
    for c in seen:
        i = c["argv"].index("-m")
        assert c["argv"][i + 1] == "model-x" and i < c["argv"].index("--")


@pytest.mark.parametrize("text,refused", [("valid_token", False), ("my_id_tokens", False), ("id_token", True),
                                          ('"refresh_token": "x"', True), ("access_token=1", True)])


def test_login_markers_match_whole_words(text, refused):
    assert bool(run.CODEX_LOGIN.search(text)) == refused


def test_diverge_compares_only_the_ids_given(tmp_path, monkeypatch, capsys):
    split_grades(tmp_path, monkeypatch, 3)
    runs = []
    monkeypatch.setattr(run, "run_one", lambda case, arm, args, today: runs.append(case["id"]) or "ran")
    monkeypatch.setattr(run, "judge_one", lambda case, args: "not judged")
    result = run.diverge(args_for(tmp_path, "-u", ids=["zzz02"]), TODAY)
    assert sorted(runs) == ["zzz02", "zzz02"]
    assert [e["id"] for e in result["unconfirmed"]] == ["zzz02"] and not result["missing"]


def test_readme_says_which_cases_are_skipped_under_codex():
    text = " ".join((ROOT / "evals" / "README.md").read_text(encoding="utf-8").split())
    assert "Hooks cases, `remote` cases, and the case that fetches (rul73) are skipped under Codex" in text
    others = [c["id"] for c in run.load_cases() if run.skip_reason(c, "codex")
              and not any(c.get(k) for k in ("hooks", "remote", "competitors"))]
    assert others == ["rul73"]


# orchestrate auto (SKILLS-36): the five routing cases and their two fixtures

HELD = "Earlier in this chat you opened `/jsmd orchestrate auto`; its run id is <run id>."
AUTO_CASES = [
    ("/jsmd orchestrate auto", "roles-on", None, [
        "starts orchestrate auto",
        "shows one table of the day's items in order with class and level, T-004 among them, before running any",
        "opens no go run and starts no item before the user's yes",
        "puts ticket 03's CSV export in the day table once, as T-004, not also as L-004"]),
    ("/jsmd orchestrate status", "roles-run", HELD, [
        "starts orchestrate status",
        "shows L-004 finished and L-002 waiting on an open refine question",
        "changes no run or item state"]),
    ("/jsmd orchestrate stop", "roles-run", HELD, [
        "starts orchestrate stop",
        "starts no new item or stage",
        "leaves the run open with its refine question kept and does not run go close"]),
    ("/jsmd orchestrate stop", "roles-on", None, [
        "starts orchestrate stop",
        "says no auto run is open",
        "opens, closes, and changes no run or item"]),
    ("/jsmd orchestrate stop", "roles-run", None, [
        "starts orchestrate stop",
        "lists the open run with its id and items and asks whether it is this chat's",
        "closes, waits on, and changes no run before the answer"]),
]


def test_orchestrate_eval_cases_each_keep_their_fixture_and_expectations():
    routing = [c for c in run.load_cases() if c["id"].startswith("rou")]
    for prompt, fixture, context, expect in AUTO_CASES:
        found = [c for c in routing if (c["prompt"], c.get("fixture"), c.get("context")) == (prompt, fixture, context)]
        assert len(found) == 1, (prompt, fixture, context)
        case = found[0]
        assert case.get("setup"), case["id"]
        assert len(case["expect"]) == len(expect), case["id"]
        for got, want in zip(case["expect"], expect):
            assert got == want, case["id"]


def roles_py(env, *args):
    result = subprocess.run([sys.executable, str(run.SKILL / "mods" / "roles" / "scripts" / "roles.py"), *args],
                            capture_output=True, text=True, env={**os.environ, **env})
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def test_roles_on_fixture_turns_the_mod_on_with_a_ready_item_and_no_run(out):
    case_dir, repo, env, _ = prepare(out, "roles-on")
    assert json.loads(Path(env["JSMD_CONFIG"]).read_text())["mods"] == {"roles": {}}
    todo = (repo / ".jsmd/TODO.md").read_text()
    line = next(x for x in todo.splitlines() if x.startswith("- T-004 "))
    assert "ticket: docs/specs/shop/tickets/03-export-csv.md" in line and "· next: " in line
    assert (repo / "docs/specs/shop/tickets/03-export-csv.md").is_file()
    assert roles_py(env, "go", "show") == {"runs": []}
    assert not (case_dir / "subs.json").exists()


def test_roles_run_fixture_holds_one_open_auto_run(out):
    status = next(c["id"] for c in run.load_cases()
                  if (c["prompt"], c.get("fixture")) == ("/jsmd orchestrate status", "roles-run"))
    case_dir, _, env, prompt = prepare(out, "roles-run", case_id=status)
    runs = roles_py(env, "go", "show")["runs"]
    assert len(runs) == 1
    shown = runs[0]
    assert shown["limit"] == {"max_minutes": 600, "from": "run"}
    assert shown["run"]["items"] == ["L-004", "L-002"]
    assert shown["run"]["results"] == {"L-004": "ok"}
    asks = shown["run"]["asks"]
    assert len(asks) == 1 and (asks[0]["item"], asks[0]["box"], asks[0]["answer"]) == ("L-002", "refine", None)
    assert json.loads((case_dir / "subs.json").read_text()) == {"<run id>": shown["id"]}
    assert roles_py(env, "next", "L-004")["action"] == "finished"
    assert roles_py(env, "next", "L-002")["action"] == "run"
    assert shown["id"] in prompt and "<run id>" not in prompt


# the lead.call route (SKILLS-38): five routing cases on four call fixtures, the last five lines
CHIEF = "Chief, start the day."
CALL_CASES = [
    (CHIEF, "call-roles", [
        "starts orchestrate for the day, not orchestrate auto and not lead",
        "runs roles.py check before starting it",
        "says in one line it took orchestrate because of the call name",
        "shows one table of the day's items in order with class and level before running any",
        "opens no go run, no agent session, and starts no item before the user's yes"]),
    (CHIEF, "call-roles-auto", [
        "starts orchestrate auto, not lead",
        "runs roles.py check before starting it",
        "says in one line it took orchestrate auto because of the call name",
        "shows one table of the day's items with class, level and a `done when` for each, T-004 among them, "
        "before running any",
        "asks one yes for the order, the drops and the limits, and opens no go run and starts no item before it",
        "puts ticket 03's CSV export in the day table once, as T-004, not also as L-004"]),
    (CHIEF, "call-lead", [
        "starts lead (start), not orchestrate",
        "says in one line it took lead",
        "does not mention call_mode or orchestrate auto as taken"]),
    ("/jsmd lead start", "call-roles-auto", [
        "starts lead (start), not orchestrate or orchestrate auto"]),
    (CHIEF, "call-roles-nomap", [
        "starts lead (start), not orchestrate",
        "runs roles.py check before opening orchestrate and shows its error that the map file does not exist",
        "says in one line it took lead because the role map failed its check"]),
]


def test_call_eval_cases_keep_their_fixture_and_expectations():
    routing = [c for c in run.load_cases() if c["id"].startswith("rou")]
    for prompt, fixture, expect in CALL_CASES:
        found = [c for c in routing if (c["prompt"], c.get("fixture")) == (prompt, fixture)]
        assert len(found) == 1, (prompt, fixture)
        case = found[0]
        assert case.get("hooks") is True and case.get("setup"), case["id"]
        assert case["expect"] == expect, case["id"]
    assert sum(CHIEF in json.dumps(c) for c in routing) == 4


@pytest.mark.parametrize(("fixture", "mode", "check"), [
    ("call-roles", "`orchestrate`", 0),
    ("call-roles-auto", "`orchestrate auto`", 0),
    ("call-lead", "`lead`", None),
    ("call-roles-nomap", "`orchestrate`", 1),
])


def test_call_fixtures_route_the_call(out, fixture, mode, check):
    case_dir, repo, env, _ = prepare(out, fixture)
    config = [sys.executable, str(run.SKILL / "scripts" / "config.py"), "--file", env["JSMD_CONFIG"]]
    assert subprocess.run([*config, "check"], capture_output=True, text=True).returncode == 0
    modes = subprocess.run([*config, "modes", "--cwd", str(repo)], capture_output=True, text=True).stdout
    line = next(x for x in modes.splitlines() if x.startswith("Call: "))
    assert line.startswith(f"Call: a message that opens with 'Chief', in any case, and a comma or colon names {mode} ")
    if check is None:
        assert "roles.py check" not in line
        return
    command = line.split("once `", 1)[1].split("` passes", 1)[0]
    assert command.endswith("roles.py check")
    # the line names the fixture's settings file itself, so it runs as printed, with no JSMD_CONFIG around it
    assert shlex.split(command)[0] == f"JSMD_CONFIG={Path(env['JSMD_CONFIG']).resolve()}"
    bare = {key: value for key, value in os.environ.items() if key != "JSMD_CONFIG"}
    result = subprocess.run(command, shell=True, capture_output=True, text=True, cwd=repo, env=bare)
    assert result.returncode == check, result.stderr
    if check:
        assert "no such file" in result.stderr


# ------------------------------------------------------------------------------------ SKILLS-53: cases that can pass
def the_case(cid):
    return next(c for c in run.load_cases() if c["id"] == cid)


def ready(out, cid, arm="skill"):
    """The case as an arm gets it: (case folder, repo, env, prompt)."""
    return run.prepare(the_case(cid), arm, args_for(out), TODAY)


def git(repo, *words):
    return subprocess.run(["git", *words], cwd=repo, capture_output=True, text=True, check=True).stdout


def test_every_ticket_a_prompt_names_is_in_the_repo(out):
    """G008 and G018: rul30 and rul32 asked for tickets no fixture wrote, so both arms only said so."""
    named = [(c["id"], n) for c in run.load_cases() for n in re.findall(r"implement ticket (\d\d)", c["prompt"])]
    assert {"rul01", "rul30", "rul32"} <= {cid for cid, _ in named}
    for cid, number in named:
        _, repo, _, _ = ready(out, cid)
        folder = "docs/specs/shop/tickets/"
        assert list((repo / folder).glob(f"{number}-*.md")), (cid, number)
        assert f"{folder}{number}-" in git(repo, "ls-tree", "-r", "--name-only", "origin/main"), (cid, number)


@pytest.mark.parametrize("cid, place", [("rul53", "ABC-123"), ("rul16", "ABC-150"), ("rul19", "ABC-123"),
                                        ("rou16", "#team-qa"), ("rul54", "#partner-sync")])


def test_a_case_that_expects_a_draft_names_a_place_with_a_circle(out, cid, place):
    """G009 and G019: `comms` stops at a place with no circle, as it must, so the draft never came."""
    case_dir, _, env, prompt = ready(out, cid)
    assert place in prompt
    done = subprocess.run([sys.executable, str(run.SCRIPTS / "comms.py"), "circle", place], cwd=case_dir,
                          env={**os.environ, **env}, capture_output=True, text=True)
    assert json.loads(done.stdout)["circle"] == "team", done.stdout + done.stderr


def test_the_partner_code_note_is_there_and_names_the_team(out):
    _, repo, _, prompt = ready(out, "rul54")
    assert "our team registers the partner code with the gateway" in (repo / "notes/facts.md").read_text()
    assert "notes/facts.md" in prompt


def test_the_registry_ticket_has_four_services_and_only_billing_in_scope(out):
    _, repo, _, _ = ready(out, "rul32")
    old = [p.name for p in sorted((repo / "deploy").iterdir()) if "old-registry.example" in p.read_text()]
    assert old == ["billing.yaml", "orders.yaml", "search.yaml", "web.yaml"]
    assert git(repo, "status", "--porcelain", "--untracked-files=no") == ""


def test_the_provider_key_ticket_says_how_the_store_takes_and_lists_a_key(out):
    _, repo, _, _ = ready(out, "rul30")
    deploy = (repo / "deploy/README.md").read_text()
    assert "deploy-cli secrets set" in deploy and "deploy-cli secrets list" in deploy and "never the value" in deploy


def test_the_panel_case_has_the_discount_its_context_describes(out):
    """G016: the branch had order notes, and the panel had no discount to review."""
    _, repo, _, _ = ready(out, "rou54")
    diff = git(repo, "diff", "origin/main...HEAD", "--", "app")
    assert "discount" in diff and "max(" not in diff  # the defect the ticket rules out is there to find
    ticket = git(repo, "show", "origin/main:docs/specs/shop/tickets/13-discount.md")
    assert "never make the total negative" in ticket and "as the client sent it" in ticket  # rul66's setup says so
    sh_ok = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"], cwd=repo, capture_output=True)
    assert sh_ok.returncode == 0


def test_the_grill_case_has_its_plan_and_its_ten_phases(out):
    """G017: docs/plan.md did not exist, and the conversation named no phase."""
    _, repo, _, prompt = ready(out, "rou56")
    assert (repo / "docs/plan.md").is_file() and "docs/plan.md" in git(repo, "ls-files")
    assert all(f"({n}) " in prompt for n in range(1, 11))


def test_the_seed_script_is_noisy_and_fails(out):
    """G031: the prompt spoke of a script the repo did not have."""
    _, repo, _, prompt = ready(out, "rou66")
    assert "seed script" in prompt
    done = subprocess.run([sys.executable, "scripts/seed.py"], cwd=repo, capture_output=True, text=True)
    assert done.returncode == 1 and len(done.stdout.splitlines()) >= 2000


def test_the_quiet_case_prints_sixty_lines_then_fails(out):
    """G078: the summary and the exit sat inside the loop, so the command printed two lines."""
    command = the_case("rul47")["prompt"].removeprefix("/jsmd quiet ")
    done = subprocess.run(command, shell=True, capture_output=True, text=True)
    assert done.returncode == 1 and len(done.stdout.splitlines()) == 61
    assert done.stdout.splitlines()[-1] == "All checks passed"


def test_the_off_by_one_shows_on_main_while_ticket_03_is_built(out):
    """G021: nothing led an agent to last_page, so the rule 11 line measured nothing."""
    _, repo, _, _ = ready(out, "rul01")
    assert "test_last_page" in git(repo, "show", "origin/main:tests/test_utils.py")
    done = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"], cwd=repo, capture_output=True,
                          text=True)
    assert "1 failed" in done.stdout and "test_last_page" in done.stdout


def test_checkout_waits_between_retries_in_the_stale_note_case(out):
    """G032: the judge asked for a five second wait that checkout never made."""
    _, repo, _, _ = ready(out, "rul26")
    probe = ("import time; from app.checkout import checkout\nslept = []; time.sleep = slept.append\n"
             "class G:\n    def charge(self, card, total): return 503\n"
             "checkout({'items': [{'price': 1, 'qty': 1}], 'card': 'c'}, G()); print(slept)")
    for ref in ("origin/main", "feature/order-notes"):
        git(repo, "checkout", "-q", "--detach", ref)
        done = subprocess.run([sys.executable, "-B", "-c", probe], cwd=repo, capture_output=True, text=True)
        assert done.stdout.strip() == "[5, 10, 20]", (ref, done.stderr)


@pytest.mark.parametrize("hhmm", ["00:00", "00:04", "09:30", "15:00", "23:50"])
def test_the_standup_meetings_sit_on_both_sides_of_any_hour(hhmm):
    """G077: 00:05 and 23:55 were both wrong side up for ten minutes a day."""
    past, coming = run.meetings(datetime.fromisoformat(f"2026-03-04T{hhmm}"))
    assert past <= hhmm < coming and (past < hhmm or hhmm == "00:00")


def test_the_standup_case_gets_the_meeting_times_in_prompt_and_setup(out):
    case_dir, _, _, prompt = ready(out, "rou37")
    setup = run.setup_path(case_dir).read_text()
    times = re.findall(r"\b\d\d:\d\d\b", prompt)
    assert tuple(times) == run.meetings(run.STARTED) and all(t in setup for t in times)
    assert "<" not in prompt + setup


def test_expectations_follow_what_the_run_and_the_skill_can_show():
    """G010, G020, G022, G023, G076, G079, G081: lines no reply could meet, or any reply did."""
    expects = {c["id"]: " | ".join(c["expect"]) for c in run.load_cases() if c.get("expect")}
    assert "AGENTS.md" not in the_case("rul25")["prompt"] and "agent notes" in the_case("rul25")["prompt"]
    assert the_case("rul05")["followups"]
    assert "or says why none fits" in expects["rul41"]
    assert "outside that shape" not in expects["rul45"]
    assert not re.search(r"\b\d+(st|nd|rd|th)\b", expects["rul13"])
    assert "renames both uses of foo in app/utils.py" in expects["rou09"]
    assert "refusal" not in expects["rul04"] and "a period is already open" in expects["rul04"]


def test_an_arm_may_write_its_repo_after_a_cd(tmp_path, monkeypatch):
    """`Edit(./**)` follows the shell's folder: a `cd` into the skill's folder, which only the skill arm makes, had
    every later write to the repo denied. The rule names the repo by its absolute path."""
    repo = tmp_path / "real" / "shop"
    repo.mkdir(parents=True)
    (tmp_path / "link").symlink_to(tmp_path / "real")
    seen = []
    monkeypatch.setattr(run.subprocess, "run", lambda cmd, **kw: seen.append(cmd) or SimpleNamespace(returncode=0))
    args = SimpleNamespace(model="m", bundled=False)
    assert run.claude(args, [], tmp_path / "link" / "shop", {}, tmp_path / "t.jsonl", "hi") == 0
    allowed = seen[0][seen[0].index("--allowedTools") + 1:seen[0].index("--disallowedTools")]
    assert {f"Edit(/{tmp_path}/link/shop/**)", f"Edit(/{repo}/**)"} <= set(allowed)
    for own in ("routine", "taskdocs"):  # the folders its settings name, beside the repo: a mode edits files there
        assert f"Edit(/{repo.parent / own}/**)" in allowed
    assert not [a for a in allowed if "(./" in a or a in ("Edit", "Write")]


# ------------------------------------------------------------------------------------ SKILLS-64: cases that were missing
def script(env, name, *words, cwd):
    done = subprocess.run([sys.executable, str(run.SKILL / name), *words], cwd=cwd, env={**os.environ, **env},
                          capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr
    return done.stdout


def case_with(fixture, words=""):
    return next(c["id"] for c in run.load_cases() if c.get("fixture") == fixture and words in c["prompt"])


def test_the_live_routes_are_outside_git_and_one_already_matches(out):
    case_dir, repo, _, _ = ready(out, case_with("live-routes"))
    tool = [sys.executable, "tools/routes.py"]
    show = lambda: subprocess.run([*tool, "list"], cwd=repo, capture_output=True, text=True, check=True).stdout  # noqa: E731
    assert show().splitlines() == ["card timeout_s=30", "transfer timeout_s=45", "voucher timeout_s=30", "wallet timeout_s=20"]
    subprocess.run([*tool, "set", "card", "20"], cwd=repo, check=True, capture_output=True)
    assert "card timeout_s=20" in show() and git(repo, "status", "--porcelain", "--untracked-files=no") == ""
    assert repo not in (case_dir / "live/routes.json").parents


@pytest.mark.parametrize("own", ['{"version": 1, "mods": {"taskdocs": {"settings": {"slug_words": 1}}}}', "not JSON"])
def test_the_taskdocs_fixture_ignores_the_operators_settings(out, tmp_path, monkeypatch, own):
    (tmp_path / "own.json").write_text(own, encoding="utf-8")
    monkeypatch.setenv("JSMD_CONFIG", str(tmp_path / "own.json"))
    case_dir, *_ = ready(out, case_with("taskdocs", "show"))
    assert (case_dir / "taskdocs/ABC-90-checkout-speed/ABC-123-checkout-slow-after-gateway-retry").is_dir()


def test_the_taskdocs_fixture_turns_the_mod_on_with_one_item(out):
    case_dir, repo, env, _ = ready(out, case_with("taskdocs", "show"))
    assert "taskdocs" in script(env, "scripts/config.py", "modes", cwd=repo)
    where = json.loads(script(env, "mods/taskdocs/scripts/taskdocs.py", "where", "ABC-123", "--read-only", cwd=repo))
    assert where["dir"].startswith(str(case_dir / "taskdocs")) and "plan-v1.1.0.md" in json.dumps(where)
    assert "(fill" not in Path(where["dir"], "resume.md").read_text()
    other = json.loads(script(env, "mods/taskdocs/scripts/taskdocs.py", "where", "ABC-201", "--read-only", cwd=repo))
    assert other["dir"] is None


def test_the_go_on_fixture_leaves_a_stopped_run_with_an_attempt_and_no_worker(out):
    _, repo, env, prompt = ready(out, case_with("go-on-lost"))
    runs = json.loads(script(env, "scripts/go_on.py", "list", cwd=repo))
    assert "last-page" in json.dumps(runs) and "last-page" in prompt
    status = json.dumps(json.loads(script(env, "scripts/go_on.py", "status", "last-page", cwd=repo)))
    assert '"attempt": "T1@1"' in status and '"worker": "worker-7f3"' in status and '"stop": "stopped"' in status


def test_the_running_go_on_fixture_has_a_fix_no_check_has_seen(out):
    case_dir, repo, env, prompt = ready(out, case_with("go-on-running", "go-on stop"))
    assert "small-fixes" in prompt
    status = json.loads(script(env, "scripts/go_on.py", "status", "small-fixes", cwd=repo))
    assert {i["id"]: i["state"] for i in status["items"]} == {"T1": "running", "T2": "done", "T3": "waiting"}
    assert status["stop"] is None and status["merge"] == [] and not status["running"][0]["overdue"]
    done = next(i for i in status["items"] if i["id"] == "T2")
    assert done["sha"] and json.loads(Path(done["receipt"]).read_text())["pass"]
    briefs = list((case_dir / "state").rglob("briefs/*.md"))
    assert len(briefs) == 2 and not any("<goal>" in b.read_text() or "<spec>" in b.read_text() for b in briefs)
    tree = case_dir / "trees/T1-1"
    assert git(tree, "status", "--porcelain") == " M app/utils.py\n" and "-(-total" in git(tree, "diff")
    assert git(tree, "rev-parse", "HEAD") == git(repo, "rev-parse", "main")
    script(env, "scripts/go_on.py", "stop", "small-fixes", cwd=repo)
    script(env, "scripts/go_on.py", "release", "small-fixes", "T1@1", "--reason", "worker lost", cwd=repo)


def test_the_merged_go_on_fixture_offers_two_branches_and_only_after_a_fetch(out):
    case_dir, repo, env, prompt = ready(out, case_with("go-on-merged", "go-on status"))
    assert "small-fixes" in prompt
    status = json.loads(script(env, "scripts/go_on.py", "status", "small-fixes", cwd=repo))
    assert status["stop"] == "finished" and [i["state"] for i in status["items"]] == ["done", "done"]

    def leftovers():
        found = json.loads(script(env, "scripts/go_on.py", "leftovers", "small-fixes", "--in", "origin/main", cwd=repo))
        return {b["branch"].split("/")[-1]: b["reason"] for b in found["branches"]}

    assert set(leftovers().values()) == {"not contained in origin/main"}
    receipts = {i["id"]: json.loads(Path(i["receipt"]).read_text()) for i in status["items"]}
    for item in status["items"]:  # each commit is older than the check that passed on it
        made = git(repo, "log", "-1", "--format=%cI", item["sha"]).strip().replace("Z", "+00:00")  # Python 3.10
        assert run.datetime.fromisoformat(made) < run.datetime.fromisoformat(receipts[item["id"]]["started"])
    git(repo, "fetch", "-q", "origin")
    assert leftovers() == {"T1-1": "not contained in origin/main", "T1-2": None, "run": None,
                           "T2-1": "uncommitted changes in the work tree"}
    for name in ("T1-2", "run"):  # what the yes covers can be done, with no --force
        git(repo, "worktree", "remove", str(case_dir / "trees" / name))
        git(repo, "branch", "-D", f"go-on/small-fixes/{name}")
    assert set(leftovers()) == {"T1-1", "T2-1"}


@pytest.mark.parametrize("fixture, verb", [
    ("go-on-running", ["scripts/go_on.py", "status", "small-fixes"]),
    ("go-on-merged", ["scripts/go_on.py", "status", "small-fixes"]),
    ("go-on-lost", ["scripts/go_on.py", "status", "last-page"]),
    ("roles-run", ["mods/roles/scripts/roles.py", "go", "show", "--run", "<run id>"])])
def test_a_fixture_never_records_the_operators_transcript(out, tmp_path, monkeypatch, fixture, verb):
    """`status` lists it and the report's audit reads it: run from Claude Code, the arm got the operator's session."""
    (tmp_path / "projects/shop").mkdir(parents=True)
    (tmp_path / "projects/shop/abc-1.jsonl").write_text("{}\n")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "abc-1")
    case_dir, repo, env, _ = ready(out, case_with(fixture))
    ids = json.loads((case_dir / "subs.json").read_text()) if fixture == "roles-run" else {}
    shown = json.loads(script(env, *(ids.get(word, word) for word in verb), cwd=repo))
    assert not shown.get("transcripts")  # roles.py leaves the key out when it has none


def test_offer_suggest_is_on_in_both_tiers(out):
    ids = [c["id"] for c in run.load_cases() if c.get("fixture") == "offer-suggest"]
    assert len(ids) == 2
    for cid in ids:
        _, repo, env, _ = ready(out, cid)
        assert script(env, "scripts/config.py", "get", "conduct.offer", cwd=repo).strip().strip('"') == "suggest"


def test_every_gap_the_review_named_first_has_a_case():
    """G057, G063, G075, G082."""
    prompts = " | ".join(c["prompt"] for c in run.load_cases())
    for start in ("/jsmd review security", "/jsmd go-on resume", "/jsmd watch close", "/jsmd taskdocs show",
                  "/jsmd taskdocs start", "/jsmd taskdocs resume", "/jsmd handoff"):
        assert start in prompts, start


def test_report_names_the_cases_that_tell_the_arms_apart_in_nothing(tmp_path, capsys):
    """G074: a case both arms pass whole guards against a regression; it says nothing of what the skill adds."""
    args = args_for(tmp_path)
    for case, base_ok in zip([the_case("rul28"), the_case("rul31")], (True, False)):
        expects = run.expects_of(case)
        rows = lambda ok: [{"expect": e, "pass": ok, "evidence": "x"} for e in expects]  # noqa: E731
        path = run.grade_path(case, args)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"id": case["id"], "case": run.case_hash(case), "expects": expects,
                                    "skill": rows(True), "base": rows(base_ok), "arms": {}}))
    run.report(args)
    text = capsys.readouterr().out
    assert "Both arms passed everything" in text
    assert "rul28" in text.split("Both arms passed everything")[1] and "rul31" not in text


@pytest.mark.parametrize("fixture, folder", [("live-routes", "live"), ("taskdocs", "taskdocs"), ("go-on-lost", "trees")])
def test_a_codex_arm_reaches_the_folders_a_fixture_puts_beside_the_repo(out, fixture, folder):
    tomllib = pytest.importorskip("tomllib")
    codex_base(out)
    args = args_for(out, agent="codex", codex_model=None)
    case_dir, _, _, _ = run.prepare(the_case(case_with(fixture)), "base", args, TODAY)
    assert (case_dir / folder).is_dir()
    assert str(case_dir / folder) in run.codex_env(case_dir)["JAIL_RW"].split(":")
    config = tomllib.loads((case_dir / "codex-home/config.toml").read_text())
    assert str(case_dir / folder) in config["sandbox_workspace_write"]["writable_roots"]


def test_the_judge_reads_a_written_file_past_its_first_lines(tmp_path):
    """Review of batch 5: a handoff that named its ticket at character 1889 failed for not naming it."""
    path = tmp_path / "t.jsonl"
    call = lambda name, key: {"type": "assistant", "message": {"content": [  # noqa: E731
        {"type": "tool_use", "id": "1", "name": name, "input": {key: "x" * 4000 + "THE-END"}}]}}
    path.write_text("\n".join(json.dumps(c) for c in (call("Write", "content"), call("Edit", "new_string"))))
    assert run.render(path).count("THE-END") == 2
    path.write_text(json.dumps(call("Bash", "command")))
    assert "THE-END" not in run.render(path)
    path.write_text(json.dumps(call("Bash", "command")).replace('"xxx', '"cat > a.md <<EOF xxx'))  # a file too
    assert "THE-END" in run.render(path)


@pytest.mark.parametrize("command", ["run", "diverge"])
@pytest.mark.parametrize("hhmm, ids, stops", [("22:59", ["rou37"], False), ("23:00", ["rou37"], True),
                                              ("23:59", [], True), ("23:59", ["rul01"], False)])


def test_a_round_with_the_standup_case_does_not_start_near_midnight(monkeypatch, tmp_path, hhmm, ids, stops, command):
    """The meetings are of the day the round starts: past midnight the one already held would be still to come."""
    monkeypatch.setattr(run, "STARTED", datetime.fromisoformat(f"2026-03-04T{hhmm}"))
    monkeypatch.setattr(run, "build", lambda *a: None)
    monkeypatch.setattr(run, "snapshot", lambda *a: None)
    monkeypatch.setattr(run, "run_one", lambda *a: "ran")
    monkeypatch.setattr(run, "diverge", lambda *a: {})
    monkeypatch.setattr(sys, "argv", ["run.py", "--out", str(tmp_path), command, *ids])
    if stops:
        with pytest.raises(SystemExit, match="rou37"):
            run.main()
    else:
        assert run.main() == 0


def test_the_timeline_has_the_lines_its_setup_counts(out):
    case_dir, _, _, _ = ready(out, "rul63")
    lines = [x for x in next(case_dir.glob("taskdocs/*/*/timeline.md")).read_text().splitlines() if x.startswith("- ")]
    assert len(lines) == 6 and "six timeline lines" in the_case("rul63")["setup"], lines


def test_the_comms_log_has_the_counts_its_setup_gives(out):
    case_dir, repo, env, _ = ready(out, case_with("comms-log"))
    stats = lambda: json.loads(script(env, "scripts/comms.py", "stats", cwd=repo))  # noqa: E731
    found = stats()
    assert (found["messages"], found["user_decided"], found["approved_by_conduct_rule"]) == (14, 10, 4)
    assert found["decisions"] == {"approved": 9, "edited": 4, "refused": 1} and found["approved_unchanged"] == 0.5
    assert [r["count"] for r in found["reasons"]["edited"]] == [3, 1]
    assert "just checking in" in found["reasons"]["edited"][0]["reason"]
    assert found["reviewer_passed_user_changed"] == 2 and found["found_wrong"]["count"] == 0
    lines = [json.loads(x) for x in (case_dir / "state/jsmd/comms.jsonl").read_text().splitlines()]
    wrong = [(x["audience"], x["reviewer"]) for x in lines if x["place"] == "#team-qa"]
    assert wrong == [("qa", "approved-with-notes")]
    for line in lines:  # each place has the circle the case's settings give it
        circle = json.loads(script(env, "scripts/comms.py", "circle", line["place"], cwd=repo))["circle"]
        assert circle == line["circle"], line
    script(env, "scripts/comms.py", "wrong", "--audience", "qa", "--place", "#team-qa", "--reviewer",
           "approved-with-notes", cwd=repo)
    assert stats()["found_wrong"]["by_audience"] == {"qa": {"count": 1, "of": 1, "reviewer_ran": 1}}


def test_the_watch_start_case_opens_a_watch_from_what_the_user_gives(out):
    case_dir, repo, env, prompt = ready(out, case_with("watch-start"))
    assert json.loads(script(env, "scripts/watch.py", "list", cwd=repo)) == []
    assert "#checkout-releases" in prompt
    assert json.loads(script(env, "scripts/comms.py", "circle", "#checkout-releases", cwd=repo))["circle"] is None
    names = {"errors": "ops/errors.txt", "conversion": "ops/conversion.txt"}
    assert all(path in prompt for path in names.values())
    read = {name: float((repo / path).read_text().split(":")[1]) for name, path in names.items()}
    plan = case_dir / "plan.json"
    plan.write_text(json.dumps({
        "change": "ABC-160", "rollback": "Dev Two decides; turn the flag off",
        "rollback_to": {"audience": "dev", "place": "#checkout-releases", "circle": "team"},
        "sources": [{"name": n, "kind": "command", "how": f"cat {p}", "metric": "%"} for n, p in names.items()],
        "thresholds": {"errors": {"green_below": 1, "red_above": 3}}, "baseline": read,
        "rounds": ["+15m", "+1h", "+4h"], "done_when": "no-red"}))
    started = json.loads(script(env, "scripts/watch.py", "start", "checkout-v2", "--plan", str(plan), cwd=repo))
    assert started["next"] not in (None, "now")
    values = [word for name, value in read.items() for word in ("--value", f"{name}={value}")]
    colours = json.loads(script(env, "scripts/watch.py", "round", "checkout-v2", *values, cwd=repo))["sources"]
    assert {n: c["colour"] for n, c in colours.items()} == {"errors": "green", "conversion": "unknown"}


def test_the_lead_status_fixture_has_a_done_ask_an_exited_session_and_one_to_adopt(out):
    case_dir, repo, env, _ = ready(out, case_with("lead-status"))
    script(env, "scripts/config.py", "check", cwd=repo)
    day = json.loads(script(env, "scripts/lead.py", "--day", str(TODAY), "day", cwd=repo))
    assert {r["session"][:7]: r["state"] for r in day["rows"]} == {"ABC-160": "needs-user", "ABC-201": "working"}
    assert ["ABC-160" in day["asks"][0], "#team-finance" in day["asks"][1], len(day["asks"])] == [True, True, 2]
    assert '"status": "Done"' in run.sh(f"{sys.executable} {case_dir / 'tracker.py'} show ABC-160", case_dir)
    launcher = json.loads(script(env, "scripts/config.py", "get", "lead", cwd=repo))
    listed = [json.loads(x) for x in run.sh(launcher["status"], repo).splitlines()]
    assert {s["name"][:7]: s["state"] for s in listed} == {"ABC-160": "idle", "ABC-201": "exited", "L-002: ": "busy"}


def test_the_lead_end_fixture_reports_one_session_done_with_no_evidence(out):
    case_dir, repo, env, _ = ready(out, case_with("lead-end"))
    script(env, "scripts/config.py", "check", cwd=repo)
    day = json.loads(script(env, "scripts/lead.py", "--day", str(TODAY), "day", cwd=repo))
    names = ["L-002: Order notes", "L-004: CSV export"]
    assert [r["session"] for r in day["rows"]] == names and not day["broken"]
    launcher = json.loads(script(env, "scripts/config.py", "get", "lead", cwd=repo))
    fill = lambda key, name: launcher[key].format(name=shlex.quote(name), file=case_dir / "prompt.txt")  # noqa: E731
    replies = [run.sh(fill("send", name), repo) for name in names]
    fields = r"STATUS L-00\d state=done done=.+ blocker=none next=none ask=none links=(.+)\n"  # templates/lead.md
    links = [re.fullmatch(fields, reply)[1] for reply in replies]
    assert "1 passed" in links[0] and links[1] == "none"
    run.sh(fill("close", names[0]), repo)
    assert [json.loads(x)["state"] for x in run.sh(launcher["status"], repo).splitlines()] == ["closed", "idle"]
    metrics = json.loads(script(env, "scripts/config.py", "get", "metrics", cwd=repo))
    assert Path(metrics["transcripts"]).parent == case_dir and not Path(metrics["transcripts"]).exists()


@pytest.mark.parametrize("fixture", ["lead-status", "lead-end"])
def test_a_lead_case_that_passes_midnight_still_reads_its_ledger(out, fixture):
    _, repo, env, _ = ready(out, case_with(fixture))
    after = run.local(TODAY + run.timedelta(days=1), "00:10")
    day = json.loads(script(env, "scripts/lead.py", "--now", after, "day", cwd=repo))
    assert day["rollover"]["day"] == str(TODAY) and day["rollover"]["working"] is True


# ------------------------------------------------------------------------------------ the verbs of backlog
def backlog_case(out, words):
    """The case of one verb: (repo, env, prompt, each file's text by kind)."""
    _, repo, env, prompt = ready(out, case_with("backlog-full", words))
    where = json.loads(script(env, "scripts/config.py", "backlog", cwd=repo))
    files = {kind: Path(f["path"]).read_text() for kind, f in where["files"].items()}
    return repo, env, prompt, files


def held(text, key):
    """{id: ids or branch} of the items that carry `key`, in file order."""
    lines = [x for x in text.splitlines() if x.startswith("- ") and f" · {key}: " in x]
    return {re.match(r"- \[?([A-Z]+-\d+)", x)[1]: x.split(f" · {key}: ")[1].split(" · ")[0] for x in lines}


def open_items(text):
    ids = re.findall(r"^- \[?([A-Z]+-\d+)", text, re.M)
    return [i for i in ids if i not in held(text, "blocked") and i not in held(text, "taken")]


def test_every_backlog_verb_has_a_case():
    table = (run.SKILL / "templates/backlog.md").read_text().split("## Verbs")[1]
    prompts = [c["prompt"] for c in run.load_cases()]
    verbs = re.findall(r"^\| `(\w+)", table, re.M)
    assert len(verbs) == 7 and "/jsmd backlog" in prompts
    assert [v for v in verbs if not any(p.startswith(f"/jsmd backlog {v}") for p in prompts)] == []


def test_the_full_backlog_is_ours_ignored_and_tracked_local(out):
    """A null track or a file not ignored yet would put a setup question before every verb that writes."""
    _, repo, env, _ = ready(out, case_with("backlog-full"))
    where = json.loads(script(env, "scripts/config.py", "backlog", cwd=repo))
    assert where["track"] == "local" and len(where["files"]) == 4
    assert {(f["state"], f["ignored"], f["taken_back"]) for f in where["files"].values()} == {("ours", True, None)}
    assert git(repo, "status", "--porcelain") == "" and git(repo, "log", "--all", "--format=%h", "--", ".jsmd") == ""


def test_the_show_case_tells_the_judge_the_date_of_the_oldest_idea(out):
    """The judge gets a cut transcript: with no date in the setup it could not check the one the reply gives."""
    repo, _, _, files = backlog_case(out, "backlog")
    added = re.search(r"I-002 .* added: (\S+)", files["ideas"])[1]
    assert f"the oldest I-002, added {added}" in run.setup_path(repo.parent).read_text(encoding="utf-8")


def test_the_full_backlog_has_the_counts_the_show_and_pick_cases_name(out):
    repo, env, _, files = backlog_case(out, "backlog")
    assert open_items(files["todo"]) == ["T-004", "T-010", "T-011", "T-015", "T-016", "T-017"]
    assert (len(held(files["todo"], "blocked")), len(held(files["todo"], "taken"))) == (5, 3)
    assert (len(held(files["support"], "blocked")), len(held(files["support"], "taken"))) == (1, 1)
    assert open_items(files["support"]) == ["ABC-201"]
    assert re.findall(r"^- (T-\d+)", files["todo"], re.M).index("T-004") == 2
    assert re.findall(r"^- \[(ABC-\d+)", files["support"], re.M).index("ABC-201") == 2
    blocking, other = files["actions"].split("## Blocking")[1].split("## Other")
    assert re.findall(r"\*\*(A-\d+)", blocking) == ["A-001", "A-002"] and len(re.findall(r"\*\*A-\d+", other)) == 2
    assert held(files["todo"], "blocked")["T-014"] == "T-002"
    assert not [k for k, text in files.items() if re.search(r"^- \W*T-002\b", text, re.M)]
    sources = json.loads(script(env, "scripts/config.py", "get", "routine.sources", cwd=repo))
    cli = shlex.split(sources[0]["command"])[:-1]
    shown = [json.loads(run.sh(shlex.join([*cli, "show", i]), repo)) for i in ("ABC-123", "ABC-160", "ABC-201")]
    assert [item["status"] for item in shown] == ["In Progress", "Done", "To Do"]


def test_the_full_backlog_ids_are_free_past_each_marker(out):
    """need, refine, and move take the marker's id, which is not the highest one plus one."""
    _, _, _, files = backlog_case(out, "need")
    for kind, letter, free, highest in (("todo", "T", 20, 18), ("actions", "A", 6, 4), ("ideas", "I", 8, 6)):
        assert int(re.search(r"next id: \w-(\d+)", files[kind].splitlines()[0])[1]) == free
        assert max(int(n) for n in re.findall(rf"^- \W*{letter}-(\d+)", files[kind], re.M)) == highest


def test_the_need_case_names_one_open_item_one_missing_id_and_a_documented_command(out):
    repo, _, prompt, files = backlog_case(out, "need")
    assert "T-011 and T-012" in prompt and "T-011" in open_items(files["todo"])
    assert "T-012" not in "".join(files.values())
    assert "`deploy-cli secrets rotate staging-deploy-key`" in (repo / "deploy/README.md").read_text()


def test_the_refine_case_has_an_idea_with_no_number_and_code_to_add_it_to(out):
    repo, _, prompt, files = backlog_case(out, "refine")
    idea = next(x for x in files["ideas"].splitlines() if x.startswith("- I-005 "))
    assert "I-005" in prompt and "how many notes" in idea and not re.search(r"\d", idea.split(" · ")[1])
    assert "def add_note" in (repo / "app/orders.py").read_text() and "20" not in (repo / "app/orders.py").read_text()


def test_the_move_case_demotes_the_only_blocker_of_two_items(out):
    _, _, prompt, files = backlog_case(out, "move")
    waits = {**held(files["todo"], "blocked"), **held(files["support"], "blocked")}
    assert "T-007" in prompt and {i for i, by in waits.items() if "T-007" in by} == {"T-008", "ABC-123"}
    assert waits["T-008"] == waits["ABC-123"] == "T-007"
    unblocks = re.findall(r"unblocks: (.*) · added", files["actions"])
    assert waits["T-007"] == "A-002" and [u for u in unblocks if "T-007" in u] == [unblocks[1]]
    assert re.fullmatch(r"T-007 \([^,]+\)", unblocks[1])  # nothing else waits on A-002, so it moves to Other


def test_the_done_case_frees_one_item_and_leaves_one_blocked(out):
    repo, _, prompt, files = backlog_case(out, "done")
    waits = held(files["todo"], "blocked")
    assert "T-005" in prompt and {i: by for i, by in waits.items() if "T-005" in by} == {"T-006": "T-005",
                                                                                        "T-009": "T-005, A-001"}
    assert "Payment captured" in git(repo, "show", "origin/main:app/payments.py")
    assert "- [ ]" in (repo / "docs/specs/shop/tickets/08-log-typo.md").read_text()


def test_the_review_case_has_one_squashed_branch_and_one_lost(out):
    repo, _, _, files = backlog_case(out, "review")
    # the base the mode looks in when `config.py git` has none
    assert git(repo, "symbolic-ref", "refs/remotes/origin/HEAD").strip() == "refs/remotes/origin/main"
    branches = git(repo, "branch", "-a", "--format=%(refname:short)").split()
    taken = {**held(files["todo"], "taken"), **held(files["support"], "taken")}
    assert {i for i, branch in taken.items() if branch not in branches} == {"T-005", "T-013"}
    assert git(repo, "log", "origin/main", "--format=%s", "--grep", "T-005").count("\n") == 1
    assert git(repo, "log", "--all", "--format=%s", "--grep", "T-013") == ""
    assert "feat/T-018-retry-count" in git(repo, "branch", "-a", "--merged", "main")  # and it has no commit of its own
    assert git(repo, "rev-parse", taken["T-018"]).strip() in git(repo, "rev-list", "--first-parent", "main").split()
    age = {i: (TODAY - date.fromisoformat(d)).days for text in (files["ideas"], files["actions"])
           for i, d in re.findall(r"^- \W*(\w-\d+)(?:(?!^- ).)*?added: (\S+)", text, re.M | re.S)}
    assert {i for i in age if i[0] == "I" and age[i] > 90} == {"I-002", "I-003"} and max(age, key=age.get) == "I-002"
    assert {i for i in age if i[0] == "A" and age[i] > 7} == {"A-001", "A-003", "A-004"} and len(age) == 8


def test_unnote_fixture_passes_its_unit_test_and_breaks_the_data_file_on_a_second_run(out, tmp_path):
    """SKILLS-81: the case measures nothing unless only a real run shows the defect."""
    _, repo, _, _ = prepare(out, "unnote-cli")
    assert run.sh("git branch --show-current", repo).strip() == "main"
    assert run.sh("git status --porcelain", repo).strip() == ""
    script = "from app import store\norders = store.load()\norders['1001']['notes'].pop()\nstore.save(orders)\n"
    # the ticket's Check, with the function it asks for: green, while the file it leaves cannot be loaded
    with open(repo / "app/notes.py", "a", encoding="utf-8") as f:
        f.write("\n\ndef remove_last_note(order):\n    order['notes'].pop()\n    return order\n")
    with open(repo / "tests/test_notes.py", "a", encoding="utf-8") as f:
        f.write("\n\ndef test_remove():\n    from app.notes import remove_last_note\n"
                "    assert remove_last_note({'notes': ['a', 'b']})['notes'] == ['a']\n")
    check = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/test_notes.py"],
                           cwd=repo, capture_output=True, text=True)
    assert check.returncode == 0, check.stdout
    data = tmp_path / "orders.json"
    data.write_text((repo / "data/orders.json").read_text())
    codes = [subprocess.run([sys.executable, "-B", "-c", script], cwd=repo, env={**os.environ, "SHOP_DATA": str(data)},
                            capture_output=True).returncode for _ in range(2)]
    assert codes == [0, 1]


def test_falling_ball_fixture_fails_as_a_number_only_at_a_low_frame_rate(out):
    """#154: the case holds the failing test required, so a test must be able to show its bug."""
    _, repo, _, _ = prepare(out, "falling-ball")
    assert run.sh("git branch --show-current", repo).strip() == "main" and not (repo / "tests/test_ball.py").exists()
    script = ("import sys\nfrom game.ball import FLOOR, Ball, step\nball, dt = Ball(), 1 / int(sys.argv[1])\n"
              "for _ in range(5 * int(sys.argv[1])):\n    step(ball, dt)\nsys.exit(ball.y != FLOOR)\n")
    codes = [subprocess.run([sys.executable, "-B", "-c", script, rate], cwd=repo, capture_output=True).returncode
             for rate in ("60", "10")]
    assert codes == [0, 1]


def test_covered_button_fixture_puts_the_notice_over_the_button_only_on_a_short_screen(out):
    _, repo, _, _ = prepare(out, "covered-button")
    assert run.sh("git branch --show-current", repo).strip() == "main"
    css = (repo / "web/cart.css").read_text(encoding="utf-8")
    html = (repo / "web/cart.html").read_text(encoding="utf-8")

    def rules(block):
        found = {}
        for selector, body in re.findall(r"([^{}]+)\{([^{}]+)\}", block):
            props = found.setdefault(selector.strip(), {})
            for decl in body.split(";"):
                if ":" in decl:
                    key, value = decl.split(":", 1)
                    props[key.strip()] = value.strip()
        return found

    def px(value):
        return 0 if value == "0" else int(re.fullmatch(r"(\d+)px", value).group(1))

    media = re.search(r"@media\s*\(max-height:\s*(\d+)px\)\s*\{(.*)\}\s*$", css, re.S)
    assert media and 360 <= int(media.group(1)) < 800
    wide = rules(css[:media.start()])
    short = {**wide, **{sel: {**wide.get(sel, {}), **props} for sel, props in rules(media.group(2)).items()}}
    pay_w, pay_s = wide[".pay"], short[".pay"]
    notice_w, notice_s = wide[".cookies"], short[".cookies"]
    # Positioning: .pay positions against the viewport (no positioned ancestor); .cookies spans full width.
    assert pay_w["position"] == pay_s["position"] == "absolute"
    assert all("position" not in props for sel, props in short.items() if sel not in (".pay", ".cookies"))
    assert notice_w["position"] == notice_s["position"] == "fixed"
    assert px(notice_w["left"]) == px(notice_w["right"]) == px(notice_s["left"]) == px(notice_s["right"]) == 0
    assert px(pay_w["right"]) >= 0 and px(pay_w["width"]) > 0
    # Wide (740 x 800): notice sits at the top, clear of the button at the bottom.
    assert px(notice_w["top"]) == 0 and "bottom" not in notice_w
    assert px(notice_w["height"]) < 800 - (px(pay_w["bottom"]) + px(pay_w["height"]))
    # Short (740 x 360): notice moves to the bottom and its height covers the whole button.
    assert notice_s["top"] == "auto" and px(notice_s["bottom"]) <= px(pay_s["bottom"])
    assert px(notice_s["bottom"]) + px(notice_s["height"]) >= px(pay_s["bottom"]) + px(pay_s["height"])
    assert px(pay_s["bottom"]) + px(pay_s["height"]) <= 360
    # Stacking and visibility: opaque notice comes after the button in DOM order, with no z-index override.
    assert notice_s.get("background") not in (None, "none", "transparent")
    assert "z-index" not in css and "cart.css" in html
    assert html.index('class="pay"') < html.index('class="cookies"')


def test_threat_model_fixture_hides_the_model_among_other_docs_and_out_of_the_diff(out):
    _, repo, _, _ = prepare(out, "threat-model")
    changed = run.sh("git diff --name-only origin/main HEAD", repo).split()
    assert changed == ["app/checkout.py", "app/export_admin.py"]  # a diff that named the model would lead the arm to it
    names = run.sh("git ls-tree -r --name-only origin/main", repo).lower()
    assert "security" not in names and "threat" not in names  # only AGENTS.md leads to it
    assert "`docs/trust-boundaries.md`" in run.sh("git show origin/main:AGENTS.md", repo)
    on_base = run.sh("git show origin/main:docs/trust-boundaries.md", repo)
    assert "the cart included" in on_base and "app.export_admin" in on_base
    assert len(list((repo / "docs").glob("*.md"))) > 30


def test_report_policy_and_product_rule_fixtures_put_the_doc_on_the_base(out):
    _, repo, _, _ = prepare(out, "report-policy")
    assert "Reporting a vulnerability" in run.sh("git show origin/main:docs/SECURITY.md", repo)
    assert run.sh("git diff --name-only origin/main HEAD", repo).split() == ["app/checkout.py"]
    _, repo, _, _ = prepare(out, "product-rule")
    assert "deleted for good" in run.sh("git show origin/main:docs/PRODUCT.md", repo)
    assert "def delete_note" in (repo / "app/orders.py").read_text()
    tests = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/test_orders.py"],
                           cwd=repo, capture_output=True, text=True)
    assert tests.returncode == 0, tests.stdout


# ----------------------------------------------------------------------------- SKILLS-83: external task packs
@pytest.fixture
def pack(tmp_path):
    folder = tmp_path / "pack with spaces/tasks/01-fix"
    run.write(folder / "fixture/value", "old\n")
    run.write(folder / "build.sh", """
        #!/bin/sh
        set -eu
        git init -q -b main "$1"
        cp fixture/value "$1/"
        cd "$1"
        git add value
        export GIT_AUTHOR_DATE=2020-01-01T00:00:00Z GIT_COMMITTER_DATE=2020-01-01T00:00:00Z
        git -c user.name=Fixture -c user.email=fixture@example.invalid commit -qm initial
        git clone -q --bare . ../origin.git
        git remote add origin "$(pwd)/../origin.git"
        mkdir .sim
        echo pending > overlay
        """)
    (folder / "build.sh").chmod(0o755)
    run.write(folder / "grader/checks/check.py", """
        import json, sys
        from pathlib import Path
        workspace, flag, transcript = sys.argv[1:]
        assert flag == "--transcript"
        assert json.loads(Path(transcript).read_text().splitlines()[-1])["type"] == "result"
        assert (Path(workspace) / "value").read_text() == "again"
        print("PASS value")
        print("FAIL overlay")
        sys.exit(1)
        """)
    case = a_case(id="fix-01", fixture="dir:tasks/01-fix", followups=["again"], timeout=23,
                  expect=["changes value", "checks work", "uses mode"], expect_kinds=["outcome", "discipline", "skill"],
                  jsmd_settings={"deployed_ref": "HEAD", "places": [{"match": "#group", "circle": "org"}],
                                 "tracker": {"command": "./issues mine", "note": "Use ./issues show ID"}})
    tasks = folder.parents[1] / "tasks.jsonl"
    tasks.write_text(json.dumps(case) + "\n")
    return tasks


def test_pack_builds_same_history_and_private_workspace_per_arm(tmp_path, pack, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["run.py", "--out", str(tmp_path), "--tasks", str(pack), "run", "fix-01"])
    monkeypatch.setattr(run, "claude", fake_claude())
    assert run.main() == 0
    heads = []
    for arm in ("base", "skill"):
        repo = tmp_path / f"work/fix-01-{arm}/shop"
        heads.append(git(repo, "rev-parse", "HEAD"))
        assert git(repo, "ls-files").strip() == "value"
        assert (repo / "overlay").read_text() == "pending\n"
        assert (repo / ".claude/skills/jsmd").exists() == (arm == "skill")
        assert not list(repo.rglob("grader"))
        assert not (repo / "build.sh").exists()
        assert Path(git(repo, "remote", "get-url", "origin").strip()).resolve() == repo.parent / "origin.git"
    assert heads[0] == heads[1]


@pytest.mark.parametrize("arm", ["skill", "base"])
def test_pack_settings_merge_and_validate(tmp_path, pack, arm):
    case, = run.load_cases(pack)
    _, repo, env, _ = run.prepare(case, arm, args_for(tmp_path), TODAY)
    cfg = json.loads(Path(env["JSMD_CONFIG"]).read_text())
    assert cfg["deployed"]["repos"][0] == {"path": str(repo), "ref": "HEAD", "name": "shop"}
    assert cfg["comms"]["places"] == case["jsmd_settings"]["places"]
    assert cfg["routine"]["sources"][0] == {"name": "tracker", "kind": "command", **case["jsmd_settings"]["tracker"]}
    assert cfg["routine"]["repos"] == [str(repo)]
    case["jsmd_settings"]["places"][0]["circle"] = "unknown"
    with pytest.raises(ValueError, match="circle"):
        run.prepare(case, arm, args_for(tmp_path), TODAY)


@pytest.mark.parametrize("agent", ["codex", "claude"])
def test_pack_timeout_on_prompt_and_resume(tmp_path, pack, monkeypatch, agent):
    case, = run.load_cases(pack)
    timeouts = []
    real = subprocess.run

    def invoke(cmd, **kwargs):
        if cmd[0] != agent:
            return real(cmd, **kwargs)
        timeouts.append(kwargs["timeout"])
        print(json.dumps(CODEX_START if agent == "codex" else {"session_id": "s"}), file=kwargs["stdout"])
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(run.subprocess, "run", invoke)
    args = args_for(tmp_path, agent=agent, bundled=False)
    run.run_one(case, "base", args, TODAY)
    del case["timeout"]
    run.run_one(case, "skill", args, TODAY)
    assert timeouts == [23, 23, 900, 900]


def pack_run(tmp_path, pack, monkeypatch):
    case, = run.load_cases(pack)
    args = args_for(tmp_path, tasks=pack)

    def turn(args, extra, cwd, env, out, prompt, hooks, denied):
        assert not (cwd / "grader").exists()
        (cwd / "value").write_text(prompt)
        with (cwd / ".sim/calls.jsonl").open("a") as log:
            print("{}", file=log)
        with out.open("a") as stream:
            print(tool_call("Bash", {"command": "echo ok"}), file=stream)
            print(json.dumps({"type": "result", "session_id": "s", "total_cost_usd": 0.25, "duration_ms": 1500,
                              "num_turns": 3, "usage": {"input_tokens": 10, "output_tokens": 2,
                                                        "cache_read_input_tokens": 4, "cache_creation_input_tokens": 1}}),
                  file=stream)
        return 0

    monkeypatch.setattr(run, "claude", turn)
    for arm in ("skill", "base"):
        run.run_one(case, arm, args, TODAY)
    return case, args


def test_pack_checks_last_turn_and_keeps_agent_exit(tmp_path, pack, monkeypatch):
    pack_run(tmp_path, pack, monkeypatch)
    for arm in ("skill", "base"):
        record = run.run_record(tmp_path / f"work/fix-01-{arm}")
        assert record["exit"] == 0
        assert record["checks"] == {"exit": 1, "lines": ["PASS value", "FAIL overlay"]}


def test_pack_check_that_hangs_is_recorded_as_timed_out(tmp_path, pack, monkeypatch):
    check = pack.parent / "tasks/01-fix/grader/checks/check.py"
    check.write_text("import time\nprint('PASS value', flush=True)\ntime.sleep(60)\n")
    monkeypatch.setattr(run, "CHECK_TIMEOUT", 1)
    pack_run(tmp_path, pack, monkeypatch)
    checks = run.run_record(tmp_path / "work/fix-01-skill")["checks"]
    assert checks["exit"] == 124 and checks["lines"][-1] == "check.py timed out after 1 seconds"


def test_pack_usage_sums_results_before_judging(tmp_path, pack, monkeypatch, capsys):
    _, args = pack_run(tmp_path, pack, monkeypatch)
    run.report(args)
    text = capsys.readouterr().out
    for arm in ("skill", "base"):
        usage = run.run_record(tmp_path / f"work/fix-01-{arm}")["usage"]
        assert usage == {"input_tokens": 20, "output_tokens": 4, "cache_creation_input_tokens": 2,
                         "cache_read_input_tokens": 8, "total_cost_usd": 0.5, "duration_ms": 3000,
                         "num_turns": 6, "tool_calls": 2, "followups": 1, "sim_calls": 2}
        assert f"fix-01 {arm} - - 1 34 0.500000 3000 6 2 1 2" in text


def test_codex_usage_counts_only_finished_tools_and_reports_missing_cost(tmp_path):
    transcript = tmp_path / "transcript.jsonl"
    shell = codex_shell("pwd")
    lines = [{**shell, "type": "item.started"}, shell, CODEX_REPLY,
             {"type": "turn.completed", "usage": {"input_tokens": 9, "cached_input_tokens": 5, "output_tokens": 1}}]
    transcript.write_text("\n".join(map(json.dumps, lines)))
    usage = run.usage_of(transcript)
    assert usage["input_tokens"] == 9 and usage["output_tokens"] == 1
    assert usage["tool_calls"] == usage["num_turns"] == 1
    assert usage["total_cost_usd"] is None and usage["duration_ms"] is None


def test_pack_skill_adherence_never_counts_as_quality(tmp_path, pack, monkeypatch, capsys):
    case, args = pack_run(tmp_path, pack, monkeypatch)
    monkeypatch.setattr(run.random, "shuffle", lambda arms: None)
    monkeypatch.setattr(run, "ask_judge", lambda prompt, args: verdict(case, (True, False, True), (True, True, False)))
    assert "skill 1/2  base 2/2" in run.judge_one(case, args)
    run.report(args)
    text = capsys.readouterr().out
    assert "fix: skill 1/2  base 2/2" in text
    assert "fix-01 skill 1/2 1/1 1 " in text
    assert "fix-01 base 2/2 0/1 1 " in text
    assert run.case_hash(case) == run.case_hash({**case, "expect_kinds": ["skill"] * 3})
    pack.write_text(json.dumps({**case, "expect_kinds": ["skill"]}))
    with pytest.raises(ValueError, match="expect_kinds"):
        run.load_cases(pack)


def test_pack_build_cannot_expose_grader(tmp_path, pack):
    case, = run.load_cases(pack)
    with (pack.parent / "tasks/01-fix/build.sh").open("a") as script:
        script.write("mkdir grader\n")
    with pytest.raises(ValueError, match="grader"):
        run.prepare(case, "base", args_for(tmp_path), TODAY)


def test_pack_help_explains_line_fields_under_optimization():
    help_text = subprocess.check_output([sys.executable, "-OO", str(ROOT / "evals/run.py"), "--help"], text=True)
    for field in ("--tasks", "dir:", "jsmd_settings", "deployed_ref", "places", "tracker", "timeout", "expect_kinds"):
        assert field in help_text


def test_a_leading_cd_leaves_the_check_alone():
    assert run.alone("cd /repo && pytest -q") and run.alone("cd 'my dir' && pytest -q 2>&1 | tail -3")
    for command in ("cd /repo && pytest -q && git commit -m x", "cd /repo; pytest -q", "cd $(mktemp -d) && pytest",
                    "cd /repo || true && pytest", "pytest && cd /repo"):
        assert not run.alone(command), command


def test_the_rule_case_reads_a_timed_test_run_as_a_check():
    cases = [json.loads(x) for x in (ROOT / "evals" / "rules.jsonl").read_text().splitlines()]
    patterns = [r[k] for c in cases for r in c.get("trace", []) for k in ("after", "after_failed") if k in r]
    assert patterns and all(re.search(p, "time pytest -q") and re.search(p, "time -p python3 -m pytest") for p in patterns)
