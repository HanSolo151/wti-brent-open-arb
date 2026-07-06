"""Abstract base classes defining the wb-arb plugin contracts."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

from wb_arb.config import AppConfig
from wb_arb.models import AssetClass, ExecutionReceipt, OrderIntent, Signal, TradeRecord


@dataclass(frozen=True)
class PluginMeta:
    name: str
    kind: str           # "data" | "strategy" | "filter" | "execution"
    description: str
    version: str = "0.1.0"


class DataProviderPlugin(ABC):
    """Provides aligned OHLCV market data for WTI & Brent (Futures or ETFs)."""

    meta: PluginMeta

    @abstractmethod
    def load_pair(
        self,
        asset_class: AssetClass,
        interval: str,
        cfg: AppConfig,
    ) -> Tuple[pd.DataFrame, pd.DataFrame]:
        """Return (wti_df, brent_df) indexed by UTC-aware or naive DatetimeIndex."""

    def pull_and_cache(self, cfg: AppConfig) -> Dict[str, int]:
        """Optional: fetch fresh market data and store locally."""
        raise NotImplementedError(f"{self.meta.name} does not support pull_and_cache()")


class RiskFilterPlugin(ABC):
    """Causal data/pre-trade guard that flags or rejects unsafe bars/signals."""

    meta: PluginMeta

    @abstractmethod
    def filter_bars(
        self,
        aligned_df: pd.DataFrame,
        asset_class: AssetClass,
        cfg: AppConfig,
    ) -> Tuple[pd.DataFrame, Dict[str, int]]:
        """Return (clean_df, rejection_counts). Must never leak future bars."""

    def validate_signal(self, signal: Signal, cfg: AppConfig) -> Tuple[bool, str]:
        """Optional pre-trade check on a live signal."""
        return True, "ok"


class StrategyPlugin(ABC):
    """Generates causal opening-arbitrage signals and simulates trades."""

    meta: PluginMeta
    asset_class: AssetClass
    required_interval: str      # "1h" | "1d" | "5m"
    default_cost: float         # Default round-trip cost in trade units
    unit: str                   # "bps" | "$"

    @abstractmethod
    def generate_trades(
        self,
        aligned_df: pd.DataFrame,
        filters: List[RiskFilterPlugin],
        cfg: AppConfig,
        params: Optional[Dict[str, Any]] = None,
        cost_override: Optional[float] = None,
    ) -> Tuple[List[TradeRecord], Dict[str, int]]:
        """Run causal signal generation + exit matching across aligned_df."""

    @abstractmethod
    def latest_signal(
        self,
        aligned_df: pd.DataFrame,
        filters: List[RiskFilterPlugin],
        cfg: AppConfig,
        params: Optional[Dict[str, Any]] = None,
    ) -> Optional[Signal]:
        """Evaluate the most recent completed session open for live/paper dispatch."""


class ExecutionPlugin(ABC):
    """Dispatches paired WTI/Brent OrderIntents (dry-run, paper sim, or IBKR)."""

    meta: PluginMeta

    @abstractmethod
    def connect(self, cfg: AppConfig) -> None:
        """Establish connection / initialize executor state."""

    @abstractmethod
    def disconnect(self) -> None:
        """Cleanly close connections."""

    @abstractmethod
    def build_intent(self, signal: Signal, cfg: AppConfig) -> OrderIntent:
        """Convert a Signal into concrete LegSpecs sized per config."""

    @abstractmethod
    def submit(self, intent: OrderIntent, cfg: AppConfig) -> ExecutionReceipt:
        """Execute (or simulate in dry_run) a paired OrderIntent."""

    @abstractmethod
    def flatten_all(self, cfg: AppConfig) -> List[ExecutionReceipt]:
        """Emergency / scheduled exit for all open strategy positions."""
