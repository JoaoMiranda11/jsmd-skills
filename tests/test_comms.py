import json
import os
import subprocess

import pytest

from conftest import InProcess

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


def test_check_takes_a_one_off_circle_for_an_unsaved_place(comms):
    code, out, _ = comms("check", "--dest", "elsewhere", "--dest-circle", "team", "--fact", "org")
    assert code == 0 and out["allowed"] is True and out["too_closed"] == []
    assert out["dest"]["circle"] == "team"
    code, out, _ = comms("check", "--dest", "elsewhere", "--dest-circle", "external", "--fact", "team")
    assert code == 0 and out["allowed"] is False and out["too_closed"] == ["team"]


def test_a_one_off_circle_never_overrides_a_saved_rule(comms):
    # the saved `team` part is more open than the one-off `me`, so it wins, as circle_of does for saved parts
    code, out, _ = comms("check", "--dest", "#team-core, stranger", "--dest-circle", "me", "--fact", "team")
    assert code == 0 and out["allowed"] is True and out["dest"]["circle"] == "team"
    code, out, _ = comms("check", "--dest", "#team-core", "--dest-circle", "external", "--fact", "team")
    assert code == 0 and out["allowed"] is True and out["dest"]["circle"] == "team"


def test_check_with_no_fact_has_nothing_to_check(comms):
    code, out, _ = comms("check", "--dest", "elsewhere")
    assert code == 0 and out["allowed"] is True and out["too_closed"] == [] and out["note"] == "nothing to check"
    assert out["dest"]["circle"] is None


def test_sample_is_one_in_n_and_seedable(comms, script_command):
    script = InProcess(script_command("comms.py")[-1])  # 200 processes took 9 s
    picks = [json.loads(script("--config", comms.config, "sample", "--seed", seed).stdout)["review"] for seed in range(200)]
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


def write_old_log(log):
    old = {"ts": "2026-11-30T10:00:00-03:00", "audience": "dev", "place": "#x", "circle": "org",
           "reviewer": "approved", "decision": "approved", "output": "sent"}
    log.parent.mkdir(exist_ok=True)
    log.write_text(json.dumps(old) + "\n" + json.dumps({**old, "audience": "lead", "reviewer": "skipped"}) + "\n",
                   encoding="utf-8")


def test_wrong_goes_to_a_file_beside_the_log_and_leaves_the_log_untouched(comms, tmp_path):
    log = tmp_path / "state" / "comms.jsonl"
    write_old_log(log)
    before_bytes = log.read_bytes()
    before = comms("stats", "--log", str(log))[1]
    assert before["found_wrong"] == {"count": 0, "reviewer_ran": 0, "by_audience": {}}
    base = ["wrong", "--log", str(log), "--place", "#x"]
    assert comms(*base, "--audience", "dev", "--reviewer", "approved")[0] == 0
    assert comms(*base, "--audience", "lead", "--reviewer", "skipped")[0] == 0
    assert comms(*base, "--audience", "lead", "--reviewer", "skipped")[0] == 0
    assert log.read_bytes() == before_bytes  # nothing an older `stats` could misread
    side = log.with_name("comms-wrong.jsonl")
    lines = [json.loads(line) for line in side.read_text(encoding="utf-8").splitlines()]
    assert len(lines) == 3 and all(set(line) == {"ts", "kind", "audience", "place", "reviewer"} for line in lines)
    assert all(line["kind"] == "wrong" and "decision" not in line for line in lines)
    out = comms("stats", "--log", str(log))[1]
    assert out == {**before, "found_wrong": out["found_wrong"]}
    assert out["found_wrong"] == {"count": 3, "reviewer_ran": 1, "by_audience": {
        "lead": {"count": 2, "of": 1, "reviewer_ran": 0}, "dev": {"count": 1, "of": 1, "reviewer_ran": 1}}}
    assert comms("stats", "--log", str(log), "--since", "2020-01-01")[1]["found_wrong"]["count"] == 3
    assert comms("wrong", "--log", str(log), "--audience", "dev", "--place", "#x")[0] == 2  # --reviewer is required


def test_the_wrong_file_follows_a_comms_log_setting(comms, tmp_path):
    configured = tmp_path / "elsewhere" / "decisions.log"
    config = tmp_path / "with-log.json"
    config.write_text(json.dumps({"version": 1, "comms": {**SETTINGS["comms"], "log": str(configured)}}),
                      encoding="utf-8")
    args = ("wrong", "--audience", "dev", "--place", "#x", "--reviewer", "approved")
    assert comms(*args, settings=config)[0] == 0
    assert not configured.exists()
    assert json.loads(configured.with_name("decisions-wrong.log").read_text(encoding="utf-8"))["kind"] == "wrong"
    assert comms("stats", settings=config)[1]["found_wrong"]["count"] == 1


def test_stats_counts_wrong_lines_from_both_files_and_never_as_decisions(comms, tmp_path):
    """Review 34: a 0.6.0 `wrong` line in the main log still counts as found wrong, in no decision count."""
    log = tmp_path / "comms.jsonl"
    write_old_log(log)
    v060 = {"ts": "2026-11-30T11:00:00-03:00", "kind": "wrong", "decision": "wrong", "audience": "dev",
            "place": "#x", "reviewer": "approved"}
    with log.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(v060) + "\n")
    assert comms("wrong", "--log", str(log), "--audience", "lead", "--place", "#x", "--reviewer", "skipped")[0] == 0
    out = comms("stats", "--log", str(log))[1]
    assert out["messages"] == 2 and out["decisions"] == {"approved": 2} and out["reviewed"] == 1
    assert out["by_audience"] == {"dev": 1, "lead": 1}
    assert out["found_wrong"]["count"] == 2
    assert out["found_wrong"]["by_audience"]["dev"] == {"count": 1, "of": 1, "reviewer_ran": 1}
    assert out["found_wrong"]["by_audience"]["lead"] == {"count": 1, "of": 1, "reviewer_ran": 0}


def test_since_applies_to_both_files(comms, tmp_path):
    log = tmp_path / "comms.jsonl"
    side = tmp_path / "comms-wrong.jsonl"
    wrong = {"kind": "wrong", "audience": "dev", "place": "#x", "reviewer": "approved"}
    log.write_text(json.dumps({**wrong, "ts": "2026-11-01T10:00:00-03:00", "decision": "wrong"}) + "\n"
                   + json.dumps({**wrong, "ts": "2026-12-05T10:00:00-03:00", "decision": "wrong"}) + "\n",
                   encoding="utf-8")
    side.write_text(json.dumps({**wrong, "ts": "2026-11-02T10:00:00-03:00"}) + "\n"
                    + json.dumps({**wrong, "ts": "2026-12-06T10:00:00-03:00"}) + "\n", encoding="utf-8")
    assert comms("stats", "--log", str(log))[1]["found_wrong"]["count"] == 4
    assert comms("stats", "--log", str(log), "--since", "2026-12-01")[1]["found_wrong"]["count"] == 2


def test_a_missing_or_bad_wrong_file_is_handled(comms, tmp_path):
    log = tmp_path / "comms.jsonl"
    write_old_log(log)
    assert comms("stats", "--log", str(log))[0] == 0  # no side file
    (tmp_path / "comms-wrong.jsonl").write_text("{not json\n", encoding="utf-8")
    code, _, err = comms("stats", "--log", str(log))
    assert code == 1 and "comms-wrong.jsonl:1" in err


def test_stats_set_conduct_rule_approvals_apart_from_the_ones_the_user_decided(comms, tmp_path):
    log = tmp_path / "comms.jsonl"
    rows = [("approved", None), ("approved", "conduct rule"), ("approved", "conduct rule"),
            ("edited", "too long"), ("refused", "not now")]
    log.write_text("".join(json.dumps({
        "ts": "2026-11-30T10:00:00-03:00", "audience": "dev", "place": "#x", "circle": "org",
        "reviewer": "approved", "decision": decision, **({"reason": reason} if reason else {}), "output": "draft",
    }) + "\n" for decision, reason in rows), encoding="utf-8")
    out = comms("stats", "--log", str(log))[1]
    assert out["approved_by_conduct_rule"] == 2
    assert out["user_decided"] == 3
    assert out["approved_unchanged"] == 0.33  # 1 of the 3 the user decided, not 3 of 5
    assert out["messages"] == 5


def test_stats_with_only_conduct_rule_approvals_has_no_share(comms, tmp_path):
    log = tmp_path / "comms.jsonl"
    log.write_text(json.dumps({
        "ts": "2026-11-30T10:00:00-03:00", "audience": "dev", "place": "#x", "circle": "org",
        "reviewer": "skipped", "decision": "approved", "reason": "conduct rule", "output": "draft"}) + "\n",
        encoding="utf-8")
    out = comms("stats", "--log", str(log))[1]
    assert out["approved_by_conduct_rule"] == 1 and out["approved_unchanged"] is None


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


# ---- guard.approved_within: a message needs the note the comms mode leaves when the user approves it

NO_NOTE = "no approval is noted for this text"


@pytest.fixture
def strict(comms, tmp_path):
    """The same settings with guard.approved_within on, a reply tool with hidden recipients, and the log (so the
    approvals file beside it) in a throwaway folder."""
    settings = json.loads(json.dumps(SETTINGS))
    settings["comms"]["guard"]["approved_within"] = 30
    settings["comms"]["guard"]["tools"]["mail_reply"] = {
        "kind": "draft", "place": ["to", "cc"], "hidden": ["messageId"]}
    settings["comms"]["log"] = str(tmp_path / "state" / "comms.jsonl")
    comms.config.write_text(json.dumps(settings), encoding="utf-8")
    comms.notes = tmp_path / "state" / "comms-approved.jsonl"
    return comms


def approved(comms, tool, **tool_input):
    return comms("approved", "--tool", tool, stdin=json.dumps(tool_input))


def notes(comms):
    return [json.loads(line) for line in comms.notes.read_text(encoding="utf-8").splitlines()]


def test_a_message_the_user_did_not_approve_is_asked_about(strict):
    """A draft written outside the comms mode has no card, check, or review: with the setting on, it has no note."""
    call = dict(channel_id="#team-payments", thread_ts="1.2", text="on it, back in an hour")
    decision, reason = guard(strict, "chat_draft", **call)
    assert decision == "ask" and f"{NO_NOTE} to #team-payments in the last 30 minutes" in reason
    code, out, _ = approved(strict, "chat_draft", **call)
    assert code == 0 and out == {"noted": True, "places": ["#team-payments"], "minutes": 30,
                                 "file": str(strict.notes)}
    assert guard(strict, "chat_draft", **call) == (None, "")


@pytest.mark.parametrize("change", [
    {"text": "on it, back in two hours"},      # another wording
    {"channel_id": "#team-core"},              # another place
    {"thread_ts": "9.9"},                      # another thread of the same place
    {"text": "on it, back in an hour", "note": "p.s. also this"},  # a field that was not there
])
def test_the_note_covers_that_text_in_that_place_and_nothing_else(strict, change):
    call = dict(channel_id="#team-payments", thread_ts="1.2", text="on it, back in an hour")
    approved(strict, "chat_draft", **call)
    decision, reason = guard(strict, "chat_draft", **{**call, **change})
    assert decision == "ask" and NO_NOTE in reason


def test_the_note_covers_the_tool_it_was_made_for_only(strict):
    call = dict(channel_id="#team-payments", text="on it, back in an hour")
    approved(strict, "chat_draft", **call)
    assert NO_NOTE in guard(strict, "chat_send", **call)[1], "another tool with the same arguments is another call"
    assert guard(strict, "chat_draft", **call) == (None, "")


def test_the_same_call_matches_whatever_its_field_order_or_trailing_space(strict):
    approved(strict, "mail_draft", body="Hello Ana,\nthe release moves to next week.\n \n", to=["ana@client.example"],
             subject="Release date")
    assert guard(strict, "mail_draft", subject="Release date", to="ana@client.example",
                 body="Hello Ana,\nthe release moves to next week.")[1].count(NO_NOTE) == 0
    decision, reason = guard(strict, "mail_draft", subject="Release date", to="ana@client.example",
                             body="Hello Ana,\nthe release moves to next  week.")
    assert NO_NOTE in reason, "space inside the text is part of the text"
    for changed in ("    Hello Ana,\nthe release moves to next week.",  # indented: Markdown shows a code block
                    "Hello Ana,\nthe release moves to next week.\u3000"):  # a space that is not ASCII
        assert NO_NOTE in guard(strict, "mail_draft", subject="Release date", to="ana@client.example",
                                body=changed)[1], repr(changed)


def test_every_recipient_and_a_hidden_one_are_part_of_the_message(strict):
    call = dict(to=["ana@client.example", "bo@client.example"], body="hi")
    approved(strict, "mail_draft", **call)
    assert NO_NOTE not in guard(strict, "mail_draft", to="bo@client.example; ana@client.example", body="hi")[1]
    assert NO_NOTE in guard(strict, "mail_draft", to="ana@client.example", body="hi")[1]
    reply = dict(to=["#team-core"], messageId="m-1", body="thanks")
    assert approved(strict, "mail_reply", **reply)[1]["noted"] is True
    decision, reason = guard(strict, "mail_reply", **reply)
    assert decision == "ask" and "'messageId'" in reason and NO_NOTE not in reason, "the hidden-field question stays"
    assert NO_NOTE in guard(strict, "mail_reply", **{**reply, "messageId": "m-2"})[1]


def test_a_send_keeps_its_own_question_with_or_without_the_note(strict):
    call = dict(channel_id="D123", text="hi")
    decision, reason = guard(strict, "chat_send", **call)
    assert decision == "ask" and "this sends now" in reason and NO_NOTE in reason
    approved(strict, "chat_send", **call)
    decision, reason = guard(strict, "chat_send", **call)
    assert decision == "ask" and "this sends now" in reason and NO_NOTE not in reason


def test_only_a_note_inside_the_window_counts(strict):
    from datetime import datetime, timedelta
    call = dict(channel_id="#team-payments", thread_ts="1.2", text="ok")
    approved(strict, "chat_draft", **call)
    key, now = notes(strict)[0]["key"], datetime.now().astimezone()

    def with_note(stamp):
        strict.notes.write_text(json.dumps({"ts": stamp, "key": key}) + "\n", encoding="utf-8")
        return guard(strict, "chat_draft", **call)[1]

    from datetime import timezone
    assert with_note((now - timedelta(minutes=29)).isoformat()) == ""
    assert NO_NOTE in with_note((now - timedelta(minutes=31)).isoformat())
    assert NO_NOTE in with_note((now + timedelta(minutes=5)).isoformat()), "a note from the future is no approval"
    assert with_note((now - timedelta(minutes=5)).replace(tzinfo=None).isoformat()) == "", (
        "a time with no zone is local time, and the guard stays silent, with no error of its own")
    assert with_note((now - timedelta(minutes=5)).astimezone(timezone.utc).isoformat()) == ""


def test_a_damaged_or_huge_notes_file_makes_the_guard_ask_with_its_reasons(strict):
    import time
    call = dict(channel_id="C-EXT1", thread_ts="1", text="orion-core card 4111 1111 1111 1111")
    strict.notes.parent.mkdir(parents=True)
    strict.notes.write_bytes(b"[" * 100000 + b"\n{\"ts\": 5}\nnot json\n\xff\xfe not text\n")
    decision, reason = guard(strict, "chat_draft", **call)
    assert decision == "ask" and "card checksum" in reason and "internal term" in reason and NO_NOTE in reason
    assert "guard error" not in reason
    with strict.notes.open("wb") as handle:
        handle.write(b'{"ts": "2020-01-01T00:00:00+00:00", "key": "0"}\n' * 600000)  # about 28 MB
    started = time.monotonic()
    decision, reason = guard(strict, "chat_draft", **call)
    assert decision == "ask" and NO_NOTE in reason and time.monotonic() - started < 3
    assert approved(strict, "chat_draft", **call)[0] == 0
    assert strict.notes.stat().st_size < 1000, "the next note drops what is older than a day"
    assert NO_NOTE not in guard(strict, "chat_draft", **call)[1]


def test_the_notes_hold_no_text_or_recipient_and_only_the_user_can_read_them(strict):
    import os
    import stat
    approved(strict, "mail_draft", to="ana@client.example", body="the contract value is 12345")
    raw = strict.notes.read_text(encoding="utf-8")
    assert set(notes(strict)[0]) == {"ts", "key"} and "ana" not in raw and "12345" not in raw
    if os.name == "posix":
        assert stat.S_IMODE(strict.notes.stat().st_mode) == 0o600
    beside = sorted(p.name for p in strict.notes.parent.iterdir())
    assert beside == ["comms-approved.jsonl", "comms-approved.jsonl.lock"], "no draft is left"


@pytest.mark.parametrize(("tool", "stdin", "reason"), [
    ("chat_draft", '{"channel_id": "stranger", "text": "x"}', "is not classified in comms.places"),
    ("chat_draft", '{"text": "x"}', "no destination in field"),
    ("chat_draft", '{"channel_id": 7, "text": "x"}', "expected a string or list of strings"),
    ("chat_draft", '["#team-core"]', "one JSON object"),
    ("chat_draft", "not json", "stdin is not JSON"),
])
def test_approved_refuses_a_call_it_cannot_stand_for(strict, tool, stdin, reason):
    code, out, err = strict("approved", "--tool", tool, stdin=stdin)
    assert code == 1 and out is None and reason in err and not strict.notes.exists()


def test_approved_says_so_when_it_cannot_write_and_check_is_untouched(strict):
    import os
    if os.name != "posix" or os.geteuid() == 0:
        pytest.skip("needs a folder the user cannot write to")
    strict.notes.parent.mkdir(parents=True)
    os.chmod(strict.notes.parent, 0o555)
    try:
        code, out, err = approved(strict, "chat_draft", channel_id="#team-core", text="x")
        check = strict("check", "--dest", "#team-core", "--fact", "team")
    finally:
        os.chmod(strict.notes.parent, 0o755)
    assert code == 1 and err.startswith("refused: cannot note the approval") and "Traceback" not in err
    assert check[0] == 0 and check[1]["allowed"] is True, "check writes nothing, so it still answers"


def test_without_the_setting_nothing_is_asked_and_nothing_is_noted(comms, tmp_path):
    settings = json.loads(json.dumps(SETTINGS))
    settings["comms"]["log"] = str(tmp_path / "state" / "comms.jsonl")
    comms.config.write_text(json.dumps(settings), encoding="utf-8")
    code, out, _ = approved(comms, "chat_draft", channel_id="#team-payments", text="on it")
    assert code == 0 and out["noted"] is False and "approved_within is not set" in out["why"]
    assert comms("check", "--dest", "#team-payments", "--fact", "team")[1]["allowed"] is True
    assert not (tmp_path / "state").exists()
    assert guard(comms, "chat_draft", channel_id="#team-payments", thread_ts="1.2", text="on it") == (None, "")


@pytest.mark.parametrize("value", [0, -5, "30", 1.5])
def test_approved_within_takes_whole_minutes_from_one_up(comms, run_script, value):
    settings = json.loads(json.dumps(SETTINGS))
    settings["comms"]["guard"]["approved_within"] = value
    comms.config.write_text(json.dumps(settings), encoding="utf-8")
    result = run_script("config.py", "--file", comms.config, "check")
    assert result.returncode == 1 and "/comms/guard/approved_within" in result.stderr


def test_a_window_longer_than_a_day_is_read_as_a_day(strict):
    settings = json.loads(strict.config.read_text(encoding="utf-8"))
    settings["comms"]["guard"]["approved_within"] = 2000000000000
    strict.config.write_text(json.dumps(settings), encoding="utf-8")
    call = dict(channel_id="#team-payments", thread_ts="1.2", text="ok")
    decision, reason = guard(strict, "chat_draft", **call)
    assert decision == "ask" and "in the last 1440 minutes" in reason and "guard error" not in reason
    assert approved(strict, "chat_draft", **call)[1]["minutes"] == 1440
    assert guard(strict, "chat_draft", **call) == (None, "")


# ---- second review: what the key must tell apart, and what `approved` must not turn into a failure

@pytest.mark.parametrize(("noted", "called"), [
    ({"text": "only here"}, {"text": "only here", "reply_broadcast": True}),                 # a switch
    ({"text": "pay", "amount": 10}, {"text": "pay", "amount": 1000}),                         # a number
    ({"blocks": [{"t": "Approved", "v": "PR 1"}, {"t": "Rejected", "v": "PR 2"}]},
     {"blocks": [{"t": "Approved", "v": "PR 2"}, {"t": "Rejected", "v": "PR 1"}]}),           # values swapped
    ({"blocks": ["first", "second"]}, {"blocks": ["second", "first"]}),                       # list order
    ({"subject": "hello", "text": "x"}, {"subject": "x", "text": "hello"}),                   # which field
    ({"a/b": "x"}, {"a": {"b": "x"}}),                                                        # shape
])
def test_any_difference_in_the_call_is_another_message(strict, noted, called):
    place = dict(channel_id="#team-payments", thread_ts="1.2")
    approved(strict, "chat_draft", **place, **noted)
    assert guard(strict, "chat_draft", **place, **noted) == (None, "")
    decision, reason = guard(strict, "chat_draft", **place, **called)
    assert decision == "ask" and NO_NOTE in reason


def test_which_field_a_recipient_is_in_is_part_of_the_message(strict):
    settings = json.loads(strict.config.read_text(encoding="utf-8"))
    settings["comms"]["guard"]["tools"]["mail_draft"]["place"] = ["to", "cc", "bcc"]
    strict.config.write_text(json.dumps(settings), encoding="utf-8")
    approved(strict, "mail_draft", to="ana@client.example", bcc="bo@client.example", body="b")
    assert guard(strict, "mail_draft", to=["ana@client.example"], bcc=["bo@client.example"], body="b") == (None, "")
    for moved in (dict(to="ana@client.example, bo@client.example"),
                  dict(to="bo@client.example", bcc="ana@client.example"),
                  dict(to="ana@client.example", cc="bo@client.example")):
        assert NO_NOTE in guard(strict, "mail_draft", body="b", **moved)[1], moved


def test_a_new_note_keeps_the_earlier_ones_of_the_day(strict):
    from datetime import datetime, timedelta
    settings = json.loads(strict.config.read_text(encoding="utf-8"))
    settings["comms"]["guard"]["approved_within"] = 600
    strict.config.write_text(json.dumps(settings), encoding="utf-8")
    first, second = dict(channel_id="#team-core", text="one"), dict(channel_id="#team-core", text="two")
    approved(strict, "chat_draft", **first)
    key, now = notes(strict)[0]["key"], datetime.now().astimezone()
    stamps = [now - timedelta(hours=3), now - timedelta(hours=30), now + timedelta(hours=30)]
    lines = [json.dumps({"ts": stamp.isoformat(), "key": key}) + "\n" for stamp in stamps]
    strict.notes.write_text("".join(lines), "utf-8")
    approved(strict, "chat_draft", **second)
    kept = notes(strict)
    assert len(kept) == 2 and kept[0]["key"] == key, "three hours old stays; thirty hours old and the future go"
    assert guard(strict, "chat_draft", **first) == (None, "") and guard(strict, "chat_draft", **second) == (None, "")


def test_a_note_written_while_approved_waited_for_the_lock_is_kept(strict):
    """`approved` takes its time before the lock: a note another process wrote meanwhile is a little ahead of it."""
    from datetime import datetime, timedelta
    first, second = dict(channel_id="#team-core", text="one"), dict(channel_id="#team-core", text="two")
    approved(strict, "chat_draft", **first)
    key, now = notes(strict)[0]["key"], datetime.now().astimezone()
    strict.notes.write_text(json.dumps({"ts": (now + timedelta(seconds=3)).isoformat(), "key": key}) + "\n", "utf-8")
    approved(strict, "chat_draft", **second)
    assert [note["key"] for note in notes(strict)][0] == key and len(notes(strict)) == 2
    assert guard(strict, "chat_draft", **second) == (None, "")


def test_approvals_made_at_the_same_time_are_all_noted(strict):
    import sys
    from pathlib import Path
    script = Path(__file__).resolve().parents[1] / "skills" / "jsmd" / "scripts" / "comms.py"
    running = [subprocess.Popen([sys.executable, str(script), "--config", str(strict.config), "approved", "--tool",
                                 "chat_draft"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
               for _ in range(12)]
    for number, process in enumerate(running):
        process.communicate(json.dumps({"channel_id": "#team-core", "text": f"message {number}"}).encode(), timeout=30)
    assert [process.returncode for process in running] == [0] * 12 and len(notes(strict)) == 12


def test_approved_has_nothing_to_note_without_the_setting_or_for_a_tool_the_guard_does_not_check(strict, tmp_path):
    """The comms mode runs it before every delivery, so neither case may look like a failure."""
    code, out, err = approved(strict, "some_other_tool", channel_id="#team-core", text="x")
    assert (code, err) == (0, "") and out["noted"] is False and "is not under comms.guard.tools" in out["why"]
    approved(strict, "chat_draft", channel_id="#team-core", text="x")
    assert strict.notes.exists()
    bare = tmp_path / "bare.json"
    bare.write_text(json.dumps({"version": 1, "comms": {"log": str(strict.notes.with_name("comms.jsonl"))}}), "utf-8")
    code, out, err = strict("approved", "--tool", "chat_draft", stdin='{"channel_id": "anything"}', settings=bare)
    assert (code, err) == (0, "") and out["noted"] is False and "approved_within is not set" in out["why"]
    assert not strict.notes.exists(), "with the setting off, the notes go"


def test_a_character_that_cannot_be_encoded_is_part_of_the_key_not_an_error(strict):
    call = '{"channel_id": "D123", "text": "hi \\ud83d there"}'
    code, out, err = strict("approved", "--tool", "chat_send", stdin=call)
    assert code == 0 and out["noted"] is True and "Traceback" not in err
    code, out, _ = strict("guard", stdin='{"tool_name": "chat_send", "tool_input": ' + call + "}")
    reason = out["hookSpecificOutput"]["permissionDecisionReason"]
    assert "this sends now" in reason and NO_NOTE not in reason and "guard error" not in reason


def test_a_relative_log_does_not_put_the_notes_in_the_current_folder(strict, script_command, tmp_path):
    settings = json.loads(strict.config.read_text(encoding="utf-8"))
    settings["comms"]["log"] = "state/comms.jsonl"
    strict.config.write_text(json.dumps(settings), encoding="utf-8")
    call = json.dumps({"channel_id": "#team-core", "thread_ts": "1", "text": "x"})
    env = {**__import__("os").environ, "XDG_STATE_HOME": str(tmp_path / "xdg")}
    for folder, command in (("one", ["approved", "--tool", "chat_draft"]), ("two", ["guard"])):
        (tmp_path / folder).mkdir()
        event = json.dumps({"tool_name": "chat_draft", "tool_input": json.loads(call)})
        stdin = call if command[0] == "approved" else event
        result = subprocess.run(script_command("comms.py", "--config", strict.config, *command), input=stdin, env=env,
                                cwd=tmp_path / folder, capture_output=True, encoding="utf-8", timeout=10)
        assert result.returncode == 0 and (command[0] == "approved" or result.stdout.strip() == ""), result.stdout
    assert (tmp_path / "xdg" / "jsmd" / "comms-approved.jsonl").exists() and not (tmp_path / "one" / "state").exists()


# ---- several recipients in one string (split as the guard splits them)

def test_circle_and_check_take_the_most_open_of_several_recipients(comms):
    out = comms("circle", "#team-core, ana@client.example")[1]
    assert out["circle"] == "external" and [p["circle"] for p in out["parts"]] == ["team", "external"]
    assert comms("circle", "#team-core; stranger")[1]["circle"] is None
    code, out, _ = comms("check", "--dest", "#team-core, ana@client.example", "--fact", "team")
    assert code == 0 and out["allowed"] is False and out["too_closed"] == ["team"]
    code, _, err = comms("check", "--dest", "#team-core, stranger", "--fact", "org")
    assert code == 1 and "'stranger'" in err and "#team-core" not in err


def test_a_comma_inside_a_quoted_display_name_keeps_one_recipient(comms):
    assert comms("circle", '"Silva, Ana" <ana@client.example>')[1]["circle"] == "external"
    assert guard(comms, "mail_draft", to='"Silva, Ana" <ana@client.example>, #team-core') == (None, "")


def test_a_display_name_never_decides_the_circle(comms):
    assert comms("circle", "Daniel <daniel@client.example>")[1]["circle"] == "external"  # not `D*` (me)
    assert comms("circle", "Daniel <daniel@unknown.example>")[1]["circle"] is None
    assert guard(comms, "mail_draft", to='"O\\"Brien, Ana" <ana@client.example>') == (None, "")


@pytest.mark.parametrize("to", ["Daniel <daniel@client.example> (Sales)", '"Dan\nny" <daniel@client.example>',
                                '"D <x>" <daniel@client.example>'])
def test_the_last_address_decides_the_circle(comms, to):
    assert comms("circle", to)[1]["circle"] == "external"


def test_the_key_splits_recipients_as_the_guard_does(strict):
    """A comma inside a quoted display name is one recipient for the key too, so the same call written as a list
    or as one string gives the same key; without the quotes the name splits, and the guard refuses the stray part."""
    one = '"Silva, Ana" <ana@client.example>'
    code, out, _ = approved(strict, "mail_draft", to=[one, "bo@client.example"], body="b")
    assert code == 0 and out["places"] == [one, "bo@client.example"]
    assert guard(strict, "mail_draft", to=f"bo@client.example; {one}", body="b") == (None, "")
    decision, reason = guard(strict, "mail_draft", to="Silva, Ana <ana@client.example>, bo@client.example", body="b")
    assert decision == "deny" and "'Silva'" in reason


def test_numbers_match_as_the_hook_receives_them(strict):
    """The hook gets the call through JavaScript, where 10.0 is 10 and an integer past 2**53 loses digits;
    `approved` reads the session's JSON. Both sides give the same key, and a real change still asks."""
    place = dict(channel_id="#team-payments", thread_ts="1.2", text="pay")
    approved(strict, "chat_draft", **place, amount=10.0, ref=12345678901234567890)
    assert guard(strict, "chat_draft", **place, amount=10, ref=12345678901234567000) == (None, "")
    assert NO_NOTE in guard(strict, "chat_draft", **place, amount=10.5, ref=12345678901234567000)[1]
    assert NO_NOTE in guard(strict, "chat_draft", **place, amount=10, ref=12345678901234569000)[1]


def test_hidden_recipients_match_in_any_order_or_spelling_but_not_in_another_field(strict):
    settings = json.loads(strict.config.read_text(encoding="utf-8"))
    settings["comms"]["guard"]["tools"]["mail_draft"]["hidden"] = ["bcc"]
    strict.config.write_text(json.dumps(settings), encoding="utf-8")
    approved(strict, "mail_draft", to="ana@client.example", bcc=["bo@client.example", "cy@client.example"], body="b")
    for spelling in (["cy@client.example", "bo@client.example"], "bo@client.example, cy@client.example"):
        assert NO_NOTE not in guard(strict, "mail_draft", to="ana@client.example", bcc=spelling, body="b")[1]
    assert NO_NOTE in guard(strict, "mail_draft", to="ana@client.example", bcc="bo@client.example", body="b")[1]
    assert NO_NOTE in guard(strict, "mail_draft", to="ana@client.example, bo@client.example",
                            bcc="cy@client.example", body="b")[1]


@pytest.mark.skipif(not hasattr(__import__("os"), "mkfifo"), reason="needs named pipes")
def test_a_notes_path_that_is_no_file_of_the_user_holds_no_notes_and_never_hangs(strict, tmp_path):
    """A pipe would block the guard on open, a link to a device would read for ever, and a file others can write
    could hold forged notes. The guard asks with its other reasons in about no time; `approved` replaces the path
    with a file of its own."""
    import os
    import time
    call = dict(channel_id="C-EXT1", thread_ts="1", text="orion-core")
    strict.notes.parent.mkdir(parents=True)
    approved(strict, "chat_draft", **call)
    good = strict.notes.read_bytes()
    strict.notes.unlink()

    def asks_fast():
        started = time.monotonic()
        decision, reason = guard(strict, "chat_draft", **call)
        assert time.monotonic() - started < 5
        assert decision == "ask" and NO_NOTE in reason and "internal term" in reason and "guard error" not in reason

    os.mkfifo(strict.notes)
    asks_fast()
    code, out, _ = approved(strict, "chat_draft", **call)
    assert code == 0 and out["noted"] is True and strict.notes.is_file()
    assert NO_NOTE not in guard(strict, "chat_draft", **call)[1]
    strict.notes.unlink()
    os.symlink("/dev/zero", strict.notes)
    asks_fast()
    strict.notes.unlink()
    real = tmp_path / "elsewhere.jsonl"
    real.write_bytes(good)
    os.chmod(real, 0o600)
    os.symlink(real, strict.notes)
    asks_fast()  # a link is never followed, even to good notes
    strict.notes.unlink()
    strict.notes.write_bytes(good)
    os.chmod(strict.notes, 0o620)
    asks_fast()  # a file someone else could write
    os.chmod(strict.notes, 0o600)
    assert NO_NOTE not in guard(strict, "chat_draft", **call)[1]


def test_approved_gives_up_on_a_lock_another_process_holds(strict, script_command):
    """It used to wait for ever; the guard, which takes no lock, never waited."""
    import fcntl
    import time
    call = dict(channel_id="#team-payments", thread_ts="1.2", text="on it")
    strict.notes.parent.mkdir(parents=True, exist_ok=True)
    with open(strict.notes.with_name(strict.notes.name + ".lock"), "a") as held:
        fcntl.flock(held, fcntl.LOCK_EX)
        script = InProcess(script_command("comms.py")[-1])
        assert script.module.LOCK_WAIT == 5
        script.module.LOCK_WAIT = 0.2
        started = time.monotonic()
        result = script("--config", strict.config, "approved", "--tool", "chat_draft", input=json.dumps(call))
        assert result.returncode != 0 and "held by another process" in result.stderr
        assert 0.15 < time.monotonic() - started < 2  # it waits, then gives up
        assert guard(strict, "chat_draft", **call)[0] == "ask"
    assert approved(strict, "chat_draft", **call)[1]["noted"] is True


@pytest.mark.skipif(__import__("os").name != "posix", reason="needs fcntl")
@pytest.mark.parametrize("code, noted", [("ENOSYS", True), ("ENOLCK", False)])
def test_a_filesystem_without_flock_writes_unlocked_and_a_failing_lock_refuses(tmp_path, monkeypatch, code, noted):
    """No flock at all cannot let two writers mix; a lock that fails now might, so that one refuses."""
    import errno
    import fcntl
    import importlib.util
    from datetime import datetime
    from pathlib import Path
    spec = importlib.util.spec_from_file_location(
        "comms_script", Path(__file__).resolve().parents[1] / "skills" / "jsmd" / "scripts" / "comms.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    settings = {"log": str(tmp_path / "comms.jsonl"), "places": [{"match": "#team-*", "circle": "team"}],
                "guard": {"approved_within": 30, "tools": {"chat_draft": {"kind": "draft", "place": "channel_id"}}}}

    def flock(*_):
        raise OSError(getattr(errno, code), code)

    monkeypatch.setattr(fcntl, "flock", flock)
    call, now = {"channel_id": "#team-core", "text": "x"}, datetime.now().astimezone()
    if noted:
        assert module.approve(settings, "chat_draft", call, now)["noted"] is True
    else:
        with pytest.raises(module.Refused, match="No locks available|ENOLCK"):
            module.approve(settings, "chat_draft", call, now)


def test_guard_reads_its_event_as_utf8_whatever_the_code_page(script_command, tmp_path):
    """#139: under a legacy code page the event was misread, so an accented internal term let the call through."""
    settings = json.loads(json.dumps(SETTINGS))
    settings["comms"]["internal_terms"] = ["projeto-ação"]
    config = tmp_path / "config.json"
    config.write_text(json.dumps(settings), encoding="utf-8")
    event = {"tool_name": "chat_draft", "tool_input": {"channel_id": "C-EXT1", "thread_ts": "1",
                                                        "text": "o projeto-ação atrasou"}}
    result = subprocess.run(script_command("comms.py", "--config", config, "guard"),
                            input=json.dumps(event, ensure_ascii=False).encode("utf-8"), capture_output=True,
                            timeout=10, env={**os.environ, "PYTHONIOENCODING": "cp1252"})
    hook = json.loads(result.stdout)["hookSpecificOutput"]
    assert hook["permissionDecision"] == "ask" and "internal term" in hook["permissionDecisionReason"]


@pytest.mark.parametrize("encoding", ["utf-8", "cp1252"])
def test_approved_refuses_input_that_is_not_utf8(script_command, tmp_path, encoding):
    """Review of #139: stdin read as UTF-8 made a call's arguments in cp1252 a UnicodeDecodeError traceback."""
    config = tmp_path / "config.json"
    config.write_text(json.dumps(SETTINGS), encoding="utf-8")
    result = subprocess.run(script_command("comms.py", "--config", config, "approved", "--tool", "chat_send"),
                            input='{"channel_id": "#general", "text": "olá"}'.encode("cp1252"), capture_output=True,
                            timeout=10, env={**os.environ, "PYTHONIOENCODING": encoding})
    assert (result.returncode, result.stdout) == (1, b"")
    assert result.stderr.decode("utf-8", "replace").startswith("refused: stdin is not UTF-8")


GOOD_LINE = {"ts": "2026-11-30T10:00:00-03:00", "audience": "dev", "place": "#x", "reviewer": "approved",
             "decision": "approved"}


@pytest.mark.parametrize("name, line", [
    ("comms.jsonl", []),
    *[("comms.jsonl", {k: v for k, v in GOOD_LINE.items() if k != key})
      for key in ("ts", "audience", "reviewer", "decision")],
    ("comms.jsonl", {**GOOD_LINE, "ts": "yesterday"}),
    ("comms.jsonl", {**GOOD_LINE, "decision": []}),
    ("comms-wrong.jsonl", "text"),
    ("comms-wrong.jsonl", {"audience": "dev", "reviewer": "approved"}),
    ("comms-wrong.jsonl", {"ts": "2026-11-30T10:00:00-03:00", "audience": "dev"}),
])
def test_stats_refuses_a_line_it_cannot_count(comms, tmp_path, name, line):
    (tmp_path / "comms.jsonl").write_text(json.dumps(GOOD_LINE) + "\n", encoding="utf-8")
    bad = tmp_path / name
    with bad.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(line) + "\n")
    code, _, err = comms("stats", "--log", str(tmp_path / "comms.jsonl"), "--since", "2020-01-01")
    number = 2 if name == "comms.jsonl" else 1
    assert code == 1 and f"{bad}:{number}: bad log line" in err and "Traceback" not in err
