"""Core domain models for signals, bar pairs, orders, trades, and metrics."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional


class Side(str, Enum):
    LONG_SPREAD = "LONG_SPREAD"    # Long Brent / Short WTI
    SHORT_SPREAD = "SHORT_SPREAD"  # Short Brent / Long WTI
    FLAT = "FLAT"


class AssetClass(str, Enum):
    ETF = "ETF"
    FUTURES = "FUTURES"


@dataclass(frozen=True)
class LegSpec:
    """Represents one leg of a paired crude trade."""

    symbol: str
    action: str          # "BUY" or "SELL"
    quantity: float
    asset_class: AssetClass
    exchange: str = "SMART"
    currency: str = "USD"
    expiry: Optional[str] = None  # YYYYMM for futures


@dataclass(frozen=True)
class Signal:
    """Causal trading signal emitted at a session open."""

    strategy: str
    timestamp: datetime
    side: Side
    entry_label: str
    exit_label: str
    signal_value: float          # e.g. gap in bps or drift in $/bbl
    threshold: float
    wti_symbol: str
    brent_symbol: str
    asset_class: AssetClass
    wti_entry_price: float
    brent_entry_price: float
    hedge_ratio: float = 1.0
    confidence: float = 1.0
    reason: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class OrderIntent:
    """Concrete paired execution intent derived from a Signal."""

    signal: Signal
    wti_leg: LegSpec
    brent_leg: LegSpec
    dry_run: bool = True
    order_type: str = "MKT"
    max_slippage_bps: float = 10.0
    scheduled_exit_utc: Optional[datetime] = None


@dataclass
class ExecutionReceipt:
    """Result of executing (or dry-running) a paired OrderIntent."""

    intent: OrderIntent
    status: str                  # "DRY_RUN", "FILLED", "PARTIAL", "REJECTED", "ERROR"
    wti_order_id: Optional[int] = None
    brent_order_id: Optional[int] = None
    wti_fill_price: Optional[float] = None
    brent_fill_price: Optional[float] = None
    message: str = ""
    timestamp: datetime = field(default_factory=datetime.utcnow)


@dataclass
class TradeRecord:
    """Completed backtest trade record."""

    strategy: str
    entry_time: datetime
    exit_time: datetime
    side: Side
    asset_class: AssetClass
    signal_value: float
    wti_entry: float
    wti_exit: float
    brent_entry: float
    brent_exit: float
    gross_pnl: float             # Return in decimal (ETF) or $/bbl (Futures)
    cost: float
    net_pnl: float
    unit: str                    # "bps" or "$"
    hedge_ratio: float = 1.0
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class BacktestSummary:
    """Aggregated performance summary for a strategy run."""

    strategy: str
    unit: str
    trades: int
    win_rate: float
    avg_net: float
    total_net: float
    profit_factor: float
    sharpe: float
    sortino: float
    t_stat: float
    max_drawdown: float
    yearly_breakdown: List[Dict[str, Any]] = field(default_factory=list)
    filtered_counts: Dict[str, int] = field(default_factory=dict)
