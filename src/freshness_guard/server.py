"""MCP server exposing dataset validation tools to AI agents."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from . import checks

mcp = FastMCP("data-freshness-guard")


@mcp.tool()
def validate_dataset(
    path: str,
    required_columns: list[str] | None = None,
    date_column: str = "date",
    key_columns: list[str] | None = None,
    max_age_days: int = 1,
    previous_row_count: int | None = None,
    numeric_columns: list[str] | None = None,
) -> dict[str, Any]:
    """Check a CSV/JSON dataset and return decision PUBLISH or HOLD with check details.

    Checks: not empty, required columns filled, latest date within max_age_days,
    no duplicate keys, no row-count drop of 50% or more vs previous_row_count,
    and no negative numbers (in numeric_columns, or every numeric column).
    """
    return checks.validate_dataset(
        path,
        required_columns=required_columns,
        date_column=date_column,
        key_columns=key_columns,
        max_age_days=max_age_days,
        previous_row_count=previous_row_count,
        numeric_columns=numeric_columns,
    )


@mcp.tool()
def preview_dataset(path: str, rows: int = 5) -> dict[str, Any]:
    """Return the columns, row count and first few rows of a CSV/JSON dataset."""
    try:
        data = checks.load_dataset(path)
    except checks.DatasetError as exc:
        return {"path": path, "error": str(exc)}
    return {
        "path": path,
        "columns": list(data[0].keys()) if data else [],
        "row_count": len(data),
        "rows": data[: max(rows, 0)],
    }


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
