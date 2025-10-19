"""Plugin registry tests: built-ins, lookups, external file loading."""

from __future__ import annotations

import pytest

from wb_arb.plugins import PluginRegistry, registry


def test_builtins_registered():
    names = {r["name"] for r in registry.list_all()}
    for expected in (
        "csv", "yfinance", "ibkr",
        "etf_open_fade", "etf_daily_open_fade", "london_open_fade", "london_ny_drift",
        "roll_guard", "glitch_guard", "vol_regime",
        "paper_sim",
    ):
        assert expected in names


def test_getters_return_instances():
    assert registry.get_strategy("etf_open_fade").meta.kind == "strategy"
    assert registry.get_data("csv").meta.kind == "data"
    assert registry.get_filter("roll_guard").meta.kind == "filter"
    assert registry.get_executor("paper_sim").meta.kind == "execution"


def test_unknown_plugin_raises():
    with pytest.raises(KeyError):
        registry.get_strategy("does_not_exist")


def test_fresh_registry_isolated(tmp_path):
    """A fresh PluginRegistry does not share state with the global registry.

    Note: built-in decorators bind to the module-level `registry` singleton at
    import time, so `load_builtins()` only populates that singleton.
    """
    reg = PluginRegistry()
    assert reg.data_providers == {}
    reg.load_builtins()
    assert "csv" in registry.data_providers  # global populated
    # registering on the fresh instance does not leak into the global one
    @reg.register_filter("tmp_only")
    class TmpFilter:
        pass

    assert "tmp_only" in reg.filters
    assert "tmp_only" not in registry.filters


def test_external_file_plugin(tmp_path):
    reg = PluginRegistry()
    reg.load_builtins()
    plugin_file = tmp_path / "my_plugin.py"
    plugin_file.write_text(
        "from wb_arb.plugins import registry as _r\n"
        "def register(reg):\n"
        "    @reg.register_filter('my_filter')\n"
        "    class MyFilter:\n"
        "        pass\n",
        encoding="utf-8",
    )
    # External file registers on the passed registry via its own `register` fn.
    # Our loader calls mod.register(self) only if defined - simulate with a file
    # that decorates against the global registry instead:
    plugin_file.write_text(
        "from wb_arb.plugins import registry\n"
        "@registry.register_filter('ext_test_filter')\n"
        "class ExtFilter:\n"
        "    pass\n",
        encoding="utf-8",
    )
    reg.load_external_file(plugin_file)
    assert "ext_test_filter" in registry.filters
