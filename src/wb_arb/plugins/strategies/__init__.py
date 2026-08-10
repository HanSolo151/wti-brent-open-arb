"""Built-in opening arbitrage strategy plugins."""

from wb_arb.plugins.strategies.etf_open_fade import ETFDailyOpenFadeStrategy, ETFOpenFadeStrategy

__all__ = [
    "ETFOpenFadeStrategy",
    "ETFDailyOpenFadeStrategy",
]
