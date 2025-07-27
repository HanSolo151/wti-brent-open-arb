"""Futures asynchronous roll-window guard plugin."""

from __future__ import annotations

from typing import Dict, Tuple

import pandas as pd

from wb_arb.config import AppConfig
from wb_arb.models import AssetClass, Signal
from wb_arb.plugins import registry
from wb_arb.plugins.base import PluginMeta, RiskFilterPlugin


@registry.register_filter("roll_guard")
class RollGuardFilter(RiskFilterPlugin):
    meta = PluginMeta(
        name="roll_guard",
        kind="filter",
        description="Excludes asynchronous CL (days 18-24) & BZ (days 28-3) roll windows on futures.",
    )

    def filter_bars(
        self,
        aligned_df: pd.DataFrame,
        asset_class: AssetClass,
        cfg: AppConfig,
    ) -> Tuple[pd.DataFrame, Dict[str, int]]:
        if asset_class != AssetClass.FUTURES or not cfg.risk.exclude_roll_windows:
            return aligned_df, {}

        dom = aligned_df["et_day"]
        lo_wti, hi_wti = cfg.risk.wti_roll_days
        in_roll = (
            (dom >= cfg.risk.brent_roll_days_end)
            | (dom <= cfg.risk.brent_roll_days_start)
            | ((dom >= lo_wti) & (dom <= hi_wti))
        )
        roll_dates = set(aligned_df.loc[in_roll, "et_date"])
        keep_mask = ~aligned_df["et_date"].isin(roll_dates)
        rejected = int((~keep_mask).sum())
        return aligned_df.loc[keep_mask].copy(), {"roll_window_bars": rejected}

    def validate_signal(self, signal: Signal, cfg: AppConfig) -> Tuple[bool, str]:
        if signal.asset_class != AssetClass.FUTURES or not cfg.risk.exclude_roll_windows:
            return True, "ok"
        dom = signal.timestamp.day
        lo_wti, hi_wti = cfg.risk.wti_roll_days
        if dom >= cfg.risk.brent_roll_days_end or dom <= cfg.risk.brent_roll_days_start:
            return False, f"Brent roll window (day={dom})"
        if lo_wti <= dom <= hi_wti:
            return False, f"WTI roll window (day={dom})"
        return True, "ok"
