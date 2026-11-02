"""Tests for the london_ny_follow momentum strategy."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from wb_arb.models import AssetClass, Side
from wb_arb.plugins import registry
from wb_arb.plugins.data.csv_provider import align_pair

from conftest import hourly_index


def _london_day_frame(drift_open_spread: float):
    """Single-day 24h frame engineered like test_strategies' drift fixture."""
    idx = hourly_index("2024-05-06 00:00", 24)
    n = len(idx)
    wti = pd.DataFrame(
        {"Open": np.full(n, 80.0), "High": np.full(n, 80.2), "Low": np.full(n, 79.8),
         "Close": np.full(n, 80.0), "Volume": 1000.0}, index=idx)
    br = pd.DataFrame(
        {"Open": np.full(n, 82.0), "High": np.full(n, 82.2), "Low": np.full(n, 81.8),
         "Close": np.full(n, 82.0), "Volume": 1000.0}, index=idx)
    df = align_pair(wti, br)
    df.loc[df["et_hour"] == 3, "Open_br"] = df.loc[df["et_hour"] == 3, "Open_wti"]
    df.loc[df["et_hour"] == 9, "Open_br"] = df.loc[df["et_hour"] == 9, "Open_wti"] + drift_open_spread
    df.loc[df["et_hour"] == 14, "Close_br"] = df.loc[df["et_hour"] == 14, "Close_wti"]
    return df


def test_london_ny_follow_takes_momentum_side(cfg):
    df = _london_day_frame(drift_open_spread=0.5)
    strat = registry.get_strategy("london_ny_follow")
    trades, _ = strat.generate_trades(df, [], cfg,
                                    params={"drift_thresh": 0.25, "london_hour": 3,
                                            "ny_entry_hour": 9, "ny_exit_hour": 14})
    assert len(trades) == 1
    t = trades[0]
    # drift +0.5 -> LONG spread (long Brent / short WTI), opposite of the fade
    assert t.side == Side.LONG_SPREAD
    assert t.gross_pnl == pytest.approx(-0.5, abs=1e-6)  # ny_move was -0.5


def test_london_ny_follow_negative_drift(cfg):
    df = _london_day_frame(drift_open_spread=-0.5)
    strat = registry.get_strategy("london_ny_follow")
    trades, _ = strat.generate_trades(df, [], cfg,
                                    params={"drift_thresh": 0.25, "london_hour": 3,
                                            "ny_entry_hour": 9, "ny_exit_hour": 14})
    assert len(trades) == 1
    assert trades[0].side == Side.SHORT_SPREAD
