"""Interactive Brokers historical bar data provider skeleton (`ib_async` / `ib_insync`)."""

from __future__ import annotations

from typing import Tuple

import pandas as pd

from wb_arb.config import AppConfig
from wb_arb.models import AssetClass
from wb_arb.plugins import registry
from wb_arb.plugins.base import DataProviderPlugin, PluginMeta


def _import_ib():
    try:
        from ib_async import IB, Future, Stock, util  # type: ignore
        return IB, Future, Stock, util
    except ImportError:
        try:
            from ib_insync import IB, Future, Stock, util  # type: ignore
            return IB, Future, Stock, util
        except ImportError as exc:
            raise ImportError(
                "IBKR data provider requires `ib_async` (or `ib_insync`). "
                "Install with: pip install -e '.[ibkr]'"
            ) from exc


@registry.register_data("ibkr")
class IBKRDataProvider(DataProviderPlugin):
    meta = PluginMeta(
        name="ibkr",
        kind="data",
        description="IBKR TWS/Gateway historical bar loader for explicit front-month CL/BZ & USO/BNO.",
    )

    def load_pair(
        self,
        asset_class: AssetClass,
        interval: str,
        cfg: AppConfig,
    ) -> Tuple[pd.DataFrame, pd.DataFrame]:
        IB, Future, Stock, util = _import_ib()
        bar_map = {"1d": "1 day", "1h": "1 hour", "5m": "5 mins", "1m": "1 min"}
        dur_map = {"1d": "1 Y", "1h": "60 D", "5m": "10 D", "1m": "2 D"}
        bar_size = bar_map.get(interval, "1 hour")
        duration = dur_map.get(interval, "30 D")

        ib = IB()
        ib.connect(cfg.ibkr.host, cfg.ibkr.port, clientId=cfg.ibkr.client_id + 1, readonly=True)
        try:
            if asset_class == AssetClass.ETF:
                wti_c = Stock(cfg.data.wti_etf_ticker, "SMART", "USD")
                br_c = Stock(cfg.data.brent_etf_ticker, "SMART", "USD")
                use_rth = True
            else:
                wti_c = self._resolve_front_future(ib, Future, "CL", cfg.ibkr.wti_exchange, cfg.ibkr.min_dte_days)
                br_c = self._resolve_front_future(ib, Future, "BZ", cfg.ibkr.brent_exchange, cfg.ibkr.min_dte_days)
                use_rth = False

            ib.qualifyContracts(wti_c, br_c)
            wti_bars = ib.reqHistoricalData(
                wti_c, endDateTime="", durationStr=duration, barSizeSetting=bar_size,
                whatToShow="TRADES", useRTH=use_rth, formatDate=2,
            )
            br_bars = ib.reqHistoricalData(
                br_c, endDateTime="", durationStr=duration, barSizeSetting=bar_size,
                whatToShow="TRADES", useRTH=use_rth, formatDate=2,
            )
            wti_df = self._bars_to_df(util.df(wti_bars))
            br_df = self._bars_to_df(util.df(br_bars))
            return wti_df, br_df
        finally:
            ib.disconnect()

    @staticmethod
    def _resolve_front_future(ib, Future, symbol: str, exchange: str, min_dte_days: int):
        details = ib.reqContractDetails(Future(symbol=symbol, exchange=exchange, currency="USD"))
        if not details:
            raise RuntimeError(f"No IBKR contract details returned for {symbol} on {exchange}")
        today = pd.Timestamp.utcnow().tz_localize(None)
        candidates = []
        for d in details:
            exp_str = d.contract.lastTradeDateOrContractMonth[:8]
            exp_dt = pd.to_datetime(exp_str, errors="coerce")
            if pd.notna(exp_dt) and (exp_dt - today).days >= min_dte_days:
                candidates.append((exp_dt, d.contract))
        if not candidates:
            raise RuntimeError(f"No active {symbol} contract with >= {min_dte_days} DTE")
        candidates.sort(key=lambda x: x[0])
        return candidates[0][1]

    @staticmethod
    def _bars_to_df(df: pd.DataFrame) -> pd.DataFrame:
        if df is None or df.empty:
            return pd.DataFrame(columns=["Open", "High", "Low", "Close", "Volume"])
        df = df.rename(
            columns={"date": "Datetime", "open": "Open", "high": "High", "low": "Low", "close": "Close", "volume": "Volume"}
        )
        df["Datetime"] = pd.to_datetime(df["Datetime"], utc=True)
        return df.set_index("Datetime")[["Open", "High", "Low", "Close", "Volume"]].sort_index()
