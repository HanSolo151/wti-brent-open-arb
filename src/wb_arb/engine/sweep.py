"""Parameter sweep engine: grid-search strategy params and rank results."""

from __future__ import annotations

import itertools
from copy import deepcopy
from typing import Any, Dict, List, Optional

from wb_arb.config import AppConfig
from wb_arb.engine.backtester import run_backtest
from wb_arb.plugins import PluginRegistry, registry


def _param_grid(params: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Expand {'k': [v1, v2]} into a list of param dicts (cartesian product)."""
    keys = list(params.keys())
    values = [params[k] if isinstance(params[k], list) else [params[k]] for k in keys]
    return [dict(zip(keys, combo)) for combo in itertools.product(*values)]


def run_sweep(
    cfg: AppConfig,
    param_grid: Dict[str, Any],
    strategy_name: Optional[str] = None,
    reg: PluginRegistry = registry,
) -> List[Dict[str, Any]]:
    """Run the configured strategy across every combination in param_grid.

    Each value in param_grid may be a scalar or a list; lists are expanded as a
    cartesian product. Returns one summary dict per combination, sorted by
    profit factor descending.
    """
    combos = _param_grid(param_grid)
    results: List[Dict[str, Any]] = []
    for combo in combos:
        run_cfg = deepcopy(cfg)
        run_cfg.run.params = {**cfg.run.params, **combo}
        try:
            summary, _ = run_backtest(run_cfg, strategy_name=strategy_name, reg=reg)
        except Exception as exc:  # keep sweeping past a bad combo
            results.append({"params": combo, "error": str(exc)})
            continue
        results.append(
            {
                "params": combo,
                "trades": summary.trades,
                "win_rate": summary.win_rate,
                "avg_net": summary.avg_net,
                "total_net": summary.total_net,
                "profit_factor": summary.profit_factor,
                "sharpe": summary.sharpe,
                "sortino": summary.sortino,
                "t_stat": summary.t_stat,
                "max_drawdown": summary.max_drawdown,
            }
        )

    ok = [r for r in results if "error" not in r]
    ok.sort(key=lambda r: (r["profit_factor"], r["sharpe"]), reverse=True)
    errs = [r for r in results if "error" in r]
    return ok + errs
