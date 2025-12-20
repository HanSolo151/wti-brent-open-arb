"""CL/BZ daily Brent-WTI spread level z-score mean-reversion strategy.

Uses the dollar spread S_t = Close_Brent - Close_WTI. A causal rolling z-score
measures how far the completed daily spread sits from its trailing mean. When
|z| is extreme, the next session open fades the spread and exits after a fixed
holding period at that day's close.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from wb_arb.config import AppConfig
from wb_arb.models import AssetClass, Side, Signal, TradeRecord
from wb_arb.plugins import registry
from wb_arb.plugins.base import PluginMeta, RiskFilterPlugin, StrategyPlugin
from wb_arb.plugins.strategies.etf_open_fade import _apply_filters


@registry.register_strategy("futures_daily_spread_revert")
class FuturesDailySpreadRevertStrategy(StrategyPlugin):
    meta = PluginMeta(
        name="futures_daily_spread_revert",
        kind="strategy",
        description="Fades extreme daily CL/BZ dollar-spread z-scores at next open, fixed multi-day hold.",
    )
    asset_class = AssetClass.FUTURES
    required_interval = "1d"
    default_cost = 0.04  # $0.04/bbl round-trip across both futures legs
    unit = "$"

    def _params(self, params: dict[str, Any] | None) -> dict[str, Any]:
        p = params or {}
        return {
            "lookback": int(p.get("lookback", 180)),
            "z_thresh": float(p.get("z_thresh", 1.75)),
            "hold_days": int(p.get("hold_days", 10)),
            # Calendar-time bound on the hold: hold_days counts *filtered* bars,
            # and upstream guards delete ~40%+ of days, so an uncapped "10-bar"
            # hold can stretch to months. Cap the real-time span.
            "max_hold_calendar_days": int(p.get("max_hold_calendar_days", 21)),
        }

    def _prepare(self, aligned_df: pd.DataFrame, params: dict[str, Any]) -> pd.DataFrame:
        df = aligned_df.copy()
        df["spr"] = df["Close_br"] - df["Close_wti"]
        df["spr_open"] = df["Open_br"] - df["Open_wti"]
        lookback = params["lookback"]
        min_periods = max(lookback // 2, 20)
        mu = df["spr"].rolling(lookback, min_periods=min_periods).mean()
        sd = df["spr"].rolling(lookback, min_periods=min_periods).std()
        df["spr_z"] = (df["spr"] - mu) / sd.replace(0.0, np.nan)
        return df

    def generate_trades(
        self,
        aligned_df: pd.DataFrame,
        filters: list[RiskFilterPlugin],
        cfg: AppConfig,
        params: dict[str, Any] | None = None,
        cost_override: float | None = None,
    ) -> tuple[list[TradeRecord], dict[str, int]]:
        p = self._params(params)
        cost = self.default_cost if cost_override is None else float(cost_override)
        clean, rej = _apply_filters(aligned_df, self.asset_class, filters, cfg)
        df = self._prepare(clean, p)
        hold_days = p["hold_days"]
        max_cal_days = p["max_hold_calendar_days"]
        z_thresh = p["z_thresh"]
        n = len(df)
        bar_days = df.index.values.astype("datetime64[D]")
        trades: list[TradeRecord] = []

        # Roll-window dates removed by roll_guard upstream: a multi-bar hold can
        # still span one in calendar time, embedding the contract-roll stitch
        # jump inside entry->exit PnL. Flag those holds rather than silently
        # calling the result "guarded". Mirrors RollGuardFilter's predicate.
        roll_dates: set = set()
        if cfg.risk.exclude_roll_windows and {"et_day", "et_date"} <= set(aligned_df.columns):
            dom = aligned_df["et_day"]
            lo_wti, hi_wti = cfg.risk.wti_roll_days
            in_roll = (
                (dom >= cfg.risk.brent_roll_days_end)
                | (dom <= cfg.risk.brent_roll_days_start)
                | ((dom >= lo_wti) & (dom <= hi_wti))
            )
            roll_dates = set(aligned_df.loc[in_roll, "et_date"])

        for i in range(1, n - hold_days + 1):
            signal_idx = i - 1
            z = float(df["spr_z"].iloc[signal_idx])
            if not np.isfinite(z) or abs(z) <= z_thresh:
                continue
            exit_idx = i + hold_days - 1
            if max_cal_days:
                cap = bar_days[i] + np.timedelta64(max_cal_days, "D")
                cap_idx = int(np.searchsorted(bar_days, cap, side="right")) - 1
                exit_idx = min(exit_idx, max(cap_idx, i))
            direction = -1.0 if z > 0 else 1.0
            entry_spread = float(df["spr_open"].iloc[i])
            exit_spread = float(df["spr"].iloc[exit_idx])
            gross = direction * (exit_spread - entry_spread)
            entry_date = pd.Timestamp(df.index[i]).date()
            exit_date = pd.Timestamp(df.index[exit_idx]).date()
            spans_roll = any(entry_date < d <= exit_date for d in roll_dates)
            trades.append(
                TradeRecord(
                    strategy=self.meta.name,
                    entry_time=df.index[i].to_pydatetime(),
                    exit_time=df.index[exit_idx].to_pydatetime(),
                    side=Side.SHORT_SPREAD if direction < 0 else Side.LONG_SPREAD,
                    asset_class=self.asset_class,
                    signal_value=z,
                    wti_entry=float(df["Open_wti"].iloc[i]),
                    wti_exit=float(df["Close_wti"].iloc[exit_idx]),
                    brent_entry=float(df["Open_br"].iloc[i]),
                    brent_exit=float(df["Close_br"].iloc[exit_idx]),
                    gross_pnl=gross,
                    cost=cost,
                    net_pnl=gross - cost,
                    unit=self.unit,
                    metadata={
                        "lookback": p["lookback"],
                        "z_thresh": z_thresh,
                        "hold_days": hold_days,
                        "spr_z": z,
                        "entry_spread": entry_spread,
                        "exit_spread": exit_spread,
                        "spans_roll_window": spans_roll,
                    },
                )
            )
        return trades, rej

    def latest_signal(
        self,
        aligned_df: pd.DataFrame,
        filters: list[RiskFilterPlugin],
        cfg: AppConfig,
        params: dict[str, Any] | None = None,
    ) -> Signal | None:
        p = self._params(params)
        clean, _ = _apply_filters(aligned_df, self.asset_class, filters, cfg)
        if len(clean) < p["lookback"] + 2:
            return None
        df = self._prepare(clean, p)
        z = float(df["spr_z"].iloc[-1])
        if not np.isfinite(z) or abs(z) <= p["z_thresh"]:
            return None
        row = df.iloc[-1]
        return Signal(
            strategy=self.meta.name,
            timestamp=df.index[-1].to_pydatetime(),
            side=Side.SHORT_SPREAD if z > 0 else Side.LONG_SPREAD,
            entry_label="next session Open",
            exit_label=f"{p['hold_days']} trading-day Close",
            signal_value=z,
            threshold=p["z_thresh"],
            wti_symbol="CL",
            brent_symbol="BZ",
            asset_class=self.asset_class,
            wti_entry_price=float(row["Open_wti"]),
            brent_entry_price=float(row["Open_br"]),
            metadata={
                "lookback": p["lookback"],
                "hold_days": p["hold_days"],
                "spr_z": z,
            },
            reason=(
                f"CL/BZ spread z {z:+.2f} beyond +/-{p['z_thresh']:.2f}; "
                f"{p['hold_days']}d hold"
            ),
        )
