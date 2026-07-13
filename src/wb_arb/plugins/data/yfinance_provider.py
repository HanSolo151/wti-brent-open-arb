"""Yahoo Finance data provider plugin for pulling & caching CL=F, BZ=F, USO, BNO."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, Tuple

import pandas as pd
import yfinance as yf

from wb_arb.config import AppConfig
from wb_arb.models import AssetClass
from wb_arb.plugins import registry
from wb_arb.plugins.base import DataProviderPlugin, PluginMeta

DEFAULT_PERIODS = {
    "1d": "max",
    "1h": "730d",
    "5m": "60d",
    "1m": "7d",
}


def _download_clean(ticker: str, interval: str, period: str) -> pd.DataFrame:
    df = yf.download(ticker, period=period, interval=interval, progress=False, auto_adjust=False)
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    return df.dropna(subset=["Open", "Close"])


@registry.register_data("yfinance")
class YFinanceDataProvider(DataProviderPlugin):
    meta = PluginMeta(
        name="yfinance",
        kind="data",
        description="Fetches live/historical CL=F, BZ=F, USO, BNO via Yahoo Finance and caches CSVs.",
    )

    def load_pair(
        self,
        asset_class: AssetClass,
        interval: str,
        cfg: AppConfig,
    ) -> Tuple[pd.DataFrame, pd.DataFrame]:
        period = DEFAULT_PERIODS.get(interval, "60d")
        if asset_class == AssetClass.FUTURES:
            wti_t, br_t = cfg.data.wti_futures_ticker, cfg.data.brent_futures_ticker
        else:
            wti_t, br_t = cfg.data.wti_etf_ticker, cfg.data.brent_etf_ticker
        return _download_clean(wti_t, interval, period), _download_clean(br_t, interval, period)

    def pull_and_cache(
        self,
        cfg: AppConfig,
        intervals: Tuple[str, ...] = ("1d", "1h", "5m"),
        universe: str = "all",
    ) -> Dict[str, int]:
        out_dir = Path(cfg.data.data_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        pairs = []
        if universe in ("all", "futures"):
            pairs.extend([("WTI", cfg.data.wti_futures_ticker), ("BRENT", cfg.data.brent_futures_ticker)])
        if universe in ("all", "etfs"):
            pairs.extend([("USO", cfg.data.wti_etf_ticker), ("BNO", cfg.data.brent_etf_ticker)])

        counts: Dict[str, int] = {}
        for label, ticker in pairs:
            for iv in intervals:
                period = DEFAULT_PERIODS.get(iv, "60d")
                df = _download_clean(ticker, iv, period)
                target = out_dir / f"{label}_{iv}.csv"
                df.to_csv(target)
                counts[f"{label}_{iv}"] = len(df)
        return counts
