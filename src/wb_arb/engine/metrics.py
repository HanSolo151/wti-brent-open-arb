"""Performance metrics & yearly attribution calculator."""

from __future__ import annotations

from typing import Dict, List

import numpy as np
import pandas as pd

from wb_arb.models import BacktestSummary, TradeRecord


def compute_summary(
    strategy_name: str,
    trades: List[TradeRecord],
    filtered_counts: Dict[str, int] | None = None,
) -> BacktestSummary:
    if not trades:
        return BacktestSummary(
            strategy=strategy_name,
            unit="$",
            trades=0,
            win_rate=0.0,
            avg_net=0.0,
            total_net=0.0,
            profit_factor=0.0,
            sharpe=0.0,
            sortino=0.0,
            t_stat=0.0,
            max_drawdown=0.0,
            yearly_breakdown=[],
            filtered_counts=filtered_counts or {},
        )

    unit = trades[0].unit
    df = pd.DataFrame(
        [
            {
                "entry_time": pd.Timestamp(t.entry_time),
                "year": pd.Timestamp(t.entry_time).year,
                "net_pnl": t.net_pnl,
                "gross_pnl": t.gross_pnl,
            }
            for t in trades
        ]
    ).sort_values("entry_time")

    net = df["net_pnl"]
    span_days = max((df["entry_time"].max() - df["entry_time"].min()).days, 30)
    years = max(span_days / 365.25, 0.25)
    trades_per_year = len(net) / years

    win_rate = float((net > 0).mean() * 100.0)
    avg_net = float(net.mean())
    total_net = float(net.sum())
    gains = float(net[net > 0].sum())
    losses = float(abs(net[net <= 0].sum()))
    pf = gains / losses if losses > 1e-12 else (99.0 if gains > 0 else 0.0)

    std = float(net.std(ddof=1)) if len(net) > 1 else 0.0
    downside = net[net < 0]
    down_std = float(np.sqrt((downside ** 2).mean())) if len(downside) > 0 else 0.0

    sharpe = (avg_net / std) * np.sqrt(trades_per_year) if std > 1e-12 else 0.0
    sortino = (avg_net / down_std) * np.sqrt(trades_per_year) if down_std > 1e-12 else 0.0
    t_stat = avg_net / (std / np.sqrt(len(net))) if std > 1e-12 else 0.0

    cum = net.cumsum()
    max_dd = float((cum - cum.cummax()).min())

    yearly_rows = []
    for yr, grp in df.groupby("year"):
        yn = grp["net_pnl"]
        yearly_rows.append({
            "year": int(yr),
            "trades": int(len(yn)),
            "win_rate": round(float((yn > 0).mean() * 100.0), 1),
            "avg_net": float(yn.mean()),
            "total_net": float(yn.sum()),
        })

    return BacktestSummary(
        strategy=strategy_name,
        unit=unit,
        trades=len(net),
        win_rate=round(win_rate, 1),
        avg_net=avg_net,
        total_net=total_net,
        profit_factor=round(pf, 2),
        sharpe=round(sharpe, 2),
        sortino=round(sortino, 2),
        t_stat=round(t_stat, 2),
        max_drawdown=max_dd,
        yearly_breakdown=yearly_rows,
        filtered_counts=filtered_counts or {},
    )
