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

    def run(*args, settings=None):
        cfg = settings or {"version": 1,
                           "deployed": {"repos": [{"path": str(clone), "ref": "origin/main"}]},
                           "drift": {"docs": [str(docs)]}}
        config = tmp_path / "config.json"
        config.write_text(json.dumps(cfg), encoding="utf-8")
        result = run_script("drift.py", "--config", config, *args)
        return result.returncode, json.loads(result.stdout) if result.stdout.strip() else None, result.stderr

    run.docs = docs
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
