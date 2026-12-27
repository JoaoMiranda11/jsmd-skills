import json

import pytest

PLAN = {
    "change": "https://example.com/pr/1",
    "rollback": "the on-call lead decides; flag off in the admin",
    "sources": [
        {"name": "errors", "kind": "command", "how": "errors-cli rate --last 15m", "metric": "error rate %"},
        {"name": "conversion", "kind": "mcp", "how": "analytics, checkout funnel", "metric": "conversion %"},
        {"name": "chat", "kind": "paste", "how": "paste mentions", "metric": "complaints"},
    ],
    "thresholds": {"errors": {"green_below": 1, "red_above": 3}, "conversion": {"green_above": 20, "red_below": 15}},
    "baseline": {"errors": 0.5},
    "rounds": ["+15m", "+1h"],
    "done_when": "no-red",
}
T0 = "2026-11-30T10:00:00-03:00"


@pytest.fixture
def watch(run_script, tmp_path):
    def run(*args, at=T0):
        result = run_script("watch.py", "--dir", tmp_path / "watch", "--now", at, *args)
        return result.returncode, json.loads(result.stdout) if result.stdout.strip() else None, result.stderr

    def start(plan=PLAN, slug="checkout-v2"):
        path = tmp_path / "plan.json"
        path.write_text(json.dumps(plan), encoding="utf-8")
        return run("start", slug, "--plan", path)

    run.start = start
    return run


def test_start_opens_the_watch_and_refuses_a_second_start(watch):
    code, out, _ = watch.start()
    assert code == 0 and out["next"] == "2026-11-30T10:15-03:00"
    code, _, err = watch.start()
    assert code == 1 and "already exists" in err


@pytest.mark.parametrize(("change", "error"), [
    ({"thresholds": {"errors": {"green_below": 5, "red_above": 3}}}, "green_below must not exceed red_above"),
    ({"thresholds": {"ghost": {"green_below": 1, "red_above": 3}}}, "thresholds/ghost: no such source"),
    ({"thresholds": {"errors": {"green_below": "1", "red_above": 3}}}, "numbers as"),
    ({"rounds": ["+1h", "+15m"]}, "increasing order"),
    ({"rounds": ["15 minutes"]}, "must look like +15m"),
    ({"rounds": ["+15m\n"]}, "must look like +15m"),
    ({"done_when": "looks fine"}, "done_when: one of"),
    ({"rollback": ""}, "rollback: required text"),
    ({"rollback_to": None}, "rollback_to: needs audience and place, as text; leave it out when the user decides"),
    ({"rollback_to": "#team-ops"}, "rollback_to: needs audience and place, as text; leave it out when the user decides"),
    ({"rollback_to": {"place": "#team-ops"}}, "rollback_to: needs audience and place, as text; leave it out when the user decides"),
    ({"rollback_to": {"audience": "dev", "place": "#ops", "circle": "public"}}, "rollback_to/circle: one of me, team"),
    ({"rollback_to": {"audience": "dev", "place": "#ops", "channel": "x"}}, "rollback_to/channel: unknown field"),
    ({"sources": [{"name": "x", "kind": "web", "how": "h", "metric": "m"}], "thresholds": {}, "baseline": {}},
     "kind must be mcp, command, or paste"),
])
def test_invalid_plans_are_refused_with_the_reason(watch, change, error):
    code, _, err = watch.start({**PLAN, **change})
    assert code == 1 and error in err


@pytest.mark.parametrize(("errors", "conversion", "expected"), [
    ("0.5", "25", {"errors": "green", "conversion": "green"}),
    ("2", "18", {"errors": "yellow", "conversion": "yellow"}),
    ("4", "10", {"errors": "red", "conversion": "red"}),
])
def test_round_colours_follow_thresholds_both_ways(watch, errors, conversion, expected):
    watch.start()
    code, out, _ = watch("round", "checkout-v2", "--value", f"errors={errors}", "--value", f"conversion={conversion}",
                         at="2026-11-30T10:15:00-03:00")
    assert code == 0
    assert {name: s["colour"] for name, s in out["sources"].items() if name != "chat"} == expected
    assert out["sources"]["chat"]["colour"] == "unknown"


def test_overall_is_the_worst_and_unknown_counts_as_yellow(watch):
    watch.start()
    out = watch("round", "checkout-v2", "--value", "errors=0.2", "--value", "conversion=30",
                at="2026-11-30T10:15:00-03:00")[1]
    assert out["overall"] == "yellow"  # chat has no threshold and no value
    assert out["sources"]["errors"]["delta"] == pytest.approx(-0.3)


def test_round_refuses_unknown_sources_and_non_numbers(watch):
    watch.start()
    assert "unknown source" in watch("round", "checkout-v2", "--value", "latency=3")[2]
    assert "must be a finite number" in watch("round", "checkout-v2", "--value", "errors=high")[2]
    assert "must be a finite number" in watch("round", "checkout-v2", "--value", "errors=nan")[2]


def test_next_follows_the_plan_and_reports_overdue_and_done(watch):
    watch.start()
    assert watch("next", "checkout-v2", at="2026-11-30T10:20:00-03:00")[1]["next"] == "now"
    watch("round", "checkout-v2", "--value", "errors=0.1", at="2026-11-30T10:16:00-03:00")
    assert watch("next", "checkout-v2", at="2026-11-30T10:17:00-03:00")[1]["next"] == "2026-11-30T11:00-03:00"
    # an extra yellow re-read before +1h does not skip the +1h round
    watch("round", "checkout-v2", "--value", "errors=2", at="2026-11-30T10:31:00-03:00")
    assert watch("next", "checkout-v2", at="2026-11-30T10:32:00-03:00")[1]["next"] == "2026-11-30T11:00-03:00"
    watch("round", "checkout-v2", "--value", "errors=0.1", at="2026-11-30T11:01:00-03:00")
    assert watch("next", "checkout-v2", at="2026-11-30T11:02:00-03:00")[1]["next"] is None


@pytest.mark.parametrize(("rule", "values", "met"), [
    ("no-red", ["0.1", "2"], True),
    ("no-red", ["0.1", "5"], False),
    ("all-green", ["0.1", "2"], False),
    ("last-green", ["2", "0.1"], True),
    ("no-red", ["0.1"], False),  # only 1 of 2 planned rounds
])
def test_close_checks_done_when_and_blocks_later_rounds(watch, rule, values, met):
    plan = {**PLAN, "sources": PLAN["sources"][:1], "thresholds": {"errors": PLAN["thresholds"]["errors"]},
            "done_when": rule}
    watch.start(plan)
    for minute, value in zip((16, 61), values):
        watch("round", "checkout-v2", "--value", f"errors={value}", at=f"2026-11-30T1{minute // 60}:{minute % 60:02d}:00-03:00")
    code, out, _ = watch("close", "checkout-v2", at="2026-11-30T12:00:00-03:00")
    assert code == 0 and out["met"] is met
    assert "is closed" in watch("round", "checkout-v2", "--value", "errors=0.1")[2]
    assert watch("next", "checkout-v2")[1]["next"] is None
    assert watch("close", "checkout-v2")[0] == 1


def test_list_shows_only_open_watches(watch):
    watch.start(slug="one")
    watch.start(slug="two")
    for value in ("0.1", "0.1"):
        watch("round", "two", "--value", f"errors={value}")
    watch("close", "two")
    assert watch("list")[1] == ["one"]


def test_bad_slug_and_missing_watch(watch):
    assert "slug" in watch("status", "Bad Slug")[2]
    assert "no watch" in watch("status", "absent")[2]


def test_start_refuses_a_slug_ending_in_a_newline(watch):
    code, _, err = watch.start(slug="abc\n")
    assert code == 1 and "slug" in err


def test_a_late_round_fills_one_planned_round_and_the_next_is_due_now(watch):
    watch.start()
    watch("round", "checkout-v2", "--value", "errors=0.1", at="2026-11-30T11:10:00-03:00")  # after +15m and +1h
    assert watch("next", "checkout-v2", at="2026-11-30T11:11:00-03:00")[1]["next"] == "now"
    _, out, _ = watch("close", "checkout-v2", at="2026-11-30T11:12:00-03:00")
    assert out["met"] is False and "1 of 2" in out["reason"]


def test_a_plan_with_a_non_finite_threshold_is_refused(watch, tmp_path):
    path = tmp_path / "nan.json"
    path.write_text(json.dumps(PLAN).replace('"green_below": 1', '"green_below": NaN'), encoding="utf-8")
    code, _, err = watch("start", "nan-plan", "--plan", path)
    assert code == 1 and "thresholds/errors" in err


def test_one_call_with_several_values_records_one_round(watch, tmp_path):
    watch.start()
    code, out, _ = watch("round", "checkout-v2", "--value", "errors=0.2", "--value", "conversion=30",
                         at="2026-11-30T10:15:00-03:00")
    assert code == 0
    lines = (tmp_path / "watch" / "checkout-v2" / "rounds.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    assert out["sources"]["errors"]["value"] == 0.2 and out["sources"]["conversion"]["value"] == 30
    assert out["sources"]["chat"]["colour"] == "unknown"


def test_a_round_at_the_printed_minute_fills_that_round(watch, tmp_path):
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(PLAN), encoding="utf-8")
    code, out, _ = watch("start", "checkout-v2", "--plan", path, at="2026-11-30T10:00:30-03:00")
    assert code == 0 and out["next"] == "2026-11-30T10:15-03:00"
    watch("round", "checkout-v2", "--value", "errors=0.1", at="2026-11-30T10:15:00-03:00")
    assert watch("next", "checkout-v2", at="2026-11-30T10:15:10-03:00")[1]["next"] == "2026-11-30T11:00-03:00"


def test_a_plan_written_before_the_floor_with_seconds_is_floored_when_read(watch, tmp_path):
    folder = tmp_path / "watch" / "checkout-v2"
    folder.mkdir(parents=True)
    (folder / "plan.json").write_text(json.dumps({**PLAN, "started": "2026-11-30T10:00:30-03:00"}), encoding="utf-8")
    assert watch("round", "checkout-v2", "--value", "errors=0.1", at="2026-11-30T10:15:00-03:00")[0] == 0
    assert watch("next", "checkout-v2", at="2026-11-30T10:15:10-03:00")[1]["next"] == "2026-11-30T11:00-03:00"


@pytest.mark.parametrize("to", [{"audience": "dev", "place": "#team-ops"},
                                {"audience": "dev", "place": "#ops", "circle": "org"}])
def test_the_plan_keeps_where_the_rollback_owner_is_reached(watch, to):
    """G005: a red round had nobody to address, because the plan held only who decides."""
    assert watch.start({**PLAN, "rollback_to": to})[0] == 0
    assert watch("status", "checkout-v2")[1]["plan"]["rollback_to"] == to
    code, _, err = watch.start({**PLAN, "rollback_to": {**to, "circle": "everyone"}}, slug="other")
    assert code == 1 and "rollback_to/circle" in err


def test_the_plan_in_the_help_is_one_start_accepts(watch, run_script):
    """G107: its threshold named a source the plan did not have."""
    shown = run_script("watch.py", "--help").stdout.split("Plan file given to `start` (JSON):")[1]
    plan = json.loads(shown[shown.index("{"):shown.index("\n\n")])
    code, _, err = watch.start(plan)
    assert code == 0, err


@pytest.mark.parametrize(("change", "error"), [
    ({"thresholds": None}, "thresholds: an object"),
    ({"thresholds": []}, "thresholds: an object"),
    ({"thresholds": {"errors": 5}}, "thresholds/errors: numbers as"),
    ({"baseline": None}, "baseline: an object"),
])
def test_start_refuses_thresholds_or_a_baseline_that_is_not_an_object(watch, change, error):
    """#147: `start` took `"thresholds": null`, and then every `round` stopped with AttributeError."""
    code, _, err = watch.start({**PLAN, **change})
    assert code == 1 and error in err and "Traceback" not in err
