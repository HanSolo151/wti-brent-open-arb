"""Config model tests."""

from __future__ import annotations

import json

from wb_arb.config import AppConfig


def test_defaults():
    cfg = AppConfig()
    assert cfg.data.provider == "csv"
    assert cfg.run.strategy == "etf_open_fade"
    assert cfg.ibkr.dry_run is True
    assert cfg.run.filters == ["roll_guard", "glitch_guard"]


def test_json_roundtrip(tmp_path):
    cfg = AppConfig()
    cfg.run.strategy = "london_ny_drift"
    cfg.run.params = {"drift_thresh": 0.3}
    p = tmp_path / "cfg.json"
    cfg.to_json(p)
    loaded = AppConfig.from_json(p)
    assert loaded.run.strategy == "london_ny_drift"
    assert loaded.run.params["drift_thresh"] == 0.3
    # raw json is valid & human-readable
    raw = json.loads(p.read_text())
    assert "ibkr" in raw and "run" in raw


def test_shipped_configs_parse():
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent / "configs"
    for name in ("default.json", "paper_etf.json", "live_futures.json"):
        cfg = AppConfig.from_json(root / name)
        assert cfg.run.strategy
