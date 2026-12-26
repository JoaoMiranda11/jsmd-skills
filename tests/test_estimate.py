import json

import pytest

# Mon 2026-11-02 start; working days ready after: values below. Deploy two working days after ready.
READY_DAYS = {"S": [1, 1, 2, 2, 2, 3, 3, 4], "M": [3, 4, 4, 5, 5, 6, 8, 10]}


def history_rows(with_deploy=True):
    from datetime import date, timedelta

    def add(start, n):
        day = start
        while n:
            day += timedelta(days=1)
            n -= day.weekday() < 5
        return day

    rows, start = [], date(2026, 11, 2)
    for size, values in READY_DAYS.items():
        for index, days in enumerate(values):
            ready = add(start, days)
            row = {"id": f"T-{size}{index}", "started": start.isoformat(), "ready": ready.isoformat(),
                   "size": size, "type": "feature" if index % 2 else "bugfix"}
            if with_deploy:
                row["deployed"] = add(ready, 2).isoformat()
            rows.append(row)
    return rows


@pytest.fixture
def estimate(run_script, tmp_path):
    config = tmp_path / "config.json"
    config.write_text(json.dumps({"version": 1}), encoding="utf-8")

    def run(*args, rows=None, text=None):
        history = tmp_path / "history.json"
        history.write_text(text if text is not None else json.dumps(rows or history_rows()), encoding="utf-8")
        result = run_script("estimate.py", "--config", config, "--history", history, *args)
        return result.returncode, json.loads(result.stdout) if result.stdout.strip() else None, result.stderr

    return run


def test_size_criterion_gives_p50_and_p85_in_working_days(estimate):
    code, out, _ = estimate("2026-12-04", "--size", "M")  # a Friday
    ready = out["ready"]
    assert code == 0 and (ready["criterion"], ready["n"]) == ("size", 8)
    assert (ready["p50_days"], ready["p85_days"]) == (5, 8)
    assert ready["p50_date"] == "2026-12-11" and ready["p85_date"] == "2026-12-16"
    assert (out["deployed"]["p50_days"], out["deployed"]["p85_days"]) == (7, 10)


def test_falls_back_when_the_similar_sample_is_small(estimate):
    out = estimate("2026-12-01", "--size", "M", "--type", "feature")[1]
    assert out["ready"]["criterion"] == "size" and out["ready"]["n"] == 8
    out = estimate("2026-12-01", "--size", "XL")[1]
    assert out["ready"]["criterion"] == "all" and out["ready"]["n"] == 16


def test_targets_without_enough_rows_are_refused_alone(estimate):
    rows = history_rows(with_deploy=False)
    for row in rows[:5]:
        row["deployed"] = row["ready"]
    code, out, _ = estimate("2026-12-01", rows=rows)
    assert code == 0 and "n" in out["ready"]
    assert out["deployed"] == {"refused": "5 delivered items have `deployed`; at least 8 are needed"}


def test_csv_history_is_read(estimate):
    rows = history_rows()
    lines = ["id,started,ready,deployed,size,type"] + [
        f"{r['id']},{r['started']},{r['ready']},{r['deployed']},{r['size']},{r['type']}" for r in rows]
    code, out, _ = estimate("2026-12-01", "--size", "S", text="\n".join(lines))
    assert code == 0 and out["ready"]["p85_days"] == 3


def test_a_history_with_a_byte_order_mark_is_read(estimate):
    """#147: a CSV saved by a spreadsheet starts with a byte order mark, and row 1 was refused for its `id`."""
    rows = history_rows()
    lines = ["id,started,ready,deployed,size,type"] + [
        f"{r['id']},{r['started']},{r['ready']},{r['deployed']},{r['size']},{r['type']}" for r in rows]
    for text in ("\ufeff" + "\n".join(lines), "\ufeff" + json.dumps(rows)):
        code, out, err = estimate("2026-12-01", "--size", "S", text=text)
        assert code == 0 and out["ready"]["p85_days"] == 3, err


@pytest.mark.parametrize(("rows", "error"), [
    ([{"id": "A"}], "needs id and started"),
    ([{"id": "A", "started": "2026-11-10", "ready": "2026-11-01"}], "ready is before started"),
    ([{"id": "A", "started": "soon"}], "history row 1"),
])
def test_bad_rows_are_refused_with_their_number(estimate, rows, error):
    code, _, err = estimate("2026-12-01", rows=rows)
    assert code == 1 and error in err


def test_missing_history_is_refused(run_script, tmp_path):
    config = tmp_path / "config.json"
    config.write_text(json.dumps({"version": 1}), encoding="utf-8")
    result = run_script("estimate.py", "--config", config, "2026-12-01")
    assert result.returncode == 1 and "no history" in result.stderr


def test_missing_holidays_file_is_refused_not_a_crash(run_script, tmp_path):
    config = tmp_path / "config.json"
    config.write_text(json.dumps({"version": 1, "routine": {"dir": "d", "sources": [],
                                                            "calendar": {"holidays": str(tmp_path / "none")}}}))
    history = tmp_path / "h.json"
    history.write_text(json.dumps(history_rows()))
    result = run_script("estimate.py", "--config", config, "--history", history, "2026-12-01")
    assert result.returncode == 1 and "holidays file not found" in result.stderr


def test_a_history_not_in_utf8_is_refused_without_a_traceback(run_script, tmp_path):
    config = tmp_path / "config.json"
    config.write_text(json.dumps({"version": 1}), encoding="utf-8")
    history = tmp_path / "history.csv"
    history.write_bytes("id,started,size\nA,2026-11-02,Médio\n".encode("cp1252"))
    result = run_script("estimate.py", "--config", config, "--history", history, "2026-12-01")
    assert result.returncode == 1 and "not UTF-8" in result.stderr and "Traceback" not in result.stderr
