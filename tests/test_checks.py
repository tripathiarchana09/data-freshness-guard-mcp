import json
from datetime import date

from freshness_guard import checks, cli, server

TODAY = date(2026, 12, 13)


def write_csv(path, text):
    path.write_text(text, encoding="utf-8")
    return path


def test_fresh_sample_publishes(tmp_path):
    fresh, _ = checks.make_samples(tmp_path, today=TODAY)
    result = checks.validate_dataset(fresh, key_columns=["order_id"], today=TODAY)
    assert result["decision"] == checks.PUBLISH
    assert all(c["passed"] for c in result["checks"])


def test_stale_sample_holds_on_freshness(tmp_path):
    _, stale = checks.make_samples(tmp_path, today=TODAY)
    result = checks.validate_dataset(stale, today=TODAY)
    assert result["decision"] == checks.HOLD
    failed = [c["name"] for c in result["checks"] if not c["passed"]]
    assert failed == ["freshness"]


def test_empty_file_holds(tmp_path):
    f = write_csv(tmp_path / "e.csv", "order_id,date\n")
    result = checks.validate_dataset(f, today=TODAY)
    assert result["decision"] == checks.HOLD
    assert result["checks"][0] == {"name": "not_empty", "passed": False, "detail": "0 rows"}


def test_blank_required_column_holds(tmp_path):
    f = write_csv(tmp_path / "b.csv", "order_id,date,amount\n1,2026-12-13,\n2,2026-12-13,5\n")
    result = checks.validate_dataset(f, required_columns=["amount"], today=TODAY)
    check = next(c for c in result["checks"] if c["name"] == "required_columns")
    assert not check["passed"] and "amount: 1 blank" in check["detail"]


def test_missing_required_column_holds(tmp_path):
    f = write_csv(tmp_path / "m.csv", "order_id,date\n1,2026-12-13\n")
    result = checks.validate_dataset(f, required_columns=["region"], today=TODAY)
    assert result["decision"] == checks.HOLD


def test_duplicate_keys_hold(tmp_path):
    f = write_csv(tmp_path / "d.csv", "order_id,date\n1,2026-12-13\n1,2026-12-12\n")
    result = checks.validate_dataset(f, key_columns=["order_id"], today=TODAY)
    check = next(c for c in result["checks"] if c["name"] == "no_duplicate_keys")
    assert not check["passed"] and result["decision"] == checks.HOLD


def test_row_count_drop_threshold():
    assert not checks.check_row_count_drop(50, 100)["passed"]
    assert checks.check_row_count_drop(51, 100)["passed"]
    assert checks.check_row_count_drop(10, None)["passed"]


def test_unreadable_file_holds(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    for path in (bad, tmp_path / "missing.csv", tmp_path / "x.txt"):
        result = checks.validate_dataset(path, today=TODAY)
        assert result["decision"] == checks.HOLD
        assert result["checks"][0]["name"] == "readable"


def test_json_rows_wrapper_supported(tmp_path):
    f = tmp_path / "r.json"
    f.write_text(json.dumps({"rows": [{"id": 1, "date": "2026-12-13T08:00:00Z"}]}), encoding="utf-8")
    assert checks.validate_dataset(f, today=TODAY)["decision"] == checks.PUBLISH


def test_cli_state_detects_drop_between_runs(tmp_path, capsys):
    state = tmp_path / "state.json"
    big = write_csv(tmp_path / "s.csv", "id,date\n" + "".join(f"{i},{TODAY}\n" for i in range(10)))
    assert cli.main([str(big), "--state", str(state), "--max-age-days", "99999"]) == 0
    write_csv(big, "id,date\n1,2026-12-13\n")
    assert cli.main([str(big), "--state", str(state), "--max-age-days", "99999"]) == 1
    assert "[FAIL] row_count_drop" in capsys.readouterr().out


def test_negative_amount_holds(tmp_path):
    f = write_csv(tmp_path / "n.csv", "order_id,date,amount\nA1,2026-12-13,10\nA2,2026-12-13,-3.5\n")
    result = checks.validate_dataset(f, today=TODAY)
    check = next(c for c in result["checks"] if c["name"] == "no_negative_values")
    assert not check["passed"] and check["detail"] == "amount: 1 negative"
    assert result["decision"] == checks.HOLD


def test_negative_check_ignores_unlisted_and_text_columns(tmp_path):
    f = write_csv(tmp_path / "t.csv", "code,delta,amount\n-ABC,-2,5\n")
    check = checks.check_no_negative_values(checks.load_dataset(f), ["code", "amount"])
    assert check["passed"]


def test_server_preview_dataset(tmp_path):
    fresh, _ = checks.make_samples(tmp_path, today=TODAY, rows=8)
    preview = server.preview_dataset(str(fresh), rows=3)
    assert preview["columns"] == ["order_id", "date", "region", "amount"]
    assert preview["row_count"] == 8 and len(preview["rows"]) == 3
