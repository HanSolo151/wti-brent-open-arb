"""Futures London-to-New-York session drift reversion strategy (03:00->09:00 ET faded @ 09:00->14:00 ET)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from wb_arb.config import AppConfig
from wb_arb.models import AssetClass, Side, Signal, TradeRecord
from wb_arb.plugins import registry
from wb_arb.plugins.base import PluginMeta, RiskFilterPlugin, StrategyPlugin
from wb_arb.plugins.strategies.etf_open_fade import _apply_filters


@registry.register_strategy("london_ny_drift")
class LondonNYDriftStrategy(StrategyPlugin):
    meta = PluginMeta(
        name="london_ny_drift",
        kind="strategy",
        description="Fades London session (03:00->09:00 ET) Brent-WTI drift at 09:00 NYMEX Open to 14:00 ET.",
    )
    asset_class = AssetClass.FUTURES
    required_interval = "1h"
    default_cost = 0.04  # $0.04/bbl round-trip across both futures legs
    unit = "$"

    def generate_trades(
        self,
        aligned_df: pd.DataFrame,
        filters: List[RiskFilterPlugin],
        cfg: AppConfig,
        params: Optional[Dict[str, Any]] = None,
        cost_override: Optional[float] = None,
    ) -> Tuple[List[TradeRecord], Dict[str, int]]:
        p = params or {}
        drift_thresh = float(p.get("drift_thresh", 0.25))
        lon_hour = int(p.get("london_hour", 3))
        ny_entry_hour = int(p.get("ny_entry_hour", 9))
        ny_exit_hour = int(p.get("ny_exit_hour", 14))
        cost = self.default_cost if cost_override is None else float(cost_override)

        # Avoid dropping roll-month dates automatically unless RollGuard is explicitly passed;
        # GlitchGuard still cleans bad ticks.
        clean, rej = _apply_filters(aligned_df, self.asset_class, filters, cfg)
        trades: List[TradeRecord] = []

        for _, grp in clean.groupby("et_date"):
            by_h = grp.groupby("et_hour").first()
            if not all(h in by_h.index for h in (lon_hour, ny_entry_hour, ny_exit_hour)):
                continue
            r9 = by_h.loc[ny_entry_hour]
            r14 = by_h.loc[ny_exit_hour]
            if r9["Volume_br"] <= cfg.risk.min_brent_volume or r14["Volume_br"] <= cfg.risk.min_brent_volume:
                continue

            r3 = by_h.loc[lon_hour]
            s03 = float(r3["Open_br"] - r3["Open_wti"])
            s09 = float(r9["Open_br"] - r9["Open_wti"])
            s14 = float(r14["Close_br"] - r14["Close_wti"])
            drift = s09 - s03
            if abs(drift) <= drift_thresh:
                continue

            direction = -1.0 if drift > 0 else 1.0
            side = Side.SHORT_SPREAD if direction < 0 else Side.LONG_SPREAD
            ny_move = s14 - s09
            gross = direction * ny_move

            entry_ts = grp[grp["et_hour"] == ny_entry_hour].index[0].to_pydatetime()
            exit_ts = grp[grp["et_hour"] == ny_exit_hour].index[0].to_pydatetime()
            trades.append(
                TradeRecord(
                    strategy=self.meta.name,
                    entry_time=entry_ts,
                    exit_time=exit_ts,
                    side=side,
                    asset_class=self.asset_class,
                    signal_value=drift,
                    wti_entry=float(r9["Open_wti"]),
                    wti_exit=float(r14["Close_wti"]),
                    brent_entry=float(r9["Open_br"]),
                    brent_exit=float(r14["Close_br"]),
                    gross_pnl=gross,
                    cost=cost,
                    net_pnl=gross - cost,
                    unit=self.unit,
                )
            )
        return trades, rej

    def latest_signal(
        self,
        aligned_df: pd.DataFrame,
        filters: List[RiskFilterPlugin],
        cfg: AppConfig,
        params: Optional[Dict[str, Any]] = None,
    ) -> Optional[Signal]:
        p = params or {}
        drift_thresh = float(p.get("drift_thresh", 0.25))
        lon_hour = int(p.get("london_hour", 3))
        ny_entry_hour = int(p.get("ny_entry_hour", 9))

        clean, _ = _apply_filters(aligned_df, self.asset_class, filters, cfg)
        if clean.empty:
            return None
        latest_date = sorted(clean["et_date"].unique())[-1]
        by_h = clean[clean["et_date"] == latest_date].groupby("et_hour").first()
        if lon_hour not in by_h.index or ny_entry_hour not in by_h.index:
            return None

        r3, r9 = by_h.loc[lon_hour], by_h.loc[ny_entry_hour]
        drift = float((r9["Open_br"] - r9["Open_wti"]) - (r3["Open_br"] - r3["Open_wti"]))
        if abs(drift) <= drift_thresh:
            return None

        entry_ts = clean[(clean["et_date"] == latest_date) & (clean["et_hour"] == ny_entry_hour)].index[0].to_pydatetime()
        return Signal(
            strategy=self.meta.name,
            timestamp=entry_ts,
            side=Side.SHORT_SPREAD if drift > 0 else Side.LONG_SPREAD,
            entry_label=f"{ny_entry_hour:02d}:00 ET NYMEX Open",
            exit_label="14:00 ET Settlement",
            signal_value=drift,
            threshold=drift_thresh,
            wti_symbol="CL",
            brent_symbol="BZ",
            asset_class=self.asset_class,
            wti_entry_price=float(r9["Open_wti"]),
            brent_entry_price=float(r9["Open_br"]),
            reason=f"London (03->09 ET) spread drift ${drift:+.3f}/bbl exceeds +/-${drift_thresh:.2f}",
        )
