"""Tests for the etf_spread_revert daily z-score strategy."""

from __future__ import annotations

import numpy as np
import pandas as pd

from wb_arb.models import Side
from wb_arb.plugins import registry
from wb_arb.plugins.data.csv_provider import align_pair

from conftest import daily_index


def test_etf_spread_revert_fades_extreme_move(cfg):
    """60 calm days then one huge spread jump; next day should produce a fade trade."""
    idx = daily_index("2024-01-02", 70)
    n = len(idx)
    uso_c = np.full(n, 80.0)
    uso_o = np.full(n, 80.0)
    # BNO wiggles +-0.01 around 82 so spr_ret has small nonzero variance,
    # then spikes +3% on day 65 (open = prior close, close = open*1.03)
    bno_c = 82.0 + 0.01 * np.where(np.arange(n) % 2 == 0, 1.0, -1.0)
    bno_o = np.empty(n)
    bno_o[0] = 82.0
    bno_o[1:] = bno_c[:-1]
    bno_c[65] = bno_o[65] * 1.03
    for i in range(66, n):
        bno_o[i] = bno_c[i - 1]
        bno_c[i] = 82.0 + 0.01 * (1.0 if i % 2 == 0 else -1.0)

    wti = pd.DataFrame({"Open": uso_o, "High": uso_o + .1, "Low": uso_o - .1,
                        "Close": uso_c, "Volume": 1e6}, index=idx)
    br = pd.DataFrame({"Open": bno_o, "High": bno_o + .1, "Low": bno_o - .1,
                       "Close": bno_c, "Volume": 1e6}, index=idx)
    df = align_pair(wti, br)

    strat = registry.get_strategy("etf_spread_revert")
    trades, _ = strat.generate_trades(df, [], cfg, params={"z_thresh": 2.0, "lookback": 60})
    assert len(trades) >= 1
    # the fade of a positive spread spike is SHORT_SPREAD
    spike_trades = [t for t in trades if t.signal_value > 2.0]
    assert spike_trades and spike_trades[0].side == Side.SHORT_SPREAD


def test_etf_spread_revert_quiet_market_no_trades(cfg):
    idx = daily_index("2024-01-02", 80)
    wti = pd.DataFrame({"Open": 80.0, "High": 80.1, "Low": 79.9,
                        "Close": np.full(len(idx), 80.0), "Volume": 1e6}, index=idx)
    br = pd.DataFrame({"Open": 82.0, "High": 82.1, "Low": 81.9,
                       "Close": np.full(len(idx), 82.0), "Volume": 1e6}, index=idx)
    df = align_pair(wti, br)
    strat = registry.get_strategy("etf_spread_revert")
    trades, _ = strat.generate_trades(df, [], cfg, params={"z_thresh": 2.0, "lookback": 60})
    assert trades == []
