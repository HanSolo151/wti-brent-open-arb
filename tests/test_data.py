"""align_pair / csv provider tests."""

from __future__ import annotations

import pandas as pd
import pytest

from wb_arb.config import AppConfig
from wb_arb.models import AssetClass
from wb_arb.plugins import registry
from wb_arb.plugins.data.csv_provider import CsvDataProvider, _read_ohlcv_csv, align_pair

from conftest import daily_index, hourly_index, make_ohlcv, write_csv_pair


def test_align_pair_joins_and_adds_helpers():
    idx = hourly_index("2025-01-06", 8)
    wti = make_ohlcv(idx, base=80.0)
    br = make_ohlcv(idx, base=82.0)
    df = align_pair(wti, br)
    assert len(df) == 8
    for col in ("Open_wti", "Close_wti", "Volume_wti", "Open_br", "Close_br", "Volume_br",
                "et_date", "et_day", "et_hour", "spread", "d_spread", "ret_wti", "ret_br", "div_ret"):
        assert col in df.columns
    assert df["spread"].iloc[0] == pytest.approx(82.0 - 80.0, abs=0.5)


def test_align_pair_inner_join_drops_mismatch():
    idx_a = hourly_index("2025-01-06", 6)
    idx_b = hourly_index("2025-01-06 03:00", 4)  # offset -> partial overlap
    wti = make_ohlcv(idx_a, base=80.0)
    br = make_ohlcv(idx_b, base=82.0)
    df = align_pair(wti, br)
    assert len(df) == len(df.index.intersection(idx_a))
    assert len(df) < 6


def test_csv_provider_load_pair(tmp_path, cfg):
    cfg.data.data_dir = tmp_path
    idx = daily_index("2024-01-02", 10)
    write_csv_pair(tmp_path, "1d", make_ohlcv(idx, 80), make_ohlcv(idx, 82))
    provider = registry.get_data("csv")
    wti, br = provider.load_pair(AssetClass.FUTURES, "1d", cfg)
    assert len(wti) == 10 and len(br) == 10
    assert list(wti.columns) == ["Open", "High", "Low", "Close", "Volume"]


def test_csv_provider_missing_file_raises(tmp_path, cfg):
    cfg.data.data_dir = tmp_path
    provider = CsvDataProvider()
    with pytest.raises(FileNotFoundError):
        provider.load_pair(AssetClass.ETF, "1h", cfg)


def test_csv_provider_etf_names(tmp_path, cfg):
    cfg.data.data_dir = tmp_path
    idx = daily_index("2024-01-02", 5)
    write_csv_pair(tmp_path, "1d", make_ohlcv(idx, 80), make_ohlcv(idx, 82),
                   wti_name="USO", br_name="BNO")
    provider = CsvDataProvider()
    wti, br = provider.load_pair(AssetClass.ETF, "1d", cfg)
    assert len(wti) == 5


def test_read_csv_numeric_coercion(tmp_path):
    idx = pd.date_range("2024-01-02", periods=2, tz="UTC")
    df_in = pd.DataFrame(
        {"Open": [1.0, "bad"], "High": [2.0, "bad"], "Low": [0.5, "bad"],
         "Close": [1.5, "bad"], "Volume": [100.0, "bad"]},
        index=idx,
    )
    p = tmp_path / "x.csv"
    df_in.to_csv(p)
    df = _read_ohlcv_csv(p)
    # bad row dropped (NaN open/close); good row coerced numeric
    assert len(df) == 1
    assert df["Close"].iloc[0] == pytest.approx(1.5)
