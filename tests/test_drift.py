import json
import os
import subprocess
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
