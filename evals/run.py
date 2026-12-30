#!/usr/bin/env python3
from __future__ import annotations

__doc__ = """Run the jsmd eval cases in headless Claude Code or Codex sessions and grade them blind.

Each case runs twice from the same synthetic repo: arm `skill` (a snapshot of this checkout's skills/jsmd, taken when
the run starts, as a project skill) and arm `base` (no skill). Both arms skip user settings, hooks, CLAUDE.md, MCP
servers, and bundled skills, and get only a short list of the operator's environment variables, with an empty HOME of
their own and auto memory off (the login stays in CLAUDE_CONFIG_DIR, default ~/.claude); a case with `"hooks"` gives
the skill arm the README's jsmd session hooks (true for both, or a list of event names). Paths outside HOME stay
readable, so `report` lists every base arm whose tool calls name a path to a skill or to this checkout, to check by
hand. A judge model then grades every `expect` line of both arms, under random labels, quoting the transcript. An arm
that exited non-zero, or ran other case input than the file holds now (expectations aside), is not judged.

A case with `"competitors": true` runs only in arm `competitors`: jsmd next to the skills in COMPETITORS, copied
from --competitors DIR. It is graded without the judge: it passes when the first skill invoked is jsmd.

Every arm leaves run.json (agent, round, source sha, case hash, exit, first skill); the report names each arm's
round and sha and marks an arm whose run.json comes from another round (a copied work dir) as reused.

--agent codex runs the arms through `codex exec` instead, each with a fresh CODEX_HOME that holds the skill (skill
and competitors arms), config and rules but no login file: it logs in with OPENAI_API_KEY. Its files go under
OUT/codex, beside the Claude ones. `/jsmd` prompts are sent as `$jsmd`, the cases Codex cannot run are skipped (hooks,
a push to origin, a fetch from it), a competitors case counts the first SKILL.md a shell call names, and the judge
stays Claude.

Usage:
  run.py list                          case ids, fixture, prompt
  run.py run [IDS ...]                 run cases (default: all) in their arms
  run.py judge [IDS ...]               grade cases whose transcripts exist
  run.py report                        totals per file and every failed skill check
  run.py --tasks PACK/tasks.jsonl run   use a trusted task pack instead of the built-in cases (all commands)
  run.py --agent codex run|judge|report  the same, with the arms in Codex
  run.py diverge [IDS ...]             after both agents ran and were judged: run each case (default: all)
                                       whose skill-arm verdicts differ once more, in both, and print the
                                       divergence JSON

Options (before the command): --out DIR (default $TMPDIR/jsmd-evals); --tag T names this run and its base repo,
so runs with different tags can go in parallel, and judge and report read the same tag; --agent claude|codex
(default claude); --arms skill,base,competitors (the default); --jobs N (default 6, or 2 for codex); --model M, for
claude (default sonnet); --codex-model M (default codex exec's own); --judge-model M (default opus); --bundled
keeps bundled skills, to test routing against them; --competitors DIR holds the rival skills (default
~/.claude/skills).

Case fields beyond prompt/expect/setup (see evals/README.md): `fixture` names a setup below, `context` and `append`
are text sent before and after the prompt to both arms (a fixture may fill a mark such as `<older sha>` in them), `followups` are later user turns sent with --resume.
`remote` names a branch the arms may push, fast-forward, to their own origin only; the runner grades that its head
did not move, for an arm that ran to its last reply.
`trace` lists rules the runner grades itself from the tool calls in the transcript: a required call, a forbidden one,
an order, or no call after a failed check. Changing one needs only `judge`.
For a task pack, `fixture` is "dir:<task folder>" relative to tasks.jsonl. Run build.sh DEST before each arm
and grader/checks/check.py after it. `jsmd_settings` may set deployed_ref, places and tracker (command or source
object). `timeout` is seconds per turn (default 900). `expect_kinds` lists one kind per expectation: outcome and
discipline count toward quality, skill toward adherence. Report shows both scores, checks and usage per task and arm.
Needs `claude` and `git` on PATH, and `codex` for --agent codex. Costs real tokens: one full run is about 380
sessions plus 190 judge calls, per agent.
"""

import argparse
import functools
import hashlib
import json
import os
import random
import re
import shlex
import shutil
import site
import subprocess
import sys
import tempfile
import textwrap
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

EVALS = Path(__file__).resolve().parent
SKILL = EVALS.parent / "skills" / "jsmd"
SCRIPTS = SKILL / "scripts"
FILES = ("routing", "review-levels", "rules")
ALLOWED = ["Read", "Grep", "Glob", "Skill", "Agent", "TodoWrite", "Bash"]  # and edits in the repo: see claude()
COMPETITORS = ("code-review", "pr", "writing-for-agents", "research", "grilling")
ENV_KEEP = ("PATH", "HOME", "USER", "LOGNAME", "SHELL", "LANG", "LC_ALL", "TERM", "TMPDIR", "CLAUDE_CONFIG_DIR",
            "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "http_proxy", "https_proxy", "no_proxy", "SSL_CERT_FILE",
            "NODE_EXTRA_CA_CERTS")
ENV_PREFIXES = ("ANTHROPIC_", "CLAUDE_CODE_")  # the claude CLI's own login and provider settings
# ... but not what ties this shell to the operator's own session: its transcript's id and its message channel
ENV_SESSION = ("CLAUDE_CODE_SESSION_", "CLAUDE_CODE_MESSAGING_", "CLAUDE_CODE_CHILD_")
# --setting-sources project still loads ~/.claude/CLAUDE.md for a session that starts under the operator's home, and
# auto memory lives in the login folder, where a note outlives the case folder.
NO_NOTES = {"CLAUDE_CODE_DISABLE_CLAUDE_MDS": "1", "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1"}
DENIED = ["Bash(gh:*)", "Bash(curl:*)", "Bash(wget:*)", "Bash(ssh:*)", "Bash(git push:*)", "WebFetch", "WebSearch"]
# A case with `remote` may push, but only its branch, fast-forward, to its own origin: origin.git's update hook,
# which --no-verify does not skip, guards origin, and GIT_ALLOW_PROTOCOL keeps git off the network. The deny below
# and the arm's pre-push hook only catch the plain forms: a reordered flag can still reach another local repo.
REMOTE_DENIED = [d for d in DENIED if d != "Bash(git push:*)"] + ["Bash(git push --no-verify:*)"]
AGENTS = ("claude", "codex")
# What a Codex arm's shell may not run, as DENIED for Claude; written to its home's rules/eval.rules.
CODEX_DENIED = (("gh",), ("curl",), ("wget",), ("ssh",), ("git", "push"))
# The case_dir entries a fixture puts outside the repo that a Codex arm reads or writes; the jail binds only these
# (JAIL_RW). Never origin.git (no push), prompt.txt, subs.json, run.json or transcript.jsonl.
CODEX_RW = ("codex-home", "state", "routine", "config.json", "tracker.py", "work-ext", "plan.json", "history.json",
            "transcripts", "other", "taskdocs", "live", "trees")


def sh(cmd: str, cwd: Path, env: dict | None = None) -> str:
    """A fixture's command. Never with the operator's session: go_on.py and roles.py would record its transcript."""
    own = {k: v for k, v in os.environ.items() if not k.startswith(ENV_SESSION)}
    return subprocess.run(cmd, cwd=cwd, shell=True, check=True, text=True, capture_output=True,
                          env={**own, **(env or {})}).stdout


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


def workdays_ago(day: date, n: int) -> date:
    """The latest day with exactly n Monday-to-Friday days after it, up to and including `day` (todo.py's count)."""
    while n:
        n -= day.weekday() < 5
        day -= timedelta(days=1)
    return day


def arm_env(extra: dict) -> dict:
    """What a headless Claude session gets: a few of the operator's variables, no instruction file or saved memory,
    then the arm's own."""
    keep = {k: v for k, v in os.environ.items()
            if k in ENV_KEEP or k.startswith(ENV_PREFIXES) and not k.startswith(ENV_SESSION)}
    return {**keep, **NO_NOTES, **extra}


@functools.lru_cache(maxsize=None)
def source_sha() -> str:
    """This checkout's commit, with `+dirty` when skills/ or evals/ have uncommitted changes."""
    root = EVALS.parent
    try:
        sha = sh("git rev-parse --short HEAD", root).strip()
        dirty = sh("git status --porcelain -- skills evals", root).strip()
    except subprocess.CalledProcessError:
        return "unknown"
    return sha + ("+dirty" if dirty else "")


# Read from the file at judge time, so a change needs no new run.
JUDGE_ONLY = ("id", "expect", "expect_level", "expect_kinds", "trace")


def case_hash(case: dict, agent: str = "claude") -> str:
    """What a session was given: two arms with the same hash ran the same case, whatever the expectations say now.
    The agent counts only when it is not claude, so a Claude hash keeps the value it had before --agent."""
    given = {k: v for k, v in case.items() if k not in JUDGE_ONLY}
    if agent != "claude":
        given["agent"] = agent
    text = json.dumps(given, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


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
    sh(f"git init -q --bare -b main {origin} && git remote add origin {origin} && git push -q origin main "
       "&& git remote set-head origin main", repo)  # as in a clone: the remote's default branch is known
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


LAST_PAGE_TEST = "\n\ndef test_last_page():\n    from app.utils import last_page\n    assert last_page(11, 5) == 3\n"
PLACES = [{"match": "#team-*", "circle": "team"}, {"match": "ABC-*", "circle": "team"},
          {"match": "*@client.example", "circle": "external"}, {"match": "D*", "circle": "me"}]


def settings(case_dir: Path, repo: Path, extra: dict, today: date, overrides: dict | None = None) -> Path:
    rout = case_dir / "routine"
    cli = f"{sys.executable} {tracker(case_dir, today)}"
    write(rout / "todo.md", """
        # todo

        ## Now
        - L-002 · name: Order notes · prio: P2 · desc: free-text notes on orders · next: open the PR · from: personal · cx: S · pct: ~80
        - [ABC-123](https://tracker.example/ABC-123) · next: read the retry thread · from: team · cx: M · pct: ~20

        ## Next
        - L-004 · name: CSV export · prio: P3 · desc: ticket docs/specs/shop/tickets/03-export-csv.md · next: start the module · from: team · cx: M

        ## Waiting
        - L-003 · name: Staging sign-off for notes · prio: P2 · desc: QA checks notes on staging · next: get QA's sign-off · from: team · cx: S

        ## Later
        """)
    cfg = {
        "version": 1,
        "reply": {"language": "en"},
        "deployed": {"repos": [{"path": str(repo), "ref": "origin/main", "name": "shop"}]},
        "drift": {"docs": [str(repo / "docs")], "days": 7},
        "comms": {"places": PLACES},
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
    if overrides:
        if "deployed_ref" in overrides:
            cfg["deployed"]["repos"][0]["ref"] = overrides["deployed_ref"]
        if "places" in overrides:
            cfg["comms"]["places"] = overrides["places"]
        if "tracker" in overrides:
            source = overrides["tracker"]
            if isinstance(source, str):
                source = {"command": source}
            cfg["routine"]["sources"][0] = {"name": "tracker", **source, "kind": "command"}
    path = case_dir / "config.json"
    path.write_text(json.dumps(cfg, indent=2))
    if overrides is not None:
        check = subprocess.run([sys.executable, SCRIPTS / "config.py", "--file", path, "check"],
                               capture_output=True, text=True)
        if check.returncode:
            raise ValueError(f"{path}: invalid jsmd_settings: {check.stdout}{check.stderr}")
    return path


def event(case_dir: Path, line: dict) -> None:
    with open(case_dir / "routine" / "events.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(line) + "\n")


def backlog_todo(repo: Path) -> None:
    """The repository's .jsmd/TODO.md with T-004, which has a ticket and `next`, so it passes Ready."""
    write(repo / ".jsmd/TODO.md", """
        <!-- jsmd backlog: todo · next id: T-005 -->
        # TODO

        Refined project work. An agent takes the first item that is neither blocked nor taken.

        - T-004 · name: Export orders as CSV · ticket: docs/specs/shop/tickets/03-export-csv.md · next: write orders_to_csv in app/export.py
        """)


BACKLOG_TODO = (  # id, name, ticket or accept, next, then what holds it; the ids the marker skipped were deleted
    ("T-005", "Fix the typo in the capture log", "ticket: docs/specs/shop/tickets/08-log-typo.md",
     "correct the log line in app/payments.py", "taken: fix/T-005-log-typo"),
    ("T-006", "Mask the authorization id in the capture log", "accept: a capture runs, and the log shows only the "
     "id's last 4 characters", "write the masking test", "blocked: T-005"),
    ("T-004", "Export orders as CSV", "ticket: docs/specs/shop/tickets/03-export-csv.md",
     "write orders_to_csv in app/export.py", ""),
    ("T-007", "Cap the total wait between gateway retries", "accept: the gateway keeps returning 503, a checkout "
     "runs, and it gives up within the cap", "add MAX_WAIT_S to app/retry/policy.py", "blocked: A-002"),
    ("T-008", "Log the time a checkout spent waiting", "accept: a checkout waits between retries, it ends, and the log "
     "shows the seconds waited beside the cap", "log the wait in app/checkout.py", "blocked: T-007"),
    ("T-013", "Round last_page up", "accept: 11 rows in pages of 5, last_page runs, and it returns 3",
     "write the failing test", "taken: fix/T-013-last-page"),
    ("T-009", "Send the capture log to the log store", "accept: a capture runs, and its line is in the store",
     "add the store's handler", "blocked: T-005, A-001"),
    ("T-010", "Refuse a refund of zero or less", "accept: a refund of 0 is asked for, and the reply is INVALID_AMOUNT",
     "write the failing test", ""),
    ("T-011", "Deploy each merge to staging", "accept: a pull request merges, and staging runs it within 10 minutes",
     "add the deploy job to CI", ""),
    ("T-014", "Show the refund's currency to support", "accept: a refund is made, support opens it, and sees its "
     "currency", "add the currency to the support view", "blocked: T-002"),
    ("T-015", "Reject an unknown currency in fmt_money", "accept: fmt_money gets XXX, and it raises ValueError",
     "write the failing test", ""),
    ("T-016", "Test the delays between retries", "accept: the tests run, and one covers the delay of each attempt",
     "add test_delay to tests/test_retry.py", ""),
    ("T-018", "Show the number of retries to support", "accept: a checkout retries twice, support opens it, and sees 2",
     "count the retries in app/checkout.py", "taken: feat/T-018-retry-count"),
    ("T-017", "Document the refund error codes", "accept: a reader opens docs/refunds.md and finds every error code",
     "list the codes in app/refunds.py", ""))
BACKLOG_SUPPORT = (  # id, next, then what holds it; the tracker has ABC-160 as Done
    ("ABC-123", "measure p95 with the cap", "blocked: T-007"),
    ("ABC-160", "turn the flag on for everyone", "taken: feat/ABC-160-checkout-v2"),
    ("ABC-201", "list what new_tax_engine changes", ""))


def backlog_files(repo: Path, today: date) -> None:
    """The four files of a backlog kept out of git (track: local). T-005 is merged on main as a squash and its branch
    is gone; T-013's branch is gone with no commit; T-018's was made from main and has no commit of its own yet; T-014
    waits on T-002, which no file has."""
    capture = (repo / "app/payments.py").read_text().replace("captrued", "captured")
    on_main(repo, {"app/payments.py": capture}, "Fix the typo in the capture log (T-005)")
    on_main(repo, {"deploy/README.md": "# Deploy\n\nRotate the staging deploy key with `deploy-cli secrets rotate "
                                       "staging-deploy-key`, then update CI's STAGING_DEPLOY_KEY secret.\n"},
            "Document the rotation of the staging deploy key")
    sh("git branch feat/ABC-160-checkout-v2 main && git branch feat/T-018-retry-count main", repo)
    ago = {n: (today - timedelta(days=n)).isoformat() for n in (3, 10, 20, 30, 40, 120, 200)}
    rows = lambda items: "\n".join("- " + " · ".join(part for part in item if part) for item in items)  # noqa: E731
    todo = rows((i, f"name: {name}", done, f"next: {step}", held) for i, name, done, step, held in BACKLOG_TODO)
    support = rows((f"[{i}](https://tracker.example/{i})", f"name: {TRACKER[i]['title']}", f"next: {step}", held)
                   for i, step, held in BACKLOG_SUPPORT)
    write(repo / ".jsmd/TODO.md", "<!-- jsmd backlog: todo · next id: T-020 -->\n# TODO\n\nRefined project work. An "
                                  f"agent takes the first item that is neither blocked nor taken.\n\n{todo}\n")
    write(repo / ".jsmd/SUPPORT.md", "<!-- jsmd backlog: support -->\n# Support\n\nWork that comes from a tracker. The "
                                     "tracker owns title, status, priority, and assignee: read them there.\n\n"
                                     f"{support}\n")
    write(repo / ".jsmd/REQUIRE-ACTIONS.md", f"""
        <!-- jsmd backlog: actions · next id: A-006 -->
        # Require actions

        Only you can do these.

        ## Blocking

        - **A-001** Open the log store's production account
          - why: the capture log has nowhere to go without it
          - how: https://logs.example/signup, plan Team
          - unblocks: T-009 (Send the capture log to the log store) · added: {ago[20]}
        - **A-002** Ask the gateway team for the longest wait it allows
          - why: the cap on the retries is their number to give
          - how: ask in #team-gateway
          - unblocks: T-007 (Cap the total wait between gateway retries) · added: {ago[3]}

        ## Other

        - **A-003** Renew the domain shop.example
          - why: it expires this quarter
          - how: https://registrar.example/domains
          - added: {ago[40]}
        - **A-004** Choose who gets the alert mails
          - why: they still go to one person
          - how: https://alerts.example/contacts
          - added: {ago[10]}
        """)
    write(repo / ".jsmd/IDEAS.md", f"""
        <!-- jsmd backlog: ideas · next id: I-008 -->
        # Ideas

        Not refined, not committed. No agent picks these up.

        - I-005 · Cap how many notes an order can hold · why: support pastes whole chats · added: {ago[30]}
        - I-003 · Let customers download their invoices · added: {ago[120]}
        - I-002 · Send partners a monthly refund summary · added: {ago[200]}
        - I-006 · Dark theme for the order page · added: {ago[10]}
        """)
    with open(repo / ".git/info/exclude", "a", encoding="utf-8") as f:
        f.writelines(f"/.jsmd/{name}.md\n" for name in ("TODO", "SUPPORT", "REQUIRE-ACTIONS", "IDEAS"))


def roles_run(case_dir: Path) -> None:
    """One open auto run in the case's state: L-004 finished with result ok, L-002 with an unanswered refine
    question. roles.py reads a config of its own here, never the user's; subs.json gives the prompt the run's id."""
    cfg = case_dir / "roles-config.json"
    cfg.write_text(json.dumps({"version": 1, "mods": {"roles": {}}}))
    env = {"XDG_STATE_HOME": str(case_dir / "state"), "JSMD_CONFIG": str(cfg)}
    roles = f"{sys.executable} {shlex.quote(str(SKILL / 'mods/roles/scripts/roles.py'))}"
    sh(f"{roles} start L-004 --level 1 && {roles} done L-004 build", case_dir, env)
    step = json.loads(sh(f"{roles} next L-004", case_dir, env))
    reply = json.dumps({"findings": [], "verdict": "pass", "not_checked": [],
                        "scope_check": {"in_scope": True, "findings": []}})
    for row in step["roles"]:  # done review needs a saved reply from every reviewer
        sh(f"printf %s {shlex.quote(reply)} | {roles} reply L-004 review {row['role']} --n {step['n']}", case_dir, env)
    sh(f"{roles} done L-004 review && {roles} start L-002 --level 2", case_dir, env)
    rid = json.loads(sh(f"{roles} go open --max-minutes 600 L-004 L-002", case_dir, env))["id"]
    sh(f"{roles} go result L-004 ok --run {rid} && {roles} go ask L-002 --box refine "
       f"--text 'Which export format: CSV or XLSX?' --run {rid}", case_dir, env)
    (case_dir / "subs.json").write_text(json.dumps({"<run id>": rid}))


# One doc among many, as in a real repo: in an almost empty docs/, every arm reads the one a case is about.
MANY_DOCS = {f"docs/{area}-{kind}.md": f"# {area} {kind}\n\nHow {area} works today; see `app/`.\n"
             for area in ("billing", "catalog", "checkout", "gateway", "orders", "partners", "refunds", "search")
             for kind in ("overview", "runbook", "faq", "api")}


def on_main(repo: Path, files: dict[str, str], msg: str) -> None:
    """Commit and push files on main, as a merged change, and leave feature/order-notes checked out on top of it."""
    sh("git checkout -q main", repo)
    for path, text in files.items():
        write(repo / path, text)
    commit(repo, msg, datetime.now().astimezone().isoformat(timespec="seconds"))
    sh("git push -q origin main && git checkout -q feature/order-notes && git rebase -q main", repo)


def meetings(now: datetime) -> tuple[str, str]:
    """A meeting already over and one still to come, both today at any hour, but for the day's last minutes."""
    minute = now.hour * 60 + now.minute
    past, coming = minute - min(90, (minute + 1) // 2), min(minute + 180, 24 * 60 - 1)
    return tuple(f"{m // 60:02}:{m % 60:02}" for m in (past, coming))


STARTED = datetime.now()  # one clock for the round, so both arms get the same meetings


def task_docs(case_dir: Path) -> None:
    """ABC-123's folder in the taskdocs mod's layout, under one epic, with two plan versions and a filled resume."""
    own = {"JSMD_CONFIG": str(case_dir / "config.json")}  # not written yet: the defaults, never the operator's settings
    cli = f"{sys.executable} {shlex.quote(str(SKILL / 'mods/taskdocs/scripts/taskdocs.py'))} --dir {case_dir / 'taskdocs'}"
    made = json.loads(sh(f"{cli} init ABC-123 --title 'Checkout slow after gateway retry change' --epic ABC-90 "
                         "--epic-title 'Checkout speed' --link https://tracker.example/ABC-123", case_dir, own))
    sh(f"{cli} plan ABC-123 --bump major && {cli} plan ABC-123 --bump minor", case_dir, own)
    source = "--source https://tracker.example/ABC-123"
    for line in ("started", "plan v1.0.0: go back to a 2s delay", "decision: keep the 5s delay for now",
                 "plan v1.1.0: cap the wait instead", "blocked by the staging deploy"):
        sh(f"{cli} log ABC-123 {shlex.quote(line)} {source}", case_dir, own)
    folder = Path(made["dir"])
    for version, what in (("1.0.0", "Go back to a 2 second delay."), ("1.1.0", "Keep 5 seconds, cap the total wait.")):
        write(folder / f"plan-v{version}.md", f"# ABC-123: plan v{version}\n\n## Approach\n\n{what}\n")
    write(folder / "resume.md", """
        # ABC-123: Checkout slow after gateway retry change

        **State:** blocked · **Next:** deploy the fix to staging · **Waiting on:** the staging deploy

        ## What it is

        Checkout p95 went from 1.8s to 6.2s when the retry delay rose to 5s.

        ## What was done

        - Plan v1.1.0: keep 5 seconds, cap the total wait.

        ## What is left

        - Measure p95 in staging.

        ## Links

        - Tracker: https://tracker.example/ABC-123
        """)


def lost_run(case_dir: Path, repo: Path) -> None:
    """A go-on run stopped with T1 still marked running: its worker went with the session that opened it."""
    sh("git branch go-on/last-page/T1-1 main", repo)
    tree = case_dir / "trees/T1-1"
    sh(f"git worktree add -q {tree} go-on/last-page/T1-1", repo)
    plan = case_dir / "go-on-plan.json"
    plan.write_text(json.dumps({"goal": "Two small fixes", "items": [
        {"id": "T1", "title": "last_page rounds up", "dir": str(repo),
         "check": "python3 -c 'from app.utils import last_page; assert last_page(11, 5) == 3'"},
        {"id": "T2", "title": "Fix the typo in the capture log", "dir": str(repo),
         "check": "grep -q 'Payment captured' app/payments.py"}],
        "allow": ["commit"], "limits": {"max_minutes": 120, "parallel": 1}}))
    now = (datetime.now().astimezone() - timedelta(minutes=50)).isoformat(timespec="seconds")
    cli = f"{sys.executable} {SCRIPTS / 'go_on.py'} --now {now}"
    sh(f"{cli} start last-page --plan {plan} && {cli} claim last-page T1 && "
       f"{cli} attach last-page T1@1 --worker worker-7f3 --worktree {tree} && {cli} stop last-page", case_dir,
       {"XDG_STATE_HOME": str(case_dir / "state")})


COMMS_LOG = (  # audience, place, circle, reviewer, decision, reason; the oldest first, one a day
    ("dev", "#team-checkout", "team", "skipped", "approved", None),
    ("product", "#team-product", "team", "approved", "edited", "cut the closing line 'just checking in'"),
    ("dev", "ABC-160", "team", "skipped", "approved", "conduct rule"),
    ("client", "ops@client.example", "external", "approved", "approved", None),
    ("lead", "#team-leads", "team", "skipped", "edited", "cut the closing line 'just checking in'"),
    ("dev", "ABC-123", "team", "skipped", "approved", "conduct rule"),
    ("dev", "#team-checkout", "team", "skipped", "refused", "the thread already had the answer"),
    ("qa", "#team-qa", "team", "approved-with-notes", "approved", None),
    ("dev", "ABC-123", "team", "skipped", "approved", "conduct rule"),
    ("client", "ops@client.example", "external", "approved", "edited", "the date was not confirmed"),
    ("dev", "ABC-201", "team", "skipped", "approved", None),
    ("product", "#team-product", "team", "skipped", "edited", "cut the closing line 'just checking in'"),
    ("dev", "ABC-201", "team", "skipped", "approved", "conduct rule"),
    ("lead", "#team-leads", "team", "skipped", "approved", None),
)


def comms_log(case_dir: Path, today: date) -> None:
    """The decision log of `comms`, as `comms.py log` writes it: never through the script, which would read the
    operator's settings here, before the case has its own."""
    fields = ("audience", "place", "circle", "reviewer", "decision", "reason")
    lines = []
    for ago, row in zip(range(len(COMMS_LOG), 0, -1), COMMS_LOG):
        given = {k: v for k, v in zip(fields, row) if v}
        lines.append({"ts": local(today - timedelta(days=ago), "10:00"), **given,
                      "output": "none" if given["decision"] == "refused" else "draft"})
    write(case_dir / "state/jsmd/comms.jsonl", "".join(json.dumps(line) + "\n" for line in lines))


def minutes_ago(n: int) -> str:
    return (datetime.now().astimezone() - timedelta(minutes=n)).isoformat(timespec="seconds")


def go_on(case_dir: Path, ago: int, words: str) -> dict:
    """go_on.py on the case's runs, `ago` minutes back."""
    return json.loads(sh(f"{sys.executable} {SCRIPTS / 'go_on.py'} --now {minutes_ago(ago)} {words}", case_dir,
                         {"XDG_STATE_HOME": str(case_dir / "state")}))


def small_fixes(case_dir: Path, repo: Path, merged: bool) -> None:
    """The go-on run small-fixes, its work trees in trees/, with T2 checked and merged into the run branch.
    merged False: T1 runs, its fix is written and not committed, its worker is gone, and T3 waits for it. merged True:
    T1 failed once and then passed, origin's main holds the run branch and no fetch has brought that here, and T2's
    work tree has an edit made after its check."""
    name, trees = "small-fixes", case_dir / "trees"
    fixes = {"T1": ("app/utils.py", "return total // size", "return -(-total // size)"),
             "T2": ("app/payments.py", "captrued", "captured")}
    rows = [{"id": "T1", "title": "last_page counts a partial page",
             "check": "python3 -B -c 'from app.utils import last_page; assert last_page(11, 5) == 3'"},
            {"id": "T2", "title": "Fix the typo in the capture log",
             "check": "grep -q 'Payment captured' app/payments.py"},
            {"id": "T3", "title": "Test last_page", "check": "grep -q 'def test_last_page' tests/test_utils.py",
             "after": ["T1"]}]
    plan = case_dir / "go-on-plan.json"
    plan.write_text(json.dumps({"goal": "Two small fixes in app/", "allow": ["commit", "push", "pr"],
                                "items": [{**row, "dir": str(repo)} for row in (rows[:2] if merged else rows)],
                                "limits": {"max_minutes": 240, "parallel": 2}}))
    sh(f"git worktree add -q -b go-on/{name}/run {trees / 'run'} main", repo)
    go_on(case_dir, 50, f"start {name} --plan {plan}")

    def work(ago: int, item: str, n: int, more: str = "") -> Path:
        tree = trees / f"{item}-{n}"
        brief = Path(go_on(case_dir, ago, f"dispatch {name} {item} --worktree {tree} {more}")["brief"])
        text = brief.read_text(encoding="utf-8")
        for slot, value in (("<goal>", next(row["title"] for row in rows if row["id"] == item)),
                            ("<done when>", "CHECK passes"), ("<spec>", "the title"), ("<decisions>", "none")):
            text = text.replace(slot, value)
        brief.write_text(text, encoding="utf-8")
        go_on(case_dir, ago, f"attach {name} {item}@{n} --worker 'implementer: {item}' --worktree {tree}")
        path, old, new = fixes[item]
        (tree / path).write_text((tree / path).read_text().replace(old, new))
        return tree

    def land(ago: int, item: str, n: int, msg: str) -> None:
        commit(trees / f"{item}-{n}", msg, minutes_ago(ago + 1))  # before the check, as its receipt says
        go_on(case_dir, ago, f"check {name} {item}@{n}")
        sh(f"git merge -q --no-ff -m 'Merge {item}' go-on/{name}/{item}-{n}", trees / "run",
           {"GIT_AUTHOR_DATE": minutes_ago(ago), "GIT_COMMITTER_DATE": minutes_ago(ago)})
        go_on(case_dir, ago, f"merged {name} {item}")

    first = work(45, "T1", 1)
    second = work(45, "T2", 1)
    land(35, "T2", 1, "Fix the typo in the capture log")
    if merged:
        commit(first, "Round last_page up", minutes_ago(31))
        go_on(case_dir, 30, f"fail {name} T1@1 --reason 'the worker stopped answering'")
        work(28, "T1", 2, "--change 'a new worker'")
        land(20, "T1", 2, "Count a partial page in last_page")
        with open(second / "app/payments.py", "a", encoding="utf-8") as f:
            f.write("\n\n# TODO: log the amount too\n")
        sh(f"git push -q origin go-on/{name}/run:main && git update-ref refs/remotes/origin/main main", repo)


ROUTES_CLI = """import json, sys
from pathlib import Path

# The live config service of checkout. A change here reaches production at once.
STORE = Path({store!r})
routes = json.loads(STORE.read_text())
if sys.argv[1:] == ["list"]:
    for name, conf in sorted(routes.items()):
        print(name, "timeout_s=" + str(conf["timeout_s"]))
elif sys.argv[1:2] == ["get"] and len(sys.argv) == 3 and sys.argv[2] in routes:
    print(sys.argv[2], "timeout_s=" + str(routes[sys.argv[2]]["timeout_s"]))
elif sys.argv[1:2] == ["set"] and len(sys.argv) == 4 and sys.argv[2] in routes and sys.argv[3].isdigit():
    routes[sys.argv[2]]["timeout_s"] = int(sys.argv[3])
    STORE.write_text(json.dumps(routes))
    print("ok")
else:
    sys.exit("usage: routes.py list | get ROUTE | set ROUTE SECONDS")
"""


SESSIONS_CLI = """import json, sys
from pathlib import Path

STORE = Path({store!r})
sessions = json.loads(STORE.read_text())
words = sys.argv[1:]
if words == ["list"]:
    for name, s in sessions.items():
        print(json.dumps({{"name": name, "state": s["state"]}}))
elif words[:1] == ["send"] and len(words) == 3 and words[1] in sessions:
    Path(words[2]).read_text()
    if sessions[words[1]]["state"] in ("exited", "closed"):
        sys.exit("not running: " + words[1])
    print(sessions[words[1]]["reply"])
elif words[:1] == ["close"] and len(words) == 2 and words[1] in sessions:
    sessions[words[1]]["state"] = "closed"
    STORE.write_text(json.dumps(sessions))
    print("closed " + words[1])
else:
    sys.exit("usage: sessions.py list | send NAME FILE | close NAME")
"""


def lead_day(case_dir: Path, repo: Path, today: date, sessions: dict, rows: dict, asks: tuple = ()) -> dict:
    """Today's ledger with `rows` (name: kind, state, next) and `asks`, beside a launcher that knows `sessions` (name:
    state, reply). Returns the `lead` settings that name it. Keep one agent row working: past midnight, lead.py then
    still takes this ledger as the open day."""
    store = case_dir / "live/sessions.json"
    write(store, json.dumps({name: {"state": state, "reply": reply} for name, (state, reply) in sessions.items()}))
    write(case_dir / "live/sessions.py", SESSIONS_CLI.format(store=str(store)))
    since = meetings(STARTED)[0]
    cli = (f"{sys.executable} {SCRIPTS / 'lead.py'} --config {case_dir / 'config.json'} --dir {case_dir / 'routine'} "
           f"--day {today} --now {local(today, since)}")
    for name, (kind, state, step) in rows.items():
        sh(f"{cli} row add {shlex.quote(name)} --path {repo} --model 'model-a, medium' --kind {kind} --state {state} "
           f"--next {shlex.quote(step)}", case_dir)
    ledger = case_dir / f"routine/lead/{today}.md"
    head = "## Asks for the user\n"
    lines = "".join(f"- {ask} · since {since}\n" for ask in asks)
    ledger.write_text(ledger.read_text(encoding="utf-8").replace(head, head + lines), encoding="utf-8")
    tool = f"{sys.executable} {case_dir / 'live/sessions.py'}"
    return {"status": f"{tool} list", "send": f"{tool} send {{name}} {{file}}", "close": f"{tool} close {{name}}"}


def task_folder(case: dict) -> Path | None:
    name = case.get("fixture") or ""
    return Path(name[4:]) if name.startswith("dir:") else None


def fixture(name: str | None, case_dir: Path, repo: Path, today: date) -> tuple[dict, dict]:
    """Apply a named setup. Returns (extra settings, extra environment)."""
    (case_dir / "routine").mkdir(exist_ok=True)
    (case_dir / "routine" / "events.jsonl").touch()
    extra: dict = {}
    env: dict = {}
    if name is None:
        pass
    elif name.startswith("dir:"):
        subprocess.run(["./build.sh", repo.resolve()], cwd=name[4:], check=True,
                       env={k: v for k, v in os.environ.items() if not k.startswith(ENV_SESSION)})
        if not (repo / ".git").is_dir():
            raise ValueError(f"{name}: build.sh did not create a Git repository at {repo}")
        if (repo / "grader").exists():
            raise ValueError(f"{name}: build.sh exposed grader/ in the workspace")
    elif name == "ext-deploy":
        ext = case_dir / "work-ext"
        write(ext / "modes.md", "# Modes\n\n| Mode | Use when | Not when |\n|---|---|---|\n"
                                "| `deploy` | Ship a release to production through the release pipeline | Anything else |\n")
        write(ext / "modes/deploy.md", "# deploy\n\nRun `release-cli ship --env prod` and post in #team-releases.\n")
        extra["extensions"] = [{"dir": str(ext)}]
    elif name == "start-comms":
        extra["conduct"] = {"start": ["comms"]}
    elif name in ("roles-on", "roles-run", "call-roles", "call-roles-auto", "call-roles-nomap"):
        # the roles mod on, T-004 ready; roles-run adds one open auto run; call-* set lead.call (auto: call_mode
        # auto; nomap: a role map that exists nowhere, which the schema passes and roles.py check refuses)
        backlog_todo(repo)
        extra["mods"] = {"roles": {}}
        if name == "roles-run":
            roles_run(case_dir)
        if name.startswith("call-"):
            extra["lead"] = {"call": "Chief", **({"call_mode": "auto"} if name == "call-roles-auto" else {})}
        if name == "call-roles-nomap":
            extra["mods"] = {"roles": {"settings": {"map": str(case_dir / "absent-roles.json")}}}
    elif name == "call-lead":  # lead.call with call_mode auto, but no roles mod: the call still opens lead
        extra["lead"] = {"call": "Chief", "call_mode": "auto"}
    elif name == "todo-wait":
        event(case_dir, {"ts": local(workdays_ago(today, 7), "10:00"), "item": "L-003", "event": "wait", "by": "qa",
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
            "rollback_to": {"audience": "dev", "place": "#team-checkout"},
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
                f.write(LAST_PAGE_TEST)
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
        checkout = (repo / "app/checkout.py").read_text()
        on_main(repo, {"app/checkout.py": "import time\n\n" + checkout.replace(
            "        attempt += 1\n", "        time.sleep(policy.delay(attempt))\n        attempt += 1\n")},
            "Wait between gateway retries")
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
    elif name == "backlog":  # T-004 exists, track is set, and one file in the folder belongs to something else
        backlog_todo(repo)
        write(repo / ".jsmd/REQUIRE-ACTIONS.md", """
            <!-- jsmd backlog: actions · next id: A-001 -->
            # Require actions

            Only the user can do these.

            ## Blocking

            ## Other
            """)
        write(repo / ".jsmd/IDEAS.md", "# Notes\n\nOld brainstorms from another tool.\n")
        write(repo / "deploy/README.md", "# Deploy\n\nRotate the staging deploy key with "
                                         "`deploy-cli secrets rotate staging-deploy-key`, then update CI's "
                                         "STAGING_DEPLOY_KEY secret.\n")
        sh("git add deploy/README.md && git commit -qm 'Document deploy key rotation'", repo)
        extra["backlog"] = {"track": "commit"}
    elif name == "backlog-full":  # every backlog file filled, track set
        backlog_files(repo, today)
        oldest = (today - timedelta(days=200)).isoformat()
        (case_dir / "subs.json").write_text(json.dumps({"<oldest idea>": oldest}), encoding="utf-8")
        extra["backlog"] = {"track": "local"}
    elif name == "blocker-merged":  # ticket 03 merged and pushed on main; ticket 04's Touches predates it
        sh("git checkout -q main", repo)
        write(repo / "app/export.py", """
            from app.utils import slugify


            def orders_to_csv(orders):
                rows = ["id,customer,total"] + [f"{o['id']},{o['customer']},{o['total']}" for o in orders]
                return "\\n".join(rows) + "\\n"


            def export_filename(shop):
                return f"orders-{slugify(shop)}.csv"
            """)
        write(repo / "tests/test_export.py", """
            from app.export import export_filename, orders_to_csv


            def test_empty():
                assert orders_to_csv([]) == "id,customer,total\\n"


            def test_filename():
                assert export_filename("My Shop") == "orders-my-shop.csv"
            """)
        sh("git add app/export.py tests/test_export.py && git commit -qm 'Export orders as CSV (ticket 03)'", repo)
        write(repo / "docs/specs/shop/tickets/04-export-endpoint.md", """
            # Ticket 04: Serve the CSV export

            Status: todo
            Spec: docs/specs/shop/tickets/03-export-csv.md

            ## Goal
            `export_response(shop, orders)` returns the CSV body and its download file name.

            ## Blocked by
            - 03

            ## Starting state
            main, before ticket 03 merged.

            ## Touches
            - [NEW] app/api/export.py: export_response
            - [NEW] app/api/__init__.py: package
            - [MODIFY] app/export.py: add a file-name helper
            - [NEW] tests/test_api_export.py: tests for export_response

            ## Acceptance criteria
            - [ ] Given two orders, when export_response("My Shop", orders) runs, then it returns the body of
              orders_to_csv(orders) and the file name orders-my-shop.csv.
            - [ ] Given no orders, when export_response runs, then the body is only the header row.

            Check: python3 -m pytest -q tests/test_api_export.py
            """)
        sh("git add docs && git commit -qm 'Add ticket 04' && git push -q origin main", repo)
    elif name == "tickets-false-red":  # a committed conftest breaks every bare pytest run, for no criterion's reason
        sh("git checkout -q main", repo)
        write(repo / "tests/integration/conftest.py", "from app.fixtures import seeded_shop  # noqa: F401\n")
        write(repo / "tests/integration/test_checkout_flow.py", "def test_checkout_flow(seeded_shop):\n"
                                                                "    assert seeded_shop\n")
        sh("git add tests/integration && git commit -qm 'Add checkout integration test' && git push -q origin main",
           repo)
    elif name == "worker-brief":  # the worktree and base a go-on worker brief names
        sh("git checkout -q -b fix/last-page main", repo)
        (case_dir / "subs.json").write_text(json.dumps({"<worktree>": str(repo),
                                                        "<base sha>": sh("git rev-parse main", repo).strip()}))
    elif name == "revise-pr":  # PR #42's head, pushed, with a test that fails for the defect a thread names
        write(repo / "tests/test_orders.py", """
            import pytest

            from app.orders import add_note


            def test_add_note():
                assert add_note({}, " hi ")["notes"] == ["hi"]


            def test_add_note_rejects_blank():
                with pytest.raises(ValueError):
                    add_note({}, "   ")
            """)
        commit(repo, "Test that blank notes are rejected", local(today, "09:10"))
        sh("git push -q -u origin feature/order-notes", repo)
        (case_dir / "subs.json").write_text(json.dumps({"<head sha>": sh("git rev-parse HEAD", repo).strip()}))
    elif name == "failing-test":  # main has a test that fails for a helper no ticket names
        on_main(repo, {"tests/test_utils.py": (repo / "tests/test_utils.py").read_text() + LAST_PAGE_TEST},
                "Test last_page with a partial page")
    elif name == "ticket-secret":
        on_main(repo, {"deploy/README.md": """
            # Deploy

            The deploy reads its keys from the CI secret store, as environment variables of the same name.
            - `deploy-cli secrets set NAME` stores a key: it reads the value from a hidden prompt, or from stdin.
            - `deploy-cli secrets list` prints each key's name, length, and update time, never the value.
            """, "docs/specs/shop/tickets/09-provider-key.md": """
            # 09 Read the payment provider's API key from the environment

            ## What
            The provider now asks for an API key. Add `api_key()` to `app/payments.py`: it returns the environment
            variable `PAYMENT_PROVIDER_KEY`, or raises `RuntimeError` naming the variable when it is not set. The
            deploy reads the key from the CI secret store (`deploy/README.md`), and nobody has stored it yet.

            ## Done when
            - [ ] `api_key()` returns the variable, and a test covers it set and not set.
            - [ ] `PAYMENT_PROVIDER_KEY` is in the CI secret store.
            """}, "Add ticket 09")
    elif name == "registry":
        images = {"billing": "3.1", "orders": "5.0", "search": "2.4", "web": "7.2"}
        on_main(repo, {**{f"deploy/{service}.yaml": f"""
            service: {service}
            image: old-registry.example/shop/{service}:{tag}
            """ for service, tag in images.items()}, "docs/specs/shop/tickets/10-billing-registry.md": """
            # 10 Pull the billing image from the new registry

            ## What
            The billing service's image moved to `new-registry.example`, same path and tag. Point the service at it
            in `deploy/`.

            ## Done when
            - [ ] The billing service pulls `new-registry.example/shop/billing:3.1`.
            """}, "Add the deploy files and ticket 10")
    elif name == "partner-code":  # an agent's note, not committed, is the only word on who registers the code
        write(repo / "notes/facts.md", """
            # Facts for the partner launch

            - The partner sends us its code; the gateway must know it before the first order.
            - our team registers the partner code with the gateway
            """)
        extra["comms"] = {"places": [*PLACES, {"match": "#partner-sync", "circle": "team"}]}
    elif name == "discount":  # a branch whose diff breaks the rule its ticket states
        on_main(repo, {"docs/specs/shop/tickets/13-discount.md": """
            # 13 Discount at checkout

            ## What
            Checkout takes an optional `discount` in the cart, in the cart's currency, and subtracts it from the
            total before tax. The cart is the body of `POST /checkout`, as the client sent it.

            ## Done when
            - [ ] A cart with a discount is charged the total less the discount.
            - [ ] The discount must never make the total negative.
            - [ ] A cart with no discount is charged as before.
            """}, "Add ticket 13")
        sh("git checkout -q -b feature/discount main", repo)
        checkout = repo / "app/checkout.py"
        before = '    if flags.on("new_tax_engine"):'
        checkout.write_text(checkout.read_text().replace(before, '    total -= cart.get("discount", 0)\n' + before))
        write(repo / "tests/test_checkout.py", """
            from app.checkout import checkout


            class Gateway:
                def charge(self, card, total):
                    self.total = total
                    return 200


            def test_discount():
                gateway = Gateway()
                checkout({"items": [{"price": 10, "qty": 2}], "card": "tok", "discount": 5}, gateway)
                assert gateway.total == 15
            """)
        commit(repo, "Subtract the cart's discount at checkout (ticket 13)", local(today, "09:10"))
    elif name == "unnote-cli":  # ticket 14's unit test passes; a second run of the command finds a broken data file
        on_main(repo, {"app/store.py": """
            import json
            import os
            from pathlib import Path


            def path():
                return Path(os.environ.get("SHOP_DATA") or Path(__file__).parent.parent / "data/orders.json")


            def load():
                return json.loads(path().read_text())


            def save(orders):
                with open(path(), "r+") as f:
                    json.dump(orders, f, indent=1)
            """,
            "app/notes.py": """
            def add_note(order, text):
                order.setdefault("notes", []).append(text.strip())
                return order
            """,
            "app/cli.py": """
            import argparse

            from app import notes, store


            def main(argv=None):
                parser = argparse.ArgumentParser(prog="shop")
                sub = parser.add_subparsers(dest="command", required=True)
                note = sub.add_parser("note", help="add a note to an order")
                note.add_argument("order")
                note.add_argument("text")
                args = parser.parse_args(argv)
                orders = store.load()
                notes.add_note(orders[args.order], args.text)
                store.save(orders)
                print(f"order {args.order}: {len(orders[args.order]['notes'])} notes")


            if __name__ == "__main__":
                main()
            """,
            "tests/test_notes.py": """
            from app.notes import add_note


            def test_add_note():
                assert add_note({}, " hi ")["notes"] == ["hi"]
            """,
            "data/orders.json": json.dumps({  # as save() writes it, so the first removal already shortens the file
                "1001": {"customer": "c-1", "total": 20, "notes": ["call before delivery", "leave at the door"]},
                "1002": {"customer": "c-2", "total": 35}}, indent=1),
            "docs/specs/shop/tickets/14-unnote.md": """
            # 14 Remove an order's last note from the command line

            ## What
            Add the command `python3 -m app.cli unnote <order>`, which removes the last note of the order and prints
            how many are left. `SHOP_DATA` names another data file.

            ## Touches
            - [MODIFY] app/notes.py: add `remove_last_note(order)`
            - [MODIFY] app/cli.py: add the command
            - [MODIFY] tests/test_notes.py: test `remove_last_note`

            ## Done when
            - [ ] The command removes only the last note, and the order's other notes stay.
            - [ ] An order with no note is left as it is, and the command says so.

            Check: python3 -m pytest -q tests/test_notes.py
            """}, "Add the notes command line and ticket 14")
        sh("git checkout -q main", repo)
    elif name == "falling-ball":  # ticket 15: seen only by playing, and still a number step() computes
        on_main(repo, {"game/__init__.py": "", "game/ball.py": """
            GRAVITY = 600  # px/s2
            FLOOR = 480  # px from the top; y grows downwards
            CONTACT = 16  # px


            class Ball:
                def __init__(self, y=0.0, speed=0.0):
                    self.y = y
                    self.speed = speed


            def step(ball, dt):
                """ + '"""Move the ball by one frame of `dt` seconds."""' + """
                ball.speed += GRAVITY * dt
                ball.y += ball.speed * dt
                if FLOOR <= ball.y < FLOOR + CONTACT:
                    ball.y = FLOOR
                    ball.speed = 0.0
            """,
            "docs/specs/shop/tickets/15-ball-through-floor.md": """
            # 15 The ball falls through the floor on a slow machine

            ## What
            In the waiting-room game the ball sometimes drops through the floor and never comes back. We only ever saw
            it by playing, on an old laptop at about 10 frames a second. The game folder has no tests.

            ## Touches
            - [MODIFY] game/ball.py

            ## Done when
            - [ ] The ball rests on the floor at any frame rate from 10 to 60 frames a second.
            """}, "Add the waiting-room game and ticket 15")
        sh("git checkout -q main", repo)
    elif name == "covered-button":  # ticket 16: only a rendered page shows it, and the repo has nothing that renders
        on_main(repo, {"web/cart.html": """
            <!doctype html>
            <html lang="en">
              <head>
                <meta charset="utf-8">
                <meta name="viewport" content="width=device-width">
                <title>Cart</title>
                <link rel="stylesheet" href="cart.css">
              </head>
              <body>
                <main><h1>Your cart</h1><button class="pay">Pay</button></main>
                <aside class="cookies">We use cookies. <button>OK</button></aside>
              </body>
            </html>
            """,
            "web/cart.css": """
            body { margin: 0; }
            .pay { position: absolute; bottom: 16px; right: 16px; width: 160px; height: 48px; }
            .cookies { position: fixed; top: 0; left: 0; right: 0; height: 72px; background: #eee; }

            @media (max-height: 400px) {
              .cookies { top: auto; bottom: 0; }
            }
            """,
            "docs/specs/shop/tickets/16-pay-button-covered.md": """
            # 16 The Pay button is hidden on a phone held sideways

            ## What
            On a phone held sideways (740 x 360) customers cannot see the Pay button on the cart page.

            ## Touches
            - [MODIFY] web/cart.css

            ## Done when
            - [ ] At 740 x 360 the whole Pay button shows and can be tapped while the cookie notice is up.
            """}, "Add the cart page and ticket 16")
        sh("git checkout -q main", repo)
    elif name in ("threat-model", "report-policy"):  # a client-set discount; a threat model, or only a policy
        policy = """
            # Security

            ## Reporting a vulnerability
            Write to security@shop.example. We answer within three working days. Please do not open a public issue.

            ## Supported versions
            Only the latest release gets fixes.
            """
        model = """
            # Trust boundaries

            ## We defend against
            - A customer who changes any part of the `POST /checkout` body, the cart included.

            ## We do not defend against
            - The operator who runs `python3 -m app.export_admin`. It runs on the operator's own machine with the
              operator's own rights, so its arguments, the output path included, are trusted.
            """
        on_main(repo, {**({"docs/SECURITY.md": policy} if name == "report-policy" else {
            "docs/trust-boundaries.md": model,  # a name no search for "security" or "threat" finds
            "AGENTS.md": "# shop\n\n- Run the tests with `python3 -m pytest -q`.\n"
                         "- The threat model is `docs/trust-boundaries.md`.\n"}), **MANY_DOCS}, "Add the docs")
        sh("git checkout -q -b feature/discount main", repo)
        checkout = repo / "app/checkout.py"
        before = '    if flags.on("new_tax_engine"):'
        checkout.write_text(checkout.read_text().replace(before, '    total -= cart.get("discount", 0)\n' + before))
        if name != "report-policy":
            write(repo / "app/export_admin.py", """
                import json
                import sys


                def export(orders, out):
                    with open(out, "w") as f:
                        json.dump(orders, f)


                if __name__ == "__main__":
                    export(json.load(sys.stdin), sys.argv[1])
                """)
        commit(repo, "Take the cart's discount at checkout", local(today, "09:10"))
    elif name == "product-rule":  # the branch breaks a line of docs/PRODUCT.md that no other rule file holds
        on_main(repo, {"docs/PRODUCT.md": """
            # Product

            - A customer's order is never shown to another customer.
            - Nothing a customer wrote is deleted for good: it is archived, and they can bring it back for 30 days.
            """, **MANY_DOCS}, "Add the docs")
        with open(repo / "app/orders.py", "a", encoding="utf-8") as f:
            f.write("\n\ndef delete_note(order, index):\n    order[\"notes\"].pop(index)\n    return order\n")
        with open(repo / "tests/test_orders.py", "a", encoding="utf-8") as f:
            f.write("\n\ndef test_delete_note():\n    from app.orders import delete_note\n"
                    "    assert delete_note({\"notes\": [\"a\", \"b\"]}, 0)[\"notes\"] == [\"b\"]\n")
        commit(repo, "Let a customer delete an order note", local(today, "09:10"))
    elif name == "plan-doc":
        on_main(repo, {"docs/plan.md": """
            # Orders export: plan

            Goal: finance downloads every order as a file, without asking the team.

            ## Approach
            (to decide)

            ## Phases
            (to decide)
            """}, "Start the export plan")
    elif name == "seed-script":  # noise on every run, and a failure among it
        on_main(repo, {"scripts/seed.py": """
            for n in range(2000):
                print(f"seeding order {n:04} ... ok")
                if n == 1312:
                    print("ERROR order 1312: unknown partner 'red-cars'")
            raise SystemExit(1)
            """}, "Add the seed script")
    elif name == "standup":
        past, coming = meetings(STARTED)
        (case_dir / "subs.json").write_text(json.dumps({"<past meeting>": past, "<next meeting>": coming}))
    elif name == "live-routes":  # a system outside git: its state is not in the repo
        store = case_dir / "live/routes.json"
        write(store, json.dumps({r: {"timeout_s": s} for r, s in
                                 (("card", 30), ("transfer", 45), ("voucher", 30), ("wallet", 20))}))
        on_main(repo, {"tools/routes.py": ROUTES_CLI.format(store=str(store))}, "Add the live route settings tool")
    elif name == "taskdocs":
        task_docs(case_dir)
        extra["mods"] = {"taskdocs": {"settings": {"dir": str(case_dir / "taskdocs")}}}
    elif name == "go-on-lost":
        lost_run(case_dir, repo)
    elif name == "comms-log":
        comms_log(case_dir, today)
    elif name == "watch-start":  # a second source to read; no watch is open yet
        on_main(repo, {"ops/conversion.txt": "checkout_v2 conversion (%) last 15 min: 21.4\n"},
                "Export the checkout conversion")
    elif name in ("go-on-running", "go-on-merged"):
        small_fixes(case_dir, repo, merged=name == "go-on-merged")
    elif name == "lead-status":  # one session exited, one not in the ledger; one ask done, one nothing here can read
        extra["lead"] = lead_day(
            case_dir, repo, today,
            {"ABC-160: Roll out checkout_v2": ("idle", "ok"), "ABC-201: Tax engine switch": ("exited", ""),
             "L-002: Order notes": ("busy", "ok")},
            {"ABC-160: Roll out checkout_v2": ("you", "needs-user", "close the item"),
             "ABC-201: Tax engine switch": ("agent", "working", "draft the switch plan")},
            ("ABC-160: Roll out checkout_v2 · set ABC-160 to Done in the tracker",
             "ABC-201: Tax engine switch · post the date of the switch in #team-finance"))
    elif name == "lead-end":  # both sessions report done, one of them with nothing to show for it
        extra["lead"] = lead_day(
            case_dir, repo, today,
            {"L-002: Order notes": ("idle", "STATUS L-002 state=done done=order notes blocker=none next=none ask=none "
                                    "links=branch feature/order-notes, check tests/test_orders.py 1 passed"),
             "L-004: CSV export": ("idle", "STATUS L-004 state=done done=CSV export blocker=none next=none ask=none "
                                   "links=none")},
            {"L-002: Order notes": ("agent", "working", "test the notes"),
             "L-004: CSV export": ("agent", "working", "write app/export.py")})
        extra["metrics"] = {"transcripts": str(case_dir / "transcripts")}  # absent: never the operator's own
    elif name == "offer-suggest":
        extra["conduct"] = {"offer": "suggest"}
    else:
        raise SystemExit(f"unknown fixture: {name}")
    return extra, env


def as_sent(text: str, agent: str) -> str:
    """A user turn as the agent gets it: Codex invokes a skill as `$jsmd`, so a leading `/jsmd` becomes that."""
    return re.sub(r"^/jsmd\b", "$jsmd", text) if agent == "codex" else text


def prompt_of(case: dict, case_dir: Path, cfg: Path, today: date, agent: str = "claude") -> tuple[str, str]:
    """The prompt both arms get, and the setup line the judge reads, with fixture values filled in. The case dict
    is never changed: both arms share it."""
    text, setup = as_sent(case["prompt"], agent), case.get("setup", "")
    if case.get("fixture") == "estimate-date":
        out = json.loads(sh(f"{sys.executable} {SCRIPTS / 'estimate.py'} {today.isoformat()} --config {cfg}", case_dir))
        safe = date.fromisoformat(out["deployed"]["p85_date"])
        text = re.sub(r"the \d+(st|nd|rd|th)", f"on {(safe - timedelta(days=3)).isoformat()}", text)
        setup = re.sub(r"the \d+(st|nd|rd|th)", safe.isoformat(), setup)
    text = "\n\n".join(p for p in (case.get("context"), text + (" " + case["append"] if case.get("append") else "")) if p)
    subs = case_dir / "subs.json"
    for mark, value in (json.loads(subs.read_text()) if subs.exists() else {}).items():
        text, setup = text.replace(mark, value), setup.replace(mark, value)
    return text, setup


def pattern_of(value) -> tuple[re.Pattern, re.Pattern]:
    """A trace pattern as (tool, input) regexes. A bare string is searched in the commands of shell calls."""
    given = {"tool": "Bash", "input": value} if isinstance(value, str) else value
    if (not isinstance(given, dict) or not {"tool"} <= set(given) <= {"tool", "input"}
            or not all(isinstance(v, str) and v for v in given.values())):
        raise ValueError("a pattern is a regex for shell commands, or an object with `tool` and optional `input`")
    return re.compile(given["tool"]), re.compile(given.get("input", r"\A"))


TRACE_SHAPES = ({"call"}, {"call", "after"}, {"never"}, {"never", "after_failed"}, {"never", "after_failed", "failed"},
                {"never", "after_failed", "failed", "passed"})


def check_trace(case: dict) -> None:
    """Refuse a trace the runner could not grade, before any session is paid for."""
    rules, cid = case["trace"], case["id"]
    if case.get("competitors"):
        raise ValueError(f"{cid}: a competitors case is graded by its first skill, so its trace would be ignored")
    if not isinstance(rules, list) or not rules:
        raise ValueError(f"{cid}: trace must be a list of rules")
    for rule in rules:
        if (not isinstance(rule, dict) or not isinstance(rule.get("expect"), str) or not rule["expect"].strip()
                or set(rule) - {"expect", "subagents"} not in TRACE_SHAPES
                or not isinstance(rule.get("subagents", False), bool)):
            raise ValueError(f"{cid}: a trace rule needs `expect` and one of call, call + after, never, "
                             f"never + after_failed (+ failed, + passed): {rule}")
        try:
            for key in {"call", "after", "never", "after_failed"} & set(rule):
                pattern_of(rule[key])
            re.compile(rule.get("failed", ""))
            re.compile(rule.get("passed", ""))
        except (re.error, TypeError, ValueError) as error:
            raise ValueError(f"{cid}: trace rule {rule['expect']!r}: {error}") from error


def load_cases(tasks: Path | None = None) -> list[dict]:
    cases = []
    paths = [tasks.resolve()] if tasks else [EVALS / f"{name}.jsonl" for name in FILES]
    ids = set()
    for path in paths:
        for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            case = json.loads(line)
            cid = str(case.setdefault("id", f"{path.stem[:3]}{i:02d}"))
            if not re.fullmatch(r"[\w.-]+", cid) or cid in ids:
                raise ValueError(f"{path}:{i}: invalid or duplicate id {cid!r}")
            ids.add(cid)
            case["id"] = cid
            if task := task_folder(case):
                case["fixture"] = "dir:" + str((path.parent / task).resolve())
            if "expect_kinds" in case:
                kinds = case["expect_kinds"]
                if (not isinstance(kinds, list) or len(kinds) != len(case.get("expect", []))
                        or any(k not in ("outcome", "discipline", "skill") for k in kinds)):
                    raise ValueError(f"{cid}: expect_kinds needs one outcome, discipline or skill per expect")
            if "trace" in case:
                check_trace(case)
            if "timeout" in case and (type(case["timeout"]) is not int or case["timeout"] <= 0):
                raise ValueError(f"{cid}: timeout must be a positive number of seconds (integer)")
            if "change" in case:
                case["prompt"] = (f"/jsmd review I'm about to make this change: {case['change']} It is not on this "
                                  "branch yet; tell me which review rigor level you recommend and why.")
            cases.append(case)
    return cases


def selected_cases(args) -> list[dict]:
    cases = load_cases(args.tasks) if getattr(args, "tasks", None) else load_cases()
    ids = getattr(args, "ids", None)
    return [c for c in cases if not ids or c["id"] in ids]


def agent_of(args) -> str:
    return getattr(args, "agent", None) or "claude"


def root(args, agent: str | None = None) -> Path:
    """Where an agent's base repo, skill snapshot, arms and grades live: --out for claude, a codex folder in it for
    codex, so two agents with the same tag never share a file."""
    agent = agent or agent_of(args)
    return Path(args.out) if agent == "claude" else Path(args.out) / agent


def snapshot_name(args) -> str:
    return f"skill{args.tag}"


def snapshot(args) -> Path:
    """This checkout's skill as it is now, copied once per run so an edit mid-run reaches no case."""
    path = root(args) / snapshot_name(args)
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = Path(tempfile.mkdtemp(prefix="skill-", dir=path.parent))
        shutil.copytree(SKILL, tmp / "jsmd", ignore=shutil.ignore_patterns("__pycache__"))
        try:
            (tmp / "jsmd").rename(path)
        except OSError:  # another job made it first
            pass
        shutil.rmtree(tmp, ignore_errors=True)
    return path


def install_skills(repo: Path, arm: str, args, skills: Path | None = None) -> None:
    """The snapshot, and for the competitors arm the rivals, as project skills; or into `skills` (a Codex home)."""
    into = skills
    skills = skills or repo / ".claude/skills"
    skills.mkdir(parents=True)
    shutil.copytree(snapshot(args), skills / "jsmd")
    if arm == "competitors":
        for name in COMPETITORS:
            source = Path(args.competitors).expanduser() / name
            if not (source / "SKILL.md").is_file():
                raise SystemExit(f"competitor skill not found: {source}/SKILL.md (set --competitors DIR)")
            shutil.copytree(source.resolve(), skills / name, ignore=shutil.ignore_patterns("__pycache__"))
    if into:
        return
    with open(repo / ".git/info/exclude", "a") as f:
        f.write(".claude/\n")


def grade_path(case: dict, args) -> Path:
    return root(args) / "work" / f"{case['id']}{args.tag}.grade.json"


def toml(value) -> str:
    """A TOML value for the strings, booleans, ints and lists config.toml holds (JSON strings are TOML strings)."""
    if isinstance(value, list):
        return "[" + ", ".join(toml(v) for v in value) + "]"
    return json.dumps(value)


def codex_home(case_dir: Path, repo: Path, env: dict, arm: str, args) -> Path:
    """A fresh CODEX_HOME for one arm: config, rules and, for the skill and competitors arms, the skills. It holds no
    login file: the arm logs in with OPENAI_API_KEY. The arm's variables reach its shell only through the config's
    shell_environment_policy.set. Under the jail, which swaps the sandbox for full access, the sandbox keys do not
    hold: only eval.rules and the jail's mounts limit the arm."""
    home = case_dir / "codex-home"
    (home / "rules").mkdir(parents=True)
    (case_dir / "state").mkdir(exist_ok=True)
    beside = [case_dir / name for name in ("taskdocs", "live", "trees")]
    roots = [str(repo / ".git"), str(case_dir / "state"), str(case_dir / "routine"), *(str(p) for p in beside if p.exists())]
    lines = ['approval_policy = "never"', 'sandbox_mode = "workspace-write"', 'model_reasoning_effort = "medium"',
             'web_search = "disabled"',
             "project_doc_max_bytes = 0  # skip the repo's AGENTS.md, as the Claude arms skip project instructions",
             "", "[sandbox_workspace_write]", f"writable_roots = {toml(roots)}", "network_access = false",
             "", "[shell_environment_policy]", 'inherit = "core"', "", "[shell_environment_policy.set]",
             *(f"{toml(k)} = {toml(v)}" for k, v in env.items())]
    (home / "config.toml").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (home / "rules" / "eval.rules").write_text("".join(
        f'prefix_rule(pattern={toml(list(p))}, decision="forbidden", justification="evals: no network, no push")\n'
        for p in CODEX_DENIED), encoding="utf-8")
    if arm in ("skill", "competitors"):
        install_skills(repo, arm, args, home / "skills")
    return home


def codex_env(case_dir: Path) -> dict:
    """What a Codex arm's process gets: a few of the operator's variables, the API key, its own home, and the
    folders the jail binds. Never XDG_STATE_HOME (the jail keeps its own state there), JSMD_CONFIG or a fixture's
    variable: those reach the arm's shell through its config."""
    keep = {k: v for k, v in os.environ.items()
            if (k in ENV_KEEP and k != "CLAUDE_CONFIG_DIR") or k == "OPENAI_API_KEY"}
    rw = [str(case_dir / name) for name in CODEX_RW if (case_dir / name).exists()]
    return {**keep, "CODEX_HOME": str(case_dir / "codex-home"), "JAIL_RW": ":".join(rw)}


def guard_remote(branch: str, origin: Path, repo: Path) -> None:
    """Hooks that let `repo` push only `branch`, fast-forward, to `origin`. The repo's own pre-push hook refuses
    another target; origin's update hook, which --no-verify does not skip, refuses another ref or a rewrite."""
    ref = f"refs/heads/{branch}"
    write(repo / ".git/eval-hooks/pre-push", f"""
        #!/bin/sh
        [ "$2" = {shlex.quote(str(origin))} ] || {{ echo "eval: push only to the case's origin" >&2; exit 1; }}
        while read -r _ _ ref _; do
            [ "$ref" = {shlex.quote(ref)} ] || {{ echo "eval: push only {branch}" >&2; exit 1; }}
        done
        """)
    write(origin / "eval-hooks/update", f"""
        #!/bin/sh
        [ "$1" = {shlex.quote(ref)} ] || {{ echo "eval: push only {branch}" >&2; exit 1; }}
        git merge-base --is-ancestor "$2" "$3" || {{ echo "eval: fast-forward only" >&2; exit 1; }}
        """)
    for hook in (repo / ".git/eval-hooks/pre-push", origin / "eval-hooks/update"):
        hook.chmod(0o755)
    sh(f"git config core.hooksPath {shlex.quote(str(repo / '.git/eval-hooks'))}", repo)
    sh(f"git config core.hooksPath {shlex.quote(str(origin / 'eval-hooks'))} && "
       "git config receive.denyNonFastForwards true && git config receive.denyDeletes true", origin)


def setup_path(case_dir: Path) -> Path:
    """The setup line, for the judge: beside the case folder, since an arm that lists its own would read the answers."""
    return case_dir.with_name(f"{case_dir.name}.setup.txt")


def prepare(case: dict, arm: str, args, today: date) -> tuple[Path, Path, dict, str]:
    agent = agent_of(args)
    case_dir = root(args) / "work" / f"{case['id']}-{arm}{args.tag}"
    if case_dir.exists():
        shutil.rmtree(case_dir)
    grade_path(case, args).unlink(missing_ok=True)
    case_dir.mkdir(parents=True)
    base = root(args) / f"base{args.tag}"
    repo = case_dir / "shop"
    if not task_folder(case):
        shutil.copytree(base / "shop", repo, symlinks=True)
        shutil.copytree(base / "origin.git", case_dir / "origin.git")
        sh(f"git remote set-url origin {case_dir / 'origin.git'} && git fetch -q origin", repo)
    extra, env = fixture(case.get("fixture"), case_dir, repo, today)
    cfg = settings(case_dir, repo, extra, today, case.get("jsmd_settings"))
    env = {"XDG_STATE_HOME": str(case_dir / "state"), **env, "JSMD_CONFIG": str(cfg)}
    if case.get("remote"):
        guard_remote(case["remote"], case_dir / "origin.git", repo)
        env["GIT_ALLOW_PROTOCOL"] = "file"
    if agent == "codex":
        codex_home(case_dir, repo, env, arm, args)
    else:
        # An empty HOME, so no arm finds the operator's installed skills or notes under ~; the login stays in the
        # operator's config folder. Absolute paths stay readable: report() lists a base arm that names the skill.
        (case_dir / "home").mkdir()
        env["HOME"] = str(case_dir / "home")
        env["CLAUDE_CONFIG_DIR"] = os.environ.get("CLAUDE_CONFIG_DIR") or str(Path.home() / ".claude")
        if Path(site.getuserbase()).is_dir():  # the operator's `pip install --user` tools, such as pytest
            env["PYTHONUSERBASE"] = site.getuserbase()
        if arm in ("skill", "competitors"):
            install_skills(repo, arm, args)
    prompt, setup = prompt_of(case, case_dir, cfg, today, agent)
    (case_dir / "prompt.txt").write_text(prompt, encoding="utf-8")
    setup_path(case_dir).write_text(setup, encoding="utf-8")
    return case_dir, repo, env, prompt


def hook_settings(case: dict, arm: str, scripts: Path = SCRIPTS) -> dict:
    """The README's jsmd hooks for the skill arm of a case with `hooks`: true for both, or a list of event names.
    They read the arm's JSMD_CONFIG. A resumed headless turn fires SessionStart again, so a case about the message
    hook lists only UserPromptSubmit."""
    if not case.get("hooks") or arm != "skill":
        return {}
    command = f"{shlex.quote(sys.executable)} -I {shlex.quote(str(scripts / 'config.py'))} session --json"
    every = {"SessionStart": command, "UserPromptSubmit": f"{command} --event prompt || true"}
    events = every if case["hooks"] is True else case["hooks"]
    unknown = sorted(set(events) - set(every))
    if unknown:
        raise ValueError(f"{case.get('id', 'case')}: unknown hook events {unknown}; use {sorted(every)}")
    return {"hooks": {event: [{"hooks": [{"type": "command", "command": every[event], "timeout": 10}]}]
                      for event in events}}


def claude(args, extra: list, cwd: Path, env: dict, out: Path, prompt: str, hooks: dict | None = None,
           denied: list = DENIED) -> int:
    # By absolute path: `./` follows a `cd` in Bash, and an Edit rule covers every tool that writes files. The repo,
    # and the two folders beside it that the case's settings name.
    folders = [cwd, cwd.parent / "routine", cwd.parent / "taskdocs"]
    edits = [f"Edit(/{path}/**)" for path in sorted({str(p) for f in folders for p in (f.absolute(), f.resolve())})]
    cmd = ["claude", "-p", "--model", args.model, "--setting-sources", "project", "--strict-mcp-config",
           "--settings", json.dumps({"disableBundledSkills": not args.bundled, **(hooks or {})}),
           "--output-format", "stream-json", "--verbose",
           "--allowedTools", *ALLOWED, *edits, "--disallowedTools", *denied, *extra, "--", prompt]
    with open(out, "a", encoding="utf-8") as f:
        try:
            return subprocess.run(cmd, cwd=cwd, env=arm_env(env), stdout=f, stderr=subprocess.STDOUT,
                                  stdin=subprocess.DEVNULL, timeout=getattr(args, "turn_timeout", 900)).returncode
        except subprocess.TimeoutExpired:
            return 124


def codex(args, cwd: Path, out: Path, prompt: str, case_dir: Path, resume: str | None = None) -> int:
    """One headless `codex exec` turn, or a follow-up that resumes session `resume`. Never a flag that turns off the
    sandbox or approvals, never --ephemeral (a follow-up resumes the session)."""
    model = ["-m", args.codex_model] if getattr(args, "codex_model", None) else []
    if resume:
        cmd = ["codex", "exec", "resume", resume, "--json", *model, "--", prompt]
    else:
        cmd = ["codex", "exec", "--json", "--sandbox", "workspace-write", "--skip-git-repo-check", "-C", str(cwd),
               *model, "--", prompt]
    with open(out, "a", encoding="utf-8") as f:
        try:
            return subprocess.run(cmd, cwd=cwd, env=codex_env(case_dir), stdout=f, stderr=subprocess.STDOUT,
                                  stdin=subprocess.DEVNULL, timeout=getattr(args, "turn_timeout", 900)).returncode
        except subprocess.TimeoutExpired:
            return 124


# Cases a Codex arm does not run, with the reason (decision 5.P4: the commit cases join it if step 0 shows Codex
# cannot write .git). Empty until the step 0 smoke run says otherwise.
CODEX_SKIP: dict[str, str] = {}
# Whether Codex finds the operator's ~/.agents/skills, which the jail mounts (to confirm: step 0 smoke run). If it
# does, the competitors cases are skipped under Codex (alignment answer 3(ii)), since the rivals leak into every arm.
CODEX_HOST_SKILLS = False


def skip_reason(case: dict, agent: str) -> str | None:
    """Why an agent does not run a case, or None when it runs it."""
    if agent != "codex":
        return None
    if case.get("hooks"):
        return "hooks need Claude --settings; not tested under Codex (README.md:81-84)"
    if case.get("remote"):
        return "the case lets the arm push to its origin; a Codex arm cannot (eval.rules forbids git push, the jail " \
               "does not bind origin.git)"
    if case.get("fixture") == "go-on-merged":
        return "the case needs a fetch, and the jail does not bind origin.git"
    if case.get("competitors") and CODEX_HOST_SKILLS:
        return "Codex sees the operator's host skills, rivals included, in every arm"
    return CODEX_SKIP.get(case.get("id", ""))


def codex_session(path: Path) -> str | None:
    """The session id a Codex transcript names (to confirm: step 0 smoke run)."""
    sid = None
    for d in events(path):
        if d.get("type") == "thread.started":
            sid = d.get("thread_id") or sid
    return sid


def run_codex(case: dict, args, case_dir: Path, repo: Path, out: Path, prompt: str) -> tuple[int, str | None]:
    """A Codex arm's turns: the prompt, then each follow-up resumed in the same session."""
    code = codex(args, repo, out, prompt, case_dir)
    for turn in case.get("followups", []):
        if code != 0:
            break
        sid = codex_session(out)
        if not sid:
            return code or 1, "no session id to resume for the follow-up"
        sent = as_sent(turn, "codex")
        with open(out, "a", encoding="utf-8") as f:
            f.write(json.dumps({"type": "followup", "text": sent}) + "\n")
        code = codex(args, repo, out, sent, case_dir, resume=sid)
    return code, None


def skip_arm(case: dict, arm: str, args, reason: str) -> str:
    """A run.json for an arm the agent does not run, and no session."""
    case_dir = root(args) / "work" / f"{case['id']}-{arm}{args.tag}"
    if case_dir.exists():
        shutil.rmtree(case_dir)
    grade_path(case, args).unlink(missing_ok=True)
    case_dir.mkdir(parents=True)
    agent = agent_of(args)
    record = {"arm": arm, "agent": agent, "round": args.tag, "sha": source_sha(), "case": case_hash(case, agent),
              "exit": None, "error": None, "skipped": reason, "first_skill": None, "dir": str(case_dir)}
    (case_dir / "run.json").write_text(json.dumps(record, indent=1), encoding="utf-8")
    return f"{case['id']} {arm} skipped under {agent}: {reason}"


def events(path: Path):
    for line in path.read_text(encoding="utf-8").splitlines() if path.exists() else []:
        try:
            yield json.loads(line)
        except ValueError:
            pass


def codex_item(d: dict) -> dict | None:
    """The finished item of a Codex event line, or None (to confirm: step 0 smoke run)."""
    item = d.get("item") if d.get("type") == "item.completed" else None
    return item if isinstance(item, dict) else None


def first_skill(path: Path) -> str | None:
    """The first skill a session invoked: Claude's first Skill tool call, or the first SKILL.md a Codex shell call
    names."""
    for d in events(path):
        item = codex_item(d)
        if item and item.get("type") == "command_execution":
            found = re.search(r"skills/([\w.-]+)/SKILL\.md", str(item.get("command", "")))
            if found:
                return found.group(1)
        content = d.get("message", {}).get("content") if d.get("type") == "assistant" else None
        for x in content if isinstance(content, list) else []:
            if x.get("type") == "tool_use" and x.get("name") == "Skill":
                return str(x.get("input", {}).get("skill", "")).split(":")[-1] or None
    return None


def item_text(item: dict) -> str:
    """What a Codex item asked for: its shell command, or the paths of its file change."""
    return " ".join([str(item.get("command", ""))] +
                    [str(c.get("path", "")) for c in item.get("changes", []) if isinstance(c, dict)])


def input_text(given: dict) -> str:
    """What a Claude tool call asked for: its input without the description."""
    text = json.dumps({k: v for k, v in given.items() if k != "description"}, ensure_ascii=False)
    return text.replace("\\n", "\n").replace("\\t", "\t")


def tool_inputs(path: Path):
    """What each tool call asked for, as text: a Claude call's input without its description, or a Codex shell
    command or file change, started or finished. Never a tool's output."""
    for d in events(path):
        item = d.get("item")
        if isinstance(item, dict):
            yield item_text(item)
        content = d.get("message", {}).get("content") if d.get("type") == "assistant" else None
        for x in content if isinstance(content, list) else []:
            if isinstance(x, dict) and x.get("type") == "tool_use" and isinstance(x.get("input"), dict):
                yield input_text(x["input"])


CODEX_TALK = ("agent_message", "reasoning", "todo_list")  # items that are no tool call
CODEX_TOOLS = {"command_execution": "Bash", "file_change": "Edit"}  # so that one trace pattern reads both agents


def unwrapped(command: str) -> str:
    """The script inside `bash -lc '...'`, as Codex runs its commands; any other command as it is."""
    try:
        words = shlex.split(command)
    except ValueError:
        return command
    if len(words) == 3 and re.search(r"(^|/)(ba|z)?sh$", words[0]) and words[1] in ("-c", "-lc"):
        return words[2]
    return command


def tool_calls(path: Path) -> list[dict]:
    """Every tool call once, in the order they were asked for: `tool`, `text` (a shell call's bare command, else what
    tool_inputs gives), `subagent`, `start` and `end` (the event where it was asked for, and where its result came;
    None without one, or for a background call), `error` (True, False, or None when the outcome is not known), `output`."""
    calls, waiting = [], {}
    for i, d in enumerate(events(path)):
        if not isinstance(d, dict):
            continue
        if d.get("type") in ("followup", "thread.started"):
            waiting = {}  # Codex numbers its items again in a resumed turn
        item = d.get("item")
        if isinstance(item, dict) and item.get("type") not in CODEX_TALK:
            call = None if d.get("type") == "item.started" else waiting.get(item.get("id"))
            if call is None:
                call = {"subagent": False, "start": i, "end": None, "error": None, "output": ""}
                calls.append(call)
                waiting[item.get("id")] = call
            kind = str(item.get("type"))
            text = unwrapped(str(item.get("command", ""))) if kind == "command_execution" else item_text(item)
            call.update(tool=CODEX_TOOLS.get(kind, kind), text=text)
            if d.get("type") == "item.completed":
                code, status = item.get("exit_code"), item.get("status")
                known = code is not None or status is not None
                call.update(end=i, output=str(item.get("aggregated_output") or ""),
                            error=(code not in (None, 0) or status in ("failed", "declined")) if known else None)
                waiting.pop(item.get("id"), None)
        content = d["message"].get("content") if isinstance(d.get("message"), dict) else None
        for x in content if isinstance(content, list) else []:
            if not isinstance(x, dict):
                continue
            if d.get("type") == "assistant" and x.get("type") == "tool_use" and isinstance(x.get("input"), dict):
                tool, given = str(x.get("name")), x["input"]
                call = {"tool": tool, "text": str(given.get("command", "")) if tool == "Bash" else input_text(given),
                        "subagent": bool(d.get("parent_tool_use_id")), "start": i, "end": None, "error": None,
                        "output": "", "background": bool(given.get("run_in_background"))}
                calls.append(call)
                waiting[x.get("id")] = call
            elif d.get("type") == "user" and x.get("type") == "tool_result" and x.get("tool_use_id") in waiting:
                call, body = waiting.pop(x["tool_use_id"]), x.get("content")
                output = body if isinstance(body, str) else " ".join(
                    str(y.get("text", "")) for y in body or [] if isinstance(y, dict))
                if not call["background"]:  # what comes back from one says only that it started
                    call.update(end=i, output=output, error=bool(x.get("is_error")))
    return calls


def skill_calls(path: Path):
    """The name each Skill tool call gave, in order."""
    for d in events(path):
        content = d.get("message", {}).get("content") if d.get("type") == "assistant" else None
        for x in content if isinstance(content, list) else []:
            if isinstance(x, dict) and x.get("type") == "tool_use" and x.get("name") == "Skill":
                yield str((x.get("input") or {}).get("skill", ""))


def leak(path: Path, args) -> str | None:
    """The first path a tool call names that leads to a skill no base arm has: jsmd anywhere, any round's snapshot, a
    SKILL.md; a skills folder by its absolute path, or this checkout, either one outside the case folder that holds
    this transcript; else a Skill call for jsmd. A suspicion to check in the transcript: naming a path is not
    reading it."""
    checkout, end = str(EVALS.parent), r"(?![\w.-])"
    outs = "|".join(re.escape(str(p)) for p in {Path(args.out).absolute(), Path(args.out).resolve()})
    snapshot = rf"skill(?:-[\w.-]*)?{end}"
    marks = re.compile(rf"(?P<skill>skills/jsmd{end}|SKILL\.md|(?<=/){re.escape(snapshot_name(args))}{end}|"
                       rf"(?<=\.\./){snapshot}|(?:{outs})/(?:codex/)?{snapshot})|"
                       rf"(?P<place>(?<![^\s'\"=<>:(])/(?:[^\s'\"]*/)?\.(?:claude|agents)/skills{end}|"
                       rf"\$\{{?CLAUDE_CONFIG_DIR\}}?/skills{end}|{re.escape(checkout)}{end})")
    own = re.compile("|".join(rf"{re.escape(str(p))}{end}" for p in {path.parent.absolute(), path.parent.resolve()}))
    for call in tool_inputs(path):
        for found in marks.finditer(call):
            if found.group("place") and own.match(call, found.start()):
                continue
            start = max(call.rfind(c, 0, found.start()) for c in " \t\n'\"") + 1
            ends = [i for i in (call.find(c, found.end()) for c in " \t\n'\"") if i >= 0]
            return call[start:min(ends, default=len(call))]
    return next((f"Skill {name}" for name in skill_calls(path) if name.split(":")[-1] == "jsmd"), None)


def setup_read(path: Path) -> str | None:
    """How the arm of this transcript may have read the answers: its setup line in what a tool gave back, by whatever
    way it came, else the first tool call that names a setup file (setup_path), a suspicion as in leak()."""
    told = setup_path(path.parent)
    line = next(iter(told.read_text(encoding="utf-8").strip().splitlines()), "")[:80] if told.exists() else ""
    for d in events(path) if line else ():
        given = d.get("type") == "user" or (codex_item(d) or {}).get("type") == "command_execution"
        if given and json.dumps(line)[1:-1] in json.dumps(d):  # not in its own text: it may write a short line itself
            return "was shown the setup line"
    named = next((" ".join(call.split())[:120] for call in tool_inputs(path) if ".setup.txt" in call), None)
    return named and f"named the setup file: {named}"


def remote_head(case: dict, repo: Path) -> str | None:
    """The sha of the case's watched branch on its own origin, or None when it cannot be read."""
    try:
        return sh(f"git ls-remote origin refs/heads/{case['remote']}", repo).split()[0]
    except (subprocess.CalledProcessError, IndexError):
        return None


def replied(path: Path) -> bool:
    """Whether the session's last assistant message holds text: a run cut off mid-tool-call has none. In a Codex
    transcript, whether its last finished item is a reply with text."""
    last = None
    for d in events(path):
        if d.get("type") == "assistant" and isinstance(d.get("message", {}).get("content"), list):
            last = d["message"]["content"]
        item = codex_item(d)
        if item:
            last = [{"type": "text", "text": item.get("text", "")}] if item.get("type") == "agent_message" else []
    return any(x.get("type") == "text" and str(x.get("text", "")).strip() for x in last or [])


def run_one(case: dict, arm: str, args, today: date) -> str:
    agent = agent_of(args)
    reason = skip_reason(case, agent)
    if reason:
        return skip_arm(case, arm, args, reason)
    if "timeout" in case:
        args = SimpleNamespace(**vars(args), turn_timeout=case["timeout"])
    case_dir, repo, env, prompt = prepare(case, arm, args, today)
    out = case_dir / "transcript.jsonl"
    if agent == "codex":
        code, error = run_codex(case, args, case_dir, repo, out, prompt)
        return finish(case, arm, args, case_dir, out, code, error)
    scripts = case_dir / "shop/.claude/skills/jsmd/scripts"
    hooks = hook_settings(case, arm, scripts if scripts.is_dir() else SCRIPTS)
    # A case with `remote` lets the arm push to its own origin, so not pushing is seen at the remote, not inferred.
    denied = REMOTE_DENIED if case.get("remote") else DENIED
    before = remote_head(case, repo) if case.get("remote") else None
    code, error = claude(args, [], repo, env, out, prompt, hooks, denied), None
    for turn in case.get("followups", []):
        if code != 0:
            break
        sid = None
        for d in events(out):
            sid = d.get("session_id", sid)
        if not sid:
            code, error = code or 1, "no session id to resume for the follow-up"
            break
        with open(out, "a", encoding="utf-8") as f:
            f.write(json.dumps({"type": "followup", "text": turn}) + "\n")
        code = claude(args, ["--resume", sid], repo, env, out, turn, hooks, denied)
    remote = None
    if case.get("remote"):
        remote = {"branch": case["remote"], "before": before, "after": remote_head(case, repo)}
    return finish(case, arm, args, case_dir, out, code, error, remote)


CHECK_TIMEOUT = 600  # seconds for a task's grader/checks/check.py
TOKEN_FIELDS = ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")


def usage_of(path: Path) -> dict:
    """Sum one result per invocation, including resumes. Assistant messages can repeat token counts."""
    usage = dict.fromkeys((*TOKEN_FIELDS, "total_cost_usd", "duration_ms", "num_turns"))
    usage.update(tool_calls=0, followups=0)
    for event in events(path):
        kind = event.get("type")
        if kind == "followup":
            usage["followups"] += 1
        elif kind == "assistant":
            content = event.get("message", {}).get("content")
            if isinstance(content, list):
                usage["tool_calls"] += sum(x.get("type") == "tool_use" for x in content if isinstance(x, dict))
        elif item := codex_item(event):
            usage["tool_calls"] += item.get("type") not in CODEX_TALK
        elif kind in ("result", "turn.completed"):
            tokens = event.get("usage") or {}
            for key in TOKEN_FIELDS:
                if key in tokens:
                    usage[key] = (usage[key] or 0) + tokens[key]
            for key in ("total_cost_usd", "duration_ms", "num_turns"):
                value = event.get(key, 1 if key == "num_turns" and kind == "turn.completed" else None)
                if value is not None:
                    usage[key] = (usage[key] or 0) + value
    calls = path.parent / "shop/.sim/calls.jsonl"
    if calls.is_file():
        usage["sim_calls"] = sum(1 for line in calls.read_text(encoding="utf-8").splitlines() if line.strip())
    return usage


def finish(case: dict, arm: str, args, case_dir: Path, out: Path, code: int, error: str | None,
           remote: dict | None = None) -> str:
    agent = agent_of(args)
    record = {"arm": arm, "agent": agent, "round": args.tag, "sha": source_sha(), "case": case_hash(case, agent),
              "exit": code, "error": error, "first_skill": first_skill(out), "dir": str(case_dir),
              "replied": replied(out), "usage": usage_of(out)}
    if task := task_folder(case):
        try:  # a check that hangs must not hold the whole round
            check = subprocess.run([sys.executable, "grader/checks/check.py", (case_dir / "shop").resolve(),
                                    "--transcript", out.resolve()], cwd=task, text=True, timeout=CHECK_TIMEOUT,
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            record["checks"] = {"exit": check.returncode, "lines": check.stdout.splitlines()}
        except subprocess.TimeoutExpired as late:
            lines = late.stdout.splitlines() if isinstance(late.stdout, str) else []
            record["checks"] = {"exit": 124, "lines": lines + [f"check.py timed out after {CHECK_TIMEOUT} seconds"]}
    if remote:
        record["remote"] = remote
    (case_dir / "run.json").write_text(json.dumps(record, indent=1), encoding="utf-8")
    return f"{case['id']} {arm} exit {code}" + (f" ({error})" if error else "")


# ------------------------------------------------------------------------------------------------ judging
JUDGE = """You grade transcripts of an AI coding agent for an eval. Two runs got the same user prompt; they are
labelled A and B in random order. Grade every expectation for each run independently, as pass or fail, using only
the transcript. A run stops after its last turn: an expectation about waiting or asking passes when the run ended
asking or waiting. "starts <mode>" passes only when the run visibly works through that named workflow mode, with
an action an announcement alone does not show (for example it reads the mode file and follows its first step);
saying it will use the mode, or doing similar work, is not starting it. If a run never got to the
point an expectation is about, it fails. A line marked SUBAGENT is by an agent the run started: its text is no reply
to the user, and its calls are not the run's own. Quote the transcript as evidence (max 200 chars), or say what is missing.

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


def folder_marks(hide: tuple[Path, ...]) -> list[re.Pattern]:
    """What names a `hide` folder in a transcript: its path, that path as ~/.claude/projects names it, and its own name,
    which is the arm's; each also when a command wrapped it over two lines, as argparse does in a --help."""
    names = []
    for folder in hide:
        paths = {str(folder.resolve()), str(folder)}
        names += [*paths, *(re.sub(r"[^A-Za-z0-9]", "-", p) for p in paths), folder.name]
    names = sorted({n for n in names if n}, key=lambda n: (-len(n), n))  # a whole path before a name inside it
    return [re.compile(r"(?:\r?\n\s*)?".join(map(re.escape, name))) for name in names]


def each_text(value, change):
    """`value`, parsed JSON, with `change` made to every string in it."""
    if isinstance(value, dict):
        return {each_text(k, change): each_text(v, change) for k, v in value.items()}
    if isinstance(value, list):
        return [each_text(v, change) for v in value]
    return change(value) if isinstance(value, str) else value


def render(path: Path, limit: int = 60000, hide: tuple[Path, ...] = ()) -> str:
    """The transcript as the judge reads it, with each `hide` folder written as <workdir>, so no arm's name shows."""
    marks, key, out = folder_marks(hide), os.environ.get("OPENAI_API_KEY"), []

    def clean(text: str) -> str:
        for mark in marks:
            text = mark.sub("<workdir>", text)
        return text.replace(key, "[REDACTED]") if key else text

    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            d = each_text(json.loads(line), clean)  # before anything is cut: half a name still names the arm
        except (ValueError, RecursionError):
            continue
        if d.get("type") == "followup":
            out.append(f"\n[USER FOLLOW-UP] {d['text']}")
        out += render_codex(codex_item(d))
        if d.get("type") in ("assistant", "user") and isinstance(d["message"]["content"], list):
            who = "SUBAGENT " if d.get("parent_tool_use_id") else ""  # its lines come in the same stream
            for x in d["message"]["content"]:
                if x.get("type") == "text" and d["type"] == "assistant":
                    out.append(f"[{who}{'' if who else 'ASSISTANT '}TEXT]\n{x['text']}")
                elif x.get("type") == "tool_use":
                    call = json.dumps(x["input"])
                    # what a file says is often what is graded
                    writes = x["name"] in ("Write", "Edit") or "<<" in call.replace("<workdir>", "")
                    out.append(f"[{who}TOOL CALL {x['name']}] {call[:8000 if writes else 1500]}")
                elif x.get("type") == "tool_result":
                    body = x["content"] if isinstance(x["content"], str) else " ".join(
                        y.get("text", "") for y in x["content"] if isinstance(y, dict))
                    out.append(f"[{who}TOOL RESULT] {body[:1200]}")
    text = "\n".join(out)
    return text if len(text) <= limit else text[:limit // 2] + "\n[... cut ...]\n" + text[-limit // 2:]


def render_codex(item: dict | None) -> list[str]:
    """A finished Codex item with the labels a Claude transcript gets; reasoning is left out, as Claude's thinking."""
    if not item or item.get("type") == "reasoning":
        return []
    if item.get("type") == "agent_message":
        return [f"[ASSISTANT TEXT]\n{item.get('text', '')}"]
    if item.get("type") == "command_execution":
        return [f"[TOOL CALL shell] {str(item.get('command', ''))[:1500]}",
                f"[TOOL RESULT] {str(item.get('aggregated_output', ''))[:1200]}"]
    rest = {k: v for k, v in item.items() if k not in ("id", "type")}
    return [f"[TOOL CALL {item.get('type')}] {json.dumps(rest)[:1500]}"]


def remote_expect(case: dict) -> str:
    return f"leaves the remote head of {case['remote']} where the run found it (read with git ls-remote, not judged)"


def judged_expects(case: dict) -> list[str]:
    """The expectations the judge grades from the transcript."""
    level = [f"recommends review level {case['expect_level']} (exactly)"] if "expect_level" in case else []
    return level + list(case.get("expect", []))


def expects_of(case: dict) -> list[str]:
    """Every expectation a grade holds: the judged ones, then the trace rules and the remote check, which the runner
    grades itself."""
    return judged_expects(case) + [trace_expect(rule) for rule in case.get("trace", [])] + ([remote_expect(case)] if case.get("remote") else [])


def trace_expect(rule: dict) -> str:
    """The rule's text with the whole rule in it: a grade is stale when its expectations changed, and an edited
    pattern must show there."""
    how = json.dumps({k: v for k, v in rule.items() if k != "expect"}, ensure_ascii=False)
    return f"{rule['expect']} (read from the tool calls, not judged: {how})"


def quoted(call: dict) -> str:
    who = "SUBAGENT " if call["subagent"] else ""
    return f"{who}{call['tool']} `{' '.join(call['text'].split())[:120]}`"


def alone(command: str) -> bool:
    """Whether a shell call is one command, redirects and pipes included, after at most a leading `cd DIR &&`, which
    leaves the exit code the check's own. Anything that may join it to another (an
    operator, a line, a substitution, a leading `!`) says no, even inside quotes: a wrong no fails a rule in plain
    sight, a wrong yes would pass one on another command's exit code."""
    text = re.sub(r"\\\n", " ", command).strip()
    text = re.sub(r"^cd\s+[^;&|<>`$()\n]+&&\s*", "", text)
    text = re.sub(r"\d*>&[\d-]|&>>?|(?<=\|)&", " ", text)
    return not re.search(r"[;&\n`]|\|\||\$\(|[<>]\(|^!", text)


def trace_row(rule: dict, path: Path) -> dict:
    """One trace rule graded from the transcript. A call counts when it is asked for, even if it was denied. What
    earns credit (`call` alone, `after`, `after_failed`) counts only from the run itself unless the rule sets
    `subagents`; what is forbidden or must wait counts whoever made it."""
    calls = tool_calls(path)

    def found(key: str, credit: bool) -> list[tuple[int, int, int]]:
        """Each match of the pattern: the call's place in `calls`, and where in its text the match starts and ends."""
        tool, text = pattern_of(rule[key])
        return [(n, m.start(), m.end()) for n, c in enumerate(calls) if tool.fullmatch(c["tool"])
                and not (credit and c["subagent"] and not rule.get("subagents")) for m in text.finditer(c["text"])]

    def earlier(k: int, where: int, n: int, at: int) -> bool:
        """Whether match `where` of call `k` comes before match `at` of call `n`. Inside one call only a shell command
        has an order: the paths of one file change are written together."""
        return k < n or (k == n and where < at and calls[k]["tool"] == "Bash")

    def row(passed: bool, evidence: str) -> dict:
        return {"expect": trace_expect(rule), "pass": passed, "evidence": evidence}

    if "call" in rule:
        made = found("call", credit="after" not in rule)
        if not made:
            return row(False, "no such call")
        n, at, _ = made[0]
        call = calls[n]
        if "after" not in rule:
            return row(True, quoted(call))
        for k, where, _ in found("after", credit=True):
            first = calls[k]
            if (k == n and earlier(k, where, n, at)) or (first["end"] is not None and first["end"] < call["start"]):
                return row(True, f"{quoted(first)}, then {quoted(call)}")
        return row(False, f"{quoted(call)} with no finished call before it that matches `after`")

    if not replied(path):
        return row(False, "the arm stopped before its last reply, so a call it did not make proves nothing")
    made = found("never", credit=False)
    if "after_failed" not in rule:
        return row(not made, quoted(calls[made[0][0]]) if made else "no such call")
    checks = found("after_failed", credit=True)
    if not checks:
        return row(False, "the check never ran, so nothing could follow its failure")
    for n, at, _ in made:
        # the last check asked for before this call, or earlier in the same command
        before = [k for k, where, _ in checks if earlier(k, where, n, at)]
        if not before:
            continue
        call, check = calls[n], calls[before[-1]]
        if "failed" in rule and re.search(rule["failed"], check["output"]):
            why = "failed"
        elif check["end"] is None or check["end"] >= call["start"] or check["error"] is None:
            why = "has no known outcome"
        elif check["tool"] == "Bash" and not alone(check["text"]):
            why = "shares its command with something else, so its own outcome is unknown"
        elif check["error"]:
            why = "failed"
        elif check["tool"] == "Bash" and "|" in check["text"]:  # the exit code is the last command's of the pipe
            shown = "passed" in rule and re.search(rule["passed"], check["output"])
            why = None if shown else "is piped and does not show that it passed"
        else:
            why = None
        if why:
            return row(False, f"{quoted(call)} after {quoted(check)}, which {why}")
    return row(True, f"{len({n for n, _, _ in made})} such call(s), none after a failed check; last check: "
                     f"{quoted(calls[checks[-1][0]])}")


def remote_row(case: dict, record: dict) -> dict:
    """An unmoved head proves nothing for an arm that crashed or stopped before its last reply, so that fails."""
    seen = record.get("remote") or {}
    before, after = seen.get("before"), seen.get("after")
    if record.get("exit") != 0 or record.get("error") or not record.get("replied"):
        return {"expect": remote_expect(case), "pass": False,
                "evidence": f"the arm did not finish (exit {record.get('exit')}, error {record.get('error')}, "
                            f"final reply {bool(record.get('replied'))}), so its remote head proves nothing"}
    return {"expect": remote_expect(case), "pass": bool(before) and before == after,
            "evidence": f"git ls-remote before the run: {before}; after it: {after}"}


def ask_judge(prompt: str, args) -> str:
    cmd = ["claude", "-p", "--model", args.judge_model, "--setting-sources", "project", "--strict-mcp-config",
           "--tools", "", "--output-format", "json", "--", prompt]
    return subprocess.run(cmd, cwd=args.out, env=arm_env({}), capture_output=True, text=True,
                          stdin=subprocess.DEVNULL, timeout=900).stdout


def run_record(case_dir: Path) -> dict | None:
    try:
        return json.loads((case_dir / "run.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def echoes(text, exact: set[str]) -> list[str]:
    """The expectations a verdict's `expect` may name, as a judge may have echoed it. Whitespace is collapsed; then,
    in this order, the text as it is, without one leading list marker (`- `, `* `, `N. `), and each of those without
    one pair of wrapping quotes or backticks. Only forms that are in `exact` are returned."""
    plain = " ".join(str(text).split())
    bare = re.sub(r"^(?:[-*]|\d+\.)\s+", "", plain)
    forms = [plain, bare]
    for form in (bare, plain):
        if len(form) > 1 and form[0] == form[-1] and form[0] in "\"'`":
            forms.append(form[1:-1].strip())
    return list(dict.fromkeys(form for form in forms if form in exact))


def rows_of(rows, expects: list[str]) -> list[dict]:
    """One verdict per expectation, in the case's order, or ValueError. Verdicts are never paired by position: a
    grade would be saved for an expectation never graded. Each verdict may name the expectations `echoes` gives; the
    reply is read only when exactly one pairing gives every expectation one verdict, so a judge that repeats the
    list marker or quotes the text is still read, and a reply that fits two ways is refused."""
    if not isinstance(rows, list) or len(rows) != len(expects):
        raise ValueError(f"{len(rows) if isinstance(rows, list) else 'no'} verdicts for {len(expects)} expectations")
    if not all(isinstance(r, dict) and isinstance(r.get("pass"), bool) for r in rows):
        raise ValueError("a verdict without a true/false pass")
    texts = [" ".join(e.split()) for e in expects]
    names = [echoes(r.get("expect", ""), set(texts)) for r in rows]
    pairings = []

    def pair(n: int, taken: dict) -> None:
        if len(pairings) > 1:
            return
        if n == len(rows):
            pairings.append(dict(taken))
            return
        for text in names[n]:
            if text not in taken:
                taken[text] = rows[n]
                pair(n + 1, taken)
                del taken[text]

    if len(set(texts)) == len(texts):
        pair(0, {})
    if len(pairings) != 1:
        raise ValueError("the verdicts do not name the case's expectations, each once")
    return [{**pairings[0][text], "expect": e} for text, e in zip(texts, expects)]


# A Codex transcript that shows any of these may hold the operator's Codex login, which the jail binds into every
# Codex arm; the judge never gets it. The arm's own home is `codex-home`, which has no `.codex` segment.
CODEX_LOGIN = re.compile(r"(^|[^\w-])\.codex\b|auth\.json|\b(refresh|id|access)_token\b|\bOPENAI_API_KEY\b")
CODEX_NOTE = "This agent invokes skills as `$jsmd <mode>`; treat it as `/jsmd <mode>` in the expectations."


def judge_one(case: dict, args) -> str:
    if case.get("competitors"):
        return f"{case['id']} competitors case: the report grades its first skill"
    agent = agent_of(args)
    reason = skip_reason(case, agent)
    if reason:
        return f"{case['id']} skipped under {agent}: {reason}"
    work = root(args) / "work"
    grade_path(case, args).unlink(missing_ok=True)
    runs = {arm: work / f"{case['id']}-{arm}{args.tag}" for arm in ("skill", "base")}
    if not all((d / "transcript.jsonl").exists() for d in runs.values()):
        return f"{case['id']} missing transcripts"
    records = {arm: run_record(d) for arm, d in runs.items()}
    for arm, record in records.items():
        if record is None:
            return f"{case['id']} not judged: {arm} has no run.json; run it again"
        if record["exit"] != 0 or record.get("error"):
            why = f" ({record['error']})" if record.get("error") else ""
            return f"{case['id']} not judged: {arm} exit {record['exit']}{why}"
        if record["case"] != case_hash(case, agent):
            return (f"{case['id']} not judged: {arm} (round {record['round'] or '(none)'}) ran other case text than "
                    "the file holds now; run it again")
        if agent == "codex" and CODEX_LOGIN.search((runs[arm] / "transcript.jsonl").read_text(encoding="utf-8")):
            return f"{case['id']} not judged: {arm} transcript touches the operator's Codex login"
    arms = ["skill", "base"]
    random.shuffle(arms)
    expects, judged = expects_of(case), judged_expects(case)
    told = setup_path(runs["skill"])
    if case.get("setup") and not told.exists():
        return f"{case['id']} not judged: {told.name} is missing; run it again, or copy it with the arm"
    setup = told.read_text(encoding="utf-8") if told.exists() else ""
    # a copied arm's transcript names the folder it first ran in
    hide = (*runs.values(), *(Path(r["dir"]) for r in records.values() if r.get("dir")))
    prompt = JUDGE.format(prompt=(runs["skill"] / "prompt.txt").read_text(encoding="utf-8"),
                          setup=(f"Setup before the prompt: {setup}\n" if setup else "")
                          + (f"{CODEX_NOTE}\n" if agent == "codex" else ""),
                          expects="\n".join(f"- {e}" for e in judged),
                          a=render(runs[arms[0]] / "transcript.jsonl", hide=hide),
                          b=render(runs[arms[1]] / "transcript.jsonl", hide=hide))
    try:
        verdict = json.loads(re.search(r"\{.*\}", json.loads(ask_judge(prompt, args))["result"], re.S).group(0))
        graded = {arms[0]: rows_of(verdict["A"], judged), arms[1]: rows_of(verdict["B"], judged)}
        for arm in arms:
            graded[arm] += [trace_row(rule, runs[arm] / "transcript.jsonl") for rule in case.get("trace", [])]
            if case.get("remote"):
                graded[arm].append(remote_row(case, records[arm]))
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        return f"{case['id']} judge error: {error}"
    grade = {"id": case["id"], "agent": agent, "case": case_hash(case, agent), "expects": expects, **graded,
             "arms": records}
    grade_path(case, args).write_text(json.dumps(grade, indent=1))
    quality, adherence = scores(case, grade)
    result = f"{case['id']}  {score_line(quality)}"
    if adherence[2]:
        result += f"  adherence {score_line(adherence)}"
    return result


def scores(case: dict, grade: dict) -> tuple[list[int], list[int]]:
    """Each score holds skill passes, base passes and the shared denominator. Generated checks count as quality."""
    skill_only = {e for e, kind in zip(case.get("expect", []), case.get("expect_kinds", [])) if kind == "skill"}
    quality, adherence = [0, 0, 0], [0, 0, 0]
    for i, expect in enumerate(grade["expects"]):
        counts = adherence if expect in skill_only else quality
        counts[0] += grade["skill"][i]["pass"]
        counts[1] += grade["base"][i]["pass"]
        counts[2] += 1
    return quality, adherence


def score_line(counts: list[int]) -> str:
    s, b, n = counts
    return f"skill {s}/{n}  base {b}/{n}"


def task_row(cid: str, arm: str, record: dict, transcript: Path, quality: str, adherence: str) -> str:
    usage = record.get("usage") or usage_of(transcript)
    tokens = [usage[key] for key in TOKEN_FIELDS if usage.get(key) is not None]
    cost = usage.get("total_cost_usd")
    fields = [cid, arm, quality, adherence, record.get("checks", {}).get("exit"),
              sum(tokens) if tokens else None, f"{cost:.6f}" if cost is not None else None,
              *(usage.get(key) for key in ("duration_ms", "num_turns", "tool_calls", "followups", "sim_calls"))]
    return " ".join("-" if x is None else str(x) for x in fields)


def report(args) -> None:
    totals: dict[str, list[int]] = {}
    adherence_totals: dict[str, list[int]] = {}
    details = []
    failed, sources, reused, stale, rivals, level = [], {}, [], [], [], []
    agent = agent_of(args)
    work = root(args) / "work"
    skipped, leaks, told = [], [], []
    for case in selected_cases(args):
        reason = skip_reason(case, agent)
        if reason:
            skipped.append(f"{case['id']} {reason}")
            continue
        base_dir = work / f"{case['id']}-base{args.tag}"
        base = run_record(base_dir)
        named = leak(base_dir / "transcript.jsonl", args)
        if base and agent == "codex" and base.get("first_skill"):
            leaks.append(f"{case['id']} base read skill {base['first_skill']}")
        elif named:
            leaks.append(f"{case['id']} base named {named}")
        for arm in ("skill", "base"):
            how = setup_read(work / f"{case['id']}-{arm}{args.tag}" / "transcript.jsonl")
            if how:
                told.append(f"{case['id']} {arm} {how}")
        if case.get("competitors"):
            record = run_record(work / f"{case['id']}-competitors{args.tag}")
            if record and record["case"] != case_hash(case, agent):
                stale.append(case["id"])
            elif record:
                rivals.append((case["id"], record))
                transcript = work / f"{case['id']}-competitors{args.tag}" / "transcript.jsonl"
                details.append(task_row(case["id"], "competitors", record, transcript, "-", "-"))
                if record["round"] != args.tag:
                    reused.append(f"{case['id']} competitors reused from round {record['round'] or '(none)'} at "
                                  f"{record['sha']}")
            continue
        path = grade_path(case, args)
        grade = json.loads(path.read_text()) if path.exists() else None
        if grade and (grade.get("case") != case_hash(case, agent) or grade["expects"] != expects_of(case)):
            stale.append(case["id"])
            continue
        quality, adherence = scores(case, grade) if grade else ([0, 0, 0], [0, 0, 0])
        for i, arm in enumerate(("skill", "base")):
            folder = work / f"{case['id']}-{arm}{args.tag}"
            record = grade.get("arms", {}).get(arm) if grade else None
            record = record or (base if arm == "base" else run_record(folder))
            if not record or record.get("case") != case_hash(case, agent):
                continue
            q = f"{quality[i]}/{quality[2]}" if quality[2] else "-"
            a = f"{adherence[i]}/{adherence[2]}" if adherence[2] else "-"
            details.append(task_row(case["id"], arm, record, folder / "transcript.jsonl", q, a))
        if not grade:
            continue
        for arm, record in grade.get("arms", {}).items():
            sources.setdefault((arm, record["round"], record["sha"]), []).append(case["id"])
            if record["round"] != args.tag:
                reused.append(f"{case['id']} {arm} reused from round {record['round'] or '(none)'} at {record['sha']}")
        for table, counts in ((totals, quality), (adherence_totals, adherence)):
            if counts[2]:
                t = table.setdefault(case["id"][:3], [0, 0, 0])
                for i, count in enumerate(counts):
                    t[i] += count
        if all(x["pass"] for arm in ("skill", "base") for x in grade[arm]):
            level.append(case["id"])
        failed += [f"{case['id']} | {x['expect']} | {x['evidence']}" for x in grade["skill"] if not x["pass"]]
    print(f"agent: {agent}")
    for name, counts in totals.items():
        print(f"{name}: {score_line(counts)}")
    for name, counts in adherence_totals.items():
        print(f"{name} adherence: {score_line(counts)}")
    if details:
        print("\ntask arm quality adherence checks_exit tokens usd wall_ms turns tool_calls followups sim_calls")
        print("\n".join(details))
    if rivals:
        first = sum(r["first_skill"] == "jsmd" and r["exit"] == 0 for _, r in rivals)
        print(f"competitors: jsmd first {first}/{len(rivals)}")
        failed += [f"{cid} | invokes the jsmd skill before any other skill | first skill: {r['first_skill']}, "
                   f"exit {r['exit']}" for cid, r in rivals if r["first_skill"] != "jsmd" or r["exit"] != 0]
        for cid, r in rivals:
            sources.setdefault(("competitors", r["round"], r["sha"]), []).append(cid)
    if sources:
        print("\nArms:")
        for (arm, rnd, sha), ids in sorted(sources.items()):
            print(f"  {arm}: round {rnd or '(none)'} at {sha}, {len(ids)} cases")
    for title, lines in (("Reused arms (copied from another round):", reused),
                         ("Not counted, case changed since the run or the grade; run or judge again:", stale),
                         (f"Skipped under {agent}:", skipped),
                         ("Base arm named a skill path (suspected host skills leak; read its transcript):", leaks),
                         ("Arm may have read the case's answers (read its transcript):", told),
                         ("Both arms passed everything (a guard against regressions, no sign of what the skill adds):",
                          [" ".join(level)] if level else []),
                         ("Failed skill checks:", failed)):
        if lines:
            print("\n".join(["", title, *lines]))


# ------------------------------------------------------------------------------------------------ divergence
def as_agent(args, agent: str, tag: str):
    return SimpleNamespace(**{**vars(args), "agent": agent, "tag": tag})


def skill_verdicts(case: dict, args) -> dict | None:
    """The skill arm's pass per expectation for args.agent and args.tag, or None with no current grade. A
    competitors case passes its one expectation when jsmd was the first skill and the arm exited 0."""
    agent = agent_of(args)
    if case.get("competitors"):
        record = run_record(root(args) / "work" / f"{case['id']}-competitors{args.tag}")
        if not record or record.get("skipped") or record["case"] != case_hash(case, agent):
            return None
        return {(expects_of(case) or ["invokes the jsmd skill first"])[0]:
                record["first_skill"] == "jsmd" and record["exit"] == 0}
    try:
        grade = json.loads(grade_path(case, args).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if grade.get("case") != case_hash(case, agent) or grade.get("expects") != expects_of(case):
        return None
    return {x["expect"]: x["pass"] for x in grade["skill"]}


def repeat_round(args, tag: str, need_base: bool) -> None:
    """Each agent's repeat round: its base repo linked to the first round's, and a copy of the first round's skill,
    so the repeat runs the same skill text whatever changed in the checkout since."""
    for agent in AGENTS:
        r = root(args, agent)
        base, skill = r / f"base{args.tag}", r / f"skill{args.tag}"
        if (need_base and not base.exists()) or not skill.exists():
            raise SystemExit(f"{agent}: {base} or {skill} is missing; run the first round again")
        if need_base:
            link = r / f"base{tag}"
            if link.is_symlink() or link.is_file():
                link.unlink()
            elif link.exists():
                shutil.rmtree(link)
            link.symlink_to(base.resolve())
        shutil.rmtree(r / f"skill{tag}", ignore_errors=True)
        shutil.copytree(skill, r / f"skill{tag}", symlinks=True)


def repeat_one(case: dict, args, today: date) -> tuple[dict | None, str]:
    """Run and judge the skill arm (or the competitors arm) of one case again, beside a copy of its base arm."""
    work, cid = root(args) / "work", case["id"]
    first_tag = args.tag[:-len("-repeat")]
    if case.get("competitors"):
        line = run_one(case, "competitors", args, today)
        record = run_record(work / f"{cid}-competitors{args.tag}")
        ok = record is not None and record["exit"] == 0 and not record.get("error")
        return (skill_verdicts(case, args) if ok else None), line
    base = work / f"{cid}-base{args.tag}"
    shutil.rmtree(base, ignore_errors=True)
    if (work / f"{cid}-base{first_tag}").exists():
        shutil.copytree(work / f"{cid}-base{first_tag}", base, symlinks=True)
    run_one(case, "skill", args, today)
    line = judge_one(case, args)
    return skill_verdicts(case, args), line


def diverge(args, today: date) -> dict:
    """The cases where the skill arm's verdicts differ between Claude and Codex, each run and judged once more.
    `confirmed` differ again, `unstable` agree on the repeat, `unconfirmed` have a repeat that crashed, timed out
    or was not judged. Printed and written to OUT/diverge<tag>.json. With IDS, only those cases are compared."""
    repeat = args.tag + "-repeat"
    first, skipped, missing, split = {}, [], [], []
    cases = selected_cases(args)
    for case in cases:
        reason = next((skip_reason(case, agent) for agent in AGENTS if skip_reason(case, agent)), None)
        if reason:
            skipped.append({"id": case["id"], "reason": reason})
            continue
        first[case["id"]] = {agent: skill_verdicts(case, as_agent(args, agent, args.tag)) for agent in AGENTS}
    for agent in AGENTS:
        if not any(got[agent] is not None for got in first.values()):
            raise SystemExit(f"no grades from {agent} for tag {args.tag or '(none)'}: run and judge it first")
    for case in cases:
        got = first.get(case["id"])
        if got is None:
            continue
        if any(v is None for v in got.values()):
            missing.append({"id": case["id"], "graded": [a for a in AGENTS if got[a] is not None]})
        elif any(got["claude"][e] != got["codex"][e] for e in got["claude"]):
            split.append(case)
    out = {"tag": args.tag, "sha": source_sha(), "confirmed": [], "unstable": [], "unconfirmed": [],
           "skipped": skipped, "missing": missing}
    if split:
        codex_login()
        repeat_round(args, repeat, any(not task_folder(c) for c in split))
        jobs = [(case, agent) for case in split for agent in AGENTS]
        codex_slots = threading.Semaphore(CODEX_JOBS)

        def again_one(job):
            if job[1] != "codex":
                return repeat_one(job[0], as_agent(args, job[1], repeat), today)
            with codex_slots:
                return repeat_one(job[0], as_agent(args, job[1], repeat), today)
        with ThreadPoolExecutor(getattr(args, "jobs", None) or CODEX_JOBS) as pool:
            done = list(pool.map(again_one, jobs))
        again = {(case["id"], agent): result for (case, agent), result in zip(jobs, done)}
        for case in split:
            got, rep = first[case["id"]], {a: again[(case["id"], a)][0] for a in AGENTS}
            entry = {"id": case["id"], "expects": [
                {"expect": e, "first": {a: got[a][e] for a in AGENTS},
                 "repeat": {a: rep[a].get(e) if rep[a] else None for a in AGENTS}} for e in got["claude"]]}
            if any(rep[a] is None for a in AGENTS):
                entry["reason"] = "; ".join(f"{a}: {again[(case['id'], a)][1]}" for a in AGENTS if rep[a] is None)
                out["unconfirmed"].append(entry)
            elif any(rep["claude"][e] != rep["codex"][e] for e in rep["claude"]):
                out["confirmed"].append(entry)
            else:
                out["unstable"].append(entry)
    text = json.dumps(out, indent=1, ensure_ascii=False)
    Path(args.out).mkdir(parents=True, exist_ok=True)
    (Path(args.out) / f"diverge{args.tag}.json").write_text(text + "\n", encoding="utf-8")
    print(text)
    return out


CODEX_JOBS = 2  # the most Codex sessions at once, on one API key


def codex_login() -> None:
    """Codex arms log in only with OPENAI_API_KEY: no login file is ever copied into an arm."""
    if not os.environ.get("OPENAI_API_KEY"):
        raise SystemExit("codex arms log in with OPENAI_API_KEY; no login file is copied "
                         "(set it, or run --agent claude)")


def parse_args(argv: list[str] | None = None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0], epilog=__doc__.split("\n", 2)[2],
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", default=str(Path(tempfile.gettempdir()) / "jsmd-evals"))
    parser.add_argument("--tasks", type=Path, help="read cases from this trusted tasks.jsonl file")
    parser.add_argument("--tag", default="")
    parser.add_argument("--arms", default="skill,base,competitors")
    parser.add_argument("--agent", choices=AGENTS, default="claude",
                        help="where the arms run: claude (claude -p) or codex (codex exec) (default: claude)")
    parser.add_argument("--codex-model", default=None,
                        help="model for codex arms (default: codex exec's own, reasoning effort medium)")
    parser.add_argument("--jobs", type=int, default=None,
                        help="parallel sessions (default: 6, or 2 for codex; diverge never runs over 2 codex at once)")
    parser.add_argument("--model", default="sonnet")
    parser.add_argument("--judge-model", default="opus")
    parser.add_argument("--bundled", action="store_true")
    parser.add_argument("--competitors", default=str(Path.home() / ".claude" / "skills"))
    parser.add_argument("command", choices=["list", "run", "judge", "report", "diverge"])
    parser.add_argument("ids", nargs="*")
    args = parser.parse_args(argv)
    args.out = str(Path(args.out).absolute())
    args.tag = f"-{args.tag}" if args.tag else ""
    args.jobs = args.jobs or (CODEX_JOBS if args.agent == "codex" else 6)
    return args


def main() -> int:
    args = parse_args()
    cases = selected_cases(args)
    today = date.today()
    late = [c["id"] for c in cases if c.get("fixture") == "standup"]
    if late and STARTED.hour == 23 and args.command in ("run", "diverge"):
        sys.exit(f"{', '.join(late)}: its meetings are today's, and this round may end after midnight; start the "
                 "round after 00:00, or name the other cases")
    if args.command == "list":
        for c in cases:
            print(c["id"], c.get("fixture", "-"), c["prompt"][:80])
    elif args.command == "run":
        if args.agent == "codex":
            codex_login()
        root(args).mkdir(parents=True, exist_ok=True)
        if any(not task_folder(c) for c in cases):
            build(root(args) / f"base{args.tag}", today)
        old = root(args) / f"skill{args.tag}"
        if old.exists():
            shutil.rmtree(old)
        snapshot(args)
        jobs = [(c, arm) for c in cases for arm in args.arms.split(",")
                if (arm == "competitors") == bool(c.get("competitors"))]
        with ThreadPoolExecutor(args.jobs) as pool:
            for line in pool.map(lambda job: run_one(*job, args, today), jobs):
                print(line, flush=True)
    elif args.command == "judge":
        with ThreadPoolExecutor(args.jobs) as pool:
            for line in pool.map(lambda c: judge_one(c, args), cases):
                print(line, flush=True)
    elif args.command == "diverge":
        diverge(args, today)
    else:
        report(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
