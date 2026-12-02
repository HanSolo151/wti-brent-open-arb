# Data audit: WTI vs Brent feeds

Inventory and artifact audit for the `data/crude/` cache. All timestamps are
normalized to UTC-aware indexes; `align_pair()` inner-joins the two legs and
derives ET session columns (`et_date`, `et_day`, `et_hour`) plus spread helpers
(`spread`, `d_spread`, `div_ret`).

## Inventory

| Instrument | Role | 1d | 1h | 5m | 1m |
|------------|------|----|----|----|----|
| `CL=F` (WTI futures) | primary | ~6.6k rows, 2000-2026 | ~13.6k rows, 2024-2026 | ~13.5k rows, 60d | ~7k rows, 7d |
| `BZ=F` (Brent futures) | primary | ~4.8k rows, 2007-2026 | ~13.7k rows, 2024-2026 | ~13.1k rows, 60d | ~5.3k rows, 7d |
| `USO` (WTI ETF) | roll-free proxy | ~5.2k rows, 2006-2026 | ~5.1k rows, 2024-2026 | ~4.6k rows, 60d | - |
| `BNO` (Brent ETF) | roll-free proxy | ~4.2k rows, 2010-2026 | ~5.1k rows, 2024-2026 | ~4.6k rows, 60d | - |

Refresh with `wb-arb pull --data-source yfinance`.

## Three artifacts found before trusting any backtest

### 1. Asynchronous contract rolls (futures)

`CL=F` rolls around days 18-24 of the month while `BZ=F` rolls around days
28-3, so the continuous-contract spread jumps $3-14/bbl on roll days
(e.g. 2026-04-01, 2026-10-01, 2026-12-01). These are index stitches, not
tradable prices. `roll_guard` excludes both windows; WTI roll days and Brent
roll days are configured separately in `RiskConfig`.

### 2. Yahoo `BZ=F` half-hour feed glitches

On 5m and 1h bars, `BZ=F` periodically ping-pongs $2.6-7.0/bbl across contract
months at 03:30, 05:30, 08:30 and 11:30 ET (e.g. 2026-09-24 printed +5.21,
-5.33, +5.67 within the session). `glitch_guard` drops any session where
`|d_spread| > 0.45` or `|div_ret| > 0.008`.

### 3. Illiquid 18:00 ET Globex open on 1D bars

On daily bars, `Open` is stamped at the 18:00 ET Globex reopen where `BZ=F`
volume is near zero and bid-ask bounce dominates. Fading the apparent daily
opening gap looked huge (t = +8.66, +$0.31/bbl) until the 1D open was matched
against 5m bars: entering at liquid evening hours (19:00-20:00 ET) flips the
edge negative (-$0.16 to -$0.20/bbl). Lesson encoded in the strategy set:
entries happen at liquid session opens (09:30 ET ETF auction, 09:00 ET NYMEX
RTH), never at the daily bar open.

## Session liquidity (1h bars, 2024-2026)

Peak RTH liquidity is around the 09:00-10:00 ET NYMEX open (~28-31k WTI and
~3.6-4.4k Brent contracts per hourly bar in the feed). The 03:00 ET London
fix window is thinner but still tradable; the 18:00 ET Globex reopen is not.
