import importlib.util
import os
import shutil
import json
import subprocess
import sys
from datetime import date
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


def prepare(out, fixture, arm="skill"):
    case = next(c for c in run.load_cases() if c.get("fixture") == fixture)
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


def test_hooks_case_gives_the_readme_hooks_to_the_skill_arm_only(out):
    case = next(c for c in run.load_cases() if c.get("hooks"))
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
    setup = (case_dir / "setup.txt").read_text(encoding="utf-8")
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
    env = run.arm_env({"JSMD_CONFIG": "/c.json"})
    assert "OPERATOR_TOKEN" not in env and "JSMD_EXTRA" not in env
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
