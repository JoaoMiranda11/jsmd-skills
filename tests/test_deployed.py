import json
import os
from pathlib import Path
import subprocess

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "skills" / "jsmd" / "scripts" / "deployed.py"
GIT_ENV = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com", "GIT_CONFIG_GLOBAL": os.devnull}


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, env=GIT_ENV, check=True, capture_output=True,
                          encoding="utf-8").stdout.strip()


@pytest.fixture
def repo(tmp_path):
    """A clone whose origin/main is deployed and whose working tree and local branch have moved on."""
    upstream = tmp_path / "upstream"
    upstream.mkdir()
    git(upstream, "init", "-q", "-b", "main")
    (upstream / "app").mkdir()
    (upstream / "app" / "retry.py").write_text("DELAY = 5\n\ndef backoff(n):\n    return DELAY * n\n")
    git(upstream, "add", ".")
    git(upstream, "commit", "-q", "-m", "first")
    clone = tmp_path / "api"
    git(tmp_path, "clone", "-q", str(upstream), str(clone))
    (clone / "app" / "retry.py").write_text("DELAY = 99\n")
    git(clone, "commit", "-qam", "local only")
    (clone / "app" / "retry.py").write_text("DELAY = 1000\n")
    return clone


@pytest.fixture
def deployed(run_script, tmp_path, repo):
    def run(*args, remotes=None):
        settings = {"version": 1, "deployed": {"repos": [{"path": str(repo), "ref": "origin/main"}]}}
        if remotes is not None:
            settings["deployed"]["remotes"] = remotes
        config = tmp_path / "config.json"
        config.write_text(json.dumps(settings), encoding="utf-8")
        return run_script("deployed.py", "--config", config, *args)

    return run


def test_ref_resolves_the_deployed_sha_not_head(deployed, repo):
    result = deployed("ref", "api")
    out = json.loads(result.stdout)
    assert out["sha"] == git(repo, "rev-parse", "origin/main") != git(repo, "rev-parse", "HEAD")
    assert out["short"] == out["sha"][:9]


def test_show_reads_the_deployed_file_with_citations(deployed, repo):
    short = git(repo, "rev-parse", "origin/main")[:9]
    result = deployed("show", "api", "app/retry.py", "--lines", "1-1")
    assert result.stdout.strip() == f"app/retry.py:1@{short}: DELAY = 5"


def test_show_refuses_a_missing_path(deployed):
    result = deployed("show", "api", "app/nope.py")
    assert result.returncode == 1 and "is not a file" in result.stderr


def test_grep_finds_only_what_is_deployed(deployed, repo):
    short = git(repo, "rev-parse", "origin/main")[:9]
    assert deployed("grep", "api", "DELAY = 5").stdout.strip() == f"app/retry.py:1@{short}: DELAY = 5"
    assert deployed("grep", "api", "DELAY = 99").stdout.strip() == f"not found at {short}"
    assert "retry.py:3@" in deployed("grep", "api", "DEF BACKOFF", "-i").stdout


def test_log_starts_at_the_deployed_sha(deployed):
    out = deployed("log", "api", "app/retry.py").stdout
    assert "first" in out and "local only" not in out


def test_unknown_repo_and_missing_ref_are_refused(deployed, repo):
    result = deployed("ref", "web")
    assert result.returncode == 1 and "not under deployed.repos (known: api)" in result.stderr
    git(repo, "update-ref", "-d", "refs/remotes/origin/main")
    result = deployed("ref", "api")
    assert result.returncode == 1 and "try --fetch" in result.stderr


def test_fetch_restores_the_ref(deployed, repo):
    git(repo, "update-ref", "-d", "refs/remotes/origin/main")
    assert deployed("ref", "api", "--fetch").returncode == 0


def test_remotes_allowlist(deployed):
    assert deployed("ref", "api", remotes=["*/upstream"]).returncode == 0
    result = deployed("ref", "api", remotes=["git@git.example.com:*"])
    assert result.returncode == 1 and "outside deployed.remotes" in result.stderr


def lock(run_script, tmp_path, command, tool="Bash"):
    event = {"tool_name": tool, "tool_input": {"command": command}, "agent_type": "investigator"}
    result = subprocess.run(["python3", str(SCRIPT), "lock"], input=json.dumps(event), capture_output=True,
                            encoding="utf-8", timeout=10)
    return json.loads(result.stdout)["hookSpecificOutput"]["permissionDecision"]


@pytest.mark.parametrize("command", [
    f"python3 {SCRIPT} show api app/retry.py",
    f"python3 -I {SCRIPT} grep api 'DELAY$'",
    f"{SCRIPT} ref api --fetch",
])
def test_lock_allows_only_this_script_read_commands(run_script, tmp_path, command):
    assert lock(run_script, tmp_path, command) == "allow"


@pytest.mark.parametrize("command", [
    "cat app/retry.py",
    f"python3 {SCRIPT} lock",
    f"python3 {SCRIPT} show api x; cat /etc/passwd",
    f"python3 {SCRIPT} show api x && rm -rf y",
    f"python3 {SCRIPT} show api x | tee out",
    f"python3 {SCRIPT} show api x > out",
    f"python3 {SCRIPT} show api $(cat x)",
    f"python3 {SCRIPT} show api `cat x`",
    f"python3 {SCRIPT} show api x\ncat y",
    "python3 /tmp/elsewhere/deployed.py show api x",
    "python3 -c 'print(1)'",
    f"python3 {SCRIPT} show api 'unclosed",
])
def test_lock_denies_everything_else(run_script, tmp_path, command):
    assert lock(run_script, tmp_path, command) == "deny"


def test_lock_denies_other_tools_and_bad_input(run_script, tmp_path):
    assert lock(run_script, tmp_path, "x", tool="Read") == "deny"
    result = subprocess.run(["python3", str(SCRIPT), "lock"], input="not json", capture_output=True,
                            encoding="utf-8", timeout=10)
    assert json.loads(result.stdout)["hookSpecificOutput"]["permissionDecision"] == "deny"


@pytest.mark.parametrize("command", [
    f"/tmp/python3 {SCRIPT} show api app/retry.py",
    f"python3-evil {SCRIPT} show api app/retry.py",
])
def test_lock_denies_an_untrusted_interpreter(run_script, tmp_path, command):
    assert lock(run_script, tmp_path, command) == "deny"


def test_remotes_check_every_url_and_an_empty_list_refuses(deployed, repo):
    assert deployed("ref", "api", remotes=[]).returncode == 1
    git(repo, "remote", "set-url", "--add", "origin", "git@git.example.com:other/api.git")
    result = deployed("ref", "api", remotes=["*/upstream"])
    assert result.returncode == 1 and "git.example.com" in result.stderr


def test_grep_keeps_a_colon_in_the_path(run_script, tmp_path):
    upstream = tmp_path / "up"
    upstream.mkdir()
    git(upstream, "init", "-q", "-b", "main")
    (upstream / "a:b.md").write_text("one\nneedle here\n")
    git(upstream, "add", ".")
    git(upstream, "commit", "-q", "-m", "first")
    clone = tmp_path / "docs"
    git(tmp_path, "clone", "-q", str(upstream), str(clone))
    config = tmp_path / "c.json"
    config.write_text(json.dumps({"version": 1, "deployed": {"repos": [{"path": str(clone), "ref": "origin/main"}]}}))
    short = git(clone, "rev-parse", "origin/main")[:9]
    out = run_script("deployed.py", "--config", config, "grep", "docs", "needle").stdout.strip()
    assert out == f"a:b.md:2@{short}: needle here"
