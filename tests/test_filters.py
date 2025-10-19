"""Risk filter plugin tests on synthetic aligned frames."""

from __future__ import annotations

import pandas as pd
import pytest

from wb_arb.models import AssetClass
from wb_arb.plugins import registry
from wb_arb.plugins.data.csv_provider import align_pair

from conftest import daily_index, hourly_index, make_ohlcv


def _fut_aligned(n_days: int = 30, spike_day: int | None = None):
    """Build aligned futures 1h frame; optionally inject a spread spike on spike_day."""
    idx = hourly_index("2024-01-01", n_days * 24)
    wti = make_ohlcv(idx, base=80.0, drift=0.01)
    br = make_ohlcv(idx, base=82.0, drift=0.01)
    if spike_day is not None:
        day_start = idx[0] + pd.Timedelta(days=spike_day)
        mask = (idx >= day_start) & (idx < day_start + pd.Timedelta(days=1))
        br.loc[mask, "Close"] += 2.0  # huge spread jump -> glitch day
        br.loc[mask, "Open"] += 2.0
    return align_pair(wti, br)


def test_roll_guard_futures_drops_roll_dates(cfg):
    df = _fut_aligned(40)
    f = registry.get_filter("roll_guard")
    clean, counts = f.filter_bars(df, AssetClass.FUTURES, cfg)
    days = set(clean["et_day"])
    # no bar survives inside either roll window
    assert not any(18 <= d <= 24 for d in days)
    assert not any(d >= 28 or d <= 3 for d in days)
    assert counts.get("roll_window_bars", 0) > 0


def test_roll_guard_etf_passthrough(cfg):
    idx = daily_index("2024-01-02", 10)
    df = align_pair(make_ohlcv(idx, 80), make_ohlcv(idx, 82))
    f = registry.get_filter("roll_guard")
    clean, counts = f.filter_bars(df, AssetClass.ETF, cfg)
    assert len(clean) == len(df)
    assert counts == {}


def test_glitch_guard_drops_spike_day(cfg):
    df = _fut_aligned(20, spike_day=10)
    spike_dates = set(df.loc[df["d_spread"].abs() > cfg.risk.max_hourly_spread_jump, "et_date"])
    assert spike_dates, "fixture failed to create a glitch day"
    f = registry.get_filter("glitch_guard")
    clean, counts = f.filter_bars(df, AssetClass.FUTURES, cfg)
    assert not (set(clean["et_date"]) & spike_dates)
    assert counts.get("glitch_day_bars", 0) > 0


def test_glitch_guard_etf_passthrough(cfg):
    idx = daily_index("2024-01-02", 10)
    df = align_pair(make_ohlcv(idx, 80), make_ohlcv(idx, 82))
    f = registry.get_filter("glitch_guard")
    clean, counts = f.filter_bars(df, AssetClass.ETF, cfg)
    assert len(clean) == len(df)


def test_vol_regime_drops_quiet_bars(cfg):
    idx = hourly_index("2024-01-01", 60)
    # constant spread -> d_spread all ~0 -> low vol
    df = align_pair(make_ohlcv(idx, 80), make_ohlcv(idx, 82))
    f = registry.get_filter("vol_regime")
    clean, counts = f.filter_bars(df, AssetClass.FUTURES, cfg)
    assert len(clean) < len(df)
    assert counts.get("low_vol_bars", 0) > 0
