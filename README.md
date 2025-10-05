# wb-arb: WTI vs Brent Opening Arbitrage Framework

Plugin-driven research, backtesting, and execution framework for WTI (CL) vs Brent (BZ)
opening-arbitrage strategies, implemented as ETF proxies (USO/BNO) or futures.

## Install

```bash
pip install -e .            # core
pip install -e '.[ibkr]'    # + ib_async for live IBKR
pip install -e '.[dev]'     # + pytest/ruff
```

## Usage

```bash
wb-arb plugins
wb-arb pull --data-source yfinance
wb-arb backtest -c configs/default.json -o trades.csv
wb-arb signal
wb-arb paper -c configs/paper_etf.json
```

See `configs/` for run configs and `tests/` for the pytest suite.
