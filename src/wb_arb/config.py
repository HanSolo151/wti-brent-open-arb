"""Pydantic configuration models with JSON loading support."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class DataConfig(BaseModel):
    data_dir: Path = Field(default=Path("data/crude"))
    provider: str = Field(default="csv", description="Registered data provider plugin ('csv', 'yfinance', 'ibkr')")
    wti_futures_ticker: str = "CL=F"
    brent_futures_ticker: str = "BZ=F"
    wti_etf_ticker: str = "USO"
    brent_etf_ticker: str = "BNO"


class RiskConfig(BaseModel):
    exclude_roll_windows: bool = True
    wti_roll_days: tuple[int, int] = (18, 24)
    brent_roll_days_end: int = 28
    brent_roll_days_start: int = 3
    max_hourly_spread_jump: float = 0.45
    max_hourly_div_ret: float = 0.008
    min_wti_volume: float = 100.0
    min_brent_volume: float = 50.0
    max_daily_trades: int = 1
    max_notional_usd: float = 25000.0
    daily_loss_limit_usd: float = 1000.0


class IBKRConfig(BaseModel):
    host: str = "127.0.0.1"
    port: int = 7497            # 7497=TWS Paper, 7496=TWS Live, 4002=Gateway Paper
    client_id: int = 42
    account: Optional[str] = None
    dry_run: bool = True
    etf_notional_per_leg_usd: float = 5000.0
    futures_contracts: int = 1
    wti_exchange: str = "NYMEX"
    brent_exchange: str = "NYMEX"  # or IPE/ICE depending on market data permissions
    min_dte_days: int = 7       # Minimum days to expiry when picking front-month contract


class StrategyRunConfig(BaseModel):
    strategy: str = "etf_open_fade"
    cost_per_trade: Optional[float] = None  # None = use strategy default (0.0006 for ETF, 0.04 for Fut)
    params: Dict[str, Any] = Field(default_factory=dict)
    filters: List[str] = Field(default_factory=lambda: ["roll_guard", "glitch_guard"])


class AppConfig(BaseModel):
    data: DataConfig = Field(default_factory=DataConfig)
    risk: RiskConfig = Field(default_factory=RiskConfig)
    ibkr: IBKRConfig = Field(default_factory=IBKRConfig)
    run: StrategyRunConfig = Field(default_factory=StrategyRunConfig)
    extra_plugins: List[str] = Field(default_factory=list)

    @classmethod
    def from_json(cls, path: str | Path) -> "AppConfig":
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls.model_validate(raw)

    def to_json(self, path: str | Path) -> None:
        Path(path).write_text(self.model_dump_json(indent=2), encoding="utf-8")
