"""Dataset loading and publish-readiness checks."""

from __future__ import annotations

import csv
import json
import random
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

PUBLISH = "PUBLISH"
HOLD = "HOLD"
ROW_DROP_THRESHOLD = 0.5


class DatasetError(Exception):
    """Raised when a dataset cannot be read or parsed."""


def load_dataset(path: str | Path) -> list[dict[str, Any]]:
    """Load a CSV or JSON file as a list of row dicts."""
    p = Path(path)
    if not p.is_file():
        raise DatasetError(f"File not found: {p}")
    suffix = p.suffix.lower()
    try:
        if suffix == ".csv":
            with p.open(newline="", encoding="utf-8-sig") as f:
                return [dict(row) for row in csv.DictReader(f)]
        if suffix == ".json":
            data = json.loads(p.read_text(encoding="utf-8-sig"))
            if isinstance(data, dict) and isinstance(data.get("rows"), list):
                data = data["rows"]
            if not isinstance(data, list) or not all(isinstance(r, dict) for r in data):
                raise DatasetError("JSON must be a list of objects or {\"rows\": [...]}")
            return data
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, csv.Error) as exc:
        raise DatasetError(f"Could not read {p}: {exc}") from exc
    raise DatasetError(f"Unsupported file type '{suffix}' (use .csv or .json)")


def _parse_date(value: Any) -> date | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).date()
    except ValueError:
        return None


def _is_blank(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _check(name: str, passed: bool, detail: str) -> dict[str, Any]:
    return {"name": name, "passed": passed, "detail": detail}


def check_not_empty(rows: list[dict[str, Any]]) -> dict[str, Any]:
    return _check("not_empty", bool(rows), f"{len(rows)} rows")


def check_required_columns(
    rows: list[dict[str, Any]], required_columns: list[str] | None
) -> dict[str, Any]:
    if not rows:
        return _check("required_columns", False, "no rows to check")
    columns = required_columns or list(rows[0].keys())
    missing = [c for c in columns if c not in rows[0]]
    if missing:
        return _check("required_columns", False, f"missing columns: {', '.join(missing)}")
    blanks = {c: sum(1 for r in rows if _is_blank(r.get(c))) for c in columns}
    blanks = {c: n for c, n in blanks.items() if n}
    if blanks:
        detail = ", ".join(f"{c}: {n} blank" for c, n in blanks.items())
        return _check("required_columns", False, detail)
    return _check("required_columns", True, f"all filled: {', '.join(columns)}")


def check_freshness(
    rows: list[dict[str, Any]], date_column: str, max_age_days: int, today: date
) -> dict[str, Any]:
    dates = [d for d in (_parse_date(r.get(date_column)) for r in rows) if d]
    if not dates:
        return _check("freshness", False, f"no valid dates in column '{date_column}'")
    latest = max(dates)
    age = (today - latest).days
    passed = age <= max_age_days
    return _check(
        "freshness", passed, f"latest {latest.isoformat()} is {age} day(s) old (max {max_age_days})"
    )


def check_no_duplicate_keys(
    rows: list[dict[str, Any]], key_columns: list[str] | None
) -> dict[str, Any]:
    seen: set[tuple] = set()
    dupes = 0
    for r in rows:
        cols = key_columns or sorted(r.keys())
        key = tuple(str(r.get(c)) for c in cols)
        if key in seen:
            dupes += 1
        seen.add(key)
    label = ", ".join(key_columns) if key_columns else "full row"
    return _check("no_duplicate_keys", dupes == 0, f"{dupes} duplicate(s) on {label}")


def check_row_count_drop(row_count: int, previous_row_count: int | None) -> dict[str, Any]:
    if not previous_row_count:
        return _check("row_count_drop", True, "no previous run to compare")
    drop = (previous_row_count - row_count) / previous_row_count
    passed = drop < ROW_DROP_THRESHOLD
    return _check(
        "row_count_drop", passed, f"{row_count} rows vs {previous_row_count} previously ({drop:.0%} drop)"
    )


def _to_number(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(str(value).strip())
    except ValueError:
        return None


def check_no_negative_values(
    rows: list[dict[str, Any]], numeric_columns: list[str] | None
) -> dict[str, Any]:
    """Fail if any numeric value is below zero (default: every column that holds numbers)."""
    columns = numeric_columns or (list(rows[0].keys()) if rows else [])
    negatives = {
        c: sum(1 for r in rows if (n := _to_number(r.get(c))) is not None and n < 0)
        for c in columns
    }
    negatives = {c: n for c, n in negatives.items() if n}
    if negatives:
        detail = ", ".join(f"{c}: {n} negative" for c, n in negatives.items())
        return _check("no_negative_values", False, detail)
    return _check("no_negative_values", True, "no negative numbers")


def validate_dataset(
    path: str | Path,
    required_columns: list[str] | None = None,
    date_column: str = "date",
    key_columns: list[str] | None = None,
    max_age_days: int = 1,
    previous_row_count: int | None = None,
    today: date | None = None,
    numeric_columns: list[str] | None = None,
) -> dict[str, Any]:
    """Run all checks and return a PUBLISH/HOLD decision with per-check details."""
    try:
        rows = load_dataset(path)
    except DatasetError as exc:
        return {
            "path": str(path),
            "decision": HOLD,
            "row_count": 0,
            "checks": [_check("readable", False, str(exc))],
        }
    today = today or date.today()
    checks = [
        check_not_empty(rows),
        check_required_columns(rows, required_columns),
        check_freshness(rows, date_column, max_age_days, today),
        check_no_duplicate_keys(rows, key_columns),
        check_row_count_drop(len(rows), previous_row_count),
        check_no_negative_values(rows, numeric_columns),
    ]
    decision = PUBLISH if all(c["passed"] for c in checks) else HOLD
    return {"path": str(path), "decision": decision, "row_count": len(rows), "checks": checks}


def load_previous_count(state_path: str | Path, dataset_path: str | Path) -> int | None:
    p = Path(state_path)
    if not p.is_file():
        return None
    try:
        state = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    value = state.get(str(Path(dataset_path).resolve()))
    return value if isinstance(value, int) else None


def save_count(state_path: str | Path, dataset_path: str | Path, row_count: int) -> None:
    p = Path(state_path)
    state: dict[str, Any] = {}
    if p.is_file():
        try:
            state = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            state = {}
    state[str(Path(dataset_path).resolve())] = row_count
    p.write_text(json.dumps(state, indent=2), encoding="utf-8")


def make_samples(
    out_dir: str | Path = "sample_data", today: date | None = None, rows: int = 20
) -> list[Path]:
    """Write sales_fresh.csv (latest date = today) and sales_stale.csv (30 days old)."""
    today = today or date.today()
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    rng = random.Random(42)
    regions = ["North", "South", "East", "West"]
    written = []
    for name, end in (("sales_fresh.csv", today), ("sales_stale.csv", today - timedelta(days=30))):
        target = out / name
        with target.open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["order_id", "date", "region", "amount"])
            for i in range(rows):
                day = end - timedelta(days=i % 7)
                amount = f"{rng.uniform(10, 500):.2f}"
                writer.writerow([f"ORD-{i + 1:04d}", day.isoformat(), rng.choice(regions), amount])
        written.append(target)
    return written
