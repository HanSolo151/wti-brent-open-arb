"""Execution plugin tests (paper_sim ledger + ibkr dry-run, no TWS needed)."""

from __future__ import annotations

from datetime import datetime

from wb_arb.models import AssetClass, Side, Signal
from wb_arb.plugins import registry
from wb_arb.plugins.execution.paper_sim import PaperSimExecutor, build_paired_legs


def _signal(asset_class=AssetClass.ETF, side=Side.LONG_SPREAD) -> Signal:
    return Signal(
        strategy="test", timestamp=datetime(2024, 1, 2, 14, 30),
        side=side, entry_label="open", exit_label="close",
        signal_value=100.0, threshold=60.0,
        wti_symbol="USO" if asset_class == AssetClass.ETF else "CL",
        brent_symbol="BNO" if asset_class == AssetClass.ETF else "BZ",
        asset_class=asset_class,
        wti_entry_price=80.0, brent_entry_price=82.0,
    )


def test_build_paired_legs_etf_long_spread(cfg):
    sig = _signal(AssetClass.ETF, Side.LONG_SPREAD)  # long Brent / short WTI
    wti_leg, br_leg = build_paired_legs(sig, cfg)
    assert wti_leg.action == "SELL" and br_leg.action == "BUY"
    assert wti_leg.asset_class == AssetClass.ETF


def test_build_paired_legs_etf_short_spread(cfg):
    sig = _signal(AssetClass.ETF, Side.SHORT_SPREAD)
    wti_leg, br_leg = build_paired_legs(sig, cfg)
    assert wti_leg.action == "BUY" and br_leg.action == "SELL"


def test_build_paired_legs_futures(cfg):
    sig = _signal(AssetClass.FUTURES, Side.LONG_SPREAD)
    wti_leg, br_leg = build_paired_legs(sig, cfg)
    assert wti_leg.asset_class == AssetClass.FUTURES
    assert wti_leg.exchange == cfg.ibkr.wti_exchange
    assert br_leg.exchange == cfg.ibkr.brent_exchange


def test_paper_sim_submit_logs_jsonl(tmp_path, cfg):
    ex = PaperSimExecutor(log_path=tmp_path / "paper.jsonl")
    ex.connect(cfg)
    sig = _signal()
    intent = ex.build_intent(sig, cfg)
    receipt = ex.submit(intent, cfg)
    assert receipt.status == "DRY_RUN"
    assert receipt.wti_fill_price == 80.0
    lines = (tmp_path / "paper.jsonl").read_text().strip().splitlines()
    assert len(lines) == 1
    assert "USO" in lines[0] and "BNO" in lines[0]
    receipts = ex.flatten_all(cfg)
    assert len(receipts) == 1 and ex.open_intents == []


def test_ibkr_executor_dry_run_no_connection(cfg):
    cfg.ibkr.dry_run = True
    ex = registry.get_executor("ibkr")
    ex.connect(cfg)
    assert ex.ib is None  # dry run must not connect
    sig = _signal()
    intent = ex.build_intent(sig, cfg)
    receipt = ex.submit(intent, cfg)
    assert receipt.status == "DRY_RUN"
    assert "DRY-RUN" in receipt.message
    ex.disconnect()


def test_ibkr_notional_guard_rejects_oversize(cfg):
    cfg.ibkr.dry_run = True
    cfg.ibkr.etf_notional_per_leg_usd = 100.0
    cfg.risk.max_notional_usd = 50.0  # absurdly low -> must reject
    ex = registry.get_executor("ibkr")
    ex.connect(cfg)
    sig = _signal()
    sig = Signal(**{**sig.__dict__, "wti_entry_price": 500.0, "brent_entry_price": 500.0})
    intent = ex.build_intent(sig, cfg)
    receipt = ex.submit(intent, cfg)
    assert receipt.status == "REJECTED"
