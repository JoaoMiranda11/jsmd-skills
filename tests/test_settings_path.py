"""Where each script finds the settings file: --config (--file in config.py), JSMD_CONFIG, XDG_CONFIG_HOME."""
import importlib.util
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys

import pytest

SKILL = Path(__file__).resolve().parents[1] / "skills" / "jsmd"
NOBODY = "~nosuchuser_zz/x"
VARIABLES = ("JSMD_CONFIG", "XDG_CONFIG_HOME")
HERE = "only-here"  # in the settings file of `home`, and in no default
# script: (its option for the file, a command that reads the settings, what that command says only with `home`'s file)
SCRIPTS = {
    "scripts/config.py": ("--file", ["get", "routine.dir"], HERE),
    "scripts/comms.py": ("--config", ["circle", "#place"], '"circle": "org"'),
    "scripts/deployed.py": ("--config", ["ref", "no-such-repo"], f"known: {HERE}"),
    "scripts/drift.py": ("--config", [], f"{HERE}"),
    "scripts/estimate.py": ("--config", ["2026-01-05"], f"{HERE}.csv"),
    "scripts/lead.py": ("--config", ["--day", "2026-01-05", "day"], HERE),
    "scripts/metrics.py": ("--config", ["day", "2026-01-05"], HERE),
    "scripts/todo.py": ("--config", ["workdays", "2026-01-04", "2026-01-11"], '{"workdays": 1}'),
    "scripts/aimem.py": ("--config", ["ping"], f"/{HERE}"),
    "mods/taskdocs/scripts/taskdocs.py": (None, ["log", "ABC-1", "started"], HERE),
    "mods/roles/scripts/threads.py": (None, ["put", "#place", "--read", "full"], HERE),
    "mods/roles/scripts/roles.py": (None, ["check"], f"{HERE}.json"),
}
ELSEWHERE = {"scripts/go_on.py"}  # reads the settings only in `dispatch`: tests/test_go_on.py
ROUTES = [(script, origin) for script, (option, _, _) in SCRIPTS.items() for origin in (option, *VARIABLES) if origin]


@pytest.fixture(autouse=True)
def no_real_home(monkeypatch, tmp_path):
    """`put` and `log` write under the home folder when a refusal is lost: keep the user's own out of every test."""
    monkeypatch.setenv("HOME", str(tmp_path / "no-settings-here"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))


def run(script, *args, env=None, stdin="{}"):
    """The script in a process of its own, with no settings path, proxy, or ai-memory token of the real session."""
    clean = {key: value for key, value in os.environ.items()
             if key not in VARIABLES and not key.startswith("AI_MEMORY") and not key.lower().endswith("_proxy")}
    return subprocess.run([sys.executable, str(SKILL / script), *args], capture_output=True, encoding="utf-8",
                          input=stdin, timeout=20, env={**clean, **(env or {})})


def by(origin, path):
    """(arguments, environment) that name the settings file through origin; path is what origin holds."""
    return ([], {origin: path}) if origin in VARIABLES else ([origin, path], {})


@pytest.fixture
def home(tmp_path):
    """A home folder with a settings file at ~/conf/jsmd/config.json, and none at the default place."""
    there = str(tmp_path / HERE)
    settings = {
        "version": 1,
        "reply": {"language": "pt-BR"},
        "conduct": {"asks": "thread", "offer": "suggest"},
        "routine": {"dir": there, "sources": [], "calendar": {"workdays": ["mon"]}},
        "lead": {"nudges": 4},
        "comms": {"places": [{"match": "#place", "circle": "org"}],
                  "guard": {"tools": {"send": {"place": "to", "kind": "send"}}}},
        "deployed": {"repos": [{"path": there, "ref": "main"}]},
        "drift": {"docs": [there]},
        "estimate": {"history": {"file": f"{there}.csv"}},
        "memory": {"backend": "ai-memory", "url": f"http://127.0.0.1:0/{HERE}", "project": "shop"},
        "metrics": {"transcripts": there},
        "mods": {"taskdocs": {"settings": {"dir": there}},
                 "roles": {"settings": {"map": f"{there}.json", "threads_dir": there}}},
    }
    file = tmp_path / "conf" / "jsmd" / "config.json"
    file.parent.mkdir(parents=True)
    file.write_text(json.dumps(settings), encoding="utf-8")
    return tmp_path


def in_home(origin):
    return "~/conf" if origin == "XDG_CONFIG_HOME" else "~/conf/jsmd/config.json"


@pytest.fixture(scope="module")
def config():
    spec = importlib.util.spec_from_file_location("config_under_test", SKILL / "scripts" / "config.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_every_script_that_reads_the_settings_is_checked_here():
    reads = re.compile(r"config\.(?:settings_path|default_path)\(|str\(CONFIG\)|^def default_path", re.MULTILINE)
    found = {str(path.relative_to(SKILL)) for path in SKILL.rglob("scripts/*.py")
             if reads.search(path.read_text(encoding="utf-8"))}
    assert found == SCRIPTS.keys() | ELSEWHERE


@pytest.mark.parametrize("script, origin", ROUTES)
def test_a_settings_path_of_a_user_that_does_not_exist_is_refused_by_what_gave_it(script, origin):
    """SKILLS-71: a traceback, `RuntimeError: Could not determine home directory.`"""
    args, env = by(origin, NOBODY)
    result = run(script, *args, *SCRIPTS[script][1], env=env)
    assert (result.returncode, result.stdout) == (3 if script == "scripts/config.py" else 1, "")
    assert result.stderr == f"refused: {origin}: no home folder for {NOBODY}\n"


@pytest.mark.parametrize("script, origin", ROUTES)
def test_a_settings_path_under_the_home_folder_is_read(home, script, origin):
    """A `~` taken as written names no file, and the script goes on as with no settings, without a word."""
    _, command, said = SCRIPTS[script]
    args, env = by(origin, in_home(origin))
    result = run(script, *args, *command, env={"HOME": str(home), "XDG_STATE_HOME": str(home / "state"), **env})
    assert said in result.stdout + result.stderr, result.stderr
    assert "Traceback" not in result.stderr
    without = run(script, *command, env={"HOME": str(home), "XDG_STATE_HOME": str(home / "state")})
    assert said not in without.stdout + without.stderr, "the command says it without the file too"


@pytest.mark.parametrize("origin", ["--file", *VARIABLES])
@pytest.mark.parametrize("command, says", [("session", "Reply in pt-BR"), ("modes", "conduct settings"),
                                           ("commands", "| Command |")])
def test_the_session_hook_and_the_router_read_a_file_under_the_home_folder(home, command, says, origin):
    """These three resolve the path by themselves, and a file they do not find is no error to them."""
    args, env = by(origin, in_home(origin))
    result = run("scripts/config.py", *args, command, env={"HOME": str(home), **env})
    whole = run("scripts/config.py", "--file", str(home / "conf/jsmd/config.json"), command, env={"HOME": str(home)})
    without = run("scripts/config.py", command, env={"HOME": str(home)})
    assert says in result.stdout and result.stdout == whole.stdout != without.stdout


@pytest.mark.parametrize("origin", ["--config", *VARIABLES])
def test_the_lead_takes_its_nudge_limit_from_a_file_under_the_home_folder(home, origin):
    args, env = by(origin, in_home(origin))
    env = {"HOME": str(home), **env}
    day = ["--now", "2026-01-05T10:00:00+00:00"]
    added = run("scripts/lead.py", *args, *day, "row", "add", "a", "--path", "/w", "--model", "opus · high", "--kind",
                "agent", "--state", "working", "--nudges", "4", env=env)
    assert added.returncode == 0, added.stderr
    assert json.loads(run("scripts/lead.py", *args, *day, "day", env=env).stdout)["checkin_needed"] is True
    assert json.loads(run("scripts/lead.py", *args, *day, "day", "--nudge-limit", "2",
                          env=env).stdout)["checkin_needed"] is False


@pytest.mark.parametrize("script", [script for script, row in SCRIPTS.items() if row[0]])
def test_the_option_wins_over_a_variable_that_names_nobody(home, script):
    option, command, said = SCRIPTS[script]
    result = run(script, option, str(home / "conf/jsmd/config.json"), *command,
                 env={"HOME": str(home), "JSMD_CONFIG": NOBODY, "XDG_CONFIG_HOME": NOBODY})
    assert said in result.stdout + result.stderr and "no home folder" not in result.stderr


def test_jsmd_config_wins_over_an_xdg_config_home_that_names_nobody(home):
    result = run("scripts/config.py", "path", env={"JSMD_CONFIG": str(home / "a.json"), "XDG_CONFIG_HOME": NOBODY})
    assert (result.returncode, result.stdout) == (0, f"{home / 'a.json'}\n")


# a file that is there and cannot be read

@pytest.fixture(params=["closed folder", "name too long", "below a file"])
def unreadable(request, tmp_path):
    """A settings path that names a file nobody may read, or one no file system takes."""
    if request.param == "name too long":
        yield tmp_path / ("a" * 300)
        return
    if request.param == "below a file":
        (tmp_path / "file").write_text("", encoding="utf-8")
        yield tmp_path / "file" / "c.json"
        return
    if os.name != "posix" or os.geteuid() == 0:
        pytest.skip("needs a folder this user cannot enter")
    closed = tmp_path / "closed"
    closed.mkdir()
    (closed / "c.json").write_text('{"version": 1}', encoding="utf-8")
    closed.chmod(0)
    yield closed / "c.json"
    closed.chmod(0o700)


@pytest.mark.parametrize("script", SCRIPTS)
def test_a_settings_file_that_cannot_be_read_is_an_error_of_the_file(unreadable, script):
    """SKILLS-78: a traceback up to Python 3.12, and no settings at all, without a word, on 3.14."""
    result = run(script, *SCRIPTS[script][1], env={"JSMD_CONFIG": str(unreadable)})
    codes = {"scripts/aimem.py": 3, "scripts/config.py": 4}  # settings it cannot use, and a file with errors
    assert (result.returncode, result.stdout) == (codes.get(script, 1), "")
    assert str(unreadable) in result.stderr and "Traceback" not in result.stderr
    assert "no settings file" not in result.stderr


@pytest.mark.parametrize("args", [["check"], ["backlog"], ["artifacts"], ["set", "reply.focus", "true"],
                                  ["unset", "reply"]])
def test_config_names_the_settings_file_it_cannot_read(unreadable, args):
    result = run("scripts/config.py", *args, env={"JSMD_CONFIG": str(unreadable)})
    assert (result.returncode, result.stdout) == (4 if args[0] in ("backlog", "artifacts") else 1, "")
    assert str(unreadable) in result.stderr and result.stderr.count("\n") == 1
    assert "no settings file" not in result.stderr


def test_the_session_hook_and_the_router_say_the_settings_file_cannot_be_read(unreadable):
    for command in ("session", "modes", "commands"):
        result = run("scripts/config.py", command, env={"JSMD_CONFIG": str(unreadable)})
        assert (result.returncode, result.stderr) == (0, "")
        assert f"jsmd settings at {unreadable} are invalid" in result.stdout


def test_a_missing_folder_is_no_settings_file(tmp_path):
    file = tmp_path / "missing" / "c.json"
    result = run("scripts/config.py", "get", "reply", env={"JSMD_CONFIG": str(file)})
    assert (result.returncode, result.stderr) == (1, f"{file}: no settings file\n")


@pytest.mark.parametrize("script, folder", [("scripts/go_on.py", "go-on"), ("scripts/watch.py", "watch")])
def test_the_option_is_named_even_when_it_gives_the_default_place(script, folder):
    given = f"{NOBODY}/jsmd/{folder}"
    for args, name in (["--dir", given], "--dir"), ([], "XDG_STATE_HOME"):
        result = run(script, *args, "list", env={"XDG_STATE_HOME": NOBODY})
        assert result.returncode != 0 and result.stderr.startswith(f"refused: {name}: no home folder for ")


# the resolver

@pytest.mark.parametrize("name", VARIABLES)
def test_the_resolver_raises_an_exception_the_guards_catch(config, monkeypatch, name):
    """comms.py's send guard stays closed on `except Exception`: a SystemExit would let the message through."""
    for other in VARIABLES:
        monkeypatch.delenv(other, raising=False)
    monkeypatch.setenv(name, NOBODY)
    with pytest.raises(Exception, match=f"^{name}: no home folder for {NOBODY}$"):
        config.default_path()


@pytest.mark.parametrize("path, shown", [("~\ud800/x", r"~\ud800/x"), ("~nob\udce9dy/x", r"~nob\udce9dy/x"),
                                         ("~nob\ndy/a\u2028b", r"~nob\ndy/a\u2028b"),
                                         ("~joão_zz/ação", "~joão_zz/ação")])
def test_the_refusal_is_one_line_that_any_utf8_output_takes(config, path, shown):
    with pytest.raises(config.Refused) as refusal:
        config.settings_path(Path(path))
    assert str(refusal.value) == f"--config: no home folder for {shown}"


def test_a_user_with_no_home_folder_is_refused_by_the_default_place(config, monkeypatch):
    pwd = pytest.importorskip("pwd")
    for name in (*VARIABLES, "HOME"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(pwd, "getpwuid", lambda uid: {}[uid])  # this user has no entry
    with pytest.raises(config.Refused, match="^HOME: no home folder for ~/.config$"):
        config.default_path()
    roles, usual = SKILL / "mods" / "roles", Path("/conf/config.json")  # the check of `lead.call` needs no home either
    assert config.check_command(roles, usual).startswith(f"JSMD_CONFIG={usual} python3 ")


def test_the_check_command_names_no_file_when_xdg_config_home_starts_with_a_tilde(config, monkeypatch, tmp_path):
    monkeypatch.delenv("JSMD_CONFIG", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", "~/conf")
    assert config.check_command(SKILL / "mods" / "roles", config.default_path()).startswith("python3 ")


@pytest.mark.parametrize("script", [script for script, row in SCRIPTS.items() if row[0] is None])
def test_a_refused_path_that_holds_the_words_for_no_settings_is_still_refused(script):
    """The mods' scripts go on without settings when config.py's line says `not set` or `no settings file`. The path
    is quoted whole, a space at its end too."""
    path = f"{NOBODY}/not set/no settings file "
    result = run(script, *SCRIPTS[script][1], env={"JSMD_CONFIG": path})
    assert (result.returncode, result.stdout) == (1, "")
    assert result.stderr == f"refused: JSMD_CONFIG: no home folder for {path}\n"


@pytest.mark.parametrize("script", [script for script, row in SCRIPTS.items() if row[0] is None])
@pytest.mark.parametrize("name", ["refused: missing.json", "refused: JSMD_CONFIG: no home folder for ~x"])
def test_a_missing_file_whose_name_reads_like_a_refusal_is_no_settings(script, name, tmp_path):
    missing = run(script, *SCRIPTS[script][1], env={"JSMD_CONFIG": str(tmp_path / "missing.json")})
    named = run(script, *SCRIPTS[script][1], env={"JSMD_CONFIG": name})
    assert "refused" not in named.stderr and named.returncode == missing.returncode


@pytest.mark.parametrize("script", [script for script, row in SCRIPTS.items() if row[0] is None])
@pytest.mark.parametrize("name", ["not set/c.json", "no settings file/c.json", "a: not set", "a: no settings file"])
def test_an_invalid_file_whose_path_holds_the_words_for_no_settings_is_still_an_error(script, name, tmp_path):
    """SKILLS-77: the words were looked for anywhere in the line, and the script went on with no settings."""
    file = tmp_path / name
    file.parent.mkdir(exist_ok=True)
    file.write_text("{", encoding="utf-8")
    result = run(script, *SCRIPTS[script][1], env={"JSMD_CONFIG": str(file)})
    assert (result.returncode, result.stdout) == (1, "")
    assert "could not be read" in result.stderr and str(file) in result.stderr


@pytest.mark.parametrize("script", [script for script, row in SCRIPTS.items() if row[0] is None])
@pytest.mark.parametrize("key", ["a: not set", "a: no settings file"])
def test_an_unknown_key_that_reads_like_no_settings_is_still_an_error(script, key, tmp_path):
    file = tmp_path / "c.json"
    file.write_text(json.dumps({"version": 1, key: 1}), encoding="utf-8")
    result = run(script, *SCRIPTS[script][1], env={"JSMD_CONFIG": str(file)})
    assert (result.returncode, result.stdout) == (1, "")
    assert "could not be read" in result.stderr and key in result.stderr


@pytest.fixture
def roles():
    spec = importlib.util.spec_from_file_location("roles_under_test", SKILL / "mods/roles/scripts/roles.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_worktree_question_of_roles_refuses_the_path_too(roles, monkeypatch):
    """`go overlap` reads the role map first, which refuses before it."""
    monkeypatch.setenv("JSMD_CONFIG", f"{NOBODY}/not set")
    with pytest.raises(SystemExit, match=f"^refused: JSMD_CONFIG: no home folder for {NOBODY}/not set$"):
        roles.worktrees_used(".")


def test_the_worktree_question_of_roles_tells_no_git_section_from_an_invalid_file(roles, monkeypatch, tmp_path):
    file = tmp_path / "not set" / "c.json"
    monkeypatch.setenv("JSMD_CONFIG", str(file))
    assert roles.worktrees_used(".") is False  # no file
    file.parent.mkdir()
    file.write_text('{"version": 1}', encoding="utf-8")
    assert roles.worktrees_used(".") is False  # no `git` in it
    file.write_text("{", encoding="utf-8")
    with pytest.raises(SystemExit, match=r"^roles: the settings could not be read \(git\):"):
        roles.worktrees_used(".")


def test_the_lead_names_the_path_as_it_was_given():
    """lead.py puts its own words in todo.py's messages: `todo.md` becomes `the ledger`."""
    result = run("scripts/lead.py", "--config", "~nosuchuser_zz/the board/todo.md", "day")
    assert result.stderr == "refused: --config: no home folder for ~nosuchuser_zz/the board/todo.md\n"


# the guards

def hook(script, origin, command, event):
    args, env = by(origin, NOBODY)
    result = run(script, *args, command, env=env, stdin=json.dumps(event))
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)["hookSpecificOutput"]


@pytest.mark.parametrize("origin", ["--config", *VARIABLES])
def test_the_send_guard_asks_when_the_settings_path_names_nobody(origin):
    """No output would leave the message to the normal permission flow, unchecked."""
    said = hook("scripts/comms.py", origin, "guard", {"tool_name": "send", "tool_input": {"to": "#place"}})
    assert said["permissionDecision"] == "ask"
    assert f"{origin}: no home folder for {NOBODY}" in said["permissionDecisionReason"]


@pytest.mark.parametrize("origin", ["--config", *VARIABLES])
def test_the_read_lock_stays_shut_when_the_settings_path_names_nobody(origin):
    """Pins what held before SKILLS-71: the lock reads no settings, so it answers as ever, and the read it lets
    through refuses by itself."""
    def lock(command):
        return hook("scripts/deployed.py", origin, "lock", {"tool_name": "Bash", "tool_input": {"command": command}})
    assert lock("cat notes.md")["permissionDecision"] == "deny"
    failed = lock(f"python3 {NOBODY}/deployed.py ref shop")  # an error inside the lock
    assert failed["permissionDecision"] == "deny" and "lock error" in failed["permissionDecisionReason"]
    assert lock(f"python3 {shlex.quote(str(SKILL / 'scripts/deployed.py'))} ref shop")["permissionDecision"] == "allow"
    args, env = by(origin, NOBODY)
    read = run("scripts/deployed.py", *args, "ref", "shop", env=env)
    assert (read.returncode, read.stdout) == (1, "") and read.stderr.startswith(f"refused: {origin}: ")


# config.py: what the session hook and the router read must keep coming

@pytest.mark.parametrize("origin", ["--file", *VARIABLES])
def test_the_session_hook_says_the_path_names_nobody_once(origin):
    args, env = by(origin, NOBODY)
    start = run("scripts/config.py", *args, "session", "--json", env=env)
    assert (start.returncode, start.stderr) == (0, "")
    text = json.loads(start.stdout)["hookSpecificOutput"]["additionalContext"]
    assert "could not be read" in text and f"{origin}: no home folder for {NOBODY}" in text and "\n" not in text
    prompt = run("scripts/config.py", *args, "session", "--json", "--event", "prompt", env=env)
    assert (prompt.returncode, prompt.stdout, prompt.stderr) == (0, "", "")


@pytest.mark.parametrize("origin", ["--file", *VARIABLES])
@pytest.mark.parametrize("command", ["modes", "commands"])
def test_the_router_reads_that_the_path_names_nobody(origin, command):
    args, env = by(origin, NOBODY)
    result = run("scripts/config.py", *args, command, env=env)
    assert (result.returncode, result.stderr) == (0, "")
    assert "could not be read" in result.stdout and f"{origin}: no home folder for {NOBODY}" in result.stdout
    assert result.stdout.count("\n") == 1


@pytest.mark.parametrize("command", ["session", "modes", "commands"])
def test_a_name_that_is_not_utf8_does_not_stop_the_session_hook_or_the_router(command):
    result = run("scripts/config.py", command, env={"JSMD_CONFIG": "~nob\udce9dy/x"})
    assert (result.returncode, result.stderr) == (0, "")
    assert r"JSMD_CONFIG: no home folder for ~nob\udce9dy/x" in result.stdout


@pytest.fixture
def latin_file(tmp_path):
    """A settings file in a folder whose name is not UTF-8, and the folder's name as it is printed."""
    if os.name != "posix" or os.fsdecode(b"\xe9") != "\udce9":
        pytest.skip("needs file names that can hold bytes that are not UTF-8")
    folder = tmp_path / "caf\udce9"
    try:
        folder.mkdir()
    except OSError as error:
        pytest.skip(f"the file system refused the name: {error}")
    file = folder / "c.json"
    file.write_text('{"version": 1, "reply": {"language": "pt-BR"}}', encoding="utf-8")
    return file, rf"{tmp_path}/caf\udce9/c.json"


def test_a_settings_path_that_is_not_utf8_is_printed_escaped(latin_file):
    """SKILLS-76: `UnicodeEncodeError: surrogates not allowed`."""
    file, shown = latin_file
    env = {"JSMD_CONFIG": str(file)}
    for command, said in (("path", f"{shown}\n"), ("check", f"{shown}: valid\n")):
        result = run("scripts/config.py", command, env=env)
        assert (result.returncode, result.stdout, result.stderr) == (0, said, "")
    start = run("scripts/config.py", "session", "--json", env=env)
    text = json.loads(start.stdout)["hookSpecificOutput"]["additionalContext"]
    assert f"(source: {shown})" in text and "Reply in pt-BR" in text
    file.write_text("{", encoding="utf-8")
    for command in ("session", "modes", "commands"):
        result = run("scripts/config.py", command, env=env)
        assert (result.returncode, result.stderr) == (0, "")
        assert f"jsmd settings at {shown} are invalid" in result.stdout


def test_the_check_command_names_a_file_whose_path_is_not_utf8(config, latin_file):
    """Printed with the escapes of a name, the command would check another file."""
    file, _ = latin_file
    command = config.check_command(SKILL / "mods" / "roles", file)
    assert command.isascii()
    printed = subprocess.run(["bash", "-c", command.split(" python3 ")[0] + '; printf %s "$JSMD_CONFIG"'],
                             capture_output=True).stdout
    assert printed == os.fsencode(file.resolve())


# the other paths: options and settings

@pytest.mark.parametrize("option, script, args", [
    ("--dir", "scripts/go_on.py", ["--dir", NOBODY, "list"]),
    ("--dir", "scripts/watch.py", ["--dir", NOBODY, "list"]),
    ("--dir", "scripts/todo.py", ["--dir", NOBODY, "status"]),
    ("--dir", "scripts/lead.py", ["--dir", NOBODY, "day"]),
    ("--dir", "mods/taskdocs/scripts/taskdocs.py", ["--dir", NOBODY, "list"]),
    ("--dir", "mods/roles/scripts/roles.py", ["next", "ABC-1", "--dir", NOBODY]),
    ("--log", "scripts/comms.py", ["stats", "--log", NOBODY]),
    ("--history", "scripts/estimate.py", ["2026-01-05", "--history", NOBODY]),
    *(("--cwd", "scripts/config.py", [*command, "--cwd", NOBODY]) for command in (
        ["backlog"], ["artifacts"], ["git"], ["branch", "--name", "x"])),
])
def test_an_option_with_a_user_that_does_not_exist_is_refused_by_its_name(home, option, script, args):
    """SKILLS-74: `RuntimeError: Could not determine home directory.`"""
    env = {"HOME": str(home), "JSMD_CONFIG": str(home / "conf/jsmd/config.json")}
    label = "roles" if script.endswith("roles.py") else "refused"
    for path, shown in ((NOBODY, NOBODY), ("~no\nsuch/x", r"~no\nsuch/x")):  # one line, whatever the path holds
        result = run(script, *[path if arg == NOBODY else arg for arg in args], env=env)
        assert (result.returncode, result.stdout) == (3 if script == "scripts/config.py" else 1, "")
        assert result.stderr.replace("'", "") == f"{label}: {option}: no home folder for {shown}\n"


@pytest.mark.parametrize("script", ["scripts/go_on.py", "scripts/watch.py"])
def test_the_default_folder_of_a_user_that_does_not_exist_is_refused_by_the_variable(script):
    result = run(script, "list", env={"XDG_STATE_HOME": NOBODY})
    assert (result.returncode, result.stdout) == (1, "")
    assert result.stderr.startswith(f"refused: XDG_STATE_HOME: no home folder for '{NOBODY}/jsmd/")


@pytest.mark.parametrize("command", ["modes", "commands"])
def test_the_router_reads_that_its_cwd_names_nobody(command):
    result = run("scripts/config.py", command, "--cwd", NOBODY)
    assert (result.returncode, result.stderr) == (0, "") and result.stdout.count("\n") == 1
    assert f"--cwd: no home folder for {NOBODY}" in result.stdout


ROUTINE = {"dir": "/nowhere", "sources": []}


@pytest.mark.parametrize("key, script, args, settings", [
    ("routine.dir", "scripts/todo.py", ["status"], {"routine": {**ROUTINE, "dir": f"{NOBODY}/todo.md"}}),
    ("routine.dir", "scripts/lead.py", ["day"], {"routine": {**ROUTINE, "dir": f"{NOBODY}/todo.md"}}),
    *(("routine.calendar.holidays", script, args, {"routine": {**ROUTINE, "calendar": {"holidays": f"{NOBODY}/todo.md"}}})
      for script, args in (("scripts/todo.py", ["status"]), ("scripts/estimate.py", ["2026-01-05"]))),
    ("comms.log", "scripts/comms.py", ["stats"], {"comms": {"places": [], "log": f"{NOBODY}/todo.md"}}),
    ("estimate.history.file", "scripts/estimate.py", ["2026-01-05"],
     {"estimate": {"history": {"file": f"{NOBODY}/todo.md"}}}),
    ("mods.taskdocs.settings.dir", "mods/taskdocs/scripts/taskdocs.py", ["list"],
     {"mods": {"taskdocs": {"settings": {"dir": f"{NOBODY}/todo.md"}}}}),
])
def test_a_setting_with_a_user_that_does_not_exist_is_refused_by_its_key(tmp_path, key, script, args, settings):
    """`todo.md` in the path: lead.py puts its own words in the messages of todo.py."""
    file = tmp_path / "config.json"
    file.write_text(json.dumps({"version": 1, **settings}), encoding="utf-8")
    result = run(script, *args, env={"JSMD_CONFIG": str(file)})
    assert (result.returncode, result.stdout) == (1, "")
    assert result.stderr.replace("'", "") == f"refused: {key}: no home folder for {NOBODY}/todo.md\n"


# an output that is not UTF-8

ENCODINGS = [{"PYTHONIOENCODING": "ascii"}, {"PYTHONIOENCODING": "latin-1"},
             {"LC_ALL": "C", "PYTHONUTF8": "0", "PYTHONCOERCECLOCALE": "0"}]


@pytest.fixture
def accented(tmp_path):
    """A settings file with focus on and an accent in what each mod reads."""
    there = str(tmp_path / "ação")
    file = tmp_path / "config.json"
    file.write_text(json.dumps({
        "version": 1, "reply": {"focus": True, "notes": ["Diga ação"]},
        "conduct": {"rules": [{"when": "a ação começa", "do": "avise"}]},
        "mods": {"taskdocs": {"settings": {"dir": there}},
                 "roles": {"settings": {"map": f"{there}.json", "threads_dir": there}}},
    }, ensure_ascii=False), encoding="utf-8")
    return file


@pytest.mark.parametrize("encoding", ENCODINGS, ids=str)
@pytest.mark.parametrize("command, says", [(["session"], "✓"), (["session", "--json"], "✓"),
                                           (["modes"], "a ação começa"), (["commands"], "| Command |")])
def test_the_session_hook_and_the_router_print_utf8_in_any_locale(accented, command, says, encoding):
    """SKILLS-79: `session --json` was a UnicodeEncodeError, and one `·` lost the whole table of `commands`."""
    env = {"JSMD_CONFIG": str(accented)}
    result = run("scripts/config.py", *command, env={**env, **encoding})
    assert (result.returncode, result.stderr) == (0, "") and says in result.stdout
    assert result.stdout == run("scripts/config.py", *command, env={**env, "PYTHONIOENCODING": "utf-8"}).stdout


@pytest.mark.parametrize("encoding", ENCODINGS[:2], ids=str)  # the last one also takes no accent in a file name
@pytest.mark.parametrize("script, command, said", [
    ("mods/taskdocs/scripts/taskdocs.py", ["init", "ABC-1", "--title", "x"], "ação"),
    ("mods/roles/scripts/threads.py", ["list"], "[]"),
    ("mods/roles/scripts/roles.py", ["check"], "ação.json"),
])
def test_the_mods_read_and_print_utf8_in_any_locale(accented, script, command, said, encoding, tmp_path):
    """SKILLS-79: config.py wrote in the locale's encoding what they read as UTF-8."""
    shutil.copy(SKILL / "mods/roles/roles.json", tmp_path / "ação.json")
    shutil.copytree(SKILL / "mods/roles/prompts", tmp_path / "prompts")
    result = run(script, *command, env={"JSMD_CONFIG": str(accented), **encoding})
    assert (result.returncode, result.stderr) == (0, "") and said in result.stdout


def legacy_code_page_cases(tmp_path):
    """(script, args, cwd, what stdout says) per script whose output may hold what the user wrote."""
    settings = tmp_path / "config.json"
    settings.write_text('{"version": 1}', encoding="utf-8")
    history = tmp_path / "history.csv"
    history.write_text("id,started,ready,deployed,size,type\nA,2026-11-02,2026-11-04,2026-11-05,S,x\n", encoding="utf-8")
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps({"change": "a → b", "rollback": "r", "rounds": ["+15m"], "done_when": "all-green",
                                "sources": [{"name": "e", "kind": "paste", "how": "h", "metric": "m"}]}))
    watch = ["--dir", str(tmp_path / "watch"), "--now", "2026-11-30T10:00-03:00"]
    assert run("scripts/watch.py", *watch, "start", "s1", "--plan", str(plan)).returncode == 0
    (tmp_path / "quote.txt").write_text("the quote → is here\n", encoding="utf-8")
    common = ["--config", str(settings)]
    return {
        "lead": ("scripts/lead.py", [*common, "--dir", str(tmp_path / "lead→"), "--day", "2026-01-05", "day"], None,
                 "lead→"),
        "watch": ("scripts/watch.py", [*watch, "status", "s1"], None, "a → b"),
        "estimate": ("scripts/estimate.py", [*common, "--history", str(history), "--size", "M→", "2026-12-01"], None,
                     "M→"),
        "metrics": ("scripts/metrics.py", [*common, "--transcripts", str(tmp_path), "item", "X→"], None, "X→"),
        "find_quote": ("scripts/find_quote.py", ["the quote → is", str(tmp_path / "quote.txt")], None, "the quote → is"),
    }


@pytest.mark.parametrize("name", ["lead", "watch", "estimate", "metrics", "find_quote"])
def test_the_scripts_print_utf8_under_a_legacy_code_page(tmp_path, name):
    """#139: under cp1252 a script stopped with UnicodeEncodeError while printing, after any write it had made, or
    printed `\\u2192` for the text it was given."""
    script, args, cwd, says = legacy_code_page_cases(tmp_path)[name]
    result = subprocess.run([sys.executable, str(SKILL / script), *args], capture_output=True, timeout=20, cwd=cwd,
                            env={**os.environ, "PYTHONIOENCODING": "cp1252", "HOME": str(tmp_path)})
    assert result.returncode == 0, result.stderr.decode("utf-8", "replace")
    assert says in result.stdout.decode("utf-8")


@pytest.mark.skipif(os.name != "posix", reason="closes a file descriptor of the child")
@pytest.mark.parametrize("script, args", [
    ("scripts/config.py", ["session"]), ("scripts/config.py", ["set", "reply.lean", "true"]),
    ("mods/taskdocs/scripts/taskdocs.py", ["list"]), ("mods/roles/scripts/threads.py", ["list"]),
    ("mods/roles/scripts/roles.py", ["list"]), ("scripts/find_quote.py", ["Diga ação sempre", "config.json"]),
])
def test_a_closed_stdout_does_not_stop_the_script(accented, script, args, tmp_path):
    """The session hook must never fail, and `set` writes the file all the same."""
    accented.write_text('{"version": 1, "reply": {"notes": ["Diga ação sempre"]}}', encoding="utf-8")
    result = subprocess.run([sys.executable, str(SKILL / script), *args], stdin=subprocess.DEVNULL, timeout=20,
                            stderr=subprocess.PIPE, preexec_fn=lambda: os.close(1), cwd=tmp_path,
                            env={**os.environ, "JSMD_CONFIG": str(accented)})
    assert (result.returncode, result.stderr) == (0, b"")
    if args[0] == "set":
        assert json.loads(accented.read_text(encoding="utf-8"))["reply"]["lean"] is True


@pytest.mark.parametrize("script", [script for script, row in SCRIPTS.items() if row[0] is None])
def test_the_mods_read_an_error_of_config_in_any_locale(script, tmp_path):
    """The error goes to stderr, which config.py leaves in the locale's encoding."""
    file = tmp_path / "ação.json"
    file.write_text("{", encoding="utf-8")
    result = subprocess.run([sys.executable, str(SKILL / script), *SCRIPTS[script][1]], capture_output=True, timeout=20,
                            input=b"{}", env={**os.environ, "JSMD_CONFIG": str(file), "PYTHONIOENCODING": "latin-1"})
    assert result.returncode == 1 and "ação.json" in result.stderr.decode("latin-1")


@pytest.mark.parametrize("name", VARIABLES)
def test_config_help_does_not_need_the_settings(name):
    result = run("scripts/config.py", "--help", env={name: NOBODY})
    assert result.returncode == 0 and "--file" in result.stdout
