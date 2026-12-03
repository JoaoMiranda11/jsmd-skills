import json
import subprocess

import pytest

SETTINGS = {"version": 1, "comms": {
    "places": [
        {"match": "D*", "circle": "me"},
        {"match": "#team-*", "circle": "team"},
        {"match": "#*", "circle": "org"},
        {"match": "*@client.example", "circle": "external"},
        {"match": "C-EXT*", "circle": "external"},
    ],
    "review_every": 5,
    "internal_terms": ["orion-core"],
    "guard": {"tools": {
        "chat_send": {"kind": "send", "place": "channel_id"},
        "chat_draft": {"kind": "draft", "place": "channel_id", "thread": "thread_ts"},
        "mail_draft": {"kind": "draft", "place": "to"},
    }},
}}


@pytest.fixture
def comms(script_command, tmp_path):
    config = tmp_path / "config.json"
    config.write_text(json.dumps(SETTINGS), encoding="utf-8")

    def run(*args, stdin=None, settings=config):
        result = subprocess.run(script_command("comms.py", "--config", settings, *args), input=stdin,
                                capture_output=True, encoding="utf-8", timeout=10)
        out = json.loads(result.stdout) if result.stdout.strip() else None
        return result.returncode, out, result.stderr

    run.config = config
    return run


def guard(comms, tool, **tool_input):
    code, out, _ = comms("guard", stdin=json.dumps({"tool_name": tool, "tool_input": tool_input}))
    assert code == 0
    if out is None:
        return None, ""
    hook = out["hookSpecificOutput"]
    assert hook["hookEventName"] == "PreToolUse"
    return hook["permissionDecision"], hook["permissionDecisionReason"]


@pytest.mark.parametrize(("place", "circle"), [
    ("D123", "me"), ("#team-core", "team"), ("#general", "org"), ("ana@client.example", "external"),
    ("elsewhere", None),
])
def test_circle_first_matching_glob_wins(comms, place, circle):
    assert comms("circle", place)[1]["circle"] == circle


def test_check_refuses_facts_from_a_more_closed_circle(comms):
    code, out, _ = comms("check", "--dest", "#general", "--fact", "org", "--fact", "team", "--fact", "me")
    assert code == 0 and out["allowed"] is False and out["too_closed"] == ["me", "team"]
    assert comms("check", "--dest", "#team-core", "--fact", "team", "--fact", "org")[1]["allowed"] is True
    code, _, err = comms("check", "--dest", "elsewhere", "--fact", "org")
    assert code == 1 and "not classified" in err


def test_sample_is_one_in_n_and_seedable(comms):
    picks = [comms("sample", "--seed", str(seed))[1]["review"] for seed in range(200)]
    assert 20 < sum(picks) < 70
    assert comms("sample", "--seed", "7")[1] == comms("sample", "--seed", "7")[1]


def test_log_requires_a_reason_unless_approved_and_never_stores_text(comms, tmp_path):
    log = tmp_path / "state" / "comms.jsonl"
    base = ["log", "--log", str(log), "--audience", "dev", "--place", "#team-core", "--circle", "team",
            "--reviewer", "approved", "--output", "draft"]
    assert comms(*base, "--decision", "approved")[0] == 0
    code, _, err = comms(*base, "--decision", "edited")
    assert code == 1 and "--reason is required" in err
    assert comms(*base, "--decision", "edited", "--reason", "too long")[0] == 0
    records = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
    assert [r["decision"] for r in records] == ["approved", "edited"]
    assert set(records[1]) == {"ts", "audience", "place", "circle", "reviewer", "decision", "reason", "output"}


def test_stats_count_decisions_reasons_and_reviewer_misses(comms, tmp_path):
    log = tmp_path / "comms.jsonl"
    rows = [
        ("approved", "approved", None), ("approved", "edited", "too long"), ("skipped", "edited", "too long"),
        ("blocked", "refused", "wrong owner"), ("approved-with-notes", "refused", "not now"),
    ]
    log.write_text("".join(json.dumps({
        "ts": "2026-11-30T10:00:00-03:00", "audience": "dev", "place": "#x", "circle": "org",
        "reviewer": reviewer, "decision": decision, **({"reason": reason} if reason else {}), "output": "draft",
    }) + "\n" for reviewer, decision, reason in rows), encoding="utf-8")
    out = comms("stats", "--log", str(log))[1]
    assert out["messages"] == 5 and out["approved_unchanged"] == 0.2
    assert out["reasons"]["edited"] == [{"reason": "too long", "count": 2}]
    assert (out["reviewed"], out["reviewer_passed_user_changed"]) == (4, 2)
    assert comms("stats", "--log", str(log), "--since", "2026-12-01")[1]["messages"] == 0


def test_guard_ignores_tools_it_does_not_know(comms):
    assert guard(comms, "read_channel", channel_id="#general") == (None, "")


def test_guard_denies_an_unclassified_place(comms):
    decision, reason = guard(comms, "chat_draft", channel_id="C999", text="hi", thread_ts="1.2")
    assert decision == "deny" and "not classified" in reason


def test_guard_asks_before_any_send(comms):
    decision, reason = guard(comms, "chat_send", channel_id="#team-core", text="deploy done")
    assert decision == "ask" and "sends now" in reason and "(team)" in reason


def test_guard_stays_silent_on_a_clean_internal_draft(comms):
    assert guard(comms, "chat_draft", channel_id="#team-core", text="PR is up") == (None, "")


def test_guard_asks_on_a_draft_at_the_root_of_an_external_place(comms):
    decision, reason = guard(comms, "chat_draft", channel_id="C-EXT1", text="Hello")
    assert decision == "ask" and "root of external place" in reason
    assert guard(comms, "chat_draft", channel_id="C-EXT1", text="Hello", thread_ts="1.2") == (None, "")


@pytest.mark.parametrize(("text", "warning"), [
    ("write to someone@example.com", "e-mail address"),
    ("card 4111 1111 1111 1111 failed", "card checksum"),
    ("document 123.456.789-09 on file", "long number"),
])
def test_guard_warns_on_sensitive_content_without_quoting_it(comms, text, warning):
    decision, reason = guard(comms, "chat_draft", channel_id="#team-core", text=text)
    assert decision == "ask" and warning in reason
    assert "4111" not in reason and "someone@" not in reason and "456" not in reason


def test_guard_warns_on_internal_terms_only_for_external_places(comms):
    decision, reason = guard(comms, "chat_draft", channel_id="C-EXT1", thread_ts="1", text="Orion-Core is slow")
    assert decision == "ask" and "internal term 'orion-core'" in reason
    assert guard(comms, "chat_draft", channel_id="#team-core", text="orion-core is slow") == (None, "")


def test_guard_takes_the_most_open_circle_of_a_recipient_list(comms):
    assert guard(comms, "mail_draft", to=["#team-core"], body="hi") == (None, "")
    decision, reason = guard(comms, "mail_draft", to=["#team-core", "ana@client.example"], body="orion-core")
    assert decision == "ask" and "internal term" in reason
    assert guard(comms, "mail_draft", to=["#team-core", "x@unknown.example"], body="hi")[0] == "deny"


@pytest.mark.parametrize("to", [" ana@client.example, #team-core ", [" ana@client.example; #team-core "]])
def test_guard_classifies_each_delimited_recipient(comms, to):
    assert guard(comms, "mail_draft", to=to) == (None, "")


def test_guard_names_only_unknown_recipients(comms):
    decision, reason = guard(comms, "mail_draft", to="#team-core, stranger; outsider")
    assert decision == "deny" and "stranger" in reason and "outsider" in reason and "#team-core" not in reason


@pytest.mark.parametrize("invalid", [{"address": "stranger"}, 17])
def test_guard_asks_about_malformed_recipient_elements(comms, invalid):
    decision, reason = guard(comms, "mail_draft", to=["#team-core", invalid])
    assert decision == "ask" and "'to'" in reason


def test_an_unknown_recipient_denies_even_beside_a_malformed_one(comms):
    decision, reason = guard(comms, "mail_draft", to=["stranger", {"address": "other"}])
    assert decision == "deny" and "stranger" in reason


def test_guard_splits_recipients_on_newlines(comms):
    decision, reason = guard(comms, "mail_draft", to="#team-core\nstranger")
    assert decision == "deny" and "stranger" in reason and "#team-core" not in reason


@pytest.fixture
def mail(comms):
    settings = json.loads(comms.config.read_text(encoding="utf-8"))
    settings["comms"]["guard"]["tools"]["mail_draft"]["place"] = ["to", "cc", "bcc"]
    comms.config.write_text(json.dumps(settings), encoding="utf-8")
    return comms


def test_an_unknown_recipient_denies_even_when_another_field_is_malformed(mail):
    decision, reason = guard(mail, "mail_draft", to="stranger", cc=17)
    assert decision == "deny" and "stranger" in reason
    decision, reason = guard(mail, "mail_draft", to="#team-core", cc=17)
    assert decision == "ask" and "'cc'" in reason


@pytest.fixture
def reply(comms):
    settings = json.loads(comms.config.read_text(encoding="utf-8"))
    settings["comms"]["guard"]["tools"]["mail_reply"] = {
        "kind": "draft", "place": ["to", "cc", "bcc"], "hidden": ["messageId", "replyAll", "draftId"]}
    comms.config.write_text(json.dumps(settings), encoding="utf-8")
    return comms


def test_hidden_recipients_ask_and_count_as_external(reply):
    decision, reason = guard(reply, "mail_reply", to=["#team-core"], messageId="m-1", replyAll=True, body="orion-core")
    assert decision == "ask" and "'messageId'" in reason and "'replyAll'" in reason and "internal term" in reason


def test_hidden_recipients_ask_even_with_no_listed_place(reply):
    decision, reason = guard(reply, "mail_reply", draftId="d-1")
    assert decision == "ask" and "'draftId'" in reason and "no destination" not in reason


def test_an_unset_hidden_field_changes_nothing(reply):
    assert guard(reply, "mail_reply", to=["#team-core"], replyAll=False, body="hi") == (None, "")
    decision, reason = guard(reply, "mail_reply", to=["#team-core"], cc=["stranger"], messageId="m-1")
    assert decision == "deny" and "stranger" in reason


def test_guard_denies_an_unknown_cc(mail):
    decision, reason = guard(mail, "mail_draft", to="#team-core", cc="stranger")
    assert decision == "deny" and "stranger" in reason and "#team-core" not in reason


def test_external_cc_widens_the_circle_for_content_checks(mail):
    decision, reason = guard(mail, "mail_draft", to="#team-core", cc="ana@client.example", body="orion-core")
    assert decision == "ask" and "internal term" in reason and "e-mail address" not in reason


def test_guard_skips_empty_fields_and_excludes_recipients_from_content(mail):
    assert guard(mail, "mail_draft", cc="", bcc=["ana@client.example"], body="hi") == (None, "")
    assert guard(mail, "mail_draft", to="#team-core", cc=None, body="hi") == (None, "")
    decision, reason = guard(mail, "mail_draft", to=[], cc=" ; , ")
    assert decision == "ask" and "no destination" in reason


def test_guard_asks_when_the_destination_field_is_missing(comms):
    decision, reason = guard(comms, "chat_send", text="hi")
    assert decision == "ask" and "no destination" in reason


def test_guard_asks_instead_of_failing_open(comms, tmp_path):
    broken = tmp_path / "broken.json"
    broken.write_text("{not json", encoding="utf-8")
    code, out, _ = comms("guard", stdin=json.dumps({"tool_name": "chat_send"}), settings=broken)
    assert code == 0 and out["hookSpecificOutput"]["permissionDecision"] == "ask"
    code, out, _ = comms("guard", stdin="not json")
    assert out["hookSpecificOutput"]["permissionDecision"] == "ask"


def test_guard_asks_when_no_tool_is_configured(comms, tmp_path):
    for settings in (tmp_path / "missing.json", tmp_path / "empty.json"):
        if settings.name == "empty.json":
            settings.write_text(json.dumps({"version": 1}), encoding="utf-8")
        code, out, _ = comms("guard", stdin=json.dumps({"tool_name": "chat_send", "tool_input": {}}),
                             settings=settings)
        hook = out["hookSpecificOutput"]
        assert code == 0 and hook["permissionDecision"] == "ask" and "lists no tool" in hook["permissionDecisionReason"]


def test_guard_reads_nested_fields_named_like_the_destination(comms):
    decision, reason = guard(comms, "chat_draft", channel_id="#team-core",
                             payload={"channel_id": "write to someone@example.com"})
    assert decision == "ask" and "e-mail address" in reason


@pytest.fixture
def strict(comms, tmp_path):
    """The same settings with guard.checked_within on, and the log (so the checks file) in a throwaway folder."""
    settings = json.loads(json.dumps(SETTINGS))
    settings["comms"]["guard"]["checked_within"] = 30
    settings["comms"]["log"] = str(tmp_path / "state" / "comms.jsonl")
    comms.config.write_text(json.dumps(settings), encoding="utf-8")
    comms.checks = tmp_path / "state" / "comms-checks.jsonl"
    return comms


def test_guard_asks_about_a_draft_no_check_allowed(strict):
    """A draft written outside the comms mode has no card, circle check, or review: the guard is where it shows."""
    decision, reason = guard(strict, "chat_draft", channel_id="#team-payments", thread_ts="1.2", text="on it")
    assert decision == "ask" and "no `comms.py check` allowed #team-payments in the last 30 minutes" in reason
    assert strict("check", "--dest", "#team-payments", "--fact", "team")[1]["allowed"] is True
    assert guard(strict, "chat_draft", channel_id="#team-payments", thread_ts="1.2", text="on it") == (None, "")
    decision, reason = guard(strict, "chat_draft", channel_id="#general", thread_ts="1.2", text="on it")
    assert decision == "ask" and "#general" in reason, "a check of one place says nothing about another"


def test_a_check_that_refuses_a_fact_is_not_noted(strict):
    assert strict("check", "--dest", "C-EXT1", "--fact", "team")[1]["allowed"] is False
    assert not strict.checks.exists()
    decision, reason = guard(strict, "chat_draft", channel_id="C-EXT1", thread_ts="1.2", text="hello")
    assert decision == "ask" and "no `comms.py check` allowed C-EXT1" in reason


def test_a_check_of_a_thread_covers_its_channel_and_an_old_check_does_not_count(strict):
    from datetime import datetime, timedelta
    strict.checks.parent.mkdir(parents=True)
    now = datetime.now().astimezone()
    lines = [{"ts": (now - timedelta(minutes=5)).isoformat(), "dest": "#team-payments/171.5"},
             {"ts": (now - timedelta(minutes=31)).isoformat(), "dest": "#general"}]
    strict.checks.write_text("not json\n" + "".join(json.dumps(line) + "\n" for line in lines), encoding="utf-8")
    assert guard(strict, "chat_draft", channel_id="#team-payments", thread_ts="171.5", text="ok") == (None, "")
    decision, reason = guard(strict, "chat_draft", channel_id="#general", thread_ts="1.2", text="ok")
    assert decision == "ask" and "#general" in reason
    strict.checks.write_text("not json\n", encoding="utf-8")
    assert guard(strict, "chat_draft", channel_id="#team-payments", thread_ts="1.2", text="ok")[0] == "ask"


def test_every_recipient_needs_its_check_and_a_send_still_asks(strict):
    strict("check", "--dest", "ana@client.example", "--fact", "external")
    decision, reason = guard(strict, "mail_draft", to=["ana@client.example", "bo@client.example"], body="hi")
    assert decision == "ask" and "allowed bo@client.example in" in reason and "ana@" not in reason.split("the text")[0]
    strict("check", "--dest", "D123", "--fact", "me")
    decision, reason = guard(strict, "chat_send", channel_id="D123", text="hi")
    assert decision == "ask" and "this sends now" in reason and "comms.py check" not in reason


def test_without_the_setting_the_guard_and_check_are_as_before(comms, tmp_path):
    settings = json.loads(json.dumps(SETTINGS))
    settings["comms"]["log"] = str(tmp_path / "state" / "comms.jsonl")
    comms.config.write_text(json.dumps(settings), encoding="utf-8")
    assert comms("check", "--dest", "#team-payments", "--fact", "team")[1]["allowed"] is True
    assert not (tmp_path / "state").exists(), "nothing is noted when the setting is off"
    assert guard(comms, "chat_draft", channel_id="#team-payments", thread_ts="1.2", text="on it") == (None, "")


@pytest.mark.parametrize("value", [0, -5, "30", 1.5])
def test_checked_within_takes_whole_minutes_from_one_up(comms, run_script, value):
    settings = json.loads(json.dumps(SETTINGS))
    settings["comms"]["guard"]["checked_within"] = value
    comms.config.write_text(json.dumps(settings), encoding="utf-8")
    result = run_script("config.py", "--file", comms.config, "check")
    assert result.returncode == 1 and "/comms/guard/checked_within" in result.stderr
