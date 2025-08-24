"""London Open (03:00 ET / 08:00 UK) single-hour spread dislocation fade strategy."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from wb_arb.config import AppConfig
from wb_arb.models import AssetClass, Side, Signal, TradeRecord
from wb_arb.plugins import registry
from wb_arb.plugins.base import PluginMeta, RiskFilterPlugin, StrategyPlugin
from wb_arb.plugins.strategies.etf_open_fade import _apply_filters


@registry.register_strategy("london_open_fade")
class LondonOpenFadeStrategy(StrategyPlugin):
    meta = PluginMeta(
        name="london_open_fade",
        kind="strategy",
        description="Fades clean 03:00 ET London Open spread dislocations over a +2h holding window.",
    )
    asset_class = AssetClass.FUTURES
    required_interval = "1h"
    default_cost = 0.04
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
        min_shock = float(p.get("min_shock", 0.12))
        max_shock = float(p.get("max_shock", 0.45))
        horizon = int(p.get("horizon_hours", 2))
        open_hour = int(p.get("open_hour", 3))
        cost = self.default_cost if cost_override is None else float(cost_override)

        clean, rej = _apply_filters(aligned_df, self.asset_class, filters, cfg)
        t_diff = (clean.index.to_series().shift(-horizon) - clean.index.to_series()).dt.total_seconds() / 3600.0
        fut_move = clean["spread"].shift(-horizon) - clean["spread"]

        valid = (
            (clean["et_hour"] == open_hour)
            & (t_diff == horizon)
            & (clean["Volume_wti"] > cfg.risk.min_wti_volume)
            & (clean["Volume_br"] > cfg.risk.min_brent_volume)
            & (clean["Volume_wti"].shift(-horizon) > cfg.risk.min_wti_volume)
            & (clean["Volume_br"].shift(-horizon) > cfg.risk.min_brent_volume)
            & (clean["d_spread"].abs() > min_shock)
            & (clean["d_spread"].abs() <= max_shock)
        )

        trades: List[TradeRecord] = []
        for pos in np.where(valid.values)[0]:
            row = clean.iloc[pos]
            nxt = clean.iloc[pos + horizon]
            ds = float(row["d_spread"])
            direction = -1.0 if ds > 0 else 1.0
            side = Side.SHORT_SPREAD if direction < 0 else Side.LONG_SPREAD
            gross = direction * float(fut_move.iloc[pos])
            trades.append(
                TradeRecord(
                    strategy=self.meta.name,
                    entry_time=clean.index[pos].to_pydatetime(),
                    exit_time=clean.index[pos + horizon].to_pydatetime(),
                    side=side,
                    asset_class=self.asset_class,
                    signal_value=ds,
                    wti_entry=float(row["Close_wti"]),
                    wti_exit=float(nxt["Close_wti"]),
                    brent_entry=float(row["Close_br"]),
                    brent_exit=float(nxt["Close_br"]),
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
        min_shock = float(p.get("min_shock", 0.12))
        max_shock = float(p.get("max_shock", 0.45))
        open_hour = int(p.get("open_hour", 3))

        clean, _ = _apply_filters(aligned_df, self.asset_class, filters, cfg)
        sub = clean[clean["et_hour"] == open_hour]
        if sub.empty:
            return None
        row = sub.iloc[-1]
        ds = float(row["d_spread"])
        if not (min_shock < abs(ds) <= max_shock):
            return None
        return Signal(
            strategy=self.meta.name,
            timestamp=sub.index[-1].to_pydatetime(),
            side=Side.SHORT_SPREAD if ds > 0 else Side.LONG_SPREAD,
            entry_label="04:00 ET (post-03:00 bar)",
            exit_label="+2h",
            signal_value=ds,
            threshold=min_shock,
            wti_symbol="CL",
            brent_symbol="BZ",
            asset_class=self.asset_class,
            wti_entry_price=float(row["Close_wti"]),
            brent_entry_price=float(row["Close_br"]),
            reason=f"London open hourly spread shock ${ds:+.3f}/bbl",
        )
