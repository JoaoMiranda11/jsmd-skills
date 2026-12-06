import importlib.util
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
    assert (skill_repo / ".claude/skills/jsmd").resolve() == run.SKILL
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
