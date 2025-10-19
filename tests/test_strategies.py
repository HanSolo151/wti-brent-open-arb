"""Strategy plugin tests on synthetic aligned frames."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from wb_arb.models import AssetClass, Side
from wb_arb.plugins import registry
from wb_arb.plugins.data.csv_provider import align_pair

from conftest import daily_index, hourly_index, make_ohlcv


def _etf_daily_with_gap():
    """10 business days; day 5 has a +100bps BNO-vs-USO overnight gap, fading intraday."""
    idx = daily_index("2024-01-02", 10)
    n = len(idx)
    uso_close = np.full(n, 80.0)
    bno_close = np.full(n, 82.0)
    # day index 5 (0-based): BNO gaps up at open then fades to flat close
    uso_open = uso_close.copy()
    bno_open = bno_close.copy()
    uso_open[5] = 80.0
    bno_open[5] = 82.0 * 1.01   # +1% BNO-only gap vs flat USO
    bno_close[5] = 82.0         # fades back
    uso_close[5] = 80.0

    wti = pd.DataFrame(
        {"Open": uso_open, "High": uso_open + 0.1, "Low": uso_open - 0.1,
         "Close": uso_close, "Volume": 1e6}, index=idx)
    br = pd.DataFrame(
        {"Open": bno_open, "High": bno_open + 0.1, "Low": bno_open - 0.1,
         "Close": bno_close, "Volume": 1e6}, index=idx)
    # opens for non-gap days must equal prior close to keep gap math clean
    wti.loc[idx[1]:, "Open"] = wti["Close"].shift(1).loc[idx[1]:]
    br.loc[idx[1]:, "Open"] = br["Close"].shift(1).loc[idx[1]:]
    wti.loc[idx[5], "Open"] = 80.0
    br.loc[idx[5], "Open"] = 82.0 * 1.01
    return align_pair(wti, br)


def test_etf_daily_open_fade_generates_fade_trade(cfg):
    df = _etf_daily_with_gap()
    strat = registry.get_strategy("etf_daily_open_fade")
    trades, rej = strat.generate_trades(df, [], cfg, params={"gap_thresh_bps": 60.0})
    assert len(trades) == 1
    t = trades[0]
    assert t.side == Side.SHORT_SPREAD       # fade the BNO-up gap
    assert t.asset_class == AssetClass.ETF
    assert t.signal_value > 60.0             # gap in bps
    assert t.net_pnl == pytest.approx(t.gross_pnl - strat.default_cost)


def test_etf_daily_open_fade_no_signal_below_threshold(cfg):
    df = _etf_daily_with_gap()
    strat = registry.get_strategy("etf_daily_open_fade")
    trades, _ = strat.generate_trades(df, [], cfg, params={"gap_thresh_bps": 500.0})
    assert trades == []


def test_etf_open_fade_intraday_two_bars_per_day(cfg):
    """3 days x 4 hourly bars; day 2 opens with BNO gap and fades by bar 2."""
    days = ["2024-03-04", "2024-03-05", "2024-03-06"]
    frames_w, frames_b = [], []
    for i, d in enumerate(days):
        idx = hourly_index(f"{d} 09:30", 4)  # 9:30,10:30,11:30,12:30 ET
        n = 4
        uso_o = np.full(n, 80.0); uso_c = np.full(n, 80.0)
        bno_o = np.full(n, 82.0); bno_c = np.full(n, 82.0)
        if i == 1:
            bno_o[0] = 82.0 * 1.01     # +1% gap at open
            bno_c[1] = 82.0            # faded by exit bar (offset=1)
        w = pd.DataFrame({"Open": uso_o, "High": uso_o + .1, "Low": uso_o - .1,
                          "Close": uso_c, "Volume": 1e6}, index=idx)
        b = pd.DataFrame({"Open": bno_o, "High": bno_o + .1, "Low": bno_o - .1,
                          "Close": bno_c, "Volume": 1e6}, index=idx)
        frames_w.append(w); frames_b.append(b)
    df = align_pair(pd.concat(frames_w), pd.concat(frames_b))
    strat = registry.get_strategy("etf_open_fade")
    trades, _ = strat.generate_trades(df, [], cfg,
                                    params={"gap_thresh_bps": 60.0, "exit_bar_offset": 1})
    # only day 2 qualifies -> exactly 1 trade, SHORT_SPREAD
    assert len(trades) == 1
    assert trades[0].side == Side.SHORT_SPREAD


def test_london_ny_drift_trade(cfg):
    """One day, hours 3/9/14 present; spread drifts +$0.50 into the NY open then mean-reverts."""
    idx = hourly_index("2024-05-06 00:00", 24)
    wti = make_ohlcv(idx, base=80.0)
    br = make_ohlcv(idx, base=82.0)
    df = align_pair(wti, br)
    # engineer: hour3 spread=0, hour9 open spread=+0.5, hour14 close spread back to ~0
    h3 = df.index.hour == 3
    # locate ET hour via et_hour col
    m3 = df["et_hour"] == 3
    m9 = df["et_hour"] == 9
    m14 = df["et_hour"] == 14
    # set opens so that (Open_br - Open_wti) is 0 at h3, +0.5 at h9
    df.loc[m3, "Open_br"] = df.loc[m3, "Open_wti"]
    df.loc[m9, "Open_br"] = df.loc[m9, "Open_wti"] + 0.5
    # closes at h14: spread back to 0 -> s14 = 0, ny_move = 0 - 0.5 = -0.5
    df.loc[m14, "Close_br"] = df.loc[m14, "Close_wti"]
    # recompute spread-dependent cols used by strategy? strategy uses raw Open/Close cols only.

    strat = registry.get_strategy("london_ny_drift")
    trades, _ = strat.generate_trades(df, [], cfg,
                                    params={"drift_thresh": 0.25, "london_hour": 3,
                                            "ny_entry_hour": 9, "ny_exit_hour": 14})
    assert len(trades) == 1
    t = trades[0]
    assert t.side == Side.SHORT_SPREAD
    assert t.signal_value == pytest.approx(0.5, abs=1e-6)
    # gross = -(s14 - s09) = -(0 - 0.5) = +0.5
    assert t.gross_pnl == pytest.approx(0.5, abs=1e-6)
    assert t.net_pnl == pytest.approx(0.5 - strat.default_cost)


def test_london_ny_drift_below_threshold(cfg):
    idx = hourly_index("2024-05-06 00:00", 24)
    df = align_pair(make_ohlcv(idx, 80), make_ohlcv(idx, 82))
    strat = registry.get_strategy("london_ny_drift")
    trades, _ = strat.generate_trades(df, [], cfg,
                                    params={"drift_thresh": 5.0, "london_hour": 3,
                                            "ny_entry_hour": 9, "ny_exit_hour": 14})
    assert trades == []
