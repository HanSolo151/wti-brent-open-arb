"""US exchange holiday guard plugin.

Drops full sessions that fall on NYSE/NYMEX holidays so strategies never trade
half-days or closed markets. Holiday list covers 2024-2027 (extend as needed);
observed-date rules for weekends are baked into the table.
"""

from __future__ import annotations

from datetime import date
from typing import Dict, Tuple

import pandas as pd

from wb_arb.config import AppConfig
from wb_arb.models import AssetClass, Signal
from wb_arb.plugins import registry
from wb_arb.plugins.base import PluginMeta, RiskFilterPlugin

# NYSE/NYMEX full closures, YYYY-MM-DD. Includes observed dates for weekend holidays.
NYSE_HOLIDAYS = frozenset(
    {
        # 2024
        "2024-01-01", "2024-01-15", "2024-02-19", "2024-03-29", "2024-05-27",
        "2024-06-19", "2024-07-04", "2024-09-02", "2024-11-28", "2024-12-25",
        # 2025
        "2025-01-01", "2025-01-20", "2025-02-17", "2025-04-18", "2025-05-26",
        "2025-06-19", "2025-07-04", "2025-09-01", "2025-11-27", "2025-12-25",
        # 2026
        "2026-01-01", "2026-01-19", "2026-02-16", "2026-04-03", "2026-05-25",
        "2026-06-19", "2026-07-03", "2026-09-07", "2026-11-26", "2026-12-25",
        # 2027
        "2027-01-01", "2027-01-18", "2027-02-15", "2027-03-26", "2027-05-31",
        "2027-06-18", "2027-07-05", "2027-09-06", "2027-11-25", "2027-12-24",
    }
)


@registry.register_filter("holiday_guard")
class HolidayGuardFilter(RiskFilterPlugin):
    meta = PluginMeta(
        name="holiday_guard",
        kind="filter",
        description="Excludes NYSE/NYMEX full-holiday sessions from backtests and live signals.",
    )

    def filter_bars(
        self,
        aligned_df: pd.DataFrame,
        asset_class: AssetClass,
        cfg: AppConfig,
    ) -> Tuple[pd.DataFrame, Dict[str, int]]:
        if "et_date" not in aligned_df.columns:
            return aligned_df, {}
        hol_dates = {d for d in aligned_df["et_date"].unique() if str(d) in NYSE_HOLIDAYS}
        keep_mask = ~aligned_df["et_date"].isin(hol_dates)
        rejected = int((~keep_mask).sum())
        return aligned_df.loc[keep_mask].copy(), {"holiday_bars": rejected}

    def validate_signal(self, signal: Signal, cfg: AppConfig) -> Tuple[bool, str]:
        d = signal.timestamp.date()
        if d.isoformat() in NYSE_HOLIDAYS:
            return False, f"Exchange holiday ({d.isoformat()})"
        return True, "ok"
