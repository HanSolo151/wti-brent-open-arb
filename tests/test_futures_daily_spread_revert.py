"""Tests for the daily CL/BZ spread z-score mean-reversion strategy."""

from __future__ import annotations

import numpy as np
import pandas as pd
from conftest import daily_index

from wb_arb.models import AssetClass, Side
from wb_arb.plugins import registry
from wb_arb.plugins.data.csv_provider import align_pair


def _futures_pair(spr: np.ndarray) -> pd.DataFrame:
    idx = daily_index("2008-01-02", len(spr))
    wti = pd.DataFrame(
        {
            "Open": np.full(len(spr), 100.0),
            "High": np.full(len(spr), 100.1),
            "Low": np.full(len(spr), 99.9),
            "Close": np.full(len(spr), 100.0),
            "Volume": np.full(len(spr), 1e6),
        },
        index=idx,
    )
    br_close = 100.0 + spr
    br_open = np.empty(len(spr))
    br_open[0] = br_close[0]
    br_open[1:] = br_close[:-1]
    brent = pd.DataFrame(
        {
            "Open": br_open,
            "High": br_open + 0.1,
            "Low": br_open - 0.1,
            "Close": br_close,
            "Volume": np.full(len(spr), 1e6),
        },
        index=idx,
    )
    return align_pair(wti, brent)


def test_futures_daily_spread_revert_fades_spike_and_holds(cfg):
    n = 260
    spr = 0.02 * np.where(np.arange(n) % 5 == 0, 1.0, -0.4)
    spr[200:206] += 1.20
    df = _futures_pair(spr)
    strat = registry.get_strategy("futures_daily_spread_revert")
    trades, _ = strat.generate_trades(
        df,
        [],
        cfg,
        params={"lookback": 180, "z_thresh": 1.75, "hold_days": 10},
    )

    assert len(trades) >= 1
    trade = trades[0]
    assert trade.side == Side.SHORT_SPREAD
    assert trade.asset_class == AssetClass.FUTURES
    assert trade.metadata["hold_days"] == 10
    assert any(t.net_pnl > 0 for t in trades)


def test_futures_daily_spread_revert_quiet_market_no_trades(cfg):
    spr = np.full(260, 4.0) + 0.001 * np.sin(np.arange(260) / 10.0)
    df = _futures_pair(spr)
    strat = registry.get_strategy("futures_daily_spread_revert")
    trades, _ = strat.generate_trades(
        df,
        [],
        cfg,
        params={"lookback": 180, "z_thresh": 1.75, "hold_days": 10},
    )
    assert trades == []
