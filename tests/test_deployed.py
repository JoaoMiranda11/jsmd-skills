import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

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


def test_bytes_that_are_not_utf8_are_replaced_in_what_is_printed(deployed, repo, tmp_path):
    """git_bytes() keeps them, for drift.py; printed as kept, they would not be UTF-8, or would stop the print."""
    upstream = tmp_path / "upstream"
    (upstream / "notes.txt").write_bytes(b"caf\xe9 open\n")
    git(upstream, "add", ".")
    git(upstream, "commit", "-q", "-m", "notes")
    git(repo, "fetch", "-q")
    for args in (("show", "api", "notes.txt"), ("grep", "api", "open")):
        result = deployed(*args)
        assert result.returncode == 0 and "caf\ufffd open" in result.stdout, result.stderr


def commit_named(tmp_path, repo, files):
    """Commit files given by the bytes of their names, with their content, and make them the deployed ref."""
    upstream = tmp_path / "upstream"
    if os.name != "posix" or os.fsdecode(b"\xe9") != "\udce9":
        pytest.skip("needs file names that can hold bytes that are not UTF-8")
    for name, text in files.items():
        try:
            (upstream / os.fsdecode(name)).write_bytes(text)
        except OSError as error:
            pytest.skip(f"the file system refused the name: {error}")
    git(upstream, "add", ".")
    git(upstream, "commit", "-q", "-m", "names")
    git(repo, "fetch", "-q")
    return git(repo, "rev-parse", "origin/main")[:9]


def test_a_file_whose_name_is_not_utf8_is_shown_and_found_by_a_name_that_show_takes(deployed, repo, tmp_path):
    """SKILLS-75: `show` was a UnicodeEncodeError, and `grep` printed the byte as U+FFFD, which names no file."""
    short = commit_named(tmp_path, repo, {b"app/n\xe9.py": b"LIMIT = 7\r\n"})
    name, line = r"app/n\udce9.py", rf"app/n\udce9.py:1@{short}: LIMIT = 7" + "\n"
    for args, said in ((("show", "api", os.fsdecode(b"app/n\xe9.py")), line), (("grep", "api", "LIMIT"), line),
                       (("grep", "api", "-l", "LIMIT"), f"{name}@{short}\n"), (("show", "api", name), line),
                       (("grep", "api", "LIMIT", name), line)):
        result = deployed(*args)
        assert (result.returncode, result.stdout, result.stderr) == (0, said, "")
    assert " t: names" in deployed("log", "api", name).stdout
    missing = deployed("show", "api", r"app/z\udce9.py")
    assert (missing.returncode, missing.stdout) == (1, "")
    assert missing.stderr == rf"refused: app/z\udce9.py is not a file at {short}" + "\n"


def test_a_name_that_holds_the_escape_as_written_is_told_from_the_one_it_stands_for(deployed, repo, tmp_path):
    """Every name grep prints opens the file it came from, whatever backslashes the name holds."""
    files = {b"n" + b"\\" * count + end + b".py": f"text {count} {end!r}\n".encode()
             for count in range(4) for end in (b"\xe9", b"udce9")}
    commit_named(tmp_path, repo, files)
    lines = deployed("grep", "api", "text").stdout.splitlines()
    assert len({line.split(":")[0] for line in lines}) == len(files)
    for line in lines:
        assert deployed("show", "api", line.split(":")[0]).stdout == line + "\n"
        assert deployed("grep", "api", "text", line.split(":")[0]).stdout == line + "\n"


def test_a_name_that_holds_the_escape_as_written_is_taken_as_written_when_it_is_the_only_one(deployed, repo, tmp_path):
    commit_named(tmp_path, repo, {rb"n\udce9.py": b"written\n"})
    assert deployed("show", "api", r"n\udce9.py").stdout.endswith(": written\n")


def test_log_of_a_printed_name_leaves_out_the_name_git_would_read_it_as(deployed, repo, tmp_path):
    commit_named(tmp_path, repo, {b"nudce9.py": b"text\n"})
    git(tmp_path / "upstream", "commit", "-q", "--amend", "-m", "other")
    commit_named(tmp_path, repo, {rb"n\udce9.py": b"text\n"})
    log = deployed("log", "api", r"n\\udce9.py").stdout
    assert ": names" in log and ": other" not in log


@pytest.mark.parametrize("spec, found", [
    (r":(literal)n\udce9.py", [r"n\udce9.py"]), (r":(icase)N\udce9.PY", [r"n\udce9.py"]),
    (r"n\udce9.*", [r"n\udce9.py"]), (r"n\\udce9.*", [r"n\\udce9.py"]), (r":(literal)n\\udce9.py", [r"n\\udce9.py"]),
    (r":!n\udce9.py", [r"n\\udce9.py", "nudce9.py"]),
])
def test_a_pattern_keeps_its_meaning_around_an_escaped_name(deployed, repo, tmp_path, spec, found):
    commit_named(tmp_path, repo, {b"n\xe9.py": b"text\n", rb"n\udce9.py": b"text\n", b"nudce9.py": b"text\n"})
    lines = deployed("grep", "api", "-l", "text", spec).stdout.splitlines()
    assert sorted(line.split("@")[0] for line in lines) == sorted(found)


def test_a_printed_name_is_found_with_literal_pathspecs_set(deployed, repo, tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_LITERAL_PATHSPECS", "1")
    commit_named(tmp_path, repo, {b"n\xe9.py": b"text\n"})
    assert deployed("grep", "api", "-l", "text", r"n\udce9.py").stdout.startswith(r"n\udce9.py@")


def test_a_ref_the_locale_cannot_encode_is_not_called_a_surrogate(script_command, repo, tmp_path):
    file = tmp_path / "c.json"
    file.write_text(json.dumps({"version": 1, "deployed": {"repos": [{"path": str(repo), "ref": "café"}]}}))
    result = subprocess.run(script_command("deployed.py", "--config", file, "ref", repo.name), capture_output=True,
                            text=True, timeout=20, env={**os.environ, "LC_ALL": "C", "PYTHONUTF8": "0",
                                                        "PYTHONCOERCECLOCALE": "0"})
    assert result.returncode == 1 and "Traceback" not in result.stderr and "surrogate" not in result.stderr


def test_show_reads_the_deployed_file_with_citations(deployed, repo):
    short = git(repo, "rev-parse", "origin/main")[:9]
    result = deployed("show", "api", "app/retry.py", "--lines", "1-1")
    assert result.stdout.strip() == f"app/retry.py:1@{short}: DELAY = 5"


def test_grep_takes_the_flags_git_grep_users_reach_for(deployed, repo):
    """`-e`, `-l`, and `-n` used to exit 2 with "unrecognized arguments", and the session fell back to raw git."""
    short = git(repo, "rev-parse", "origin/main")[:9]
    hit = f"app/retry.py:1@{short}: DELAY = 5"
    both = deployed("grep", "api", "-e", "DELAY = 5", "-e", "def backoff").stdout.splitlines()
    assert both == [hit, f"app/retry.py:3@{short}: def backoff(n):"]
    assert deployed("grep", "api", "-e", "DELAY = 5", "app/").stdout.strip() == hit, "with -e, the rest are paths"
    assert deployed("grep", "api", "-e", "DELAY = 5", "docs/").stdout.strip() == f"not found at {short}"
    assert deployed("grep", "api", "-n", "DELAY = 5").stdout.strip() == hit
    assert deployed("grep", "api", "-l", "DELAY").stdout.strip() == f"app/retry.py@{short}"
    assert deployed("grep", "api", "-l", "DELAY = 99").stdout.strip() == f"not found at {short}"
    assert deployed("grep", "api", "--", "-e").stdout.strip() == f"not found at {short}", "after --, a pattern"


def test_grep_refuses_a_pattern_written_before_the_first_e(deployed, repo):
    """Taken as a path, that pattern answered "not found" for text the commit has."""
    short = git(repo, "rev-parse", "origin/main")[:9]
    mixed = deployed("grep", "api", "backoff", "-e", "nomatch")
    assert mixed.returncode == 1 and "'backoff' comes before the first -e" in mixed.stderr
    assert deployed("grep", "api", "--sha", short, "-i", "-e", "delay", "app/").returncode == 0, "a value is no path"
    assert deployed("grep", "api", "-eDELAY", "app/").stdout.count("@") == 2
    for cluster in ("-ie", "-le", "-Fe", "-ne"):
        assert deployed("grep", "api", cluster, "DELAY").returncode == 0, f"{cluster}: its value is no stray word"
    assert deployed("grep", "api", "-ie", "delay").stdout.count("@") == 2


def test_grep_refuses_a_spaced_pattern_before_the_first_e_and_context_flags(deployed, repo):
    """`- name` is a word, not a flag cluster, so it is a misplaced pattern; `-n5` asks for context lines grep
    does not take, and argparse would read its `5` as the pattern."""
    short = git(repo, "rev-parse", "origin/main")[:9]
    spaced = deployed("grep", "api", "- name", "-e", "DELAY")
    assert spaced.returncode == 1 and "'- name' comes before the first -e" in spaced.stderr
    long = deployed("grep", "api", "--header=x y", "-e", "DELAY")
    assert long.returncode == 1 and "'--header=x y' comes before the first -e" in long.stderr, "a word, not --sha="
    for flag in ("-n5", "-l5", "-i5", "-in5"):
        result = deployed("grep", "api", flag, "DELAY")
        assert result.returncode == 2 and f"unrecognized arguments: {flag}" in result.stderr, flag
    assert deployed("grep", "api", "-ie5").stdout.strip() == f"app/retry.py:1@{short}: DELAY = 5", "after e, 5 is the pattern"
    assert deployed("grep", "api", "-e", "- x", "app/").stdout.strip() == f"not found at {short}"


def test_grep_takes_a_pattern_argparse_reads_as_a_word(deployed, repo):
    """A leftover that starts with a dash is an unknown option only when argparse would call it one."""
    short = git(repo, "rev-parse", "origin/main")[:9]
    for pattern in ("- item", "-1", "-0.5", "-"):
        result = deployed("grep", "api", pattern)
        assert (result.returncode, result.stdout.strip()) == (0, f"not found at {short}"), pattern
    assert deployed("grep", "api", "-F", "= 5 ").returncode == 0
    assert deployed("grep", "api", "-x").returncode == 2


def test_grep_keeps_the_forms_it_had_and_the_paths_stay_paths(deployed, run_script, repo, tmp_path):
    short = git(repo, "rev-parse", "origin/main")[:9]
    hit = f"app/retry.py:4@{short}:     return DELAY * n"
    assert hit in deployed("grep", "-i", "--", "api", "delay").stdout, "`--` before the repo, as before"
    assert deployed("grep", "api", "-l", "DELAY", "--", "-x").stdout.strip() == f"not found at {short}", (
        "a path that looks like an option reaches git after its own `--`")
    assert deployed("grep", "api", "-l", "DELAY", "app/").stdout.strip() == f"app/retry.py@{short}"
    config = tmp_path / "config.json"
    for spelling in (f"--config={config}", "--conf"):
        flags = [spelling] if "=" in spelling else [spelling, config]
        result = run_script("deployed.py", *flags, "grep", "api", "-e", "DELAY = 5", "app/")
        assert result.stdout.strip() == f"app/retry.py:1@{short}: DELAY = 5", spelling
    assert deployed("grep").returncode == 2 and "grep needs a repo" in deployed("grep").stderr


def test_grep_still_refuses_what_it_does_not_know(deployed):
    unknown = deployed("grep", "api", "DELAY", "--untracked")
    assert unknown.returncode == 2 and "unrecognized arguments: --untracked" in unknown.stderr
    empty = deployed("grep", "api")
    assert empty.returncode == 1 and "grep needs a pattern" in empty.stderr
    stray = deployed("ref", "api", "extra")
    assert stray.returncode == 2 and "unrecognized arguments: extra" in stray.stderr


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


def test_reads_stay_at_the_recorded_sha_after_the_ref_moves(deployed, repo):
    sha = json.loads(deployed("ref", "api").stdout)["sha"]
    git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    citation = f"app/retry.py:1@{sha[:9]}: DELAY = 5"
    assert deployed("show", "api", "app/retry.py", "--lines", "1-1", "--sha", sha).stdout.strip() == citation
    assert deployed("grep", "api", "DELAY = 5", "--sha", sha[:7]).stdout.strip() == citation
    log = deployed("log", "api", f"--sha={sha}").stdout
    assert f"log at {sha[:9]}" in log and "first" in log and "local only" not in log


@pytest.mark.parametrize("revision", ["local commit", "main", "deadbeef"])
def test_sha_refuses_unreachable_or_invalid_commits(deployed, repo, revision):
    sha = git(repo, "rev-parse", "HEAD") if revision == "local commit" else revision
    result = deployed("show", "api", "app/retry.py", "--sha", sha)
    assert result.returncode == 1 and result.stderr.startswith("refused:") and not result.stdout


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
    f"python3 {SCRIPT} show api app/retry.py --sha 123abcd",
    f"python3 -I {SCRIPT} grep api 'DELAY$' --sha=123abcd",
    f"{SCRIPT} ref api",
    f"python3 {SCRIPT} grep api --sha 123abcd -F -- --fetch",
    f"python3 {SCRIPT} grep api 'a{{1,2}}$X*' --sha=123abcd",
    f"python3 {SCRIPT} grep api '${{API_URL}}' -F --sha 123abcd",
    f"python3 {SCRIPT} grep api '$(make)' -F --sha 123abcd",
    f"python3 {SCRIPT} grep api '|' -F --sha 123abcd",
    f"python3 {SCRIPT} grep api '()' -F --sha 123abcd",
    f"python3 {SCRIPT} grep api 'a && b' -F --sha 123abcd",
])
def test_lock_allows_only_this_script_read_commands(run_script, tmp_path, command):
    assert lock(run_script, tmp_path, command) == "allow"


@pytest.mark.parametrize("args", ["ref api --fetch", "ref api --fet", "show api app/retry.py", "grep api DELAY",
                                  "log api", "log api --sha=", "show api -- --sha=123abcd", "ref api extra", "ref"])
def test_lock_requires_the_sha_from_ref(args):
    event = {"tool_name": "Bash", "tool_input": {"command": f"python3 {SCRIPT} {args}"}}
    result = subprocess.run(["python3", str(SCRIPT), "lock"], input=json.dumps(event), capture_output=True,
                            encoding="utf-8", timeout=10)
    hook = json.loads(result.stdout)["hookSpecificOutput"]
    assert hook["permissionDecision"] == "deny"
    assert "ref" in hook["permissionDecisionReason"] and "--sha" in hook["permissionDecisionReason"]


@pytest.mark.parametrize("command", [
    "cat app/retry.py",
    f"python3 {SCRIPT} lock",
    f"python3 {SCRIPT} show api x --sha 123abcd; cat /etc/passwd",
    f"python3 {SCRIPT} show api x --sha 123abcd && rm -rf y",
    f"python3 {SCRIPT} show api x --sha 123abcd | tee out",
    f"python3 {SCRIPT} show api x --sha 123abcd > out",
    f"python3 {SCRIPT} show api $(cat x) --sha 123abcd",
    f"python3 {SCRIPT} show api `cat x` --sha 123abcd",
    f"python3 {SCRIPT} show api x --sha 123abcd\ncat y",
    "python3 /tmp/elsewhere/deployed.py show api x --sha 123abcd",
    "python3 -c 'print(1)'",
    f"python3 {SCRIPT} show api 'unclosed",
])
def test_lock_denies_everything_else(run_script, tmp_path, command):
    assert lock(run_script, tmp_path, command) == "deny"


@pytest.mark.parametrize("args", [
    "ref api --{fetch,}", "ref api $X--fetch", "ref api --fetch$X", "ref api $'--fetch'", 'ref "api$X"',
    "grep api DELAY -{-,} --sha=123abcd .", "grep api DELAY --$X --sha 123abcd .", "show api app/*.py --sha 123abcd",
    "show api app/retry.py --sha 123abcd # note", "grep api DE\\LAY --sha 123abcd", "show api app/[r]etry.py --sha=123abcd",
    'grep api "${API_URL}" -F --sha 123abcd',
])
def test_lock_denies_what_the_shell_would_expand(args):
    event = {"tool_name": "Bash", "tool_input": {"command": f"python3 {SCRIPT} {args}"}}
    result = subprocess.run(["python3", str(SCRIPT), "lock"], input=json.dumps(event), capture_output=True,
                            encoding="utf-8", timeout=10)
    hook = json.loads(result.stdout)["hookSpecificOutput"]
    assert hook["permissionDecision"] == "deny" and "single quotes" in hook["permissionDecisionReason"]


def test_lock_denies_a_carriage_return_the_shell_would_not_split_on():
    event = {"tool_name": "Bash", "tool_input": {"command": f"python3 {SCRIPT} show api app/retry.py\r--sha\r123abcd"}}
    result = subprocess.run(["python3", str(SCRIPT), "lock"], input=json.dumps(event), capture_output=True,
                            encoding="utf-8", timeout=10)
    assert json.loads(result.stdout)["hookSpecificOutput"]["permissionDecision"] == "deny"


@pytest.mark.parametrize("args", ["show api ~root --sha 123abcd", "grep api x=~root --sha 123abcd", "ref ~"])
def test_lock_denies_a_tilde_in_an_argument(args):
    event = {"tool_name": "Bash", "tool_input": {"command": f"python3 {SCRIPT} {args}"}}
    result = subprocess.run(["python3", str(SCRIPT), "lock"], input=json.dumps(event), capture_output=True,
                            encoding="utf-8", timeout=10)
    hook = json.loads(result.stdout)["hookSpecificOutput"]
    assert hook["permissionDecision"] == "deny" and "~" in hook["permissionDecisionReason"]


def test_lock_allows_the_script_path_with_a_tilde():
    home = Path.home()
    if not SCRIPT.is_relative_to(home):
        pytest.skip("the checkout is not under the home folder")
    command = f"python3 ~/{SCRIPT.relative_to(home)} ref api"
    event = {"tool_name": "Bash", "tool_input": {"command": command}}
    result = subprocess.run(["python3", str(SCRIPT), "lock"], input=json.dumps(event), capture_output=True,
                            encoding="utf-8", timeout=10)
    assert json.loads(result.stdout)["hookSpecificOutput"]["permissionDecision"] == "allow"


def test_the_investigator_template_forms_parse(deployed):
    sha = json.loads(deployed("ref", "api").stdout)["sha"][:9]
    assert deployed("grep", "api", "--sha", sha, "--", "DELAY", "app/").returncode == 0
    dash = deployed("grep", "api", "--sha", sha, "-F", "--", "-> ", "app/")
    assert dash.returncode == 0 and dash.stdout.startswith("not found")


def test_a_pattern_starting_with_a_dash_needs_the_double_dash(deployed):
    sha = json.loads(deployed("ref", "api").stdout)["sha"][:9]
    assert deployed("grep", "api", "--sha", sha, "-F", "--nope").returncode != 0
    assert deployed("grep", "api", "--sha", sha, "-F", "--", "--nope").stdout.startswith("not found")
    assert deployed("log", "api", "app/retry.py", "--sha", sha).returncode == 0
    assert deployed("show", "api", "app/retry.py", "--sha", sha, "--lines", "1-1").returncode == 0


def test_lock_denies_other_tools_and_bad_input(run_script, tmp_path):
    assert lock(run_script, tmp_path, "x", tool="Read") == "deny"
    result = subprocess.run(["python3", str(SCRIPT), "lock"], input="not json", capture_output=True,
                            encoding="utf-8", timeout=10)
    assert json.loads(result.stdout)["hookSpecificOutput"]["permissionDecision"] == "deny"


@pytest.mark.parametrize("command", [
    f"/tmp/python3 {SCRIPT} show api app/retry.py --sha 123abcd",
    f"python3-evil {SCRIPT} show api app/retry.py --sha 123abcd",
])
def test_lock_denies_an_untrusted_interpreter(run_script, tmp_path, command):
    assert lock(run_script, tmp_path, command) == "deny"


def test_remotes_check_every_url_and_an_empty_list_refuses(deployed, repo):
    assert deployed("ref", "api", remotes=[]).returncode == 1
    git(repo, "remote", "set-url", "--add", "origin", "git@git.example.com:other/api.git")
    result = deployed("ref", "api", remotes=["*/upstream"])
    assert result.returncode == 1 and "git.example.com" in result.stderr


def test_remotes_check_all_push_urls_on_every_remote(deployed, repo):
    git(repo, "remote", "add", "mirror", "git@git.example.com:mirror")
    git(repo, "remote", "set-url", "--add", "--push", "mirror", "git@git.example.com:mirror")
    git(repo, "remote", "set-url", "--add", "--push", "mirror", "git@other.example:mirror")
    result = deployed("ref", "api", remotes=["*/upstream", "git@git.example.com:*"])
    assert result.returncode == 1 and "git@other.example:mirror" in result.stderr


def test_remote_url_with_spaces_is_matched_as_one_path(deployed, repo):
    git(repo, "remote", "set-url", "origin", "/shared/deployed projects/api")
    result = deployed("ref", "api", remotes=["/shared/deployed projects/*"])
    assert result.returncode == 0, result.stderr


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


@pytest.mark.parametrize("args", ["show api x --help --sha 123abcd", "grep api x -h --sha 123abcd",
                                  "log api --sha 123abcd --he", "grep api x -Fh --sha 123abcd"])
def test_lock_denies_help(run_script, tmp_path, args):
    assert lock(run_script, tmp_path, f"python3 {SCRIPT} {args}") == "deny"
    assert lock(run_script, tmp_path, f"python3 {SCRIPT} grep api --sha 123abcd -F -- -h") == "allow"


@pytest.mark.parametrize("args", ["grep api -ehash --sha 123abcd", "grep api -iehash --sha 123abcd",
                                  "grep api -e hash -l -n --sha 123abcd"])
def test_lock_reads_a_pattern_joined_to_e_as_the_pattern(run_script, tmp_path, args):
    assert lock(run_script, tmp_path, f"python3 {SCRIPT} {args}") == "allow"
    assert lock(run_script, tmp_path, f"python3 {SCRIPT} grep api -he x --sha 123abcd") == "deny"


@pytest.mark.parametrize("args", ["grep api --sha 123abcd -e '- hash'", "grep api --sha 123abcd -e '- the'",
                                  "log api -n5 --sha 123abcd"])
def test_lock_allows_a_spaced_pattern_with_an_h(run_script, tmp_path, args):
    """A dash-led pattern with a space is a word to argparse, so its `h` is no help flag."""
    assert lock(run_script, tmp_path, f"python3 {SCRIPT} {args}") == "allow"


def test_lock_reads_through_an_equals_sign_in_a_short_cluster(run_script, tmp_path):
    """Before Python 3.11.9 and 3.12.3, argparse read `-i=h` as `-i` then `-h`."""
    assert lock(run_script, tmp_path, f"python3 {SCRIPT} grep api pat --sha 123abcd -i=h") == "deny"
    assert lock(run_script, tmp_path, f"python3 {SCRIPT} grep api --sha 123abcd -e=hash") == "allow"
    assert lock(run_script, tmp_path, f"python3 {SCRIPT} grep api --sha 123abcd -F -e '-=h example'") == "allow"
    assert lock(run_script, tmp_path, f"python3 {SCRIPT} grep api pat --sha 123abcd '-i=h x'") == "deny"


def test_grep_takes_a_config_value_with_a_space_before_the_first_e(run_script, repo, tmp_path):
    folder = tmp_path / "a b"
    folder.mkdir()
    config = folder / "config.json"
    config.write_text(json.dumps({"version": 1, "deployed": {"repos": [{"path": str(repo), "ref": "origin/main"}]}}))
    result = run_script("deployed.py", f"--config={config}", "grep", repo.name, "-e", "DELAY = 5")
    assert result.returncode == 0 and "comes before the first -e" not in result.stderr, result.stderr


def test_show_numbers_lines_by_line_feeds_as_grep_does(deployed, repo, tmp_path):
    """#147: `show` counted a form feed, or a lone CR, as a line break, so its numbers differed from grep's and git's."""
    upstream = tmp_path / "upstream"
    (upstream / "page.txt").write_bytes(b"a\fb\nc target_ff\n")
    (upstream / "mac.txt").write_bytes(b"first\rsecond\nthird target_cr\n")
    git(upstream, "add", ".")
    git(upstream, "commit", "-q", "-m", "breaks")
    git(repo, "fetch", "-q")
    for name, word in (("page.txt", "target_ff"), ("mac.txt", "target_cr")):
        found = deployed("grep", "api", word).stdout.strip()
        assert found.startswith(f"{name}:2@")
        assert found in deployed("show", "api", name).stdout.splitlines()


def test_every_printed_line_of_show_and_grep_starts_with_its_place(deployed, repo, tmp_path):
    """#146: a lone CR was printed as a line break, and grep stopped with a traceback on such a match."""
    upstream = tmp_path / "upstream"
    (upstream / "mac.txt").write_bytes(b"first\rold mac line target_cr here\rlast\n")
    (upstream / "dos.txt").write_bytes(b"one target_cr\r\ntwo\r\n")
    (upstream / "n.txt").write_bytes(b"target_cr\n")
    git(upstream, "add", ".")
    git(upstream, "commit", "-q", "-m", "breaks")
    git(repo, "fetch", "-q")
    short = git(repo, "rev-parse", "origin/main")[:9]
    found = deployed("grep", "api", "target_cr")
    assert found.returncode == 0, found.stderr
    assert found.stdout.splitlines() == [f"dos.txt:1@{short}: one target_cr",
                                         f"mac.txt:1@{short}: first\\rold mac line target_cr here\\rlast",
                                         f"n.txt:1@{short}: target_cr"]
    for name in ("mac.txt", "dos.txt"):
        assert all(line.startswith(f"{name}:") for line in deployed("show", "api", name).stdout.splitlines())


def test_grep_finds_a_match_in_a_file_whose_name_holds_a_line_break(deployed, repo, tmp_path):
    """Left out of #159: the line break of the name split grep's record, and grep stopped with a traceback."""
    upstream = tmp_path / "upstream"
    try:
        (upstream / "a\nb.txt").write_text("target_nl\n")
    except OSError as error:
        pytest.skip(f"the file system refused the name: {error}")
    (upstream / "c.txt").write_text("target_nl too\n")
    git(upstream, "add", ".")
    git(upstream, "commit", "-q", "-m", "names")
    git(repo, "fetch", "-q")
    short = git(repo, "rev-parse", "origin/main")[:9]
    found = deployed("grep", "api", "target_nl")
    assert (found.returncode, found.stderr) == (0, "")
    assert found.stdout == f"a\nb.txt:1@{short}: target_nl\nc.txt:1@{short}: target_nl too\n"


@pytest.mark.parametrize("encoding", ["ascii", "cp1252"])
def test_reads_are_utf8_whatever_the_encoding_of_the_output(deployed, repo, tmp_path, encoding):
    """Left out of #159, and #139: `show`, `grep` and `log` stopped with UnicodeEncodeError on an ASCII output, and a
    legacy code page printed other bytes."""
    upstream = tmp_path / "upstream"
    (upstream / "ola.txt").write_text("olá → mundo\n", encoding="utf-8")
    git(upstream, "add", ".")
    git(upstream, "commit", "-q", "-m", "Olá → mundo")
    git(repo, "fetch", "-q")
    config = tmp_path / "config.json"
    deployed("ref", "api")  # writes the settings
    for args, said in ((("show", "api", "ola.txt"), "olá → mundo"), (("grep", "api", "mundo"), "olá → mundo"),
                       (("log", "api", "-n", "1"), "Olá → mundo")):
        result = subprocess.run([sys.executable, str(SCRIPT), "--config", str(config), *args], capture_output=True,
                                timeout=10, env={**os.environ, "PYTHONIOENCODING": encoding})
        assert result.returncode == 0, result.stderr
        assert said in result.stdout.decode("utf-8")


def test_grep_names_the_utf16_files_it_cannot_match_as_text(deployed, repo, tmp_path):
    """#147: text in a UTF-16 file came back as "not found", without a word about the file git grep skipped."""
    upstream = tmp_path / "upstream"
    (upstream / "notes16.txt").write_bytes("hello target_u16\n".encode("utf-16"))
    (upstream / "image.bin").write_bytes(b"\x00\x01\xff\xfe target_u16")
    git(upstream, "add", ".")
    git(upstream, "commit", "-q", "-m", "utf-16")
    git(repo, "fetch", "-q")
    short = git(repo, "rev-parse", "origin/main")[:9]
    said = f"not found at {short}; in UTF-16, which git grep matches as bytes, not as text: notes16.txt\n"
    for args in (("grep", "api", "target_u16"), ("grep", "api", "-l", "target_u16")):
        result = deployed(*args)
        assert (result.returncode, result.stdout, result.stderr) == (0, said, "")
    assert deployed("grep", "api", "target_u16", "app").stdout == f"not found at {short}\n"


def test_lock_reads_its_event_as_utf8_whatever_the_code_page(tmp_path):
    """#139: under a legacy code page the event was misread, so a read of this script at an accented path was denied."""
    folder = tmp_path / "ação"
    folder.mkdir()
    copy = folder / "deployed.py"
    copy.write_bytes(SCRIPT.read_bytes())
    event = {"tool_name": "Bash", "tool_input": {"command": f"python3 {copy} show api x --sha abc1234"}}
    result = subprocess.run([sys.executable, str(copy), "lock"], input=json.dumps(event, ensure_ascii=False).encode(),
                            capture_output=True, timeout=10, env={**os.environ, "PYTHONIOENCODING": "cp1252"})
    assert json.loads(result.stdout)["hookSpecificOutput"]["permissionDecision"] == "allow", result.stdout


def test_a_cr_that_ends_a_file_with_no_line_feed_is_printed(deployed, repo, tmp_path):
    """Review of #146: the CR of a last line with no line feed was dropped as if it were half of a CRLF."""
    upstream = tmp_path / "upstream"
    (upstream / "tail.txt").write_bytes(b"one\r\nb target_cr\r")
    git(upstream, "add", ".")
    git(upstream, "commit", "-q", "-m", "tail")
    git(repo, "fetch", "-q")
    short = git(repo, "rev-parse", "origin/main")[:9]
    said = f"tail.txt:2@{short}: b target_cr\\r"
    assert deployed("grep", "api", "target_cr").stdout == said + "\n"
    assert deployed("show", "api", "tail.txt").stdout == f"tail.txt:1@{short}: one\n{said}\n"


def load_deployed():
    spec = importlib.util.spec_from_file_location("deployed_under_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_utf16_search_needs_no_file_name_decoding(repo, tmp_path, monkeypatch):
    """Review of #147: os.fsdecode of the marks fails where it uses surrogatepass, as on Windows."""
    upstream = tmp_path / "upstream"
    (upstream / "notes16.txt").write_bytes("hello target_u16\n".encode("utf-16"))
    git(upstream, "add", ".")
    git(upstream, "commit", "-q", "-m", "utf-16")
    git(repo, "fetch", "-q")
    module = load_deployed()
    target = {"name": "api", "path": repo, "ref": "origin/main"}
    head = module.resolve(target, {})
    strict = os.fsdecode
    monkeypatch.setattr(os, "fsdecode", lambda name: name.decode("utf-8", "surrogatepass")
                        if isinstance(name, bytes) else strict(name))
    assert module.not_found(target, head, []).endswith("not as text: notes16.txt")


def test_grep_reads_plain_output_when_git_is_set_to_colour_it(deployed, repo, tmp_path):
    """Review of #147: with color.grep set to always, the names held colour codes and the UTF-16 files were missed."""
    upstream = tmp_path / "upstream"
    (upstream / "notes16.txt").write_bytes("hello target_u16\n".encode("utf-16"))
    git(upstream, "add", ".")
    git(upstream, "commit", "-q", "-m", "utf-16")
    git(repo, "fetch", "-q")
    git(repo, "config", "color.grep", "always")
    short = git(repo, "rev-parse", "origin/main")[:9]
    assert deployed("grep", "api", "DELAY").stdout == f"app/retry.py:1@{short}: DELAY = 5\napp/retry.py:4@{short}:     return DELAY * n\n"
    assert deployed("grep", "api", "-l", "DELAY").stdout == f"app/retry.py@{short}\n"
    assert deployed("grep", "api", "target_u16").stdout.endswith("not as text: notes16.txt\n")


def test_a_utf16_file_git_reads_as_text_is_not_called_skipped(deployed, repo, tmp_path):
    """Second review of #147: UTF-16 text with no NUL byte, as CJK text is, is searched by git, though as bytes; the
    answer said git had not searched it."""
    upstream = tmp_path / "upstream"
    (upstream / "cjk16.txt").write_bytes("\ufeff漢字の文章".encode("utf-16-le"))
    git(upstream, "add", ".")
    git(upstream, "commit", "-q", "-m", "cjk")
    git(repo, "fetch", "-q")
    short = git(repo, "rev-parse", "origin/main")[:9]
    assert deployed("grep", "api", "文章").stdout == (
        f"not found at {short}; in UTF-16, which git grep matches as bytes, not as text: cjk16.txt\n")


def test_a_repo_named_by_a_subfolder_reads_the_files_grep_named(run_script, repo, tmp_path):
    """Third review of #146 and #147: grep names files from the subfolder, but they were read from the root, so a root
    file of the same name was read instead."""
    upstream = tmp_path / "upstream"
    (upstream / "sub").mkdir()
    (upstream / "sub" / "README.md").write_bytes(b"HIT\r\n")
    (upstream / "README.md").write_bytes(b"HIT\r")
    (upstream / "sub" / "notes16.txt").write_bytes("hello target_u16\n".encode("utf-16"))
    git(upstream, "add", ".")
    git(upstream, "commit", "-q", "-m", "sub")
    git(repo, "fetch", "-q")
    (repo / "sub").mkdir()  # the folder must exist on disk; what is read comes from the sha
    short = git(repo, "rev-parse", "origin/main")[:9]
    config = tmp_path / "config.json"
    config.write_text(json.dumps({"version": 1, "deployed": {"repos": [{"path": str(repo / "sub"), "name": "api",
                                                                        "ref": "origin/main"}]}}), encoding="utf-8")
    assert run_script("deployed.py", "--config", config, "grep", "api", "HIT").stdout == f"README.md:1@{short}: HIT\n"
    assert run_script("deployed.py", "--config", config, "grep", "api", "target_u16").stdout.endswith(
        "not as text: notes16.txt\n")
