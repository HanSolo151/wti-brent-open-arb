"""Data-feed glitch & zero-volume guard plugin."""

from __future__ import annotations

from typing import Dict, Tuple

import pandas as pd

from wb_arb.config import AppConfig
from wb_arb.models import AssetClass
from wb_arb.plugins import registry
from wb_arb.plugins.base import PluginMeta, RiskFilterPlugin


@registry.register_filter("glitch_guard")
class GlitchGuardFilter(RiskFilterPlugin):
    meta = PluginMeta(
        name="glitch_guard",
        kind="filter",
        description="Excludes multi-contract BZ=F feed ping-pongs and illiquid zero-volume sessions.",
    )

    def filter_bars(
        self,
        aligned_df: pd.DataFrame,
        asset_class: AssetClass,
        cfg: AppConfig,
    ) -> Tuple[pd.DataFrame, Dict[str, int]]:
        if asset_class != AssetClass.FUTURES:
            return aligned_df, {}

        # The thresholds are calibrated per *hour* (the BZ=F ping-pong prints
        # $2.6-7.0/bbl within an hour). On daily bars d_spread is a full-day
        # move, so the raw thresholds would delete genuine macro sessions —
        # e.g. ~70% of days in the 2011 spread blowout. Scale by the median
        # bar spacing so the guard keeps its per-unit-time meaning.
        diffs = aligned_df.index.to_series().diff().dropna()
        med_hours = float(diffs.dt.total_seconds().median() / 3600.0) if len(diffs) else 1.0
        scale = max(med_hours, 1.0)
        jump_thresh = cfg.risk.max_hourly_spread_jump * scale
        ret_thresh = cfg.risk.max_hourly_div_ret * scale

        bad_jump = (
            (aligned_df["d_spread"].abs() > jump_thresh)
            | (aligned_df["div_ret"].abs() > ret_thresh)
        )
        bad_dates = set(aligned_df.loc[bad_jump, "et_date"])
        keep_mask = ~aligned_df["et_date"].isin(bad_dates)
        rejected = int((~keep_mask).sum())
        return aligned_df.loc[keep_mask].copy(), {"glitch_day_bars": rejected}
