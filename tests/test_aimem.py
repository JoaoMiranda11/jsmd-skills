import json
import os
import subprocess
import threading
from types import SimpleNamespace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

INDEX = "jsmd/INDEX.md"


class FakeAiMemory:
    """Just enough of the ai-memory MCP surface: a scope that exists only after a single-page write, pages with
    versions and preconditions, atomic batches, and feedback."""

    def __init__(self):
        self.pages, self.feedback, self.calls, self.version = {}, [], [], 0
        self.scope_exists, self.before_batch, self.fail_tool = False, None, None

    def need_scope(self):
        if not self.scope_exists:
            raise RpcFail("workspace 'default' not found")

    def check(self, path, args):
        current = self.pages.get(path)
        if (args.get("create_only") and current) or (
                "expected_page_id" in args and (not current or current["page_id"] != args["expected_page_id"])):
            raise Precondition(path, current and current["page_id"])

    def put(self, args):
        self.version += 1
        front = {k: args[k] for k in ("kind", "tags", "source_files", "title") if k in args}
        self.pages[args["path"]] = {"path": args["path"], "page_id": f"v{self.version}", "title": args.get("title"),
                                    "body": args["body"], "frontmatter": front}
        return {"page_id": f"v{self.version}", "path": args["path"]}

    def handle(self, tool, args):
        self.calls.append((tool, args))
        if tool == self.fail_tool:
            raise RpcFail("admission webhook rejected the write", code=-32603)
        path = args.get("path")
        if tool == "memory_write_page":
            self.check(path, args)
            self.scope_exists = True
            return self.put(args)
        if tool == "memory_write_pages_batch":
            self.need_scope()
            if self.before_batch:
                self.before_batch(), setattr(self, "before_batch", None)
            for page in args["pages"]:
                self.check(page["path"], page)
            return {"pages": [self.put(page) for page in args["pages"]]}
        if tool == "memory_read_page":
            self.need_scope()
            if path not in self.pages:
                raise RpcFail(f"page {path} not found in resolved scope default/proj")
            return self.pages[path]
        if tool == "memory_query":
            self.need_scope()
            return {"hits": [{"path": p["path"], "title": p["title"], "snippet": p["body"]}
                             for p in self.pages.values() if args["query"] in p["body"]]}
        if tool == "memory_feedback":
            self.feedback.append(args)
            return {"ok": True}
        raise RpcFail(f"unknown tool {tool}")


class RpcFail(Exception):
    def __init__(self, message, code=-32602):
        super().__init__(message)
        self.error = {"code": code, "message": message}


class Precondition(RpcFail):
    def __init__(self, path, current):
        super().__init__("precondition failed", code=-32600)
        self.error["data"] = {"reason": "precondition_failed", "path": path, "current_page_id": current}


@pytest.fixture
def server():
    fake = FakeAiMemory()

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            params = request["params"]
            try:
                out = fake.handle(params["name"], params["arguments"])
                reply = {"result": {"content": [{"type": "text", "text": json.dumps(out)}], "isError": False}}
            except RpcFail as error:
                reply = {"error": error.error}
            body = json.dumps({"jsonrpc": "2.0", "id": request["id"], **reply}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    fake.url = f"http://127.0.0.1:{httpd.server_address[1]}"
    yield fake
    httpd.shutdown()


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "proj"
    root.mkdir()

    def git(*args):
        done = subprocess.run(["git", *args], cwd=root, capture_output=True, encoding="utf-8", check=True)
        return done.stdout.strip()

    git("init", "-q")
    git("config", "user.email", "t@example.com")
    git("config", "user.name", "t")
    for name in ("a.py", "b.py"):
        (root / name).write_text("one\n")
    git("add", ".")
    git("commit", "-qm", "first")
    return SimpleNamespace(path=root, git=git, head=git("rev-parse", "HEAD"))


@pytest.fixture
def aimem(script_command, server, repo, tmp_path):
    def run(*args, settings=None, cwd=None):
        cfg = tmp_path / "config.json"
        memory = {"backend": "ai-memory", "url": server.url} if settings is None else settings
        cfg.write_text(json.dumps({"version": 1, "memory": memory}))
        result = subprocess.run(script_command("aimem.py", "--config", cfg, "--today", "2026-11-30", *args),
                                cwd=cwd or repo.path, capture_output=True, encoding="utf-8", timeout=10,
                                env={k: v for k, v in os.environ.items() if not k.startswith("AI_MEMORY")})
        out = json.loads(result.stdout) if result.stdout.strip() else None
        return result.returncode, out, result.stderr

    return run


def add(aimem, repo, fact="a.py prints one line.", *deps):
    deps = deps or (f"a.py@{repo.head[:7]}",)
    return aimem("add", "--fact", fact, "--subject", "a.py output", "--trust", "code", "--source", "code at a.py",
                 *[arg for dep in deps for arg in ("--depends", dep)])


def test_a_new_scope_answers_ping_and_reads_empty(aimem):
    code, out, _ = aimem("ping")
    assert code == 0 and out["scope"] == "new" and out["project"] == "proj"
    assert aimem("index")[1] == {"notes": []}
    assert aimem("search", "x")[1] == []
    code, _, err = aimem("get", "000000000000")
    assert code == 1 and "not found" in err


def test_add_creates_the_scope_and_writes_note_and_index_together(aimem, server, repo):
    code, out, _ = add(aimem, repo)
    assert code == 0 and len(out["id"]) == 12 and out["path"] == f"jsmd/{out['id']}.md"
    page = server.pages[out["path"]]
    assert page["frontmatter"]["source_files"] == [{"path": "a.py", "commit": repo.head}]
    assert page["frontmatter"]["tags"] == ["jsmd", "trust-code"]
    assert page["body"].endswith("observed: 2026-11-30 · source: code at a.py · trust: code\n")
    assert aimem("index")[1]["notes"] == [f"{out['id']} · a.py output · a.py prints one line."]
    assert aimem("ping")[1]["scope"] == "exists"


def test_a_duplicate_writes_nothing(aimem, server, repo):
    add(aimem, repo)
    index_version = server.pages[INDEX]["page_id"]
    code, _, err = add(aimem, repo)
    assert code == 1 and "already exists" in err
    assert server.pages[INDEX]["page_id"] == index_version


def test_surrounding_whitespace_does_not_change_the_id(aimem, repo):
    _, added, _ = add(aimem, repo, "a.py prints one line.")
    code, _, err = add(aimem, repo, "  a.py prints one line.\n")
    assert code == 1 and "already exists" in err and added["id"] in err


def test_a_concurrent_index_change_is_retried_not_lost(aimem, server, repo):
    add(aimem, repo)
    other = "0123456789ab · other · written by another session"
    server.before_batch = lambda: server.put({"path": INDEX, "title": "i",
                                              "body": server.pages[INDEX]["body"] + other + "\n"})
    code, out, _ = add(aimem, repo, "b.py prints one line.")
    assert code == 0
    notes = aimem("index")[1]["notes"]
    assert other in notes and any(line.startswith(out["id"]) for line in notes) and len(notes) == 3


def test_get_round_trips_the_note(aimem, repo):
    _, added, _ = add(aimem, repo)
    code, note, _ = aimem("get", added["id"])
    assert code == 0
    assert (note["fact"], note["trust"], note["status"]) == ("a.py prints one line.", "code", "active")
    assert note["depends_on"] == [f"a.py@{repo.head}"]


def test_check_flags_only_real_changes(aimem, server, repo):
    _, added, _ = add(aimem, repo)
    assert aimem("check", added["id"])[1] == {"id": added["id"], "stale": False, "changed": [], "unknown": []}
    assert server.feedback == []
    (repo.path / "a.py").write_text("two\n")
    repo.git("commit", "-qam", "second")
    code, out, _ = aimem("check", added["id"])
    assert code == 0 and out["stale"] is True and "second" in out["changed"][0]["commits"][0]
    assert server.feedback[0]["signal"] == "stale"


def test_check_records_nothing_for_a_commit_missing_from_the_checkout(aimem, server, repo):
    _, added, _ = add(aimem, repo)
    page = server.pages[added["path"]]
    page["frontmatter"]["source_files"] = [{"path": "a.py", "commit": "f" * 40}]
    code, out, _ = aimem("check", added["id"])
    assert code == 0 and out["stale"] is False and out["unknown"] == ["a.py@ffffffffffff"]
    assert server.feedback == []


def test_check_outside_a_repository_is_refused(aimem, server, repo, tmp_path):
    _, added, _ = add(aimem, repo)
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    settings = {"backend": "ai-memory", "url": server.url, "project": "proj"}
    code, _, err = aimem("check", added["id"], settings=settings, cwd=outside)
    assert code == 1 and "inside the repository" in err and server.feedback == []


def test_update_keeps_the_id_and_merges_dependencies(aimem, server, repo):
    _, added, _ = add(aimem, repo, "a.py prints one line.", f"a.py@{repo.head[:7]}", f"b.py@{repo.head[:7]}")
    (repo.path / "a.py").write_text("two\n")
    repo.git("commit", "-qam", "second")
    new = repo.git("rev-parse", "HEAD")
    code, out, _ = aimem("update", added["id"], "--fact", "a.py prints two.", "--depends", f"a.py@{new[:7]}")
    assert code == 0 and out["id"] == added["id"]
    note = aimem("get", added["id"])[1]
    assert note["fact"] == "a.py prints two." and note["depends_on"] == [f"b.py@{repo.head}", f"a.py@{new}"]
    assert aimem("index")[1]["notes"] == [f"{added['id']} · a.py output · a.py prints two."]
    batch = [args for tool, args in server.calls if tool == "memory_write_pages_batch"][-1]
    assert batch["pages"][0]["expected_page_id"] == "v2"


def test_update_drops_a_dependency_only_when_asked(aimem, repo):
    _, added, _ = add(aimem, repo, "a.py prints one line.", f"a.py@{repo.head[:7]}", f"b.py@{repo.head[:7]}")
    assert aimem("update", added["id"], "--drop", "b.py")[0] == 0
    assert aimem("get", added["id"])[1]["depends_on"] == [f"a.py@{repo.head}"]
    code, _, err = aimem("update", added["id"], "--drop", "c.py")
    assert code == 1 and "not a dependency" in err


def test_revoke_keeps_the_note_and_refuses_twice(aimem, server, repo):
    _, added, _ = add(aimem, repo)
    assert aimem("revoke", added["id"], "--reason", "a.py was rewritten")[0] == 0
    note = aimem("get", added["id"])[1]
    assert note["status"] == "revoked" and note["revocations"] == ["revoked: 2026-11-30 · a.py was rewritten"]
    assert aimem("index")[1]["notes"][0].endswith(" · revoked")
    code, _, err = aimem("revoke", added["id"], "--reason", "again")
    assert code == 1 and "already revoked" in err


def test_search_skips_the_index_page(aimem, repo):
    _, added, _ = add(aimem, repo)
    assert [hit["id"] for hit in aimem("search", "prints")[1]] == [added["id"]]


def test_a_server_refusal_is_not_reported_as_unavailable(aimem, server, repo):
    server.fail_tool = "memory_write_pages_batch"
    add(aimem, repo)
    code, _, err = add(aimem, repo, "b.py prints one line.")
    assert code == 1 and "admission webhook" in err


def test_bad_dependency_is_refused(aimem):
    code, _, err = aimem("add", "--fact", "x", "--subject", "x", "--trust", "code", "--source", "x",
                         "--depends", "a.py@HEAD")
    assert code == 1 and "path/to/file@sha" in err
    code, _, err = aimem("add", "--fact", "x", "--subject", "x", "--trust", "code", "--source", "x",
                         "--depends", "a.py@deadbeef")
    assert code == 1 and "not in this repository" in err


def test_unavailable_when_backend_is_files_or_server_is_down(aimem):
    code, _, err = aimem("ping", settings={"backend": "files"})
    assert code == 3 and ".memory/" in err
    code, _, err = aimem("ping", settings={"backend": "ai-memory", "url": "http://127.0.0.1:9"})
    assert code == 3 and "unreachable" in err


@pytest.mark.parametrize("contents", ["{broken", '{"version": 2, "memory": {"backend": "files"}}'])
def test_invalid_settings_point_to_config_check(run_script, tmp_path, contents):
    path = tmp_path / "settings.json"
    path.write_text(contents, encoding="utf-8")
    result = run_script("aimem.py", "--config", path, "ping")
    assert result.returncode == 3 and str(path) in result.stderr and "config.py check" in result.stderr
    assert "use .memory/ files" not in result.stderr


def test_missing_settings_keep_the_files_backend_message(run_script, tmp_path):
    result = run_script("aimem.py", "--config", tmp_path / "missing.json", "ping")
    assert result.returncode == 3 and "use .memory/ files" in result.stderr


def test_check_from_a_subfolder_and_a_path_with_spaces(aimem, server, repo):
    (repo.path / "docs").mkdir()
    (repo.path / "docs" / "my guide.md").write_text("one\n")
    repo.git("add", ".")
    repo.git("commit", "-qm", "guide")
    head = repo.git("rev-parse", "HEAD")
    code, added, err = add(aimem, repo, "The guide has one line.", f"docs/my guide.md@{head[:7]}")
    assert code == 0, err
    (repo.path / "docs" / "my guide.md").write_text("two\n")
    repo.git("commit", "-qam", "guide two")
    code, out, _ = aimem("check", added["id"], cwd=repo.path / "docs")
    assert code == 0 and out["stale"] is True
