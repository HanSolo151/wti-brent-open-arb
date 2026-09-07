"""Live / paper signal evaluator and execution dispatcher."""

from __future__ import annotations

from typing import Optional, Tuple

from wb_arb.config import AppConfig
from wb_arb.models import ExecutionReceipt, Signal
from wb_arb.plugins import PluginRegistry, registry
from wb_arb.plugins.data.csv_provider import align_pair


def evaluate_latest_signal(
    cfg: AppConfig,
    strategy_name: Optional[str] = None,
    reg: PluginRegistry = registry,
) -> Optional[Signal]:
    strat_name = strategy_name or cfg.run.strategy
    strategy = reg.get_strategy(strat_name)
    data_provider = reg.get_data(cfg.data.provider)
    filters = [reg.get_filter(f_name) for f_name in cfg.run.filters]

    wti_df, br_df = data_provider.load_pair(strategy.asset_class, strategy.required_interval, cfg)
    aligned = align_pair(wti_df, br_df)
    sig = strategy.latest_signal(aligned, filters, cfg, params=cfg.run.params)
    if sig is None:
        return None
    for f in filters:
        ok, reason = f.validate_signal(sig, cfg)
        if not ok:
            return None
    return sig


def evaluate_and_execute(
    cfg: AppConfig,
    executor_name: str = "paper_sim",
    strategy_name: Optional[str] = None,
    reg: PluginRegistry = registry,
) -> Tuple[Optional[Signal], Optional[ExecutionReceipt]]:
    sig = evaluate_latest_signal(cfg, strategy_name=strategy_name, reg=reg)
    if sig is None:
        return None, None

    executor = reg.get_executor(executor_name)
    executor.connect(cfg)
    try:
        intent = executor.build_intent(sig, cfg)
        receipt = executor.submit(intent, cfg)
        return sig, receipt
    finally:
        executor.disconnect()
