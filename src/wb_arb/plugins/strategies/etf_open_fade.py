"""USO vs BNO 09:30 ET Opening Gap Arbitrage strategies (1H intraday & 1D daily)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from wb_arb.config import AppConfig
from wb_arb.models import AssetClass, Side, Signal, TradeRecord
from wb_arb.plugins import registry
from wb_arb.plugins.base import PluginMeta, RiskFilterPlugin, StrategyPlugin


def _apply_filters(
    df: pd.DataFrame,
    asset_class: AssetClass,
    filters: List[RiskFilterPlugin],
    cfg: AppConfig,
) -> Tuple[pd.DataFrame, Dict[str, int]]:
    counts: Dict[str, int] = {}
    cur = df
    for f in filters:
        cur, c = f.filter_bars(cur, asset_class, cfg)
        for k, v in c.items():
            counts[k] = counts.get(k, 0) + v
    return cur, counts


@registry.register_strategy("etf_open_fade")
class ETFOpenFadeStrategy(StrategyPlugin):
    meta = PluginMeta(
        name="etf_open_fade",
        kind="strategy",
        description="USO/BNO 09:30 ET opening relative-gap fade -> 11:30 ET exit (roll-free).",
    )
    asset_class = AssetClass.ETF
    required_interval = "1h"
    default_cost = 0.0006  # 6 bps round-trip across both legs
    unit = "bps"

    def _build_sessions(self, df: pd.DataFrame, exit_bar_offset: int) -> pd.DataFrame:
        rows = []
        for d, grp in df.groupby("et_date"):
            grp = grp.sort_index()
            if len(grp) <= max(exit_bar_offset, 2):
                continue
            rows.append({
                "date": d,
                "entry_time": grp.index[0].to_pydatetime(),
                "exit_time": grp.index[exit_bar_offset].to_pydatetime(),
                "o_uso": float(grp.iloc[0]["Open_uso"] if "Open_uso" in grp else grp.iloc[0]["Open_wti"]),
                "x_uso": float(grp.iloc[exit_bar_offset]["Close_uso"] if "Close_uso" in grp else grp.iloc[exit_bar_offset]["Close_wti"]),
                "eod_uso": float(grp.iloc[-1]["Close_uso"] if "Close_uso" in grp else grp.iloc[-1]["Close_wti"]),
                "o_bno": float(grp.iloc[0]["Open_bno"] if "Open_bno" in grp else grp.iloc[0]["Open_br"]),
                "x_bno": float(grp.iloc[exit_bar_offset]["Close_bno"] if "Close_bno" in grp else grp.iloc[exit_bar_offset]["Close_br"]),
                "eod_bno": float(grp.iloc[-1]["Close_bno"] if "Close_bno" in grp else grp.iloc[-1]["Close_br"]),
            })
        if not rows:
            return pd.DataFrame()
        ed = pd.DataFrame(rows)
        ed["gap"] = np.log(ed["o_bno"] / ed["eod_bno"].shift(1)) - np.log(ed["o_uso"] / ed["eod_uso"].shift(1))
        ed["ret"] = np.log(ed["x_bno"] / ed["o_bno"]) - np.log(ed["x_uso"] / ed["o_uso"])
        return ed

    def generate_trades(
        self,
        aligned_df: pd.DataFrame,
        filters: List[RiskFilterPlugin],
        cfg: AppConfig,
        params: Optional[Dict[str, Any]] = None,
        cost_override: Optional[float] = None,
    ) -> Tuple[List[TradeRecord], Dict[str, int]]:
        p = params or {}
        gap_thresh_bps = float(p.get("gap_thresh_bps", 60.0))
        exit_bar_offset = int(p.get("exit_bar_offset", 1))  # 1 => close of 10:30-11:30 bar (11:30 ET)
        cost = self.default_cost if cost_override is None else float(cost_override)

        clean, rej = _apply_filters(aligned_df, self.asset_class, filters, cfg)
        ed = self._build_sessions(clean, exit_bar_offset)
        if ed.empty:
            return [], rej

        thresh = gap_thresh_bps / 10000.0
        trades: List[TradeRecord] = []
        for _, row in ed.dropna(subset=["gap", "ret"]).iterrows():
            gap = float(row["gap"])
            if abs(gap) <= thresh:
                continue
            direction = -1.0 if gap > 0 else 1.0
            side = Side.SHORT_SPREAD if direction < 0 else Side.LONG_SPREAD
            gross = direction * float(row["ret"])
            trades.append(
                TradeRecord(
                    strategy=self.meta.name,
                    entry_time=row["entry_time"],
                    exit_time=row["exit_time"],
                    side=side,
                    asset_class=self.asset_class,
                    signal_value=gap * 10000.0,
                    wti_entry=float(row["o_uso"]),
                    wti_exit=float(row["x_uso"]),
                    brent_entry=float(row["o_bno"]),
                    brent_exit=float(row["x_bno"]),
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
        gap_thresh_bps = float(p.get("gap_thresh_bps", 60.0))
        clean, _ = _apply_filters(aligned_df, self.asset_class, filters, cfg)
        dates = sorted(clean["et_date"].unique())
        if len(dates) < 2:
            return None
        prev_grp = clean[clean["et_date"] == dates[-2]].sort_index()
        cur_grp = clean[clean["et_date"] == dates[-1]].sort_index()
        if prev_grp.empty or cur_grp.empty:
            return None

        o_uso = float(cur_grp.iloc[0]["Open_wti"])
        o_bno = float(cur_grp.iloc[0]["Open_br"])
        p_uso = float(prev_grp.iloc[-1]["Close_wti"])
        p_bno = float(prev_grp.iloc[-1]["Close_br"])
        gap = float(np.log(o_bno / p_bno) - np.log(o_uso / p_uso))
        gap_bps = gap * 10000.0
        if abs(gap_bps) <= gap_thresh_bps:
            return None

        side = Side.SHORT_SPREAD if gap > 0 else Side.LONG_SPREAD
        return Signal(
            strategy=self.meta.name,
            timestamp=cur_grp.index[0].to_pydatetime(),
            side=side,
            entry_label="09:30 ET Open",
            exit_label="11:30 ET",
            signal_value=gap_bps,
            threshold=gap_thresh_bps,
            wti_symbol=cfg.data.wti_etf_ticker,
            brent_symbol=cfg.data.brent_etf_ticker,
            asset_class=self.asset_class,
            wti_entry_price=o_uso,
            brent_entry_price=o_bno,
            reason=f"BNO-USO overnight gap {gap_bps:+.1f} bps exceeds +/-{gap_thresh_bps:.0f} bps",
        )


@registry.register_strategy("etf_daily_open_fade")
class ETFDailyOpenFadeStrategy(StrategyPlugin):
    meta = PluginMeta(
        name="etf_daily_open_fade",
        kind="strategy",
        description="USO/BNO 16-year daily Open-to-Close relative gap fade (2010-2026 benchmark).",
    )
    asset_class = AssetClass.ETF
    required_interval = "1d"
    default_cost = 0.0006
    unit = "bps"

    def generate_trades(
        self,
        aligned_df: pd.DataFrame,
        filters: List[RiskFilterPlugin],
        cfg: AppConfig,
        params: Optional[Dict[str, Any]] = None,
        cost_override: Optional[float] = None,
    ) -> Tuple[List[TradeRecord], Dict[str, int]]:
        p = params or {}
        gap_thresh_bps = float(p.get("gap_thresh_bps", 60.0))
        cost = self.default_cost if cost_override is None else float(cost_override)
        clean, rej = _apply_filters(aligned_df, self.asset_class, filters, cfg)

        df = clean.copy()
        df["gap"] = np.log(df["Open_br"] / df["Close_br"].shift(1)) - np.log(df["Open_wti"] / df["Close_wti"].shift(1))
        df["intra"] = np.log(df["Close_br"] / df["Open_br"]) - np.log(df["Close_wti"] / df["Open_wti"])
        thresh = gap_thresh_bps / 10000.0

        trades: List[TradeRecord] = []
        for idx, row in df.dropna(subset=["gap", "intra"]).iterrows():
            gap = float(row["gap"])
            if abs(gap) <= thresh:
                continue
            direction = -1.0 if gap > 0 else 1.0
            side = Side.SHORT_SPREAD if direction < 0 else Side.LONG_SPREAD
            gross = direction * float(row["intra"])
            ts = idx.to_pydatetime()
            trades.append(
                TradeRecord(
                    strategy=self.meta.name,
                    entry_time=ts,
                    exit_time=ts,
                    side=side,
                    asset_class=self.asset_class,
                    signal_value=gap * 10000.0,
                    wti_entry=float(row["Open_wti"]),
                    wti_exit=float(row["Close_wti"]),
                    brent_entry=float(row["Open_br"]),
                    brent_exit=float(row["Close_br"]),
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
        gap_thresh_bps = float(p.get("gap_thresh_bps", 60.0))
        clean, _ = _apply_filters(aligned_df, self.asset_class, filters, cfg)
        if len(clean) < 2:
            return None
        prev, cur = clean.iloc[-2], clean.iloc[-1]
        gap_bps = float((np.log(cur["Open_br"] / prev["Close_br"]) - np.log(cur["Open_wti"] / prev["Close_wti"])) * 10000.0)
        if abs(gap_bps) <= gap_thresh_bps:
            return None
        return Signal(
            strategy=self.meta.name,
            timestamp=clean.index[-1].to_pydatetime(),
            side=Side.SHORT_SPREAD if gap_bps > 0 else Side.LONG_SPREAD,
            entry_label="09:30 ET Open",
            exit_label="16:00 ET Close",
            signal_value=gap_bps,
            threshold=gap_thresh_bps,
            wti_symbol=cfg.data.wti_etf_ticker,
            brent_symbol=cfg.data.brent_etf_ticker,
            asset_class=self.asset_class,
            wti_entry_price=float(cur["Open_wti"]),
            brent_entry_price=float(cur["Open_br"]),
            reason=f"Daily open relative gap {gap_bps:+.1f} bps",
        )
