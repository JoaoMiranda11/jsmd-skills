import json
import os
import subprocess
import threading
from types import SimpleNamespace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest


class FakeAiMemory:
    """Just enough of the ai-memory MCP surface: pages with versions, preconditions, and feedback."""

    def __init__(self):
        self.pages, self.feedback, self.calls, self.version = {}, [], [], 0

    def handle(self, tool, args):
        self.calls.append((tool, args))
        path = args.get("path")
        if tool == "memory_status":
            return {"pages": len(self.pages)}
        if tool == "memory_write_page":
            current = self.pages.get(path)
            if (args.get("create_only") and current) or (
                    "expected_page_id" in args and (not current or current["page_id"] != args["expected_page_id"])):
                raise Precondition(path, current and current["page_id"])
            self.version += 1
            front = {k: args[k] for k in ("kind", "tags", "source_files", "title") if k in args}
            self.pages[path] = {"path": path, "page_id": f"v{self.version}", "title": args.get("title"),
                                "body": args["body"], "frontmatter": front}
            return {"page_id": f"v{self.version}", "path": path}
        if tool == "memory_read_page":
            if path not in self.pages:
                raise LookupError(f"page {path} not found in resolved scope")
            return self.pages[path]
        if tool == "memory_recent":
            return {"hits": [{"path": p["path"], "title": p["title"]} for p in self.pages.values()]}
        if tool == "memory_query":
            return {"hits": [{"path": p["path"], "title": p["title"], "snippet": p["body"]}
                             for p in self.pages.values() if args["query"] in p["body"]]}
        if tool == "memory_feedback":
            self.feedback.append(args)
            return {"ok": True}
        raise LookupError(f"unknown tool {tool}")


class Precondition(Exception):
    def __init__(self, path, current):
        self.data = {"reason": "precondition_failed", "path": path, "current_page_id": current}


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
            except Precondition as error:
                reply = {"error": {"code": -32600, "message": "precondition failed", "data": error.data}}
            except LookupError as error:
                reply = {"error": {"code": -32602, "message": str(error)}}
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
        return subprocess.run(["git", *args], cwd=root, capture_output=True, encoding="utf-8", check=True).stdout.strip()

    git("init", "-q")
    git("config", "user.email", "t@example.com")
    git("config", "user.name", "t")
    (root / "a.py").write_text("one\n")
    git("add", ".")
    git("commit", "-qm", "first")
    return SimpleNamespace(path=root, git=git)


@pytest.fixture
def aimem(script_command, server, repo, tmp_path):
    def run(*args, settings=None):
        cfg = tmp_path / "config.json"
        memory = {"backend": "ai-memory", "url": server.url} if settings is None else settings
        cfg.write_text(json.dumps({"version": 1, "memory": memory}))
        result = subprocess.run(script_command("aimem.py", "--config", cfg, "--today", "2026-11-30", *args),
                                cwd=repo.path, capture_output=True, encoding="utf-8", timeout=10,
                                env={k: v for k, v in os.environ.items() if not k.startswith("AI_MEMORY")})
        out = json.loads(result.stdout) if result.stdout.strip() else None
        return result.returncode, out, result.stderr

    return run


def add(aimem, sha, fact="a.py prints one line."):
    return aimem("add", "--fact", fact, "--subject", "a.py output", "--trust", "code",
                 "--source", "code at a.py", "--depends", f"a.py@{sha[:7]}")


def test_add_derives_id_and_refuses_a_duplicate(aimem, server, repo):
    sha = repo.git("rev-parse", "HEAD")
    code, out, _ = add(aimem, sha)
    assert code == 0 and len(out["id"]) == 12 and out["path"] == f"jsmd/{out['id']}.md"
    page = server.pages[out["path"]]
    assert page["frontmatter"]["source_files"] == [{"path": "a.py", "commit": sha}]
    assert page["frontmatter"]["tags"] == ["jsmd", "trust-code"]
    assert page["body"].endswith("observed: 2026-11-30 · source: code at a.py · trust: code\n")
    code, _, err = add(aimem, sha)
    assert code == 1 and "already exists" in err


def test_get_round_trips_the_note(aimem, repo):
    sha = repo.git("rev-parse", "HEAD")
    _, added, _ = add(aimem, sha)
    code, note, _ = aimem("get", added["id"])
    assert code == 0
    assert (note["fact"], note["trust"], note["status"]) == ("a.py prints one line.", "code", "active")
    assert note["depends_on"] == [f"a.py@{sha}"]


def test_check_flags_a_changed_dependency_as_stale(aimem, server, repo):
    _, added, _ = add(aimem, repo.git("rev-parse", "HEAD"))
    assert aimem("check", added["id"])[1]["stale"] is False and server.feedback == []
    (repo.path / "a.py").write_text("two\n")
    repo.git("commit", "-qam", "second")
    code, out, _ = aimem("check", added["id"])
    assert code == 0 and out["stale"] is True and "second" in out["changed"][0]["commits"][0]
    assert server.feedback[0]["signal"] == "stale"


def test_update_keeps_the_id_and_refuses_a_concurrent_change(aimem, server, repo):
    _, added, _ = add(aimem, repo.git("rev-parse", "HEAD"))
    code, out, _ = aimem("update", added["id"], "--fact", "a.py prints two lines.")
    assert code == 0 and out["id"] == added["id"]
    assert aimem("get", added["id"])[1]["fact"] == "a.py prints two lines."
    writes = [args for tool, args in server.calls if tool == "memory_write_page"]
    assert writes[-1]["expected_page_id"] == "v1"


def test_revoke_keeps_the_note_and_refuses_twice(aimem, server, repo):
    _, added, _ = add(aimem, repo.git("rev-parse", "HEAD"))
    assert aimem("revoke", added["id"], "--reason", "a.py was rewritten")[0] == 0
    note = aimem("get", added["id"])[1]
    assert note["status"] == "revoked" and note["revocations"] == ["revoked: 2026-11-30 · a.py was rewritten"]
    assert "revoked" in server.pages[f"jsmd/{added['id']}.md"]["frontmatter"]["tags"]
    code, _, err = aimem("revoke", added["id"], "--reason", "again")
    assert code == 1 and "already revoked" in err


def test_index_and_search_keep_only_jsmd_notes(aimem, server, repo):
    _, added, _ = add(aimem, repo.git("rev-parse", "HEAD"))
    server.pages["sessions/s1.md"] = {"path": "sessions/s1.md", "title": "a session", "body": "a.py", "frontmatter": {}}
    assert aimem("index")[1]["notes"] == [{"id": added["id"], "subject": "a.py output"}]
    assert [hit["id"] for hit in aimem("search", "prints")[1]] == [added["id"]]


def test_bad_dependency_and_missing_note_are_refused(aimem, repo):
    code, _, err = aimem("add", "--fact", "x", "--subject", "x", "--trust", "code", "--source", "x",
                         "--depends", "a.py@HEAD")
    assert code == 1 and "path/to/file@sha" in err
    code, _, err = aimem("add", "--fact", "x", "--subject", "x", "--trust", "code", "--source", "x",
                         "--depends", "a.py@deadbeef")
    assert code == 1 and "not in this repository" in err
    code, _, err = aimem("get", "000000000000")
    assert code == 1 and "not found" in err


def test_unavailable_when_backend_is_files_or_server_is_down(aimem):
    code, _, err = aimem("ping", settings={"backend": "files"})
    assert code == 3 and ".memory/" in err
    code, _, err = aimem("ping", settings={"backend": "ai-memory", "url": "http://127.0.0.1:9"})
    assert code == 3 and "unreachable" in err


def test_ping_reports_scope(aimem, server, repo):
    code, out, _ = aimem("ping")
    assert code == 0 and out == {"backend": "ai-memory", "url": server.url, "workspace": "default",
                                 "project": "proj", "reachable": True}
