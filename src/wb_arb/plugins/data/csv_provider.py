"""Local CSV data provider plugin (works offline after `wb-arb pull`)."""

from __future__ import annotations

from pathlib import Path
from typing import Tuple

import pandas as pd

from wb_arb.config import AppConfig
from wb_arb.models import AssetClass
from wb_arb.plugins import registry
from wb_arb.plugins.base import DataProviderPlugin, PluginMeta


def _read_ohlcv_csv(path: Path) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(
            f"Missing data file {path}. Run `wb-arb pull` first or use `--data-source yfinance`."
        )
    df = pd.read_csv(path, index_col=0, parse_dates=True)
    df = df.sort_index()
    for col in ("Open", "High", "Low", "Close", "Volume"):
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    return df.dropna(subset=["Open", "Close"])


def align_pair(wti_df: pd.DataFrame, brent_df: pd.DataFrame) -> pd.DataFrame:
    """Inner-join WTI and Brent OHLCV frames and compute spread helper columns."""
    cols = [c for c in ("Open", "High", "Low", "Close", "Volume") if c in wti_df.columns and c in brent_df.columns]
    df = wti_df[cols].join(brent_df[cols], lsuffix="_wti", rsuffix="_br", how="inner").dropna()
    if df.index.tz is not None:
        et_time = df.index.tz_convert("America/New_York")
        df["et_date"] = et_time.date
        df["et_day"] = et_time.day
        df["et_hour"] = et_time.hour
    else:
        df["et_date"] = df.index.date
        df["et_day"] = df.index.day
        df["et_hour"] = 0
    df["spread"] = df["Close_br"] - df["Close_wti"]
    df["d_spread"] = df["spread"].diff()
    df["ret_wti"] = df["Close_wti"].pct_change()
    df["ret_br"] = df["Close_br"].pct_change()
    df["div_ret"] = df["ret_br"] - df["ret_wti"]
    return df


@registry.register_data("csv")
class CsvDataProvider(DataProviderPlugin):
    meta = PluginMeta(
        name="csv",
        kind="data",
        description="Reads cached WTI/Brent/USO/BNO CSVs from local data_dir (offline-ready).",
    )

    def load_pair(
        self,
        asset_class: AssetClass,
        interval: str,
        cfg: AppConfig,
    ) -> Tuple[pd.DataFrame, pd.DataFrame]:
        base = Path(cfg.data.data_dir)
        if asset_class == AssetClass.FUTURES:
            wti_path = base / f"WTI_{interval}.csv"
            br_path = base / f"BRENT_{interval}.csv"
        else:
            wti_path = base / f"USO_{interval}.csv"
            br_path = base / f"BNO_{interval}.csv"
        return _read_ohlcv_csv(wti_path), _read_ohlcv_csv(br_path)
