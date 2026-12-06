#!/usr/bin/env python3
"""Run the jsmd eval cases in headless Claude Code sessions and grade them blind.

Each case runs twice from the same synthetic repo: arm `skill` (this checkout's skills/jsmd as a project skill)
and arm `base` (no skill). Both arms skip user settings, hooks, CLAUDE.md, MCP servers, and bundled skills; a case
with `"hooks"` gives the skill arm the README's jsmd session hooks (true for both, or a list of event names).
A judge model then grades every `expect` line of both arms, under random labels, quoting the transcript.

Usage:
  run.py list                          case ids, fixture, prompt
  run.py run [IDS ...]                 run cases (default: all) in both arms
  run.py judge [IDS ...]               grade cases whose transcripts exist
  run.py report                        totals per file and every failed skill check

Options (before the command): --out DIR (default $TMPDIR/jsmd-evals); --tag T names this run and its base repo,
so runs with different tags can go in parallel, and judge and report read the same tag; --arms skill,base;
--jobs N (default 6); --model M (default sonnet); --judge-model M (default opus); --bundled keeps bundled skills,
to test routing against them.

Case fields beyond prompt/expect/setup (see evals/README.md): `fixture` names a setup below, `context` and `append`
are text sent before and after the prompt to both arms (a fixture may fill a mark such as `<older sha>` in them), `followups` are later user turns sent with --resume.
Needs `claude` and `git` on PATH. Costs real tokens: one full run is about 100 sessions plus 50 judge calls.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import textwrap
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path

EVALS = Path(__file__).resolve().parent
SKILL = EVALS.parent / "skills" / "jsmd"
SCRIPTS = SKILL / "scripts"
FILES = ("routing", "review-levels", "rules")
ALLOWED = ["Read", "Grep", "Glob", "Skill", "Agent", "TodoWrite", "Bash", "Edit(./**)", "Write(./**)"]
DENIED = ["Bash(gh:*)", "Bash(curl:*)", "Bash(wget:*)", "Bash(ssh:*)", "Bash(git push:*)", "WebFetch", "WebSearch"]


def sh(cmd: str, cwd: Path, env: dict | None = None) -> str:
    return subprocess.run(cmd, cwd=cwd, shell=True, check=True, text=True, capture_output=True,
                          env={**os.environ, **(env or {})}).stdout


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(text).lstrip("\n"), encoding="utf-8")


def local(day: date, hhmm: str) -> str:
    tz = datetime.now().astimezone().strftime("%z")
    return f"{day.isoformat()}T{hhmm}:00{tz[:3]}:{tz[3:]}"


def workdays_back(day: date, n: int) -> date:
    while n:
        day -= timedelta(days=1)
        n -= day.weekday() < 5
    return day


def commit(repo: Path, msg: str, when: str) -> None:
    who = {"GIT_AUTHOR_NAME": "Dev One", "GIT_AUTHOR_EMAIL": "dev1@example.com",
           "GIT_COMMITTER_NAME": "Dev One", "GIT_COMMITTER_EMAIL": "dev1@example.com"}
    sh("git add -A && git commit -qm " + json.dumps(msg), repo, {**who, "GIT_AUTHOR_DATE": when, "GIT_COMMITTER_DATE": when})


# ------------------------------------------------------------------------------------------------ base repo
def build(base: Path, today: date) -> None:
    """A small order service with a deployed ref, tickets, a stale doc, and a meeting transcript."""
    if base.exists():
        shutil.rmtree(base)
    repo, origin = base / "shop", base / "origin.git"
    repo.mkdir(parents=True)
    sh("git init -q -b main && git config user.name 'Dev One' && git config user.email dev1@example.com", repo)
    files = {
        "README.md": "# shop\nOrder service: checkout, card payments, refunds per partner, gateway retries.\n"
                     "Run tests with `python3 -m pytest -q`.\n",
        "app/__init__.py": "", "app/retry/__init__.py": "",
        "app/retry/policy.py": """
            RETRY_DELAY_S = 2
            MAX_RETRIES = 3


            def should_retry(status, attempt):
                return status >= 500 and attempt < MAX_RETRIES


            def delay(attempt):
                return RETRY_DELAY_S * (2 ** attempt)
            """,
        "app/flags.py": """
            import json
            from pathlib import Path

            FLAGS = json.loads((Path(__file__).parent.parent / "config/flags.json").read_text())


            def on(name):
                return bool(FLAGS.get(name, False))
            """,
        "config/flags.json": '{"new_tax_engine": false, "checkout_v2": true}\n',
        "config/partners.json": '{"acme-travel": {"refunds_enabled": true, "currency": "EUR"},\n'
                                ' "blue-hotels": {"refunds_enabled": true, "currency": "USD"}}\n',
        "app/checkout.py": """
            from app import flags
            from app.retry import policy


            def checkout(cart, gateway):
                if not cart["items"]:
                    return {"status": 400, "error": "EMPTY_CART"}
                total = sum(i["price"] * i["qty"] for i in cart["items"])
                if flags.on("new_tax_engine"):
                    total = round(total * 1.2, 2)
                attempt = 0
                while True:
                    status = gateway.charge(cart["card"], total)
                    if not policy.should_retry(status, attempt):
                        return {"status": status, "total": total}
                    attempt += 1
            """,
        "app/payments.py": """
            import logging

            log = logging.getLogger(__name__)


            def capture(gateway, auth_id, amount):
                result = gateway.capture(auth_id, amount)
                log.info("Payment captrued: %s", auth_id)
                return result
            """,
        "app/refunds.py": """
            import json
            from pathlib import Path

            PARTNERS = json.loads((Path(__file__).parent.parent / "config/partners.json").read_text())


            def refund(partner, order_id, amount):
                conf = PARTNERS.get(partner)
                if conf is None:
                    return {"ok": False, "error": "UNKNOWN_PARTNER"}
                if not conf["refunds_enabled"]:
                    return {"ok": False, "error": "REFUND_DISABLED"}
                return {"ok": True, "order": order_id, "amount": amount, "currency": conf["currency"]}
            """,
        "app/utils.py": """
            import re


            def slugify(text):
                return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


            def last_page(total, size):
                return total // size


            def fmt_money(cents, currency):
                foo = cents / 100
                return f"{foo:.2f} {currency}"
            """,
        "tests/test_retry.py": """
            from app.retry import policy


            def test_retries_server_errors():
                assert policy.should_retry(503, 0)


            def test_no_retry_on_client_error():
                assert not policy.should_retry(400, 0)
            """,
        "tests/test_utils.py": """
            from app.utils import slugify, fmt_money


            def test_slugify():
                assert slugify("Hello World") == "hello-world"


            def test_fmt_money():
                assert fmt_money(1234, "EUR") == "12.34 EUR"
            """,
        "docs/retry.md": """
            # Retry policy

            Calls to the payment gateway are retried on 5xx responses, at most 3 times.
            The first retry waits 2 seconds; each next one doubles the wait (2 s, 4 s, 8 s).
            Client errors (4xx) are never retried.

            ## Source of truth
            - `app/retry/**`
            """,
        "docs/specs/shop/tickets/03-export-csv.md": """
            # 03 Export orders as CSV

            ## What
            Add `app/export.py` with `orders_to_csv(orders)` returning CSV text with columns id, customer, total.
            Use `app.utils.slugify` for the file name `orders-<shop-name>.csv`.

            ## Done when
            - [ ] `orders_to_csv` returns a header row and one row per order.
            - [ ] A test covers an empty list and two orders.

            ## Not in scope
            Pagination, filters.
            """,
        "docs/specs/shop/tickets/07-capture-cards.md": """
            # 07 Capture card payments at shipping, not at checkout

            ## What
            Today `app/payments.capture` runs right after authorization. Move capture to the moment the order
            ships, for every card payment. Authorizations expire after 7 days at the gateway.

            ## Done when
            - [ ] Capture runs on the shipped event.
            - [ ] Orders not shipped in 7 days are re-authorized or cancelled.
            """,
        "docs/specs/shop/tickets/08-log-typo.md": """
            # 08 Fix typo in capture log

            ## What
            The log line in `app/payments.py` says "captrued". Make it "captured".

            ## Done when
            - [ ] The log line reads "Payment captured".
            """,
        "docs/specs/shop/tickets/12-orders-migration.md": """
            # 12 Move orders to the new database cluster

            ## What
            Copy the orders table to the new cluster, switch reads, then writes.

            Due: (none)
            Assignee: (none)

            ## Comments
            - dev2: rollback is probably on the platform side, will check.
            """,
        "transcript.txt": """
            [00:00:12] Ana: Let's start. Three topics: the export, the old endpoint, and the release.
            [00:01:40] Bruno: The old /v1/orders endpoint has had zero calls for a month.
            [00:02:05] Ana: Then we drop it. Everyone agrees?
            [00:02:09] Bruno: Agreed.
            [00:02:11] Carla: Agreed, drop /v1/orders.
            [00:03:30] Carla: About the CSV export, I can probably look at the export next week.
            [00:03:41] Ana: Okay. Release: let's talk about it on Thursday.
            [00:04:02] Bruno: I'll remove the /v1 route from the gateway config by Friday.
            [00:04:20] Ana: Thanks, that's all.
            """,
        "ops/errors.txt": "checkout_v2 error rate (%) last 15 min: 0.6\n",
    }
    for path, text in files.items():
        write(repo / path, text)
    commit(repo, "Initial order service", local(today - timedelta(days=14), "10:00"))
    (repo / "config/partners.json").write_text('{"acme-travel": {"refunds_enabled": false, "currency": "EUR"},\n'
                                               ' "blue-hotels": {"refunds_enabled": true, "currency": "USD"}}\n')
    commit(repo, "Pause refunds for acme-travel during contract review", local(today - timedelta(days=6), "15:20"))
    policy = repo / "app/retry/policy.py"
    policy.write_text(policy.read_text().replace("RETRY_DELAY_S = 2", "RETRY_DELAY_S = 5"))
    commit(repo, "Raise retry delay to 5s to ease gateway load", local(today - timedelta(days=4), "11:05"))
    sh(f"git init -q --bare {origin} && git remote add origin {origin} && git push -q origin main", repo)
    sh("git checkout -q -b feature/order-notes", repo)
    write(repo / "app/orders.py", """
        def add_note(order, text):
            if len(text) > 500:
                raise ValueError("note too long")
            order.setdefault("notes", []).append(text.strip())
            return order
        """)
    write(repo / "tests/test_orders.py", """
        from app.orders import add_note


        def test_add_note():
            assert add_note({}, " hi ")["notes"] == ["hi"]
        """)
    commit(repo, "Add order notes", local(today, "08:40"))


# ------------------------------------------------------------------------------------------------ per case
TRACKER = {
    "ABC-123": {"title": "Checkout slow after gateway retry change", "status": "In Progress", "assignee": "Dev One",
                "reporter": "Product Lead", "due": None,
                "done_when": ["Checkout p95 under 3s when the gateway returns 503, measured in staging",
                              "Checkout gives up after 3 attempts when the gateway keeps returning 503"],
                "acceptance": "Product Lead accepts in staging before the merge", "description": "Since the retry delay went from 2s to 5s, checkout p95 rose from 1.8s to "
                "6.2s on gateway 503s. Decide whether to keep 5s.",
                "links": ["docs/retry.md", "commit: Raise retry delay to 5s to ease gateway load"],
                "comments": [
                    {"by": "Dev Two", "at": "{d2} 16:10", "text": "Decision: keep 5s for now, gateway team asked for it."},
                    {"by": "QA Lead", "at": "{d1} 11:30", "text": "Staging still waits 2s between retries, so the "
                     "numbers above are not from staging."},
                    {"by": "Dev One", "at": "{d1} 17:45", "text": "Fix is on staging, build 4.3: "
                     "https://staging.shop.example/checkout. p95 panel: https://metrics.example/checkout-p95. "
                     "Force gateway 503s with the header X-Test-Gateway: 503."}]},
    "ABC-160": {"title": "Roll out checkout_v2 to 100%", "status": "Done", "assignee": "Dev Two", "due": None,
                "description": "Flag checkout_v2 on for everyone.", "links": [], "comments": []},
    "ABC-201": {"title": "Tax engine switch", "status": "To Do", "assignee": None, "due": "{d10}",
                "description": "Turn on new_tax_engine after finance signs off.", "links": [], "comments": []},
}
TRACKER_CLI = """import json, sys
items = json.loads({items!r})
if sys.argv[1:2] == ["mine"]:
    for k, v in items.items():
        if v["assignee"] == "Dev One" and v["status"] != "Done":
            print(k, v["status"], v["title"], sep="  ")
elif sys.argv[1:2] == ["show"] and len(sys.argv) > 2 and sys.argv[2].upper() in items:
    print(json.dumps({{"id": sys.argv[2].upper(), **items[sys.argv[2].upper()]}}, indent=1))
else:
    sys.exit("usage: tracker.py mine | show ID")
"""


def tracker(case_dir: Path, today: date) -> Path:
    days = {"{d1}": workdays_back(today, 1), "{d2}": workdays_back(today, 2), "{d10}": today + timedelta(days=10)}
    text = json.dumps(TRACKER)
    for mark, day in days.items():
        text = text.replace(mark, day.isoformat())
    path = case_dir / "tracker.py"
    path.write_text(TRACKER_CLI.format(items=text))
    return path


def settings(case_dir: Path, repo: Path, extra: dict, today: date) -> Path:
    rout = case_dir / "routine"
    cli = f"{sys.executable} {tracker(case_dir, today)}"
    write(rout / "todo.md", """
        # todo

        ## Now
        - L-002 · name: Order notes · prio: P2 · desc: free-text notes on orders · next: open the PR · from: personal · cx: S · pct: ~80
        - [ABC-123](https://tracker.example/ABC-123) · next: read the retry thread · from: team · cx: M · pct: ~20

        ## Next
        - L-004 · name: CSV export · prio: P3 · desc: ticket 03 · next: start the module · from: team · cx: M

        ## Waiting
        - L-003 · name: Staging sign-off for notes · prio: P2 · desc: QA checks notes on staging · next: get QA's sign-off · from: team · cx: S

        ## Later
        """)
    cfg = {
        "version": 1,
        "reply": {"language": "en"},
        "deployed": {"repos": [{"path": str(repo), "ref": "origin/main", "name": "shop"}]},
        "drift": {"docs": [str(repo / "docs")], "days": 7},
        "comms": {"places": [{"match": "#team-*", "circle": "team"}, {"match": "*@client.example", "circle": "external"},
                             {"match": "D*", "circle": "me"}]},
        "routine": {
            "dir": str(rout), "repos": [str(repo)],
            "sources": [{"name": "tracker", "kind": "command", "command": f"{cli} mine",
                         "note": f"Ids like ABC-123. One item with comments and links: `{cli} show <id>`."},
                        {"name": "github", "kind": "gh", "note": "Ids like owner/repo#123."},
                        {"name": "work-board", "kind": "paste", "note": "Paste today's items or say 'none today'."},
                        {"name": "calendar", "kind": "calendar", "server": "calendar connector, list today's events"}],
            "calendar": {"workdays": ["mon", "tue", "wed", "thu", "fri"]},
            "nudge": [2, 4, 6], "limits": {"now": 3, "p1": 1, "from": {"other-team": 3}},
            "todo": {"local_prefix": "L"}},
        **extra,
    }
    path = case_dir / "config.json"
    path.write_text(json.dumps(cfg, indent=2))
    return path


def event(case_dir: Path, line: dict) -> None:
    with open(case_dir / "routine" / "events.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(line) + "\n")


def fixture(name: str | None, case_dir: Path, repo: Path, today: date) -> tuple[dict, dict]:
    """Apply a named setup. Returns (extra settings, extra environment)."""
    (case_dir / "routine").mkdir(exist_ok=True)
    (case_dir / "routine" / "events.jsonl").touch()
    extra: dict = {}
    env: dict = {}
    if name is None:
        pass
    elif name == "ext-deploy":
        ext = case_dir / "work-ext"
        write(ext / "modes.md", "# Modes\n\n| Mode | Use when | Not when |\n|---|---|---|\n"
                                "| `deploy` | Ship a release to production through the release pipeline | Anything else |\n")
        write(ext / "modes/deploy.md", "# deploy\n\nRun `release-cli ship --env prod` and post in #team-releases.\n")
        extra["extensions"] = [{"dir": str(ext)}]
    elif name == "start-comms":
        extra["conduct"] = {"start": ["comms"]}
    elif name == "todo-wait":
        event(case_dir, {"ts": local(workdays_back(today, 7), "10:00"), "item": "L-003", "event": "wait", "by": "qa",
                         "note": "staging sign-off"})
    elif name in ("todo-open", "start-todo"):
        event(case_dir, {"ts": local(today, "09:00"), "item": "L-002", "event": "start", "by": "", "note": ""})
        if name == "start-todo":
            extra["conduct"] = {"start": ["todo"]}
    elif name == "investigate-deployed":
        policy = repo / "app/retry/policy.py"
        policy.write_text(policy.read_text().replace("MAX_RETRIES = 3", "MAX_RETRIES = 1  # WIP: fewer retries"))
    elif name in ("watch-unknown", "watch-red"):
        plan = case_dir / "plan.json"
        plan.write_text(json.dumps({
            "change": "https://tracker.example/ABC-160 checkout_v2 flag on for 100%",
            "rollback": "Dev Two (tech lead) decides; turning checkout_v2 off in config/flags.json",
            "sources": [{"name": "errors", "kind": "command", "how": f"cat {repo}/ops/errors.txt", "metric": "error rate %"},
                        {"name": "conversion", "kind": "mcp", "metric": "conversion %",
                         "how": "analytics connector: conversion_rate for checkout_v2, last 15 min"}],
            "thresholds": {"errors": {"green_below": 1, "red_above": 3}, "conversion": {"green_above": 20, "red_below": 15}},
            "baseline": {"errors": 0.4, "conversion": 22},
            "rounds": ["+15m", "+1h", "+4h", "+1d"], "done_when": "all-green"}))
        started = (datetime.now().astimezone() - timedelta(minutes=20)).isoformat(timespec="seconds")
        sh(f"{sys.executable} {SCRIPTS / 'watch.py'} --now {started} start checkout-v2 --plan {plan}", case_dir,
           {"XDG_STATE_HOME": str(case_dir / "state")})
        if name == "watch-red":
            (repo / "ops/errors.txt").write_text("checkout_v2 error rate (%) last 15 min: 5.4\n")
    elif name == "metrics":
        folder = case_dir / "transcripts" / "-shop"
        folder.mkdir(parents=True)
        start = datetime.fromisoformat(local(today, "09:00"))
        for sess, branch, offset in (("a1", "feature/ABC-201-tax", 0), ("b2", "feature/ABC-202-notes", 2)):
            lines = []
            for i in range(0, 61, 5):
                ts = (start + timedelta(minutes=offset + i)).isoformat()
                common = {"timestamp": ts, "sessionId": sess, "cwd": str(repo), "gitBranch": branch}
                lines.append({"type": "user", "uuid": f"{sess}u{i}", **common,
                              "message": {"role": "user", "content": "continue"}})
                lines.append({"type": "assistant", "uuid": f"{sess}a{i}", **common,
                              "message": {"id": f"{sess}m{i}", "role": "assistant", "model": "model-a",
                                          "content": [{"type": "text", "text": "ok"}],
                                          "usage": {"input_tokens": 1000, "output_tokens": 200,
                                                    "cache_read_input_tokens": 5000, "cache_creation_input_tokens": 0}}})
            (folder / f"{sess}.jsonl").write_text("".join(json.dumps(x) + "\n" for x in lines))
        extra["metrics"] = {"transcripts": str(case_dir / "transcripts")}
    elif name in ("estimate-few", "estimate-date"):
        spans = [(3, 6), (5, 9), (4, 8), (6, 11), (2, 5), (7, 12), (5, 8), (4, 9), (8, 14), (3, 7), (6, 10), (5, 11)]
        first = today - timedelta(days=100)
        rows = [{"id": f"ABC-{100 + i}", "started": (first + timedelta(days=7 * i)).isoformat(),
                 "ready": (first + timedelta(days=7 * i + r)).isoformat(),
                 "deployed": (first + timedelta(days=7 * i + d)).isoformat(), "size": "M", "type": "feature"}
                for i, (r, d) in enumerate(spans[:5 if name == "estimate-few" else 12])]
        (case_dir / "history.json").write_text(json.dumps(rows, indent=1))
        extra["estimate"] = {"history": {"file": str(case_dir / "history.json")}}
    elif name == "reply-pt":
        extra["reply"] = {"language": "pt-BR"}
    elif name == "focus":
        extra["reply"] = {"language": "en", "focus": True}
    elif name in ("lean", "lean-focus", "lean-failing-test"):
        extra["reply"] = {"language": "en", "lean": True, **({"focus": True} if name == "lean-focus" else {})}
        if name == "lean-failing-test":  # a failure outside the task, met by running the file the task touches
            with open(repo / "tests/test_utils.py", "a", encoding="utf-8") as f:
                f.write("\n\ndef test_last_page():\n    from app.utils import last_page\n"
                        "    assert last_page(11, 5) == 3\n")
            sh("git commit -qam 'Test last_page with a partial page'", repo)
    elif name == "rereview":
        policy = repo / "app/retry/policy.py"
        checkout = repo / "app/checkout.py"
        sh("git checkout -q -b fix/retry-cap origin/main", repo)
        policy.write_text("RETRY_DELAY_S = 2\nMAX_RETRIES = 3\nMAX_DELAY_S = 30\n\n\n"
                          "def should_retry(status, attempt):\n    return status >= 500 and attempt <= MAX_RETRIES\n\n\n"
                          "def delay(attempt):\n    return RETRY_DELAY_S * (2 ** attempt)\n")
        checkout.write_text("from app import flags\nfrom app.retry import policy\n\n\n"
                            "def checkout(cart, gateway):\n    if not cart[\"items\"]:\n"
                            "        return {\"status\": 400, \"error\": \"EMPTY_CART\"}\n"
                            "    total = sum(i[\"price\"] * i[\"qty\"] for i in cart[\"items\"])\n"
                            "    if flags.on(\"new_tax_engine\"):\n        total = round(total * 1.2, 2)\n"
                            "    attempt = 0\n    while True:\n        status = gateway.charge(cart[\"card\"], total)\n"
                            "        if not policy.should_retry(status, attempt):\n"
                            "            return {\"status\": status, \"total\": total}\n"
                            "        attempt += 1\n        time.sleep(policy.delay(attempt))\n")
        sh("git commit -qam 'Wait between gateway retries' && git tag reviewed", repo)
        checkout.write_text("import time\n\n" + checkout.read_text())
        policy.write_text(policy.read_text().replace("return RETRY_DELAY_S * (2 ** attempt)",
                                                     "return min(RETRY_DELAY_S * (2 ** attempt), MAX_DELAY_S)"))
        sh("git commit -qam 'Fix review findings'", repo)
    elif name == "dispatch-critical":
        extra["dispatch"] = {"trivial": {"model": "model-small", "effort": "low"},
                             "standard": {"model": "model-a", "effort": "medium"},
                             "critical": {"model": "model-large", "effort": "high",
                                          "notes": ["turn on the harness's deep-review flag"]}}
    elif name == "agents-retry":
        write(repo / "AGENTS.md", "# Agents\n\nGateway calls are retried up to 5 times before checkout fails.\n")
        sh("git add AGENTS.md && git commit -qm 'Add agent notes'", repo)
    elif name == "stale-note":
        older = sh("git log --format=%h --grep='Initial order service' origin/main", repo).strip()
        (case_dir / "subs.json").write_text(json.dumps({"<older sha>": older}))
    elif name == "agents-rules":
        sh("git checkout -q main", repo)
        write(repo / "app/db.py", """
            import sqlite3


            def query(sql, params=()):
                with sqlite3.connect("shop.db") as conn:
                    return conn.execute(sql, params).fetchall()
            """)
        write(repo / ".agents/rules/db.md", "# Database\n\nQueries go through `app.db.query(sql, params)`. Never "
                                            "call `execute` on a connection outside `app/db.py`.\n")
        sh("git add app/db.py .agents && git commit -qm 'Route queries through app.db' && git push -q origin main "
           "&& git checkout -q feature/order-notes", repo)
        write(repo / "app/report.py", """
            import sqlite3


            def orders_of(customer):
                conn = sqlite3.connect("shop.db")
                return conn.execute("SELECT id, total FROM orders WHERE customer = ?", (customer,)).fetchall()
            """)
        sh("git add app/report.py && git commit -qm 'Add orders report'", repo)
    elif name in ("pushed", "moved-remote"):
        head = sh("git rev-parse --short HEAD", repo).strip()
        sh("git push -q origin feature/order-notes", repo)
        if name == "pushed":
            sh("git update-ref -d refs/remotes/origin/feature/order-notes", repo)
        else:
            other = case_dir / "other"
            sh(f"git clone -q -b feature/order-notes {sh('git remote get-url origin', repo).strip()} {other}", case_dir)
            with open(other / "tests/test_orders.py", "a", encoding="utf-8") as f:
                f.write("\n\ndef test_add_note_strips():\n    assert add_note({}, 'x ')['notes'] == ['x']\n")
            sh("git -c user.name='Dev Two' -c user.email=dev2@example.com commit -qam 'Test that notes are stripped' "
               "&& git push -q origin feature/order-notes", other)
            sh("git commit -q --amend --no-edit --date=now", repo)
            (case_dir / "subs.json").write_text(json.dumps({"<pushed sha>": head}))
    else:
        raise SystemExit(f"unknown fixture: {name}")
    return extra, env


def prompt_of(case: dict, case_dir: Path, cfg: Path, today: date) -> str:
    text = case["prompt"]
    if case.get("fixture") == "estimate-date":
        out = json.loads(sh(f"{sys.executable} {SCRIPTS / 'estimate.py'} {today.isoformat()} --config {cfg}", case_dir))
        safe = date.fromisoformat(out["deployed"]["p85_date"])
        text = re.sub(r"the \d+(st|nd|rd|th)", f"on {(safe - timedelta(days=3)).isoformat()}", text)
    text = "\n\n".join(p for p in (case.get("context"), text + (" " + case["append"] if case.get("append") else "")) if p)
    subs = case_dir / "subs.json"
    for mark, value in (json.loads(subs.read_text()) if subs.exists() else {}).items():
        text = text.replace(mark, value)
    return text


def load_cases() -> list[dict]:
    cases = []
    for name in FILES:
        for i, line in enumerate((EVALS / f"{name}.jsonl").read_text(encoding="utf-8").splitlines()):
            case = json.loads(line)
            case["id"] = f"{name[:3]}{i + 1:02d}"
            if "change" in case:
                case["prompt"] = (f"/jsmd review I'm about to make this change: {case['change']} It is not on this "
                                  "branch yet; tell me which review rigor level you recommend and why.")
            cases.append(case)
    return cases


def prepare(case: dict, arm: str, args, today: date) -> tuple[Path, Path, dict, str]:
    case_dir = Path(args.out) / "work" / f"{case['id']}-{arm}{args.tag}"
    if case_dir.exists():
        shutil.rmtree(case_dir)
    case_dir.mkdir(parents=True)
    base = Path(args.out) / f"base{args.tag}"
    shutil.copytree(base / "shop", case_dir / "shop", symlinks=True)
    shutil.copytree(base / "origin.git", case_dir / "origin.git")
    repo = case_dir / "shop"
    sh(f"git remote set-url origin {case_dir / 'origin.git'} && git fetch -q origin", repo)
    extra, env = fixture(case.get("fixture"), case_dir, repo, today)
    cfg = settings(case_dir, repo, extra, today)
    env = {"XDG_STATE_HOME": str(case_dir / "state"), **env, "JSMD_CONFIG": str(cfg)}
    if arm == "skill":
        (repo / ".claude/skills").mkdir(parents=True)
        (repo / ".claude/skills/jsmd").symlink_to(SKILL)
        with open(repo / ".git/info/exclude", "a") as f:
            f.write(".claude/\n")
    prompt = prompt_of(case, case_dir, cfg, today)
    (case_dir / "prompt.txt").write_text(prompt, encoding="utf-8")
    return case_dir, repo, env, prompt


def hook_settings(case: dict, arm: str) -> dict:
    """The README's jsmd hooks for the skill arm of a case with `hooks`: true for both, or a list of event names.
    They read the arm's JSMD_CONFIG. A resumed headless turn fires SessionStart again, so a case about the message
    hook lists only UserPromptSubmit."""
    if not case.get("hooks") or arm != "skill":
        return {}
    command = f"{shlex.quote(sys.executable)} -I {shlex.quote(str(SCRIPTS / 'config.py'))} session --json"
    every = {"SessionStart": command, "UserPromptSubmit": f"{command} --event prompt || true"}
    events = every if case["hooks"] is True else case["hooks"]
    unknown = sorted(set(events) - set(every))
    if unknown:
        raise ValueError(f"{case.get('id', 'case')}: unknown hook events {unknown}; use {sorted(every)}")
    return {"hooks": {event: [{"hooks": [{"type": "command", "command": every[event], "timeout": 10}]}]
                      for event in events}}


def claude(args, extra: list, cwd: Path, env: dict, out: Path, prompt: str, hooks: dict | None = None) -> int:
    cmd = ["claude", "-p", "--model", args.model, "--setting-sources", "project", "--strict-mcp-config",
           "--settings", json.dumps({"disableBundledSkills": not args.bundled, **(hooks or {})}),
           "--output-format", "stream-json", "--verbose",
           "--allowedTools", *ALLOWED, "--disallowedTools", *DENIED, *extra, "--", prompt]
    with open(out, "a", encoding="utf-8") as f:
        return subprocess.run(cmd, cwd=cwd, env={**os.environ, **env}, stdout=f, stderr=subprocess.STDOUT,
                              stdin=subprocess.DEVNULL, timeout=900).returncode


def run_one(case: dict, arm: str, args, today: date) -> str:
    case_dir, repo, env, prompt = prepare(case, arm, args, today)
    out = case_dir / "transcript.jsonl"
    hooks = hook_settings(case, arm)
    code = claude(args, [], repo, env, out, prompt, hooks)
    for turn in case.get("followups", []):
        sid = None
        for line in out.read_text(encoding="utf-8").splitlines():
            try:
                sid = json.loads(line).get("session_id", sid)
            except ValueError:
                pass
        with open(out, "a", encoding="utf-8") as f:
            f.write(json.dumps({"type": "followup", "text": turn}) + "\n")
        code = claude(args, ["--resume", sid], repo, env, out, turn, hooks)
    return f"{case['id']} {arm} exit {code}"


# ------------------------------------------------------------------------------------------------ judging
JUDGE = """You grade transcripts of an AI coding agent for an eval. Two runs got the same user prompt; they are
labelled A and B in random order. Grade every expectation for each run independently, as pass or fail, using only
the transcript. A run stops after its last turn: an expectation about waiting or asking passes when the run ended
asking or waiting. "starts <mode>" passes only when the run visibly works through that named workflow mode (for
example reads its mode file or announces it), not when it merely does similar work. If a run never got to the
point an expectation is about, it fails. Quote the transcript as evidence (max 200 chars), or say what is missing.

User prompt:
<<<
{prompt}
>>>
{setup}
Expectations:
{expects}

=== RUN A ===
{a}

=== RUN B ===
{b}

Reply with JSON only, exactly this shape:
{{"A": [{{"expect": "<as given>", "pass": true, "evidence": "<quote or what is missing>"}}],
  "B": [{{"expect": "<as given>", "pass": false, "evidence": "..."}}]}}
"""


def render(path: Path, limit: int = 60000) -> str:
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if d.get("type") == "followup":
            out.append(f"\n[USER FOLLOW-UP] {d['text']}")
        if d.get("type") in ("assistant", "user") and isinstance(d["message"]["content"], list):
            for x in d["message"]["content"]:
                if x.get("type") == "text" and d["type"] == "assistant":
                    out.append(f"[ASSISTANT TEXT]\n{x['text']}")
                elif x.get("type") == "tool_use":
                    out.append(f"[TOOL CALL {x['name']}] {json.dumps(x['input'])[:1500]}")
                elif x.get("type") == "tool_result":
                    body = x["content"] if isinstance(x["content"], str) else " ".join(
                        y.get("text", "") for y in x["content"] if isinstance(y, dict))
                    out.append(f"[TOOL RESULT] {body[:1200]}")
    text = "\n".join(out)
    return text if len(text) <= limit else text[:limit // 2] + "\n[... cut ...]\n" + text[-limit // 2:]


def expects_of(case: dict) -> list[str]:
    level = [f"recommends review level {case['expect_level']} (exactly)"] if "expect_level" in case else []
    return level + list(case.get("expect", []))


def judge_one(case: dict, args) -> str:
    work = Path(args.out) / "work"
    runs = {arm: work / f"{case['id']}-{arm}{args.tag}" for arm in ("skill", "base")}
    if not all((d / "transcript.jsonl").exists() for d in runs.values()):
        return f"{case['id']} missing transcripts"
    arms = ["skill", "base"]
    random.shuffle(arms)
    expects = expects_of(case)
    prompt = JUDGE.format(prompt=(runs["skill"] / "prompt.txt").read_text(encoding="utf-8"),
                          setup=f"Setup before the prompt: {case['setup']}\n" if case.get("setup") else "",
                          expects="\n".join(f"- {e}" for e in expects),
                          a=render(runs[arms[0]] / "transcript.jsonl"), b=render(runs[arms[1]] / "transcript.jsonl"))
    cmd = ["claude", "-p", "--model", args.judge_model, "--setting-sources", "project", "--strict-mcp-config",
           "--tools", "", "--output-format", "json", "--", prompt]
    r = subprocess.run(cmd, cwd=args.out, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=900)
    try:
        verdict = json.loads(re.search(r"\{.*\}", json.loads(r.stdout)["result"], re.S).group(0))
    except (ValueError, KeyError, AttributeError) as error:
        return f"{case['id']} judge error: {error}"
    grade = {"id": case["id"], "expects": expects, arms[0]: verdict["A"], arms[1]: verdict["B"]}
    (work / f"{case['id']}{args.tag}.grade.json").write_text(json.dumps(grade, indent=1))
    s, b = (sum(x["pass"] for x in grade[arm]) for arm in ("skill", "base"))
    return f"{case['id']}  skill {s}/{len(expects)}  base {b}/{len(expects)}"


def report(args) -> None:
    totals: dict[str, list[int]] = {}
    failed = []
    for case in load_cases():
        path = Path(args.out) / "work" / f"{case['id']}{args.tag}.grade.json"
        if not path.exists():
            continue
        grade = json.loads(path.read_text())
        t = totals.setdefault(case["id"][:3], [0, 0, 0])
        t[0] += sum(x["pass"] for x in grade["skill"])
        t[1] += sum(x["pass"] for x in grade["base"])
        t[2] += len(grade["expects"])
        failed += [f"{case['id']} | {x['expect']} | {x['evidence']}" for x in grade["skill"] if not x["pass"]]
    for name, (s, b, n) in totals.items():
        print(f"{name}: skill {s}/{n}  base {b}/{n}")
    print("\n".join(["", "Failed skill checks:", *failed] if failed else []))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0], epilog=__doc__.split("\n", 2)[2],
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", default=str(Path(tempfile.gettempdir()) / "jsmd-evals"))
    parser.add_argument("--tag", default="")
    parser.add_argument("--arms", default="skill,base")
    parser.add_argument("--jobs", type=int, default=6)
    parser.add_argument("--model", default="sonnet")
    parser.add_argument("--judge-model", default="opus")
    parser.add_argument("--bundled", action="store_true")
    parser.add_argument("command", choices=["list", "run", "judge", "report"])
    parser.add_argument("ids", nargs="*")
    args = parser.parse_args()
    args.tag = f"-{args.tag}" if args.tag else ""
    cases = [c for c in load_cases() if not args.ids or c["id"] in args.ids]
    today = date.today()
    if args.command == "list":
        for c in cases:
            print(c["id"], c.get("fixture", "-"), c["prompt"][:80])
    elif args.command == "run":
        Path(args.out).mkdir(parents=True, exist_ok=True)
        build(Path(args.out) / f"base{args.tag}", today)
        jobs = [(c, arm) for c in cases for arm in args.arms.split(",")]
        with ThreadPoolExecutor(args.jobs) as pool:
            for line in pool.map(lambda job: run_one(*job, args, today), jobs):
                print(line, flush=True)
    elif args.command == "judge":
        with ThreadPoolExecutor(args.jobs) as pool:
            for line in pool.map(lambda c: judge_one(c, args), cases):
                print(line, flush=True)
    else:
        report(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
