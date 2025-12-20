"""Tests for the daily OU spread mean-reversion strategy."""

from __future__ import annotations

import numpy as np
import pandas as pd
from conftest import daily_index

from wb_arb.models import Side
from wb_arb.plugins import registry
from wb_arb.plugins.data.csv_provider import align_pair


def _ou_pair(spr: np.ndarray) -> pd.DataFrame:
    idx = daily_index("2024-01-02", len(spr))
    uso = pd.DataFrame(
        {
            "Open": np.full(len(spr), 80.0),
            "High": np.full(len(spr), 80.1),
            "Low": np.full(len(spr), 79.9),
            "Close": np.full(len(spr), 80.0),
            "Volume": np.full(len(spr), 1e6),
        },
        index=idx,
    )
    bno_close = 80.0 * np.exp(spr)
    bno_open = np.empty(len(spr))
    bno_open[0] = bno_close[0]
    bno_open[1:] = bno_close[:-1]
    bno = pd.DataFrame(
        {
            "Open": bno_open,
            "High": bno_open * 1.001,
            "Low": bno_open * 0.999,
            "Close": bno_close,
            "Volume": np.full(len(spr), 1e6),
        },
        index=idx,
    )
    return align_pair(uso, bno)


def test_ou_spread_revert_enters_after_reversion_starts_and_exits_at_mean(cfg):
    spr = np.zeros(90)
    spr[:45] = 0.003 * np.where(np.arange(45) % 2 == 0, 1.0, -1.0)
    spr[50] = 0.10
    spr[51] = 0.08
    spr[52] = 0.04
    spr[53] = 0.0
    spr[54] = -0.02
    spr[55:] = -0.005 * np.where(np.arange(35) % 2 == 0, 1.0, -1.0)

    df = _ou_pair(spr)
    strat = registry.get_strategy("ou_spread_revert")
    trades, _ = strat.generate_trades(
        df,
        [],
        cfg,
        params={
            "ou_window": 30,
            "z_window": 20,
            "entry_z": 1.0,
            "exit_z": 0.0,
            "min_theta": 0.001,
            "max_half_life": 100.0,
            "max_hold_days": 8,
            "confirm_reversion": True,
        },
    )

    assert len(trades) == 1
    trade = trades[0]
    assert trade.side == Side.SHORT_SPREAD
    assert trade.metadata["exit_reason"] == "ou_mean_cross"
    assert trade.metadata["hold_days"] == 2
    assert trade.net_pnl > 0


def test_ou_spread_revert_quiet_market_no_trades(cfg):
    spr = np.full(90, -0.9)
    spr[::2] += 0.001
    df = _ou_pair(spr)
    strat = registry.get_strategy("ou_spread_revert")
    trades, _ = strat.generate_trades(
        df,
        [],
        cfg,
        params={
            "ou_window": 30,
            "z_window": 20,
            "entry_z": 2.0,
            "min_theta": 0.001,
            "max_half_life": 100.0,
            "confirm_reversion": True,
        },
    )
    assert trades == []
