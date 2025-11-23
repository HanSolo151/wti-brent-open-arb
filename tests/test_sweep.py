"""Parameter sweep engine tests."""

from __future__ import annotations

import pandas as pd

from wb_arb.config import AppConfig
from wb_arb.engine.sweep import _param_grid, run_sweep
from wb_arb.plugins import registry
from wb_arb.plugins.data.csv_provider import align_pair

from conftest import daily_index, hourly_index, make_ohlcv, write_csv_pair


def test_param_grid_expansion():
    grid = _param_grid({"a": [1, 2], "b": 5})
    assert grid == [{"a": 1, "b": 5}, {"a": 2, "b": 5}]
    grid2 = _param_grid({"a": [1, 2], "b": ["x", "y"]})
    assert len(grid2) == 4


def _write_etf_daily(tmp_path, cfg):
    cfg.data.data_dir = tmp_path
    idx = daily_index("2024-01-02", 40)
    write_csv_pair(tmp_path, "1d", make_ohlcv(idx, 80.0, drift=0.02),
                   make_ohlcv(idx, 82.0, drift=0.02), wti_name="USO", br_name="BNO")


def test_run_sweep_ranks_and_isolates_params(tmp_path, cfg):
    _write_etf_daily(tmp_path, cfg)
    cfg.run.strategy = "etf_daily_open_fade"
    results = run_sweep(cfg, {"gap_thresh_bps": [10.0, 5000.0]})
    assert len(results) == 2
    # every result carries its own params and core metrics
    for r in results:
        assert "params" in r and "trades" in r and "profit_factor" in r
    pfs = [r["profit_factor"] for r in results]
    assert pfs == sorted(pfs, reverse=True)
    # high threshold -> zero trades combo still returns a valid summary row
    zero = [r for r in results if r["params"]["gap_thresh_bps"] == 5000.0]
    assert zero and zero[0]["trades"] == 0


def test_run_sweep_bad_combo_recorded_not_raised(tmp_path, cfg):
    _write_etf_daily(tmp_path, cfg)
    cfg.run.strategy = "etf_daily_open_fade"
    # exit_bar_offset is not used by the daily strategy but a nonsense type
    # for a *used* param would raise inside the strategy; simulate via unknown
    # provider instead: point data_dir at empty dir -> FileNotFoundError per combo
    cfg.data.data_dir = tmp_path / "empty"
    results = run_sweep(cfg, {"gap_thresh_bps": [10.0, 20.0]})
    assert len(results) == 2
    assert all("error" in r for r in results)
