"""USO vs BNO daily spread z-score reversion strategy.

Computes the daily log spread change spr_ret = d(log BNO - log USO), standardizes
it against a trailing 60-day window (causal: z at t uses returns through t and a
std estimated only on data before t), and fades extreme moves: when yesterday's
|z| exceeds the threshold, take the opposite side from today's open to today's
close.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from wb_arb.config import AppConfig
from wb_arb.models import AssetClass, Side, Signal, TradeRecord
from wb_arb.plugins import registry
from wb_arb.plugins.base import PluginMeta, RiskFilterPlugin, StrategyPlugin
from wb_arb.plugins.strategies.etf_open_fade import _apply_filters


@registry.register_strategy("etf_spread_revert")
class ETFSpreadRevertStrategy(StrategyPlugin):
    meta = PluginMeta(
        name="etf_spread_revert",
        kind="strategy",
        description="Fades extreme daily USO/BNO spread moves (60d z-score) at next open -> close.",
    )
    asset_class = AssetClass.ETF
    required_interval = "1d"
    default_cost = 0.0006
    unit = "bps"

    def _add_z(self, df: pd.DataFrame, lookback: int) -> pd.DataFrame:
        df = df.copy()
        spr = np.log(df["Close_br"]) - np.log(df["Close_wti"])
        spr_ret = spr.diff()
        # std strictly before current bar -> no lookahead in the z denominator
        roll_std = spr_ret.rolling(lookback, min_periods=max(lookback // 2, 10)).std().shift(1)
        df["spr_z"] = spr_ret / roll_std.replace(0.0, np.nan)
        df["intra"] = np.log(df["Close_br"] / df["Open_br"]) - np.log(df["Close_wti"] / df["Open_wti"])
        return df

    def generate_trades(
        self,
        aligned_df: pd.DataFrame,
        filters: List[RiskFilterPlugin],
        cfg: AppConfig,
        params: Optional[Dict[str, Any]] = None,
        cost_override: Optional[float] = None,
    ) -> Tuple[List[TradeRecord], Dict[str, int]]:
        p = params or {}
        z_thresh = float(p.get("z_thresh", 2.0))
        lookback = int(p.get("lookback", 60))
        cost = self.default_cost if cost_override is None else float(cost_override)

        clean, rej = _apply_filters(aligned_df, self.asset_class, filters, cfg)
        df = self._add_z(clean, lookback)

        trades: List[TradeRecord] = []
        for idx in range(1, len(df)):
            row = df.iloc[idx]
            prev_z = float(df.iloc[idx - 1]["spr_z"])
            if not np.isfinite(prev_z) or abs(prev_z) <= z_thresh:
                continue
            direction = -1.0 if prev_z > 0 else 1.0
            side = Side.SHORT_SPREAD if direction < 0 else Side.LONG_SPREAD
            gross = direction * float(row["intra"])
            ts = df.index[idx].to_pydatetime()
            trades.append(
                TradeRecord(
                    strategy=self.meta.name,
                    entry_time=ts,
                    exit_time=ts,
                    side=side,
                    asset_class=self.asset_class,
                    signal_value=prev_z,
                    wti_entry=float(row["Open_wti"]),
                    wti_exit=float(row["Close_wti"]),
                    brent_entry=float(row["Open_br"]),
                    brent_exit=float(row["Close_br"]),
                    gross_pnl=gross,
                    cost=cost,
                    net_pnl=gross - cost,
                    unit=self.unit,
                    metadata={"spr_z": prev_z},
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
        z_thresh = float(p.get("z_thresh", 2.0))
        lookback = int(p.get("lookback", 60))

        clean, _ = _apply_filters(aligned_df, self.asset_class, filters, cfg)
        if len(clean) < 3:
            return None
        df = self._add_z(clean, lookback)
        z = float(df["spr_z"].iloc[-1])
        if not np.isfinite(z) or abs(z) <= z_thresh:
            return None
        cur = df.iloc[-1]
        return Signal(
            strategy=self.meta.name,
            timestamp=df.index[-1].to_pydatetime(),
            side=Side.SHORT_SPREAD if z > 0 else Side.LONG_SPREAD,
            entry_label="09:30 ET Open",
            exit_label="16:00 ET Close",
            signal_value=z,
            threshold=z_thresh,
            wti_symbol=cfg.data.wti_etf_ticker,
            brent_symbol=cfg.data.brent_etf_ticker,
            asset_class=self.asset_class,
            wti_entry_price=float(cur["Open_wti"]),
            brent_entry_price=float(cur["Open_br"]),
            reason=f"USO/BNO spread z-score {z:+.2f} (|z|>{z_thresh:.1f}), fading at open",
        )
