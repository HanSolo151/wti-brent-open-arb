"""Built-in execution plugins."""

from wb_arb.plugins.execution.ibkr_executor import IBKRExecutor
from wb_arb.plugins.execution.paper_sim import PaperSimExecutor

__all__ = ["PaperSimExecutor", "IBKRExecutor"]
