"""Paper trade simulator / JSONL ledger execution plugin (default safe executor)."""

from __future__ import annotations

import json
import math
from datetime import datetime
from pathlib import Path
from typing import List

from wb_arb.config import AppConfig
from wb_arb.models import AssetClass, ExecutionReceipt, LegSpec, OrderIntent, Side, Signal
from wb_arb.plugins import registry
from wb_arb.plugins.base import ExecutionPlugin, PluginMeta


def build_paired_legs(signal: Signal, cfg: AppConfig) -> tuple[LegSpec, LegSpec]:
    """Translate a Signal into concrete WTI and Brent LegSpecs."""
    if signal.side == Side.LONG_SPREAD:
        # Long Brent, Short WTI
        br_action, wti_action = "BUY", "SELL"
    elif signal.side == Side.SHORT_SPREAD:
        # Short Brent, Long WTI
        br_action, wti_action = "SELL", "BUY"
    else:
        raise ValueError("Cannot build legs for Side.FLAT signal")

    if signal.asset_class == AssetClass.ETF:
        notional = cfg.ibkr.etf_notional_per_leg_usd
        wti_qty = max(1, int(math.floor(notional / max(signal.wti_entry_price, 0.01))))
        br_qty = max(1, int(math.floor(notional / max(signal.brent_entry_price, 0.01))))
        return (
            LegSpec(signal.wti_symbol, wti_action, float(wti_qty), AssetClass.ETF, "SMART", "USD"),
            LegSpec(signal.brent_symbol, br_action, float(br_qty), AssetClass.ETF, "SMART", "USD"),
        )

    qty = float(cfg.ibkr.futures_contracts)
    return (
        LegSpec(signal.wti_symbol, wti_action, qty, AssetClass.FUTURES, cfg.ibkr.wti_exchange, "USD"),
        LegSpec(signal.brent_symbol, br_action, qty, AssetClass.FUTURES, cfg.ibkr.brent_exchange, "USD"),
    )


@registry.register_executor("paper_sim")
class PaperSimExecutor(ExecutionPlugin):
    meta = PluginMeta(
        name="paper_sim",
        kind="execution",
        description="Local paper execution simulator logging paired orders to outputs/paper_trades.jsonl.",
    )

    def __init__(self, log_path: Path = Path("outputs/paper_trades.jsonl")) -> None:
        self.log_path = log_path
        self.connected = False
        self.open_intents: List[OrderIntent] = []

    def connect(self, cfg: AppConfig) -> None:
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self.connected = True

    def disconnect(self) -> None:
        self.connected = False

    def build_intent(self, signal: Signal, cfg: AppConfig) -> OrderIntent:
        wti_leg, br_leg = build_paired_legs(signal, cfg)
        return OrderIntent(signal=signal, wti_leg=wti_leg, brent_leg=br_leg, dry_run=True)

    def submit(self, intent: OrderIntent, cfg: AppConfig) -> ExecutionReceipt:
        if not self.connected:
            self.connect(cfg)
        self.open_intents.append(intent)
        entry = {
            "timestamp": datetime.utcnow().isoformat(),
            "strategy": intent.signal.strategy,
            "side": intent.signal.side.value,
            "wti_leg": f"{intent.wti_leg.action} {intent.wti_leg.quantity} {intent.wti_leg.symbol} @ {intent.signal.wti_entry_price:.4f}",
            "brent_leg": f"{intent.brent_leg.action} {intent.brent_leg.quantity} {intent.brent_leg.symbol} @ {intent.signal.brent_entry_price:.4f}",
            "reason": intent.signal.reason,
        }
        with self.log_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
        return ExecutionReceipt(
            intent=intent,
            status="DRY_RUN",
            wti_fill_price=intent.signal.wti_entry_price,
            brent_fill_price=intent.signal.brent_entry_price,
            message=f"Paper simulated & logged to {self.log_path}",
        )

    def flatten_all(self, cfg: AppConfig) -> List[ExecutionReceipt]:
        receipts = []
        for intent in self.open_intents:
            receipts.append(
                ExecutionReceipt(intent=intent, status="DRY_RUN", message="Paper position flattened")
            )
        self.open_intents.clear()
        return receipts
