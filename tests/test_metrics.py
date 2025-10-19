"""Metrics & summary computation tests."""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from wb_arb.engine.metrics import compute_summary
from wb_arb.models import AssetClass, Side, TradeRecord


def _trade(day: int, net: float) -> TradeRecord:
    ts = datetime(2024, 1, 1) + timedelta(days=day)
    return TradeRecord(
        strategy="test", entry_time=ts, exit_time=ts, side=Side.LONG_SPREAD,
        asset_class=AssetClass.ETF, signal_value=0.0,
        wti_entry=1, wti_exit=1, brent_entry=1, brent_exit=1,
        gross_pnl=net + 0.001, cost=0.001, net_pnl=net, unit="bps",
    )


def test_empty_trades_summary():
    s = compute_summary("none", [])
    assert s.trades == 0 and s.profit_factor == 0.0


def test_summary_stats():
    trades = [_trade(i, 0.01 if i % 2 == 0 else -0.005) for i in range(20)]
    s = compute_summary("test", trades, filtered_counts={"x": 3})
    assert s.trades == 20
    assert s.win_rate == 50.0
    assert s.total_net == pytest.approx(20 * 0.0025)
    assert s.profit_factor > 1.0
    assert s.sharpe != 0.0
    assert s.max_drawdown < 0.0 or s.max_drawdown == 0.0
    assert s.yearly_breakdown[0]["year"] == 2024
    assert s.filtered_counts == {"x": 3}


def test_all_winners_pf():
    trades = [_trade(i, 0.01) for i in range(10)]
    s = compute_summary("test", trades)
    assert s.profit_factor == 99.0  # no losses -> capped
    assert s.win_rate == 100.0
