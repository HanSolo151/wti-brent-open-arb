"""CLI smoke tests via typer's CliRunner (offline paths only)."""

from __future__ import annotations

from typer.testing import CliRunner

from wb_arb.cli import app
from wb_arb.config import AppConfig

from conftest import daily_index, make_ohlcv, write_csv_pair


runner = CliRunner()


def test_plugins_command():
    res = runner.invoke(app, ["plugins"])
    assert res.exit_code == 0
    assert "etf_open_fade" in res.output
    assert "paper_sim" in res.output


def test_config_init(tmp_path):
    out = tmp_path / "cfg.json"
    res = runner.invoke(app, ["config-init", "--out", str(out)])
    assert res.exit_code == 0
    cfg = AppConfig.from_json(out)
    assert cfg.run.strategy == "etf_open_fade"


def test_list_strategies():
    res = runner.invoke(app, ["list-strategies"])
    assert res.exit_code == 0
    assert "london_ny_drift" in res.output


def test_backtest_csv_end_to_end(tmp_path):
    """Full CLI backtest against synthetic USO/BNO daily CSVs."""
    data_dir = tmp_path / "crude"
    idx = daily_index("2024-01-02", 30)
    # flat prices -> no qualifying gaps -> 0 trades, but pipeline must run clean
    write_csv_pair(data_dir, "1d", make_ohlcv(idx, 80.0), make_ohlcv(idx, 82.0),
                   wti_name="USO", br_name="BNO")
    out_csv = tmp_path / "trades.csv"
    res = runner.invoke(app, [
        "backtest",
        "-s", "etf_daily_open_fade",
        "--data-dir", str(data_dir),
        "-o", str(out_csv),
    ])
    assert res.exit_code == 0, res.output
    assert "Backtest" in res.output
    assert out_csv.exists()


def test_signal_no_data_dir_fails_clean(tmp_path):
    res = runner.invoke(app, [
        "signal", "-s", "etf_daily_open_fade",
        "--data-dir", str(tmp_path / "empty"),
    ])
    assert res.exit_code == 2


def test_doctor_ok(tmp_path):
    data_dir = tmp_path / "crude"
    idx = daily_index("2024-01-02", 10)
    write_csv_pair(data_dir, "1d", make_ohlcv(idx, 80.0), make_ohlcv(idx, 82.0),
                   wti_name="USO", br_name="BNO")
    res = runner.invoke(app, [
        "doctor", "-s", "etf_daily_open_fade", "--data-dir", str(data_dir),
    ])
    assert res.exit_code == 0, res.output
    assert "All checks passed" in res.output


def test_doctor_missing_data_fails(tmp_path):
    res = runner.invoke(app, [
        "doctor", "-s", "etf_daily_open_fade", "--data-dir", str(tmp_path / "nope"),
    ])
    assert res.exit_code == 1
    assert "Missing data file" in res.output


def test_sweep_command(tmp_path):
    data_dir = tmp_path / "crude"
    idx = daily_index("2024-01-02", 30)
    write_csv_pair(data_dir, "1d", make_ohlcv(idx, 80.0), make_ohlcv(idx, 82.0),
                   wti_name="USO", br_name="BNO")
    res = runner.invoke(app, [
        "sweep", "-s", "etf_daily_open_fade",
        "--data-dir", str(data_dir),
        "--grid", '{"gap_thresh_bps":[10,5000]}',
    ])
    assert res.exit_code == 0, res.output
    assert "Sweep" in res.output


def test_sweep_bad_grid_json(tmp_path):
    res = runner.invoke(app, ["sweep", "--grid", "not json"])
    assert res.exit_code == 2
