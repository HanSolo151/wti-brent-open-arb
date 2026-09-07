"""Core backtesting runner coordinating data, filters, strategies, and metrics."""

from __future__ import annotations

from typing import List, Optional, Tuple

import pandas as pd

from wb_arb.config import AppConfig
from wb_arb.engine.metrics import compute_summary
from wb_arb.models import BacktestSummary, TradeRecord
from wb_arb.plugins import PluginRegistry, registry
from wb_arb.plugins.data.csv_provider import align_pair


def trades_to_dataframe(trades: List[TradeRecord]) -> pd.DataFrame:
    if not trades:
        return pd.DataFrame()
    return pd.DataFrame(
        [
            {
                "strategy": t.strategy,
                "entry_time": t.entry_time,
                "exit_time": t.exit_time,
                "side": t.side.value,
                "asset_class": t.asset_class.value,
                "signal_value": round(t.signal_value, 4),
                "wti_entry": t.wti_entry,
                "wti_exit": t.wti_exit,
                "brent_entry": t.brent_entry,
                "brent_exit": t.brent_exit,
                "gross_pnl": t.gross_pnl,
                "cost": t.cost,
                "net_pnl": t.net_pnl,
                "unit": t.unit,
            }
            for t in trades
        ]
    )


def run_backtest(
    cfg: AppConfig,
    strategy_name: Optional[str] = None,
    reg: PluginRegistry = registry,
) -> Tuple[BacktestSummary, List[TradeRecord]]:
    strat_name = strategy_name or cfg.run.strategy
    strategy = reg.get_strategy(strat_name)
    data_provider = reg.get_data(cfg.data.provider)
    filters = [reg.get_filter(f_name) for f_name in cfg.run.filters]

    wti_df, br_df = data_provider.load_pair(strategy.asset_class, strategy.required_interval, cfg)
    aligned = align_pair(wti_df, br_df)

    trades, rej = strategy.generate_trades(
        aligned_df=aligned,
        filters=filters,
        cfg=cfg,
        params=cfg.run.params,
        cost_override=cfg.run.cost_per_trade,
    )
    summary = compute_summary(strat_name, trades, filtered_counts=rej)
    return summary, trades
