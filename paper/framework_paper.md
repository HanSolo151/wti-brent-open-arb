# wb-arb: A Plugin-Driven, Audit-First Framework for Statistical-Arbitrage Research on WTI-Brent Spreads

**Aryan Sirsavkar**
*December 2026*

---

## Abstract

Most retail quantitative research fails at the data layer rather than the modeling layer. Continuous-contract feeds stitch prices across contract rolls, intraday bars contain feed glitches, and session boundaries follow conventions the data does not respect. Strategies built on such data can report excellent backtests that are entirely artifacts. This paper presents **wb-arb**, a research framework for statistical arbitrage on the WTI-Brent spread built on a simple premise: the audit machinery should be part of the framework, not an afterthought.

The framework organizes the research pipeline as four typed component layers (data provision, causal risk filtering, strategy generation, and execution) behind a single registry, with roughly 3,100 lines of implementation and a 55-test automated suite. Its central design axiom is parity: backtest trades and live signals are produced by the same signal logic, so research and production should not diverge (Section 6.2). Four shipped risk filters encode the artifacts found during a documented data audit, and every filter reports exactly what it rejected so results can be audited rather than trusted.

We apply the framework to itself. A family of session-timed spread strategies serves as a demonstration workload, and the audit layer's findings, including one strategy whose apparent profit factor of 1.90 collapses to an underpowered, roll-contaminated subset once holds are checked against roll windows, are reported as the paper's primary result. Strategy-level statistics are secondary; the contribution is the structure that makes self-deception visible.

**Keywords:** statistical arbitrage, backtest overfitting, data snooping, plugin architecture, reproducible research, WTI-Brent spread.

---

## 1. Introduction

### 1.1 Motivation

Pairs-trading and spread-reversion strategies are easy to write and hard to trust. A typical workflow (fetch continuous front-month prices from a vendor, compute a z-score, backtest a fade, report a Sharpe ratio) contains at least four places where the result can be fabricated without anyone noticing:

1. **Contract-roll stitches.** Continuous series splice the front contract to the next at roll dates. When the two contracts trade at different levels, as CL and BZ routinely do (roll-window spread jumps of $3-14/bbl are common), the splice injects a price jump that mean-reversion strategies happily trade.
2. **Feed glitches.** Intraday bars occasionally ping-pong between contract months or print stale prints. A $0.45/bbl threshold tuned for hourly bars will silently delete entire daily sessions if applied unscaled.
3. **Session-convention mismatches.** "The open" means different things at 09:30 ET (US equity open), 03:00 ET (London crude open), and 18:00 ET (Globex reopen, which on daily bars is illiquid and discontinuous).
4. **Statistical overreach.** Small trade counts, overlapping holds, nested parameter grids, and regime-clustered triggers all inflate nominal t-statistics.

Each of these was encountered concretely during this project (Sections 5 and 8). The uncomfortable finding is that a naive backtest of a daily z-score spread-reversion rule on CL/BZ produced a profit factor of 2.67 and a nominal t = 7.59 (unreliable under overlapping holds; see Section 7.3), a result good enough to fund a desk, that dissolved under audit into roll-window artifacts and an underpowered clean subset. A framework that cannot catch its own flagship artifact is not a research framework; it is a number generator.

### 1.2 What this paper is, and is not

This is a framework paper. We do not claim a tradeable edge; the strategy results in Section 8 are deliberately small and heavily caveated, serving as a demonstration workload that exercises every component. The claims are structural:

- A typed component contract layer that makes every stage of the pipeline substitutable and inspectable.
- A causal engine in which research signals and live signals traverse the same code path and inputs.
- An audit layer of composable risk filters that quantify their own rejections and are themselves tested for causality failures.
- A reproducibility discipline (archived trade lists with SHA-256 manifests) that turned an unexplainable 44-to-22 trade-count discrepancy into a documented, bounded uncertainty rather than a hidden bug.

Full strategy specifications, filter predicates, parameter tables, and reproduction notes are collected in Appendix A. This paper focuses on the framework those strategies run on.

### 1.3 Contributions

1. **wb-arb**, a plugin framework for WTI-Brent arb research, with data providers (CSV cache, Yahoo Finance, IBKR), eight strategy plugins, four risk filters, metrics, a parameter-sweep engine, and execution plugins (a JSONL paper simulator and an IBKR executor with dry-run default).
2. **A documented data audit** of Yahoo continuous-contract CL/BZ/USO/BNO data identifying roll-stitch jumps, `BZ=F` ping-pong glitches, and the illiquid 18:00 ET daily open, each paired with a filter that detects it.
3. **An honest results section**: session-window strategies with PF ~1.9-4.5 on 17-63 trades (suggestive, regime-clustered, unproven), plus the demonstration that signal-bar filtering is insufficient for multi-day holds because roll windows sit inside the holding period.
4. **Reproducibility artifacts**: every reported trade list archived with input-data hashes, enabling exact diffing across cache snapshots.

### 1.4 Relation to existing tooling

General-purpose backtesting libraries (backtrader, vectorbt, zipline, QuantConnect's platform) provide order management and indicator libraries but treat data as given: none encode asset-class-specific artifacts like futures roll stitches or feed glitches, and none ship domain risk filters that quantify their own rejections. wb-arb is deliberately narrower (one asset pair, one strategy interface) in exchange for making the audit layer a first-class, tested component rather than a preprocessing script.

---

## 2. Design principles

Four principles drove the architecture. Each exists because a specific failure mode was observed or anticipated.

**P1: Causality by construction.** A strategy may only use information available at decision time. This is enforced structurally: strategies iterate bars in order, filters operate on completed bars only, and the live signal path evaluates the same trailing window as the backtest path. Where causality cannot be fully guaranteed, for example a filter that drops an entire session based on a later bar, the limitation is documented in the filter's contract rather than hidden (Section 5.3).

**P2: Parity between research and production.** The signal logic that produces backtest trades is the signal logic that produces live orders. There is no separate research implementation to drift out of sync. This reduces the most common live-trading failure mode, divergence between what was tested and what trades, though it does not eliminate it: filters that act at session granularity introduce a residual gap (Section 5.3), and a replay test comparing live signals against backtest trades is listed as future work (Section 10).

**P3: Auditable rejections.** Every filter returns a cleaned dataset plus a rejection-count dictionary. A backtest that silently drops 70% of sessions is indistinguishable from a good strategy until you count the drops; wb-arb makes the drop count a first-class output of every run.

**P4: Dependency-light reproducibility.** The core engine depends only on commodity scientific-Python libraries. Market data is cached locally and results are archived with hashes. A clean install plus the cached data reproduces every number in this paper.

---

## 3. System architecture

### 3.1 Formal model

Let C and B denote the WTI and Brent leg price panels observed at bar timestamps t on a common grid. The pipeline is the composition

  X  =  A(C, B)             aligned OHLCV panel with derived fields
  (X_1, r_1) = F_1(X_0)      filter stage 1, and so on for k stages
  ...
  T  =  S_theta(X_k)         trade list (backtest) or signal sigma_t (live)
  M  =  Metrics(T)           summary statistics
  rho =  E(sigma_t)          execution receipt (paper or broker)

where X_0 = X and A is the alignment operator (inner join on timestamps, timezone normalization to America/New_York, derived fields such as the spread and its differences), each F_i is a non-anticipative filter returning a cleaned frame and a rejection-count vector r_i (when judging bar t it may use only data up to t; the glitch guard's session-level drop is the documented exception, Section 5.3), S_theta is a parameterized strategy, and E is an execution plugin. The registry maps component names to implementations, so any stage can be substituted without modifying the composition.

### 3.2 Component contracts

Four typed contracts define the extension surface:

- **Data provider**: maps (asset class, interval, configuration) to a pair of aligned price frames. Three implementations ship: a local CSV cache, Yahoo Finance, and an IBKR historical-data client.
- **Risk filter**: maps an aligned frame to (cleaned frame, rejection counts), under the contract that it must never use information after the bar it judges. An optional second method validates a live signal before dispatch.
- **Strategy**: exposes two entry points over the same filtered frame: a batch generator that produces the backtest trade list, and a point-in-time evaluator that produces a live signal. Both consume identical inputs, which is what makes parity structural rather than conventional.
- **Executor**: maps a signal to a concrete order intent (sized legs for both contracts) and submits it, returning a receipt. Implementations cover dry-run, a JSONL paper ledger, and the IBKR API.

### 3.3 Engine components

Four engine modules implement the composition of Section 3.1:

- **The backtest runner** resolves the configured strategy, provider, and filters, aligns the pair, delegates trade generation, and returns a summary object plus the raw trade list. It is deliberately thin; all intelligence lives in plugins.
- **The live/paper evaluator** runs the identical provider-align-filter-signal path as the backtest, then hands the signal to an executor. This is the parity path of P2.
- **The sweep engine** evaluates a Cartesian product of parameter grids and ranks results by profit factor and Sharpe. It is used for sensitivity analysis; sweep-selected parameters are counted as additional trials (Section 7.2).
- **The metrics module** computes win rate, average and total net PnL, profit factor, per-trade Sharpe and Sortino annualized by observed trade frequency, t-statistic, maximum drawdown, and yearly attribution. The annualization choice (trades per year measured between first and last trade, not across the data window) is documented because it makes headline metrics snapshot-dependent. That is a feature: it forces the trade list, not the data window, to be the object of study.

### 3.4 Configuration

A single declarative configuration document (schema-validated JSON) specifies the data source, risk limits, run strategy, parameters, cost model, execution mode, and compute hints. A command-line interface exposes backtest, sweep, signal evaluation, paper-trading, position-flattening, diagnostics, and plugin-listing commands. Execution defaults to dry-run; live broker routing requires explicit configuration. Three configurations ship: daily research, ETF paper trading, and futures.

### 3.5 What is deliberately absent

wb-arb has no portfolio-level optimizer, no ML training pipeline, and no GPU layer. The scope is a single-pair, single-strategy-per-run research harness. This is a feature for auditability: every number in Section 8 traces to one configuration, one cache snapshot, and one archived trade list.

### 3.6 What extension costs

The component contracts are small enough that a new strategy is a single file. Shipped component sizes: strategies 120-270 lines, filters 35-65, data providers 70-230, execution plugins 100-230; the entire engine is under 300 lines. The 55-test suite (15 files) covers the registry, all four filter types, every strategy's trade generation and point-in-time signal, metrics conventions, sweep ranking, paper-ledger writes, and dry-run order construction. The execution path is exercised end-to-end minus a broker connection, and the live-capital path remains unexercised by design. Adding a component means implementing one contract and registering it, with no engine changes; that is the practical test of whether the abstraction is real.

---

## 4. Mathematical foundations

This section fixes the notation and signal conventions underlying the strategy family. The framework's strategy contract is model-agnostic: any rule that maps a filtered panel to trades or signals is admissible. The shipped strategies fall into two trigger conventions (Section 4.1); one of them, the OU reversion, is grounded in a classical mean-reversion model treated in Section 4.2. A state-space extension is discussed only as future work (Section 10).

### 4.1 Two trigger conventions

The strategy family uses two distinct signal conventions, and it matters not to conflate them.

**Level triggers (session-timed strategies).** The ETF opening-gap fades and the London-session futures strategies fire on raw price moves in native units: a relative open gap in basis points for USO/BNO, a London-open shock of $0.12-0.45/bbl for CL/BZ, and a 03:00-09:00 ET London-New York drift above $0.25/bbl. Entries are gated by a threshold on the raw move, and exits are fixed-clock (11:30 ET, +2h, or 14:00 ET). No normalization or z-score is involved.

**Normalized triggers (reversion strategies).** The daily reversion strategies each normalize a spread measure differently:

- The futures daily strategy uses the price-difference spread S_t = B_t - C_t and a causal rolling z-score of its *level* against a 180-day mean and standard deviation.
- The ETF spread fade uses the log price ratio spr_t = ln(B_t) - ln(C_t), takes first differences, and z-scores the *change* spr_t - spr_{t-1} against a 60-day rolling standard deviation, fading extreme daily spread moves.
- The OU strategy uses the same log ratio but normalizes the *level* against a regression-implied mean (Section 4.2).

Entries trigger on |z_t| exceeding a threshold; exits are strategy-specific (a one-day hold for the ETF fade, a fixed 10-bar hold for the futures strategy, and a z-threshold or holding cap for the OU strategy).

### 4.2 Ornstein-Uhlenbeck mean reversion (the OU strategy only)

One shipped strategy, the causal OU spread reversion, models the log-ratio spread as a mean-reverting diffusion

    d spr_t = theta (mu - spr_t) dt + sigma dW_t,        theta > 0

whose exact discrete-time solution is an AR(1) process

    spr_{t+1} = mu + b (spr_t - mu) + eta_t,   b = exp(-theta * Delta t),
    eta_t ~ N(0, sigma^2 (1 - b^2) / (2 theta))

with mean-reversion half-life h = ln(2)/theta. The implementation estimates the parameters causally on daily bars: over a rolling 126-day window it regresses the spread change Delta spr_t on the lagged level spr_{t-1}. For the AR(1) form the regression slope m equals b - 1 exactly, so the estimator is theta_hat = -ln(1 + m), the exact discrete-time mapping rather than a continuous-time approximation. The long-run mean mu_hat is recovered from the regression intercept, the half-life is h_hat = ln(2)/theta_hat, and the z-score uses a 60-day rolling standard deviation of spr.

A trade is admitted only when h_hat <= 60 trading days (the binding constraint; the theta_hat >= 0.01 floor is implied by it since h <= 60 requires theta >= ln(2)/60 ~ 0.0116, and is retained as an explicit guard), which screens out near-unit-root regimes where "reversion" is indistinguishable from drift. Entries additionally require |z_t| >= 2.0 and that z has begun moving back toward zero (a confirm-reversion check); exits occur when z reaches the exit threshold (0.0 by default, i.e., the spread has reverted to its estimated mean) or at a 10-day holding cap. The other reversion strategies use the plain z-score of Section 4.1 without the theta and half-life gates.

---

## 5. The audit layer

### 5.1 Filters as first-class components

The four shipped risk filters encode specific, documented data artifacts. Each returns rejection counts so a run's data loss is visible:

| Filter | Artifact detected | Mechanism |
|---|---|---|
| Roll-window guard | CL/BZ contract-roll windows | Drops bars within configured days of each contract's roll dates (CL days 18-24, BZ end-of-month +/-3) |
| Glitch guard | Feed ping-pongs / stale prints | Flags bars where the spread change or relative returns exceed thresholds scaled by median bar spacing |
| Volatility-regime guard | Volatility-regime exposure | Flags entries when realized volatility is outside a band |
| Holiday/session guard | Half-day and holiday sessions | Drops sessions with abnormal bar counts or calendar holidays |

### 5.2 What the audit found

Three concrete artifacts were documented in the data audit and encoded as filters:

1. **Asynchronous roll stitches.** Yahoo's continuous CL and BZ series roll on different schedules. The splice injects jumps of $3-14/bbl into the spread series. On signal bars this manufactures fake z-scores; on multi-day holds it contaminates PnL directly (Section 8).
2. **`BZ=F` ping-pong glitches.** Half-hour windows where the feed alternates between contract months, producing spread oscillations of roughly $0.45/bbl per bar on hourly data, an order of magnitude above genuine moves. The glitch guard's thresholds scale by median bar spacing for this reason: the same $0.45 absolute threshold that correctly catches hourly ping-pongs was deleting about 70% of daily sessions during the 2011 spread blowout (daily moves of $0.5-2.3/bbl are genuine). Scaling by median bar spacing fixed the miscalibration; on daily bars the guard now correctly rejects essentially nothing.
3. **The illiquid 18:00 ET open.** Daily bars timestamped at the Globex reopen reflect thin overnight trading; strategies keyed to "the open" must specify which open. Session-timed strategies in this framework pin explicit ET hours rather than relying on bar labels.

### 5.3 Known limitation: session-level dropping is not fully causal

The glitch guard's predicate uses completed bars, but its action drops the entire session. An entry decision can therefore depend on a later bar in the same session. For strategies whose holds lie inside the session this is a mild lookahead: sessions containing large in-hold moves are removed after the fact, which can selectively delete losers. The honest fix (evaluate the predicate only up to the entry timestamp, or drop glitch bars rather than sessions) is listed as future work. For ETF strategies the filter no-ops entirely, so the headline ETF results are unaffected; for futures strategies the bias direction is ambiguous and is disclosed wherever the strategy is reported.

### 5.4 The deeper finding: bar-level filtering is not hold-level cleanliness

Section 8 documents the audit's most important negative result. The daily futures spread-reversion strategy applies all three data guards to signal bars and still produces 403 trades at PF 1.90, but 373 of 403 holding periods cross a roll window in calendar time. Deleting roll-window bars does not remove the contract jump inside the spread level that the hold traverses. The 30 roll-clean holds show PF 0.66, t = -0.64, too few to distinguish "no edge" from the full-sample mean, and selected by calendar position; moreover, with a 10-bar hold most calendar positions cross a roll window, so the 30 roll-clean trades are an unusual subset rather than a random one. Signal-bar filtering is necessary but not sufficient; hold-level artifact accounting is a framework gap this paper makes explicit rather than papering over.

---

## 6. Execution path

### 6.1 Signal to intent to receipt

Live and paper trading flow through the same registry. The evaluator produces a signal (strategy, side, prices, metadata) through the identical provider-align-filter path used by the backtest; the selected executor converts it into a concrete order intent with sized legs for both contracts and returns an execution receipt.

Two executors ship: a paper simulator that appends structured records to a JSONL ledger, and an IBKR executor with contract resolution for CL/BZ futures and USO/BNO ETFs plus a flatten-all function for emergency exit. Both default to dry-run; the broker executor requires explicit configuration to disable it.

### 6.2 Why parity matters here specifically

The strategies in this framework are session-timed: they fire at specific ET hours on specific bar types. A research stack that approximates "the 09:30 ET open" differently from production (different bar alignment, timezone handling, or fill assumptions) would invalidate every result. Because the live signal consumes the same aligned frame and the same filter chain as the backtest, a live signal should reproduce the signal the backtest would have produced on that bar; a replay test verifying this empirically is future work (Section 10).

---

## 7. Validation and reproducibility methodology

### 7.1 Archived trade lists

Every table in this paper is generated from archived trade lists accompanied by a manifest of SHA-256 hashes of every input CSV and the code revision. When the vendor feed restated history mid-project, changing the London-New York drift strategy from 44 to 22 trades on an identical configuration, the manifest turned an unexplainable discrepancy into a bounded one: identical configs, identical filters, different cache implies the difference is in the data or code state, not the methodology. The 44-trade figures are formally retracted.

### 7.2 Parameter sweeps as sensitivity, not selection

The sweep engine exists to expose threshold sensitivity. The drift-threshold grid for the London-New York drift fade illustrates both its value and its trap:

| Drift threshold ($/bbl) | Trades | Win rate | Avg net ($/bbl) | PF | t |
|---:|---:|---:|---:|---:|---:|
| 0.15 | 52 | - | +$0.059 | - | 1.05 |
| 0.17 | 46 | - | - | - | 1.09 |
| 0.19 | 40 | - | - | - | 1.21 |
| 0.25 | 22 | 72.7% | +$0.225 | 4.47 | 2.51 |

The reported t = 2.51 sits at the top of a sweep-selected grid; t rises monotonically with the threshold, which is what a selected extreme looks like. No formal multiple-testing correction (for example a deflated Sharpe ratio) is applied; t = 2.51 is an uncorrected nominal value. The framework's contribution is making this visible: sweep output is ranked and inspectable, and this paper counts grid points as trials rather than pretending the headline configuration was chosen a priori.

### 7.3 Metrics and their pitfalls

The metrics module documents its own conventions because they matter:

- Per-trade Sharpe annualizes by observed trade frequency (n divided by years between first and last trade), not by calendar time. On clustered samples this flatters stability.
- t-statistics assume independent trades. Strategies that emit a signal on every qualifying bar produce overlapping holds; the framework does not auto-detect this, so the futures daily strategy's nominal t of about 4.4 is reported as n/a in results tables rather than printed.
- Profit factor is capped at 99 for degenerate all-win samples, a small-sample guard disclosed in the implementation.

### 7.4 Negative results are first-class

The causal OU strategy loses money outright (PF 0.23, t = -1.98); the daily ETF open-gap fade shows +41% cumulative return hiding a -38.2% max drawdown; the London-New York momentum mirror loses at PF about 0.15, t about -3.4. The mirror's loss is arithmetic given the fade's profit plus costs, so it serves only as a sign check on the implementation, not as independent evidence of reversion. All are reported with the same machinery as winners. A framework that only surfaces positive results is just a backtest; wb-arb's filter counts, yearly attribution, and archived lists make negative and ambiguous results equally auditable.

---

## 8. Demonstration results

This section is intentionally brief. The strategies are a workload for exercising the framework, not the paper's claim. Specifications are in Appendix A; controls and caveats are discussed inline.

### 8.1 Headline table (reproduced on the archived cache)

| Strategy | Trades | Win rate | Avg net | PF | t | Note |
|---|---:|---:|---:|---:|---:|---|
| ETF open-gap fade, 1h, 60 bps, exit 11:30 ET | 46 | 65.2% | +12.2 bps | 2.02 | 1.82 | 42/46 trades in 2026 |
| ETF open-gap fade, 1h, 50 bps, exit 11:30 ET | 63 | 61.9% | +10.0 bps | 1.85 | 1.84 | nested superset of above |
| London-NY drift fade, 03-09 ET, exit 14 ET | 22 | 72.7% | +$0.225/bbl | 4.47 | 2.51 | 18/22 trades in 2026; sweep-selected threshold |
| London-open shock fade, 03:00 ET, exit +2h | 17 | 64.7% | +$0.069/bbl | 2.74 | 1.51 | thinnest sample |
| ETF daily open-gap fade, exit at close | 601 | 51.6% | +6.8 bps | 1.21 | 1.34 | -38.2% max DD |
| ETF daily spread-change z-score fade, 60d | 259 | 50.6% | +6.6 bps | 1.27 | 1.12 | barely positive |
| Causal OU spread reversion | 48 | 29.2% | -118 bps | 0.23 | -1.98 | negative control |
| Futures daily spread reversion, unguarded | 695 | 59.7% | +$0.917/bbl | 2.67 | 7.59 | artifact demo; not tradable |
| Futures daily spread reversion, filtered | 403 | 60.5% | +$0.768/bbl | 1.90 | n/a | 373/403 holds cross rolls |

### 8.2 What the demonstration shows

Three things, in order of importance to the framework thesis:

1. **The pipeline runs end-to-end.** Every row above is produced by the same backtest path a live signal call would use, with filter rejection counts recorded.
2. **The audit layer earns its keep.** The unguarded-to-filtered futures comparison (PF 2.67, t 7.59 to PF 1.90 with roll-crossing holds) is the framework catching its own best-looking result. The 44-to-22 London-NY drift discrepancy was resolved to "unreproducible, retracted" precisely because trade lists are archived and diffable.
3. **Honest statistics are enforced by convention, not hope.** Overlapping holds get n/a t-stats; sweep-selected thresholds get counted as trials; regime clustering (53/63 ETF triggers in 2026) is reported next to every headline number.

The session-window fades (PF ~1.9-4.5, t 1.5-2.5, n = 17-63) are suggestive: consistent with cross-session reversion (the momentum mirror loses at t about -3.4), but regime-clustered, cost-sensitive (roughly 2.7-3x modeled cost), and unproven out-of-sample. They demonstrate that the framework surfaces plausible signals and their caveats simultaneously.

---

## 9. Limitations

- Sample sizes are small. The strongest-looking strategies have 17-63 trades, mostly clustered in 2025-2026. No claim of tradeable edge is made or supported.
- Costs are modeled, not measured. 6 bps round-trip for ETFs, $0.04/bbl for futures; real spread-crossing on CL/BZ outrights may be wider, especially at session opens.
- The roll problem is documented, not solved. The roll guard filters signal bars; hold-level roll contamination requires explicit contract-month data or back-adjusted spreads, the top future-work item.
- Session-level filter dropping is not fully causal (Section 5.3).
- No walk-forward engine. Parameter selection used full-sample sweeps; out-of-sample validation is future work.
- Single pair, single timeframe per run. The framework is deliberately scoped; portfolio construction and multi-asset netting are out of scope.

---

## 10. Conclusion and future work

wb-arb's contribution is structural: a plugin architecture where the audit layer is as much a part of the system as the strategies, where research and live signals are produced by the same code path, and where every reported number is backed by an archived, hashed trade list. Applied to WTI-Brent session strategies, the framework's most valuable output was negative: it caught a profit factor of 2.67 and t = 7.59 result and reduced it to an artifact demonstration, and it turned an unexplainable trade-count discrepancy into documented uncertainty.

Future work, in priority order: (1) explicit contract-month data with back-adjusted spreads to resolve hold-level roll contamination; (2) a causal variant of the glitch guard that drops bars rather than sessions; (3) walk-forward evaluation to replace full-sample sweep selection; (4) deferred robustness tests (lagged entry, a placebo signal, a Wednesday-session split); (5) portfolio-level aggregation across the session strategies; (6) a two-factor Schwartz-Smith state-space strategy with Kalman filtering; identifying transitory and permanent factors from a single front-month series per leg is harder than the original multi-maturity futures setting, and roll-window jumps would contaminate the state estimates; (7) a replay test that compares live-path signals against backtest trades on archived data to verify parity empirically (Section 6.2).

---

## References

1. Gatev, E., Goetzmann, W. N., & Rouwenhorst, K. G. (2006). Pairs trading: Performance of a relative-value arbitrage rule. *Review of Financial Studies*, 19(3), 797-827.
2. Avellaneda, M., & Lee, J.-H. (2010). Statistical arbitrage in the US equities market. *Quantitative Finance*, 10(7), 761-782.
3. Rad, H., Low, R. K. Y., & Faff, R. (2016). The profitability of pairs trading strategies: Distance, cointegration and copula methods. *Quantitative Finance*, 16(10), 1541-1558.
4. Lopez de Prado, M. (2018). *Advances in Financial Machine Learning*. Wiley. (Chapters on backtest overfitting and the deflated Sharpe ratio.)
5. Harvey, C. R., Liu, Y., & Zhu, H. (2016). ...and the cross-section of expected returns. *Review of Financial Studies*, 29(1), 5-68.
6. Bailey, D. H., & Lopez de Prado, M. (2014). The deflated Sharpe ratio: Correcting for selection bias, backtest overfitting and non-normality. *Journal of Portfolio Management*, 40(5), 94-107.
7. Schwartz, E. S., & Smith, J. E. (2000). Short-term behavior and long-term fundamentals in commodity prices. *Management Science*, 46(7), 893-911.
8. Uhlenbeck, G. E., & Ornstein, L. S. (1930). On the theory of the Brownian motion. *Physical Review*, 36(5), 823-841.

---

## Appendix A. Strategy specifications and reproduction

All strategies implement both backtest trade generation and point-in-time signal evaluation over the same filtered, aligned frame, the parity contract of Section 3.2. Default parameters are shown; all are overridable per run.

| Strategy | Asset class / interval | Rule (defaults) | Round-trip cost |
|---|---|---|---|
| ETF opening-gap fade | USO/BNO, 1h | Fade the 09:30 ET relative open gap when \|gap\| > 60 bps; exit 11:30 ET | 6 bps |
| ETF daily opening-gap fade | USO/BNO, 1d | Fade the daily open relative gap; exit at close | 6 bps |
| ETF daily spread-change z-score fade | USO/BNO, 1d | Z-score of the 1-day change in log spread vs 60-day rolling std; enter next open on \|z\| > 2.0, exit at close | 6 bps |
| Causal OU spread reversion | USO/BNO, 1d | Log-ratio spread as OU: 126-day regression of change on lagged level gives theta and half-life; admit when half-life <= 60d (theta >= 0.01 implied); enter \|z\| >= 2.0 with confirm-reversion; exit z = 0 or 10-day cap | 6 bps |
| London-open shock fade | CL/BZ, 1h | Fade the 03:00 ET London shock of $0.12-0.45/bbl; exit +2h | $0.04/bbl |
| London-NY drift fade | CL/BZ, 1h | Fade the 03:00-09:00 ET London-NY drift > $0.25/bbl; exit 14:00 ET | $0.04/bbl |
| London-NY momentum mirror | CL/BZ, 1h | Momentum mirror of the drift fade (sign control) | $0.04/bbl |
| Futures daily spread reversion | CL/BZ, 1d | Fade daily spread z > 1.75 (180-day lookback); 10-bar hold, <=21 calendar days | $0.04/bbl |

Any table row can be reproduced from the project repository (`github.com/HanSolo151/wti-brent-open-arb`, code revision `96752f6`) with the framework's command-line interface. The shipped configurations are `configs/default.json` (daily research), `configs/paper_etf.json` (ETF paper trading), `configs/live_futures.json` (futures), and `configs/futures_daily_spread_revert.json`. For example, the headline ETF row is reproduced by

    wb-arb backtest -s etf_open_fade -c configs/paper_etf.json

parameters are overridden with `--params '{"key": value}'`, and sensitivity grids are explored with the sweep command. Every run prints filter rejection counts, and trade lists are archived with data hashes for exact diffing.
