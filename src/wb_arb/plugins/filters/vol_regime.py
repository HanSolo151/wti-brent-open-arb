"""Optional volatility regime filter plugin (example/configurable)."""

from __future__ import annotations

from typing import Dict, Tuple

import pandas as pd

from wb_arb.config import AppConfig
from wb_arb.models import AssetClass
from wb_arb.plugins import registry
from wb_arb.plugins.base import PluginMeta, RiskFilterPlugin


@registry.register_filter("vol_regime")
class VolatilityRegimeFilter(RiskFilterPlugin):
    meta = PluginMeta(
        name="vol_regime",
        kind="filter",
        description="Allows trades only when 20-bar spread std exceeds minimum threshold (active regime).",
    )

    def __init__(self, min_spread_std: float = 0.03) -> None:
        self.min_spread_std = min_spread_std

    def filter_bars(
        self,
        aligned_df: pd.DataFrame,
        asset_class: AssetClass,
        cfg: AppConfig,
    ) -> Tuple[pd.DataFrame, Dict[str, int]]:
        df = aligned_df.copy()
        vol = df["d_spread"].rolling(20, min_periods=5).std().shift(1)
        mask = vol.isna() | (vol >= self.min_spread_std)
        return df.loc[mask].copy(), {"low_vol_bars": int((~mask).sum())}
