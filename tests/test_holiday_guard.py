"""Holiday guard filter tests."""

from __future__ import annotations

import pandas as pd

from wb_arb.models import AssetClass, Side, Signal
from wb_arb.plugins import registry
from wb_arb.plugins.data.csv_provider import align_pair

from conftest import daily_index, make_ohlcv
from wb_arb.plugins.filters.holiday_guard import NYSE_HOLIDAYS


def test_holiday_guard_drops_holiday_dates(cfg):
    # build a frame spanning a known holiday: 2024-07-04 (Thursday)
    idx = daily_index("2024-07-01", 6)  # Jul 1..Jul 8 business days
    df = align_pair(make_ohlcv(idx, 80), make_ohlcv(idx, 82))
    f = registry.get_filter("holiday_guard")
    clean, counts = f.filter_bars(df, AssetClass.ETF, cfg)
    remaining = {str(d) for d in clean["et_date"].unique()}
    assert "2024-07-04" not in remaining
    assert counts.get("holiday_bars", 0) > 0


def test_holiday_guard_validate_signal(cfg):
    f = registry.get_filter("holiday_guard")
    hol = sorted(NYSE_HOLIDAYS)[0]
    sig = Signal(
        strategy="t", timestamp=pd.Timestamp(hol, tz="America/New_York").to_pydatetime(),
        side=Side.LONG_SPREAD, entry_label="x", exit_label="y",
        signal_value=0.0, threshold=0.0, wti_symbol="USO", brent_symbol="BNO",
        asset_class=AssetClass.ETF, wti_entry_price=1.0, brent_entry_price=1.0,
    )
    ok, reason = f.validate_signal(sig, cfg)
    assert not ok and "holiday" in reason.lower()
