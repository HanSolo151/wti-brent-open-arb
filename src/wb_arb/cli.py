"""`wb-arb` command line interface (typer)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from wb_arb.config import AppConfig
from wb_arb.engine import (
    evaluate_and_execute,
    evaluate_latest_signal,
    run_backtest,
    run_sweep,
    trades_to_dataframe,
)
from wb_arb.models import AssetClass
from wb_arb.plugins import bootstrap_plugins, registry

app = typer.Typer(
    name="wb-arb",
    help="WTI vs Brent opening arbitrage research, backtesting, and execution framework.",
    no_args_is_help=True,
)
console = Console()
err_console = Console(stderr=True)

DEFAULT_CONFIG = Path("configs/default.json")


def _load_config(
    config: Optional[Path],
    strategy: Optional[str] = None,
    data_source: Optional[str] = None,
    data_dir: Optional[Path] = None,
    params_json: Optional[str] = None,
    dry_run: Optional[bool] = None,
) -> AppConfig:
    if config and config.exists():
        cfg = AppConfig.from_json(config)
    else:
        cfg = AppConfig()
    if strategy:
        cfg.run.strategy = strategy
    if data_source:
        cfg.data.provider = data_source
    if data_dir:
        cfg.data.data_dir = data_dir
    if params_json:
        cfg.run.params = {**cfg.run.params, **json.loads(params_json)}
    if dry_run is not None:
        cfg.ibkr.dry_run = dry_run
    return cfg


def _bootstrap(extra_plugins: list[str]) -> None:
    bootstrap_plugins(extra_files=extra_plugins)


@app.command()
def plugins(
    config: Optional[Path] = typer.Option(None, "--config", "-c", help="JSON config file"),
) -> None:
    """List all registered plugins."""
    cfg = AppConfig.from_json(config) if config and config.exists() else AppConfig()
    _bootstrap(cfg.extra_plugins)
    table = Table(title="wb-arb plugins")
    table.add_column("name")
    table.add_column("kind")
    table.add_column("version")
    table.add_column("description")
    for row in registry.list_all():
        table.add_row(row["name"], row["kind"], row["version"], row["description"])
    console.print(table)


@app.command()
def pull(
    config: Optional[Path] = typer.Option(None, "--config", "-c", help="JSON config file"),
    data_source: str = typer.Option("yfinance", "--data-source", "-s", help="Data provider plugin to pull with"),
    intervals: str = typer.Option("1d,1h,5m", "--intervals", help="Comma-separated intervals to download"),
    universe: str = typer.Option("all", "--universe", help="'all', 'futures', or 'etfs'"),
) -> None:
    """Download market data via a data provider and cache CSVs into data_dir."""
    cfg = _load_config(config, data_source=data_source)
    _bootstrap(cfg.extra_plugins)
    provider = registry.get_data(data_source)
    try:
        counts = provider.pull_and_cache(
            cfg,
            intervals=tuple(i.strip() for i in intervals.split(",") if i.strip()),
            universe=universe,
        )
    except NotImplementedError as exc:
        err_console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=2)
    for k, v in sorted(counts.items()):
        console.print(f"{k}: {v} bars")


@app.command()
def backtest(
    config: Optional[Path] = typer.Option(None, "--config", "-c", help="JSON config file"),
    strategy: Optional[str] = typer.Option(None, "--strategy", "-s", help="Strategy plugin name"),
    data_source: Optional[str] = typer.Option(None, "--data-source", help="Data provider plugin name"),
    data_dir: Optional[Path] = typer.Option(None, "--data-dir", help="Override data directory"),
    params_json: Optional[str] = typer.Option(None, "--params", help='JSON dict of strategy params, e.g. \'{"gap_thresh_bps":80}\''),
    out: Optional[Path] = typer.Option(None, "--out", "-o", help="Write trades CSV to this path"),
) -> None:
    """Run a causal backtest and print the performance summary."""
    cfg = _load_config(config, strategy=strategy, data_source=data_source, data_dir=data_dir, params_json=params_json)
    _bootstrap(cfg.extra_plugins)
    try:
        summary, trades = run_backtest(cfg)
    except (KeyError, FileNotFoundError) as exc:
        err_console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=2)

    table = Table(title=f"Backtest: {summary.strategy} ({summary.unit})")
    table.add_column("metric")
    table.add_column("value", justify="right")
    for k, v in (
        ("trades", summary.trades),
        ("win_rate %", summary.win_rate),
        ("avg_net", f"{summary.avg_net:.6f}"),
        ("total_net", f"{summary.total_net:.6f}"),
        ("profit_factor", summary.profit_factor),
        ("sharpe", summary.sharpe),
        ("sortino", summary.sortino),
        ("t_stat", summary.t_stat),
        ("max_drawdown", f"{summary.max_drawdown:.6f}"),
    ):
        table.add_row(k, str(v))
    console.print(table)

    if summary.yearly_breakdown:
        yt = Table(title="Yearly breakdown")
        for col in ("year", "trades", "win_rate", "avg_net", "total_net"):
            yt.add_column(col)
        for r in summary.yearly_breakdown:
            yt.add_row(str(r["year"]), str(r["trades"]), str(r["win_rate"]), f"{r['avg_net']:.6f}", f"{r['total_net']:.6f}")
        console.print(yt)

    if summary.filtered_counts:
        console.print("Filtered:", summary.filtered_counts)

    if out:
        df = trades_to_dataframe(trades)
        out.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(out, index=False)
        console.print(f"Wrote {len(trades)} trades -> {out}")


@app.command()
def sweep(
    config: Optional[Path] = typer.Option(None, "--config", "-c", help="JSON config file"),
    strategy: Optional[str] = typer.Option(None, "--strategy", "-s", help="Strategy plugin name"),
    grid_json: str = typer.Option(..., "--grid", "-g", help='JSON param grid, e.g. \'{"gap_thresh_bps":[40,60,80]}\''),
    data_source: Optional[str] = typer.Option(None, "--data-source", help="Data provider plugin name"),
    data_dir: Optional[Path] = typer.Option(None, "--data-dir", help="Override data directory"),
) -> None:
    """Grid-search strategy params and rank combos by profit factor / Sharpe."""
    cfg = _load_config(config, strategy=strategy, data_source=data_source, data_dir=data_dir)
    _bootstrap(cfg.extra_plugins)
    try:
        grid = json.loads(grid_json)
    except json.JSONDecodeError as exc:
        err_console.print(f"[red]Invalid --grid JSON: {exc}[/red]")
        raise typer.Exit(code=2)
    if not isinstance(grid, dict):
        err_console.print("[red]--grid must be a JSON object of param -> value|list[/red]")
        raise typer.Exit(code=2)
    results = run_sweep(cfg, grid)
    if not results:
        console.print("[yellow]Empty grid - nothing to sweep.[/yellow]")
        raise typer.Exit(code=1)

    def _fmt_params(p: dict) -> str:
        return ",".join(f"{k}={v}" for k, v in p.items())

    table = Table(title=f"Sweep: {cfg.run.strategy}")
    for col in ("rank", "params", "trades", "win_rate", "avg_net", "total_net",
                "pf", "sharpe", "sortino", "t_stat", "max_dd"):
        table.add_column(col)
    for i, r in enumerate(results, 1):
        if "error" in r:
            table.add_row(str(i), _fmt_params(r["params"]), "-", "-", "-", "-", "-", "-", "-", "-", r["error"][:40])
            continue
        table.add_row(
            str(i), _fmt_params(r["params"]), str(r["trades"]), str(r["win_rate"]),
            f"{r['avg_net']:.6f}", f"{r['total_net']:.6f}", str(r["profit_factor"]),
            str(r["sharpe"]), str(r["sortino"]), str(r["t_stat"]), f"{r['max_drawdown']:.6f}",
        )
    console.print(table)


@app.command()
def doctor(
    config: Optional[Path] = typer.Option(None, "--config", "-c", help="JSON config file"),
    strategy: Optional[str] = typer.Option(None, "--strategy", "-s", help="Strategy plugin name"),
    data_source: Optional[str] = typer.Option(None, "--data-source", help="Data provider plugin name"),
    data_dir: Optional[Path] = typer.Option(None, "--data-dir", help="Override data directory"),
) -> None:
    """Preflight check: config validity, plugin resolution, and data file presence."""
    problems = 0
    try:
        cfg = _load_config(config, strategy=strategy, data_source=data_source, data_dir=data_dir)
    except Exception as exc:
        err_console.print(f"[red]Config failed to load: {exc}[/red]")
        raise typer.Exit(code=2)

    _bootstrap(cfg.extra_plugins)
    console.print(f"[green]Config OK[/green] (strategy={cfg.run.strategy}, provider={cfg.data.provider})")

    try:
        strat = registry.get_strategy(cfg.run.strategy)
        console.print(f"[green]Strategy OK[/green]: {strat.meta.description}")
    except KeyError as exc:
        err_console.print(f"[red]{exc}[/red]")
        problems += 1
        raise typer.Exit(code=2)

    for f_name in cfg.run.filters:
        try:
            registry.get_filter(f_name)
            console.print(f"[green]Filter OK[/green]: {f_name}")
        except KeyError as exc:
            err_console.print(f"[red]{exc}[/red]")
            problems += 1

    try:
        registry.get_data(cfg.data.provider)
        console.print(f"[green]Data provider OK[/green]: {cfg.data.provider}")
    except KeyError as exc:
        err_console.print(f"[red]{exc}[/red]")
        problems += 1

    # data presence check for csv provider
    if cfg.data.provider == "csv":
        base = Path(cfg.data.data_dir)
        prefix = {AssetClass.ETF: ("USO", "BNO"), AssetClass.FUTURES: ("WTI", "BRENT")}[strat.asset_class]
        for label in prefix:
            f = base / f"{label}_{strat.required_interval}.csv"
            if f.exists():
                console.print(f"[green]Data OK[/green]: {f}")
            else:
                err_console.print(f"[red]Missing data file: {f}[/red]")
                problems += 1

    if problems:
        err_console.print(f"[red]{problems} problem(s) found.[/red]")
        raise typer.Exit(code=1)
    console.print("[green]All checks passed.[/green]")


@app.command()
def signal(
    config: Optional[Path] = typer.Option(None, "--config", "-c", help="JSON config file"),
    strategy: Optional[str] = typer.Option(None, "--strategy", "-s", help="Strategy plugin name"),
    data_source: Optional[str] = typer.Option(None, "--data-source", help="Data provider plugin name"),
    data_dir: Optional[Path] = typer.Option(None, "--data-dir", help="Override data directory"),
    params_json: Optional[str] = typer.Option(None, "--params", help="JSON dict of strategy params"),
) -> None:
    """Evaluate the most recent session open and print the live signal (if any)."""
    cfg = _load_config(config, strategy=strategy, data_source=data_source, data_dir=data_dir, params_json=params_json)
    _bootstrap(cfg.extra_plugins)
    try:
        sig = evaluate_latest_signal(cfg)
    except (KeyError, FileNotFoundError) as exc:
        err_console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=2)
    if sig is None:
        console.print("[yellow]No signal on the latest completed session open.[/yellow]")
        raise typer.Exit(code=1)
    console.print_json(data={
        "strategy": sig.strategy,
        "timestamp": sig.timestamp.isoformat(),
        "side": sig.side.value,
        "signal_value": sig.signal_value,
        "threshold": sig.threshold,
        "wti_symbol": sig.wti_symbol,
        "brent_symbol": sig.brent_symbol,
        "wti_entry_price": sig.wti_entry_price,
        "brent_entry_price": sig.brent_entry_price,
        "reason": sig.reason,
    })


@app.command()
def paper(
    config: Optional[Path] = typer.Option(None, "--config", "-c", help="JSON config file"),
    strategy: Optional[str] = typer.Option(None, "--strategy", "-s", help="Strategy plugin name"),
    executor: str = typer.Option("paper_sim", "--executor", "-e", help="Executor plugin name"),
    data_source: Optional[str] = typer.Option(None, "--data-source", help="Data provider plugin name"),
    data_dir: Optional[Path] = typer.Option(None, "--data-dir", help="Override data directory"),
    params_json: Optional[str] = typer.Option(None, "--params", help="JSON dict of strategy params"),
) -> None:
    """Evaluate latest signal and dispatch it to an executor (default: paper_sim ledger)."""
    cfg = _load_config(config, strategy=strategy, data_source=data_source, data_dir=data_dir, params_json=params_json)
    _bootstrap(cfg.extra_plugins)
    try:
        sig, receipt = evaluate_and_execute(cfg, executor_name=executor)
    except (KeyError, FileNotFoundError, ImportError) as exc:
        err_console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=2)
    if sig is None or receipt is None:
        console.print("[yellow]No signal - nothing dispatched.[/yellow]")
        raise typer.Exit(code=1)
    console.print_json(data={
        "signal": sig.side.value,
        "signal_value": sig.signal_value,
        "receipt_status": receipt.status,
        "message": receipt.message,
    })


@app.command()
def flatten(
    config: Optional[Path] = typer.Option(None, "--config", "-c", help="JSON config file"),
    executor: str = typer.Option("ibkr", "--executor", "-e", help="Executor plugin name"),
    live: bool = typer.Option(False, "--live", help="Override ibkr.dry_run and actually send orders"),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip confirmation prompt"),
) -> None:
    """Flatten all open strategy positions via the chosen executor."""
    cfg = _load_config(config, dry_run=False if live else None)
    _bootstrap(cfg.extra_plugins)
    if cfg.ibkr.dry_run and executor == "ibkr":
        err_console.print("[yellow]ibkr.dry_run is true - pass --live or set \"dry_run\": false in config to actually flatten.[/yellow]")
        raise typer.Exit(code=2)
    if not yes:
        typer.confirm(f"Flatten ALL {executor} positions in USO/BNO/CL/BZ?", abort=True)
    ex = registry.get_executor(executor)
    ex.connect(cfg)
    try:
        receipts = ex.flatten_all(cfg)
    finally:
        ex.disconnect()
    for r in receipts:
        console.print(f"{r.status}: {r.message}")
    if not receipts:
        console.print("No open positions found.")


@app.command("config-init")
def config_init(
    path: Path = typer.Option(DEFAULT_CONFIG, "--out", "-o", help="Where to write the default config"),
) -> None:
    """Write a default configs/default.json you can edit."""
    cfg = AppConfig()
    path.parent.mkdir(parents=True, exist_ok=True)
    cfg.to_json(path)
    console.print(f"Wrote default config -> {path}")


@app.command("list-strategies")
def list_strategies() -> None:
    """List registered strategy plugins."""
    _bootstrap([])
    for name in sorted(registry.strategies):
        cls = registry.strategies[name]
        console.print(f"{name:24s} {cls.meta.description}")


def main() -> None:
    app()


if __name__ == "__main__":
    main()
