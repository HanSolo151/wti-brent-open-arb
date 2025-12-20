"""Built-in opening arbitrage strategy plugins."""

from wb_arb.plugins.strategies.etf_open_fade import ETFDailyOpenFadeStrategy, ETFOpenFadeStrategy
from wb_arb.plugins.strategies.etf_spread_revert import ETFSpreadRevertStrategy
from wb_arb.plugins.strategies.futures_daily_spread_revert import FuturesDailySpreadRevertStrategy
from wb_arb.plugins.strategies.london_ny_drift import LondonNYDriftStrategy
from wb_arb.plugins.strategies.london_ny_follow import LondonNYFollowStrategy
from wb_arb.plugins.strategies.london_open_fade import LondonOpenFadeStrategy
from wb_arb.plugins.strategies.ou_spread_revert import OUSPreadRevertStrategy

__all__ = [
    "ETFOpenFadeStrategy",
    "ETFDailyOpenFadeStrategy",
    "ETFSpreadRevertStrategy",
    "FuturesDailySpreadRevertStrategy",
    "LondonNYDriftStrategy",
    "LondonNYFollowStrategy",
    "LondonOpenFadeStrategy",
    "OUSPreadRevertStrategy",
]
