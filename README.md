# wb-arb: WTI vs Brent Opening Arbitrage Framework

Plugin-driven research, backtesting, and execution framework for WTI (CL) vs Brent (BZ)
opening-arbitrage strategies, implemented as ETF proxies (USO/BNO) or futures.

Standalone extraction of the desk's internal arb research stack, kept
dependency-light so the backtests reproduce on public data feeds.

## Architecture

```
src/wb_arb/
  cli.py               # `wb-arb` typer CLI
  config.py            # pydantic AppConfig (JSON-loadable)
  models.py            # Signal, OrderIntent, TradeRecord, metrics dataclasses
  engine/
    backtester.py      # run_backtest(): data -> filters -> strategy -> metrics
    runner.py          # evaluate_latest_signal() / evaluate_and_execute()
    metrics.py         # Sharpe/Sortino/PF/drawdown/yearly attribution
    sweep.py           # run_sweep(): param grid search ranked by PF/Sharpe
  plugins/
    base.py            # DataProvider / Strategy / RiskFilter / Execution ABCs
    data/              # csv (offline cache), yfinance, ibkr providers
    strategies/        # etf_open_fade, etf_daily_open_fade, etf_spread_revert,
                       # london_open_fade, london_ny_drift, london_ny_follow
    filters/           # roll_guard, glitch_guard, vol_regime, holiday_guard
    execution/         # paper_sim (JSONL ledger), ibkr (dry-run + live skeleton)
configs/               # JSON run configs (default, paper_etf, live_futures)
tests/                 # pytest suite
docs/
  data_audit.md        # feed inventory + roll/glitch/session artifacts
  backtest_results.md  # clean strategy results, controls, verdict
.github/workflows/     # CI: pytest matrix on every push/PR
```

Everything is registered through `wb_arb.plugins.registry`. Built-ins self-register on
import; users can add plugins via `extra_plugins` file paths or the `wb_arb.plugins`
entry-point group.

## Install

```bash
pip install -e .            # core
pip install -e '.[ibkr]'    # + ib_async for live IBKR
pip install -e '.[dev]'     # + pytest/ruff
```

## Usage

```bash
wb-arb plugins                              # list registered plugins
wb-arb pull --data-source yfinance          # cache CL=F/BZ=F/USO/BNO CSVs into data_dir
wb-arb backtest -c configs/default.json -o trades.csv
wb-arb backtest -s london_ny_drift --params '{"drift_thresh":0.30}'
wb-arb sweep -s etf_daily_open_fade --grid '{"gap_thresh_bps":[40,60,80]}'
wb-arb doctor -c configs/default.json       # preflight: config, plugins, data files
wb-arb signal                               # latest session signal (JSON)
wb-arb paper -c configs/paper_etf.json      # dispatch signal to paper_sim ledger
wb-arb flatten --executor paper_sim -y      # flatten open paper positions
```

Every command accepts `--config/-c`, `--strategy/-s`, `--data-source`, `--data-dir`,
and `--params '<json>'`. `sweep` takes `--grid '<json>'` where each value may be a
scalar or a list (lists expand as a cartesian product). See `configs/` for examples.

### Built-in strategies

| name | universe | idea |
|------|----------|------|
| `etf_open_fade` | USO/BNO 1h | fade 09:30 ET relative gap, exit 11:30 ET |
| `etf_daily_open_fade` | USO/BNO 1d | fade daily open relative gap, exit at close |
| `etf_spread_revert` | USO/BNO 1d | fade extreme spread moves (60d z-score) |
| `ou_spread_revert` | USO/BNO 1d | OU z-score mean reversion with conservative mean/max-hold exit |
| `futures_daily_spread_revert` | CL/BZ 1d | fade extreme daily dollar-spread z-score, fixed multi-day hold |
| `london_open_fade` | CL/BZ 1h | fade 03:00 ET spread shock, +2h hold |
| `london_ny_drift` | CL/BZ 1h | fade London->NY drift at 09:00, exit 14:00 |
| `london_ny_follow` | CL/BZ 1h | momentum counterpart: trade WITH the drift |

`london_ny_follow` exists mainly as an A/B control: on current data it loses
badly (PF ~0.15), which is itself evidence the fade edge is real rather than a
data artifact. Full numbers and the data-artifact audit are in
[`docs/backtest_results.md`](docs/backtest_results.md) and
[`docs/data_audit.md`](docs/data_audit.md).

## Safety

- `ibkr.dry_run` defaults to `true`: the IBKR executor builds intents and prints exact
  orders without connecting to TWS/Gateway. Live orders require `dry_run: false`,
  TWS/Gateway running, and `ib_async` installed.
- `flatten` requires `--live` or `"dry_run": false` plus a `--yes` confirmation.
- `roll_guard` drops asynchronous CL/BZ roll windows; `glitch_guard` drops feed
  ping-pong days; `holiday_guard` drops NYSE/NYMEX full-holiday sessions. All are
  causal (no lookahead).

## Tests

```bash
pytest
```
