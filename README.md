# Data Freshness Guard (MCP)

An MCP server and CLI that let AI agents check that a dataset is fresh and complete before it is published.

Each run returns **PUBLISH** or **HOLD** based on six checks:

| Check | Fails when |
|---|---|
| `not_empty` | the file has no rows |
| `required_columns` | a required column is missing or has blank values (default: all columns) |
| `freshness` | the latest date in `--date-column` is older than `--max-age-days` |
| `no_duplicate_keys` | the key columns (default: the whole row) repeat |
| `row_count_drop` | the row count fell by 50% or more since the previous run |
| `no_negative_values` | a number below zero appears in `--numeric-columns` (default: any numeric column) |

A file that can't be read (missing, bad JSON, unsupported type) is always **HOLD**.

## Setup (Windows PowerShell)

```powershell
py -m venv .venv
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -e ".[dev]"
.venv\Scripts\python.exe -m pytest
```

## CLI

```powershell
.venv\Scripts\freshness-guard.exe --make-samples          # writes sample_data\sales_fresh.csv and sales_stale.csv
.venv\Scripts\freshness-guard.exe sample_data\sales_fresh.csv --key-columns order_id
.venv\Scripts\freshness-guard.exe sample_data\sales_stale.csv --json
.venv\Scripts\freshness-guard.exe data.csv --state .freshness_state.json   # remembers row counts between runs
```

The exit code is `0` for PUBLISH and `1` for HOLD.

## MCP server

`freshness-guard-mcp` runs a stdio MCP server with these tools:

- `validate_dataset(path, required_columns?, date_column="date", key_columns?, max_age_days=1, previous_row_count?, numeric_columns?)`
- `preview_dataset(path, rows=5)`

Example VS Code `mcp.json` entry:

```json
{
  "servers": {
    "freshness-guard": {
      "type": "stdio",
      "command": "C:\\Users\\v-archanat\\Projects\\data-freshness-guard-mcp\\.venv\\Scripts\\freshness-guard-mcp.exe"
    }
  }
}
```

## License

MIT
