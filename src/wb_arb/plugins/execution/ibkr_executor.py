"""
Interactive Brokers (IBKR) Execution Skeleton (`ib_async` / `ib_insync`).
=========================================================================
Supports:
  - `dry_run=True` (default): constructs exact IBKR Contracts & Orders without connecting
    to TWS/Gateway or requiring `ib_async` installed.
  - `dry_run=False`: connects to TWS (7497 paper / 7496 live) or IB Gateway (4002/4001),
    resolves active front-month CL & BZ futures (>= min_dte_days) or USO/BNO equities,
    enforces notional caps & paired-leg fill synchronization, and provides `flatten_all()`.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, List, Optional

import pandas as pd

from wb_arb.config import AppConfig
from wb_arb.models import AssetClass, ExecutionReceipt, LegSpec, OrderIntent, Signal
from wb_arb.plugins import registry
from wb_arb.plugins.base import ExecutionPlugin, PluginMeta
from wb_arb.plugins.execution.paper_sim import build_paired_legs


def _import_ib_classes():
    try:
        from ib_async import IB, Future, MarketOrder, Stock  # type: ignore
        return IB, Future, MarketOrder, Stock
    except ImportError:
        try:
            from ib_insync import IB, Future, MarketOrder, Stock  # type: ignore
            return IB, Future, MarketOrder, Stock
        except ImportError as exc:
            raise ImportError(
                "Live IBKR execution requires `ib_async` (or `ib_insync`). "
                "Install with: pip install -e '.[ibkr]'"
            ) from exc


@registry.register_executor("ibkr")
class IBKRExecutor(ExecutionPlugin):
    meta = PluginMeta(
        name="ibkr",
        kind="execution",
        description="IBKR TWS/Gateway paired-leg execution skeleton with front-month resolver & dry-run mode.",
    )

    def __init__(self) -> None:
        self.ib: Any = None
        self._dry_run: bool = True

    def connect(self, cfg: AppConfig) -> None:
        self._dry_run = cfg.ibkr.dry_run
        if self._dry_run:
            return
        IB, _, _, _ = _import_ib_classes()
        self.ib = IB()
        self.ib.connect(cfg.ibkr.host, cfg.ibkr.port, clientId=cfg.ibkr.client_id)

    def disconnect(self) -> None:
        if self.ib is not None:
            try:
                self.ib.disconnect()
            finally:
                self.ib = None

    def build_intent(self, signal: Signal, cfg: AppConfig) -> OrderIntent:
        wti_leg, br_leg = build_paired_legs(signal, cfg)
        return OrderIntent(
            signal=signal,
            wti_leg=wti_leg,
            brent_leg=br_leg,
            dry_run=cfg.ibkr.dry_run,
            order_type="MKT",
        )

    def _check_notional_guard(self, intent: OrderIntent, cfg: AppConfig) -> Optional[str]:
        if intent.signal.asset_class == AssetClass.ETF:
            gross_usd = (
                intent.wti_leg.quantity * intent.signal.wti_entry_price
                + intent.brent_leg.quantity * intent.signal.brent_entry_price
            )
        else:
            # 1 CL/BZ contract = 1,000 barrels notional reference
            gross_usd = (
                intent.wti_leg.quantity * intent.signal.wti_entry_price * 1000.0
                + intent.brent_leg.quantity * intent.signal.brent_entry_price * 1000.0
            )
        # Only enforce ETF notional limit strictly for ETFs; futures users size by contract count
        if intent.signal.asset_class == AssetClass.ETF and gross_usd > cfg.risk.max_notional_usd:
            return f"Gross ETF notional ${gross_usd:,.2f} exceeds max_notional_usd ${cfg.risk.max_notional_usd:,.2f}"
        return None

    def _to_ib_contract(self, leg: LegSpec, cfg: AppConfig, Future, Stock):
        if leg.asset_class == AssetClass.ETF:
            return Stock(leg.symbol, leg.exchange, leg.currency)

        details = self.ib.reqContractDetails(
            Future(symbol=leg.symbol, exchange=leg.exchange, currency=leg.currency)
        )
        if not details:
            raise RuntimeError(f"IBKR returned no contract details for {leg.symbol} ({leg.exchange})")
        today = pd.Timestamp.utcnow().tz_localize(None)
        valid = []
        for d in details:
            exp_str = d.contract.lastTradeDateOrContractMonth[:8]
            exp_dt = pd.to_datetime(exp_str, errors="coerce")
            if pd.notna(exp_dt) and (exp_dt - today).days >= cfg.ibkr.min_dte_days:
                valid.append((exp_dt, d.contract))
        if not valid:
            raise RuntimeError(f"No active {leg.symbol} future with >= {cfg.ibkr.min_dte_days} DTE")
        valid.sort(key=lambda x: x[0])
        return valid[0][1]

    def submit(self, intent: OrderIntent, cfg: AppConfig) -> ExecutionReceipt:
        guard_err = self._check_notional_guard(intent, cfg)
        if guard_err:
            return ExecutionReceipt(intent=intent, status="REJECTED", message=guard_err)

        if intent.dry_run or cfg.ibkr.dry_run:
            msg = (
                f"[IBKR DRY-RUN @ {cfg.ibkr.host}:{cfg.ibkr.port}] "
                f"WTI={intent.wti_leg.action} {intent.wti_leg.quantity} {intent.wti_leg.symbol} | "
                f"BRENT={intent.brent_leg.action} {intent.brent_leg.quantity} {intent.brent_leg.symbol}"
            )
            return ExecutionReceipt(
                intent=intent,
                status="DRY_RUN",
                wti_fill_price=intent.signal.wti_entry_price,
                brent_fill_price=intent.signal.brent_entry_price,
                message=msg,
            )

        if self.ib is None or not self.ib.isConnected():
            self.connect(cfg)

        IB, Future, MarketOrder, Stock = _import_ib_classes()
        wti_contract = self._to_ib_contract(intent.wti_leg, cfg, Future, Stock)
        br_contract = self._to_ib_contract(intent.brent_leg, cfg, Future, Stock)
        self.ib.qualifyContracts(wti_contract, br_contract)

        wti_order = MarketOrder(intent.wti_leg.action, intent.wti_leg.quantity)
        br_order = MarketOrder(intent.brent_leg.action, intent.brent_leg.quantity)
        if cfg.ibkr.account:
            wti_order.account = cfg.ibkr.account
            br_order.account = cfg.ibkr.account

        wti_trade = self.ib.placeOrder(wti_contract, wti_order)
        br_trade = self.ib.placeOrder(br_contract, br_order)
        self.ib.sleep(2.0)

        wti_status = wti_trade.orderStatus.status
        br_status = br_trade.orderStatus.status
        if wti_status == "Filled" and br_status == "Filled":
            return ExecutionReceipt(
                intent=intent,
                status="FILLED",
                wti_order_id=wti_trade.order.orderId,
                brent_order_id=br_trade.order.orderId,
                wti_fill_price=wti_trade.orderStatus.avgFillPrice,
                brent_fill_price=br_trade.orderStatus.avgFillPrice,
                message="Both legs filled via IBKR",
            )

        # Leg-sync safety: cancel unfilled orders to avoid unhedged directional exposure
        for tr in (wti_trade, br_trade):
            if tr.orderStatus.status not in ("Filled", "Cancelled"):
                self.ib.cancelOrder(tr.order)
        return ExecutionReceipt(
            intent=intent,
            status="PARTIAL",
            wti_order_id=wti_trade.order.orderId,
            brent_order_id=br_trade.order.orderId,
            message=f"Leg sync warning: WTI={wti_status}, BRENT={br_status}. Check TWS positions immediately.",
        )

    def flatten_all(self, cfg: AppConfig) -> List[ExecutionReceipt]:
        """Close all open positions in USO, BNO, CL, or BZ."""
        if cfg.ibkr.dry_run:
            return []
        if self.ib is None or not self.ib.isConnected():
            self.connect(cfg)

        _, _, MarketOrder, _ = _import_ib_classes()
        receipts: List[ExecutionReceipt] = []
        target_symbols = {cfg.data.wti_etf_ticker, cfg.data.brent_etf_ticker, "CL", "BZ"}
        for pos in self.ib.positions():
            if pos.contract.symbol not in target_symbols or pos.position == 0:
                continue
            action = "SELL" if pos.position > 0 else "BUY"
            qty = abs(pos.position)
            order = MarketOrder(action, qty)
            if cfg.ibkr.account:
                order.account = cfg.ibkr.account
            pos.contract.exchange = pos.contract.exchange or "SMART"
            trade = self.ib.placeOrder(pos.contract, order)
            receipts.append(
                ExecutionReceipt(
                    intent=OrderIntent(
                        signal=Signal(
                            strategy="flatten_all",
                            timestamp=datetime.utcnow(),
                            side=intent_side_placeholder(pos.position),
                            entry_label="flatten",
                            exit_label="now",
                            signal_value=0.0,
                            threshold=0.0,
                            wti_symbol=pos.contract.symbol,
                            brent_symbol=pos.contract.symbol,
                            asset_class=AssetClass.ETF if pos.contract.secType == "STK" else AssetClass.FUTURES,
                            wti_entry_price=0.0,
                            brent_entry_price=0.0,
                        ),
                        wti_leg=LegSpec(pos.contract.symbol, action, qty, AssetClass.ETF),
                        brent_leg=LegSpec(pos.contract.symbol, action, 0.0, AssetClass.ETF),
                        dry_run=False,
                    ),
                    status=trade.orderStatus.status,
                    wti_order_id=trade.order.orderId,
                    message=f"Flattened {action} {qty} {pos.contract.symbol}",
                )
            )
        return receipts


def intent_side_placeholder(pos: float):
    from wb_arb.models import Side
    return Side.SHORT_SPREAD if pos > 0 else Side.LONG_SPREAD
