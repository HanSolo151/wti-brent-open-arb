"""Plugin registry supporting built-ins, dynamic file plugins, and entry points.

The registry contract mirrors the internal desk research bus: plugins are
looked up by string name and must expose a `meta` PluginMeta. Keeping the same
shape here means strategy/filter modules port back and forth with minimal edits.
"""

from __future__ import annotations

import importlib
import importlib.metadata
import importlib.util
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Type, TypeVar

from wb_arb.plugins.base import (
    DataProviderPlugin,
    ExecutionPlugin,
    RiskFilterPlugin,
    StrategyPlugin,
)

T = TypeVar("T")


class PluginRegistry:
    """Central registry for data providers, strategies, risk filters, and executors."""

    def __init__(self) -> None:
        self.data_providers: Dict[str, Type[DataProviderPlugin]] = {}
        self.strategies: Dict[str, Type[StrategyPlugin]] = {}
        self.filters: Dict[str, Type[RiskFilterPlugin]] = {}
        self.executors: Dict[str, Type[ExecutionPlugin]] = {}
        self._loaded_external: set[str] = set()

    def register_data(self, name: str) -> Callable[[Type[T]], Type[T]]:
        def _wrap(cls: Type[T]) -> Type[T]:
            self.data_providers[name] = cls  # type: ignore[assignment]
            return cls
        return _wrap

    def register_strategy(self, name: str) -> Callable[[Type[T]], Type[T]]:
        def _wrap(cls: Type[T]) -> Type[T]:
            self.strategies[name] = cls  # type: ignore[assignment]
            return cls
        return _wrap

    def register_filter(self, name: str) -> Callable[[Type[T]], Type[T]]:
        def _wrap(cls: Type[T]) -> Type[T]:
            self.filters[name] = cls  # type: ignore[assignment]
            return cls
        return _wrap

    def register_executor(self, name: str) -> Callable[[Type[T]], Type[T]]:
        def _wrap(cls: Type[T]) -> Type[T]:
            self.executors[name] = cls  # type: ignore[assignment]
            return cls
        return _wrap

    def get_data(self, name: str) -> DataProviderPlugin:
        if name not in self.data_providers:
            raise KeyError(f"Unknown data provider '{name}'. Available: {sorted(self.data_providers)}")
        return self.data_providers[name]()

    def get_strategy(self, name: str) -> StrategyPlugin:
        if name not in self.strategies:
            raise KeyError(f"Unknown strategy '{name}'. Available: {sorted(self.strategies)}")
        return self.strategies[name]()

    def get_filter(self, name: str) -> RiskFilterPlugin:
        if name not in self.filters:
            raise KeyError(f"Unknown filter '{name}'. Available: {sorted(self.filters)}")
        return self.filters[name]()

    def get_executor(self, name: str) -> ExecutionPlugin:
        if name not in self.executors:
            raise KeyError(f"Unknown executor '{name}'. Available: {sorted(self.executors)}")
        return self.executors[name]()

    def load_external_file(self, file_path: str | Path) -> None:
        """Dynamically import a user Python file that registers plugins on `registry`."""
        p = Path(file_path).resolve()
        if not p.exists():
            raise FileNotFoundError(f"External plugin file not found: {p}")
        key = str(p)
        if key in self._loaded_external:
            return
        spec = importlib.util.spec_from_file_location(f"wb_arb_ext_{p.stem}", str(p))
        if spec is None or spec.loader is None:
            raise ImportError(f"Could not load plugin module from {p}")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        if hasattr(mod, "register"):
            mod.register(self)
        self._loaded_external.add(key)

    def load_entry_points(self) -> None:
        """Discover external pip-installed plugins via `wb_arb.plugins` entry points."""
        eps = importlib.metadata.entry_points()
        group = eps.select(group="wb_arb.plugins") if hasattr(eps, "select") else eps.get("wb_arb.plugins", [])
        for ep in group:
            fn = ep.load()
            if callable(fn):
                fn(self)

    def load_builtins(self) -> None:
        """Import built-in plugin packages so decorators self-register."""
        for mod_name in (
            "wb_arb.plugins.data",
            "wb_arb.plugins.filters",
            "wb_arb.plugins.strategies",
            "wb_arb.plugins.execution",
        ):
            importlib.import_module(mod_name)

    def list_all(self) -> List[dict]:
        rows = []
        for bucket in (self.data_providers, self.strategies, self.filters, self.executors):
            for key, cls in sorted(bucket.items()):
                meta = getattr(cls, "meta", None)
                rows.append({
                    "name": key,
                    "kind": meta.kind if meta else "unknown",
                    "version": meta.version if meta else "-",
                    "description": meta.description if meta else "",
                })
        return rows


registry = PluginRegistry()


def bootstrap_plugins(extra_files: Iterable[str | Path] = ()) -> PluginRegistry:
    """Initialize built-in, entry-point, and user-supplied file plugins."""
    registry.load_builtins()
    registry.load_entry_points()
    for path in extra_files:
        registry.load_external_file(path)
    return registry
