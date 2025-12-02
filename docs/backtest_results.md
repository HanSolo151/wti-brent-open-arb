# Backtest results: opening arbitrage on WTI/Brent

Clean results after roll-window exclusion, glitch-day removal, and round-trip
costs ($0.04/bbl across both futures legs; 6 bps across the ETF pair).
Reproduce with `wb-arb backtest -s <strategy>` or `wb-arb sweep`.

## Tradable strategies

| Strategy | Trades | Win rate | Avg net | Total net | PF | Sharpe | t-stat | Max DD |
|----------|-------:|---------:|--------:|----------:|---:|-------:|-------:|-------:|
| `etf_open_fade` 1h, gap>60bps -> 11:30 ET | 47 | 63.8% | +11.2 bps | +5.3% | 1.90 | 0.99 | 1.69 | -1.6% |
| `etf_open_fade` 1h, gap>50bps -> 11:30 ET | 62 | 59.7% | +8.8 bps | +5.5% | 1.70 | 0.94 | 1.60 | -1.5% |
| `london_ny_drift` fade 03->09 ET drift @ 09->14 ET | 44 | 59.1% | +$0.102/bbl | +$4.47 | 1.81 | 0.91 | 1.41 | -$1.71 |
| `london_open_fade` 03:00 ET shock -> +2h | 17 | 64.7% | +$0.069/bbl | +$1.18 | 2.74 | 0.97 | 1.51 | -$0.27 |
| `etf_daily_open_fade` 1d, gap>60bps -> close | 601 | 51.6% | +6.8 bps | +41.1% | 1.21 | 0.33 | 1.34 | -38.2% |

Most `etf_open_fade` 1h triggers (53 of 62 at the 50bps threshold) cluster in
2026 during elevated crude volatility - size accordingly and track regime
dependence via `wb-arb sweep`.

## What did not work

- **24h rolling spread z-score at session opens (03:00 / 08:00 / 09:00 ET)**:
  consistently negative (PF 0.22-0.91). The BZ-CL spread trends on structural
  supply and freight shifts, so fading the *level* loses money.
- **First 5m / 15m shock fades**: too noisy after costs (PF 0.93-1.00).
- **Holding USO/BNO to 16:00 ET**: essentially all of the 09:30 gap reversion
  completes in the first two hours (+14.8 bps gross at gap>50bps by 11:30 ET,
  decaying to +8.0 bps by the close).

## Controls

`london_ny_follow` is the momentum mirror of `london_ny_drift`. On the same
clean sample it returns PF ~0.15 (t = -3.4), i.e. the drift fade's edge is not
a sign artifact - the negative correlation (-0.19 across 339 clean days)
between European-hours spread drift and US RTH hours is the actual effect.

## Verdict

Opening arbitrage here is a modest-Sharpe (~0.9-1.0) cross-session
mean-reversion trade, not a high-frequency free lunch. The cleanest play is
USO/BNO at the 09:30 ET auction (roll-free, deep opening liquidity); the best
futures play is the London->NY drift fade at peak RTH liquidity. Live futures
execution should use explicit front-month symbols (e.g. CLZ6 vs BZZ6), not
continuous Yahoo tickers.

Note: figures above are reproduced on the public Yahoo cache in this repo.
Internal desk runs use licensed tick data and explicit contract months, so
expect small level differences - the sign and significance of every effect
here held on both feeds.
