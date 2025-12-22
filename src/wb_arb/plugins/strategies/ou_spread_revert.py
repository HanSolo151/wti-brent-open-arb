"""USO/BNO daily Ornstein-Uhlenbeck spread mean-reversion strategy.

The spread is log(BNO / USO). OU parameters are estimated causally on each
completed daily bar by regressing the spread change on the lagged spread.
Entries happen at the next session open after an extreme OU z-score; exits are
conservative: the first next-open after the z-score crosses back through the
mean, or a hard maximum holding period, whichever comes first.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from wb_arb.config import AppConfig
from wb_arb.models import AssetClass, Side, Signal, TradeRecord
from wb_arb.plugins import registry
from wb_arb.plugins.base import PluginMeta, RiskFilterPlugin, StrategyPlugin
from wb_arb.plugins.strategies.etf_open_fade import _apply_filters


@registry.register_strategy("ou_spread_revert")
class OUSPreadRevertStrategy(StrategyPlugin):
    meta = PluginMeta(
        name="ou_spread_revert",
        kind="strategy",
        description="Daily OU mean-reversion on log USO/BNO spread with conservative mean/max-hold exit.",
    )
    asset_class = AssetClass.ETF
    required_interval = "1d"
    default_cost = 0.0006
    unit = "bps"

    def _params(self, params: dict[str, Any] | None) -> dict[str, Any]:
        p = params or {}
        return {
            "ou_window": int(p.get("ou_window", 126)),
            "z_window": int(p.get("z_window", 60)),
            "entry_z": float(p.get("entry_z", 2.0)),
            "exit_z": float(p.get("exit_z", 0.0)),
            "min_theta": float(p.get("min_theta", 0.01)),
            "max_half_life": float(p.get("max_half_life", 60.0)),
            "max_hold_days": int(p.get("max_hold_days", 10)),
            "confirm_reversion": bool(p.get("confirm_reversion", True)),
        }

    def _prepare(self, aligned_df: pd.DataFrame, params: dict[str, Any]) -> pd.DataFrame:
        df = aligned_df.copy()
        df["spr"] = np.log(df["Close_br"]) - np.log(df["Close_wti"])

        ou_window = params["ou_window"]
        z_window = params["z_window"]
        lagged = df["spr"].shift(1)
        delta = df["spr"].diff()

        x_mean = lagged.rolling(ou_window, min_periods=ou_window).mean()
        y_mean = delta.rolling(ou_window, min_periods=ou_window).mean()
        cov = lagged.rolling(ou_window, min_periods=ou_window).cov(delta)
        var = lagged.rolling(ou_window, min_periods=ou_window).var()
        slope = cov / var.replace(0.0, np.nan)

        # OU discretization on daily bars: delta_s = theta * (mu - s_lag) + noise.
        # AR(1) slope b = exp(-theta); regression slope = b - 1, so theta = -ln(1 + slope).
        df["ou_theta"] = -np.log1p(slope)
        df["ou_mu"] = x_mean - y_mean / slope.replace(0.0, np.nan)
        df["ou_half_life"] = np.log(2.0) / df["ou_theta"].where(df["ou_theta"] > 0.0)

        sigma = df["spr"].rolling(z_window, min_periods=max(z_window // 2, 10)).std()
        df["ou_z"] = (df["spr"] - df["ou_mu"]) / sigma.replace(0.0, np.nan)
        df["ou_valid"] = (
            np.isfinite(df["ou_z"])
            & (df["ou_theta"] >= params["min_theta"])
            & (df["ou_half_life"] <= params["max_half_life"])
        )
        return df

    @staticmethod
    def _entry_signal(df: pd.DataFrame, signal_idx: int, params: dict[str, Any]) -> dict[str, Any] | None:
        if signal_idx < 1:
            return None
        row = df.iloc[signal_idx]
        prev = df.iloc[signal_idx - 1]
        z = float(row["ou_z"])
        if not bool(row["ou_valid"]) or not np.isfinite(z) or abs(z) < params["entry_z"]:
            return None

        prev_z = float(prev["ou_z"])
        if params["confirm_reversion"] and np.isfinite(prev_z):
            # Require the extreme to have started moving back toward zero.
            if (z > 0 and z >= prev_z) or (z < 0 and z <= prev_z):
                return None

        direction = -1.0 if z > 0 else 1.0
        return {
            "direction": direction,
            "side": Side.SHORT_SPREAD if direction < 0 else Side.LONG_SPREAD,
            "signal_idx": signal_idx,
            "entry_z": z,
            "theta": float(row["ou_theta"]),
            "half_life": float(row["ou_half_life"]),
            "mu": float(row["ou_mu"]),
        }

    @staticmethod
    def _exit_reason(direction: float, z: float, hold_days: int, params: dict[str, Any]) -> str | None:
        if np.isfinite(z):
            crossed_mean = (direction < 0 and z <= params["exit_z"]) or (
                direction > 0 and z >= params["exit_z"]
            )
            if crossed_mean:
                return "ou_mean_cross"
        if hold_days >= params["max_hold_days"]:
            return "max_hold"
        return None

    @staticmethod
    def _trade_from_prices(
        strategy_name: str,
        entry_idx: int,
        exit_idx: int,
        entry: dict[str, Any],
        df: pd.DataFrame,
        exit_reason: str,
        exit_z: float,
        cost: float,
        entry_price_col: str,
        exit_price_col: str,
    ) -> TradeRecord:
        entry_row = df.iloc[entry_idx]
        exit_row = df.iloc[exit_idx]
        direction = float(entry["direction"])
        entry_spr = float(np.log(entry_row[f"{entry_price_col}_br"] / entry_row[f"{entry_price_col}_wti"]))
        exit_spr = float(np.log(exit_row[f"{exit_price_col}_br"] / exit_row[f"{exit_price_col}_wti"]))
        gross = direction * (exit_spr - entry_spr)
        return TradeRecord(
            strategy=strategy_name,
            entry_time=df.index[entry_idx].to_pydatetime(),
            exit_time=df.index[exit_idx].to_pydatetime(),
            side=entry["side"],
            asset_class=AssetClass.ETF,
            signal_value=float(entry["entry_z"]),
            wti_entry=float(entry_row[f"{entry_price_col}_wti"]),
            wti_exit=float(exit_row[f"{exit_price_col}_wti"]),
            brent_entry=float(entry_row[f"{entry_price_col}_br"]),
            brent_exit=float(exit_row[f"{exit_price_col}_br"]),
            gross_pnl=gross,
            cost=cost,
            net_pnl=gross - cost,
            unit="bps",
            metadata={
                "exit_reason": exit_reason,
                "entry_z": float(entry["entry_z"]),
                "exit_z": float(exit_z),
                "ou_theta": float(entry["theta"]),
                "ou_half_life": float(entry["half_life"]),
                "ou_mu": float(entry["mu"]),
                "hold_days": int(exit_idx - entry_idx),
            },
        )

    def generate_trades(
        self,
        aligned_df: pd.DataFrame,
        filters: list[RiskFilterPlugin],
        cfg: AppConfig,
        params: dict[str, Any] | None = None,
        cost_override: float | None = None,
    ) -> tuple[list[TradeRecord], dict[str, int]]:
        p = self._params(params)
        cost = self.default_cost if cost_override is None else float(cost_override)
        clean, rej = _apply_filters(aligned_df, self.asset_class, filters, cfg)
        df = self._prepare(clean, p)
        if len(df) < max(p["ou_window"] + 2, p["z_window"] + 2):
            return [], rej

        trades: list[TradeRecord] = []
        active: dict[str, Any] | None = None

        for i in range(1, len(df)):
            signal_idx = i - 1
            if active is not None:
                signal_z = float(df.iloc[signal_idx]["ou_z"])
                hold_days = i - int(active["entry_idx"])
                reason = self._exit_reason(float(active["direction"]), signal_z, hold_days, p)
                if reason is not None:
                    trades.append(
                        self._trade_from_prices(
                            self.meta.name,
                            int(active["entry_idx"]),
                            i,
                            active,
                            df,
                            reason,
                            signal_z,
                            cost,
                            "Open",
                            "Open",
                        )
                    )
                    active = None

            if active is None:
                entry = self._entry_signal(df, signal_idx, p)
                if entry is not None:
                    active = {**entry, "entry_idx": i}

        if active is not None:
            last_idx = len(df) - 1
            trades.append(
                self._trade_from_prices(
                    self.meta.name,
                    int(active["entry_idx"]),
                    last_idx,
                    active,
                    df,
                    "end_of_data",
                    float(df.iloc[last_idx]["ou_z"]),
                    cost,
                    "Open",
                    "Close",
                )
            )
        return trades, rej

    def latest_signal(
        self,
        aligned_df: pd.DataFrame,
        filters: list[RiskFilterPlugin],
        cfg: AppConfig,
        params: dict[str, Any] | None = None,
    ) -> Signal | None:
        p = self._params(params)
        clean, _ = _apply_filters(aligned_df, self.asset_class, filters, cfg)
        if len(clean) < max(p["ou_window"] + 2, p["z_window"] + 2):
            return None
        df = self._prepare(clean, p)
        entry = self._entry_signal(df, len(df) - 1, p)
        if entry is None:
            return None
        row = df.iloc[-1]
        return Signal(
            strategy=self.meta.name,
            timestamp=df.index[-1].to_pydatetime(),
            side=entry["side"],
            entry_label="next session Open",
            exit_label="OU mean cross or max hold",
            signal_value=float(entry["entry_z"]),
            threshold=p["entry_z"],
            wti_symbol=cfg.data.wti_etf_ticker,
            brent_symbol=cfg.data.brent_etf_ticker,
            asset_class=self.asset_class,
            wti_entry_price=float(row["Close_wti"]),
            brent_entry_price=float(row["Close_br"]),
            metadata={
                "ou_theta": float(entry["theta"]),
                "ou_half_life": float(entry["half_life"]),
                "ou_mu": float(entry["mu"]),
                "confirm_reversion": p["confirm_reversion"],
            },
            reason=(
                f"OU z {entry['entry_z']:+.2f} beyond +/-{p['entry_z']:.1f}; "
                f"theta={entry['theta']:.4f}, half-life={entry['half_life']:.1f}d"
            ),
        )
