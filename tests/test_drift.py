import json
import os
import shutil
import subprocess
import time
from datetime import date

import pytest

GIT_ENV = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com", "GIT_CONFIG_GLOBAL": os.devnull}


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, env=GIT_ENV, check=True, capture_output=True,
                          encoding="utf-8").stdout.strip()


def commit(repo, path, text, subject):
    target = repo / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text)
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", subject)


@pytest.fixture
def world(run_script, tmp_path):
    upstream = tmp_path / "upstream"
    upstream.mkdir()
    git(upstream, "init", "-q", "-b", "main")
    commit(upstream, "app/retry/policy.py", "DELAY = 5\n", "Add retry policy")
    commit(upstream, "app/billing/invoice.py", "x = 1\n", "Add invoice")
    commit(upstream, "tools/lint.cfg", "x\n", "Tune lint")
    commit(upstream, "README.md", "x\n", "Explain onboarding steps")
    clone = tmp_path / "api"
    git(tmp_path, "clone", "-q", str(upstream), str(clone))
    commit(clone, "app/retry/local.py", "x\n", "Local only retry change")  # not deployed

    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "retry.back.md").write_text("# Retry\n\nText.\n\n## Source of truth\n\n- api: `app/retry/**`\n"
                                        "- other: `app/billing/**`\n\n## Notes\n- `ignored/**`\n")
    (docs / "billing.md").write_text("# Billing\n\n## Source of truth\n- `app/billing/*.py`\n")
    (docs / "onboarding.md").write_text("# Onboarding\n\nNo sources listed.\n")
    (docs / "site").mkdir()
    (docs / "site" / "index.mdx").write_text("---\ntitle: Home\n---\n{/*\n## Source of truth\n- `app/retry/*.py`\n*/}\n\n"
                                             "Setup:\n\n- `tools/lint.cfg`\n")
    (docs / "manual.md").write_text("# Manual list\n\n## Source of truth\n\nNo code behind this doc.\n")
    (docs / "hidden.md").write_text("<!--\n## Source of truth\n- `app/billing/**`\n-->\n\n# Hidden\n\n- `tools/lint.cfg`\n")

    def run(*args, settings=None):
        cfg = settings or {"version": 1,
                           "deployed": {"repos": [{"path": str(clone), "ref": "origin/main"}]},
                           "drift": {"docs": [str(docs)]}}
        config = tmp_path / "config.json"
        config.write_text(json.dumps(cfg), encoding="utf-8")
        result = run_script("drift.py", "--config", config, *args)
        return result.returncode, json.loads(result.stdout) if result.stdout.strip() else None, result.stderr

    run.docs = docs
    run.tmp = tmp_path
    run.clone = clone
    return run


def by_doc(out):
    return {os.path.basename(d["doc"]): d for d in out["docs"]}


def test_strong_links_match_globs_at_the_deployed_ref(world):
    code, out, _ = world("--days", "3")
    assert code == 0
    docs = by_doc(out)
    retry = docs["retry.back.md"]
    assert retry["link"] == "strong"
    assert [c["subject"] for c in retry["commits"]] == ["Add retry policy"]  # not the local-only commit
    assert [c["subject"] for c in docs["billing.md"]["commits"]] == ["Add invoice"]


def test_repo_scope_and_other_sections_are_respected(world):
    retry = by_doc(world("--days", "3")[1])["retry.back.md"]
    files = [f for c in retry["commits"] for f in c["files"]]
    assert files == ["app/retry/policy.py"]  # billing is scoped to another repo; Notes bullets are ignored


def test_weak_link_by_doc_name_in_subject(world):
    onboarding = by_doc(world("--days", "3")[1])["onboarding.md"]
    assert onboarding["link"] == "weak" and onboarding["commits"][0]["subject"] == "Explain onboarding steps"


def test_undocumented_and_missing_sections(world):
    out = world("--days", "3")[1]
    assert [c["subject"] for c in out["undocumented"]] == ["Explain onboarding steps", "Tune lint"]
    assert [os.path.basename(d) for d in out["no_source_of_truth"]] == ["onboarding.md"]
    assert out["repos"][0]["commits"] == 4


def test_since_in_the_future_finds_nothing(world):
    tomorrow = date.fromordinal(date.today().toordinal() + 1).isoformat()
    out = world("--since", tomorrow)[1]
    assert out["docs"] == [] and out["undocumented"] == []


def test_missing_settings_are_refused(world, tmp_path):
    code, _, err = world(settings={"version": 1, "deployed": {"repos": []}})
    assert code == 1 and "set drift.docs" in err
    code, _, err = world(settings={"version": 1, "drift": {"docs": [str(world.docs)]}})
    assert code == 1 and "deployed.repos" in err
    code, _, err = world(settings={"version": 1, "deployed": {"repos": []}, "drift": {"docs": [str(tmp_path / "x")]}})
    assert code == 1


def test_mdx_and_comment_hidden_sources(world):
    out = world("--days", "3")[1]
    docs = by_doc(out)
    assert docs["index.mdx"]["link"] == "strong"
    assert [c["subject"] for c in docs["index.mdx"]["commits"]] == ["Add retry policy"]
    assert [c["subject"] for c in docs["hidden.md"]["commits"]] == ["Add invoice"]  # page bullets after --> ignored
    assert "Tune lint" in [c["subject"] for c in out["undocumented"]]


def test_docs_read_from_a_ref_without_checkout(world):
    site = world.tmp / "site"
    site.mkdir()
    git(site, "init", "-q", "-b", "main")
    commit(site, "README.md", "x\n", "Init")
    git(site, "switch", "-q", "-c", "pages")
    commit(site, "content/retry.mdx", "{/*\n## Source of truth\n- `app/retry/**`\n*/}\n", "Add page")
    commit(site, "other/skip.md", "## Source of truth\n- `**`\n", "Add other")
    commit(site, "content/plain.md", "# Plain\n", "Add plain page")
    commit(site, "content/spaced.md", "## Source of truth\n- `app/my folder/**`\n", "Add spaced page")
    git(site, "switch", "-q", "main")
    cfg = {"version": 1, "deployed": {"repos": [{"path": str(world.clone), "ref": "origin/main"}]},
           "drift": {"docs": [{"repo": str(site), "ref": "pages", "dir": "content"}]}}
    code, out, err = world("--days", "3", settings=cfg)
    assert code == 0, err
    assert [d["doc"] for d in out["docs"]] == ["site@pages:content/retry.mdx"]
    assert [c["subject"] for c in out["docs"][0]["commits"]] == ["Add retry policy"]
    # every ref-read doc the output names carries where git can read it, from any cwd
    assert out["no_source_of_truth"] == ["site@pages:content/plain.md"]
    assert out["unparsed"] == [{"doc": "site@pages:content/spaced.md", "line": "- `app/my folder/**`"}]
    assert out["git"] == {
        f"site@pages:content/{name}": {"repo": str(site.resolve()), "ref": "pages", "path": f"content/{name}"}
        for name in ("retry.mdx", "plain.md", "spaced.md")}
    where = out["git"]["site@pages:content/retry.mdx"]
    shown = subprocess.run(["git", "-C", where["repo"], "show", f"{where['ref']}:{where['path']}"],
                           cwd=world.tmp, capture_output=True, encoding="utf-8", check=True).stdout
    assert "## Source of truth" in shown
    cfg["drift"]["docs"][0]["ref"] = "missing"
    code, _, err = world(settings=cfg)
    assert code == 1 and "ls-tree" in err
    del cfg["drift"]["docs"][0]["ref"]
    code, _, err = world(settings=cfg)
    assert code == 1 and "invalid" in err


def test_double_star_slash_also_matches_no_folder():
    from skills.jsmd.scripts.drift import glob_match
    assert glob_match("app/x.py", "app/**/x.py")
    assert glob_match("app/a/b/x.py", "app/**/x.py")
    assert glob_match("a/b/c.ts", "a/**/b/**/c.ts")
    assert glob_match("a/z/b/y/c.ts", "a/**/b/**/c.ts")
    assert not glob_match("app/x.pyc", "app/**/x.py")


def test_empty_section_links_nothing_and_is_not_missing(world):
    out = world("--days", "3")[1]
    docs = by_doc(out)
    assert "manual.md" not in docs
    assert all(not d.endswith("manual.md") for d in out["no_source_of_truth"])
    assert out["unparsed"] == [] and out["git"] == {}


def test_a_bullet_with_a_space_is_reported_unparsed(world):
    (world.docs / "spaced.md").write_text("# Spaced\n\n## Source of truth\n\n- `docs/my folder/**`\n- `app/ok/**`\n")
    out = world("--days", "3")[1]
    assert out["unparsed"] == [{"doc": str(world.docs / "spaced.md"), "line": "- `docs/my folder/**`"}]
    assert all(not d.endswith("spaced.md") for d in out["no_source_of_truth"])


def test_a_glob_with_a_trailing_mark_such_as_inferred_is_parsed(world):
    (world.docs / "marked.md").write_text("# Marked\n\n## Source of truth\n\n- `app/ok/**` (inferred)\n"
                                          "- app/retry/** (inferred)\n")
    out = world("--days", "3")[1]
    assert out["unparsed"] == []
    assert all(not d.endswith("marked.md") for d in out["no_source_of_truth"])


def test_since_starts_at_local_midnight_and_non_ascii_paths_match(world):
    upstream = world.tmp / "upstream"
    early = f"{date.today().isoformat()}T00:00:30"
    (upstream / "app" / "retry" / "café.py").write_text("x\n")
    git(upstream, "add", ".")
    subprocess.run(["git", "commit", "-q", "-m", "Early accented change"], cwd=upstream, check=True,
                   env={**GIT_ENV, "GIT_AUTHOR_DATE": early, "GIT_COMMITTER_DATE": early})
    git(world.clone, "fetch", "-q")
    out = world("--since", date.today().isoformat())[1]
    retry = by_doc(out)["retry.back.md"]
    early_commit = [c for c in retry["commits"] if c["subject"] == "Early accented change"]
    assert early_commit and "app/retry/café.py" in early_commit[0]["files"]


@pytest.mark.parametrize("entry, message", [
    ("~nosuchuser_zz/docs", "docs dir not found: ~nosuchuser_zz/docs"),
    ({"repo": "~nosuchuser_zz/site", "ref": "main", "dir": "docs"}, "docs repo not found: ~nosuchuser_zz/site"),
    ("~\ud800/docs", "docs dir not found: ~\\ud800/docs"),
])
def test_a_docs_entry_of_a_user_that_does_not_exist_is_named(world, entry, message):
    """SKILLS-69: the refusal said only that a home directory could not be found."""
    settings = {"version": 1, "deployed": {"repos": [{"path": str(world.tmp / "api"), "ref": "origin/main"}]},
                "drift": {"docs": [str(world.docs), entry]}}
    code, out, err = world(settings=settings)
    assert (code, out, err) == (1, None, f"refused: {message}\n")


@pytest.mark.parametrize("args, env, named", [(["--config", "~nosuchuser_zz/x"], {}, "--config"),
                                              ([], {"JSMD_CONFIG": "~nosuchuser_zz/x"}, "JSMD_CONFIG"),
                                              ([], {"XDG_CONFIG_HOME": "~nosuchuser_zz/x"}, "XDG_CONFIG_HOME")])
def test_a_settings_path_of_a_user_that_does_not_exist_is_named(script_command, args, env, named):
    result = subprocess.run([*script_command("drift.py"), *args], capture_output=True, encoding="utf-8", timeout=20,
                            env={**{k: v for k, v in os.environ.items() if k != "JSMD_CONFIG"}, **env})
    assert (result.returncode, result.stdout) == (1, "")
    assert result.stderr == f"refused: {named}: no home folder for ~nosuchuser_zz/x\n"


@pytest.mark.parametrize("half", ["\ud83d", "\udce9"])  # the second is also how Python holds a byte of a name
@pytest.mark.parametrize("key, field", [("drift.docs: ref", "ref"), ("drift.docs: dir", "dir"),
                                        ("deployed.repos: ref", "ref")])
def test_half_of_a_surrogate_pair_in_the_settings_is_refused_by_its_key(world, script_command, key, field, half):
    """SKILLS-74: `UnicodeEncodeError: surrogates not allowed`, from the call to git."""
    clone, given = str(world.clone), {field: f"x{half}"}
    repos, docs = (given, {}) if key.startswith("deployed") else ({}, given)
    settings = {"version": 1, "deployed": {"repos": [{"path": clone, "ref": "origin/main", **repos}]},
                "drift": {"docs": [{"repo": clone, "ref": "origin/main", **docs}]}}
    code, out, err = world(settings=settings)
    said = f"refused: {key}: {'x' + half!r} holds half of a surrogate pair, which no name in git can\n"
    assert (code, out, err) == (1, None, said)
    if repos:
        result = subprocess.run(script_command("deployed.py", "--config", world.tmp / "config.json", "ref", "api"),
                                capture_output=True, encoding="utf-8", timeout=10)
        assert (result.returncode, result.stdout, result.stderr) == (1, "", said)


# names that are not UTF-8

NAME = b"caf\xe9.md"  # Latin-1


@pytest.fixture
def latin_name():
    """NAME as the file system functions take it, where a file may hold it."""
    if os.name != "posix":
        pytest.skip("POSIX file names can hold bytes that are not UTF-8")
    name = os.fsdecode(NAME)
    if name != "caf\udce9.md":
        pytest.skip("the file system encoding decodes the name without surrogateescape")
    return name


def write_named(folder, name, text):
    folder.mkdir(parents=True, exist_ok=True)
    try:
        (folder / name).write_text(text, encoding="utf-8")
    except OSError as error:
        pytest.skip(f"the file system refused the name: {error}")


def docs_at_ref(world, name, text):
    """The settings that read one doc, docs/<name>, committed in a repo of its own."""
    site = world.tmp / "site"
    write_named(site / "docs", name, text)
    git(site, "init", "-q", "-b", "main")
    git(site, "add", ".")
    git(site, "commit", "-q", "-m", "Docs")
    return {"version": 1, "deployed": {"repos": [{"path": str(world.tmp / "api"), "ref": "origin/main"}]},
            "drift": {"docs": [{"repo": str(site), "ref": "main", "dir": "docs"}]}}


def test_a_doc_on_disk_whose_name_is_not_utf8_is_printed(world, latin_name):
    """SKILLS-73: UnicodeEncodeError in the last print, and no report at all."""
    write_named(world.docs, latin_name, "## Source of truth\n- `app/retry/**`\n- two words\n")
    code, out, err = world()
    assert (code, err) == (0, "")
    path = str(world.docs / latin_name)
    assert [c["subject"] for doc in out["docs"] if doc["doc"] == path for c in doc["commits"]] == ["Add retry policy"]
    assert {"doc": path, "line": "- two words"} in out["unparsed"]
    assert os.fsencode(path).endswith(NAME) and "retry.back.md" in " ".join(doc["doc"] for doc in out["docs"])


def test_a_doc_in_a_repo_whose_name_is_not_utf8_is_read_and_printed(world, latin_name):
    """SKILLS-73: `git show failed`, for a name with the byte replaced."""
    code, out, err = world(settings=docs_at_ref(world, latin_name, "## Source of truth\n- `app/retry/**`\n"))
    assert (code, err) == (0, "")
    [doc] = out["docs"]
    assert doc["doc"] == f"site@main:docs/{latin_name}"
    assert [c["subject"] for c in doc["commits"]] == ["Add retry policy"]
    where = out["git"][doc["doc"]]  # as printed, it reads the doc
    shown = subprocess.run(["git", "-C", where["repo"], "show", f"{where['ref']}:{where['path']}"], capture_output=True)
    assert shown.stdout == b"## Source of truth\n- `app/retry/**`\n"


def test_a_name_with_a_carriage_return_is_read_from_a_repo(world, latin_name):
    """Read as text, git's output has every `\\r` turned into `\\n`: the name given back to git was another one."""
    name = f"a\r{latin_name}"
    code, out, err = world(settings=docs_at_ref(world, name, "## Source of truth\n- `app/retry/**`\n"))
    assert (code, err) == (0, "")
    assert [doc["doc"] for doc in out["docs"]] == [f"site@main:docs/{name}"]


def commit_with_subject(world, subject):
    """An empty commit upstream whose subject is these bytes: `git commit` would write UTF-8."""
    upstream = world.tmp / "upstream"
    tree, parent = git(upstream, "rev-parse", "HEAD^{tree}"), git(upstream, "rev-parse", "HEAD")
    who = f"t <t@example.com> {int(time.time())} +0000"
    raw = f"tree {tree}\nparent {parent}\nauthor {who}\ncommitter {who}\n\n".encode() + subject + b"\n"
    made = subprocess.run(["git", "hash-object", "-t", "commit", "-w", "--stdin"], cwd=upstream, input=raw,
                          capture_output=True, check=True).stdout.decode().strip()
    git(upstream, "update-ref", "refs/heads/main", made)
    git(world.tmp / "api", "fetch", "-q")


@pytest.mark.parametrize("name, subject, linked", [(b"ca\rf\xe9.md", b"Fix ca\rf\xe9 page", ["Fix ca\nf\ufffd page"]),
                                                   (b"caf\xff.md", b"Fix caf\xe9 page", [])])
def test_a_weak_link_compares_the_bytes_of_the_name(world, latin_name, name, subject, linked):
    """Two bytes that are not UTF-8 are printed as the same character, and `\\r` as a line break."""
    write_named(world.docs, os.fsdecode(name), "No section.\n")
    commit_with_subject(world, subject)
    code, out, err = world()
    assert (code, err) == (0, "")
    assert linked == [c["subject"] for doc in out["docs"] if os.fsencode(doc["doc"]).endswith(name)
                      for c in doc["commits"]]


def test_a_printed_commit_has_only_the_fields_of_the_report(world):
    """The subject as git holds it is for the weak link alone."""
    code, out, err = world()
    assert (code, err) == (0, "")
    fields = {"repo", "sha", "date", "subject", "files"}
    assert out["undocumented"] and out["docs"]
    assert all(commit.keys() == fields for commit in out["undocumented"])
    assert all(commit.keys() == fields for doc in out["docs"] for commit in doc["commits"])


@pytest.mark.parametrize("where", ["disk", "repo"])
def test_a_doc_whose_name_is_not_utf8_gets_its_weak_link(world, latin_name, where):
    settings = None
    if where == "disk":
        write_named(world.docs, latin_name, "No section.\n")
    else:
        settings = docs_at_ref(world, latin_name, "No section.\n")
    commit_with_subject(world, b"Fix caf\xe9 page")
    code, out, err = world(settings=settings)
    assert (code, err) == (0, "")
    [doc] = [doc for doc in out["docs"] if doc["doc"].endswith(latin_name)]
    assert doc["link"] == "weak" and [c["subject"] for c in doc["commits"]] == ["Fix caf\ufffd page"]


@pytest.mark.parametrize("environment", [{"PYTHONIOENCODING": "ascii"},
                                         {"LC_ALL": "C", "PYTHONUTF8": "0", "PYTHONCOERCECLOCALE": "0"}], ids=list)
def test_the_report_is_json_when_the_output_is_not_utf8(world, latin_name, environment, monkeypatch):
    for name, value in environment.items():
        monkeypatch.setenv(name, value)
    name = os.fsdecode("é".encode()) + latin_name
    code, out, err = world(settings=docs_at_ref(world, name, "## Source of truth\n- `app/retry/**`\n"))
    assert (code, err) == (0, "") and len(out["docs"]) == 1


@pytest.mark.parametrize("encoding", ["ascii", "latin-1", "utf-7", "utf-8"])
def test_the_report_is_utf8_whatever_the_encoding_of_the_output(world, encoding, script_command):
    """Written as Latin-1, `é` is a byte that no reader of JSON takes."""
    write_named(world.docs, os.fsdecode("café.md".encode()), "## Source of truth\n- `app/retry/**`\n")
    world()  # writes the settings
    result = subprocess.run(script_command("drift.py", "--config", world.tmp / "config.json"), capture_output=True,
                            timeout=20, env={**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": encoding})
    assert result.returncode == 0, result.stderr
    assert "café.md" in {os.path.basename(doc["doc"]) for doc in json.loads(result.stdout.decode("utf-8"))["docs"]}
    assert "café.md".encode() in result.stdout


@pytest.mark.parametrize("byte", ["\x1e", "\x1f"])
def test_a_commit_keeps_its_files_whatever_control_byte_a_name_or_subject_holds(world, byte):
    """SKILLS-80: `\\x1e` ended the commit there: `ValueError: not enough values to unpack`. The commits beside it, with
    no files and an empty subject, are told apart from it too."""
    if os.name != "posix":
        pytest.skip("Windows takes no control character in a file name")
    upstream = world.tmp / "upstream"
    commit_with_subject(world, b"")
    commit(upstream, f"app/retry/a{byte}b.py", "x\n", f"Split{byte}retry")
    commit(upstream, "app/retry/c.py", "x\n", "Next")
    commit_with_subject(world, b"Empty commit")
    code, out, err = world()
    assert (code, err) == (0, "")
    assert out["repos"][0]["commits"] == 8
    found = {c["subject"]: c["files"] for c in by_doc(out)["retry.back.md"]["commits"]}
    assert found == {"Add retry policy": ["app/retry/policy.py"], f"Split{byte}retry": [f"app/retry/a{byte}b.py"],
                     "Next": ["app/retry/c.py"]}


def test_signed_commits_are_read_when_git_is_set_to_show_signatures(world):
    """git writes the check of a signature outside the format, before the commit."""
    if not shutil.which("ssh-keygen"):
        pytest.skip("needs ssh-keygen to sign a commit")
    key, clone = world.tmp / "key", world.clone
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True)
    git(clone, "checkout", "-q", "origin/main")
    for name, value in (("gpg.format", "ssh"), ("user.signingkey", f"{key}.pub"), ("log.showSignature", "true")):
        git(clone, "config", name, value)
    for number in (1, 2):
        (clone / "app" / "retry" / f"{number}.py").write_text("x\n")
        git(clone, "add", ".")
        git(clone, "commit", "-q", "-S", "-m", f"Signed {number}")
    settings = {"version": 1, "deployed": {"repos": [{"path": str(clone), "ref": "HEAD"}]},
                "drift": {"docs": [str(world.docs)]}}
    code, out, err = world(settings=settings)
    assert (code, err) == (0, "")
    found = {c["subject"]: c["files"] for c in by_doc(out)["retry.back.md"]["commits"]}
    assert found == {"Add retry policy": ["app/retry/policy.py"], "Signed 1": ["app/retry/1.py"],
                     "Signed 2": ["app/retry/2.py"]}


def test_a_commit_that_names_a_file_that_is_not_utf8_is_printed(world, latin_name):
    """Pins what held before SKILLS-73: this name is replaced, so a glob of a doc that holds the same byte matches."""
    write_named(world.tmp / "upstream" / "app" / "retry", latin_name, "x\n")
    git(world.tmp / "upstream", "add", ".")
    git(world.tmp / "upstream", "commit", "-q", "-m", "Add a note")
    git(world.tmp / "api", "fetch", "-q")
    code, out, err = world()
    assert (code, err) == (0, "")
    assert [["app/retry/caf\ufffd.md"]] == [c["files"] for doc in out["docs"] if doc["doc"].endswith("retry.back.md")
               for c in doc["commits"] if c["subject"] == "Add a note"]


def test_a_commit_written_before_the_period_but_merged_in_it_is_reported(world):
    """#138: `--since` filtered by commit date, so an old commit merged today was left out."""
    upstream = world.tmp / "upstream"
    old = date.fromordinal(date.today().toordinal() - 30).isoformat() + "T12:00:00"
    dated = {**GIT_ENV, "GIT_AUTHOR_DATE": old, "GIT_COMMITTER_DATE": old}
    subprocess.run(["git", "commit", "-q", "--allow-empty", "-m", "Base before the period"], cwd=upstream,
                   check=True, env=dated)  # main's tip at the start of the period
    git(upstream, "checkout", "-q", "-b", "develop")
    (upstream / "app" / "retry" / "old.py").write_text("x\n")
    git(upstream, "add", ".")
    subprocess.run(["git", "commit", "-q", "-m", "Old retry change"], cwd=upstream, check=True, env=dated)
    git(upstream, "checkout", "-q", "main")
    git(upstream, "merge", "-q", "--no-ff", "-m", "Merge develop", "develop")
    git(world.clone, "fetch", "-q")
    out = world("--days", "7")[1]
    subjects = [c["subject"] for c in by_doc(out)["retry.back.md"]["commits"]]
    assert "Old retry change" in subjects
    assert "Add retry policy" not in subjects  # reached main before the period


def test_a_commit_at_midnight_is_not_taken_for_the_tip_at_the_start_of_the_period(world):
    """Review of #138 (passes on main too, whose date filter keeps it): `--before=<since> 00:00:00` took that commit
    for the tip at the start, so it was left out."""
    upstream = world.tmp / "upstream"
    old = date.fromordinal(date.today().toordinal() - 3).isoformat() + "T12:00:00"
    subprocess.run(["git", "commit", "-q", "--allow-empty", "-m", "Base before the period"], cwd=upstream,
                   check=True, env={**GIT_ENV, "GIT_AUTHOR_DATE": old, "GIT_COMMITTER_DATE": old})
    midnight = f"{date.today().isoformat()}T00:00:00"
    (upstream / "app" / "retry" / "midnight.py").write_text("x\n")
    git(upstream, "add", ".")
    subprocess.run(["git", "commit", "-q", "-m", "Midnight retry change"], cwd=upstream, check=True,
                   env={**GIT_ENV, "GIT_AUTHOR_DATE": midnight, "GIT_COMMITTER_DATE": midnight})
    git(world.clone, "fetch", "-q")
    out = world("--since", date.today().isoformat())[1]
    assert "Midnight retry change" in [c["subject"] for c in by_doc(out)["retry.back.md"]["commits"]]


def test_an_old_commit_merged_at_midnight_of_the_first_day_is_in_the_period(world):
    """#138 at the boundary: main's date filter drops the old commit, and a tip taken at midnight itself dropped it."""
    upstream = world.tmp / "upstream"
    old = date.fromordinal(date.today().toordinal() - 30).isoformat() + "T12:00:00"
    dated = {**GIT_ENV, "GIT_AUTHOR_DATE": old, "GIT_COMMITTER_DATE": old}
    subprocess.run(["git", "commit", "-q", "--allow-empty", "-m", "Base before the period"], cwd=upstream,
                   check=True, env=dated)
    git(upstream, "checkout", "-q", "-b", "develop")
    (upstream / "app" / "retry" / "old.py").write_text("x\n")
    git(upstream, "add", ".")
    subprocess.run(["git", "commit", "-q", "-m", "Old retry change"], cwd=upstream, check=True, env=dated)
    git(upstream, "checkout", "-q", "main")
    midnight = f"{date.today().isoformat()}T00:00:00"
    subprocess.run(["git", "merge", "-q", "--no-ff", "-m", "Merge at midnight", "develop"], cwd=upstream, check=True,
                   env={**GIT_ENV, "GIT_AUTHOR_DATE": midnight, "GIT_COMMITTER_DATE": midnight})
    git(world.clone, "fetch", "-q")
    out = world("--since", date.today().isoformat())[1]
    assert "Old retry change" in [c["subject"] for c in by_doc(out)["retry.back.md"]["commits"]]


@pytest.mark.parametrize("depth", [3, 4, 5, 6])
def test_a_shallow_clone_does_not_report_a_released_ancestor(world, depth):
    """Second review of #138: past the clone's depth no tip at the start is found, and a commit released long before
    came back as a change of the period. Passes on main, whose date filter this falls back to in a shallow clone."""
    upstream = world.tmp / "upstream2"
    upstream.mkdir()
    git(upstream, "init", "-q", "-b", "main")
    old = lambda days: {**GIT_ENV, **dict.fromkeys(("GIT_AUTHOR_DATE", "GIT_COMMITTER_DATE"),
                                                  date.fromordinal(date.today().toordinal() - days).isoformat()
                                                  + "T12:00:00")}
    (upstream / "app" / "retry").mkdir(parents=True)
    (upstream / "app" / "retry" / "x.py").write_text("x\n")
    git(upstream, "add", ".")
    subprocess.run(["git", "commit", "-q", "-m", "Released retry change"], cwd=upstream, check=True, env=old(40))
    git(upstream, "checkout", "-q", "-b", "feature")
    (upstream / "notes.txt").write_text("f\n")
    git(upstream, "add", ".")
    subprocess.run(["git", "commit", "-q", "-m", "Feature notes"], cwd=upstream, check=True, env=old(30))
    git(upstream, "checkout", "-q", "main")
    for n in range(6):
        commit(upstream, "log.txt", f"{n}\n", f"Recent {n}")
    git(upstream, "merge", "-q", "--no-ff", "-m", "Merge feature", "feature")
    shallow = world.tmp / "shallow" / "api"
    git(world.tmp, "clone", "-q", f"--depth={depth}", f"file://{upstream}", str(shallow))
    settings = {"version": 1, "deployed": {"repos": [{"path": str(shallow), "ref": "origin/main"}]},
                "drift": {"docs": [str(world.docs)]}}
    code, out, err = world("--days", "7", settings=settings)
    assert code == 0, err
    subjects = [c["subject"] for c in out["undocumented"]] + [c["subject"] for d in out["docs"] for c in d["commits"]]
    assert "Released retry change" not in subjects and "Recent 5" in subjects


@pytest.mark.parametrize("since", ["1970-01-01", "0001-01-01"])
def test_the_earliest_dates_mean_the_whole_history(world, since):
    """Second review of #138: 1970-01-01 gave git a date in 1969 and lost the history; 0001-01-01 was an
    OverflowError. Passes on main, whose date filter has neither: it guards an intermediate version of this branch."""
    code, out, err = world("--since", since)
    assert (code, "Traceback" in err) == (0, False), err
    assert out["repos"][0]["commits"] == 4


@pytest.mark.skipif(not os.path.exists("/usr/share/zoneinfo/America/Santiago"), reason="needs the time zone files")
@pytest.mark.parametrize("zone, since, commits, reported", [
    # the last hour of 4 April comes twice there: the second one is still before midnight
    ("America/Santiago", "2026-04-05", [("last-hour", "2026-04-04T23:30:00-04:00"),
                                        ("midnight", "2026-04-05T00:00:00-04:00")], ["midnight"]),
    ("America/Nuuk", "2026-03-29", [("first-hour", "2026-03-29T00:30:00-01:00")], ["first-hour"]),
])
def test_the_period_starts_at_local_midnight_across_a_clock_change(world, monkeypatch, zone, since, commits,
                                                                    reported):
    """Third review of #138: the second before midnight is not 23:59:59 of the day before on the day a clock changes.
    Passes on main, whose date filter git reads at local midnight: it guards an intermediate version of this branch."""
    monkeypatch.setenv("TZ", zone)
    upstream = world.tmp / "upstream"
    base = "2026-03-01T12:00:00+00:00"
    subprocess.run(["git", "commit", "-q", "--allow-empty", "-m", "Base"], cwd=upstream, check=True,
                   env={**GIT_ENV, "GIT_AUTHOR_DATE": base, "GIT_COMMITTER_DATE": base})
    for name, when in commits:
        (upstream / "app" / "retry" / f"{name}.py").write_text("x\n")
        git(upstream, "add", ".")
        subprocess.run(["git", "commit", "-q", "-m", name], cwd=upstream, check=True,
                       env={**GIT_ENV, "GIT_AUTHOR_DATE": when, "GIT_COMMITTER_DATE": when})
    git(world.clone, "fetch", "-q")
    out = world("--since", since)[1]
    names = {name for name, _ in commits}
    assert [c["subject"] for c in by_doc(out)["retry.back.md"]["commits"] if c["subject"] in names] == reported
