#!/usr/bin/env python3
__doc__ = """Estimate two dates for an item from the team's measured history: ready for approval, and in production.
Each comes as p50 (likely) and p85 (safe), in working days from a start date. An estimate is not a commitment.

History: one row per delivered item, as a JSON list of objects or a CSV with a header row. Fields:
  id, started (required); ready, deployed (dates; each target uses the rows that have it); size, type (optional).
Dates are YYYY-MM-DD or ISO 8601. The history comes from --history FILE, else estimate.history in the settings:
{"file": "<path>"} or {"command": "<command that prints the history>"}.

Similar items: same size and type as the estimate asks for; with fewer than 8, the criterion falls back to size,
then type, then every row. With fewer than 8 rows in all for a target, that target is refused.
Working days come from routine.calendar, the same calendar todo.py uses.

Usage:
  estimate.py START [--size S] [--type T] [--history FILE]
"""

import argparse
import csv
from datetime import date, datetime, timedelta
import importlib.util
import io
import json
import math
from pathlib import Path
import shlex
import subprocess
import sys

MIN_SAMPLE = 8
TARGETS = ["ready", "deployed"]


class Refused(Exception):
    """Input this script will not estimate from."""


def load_sibling(name: str):
    spec = importlib.util.spec_from_file_location(f"jsmd_{name}", Path(__file__).with_name(f"{name}.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def settings(config_file: Path | None) -> dict:
    config = load_sibling("config")
    try:
        path = config.settings_path(config_file)
    except config.Refused as error:
        raise Refused(str(error)) from None
    data, errors = config.load(path)
    if errors:
        raise Refused(f"settings at {path} are invalid; run config.py check")
    return data or {}


def history_text(path: Path | None, cfg: dict) -> str:
    source = cfg.get("estimate", {}).get("history", {})
    file, name = (path, "--history") if path else (source.get("file"), "estimate.history.file")
    if file:
        return load_sibling("config").home_path(file, name, Refused).read_text(encoding="utf-8")
    if source.get("command"):
        result = subprocess.run(shlex.split(source["command"]), capture_output=True, encoding="utf-8", timeout=120)
        if result.returncode:
            raise Refused(f"history command failed: {result.stderr.strip() or result.returncode}")
        return result.stdout
    raise Refused("no history: pass --history FILE or set estimate.history in the settings")


def parse_date(value) -> date | None:
    if value in (None, ""):
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).date()
    except ValueError:
        return date.fromisoformat(str(value)[:10])


def parse_history(text: str) -> list[dict]:
    text = text.removeprefix("\ufeff").strip()  # the byte order mark a spreadsheet writes at the start of a CSV
    if not text:
        raise Refused("the history is empty")
    rows = json.loads(text) if text[0] in "[{" else list(csv.DictReader(io.StringIO(text)))
    if not isinstance(rows, list):
        raise Refused("JSON history must be a list of objects")
    items = []
    for number, row in enumerate(rows, 1):
        try:
            item = {"id": row["id"], "started": parse_date(row["started"])}
            for key in TARGETS:
                item[key] = parse_date(row.get(key))
        except (KeyError, TypeError, ValueError) as error:
            raise Refused(f"history row {number}: needs id and started, with valid dates ({error})") from None
        if not item["id"] or not item["started"]:
            raise Refused(f"history row {number}: needs id and started")
        for key in TARGETS:
            if item[key] and item[key] < item["started"]:
                raise Refused(f"history row {number} ({item['id']}): {key} is before started")
        item["size"] = str(row.get("size") or "").strip() or None
        item["type"] = str(row.get("type") or "").strip().lower() or None
        items.append(item)
    return items


def percentile(values: list[int], share: float) -> int:
    ordered = sorted(values)
    return ordered[max(math.ceil(share * len(ordered)) - 1, 0)]


def add_workdays(calendar, start: date, days: int) -> date:
    current, counted = start, 0
    while counted < days:
        current += timedelta(days=1)
        counted += calendar.is_workday(current)
    return current


def estimate_target(items, target, size, kind, calendar, start) -> dict:
    done = [i for i in items if i[target]]
    if len(done) < MIN_SAMPLE:
        return {"refused": f"{len(done)} delivered items have `{target}`; at least {MIN_SAMPLE} are needed"}
    levels = []
    if size and kind:
        levels.append(("size+type", lambda i: i["size"] == size and i["type"] == kind))
    if size:
        levels.append(("size", lambda i: i["size"] == size))
    if kind:
        levels.append(("type", lambda i: i["type"] == kind))
    levels.append(("all", lambda i: True))
    for name, match in levels:
        sample = [i for i in done if match(i)]
        if len(sample) >= MIN_SAMPLE:
            break
    days = [calendar.between(i["started"], i[target]) for i in sample]
    p50, p85 = percentile(days, 0.5), percentile(days, 0.85)
    return {"criterion": name, "n": len(sample), "p50_days": p50, "p85_days": p85,
            "p50_date": add_workdays(calendar, start, p50).isoformat(),
            "p85_date": add_workdays(calendar, start, p85).isoformat()}


def main(argv: list[str] | None = None) -> int:
    # UTF-8 in any locale, as config.py prints: a legacy code page stopped a print after the write
    if sys.stdout:  # None when it is closed; stderr keeps the locale's encoding, as in config.py
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(
        description=__doc__.split("\n\n")[0],
        epilog=__doc__.split("\n\n", 1)[1], formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("start", type=date.fromisoformat, help="the day work starts, YYYY-MM-DD")
    parser.add_argument("--size", help="the item's size, as the history writes it")
    parser.add_argument("--type", dest="kind", help="the item's type, such as feature, bugfix, spike")
    parser.add_argument("--history", type=Path, help="history file (default: estimate.history in the settings)")
    parser.add_argument("--config", type=Path, help="settings file (default: config.py's path)")
    args = parser.parse_args(argv)
    try:
        cfg = settings(args.config)
        calendar = load_sibling("todo").Calendar(cfg.get("routine", {}))
        items = parse_history(history_text(args.history, cfg))
        kind = args.kind.lower() if args.kind else None
        result = {"start": args.start.isoformat(), "size": args.size, "type": kind, "history_rows": len(items)}
        for target in TARGETS:
            result[target] = estimate_target(items, target, args.size, kind, calendar, args.start)
    except Exception as error:  # todo.py's calendar raises its own Refused class
        if type(error).__name__ != "Refused" and not isinstance(
                error, (OSError, json.JSONDecodeError, subprocess.TimeoutExpired, UnicodeDecodeError)):
            raise
        if isinstance(error, UnicodeDecodeError):
            error = f"the history is not UTF-8 ({error.reason} at byte {error.start}); save it as UTF-8"
        print(f"refused: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, separators=(",", ":"), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
