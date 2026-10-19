"""Pytest fixtures: synthetic WTI/Brent OHLCV frames and configs."""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
import pytest

from wb_arb.config import AppConfig
from wb_arb.plugins import bootstrap_plugins, registry

ET = "America/New_York"


def make_ohlcv(
    index: pd.DatetimeIndex,
    base: float = 80.0,
    drift: float = 0.0,
    vol: float = 1000.0,
) -> pd.DataFrame:
    """Deterministic OHLCV frame: gentle uptrend, constant volume."""
    n = len(index)
    close = base + drift * pd.Series(range(n), index=index) / max(n - 1, 1) * 5.0
    open_ = close.shift(1).fillna(base)
    return pd.DataFrame(
        {
            "Open": open_.values,
            "High": (open_ + 0.2).values,
            "Low": (open_ - 0.2).values,
            "Close": close.values,
            "Volume": [vol] * n,
        },
        index=index,
    )


def hourly_index(start: str, periods: int, freq: str = "h") -> pd.DatetimeIndex:
    return pd.date_range(start, periods=periods, freq=freq, tz=ET)


def daily_index(start: str, periods: int) -> pd.DatetimeIndex:
    return pd.date_range(start, periods=periods, freq="B", tz=ET)


@pytest.fixture
def cfg(tmp_path: Path) -> AppConfig:
    c = AppConfig()
    c.data.data_dir = tmp_path / "data"
    c.ibkr.dry_run = True
    return c


@pytest.fixture(scope="session", autouse=True)
def _plugins():
    bootstrap_plugins()
    return registry


def write_csv_pair(data_dir: Path, interval: str, wti_df: pd.DataFrame, br_df: pd.DataFrame,
                   wti_name: str = "WTI", br_name: str = "BRENT") -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    wti_df.to_csv(data_dir / f"{wti_name}_{interval}.csv")
    br_df.to_csv(data_dir / f"{br_name}_{interval}.csv")
