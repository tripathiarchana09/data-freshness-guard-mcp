"""Command-line entry point: freshness-guard."""

from __future__ import annotations

import argparse
import json
import sys

from . import checks


def _split(value: str | None) -> list[str] | None:
    if not value:
        return None
    return [v.strip() for v in value.split(",") if v.strip()]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="freshness-guard",
        description="Check whether a CSV/JSON dataset is fresh and complete (PUBLISH or HOLD).",
    )
    parser.add_argument("path", nargs="?", help="CSV or JSON file to validate")
    parser.add_argument("--make-samples", action="store_true", help="write sample CSVs and exit")
    parser.add_argument("--out-dir", default="sample_data", help="folder for --make-samples")
    parser.add_argument("--required-columns", help="comma-separated (default: all columns)")
    parser.add_argument("--date-column", default="date")
    parser.add_argument("--key-columns", help="comma-separated (default: whole row)")
    parser.add_argument("--max-age-days", type=int, default=1)
    parser.add_argument("--numeric-columns", help="comma-separated (default: any numeric column)")
    parser.add_argument("--previous-count", type=int, help="row count from the previous run")
    parser.add_argument("--state", help="JSON file that stores row counts between runs")
    parser.add_argument("--json", action="store_true", help="print the raw JSON result")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.make_samples:
        for path in checks.make_samples(args.out_dir):
            print(f"wrote {path}")
        return 0
    if not args.path:
        parser.error("path is required unless --make-samples is used")

    previous = args.previous_count
    if previous is None and args.state:
        previous = checks.load_previous_count(args.state, args.path)

    result = checks.validate_dataset(
        args.path,
        required_columns=_split(args.required_columns),
        date_column=args.date_column,
        key_columns=_split(args.key_columns),
        max_age_days=args.max_age_days,
        previous_row_count=previous,
        numeric_columns=_split(args.numeric_columns),
    )
    if args.state and result["row_count"]:
        checks.save_count(args.state, args.path, result["row_count"])

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(f"{result['path']}: {result['decision']} ({result['row_count']} rows)")
        for c in result["checks"]:
            print(f"  [{'PASS' if c['passed'] else 'FAIL'}] {c['name']}: {c['detail']}")
    return 0 if result["decision"] == checks.PUBLISH else 1


if __name__ == "__main__":
    sys.exit(main())
