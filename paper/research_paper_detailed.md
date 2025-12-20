# Opening-Window Statistical Arbitrage in Crude Oil Spreads

## Session Effects, Data-Artifact Audits, and a Plugin-Driven Research and Execution Framework

**A detailed research paper**

**Author:** Aryan Sirsavkar

**Date:** December 2026

**Repository:** `wb-arb` — WTI vs Brent Opening Arbitrage Framework (open source)

**Status:** Working paper. All results reproduced on public market data feeds.

**Reproducibility:** All trade lists underlying Table 7.1 are archived under `paper/results/` with a SHA-256 manifest of the input data (`MANIFEST.txt`). Headline numbers are snapshot-dependent because the vendor feed is unversioned (§7.6).

**Disclosure:** Analysis conducted with AI-assisted tooling (Devin, Cognition); the author directed the research questions, verified all reported numbers against the archived trade lists, and takes responsibility for the conclusions.

---

## Abstract

This paper presents a complete, end-to-end study of opening-window statistical arbitrage between West Texas Intermediate (WTI) and Brent crude oil — the two benchmark crude grades that anchor global oil price discovery. The research asks a deliberately narrow question: *does the Brent–WTI spread exhibit exploitable, repeatable mean-reversion around the world's major session opens, after accounting for the data artifacts that make most such backtests unreliable?* The answer, on a mixed-frequency sample — decade-plus of daily bars but only ~2.4–2.9 years of hourly bars across futures and ETF proxies — is a *qualified, statistically under-powered* yes: suggestive of cross-session mean reversion inside specific session windows, contingent on unresolved entry-price and filtering caveats, and only at modest per-trade Sharpe ratios (roughly 0.3–1.8 across the surviving strategies, net of modeled round-trip costs).

The paper makes four contributions. First, it documents a **data audit** that identifies three artifacts capable of manufacturing or destroying apparent edges in continuous-contract Yahoo data: asynchronous CL/BZ contract rolls, half-hour `BZ=F` feed ping-pongs across contract months, and an illiquid 18:00 ET Globex open on daily bars. Second, it specifies a **family of session-timed fade strategies** — the 09:30 ET USO/BNO opening-gap fade, the 03:00 ET London-open shock fade, the London→New York drift fade, and daily-frequency OU and z-score spread-reversion variants — each defined with exact entry/exit rules, thresholds, and cost models. Third, it reports **clean net-of-cost results** (Table 7.1, reproduced on the current cache): the session-window plays earn profit factors of ~1.9–4.5 with t-statistics of 1.5–2.5 over samples of 17–63 trades, while an exact momentum mirror of the `london_ny_drift` trades (`london_ny_follow`, PF ≈ 0.15, mean −$0.305/bbl, t ≈ −3.4 on the identical 22-trade sample — see Sections 6.8 and 7.4) loses as reversion theory predicts, ruling out a simple sign artifact — though, as Section 7.4 explains, a same-trades mirror carries no independent information beyond that. Fourth, it describes the **plugin architecture** (`wb_arb`) that unifies data providers, risk filters, strategies, metrics, and execution so that the exact signal code path used in research is the one used for paper and (dry-run-gated) live trading.

The honest verdict is that opening arbitrage on WTI/Brent shows a *suggestive but under-powered* cross-session mean-reversion pattern, not a demonstrated high-frequency free lunch. The pattern is concentrated at liquid session opens and is regime-dependent — most 1h ETF triggers cluster in 2026's elevated-volatility tape on a sample that is only ~2.9 years long. The framework's value is methodological: it shows how to audit a feed before trusting a backtest, how to build controls that falsify the strategy rather than decorate it, and how to keep research and execution on identical code.

**Keywords:** statistical arbitrage, commodity spreads, WTI, Brent, pairs trading, session effects, market microstructure, backtesting, data quality, mean reversion, Ornstein–Uhlenbeck.

---

## Table of Contents

1. Introduction
2. Background: the WTI–Brent relationship and why it matters
3. Literature review and positioning
4. Data: inventory, sources, and the artifact audit
5. Methodology: pair construction, filters, and the backtesting engine
6. Strategy specifications
   - 6.1 `etf_open_fade` — the 09:30 ET opening-gap fade
   - 6.2 `etf_daily_open_fade` — the daily-frequency variant
   - 6.3 `ou_spread_revert` — causal Ornstein–Uhlenbeck reversion
   - 6.4 `etf_spread_revert` — 60-day z-score fade
   - 6.5 `futures_daily_spread_revert` — futures level z-score
   - 6.6 `london_open_fade` — the 03:00 ET London shock fade
   - 6.7 `london_ny_drift` — the London→New York drift fade
   - 6.8 `london_ny_follow` — the momentum control
7. Results
8. Negative results: what does not work, and why that is informative
9. Statistical interpretation: significance, sample size, and multiple testing
10. Regime dependence and the 2026 clustering problem
11. Execution architecture: from signal to order
12. Risk management
13. Limitations and threats to validity
14. Related work in practice: the two-factor state-space extension
15. Future work
16. Conclusion
17. References

**Appendices**

- A. Mathematical notation and derivations
- B. Full parameter tables
- C. Data dictionary
- D. Strategy pseudocode
- E. Reproduction commands
- F. Figure index
- G. Glossary

---

## 1. Introduction

### 1.1 The question

Crude oil is the most economically important physical commodity in the world, and its price discovery is split across two benchmark grades: West Texas Intermediate (WTI), priced at Cushing, Oklahoma, and delivered into the U.S. midcontinent pipeline system, and Brent, priced off North Sea cargoes that set the marginal barrel for roughly two-thirds of globally traded crude. The difference between them — the **Brent–WTI spread**, often quoted as Brent minus WTI in dollars per barrel — is one of the most-watched relative-value objects in commodity markets. It widens when U.S. supply is abundant relative to seaborne supply (pipeline constraints, low export netbacks), and narrows or inverts when U.S. infrastructure binds (the 2011–2014 period in which WTI traded at a persistent discount to Brent, peaking near $27/bbl in October 2011).

The spread is not a traded instrument; it must be expressed as a position in the two underlying legs — long one benchmark, short the other. Because both legs are deep, liquid, and tightly correlated in levels but driven by partially different fundamental forces (pipeline vs. waterborne logistics, U.S. versus global inventory cycles, freight and insurance premia), the spread is a natural candidate for **statistical arbitrage**: when it dislocates far from its recent equilibrium, trade the convergence.

This paper asks three concrete questions:

1. **Is there exploitable mean reversion in the Brent–WTI spread at specific times of day or across sessions?** Prior anecdotal desk lore holds that opening windows — the 09:30 ET U.S. equity open proxying the NYMEX RTH open, and the 03:00 ET London fix window — see transient dislocations that revert within hours.
2. **Can that reversion be harvested after realistic transaction costs, through the instruments actually available to a small systematic trader (front-month futures CL/BZ, or the roll-free ETF proxies USO/BNO)?**
3. **Are the apparent edges robust to the well-known data artifacts of continuous futures feeds — contract-roll stitches, vendor feed glitches, and illiquid session opens?**

### 1.2 What we find

On public data (Yahoo Finance continuous contracts for `CL=F`, `BZ=F`, `USO`, `BNO`), after cleaning, the honest answer is:

- **Suggestive, at the 09:30 ET opening auction** — fading relative opening gaps above ~50–60 bps in the USO/BNO pair earns roughly +10–12 bps *net* of a 6 bps round-trip cost (≈16–18 bps gross), with profit factors of 1.85–2.02 and t-statistics of 1.82–1.84 over 46–63 trades spanning roughly **January 2024–December 2026** (~2.9 years of hourly data; the 16-year history exists only at daily frequency). All but a handful of triggers cluster in 2025–2026 (Section 7.3).
- **Thin evidence, in the London session** — the London→New York drift fade shows PF ≈ 4.47, t = 2.51 over only 22 trades (18 of them in 2026), and the 03:00 ET London-open shock fade shows PF ≈ 2.74, t = 1.51 over 17 trades, on ~2.4 years of hourly futures data.
- **Weak-to-mixed at daily frequency** — the daily ETF gap fade is weak (PF 1.21, t = 1.34 over 601 trades) and the causal OU variant loses money outright (PF 0.23, t = −1.98). A daily futures level z-score variant *appears* profitable after filtering (PF ≈ 1.9 over 403 trades), but Section 7.6 shows its holds span contract-roll windows in ~93% of cases and the small roll-clean subset shows no detectable edge — the result cannot be separated from the artifact with the data available.
- **The sign pattern is consistent with cross-session reversion**: an exact momentum mirror of the `london_ny_drift` trades (`london_ny_follow`, PF ≈ 0.15, mean −$0.305/bbl, t ≈ −3.4 on the identical 22-trade sample) loses as reversion predicts — ruling out a sign error, though a same-trades mirror carries no independent information (Section 7.4).

### 1.3 Why the framing matters

Most published and retail "pairs trading" backtests on commodity spreads fail silently because of three compounding problems: (i) the spread is not stationary — its equilibrium moves with infrastructure, sanctions, and freight regimes, so static-mean reversion reads structural breaks as tradeable extremes; (ii) continuous-contract data stitches roll windows that print as fake $3–14/bbl jumps; and (iii) intraday edges at modest Sharpe are extremely sensitive to entry-time liquidity assumptions. This paper's contribution is as much about *method* as about the specific strategies: the audit, the controls, and the plugin architecture are the durable artifacts.

### 1.4 Roadmap

Section 2 reviews the economics of the WTI–Brent spread. Section 3 positions the work in the literature. Section 4 is the data audit — the most consequential section for anyone reproducing commodity-spread backtests. Section 5 specifies the framework and metrics. Section 6 gives exact strategy specifications. Section 7 reports results. Sections 8–10 analyze failures, statistics, and regime dependence. Sections 11–12 cover execution and risk. Section 13 discusses validity. Section 14 sketches the research extension toward a two-factor state-space model. Section 15 lists future work. Appendices contain notation, parameters, pseudocode, and reproduction instructions.

---

## 2. Background: the WTI–Brent relationship

### 2.1 Why two crude benchmarks exist

WTI is a light, sweet crude delivered at Cushing, Oklahoma — the pricing point for U.S. inland crude and the underlying of NYMEX WTI futures (contract code `CL`). Brent is a basket-based assessment of North Sea crude loadings, maintained by S&P Global Platts / ICE, underlying ICE Brent futures (contract code `BZ`, also traded on NYMEX). The two grades differ in quality (Brent is slightly heavier, more sour on average) but trade as near-substitutes in the Atlantic basin; the spread between them is dominated by **logistics and location premia**, not quality.

The structural drivers of the spread include:

- **Pipeline and export capacity.** When U.S. production exceeds takeaway capacity to the coast, WTI backs up at Cushing and trades at a discount to Brent. The 2011–2014 shale era produced sustained discounts exceeding $20/bbl; the 2023–2024 period saw discounts of $3–8/bbl as Permian takeaway remained tight.
- **Export economics.** U.S. crude export bans (pre-2015) decoupled WTI from global prices; since the 2015 export liberalization, WTI's discount is arbitraged through waterborne exports, compressing but not eliminating the spread.
- **Inventory cycles.** Cushing inventories (reported weekly by EIA) versus ARA (Amsterdam–Rotterdam–Antwerp) and floating storage drive relative value.
- **Geopolitical and freight premia.** Sanctions on Russian crude (post-2022) rerouted barrels through India and Turkey, changing which grades clear where; war-risk insurance and tanker rates feed directly into delivered Brent versus delivered WTI economics.
- **Refinery demand patterns.** U.S. Gulf Coast versus Northwest Europe refinery outages shift relative crude slate demand.

### 2.2 The spread as a tradeable object

Let `P_WTI,t` and `P_Brent,t` be contemporaneous prices of the front-month futures (or ETF proxies). The simplest spread is the dollar difference:

```
S_t = P_Brent,t − P_WTI,t        [$/bbl]
```

or in log terms:

```
s_t = ln P_Brent,t − ln P_WTI,t  [log points]
```

A position "long the spread" buys Brent and sells WTI (one barrel each); "short the spread" does the reverse. Because futures contracts are 1,000 barrels, one spread unit ≈ $1,000 per $1/bbl of spread move; ETF proxies trade in share units with the same economic direction (BNO ≈ Brent exposure, USO ≈ WTI exposure), which makes them attractive for small accounts because they avoid futures margin and roll management — at the cost of expense ratios, tracking error, and contango roll drag embedded in the ETF price.

### 2.3 Session structure

Both markets trade nearly around the clock on different venues, which creates the session windows this paper exploits:

| Window (ET) | Venue / event | Typical character |
|---|---|---|
| 18:00–03:00 | CME Globex reopen / thin Asian hours | Low volume; on daily bars, the "Open" is stamped here and is **not tradable** |
| 03:00–08:00 | London pre-open / ICE activity, UK data | Brent discovery; WTI follows with a lag; spread moves here are candidate fades |
| 08:30 | U.S. macro data (EIA inventory Wed, CPI, NFP) | Volatility bursts; EIA Wednesday 10:30 prints are the biggest crude-specific event |
| 09:00 | NYMEX RTH open | Liquidity peak begins (~28–31k WTI contracts/hr, ~3.6–4.4k Brent) |
| 09:30 | U.S. equity open; ETF auction | Deepest ETF liquidity; the `etf_open_fade` entry |
| 11:30 | Late-morning consolidation | Used as the ETF fade exit; most reversion is complete by then |
| 14:00 | NYMEX afternoon / ICE close overlap | Used as the `london_ny_drift` exit |
| 16:00 | U.S. equity close; ETF close | Daily-fade exit |
| 17:00 | NYMEX settlement-related prints | — |
| 18:00 | Globex reopen | **Illiquid** — the artifact documented in Section 4.3 |

The economic intuition for session-timed fades: the Brent leg responds first to European newsflow and positioning (ICE Brent is the marginal global price), while the WTI leg is anchored to U.S. inventory data and equity-market risk sentiment. During the London session the spread can drift on flow imbalances between the two venues; when U.S. hours begin and both legs are priced by the same macro tape, part of that drift reverts. The `london_ny_drift` strategy formalizes exactly this hypothesis.

### 2.4 Contract specifications and roll mechanics

NYMEX CL and BZ futures trade in monthly contract months (CL: Feb/Apr/Jun/Aug/Oct/Dec plus all months since 2021 additions; BZ similar). The continuous Yahoo tickers `CL=F`/`BZ=F` splice front-month contracts using an undisclosed roll rule. Two consequences matter enormously for spread backtests:

1. **Asynchronous rolls.** CL typically rolls around days 18–24 of the month; BZ around days 28–3. On roll days the stitched spread jumps by the calendar spread between adjacent contract months — observed jumps of **$3–14/bbl** — which is an index artifact, not a tradable price.
2. **Contract-month basis.** Even outside roll windows, `CL=F` and `BZ=F` may reference different contract months at the same timestamp, embedding a small but real basis difference that drifts.

Section 4 quantifies these; Section 5 describes the filters that remove them.

---

## 3. Literature review and positioning

### 3.1 Statistical arbitrage and pairs trading

The intellectual lineage runs from the pairs-trading literature of the 2000s (Gatev, Goetzmann, and Rouwenhorst, 2006, who documented distance-method pairs profits in equities) through Gatev's distance and cointegration approaches, to the industrial-strength stat-arb literature of the 2010s (Dornbusch's 1976 exchange-rate overshooting model being the macro ancestor of any "deviation from equilibrium" trade). For commodities specifically, the relevant question is whether spread *levels* are stationary — and the honest literature answer is usually "no, not unconditionally." Schwartz and Smith (2000) model commodity prices as a sum of a permanent stochastic-trend component and a transitory mean-reverting component, which implies spreads inherit the same non-stationarity.

**Positioning of this work:** rather than claiming a stationary spread, we restrict attention to **session-window transients** — dislocations that form and revert within hours — where stationarity is a much more defensible local approximation, and we handle level non-stationarity by (a) using the ETF proxies for the longest-horizon tests, (b) using short holding periods, and (c) explicitly excluding structural-break episodes via the filters in Section 5.

### 3.2 Ornstein–Uhlenbeck and mean reversion

The OU process `dS_t = θ(μ − S_t)dt + σ dW_t` is the canonical continuous-time mean-reversion model. Discretized on daily bars it yields the AR(1)-like regression `Δs_t = θ(μ − s_{t−1}) + ε_t`, which is exactly what `ou_spread_revert` estimates causally in a rolling window. The strategy only trades when estimated `θ > 0` and implied half-life `ln2/θ ≤ 60` days — i.e., when the data actually supports reversion at a tradeable timescale. This is a deliberate guard against the most common stat-arb failure: fitting a "mean-reverting" model to a random walk and trading noise.

### 3.3 Market microstructure and the opening auction

Market microstructure research (e.g., Barclay and Hendershott on price discovery across venues; the literature on call auctions and opening price formation) establishes that opening prices incorporate overnight information imprecisely: liquidity providers demand wider spreads, order flow is one-sided from informed overnight traders, and the first minutes of continuous trading see elevated volatility and reversion as market makers re-price. For a *spread*, the relevant mechanism is a **differential** opening response: Brent (anchored to ICE/European positioning) and WTI (anchored to NYMEX/U.S. inventory expectations) can gap by different amounts overnight, and the relative gap partially corrects once both markets are simultaneously open and arbitrageurs can trade both legs.

The ETF proxies add a further microstructure wrinkle: USO/BNO trade on the NYSE Arca equity auction at 09:30 ET with deep retail and institutional flow, and their prices embed the futures' overnight moves plus ETF-specific flows (creation/redemption, expense-ratio decay). The `etf_open_fade` strategy trades this 09:30 relative gap for exactly two hours.

### 3.4 Cross-market lead-lag and session momentum

The London→NY drift result connects to the lead-lag literature: European hours' order flow in Brent can lead U.S. hours' WTI price discovery, but the *spread* — being long Brent / short WTI — tends to give back part of its European-session move when U.S. participants re-balance. The `london_ny_follow` control tests the alternative hypothesis (momentum continuation) and is inconsistent with it on this sample — subject to the sample caveats in Section 7.4.

### 3.5 Contribution statement

To our knowledge this is one of few public studies that (i) audits the specific `BZ=F` feed artifacts that corrupt spread backtests, (ii) pairs session-timed fade strategies with a deliberately losing momentum control, and (iii) ships the identical signal code path for research and IBKR execution. The contribution is methodological rigor applied to a well-known trade idea — the finding that the idea works *only* in narrow windows, only net of careful cleaning, is itself the result.

---

---

## 4. Data: inventory, sources, and the artifact audit

### 4.1 Data inventory

All data are stored as CSV caches under `data/crude/` in the repository, refreshed by `wb-arb pull --data-source yfinance`. Timestamps are normalized to UTC-aware indexes; `align_pair()` inner-joins the two legs on timestamp and derives ET-session columns (`et_date`, `et_day`, `et_hour`) plus spread helpers (`spread = Close_br − Close_wti`, `d_spread` = first difference, `div_ret` = Brent return minus WTI return).

**Table 4.1 — Data inventory**

| Instrument | Role | 1d bars | 1h bars | 5m bars | 1m bars |
|---|---|---|---|---|---|
| `CL=F` (WTI futures) | primary | ~6.6k rows, 2000–2026 | ~13.6k rows, 2024–2026 | ~13.5k rows, ~60d | ~7k rows, ~7d |
| `BZ=F` (Brent futures) | primary | ~4.8k rows, 2007–2026 | ~13.7k rows, 2024–2026 | ~13.1k rows, ~60d | ~5.3k rows, ~7d |
| `USO` (WTI ETF) | roll-free proxy | ~5.2k rows, 2006–2026 | ~5.1k rows, 2024–2026 | ~4.6k rows, ~60d | — |
| `BNO` (Brent ETF) | roll-free proxy | ~4.2k rows, 2010–2026 | ~5.1k rows, 2024–2026 | ~4.6k rows, ~60d | — |

Two coverage facts shape the analysis. First, the **daily futures history is long** (~19–26 years for CL, ~19 for BZ) but the **hourly futures history is short** (~2 years, 2024–2026) — so all session-timed futures strategies are necessarily evaluated on a small, recent window. Second, the **ETF daily history is ~15–20 years** but ETF hourly data is also ~2 years; the ETF strategies' longest backtests (the 601-trade `etf_daily_open_fade` run) are daily-frequency.

### 4.2 Artifact 1 — Asynchronous contract rolls

Continuous front-month tickers roll at different times for the two legs. `CL=F` rolls around **days 18–24** of the month; `BZ=F` around **days 28–3**. Between those windows the stitched series jumps by the inter-month spread of the underlying contracts.

**Observed effect:** spread jumps of **$3–14/bbl on roll days** — e.g., 2026-04-01, 2026-10-01, 2026-12-01 in the sample. These are not tradable prices: no trader could have captured a $10/bbl "spread move" because it is an artifact of the index stitching rule.

**Consequence if unfiltered:** any z-score or reversion strategy that includes roll days sees enormous fake signals and produces garbage backtests — typically *inflated* apparent mean reversion (the spread "snaps back" when the next roll occurs) or catastrophic fake losses, depending on sign.

**Mitigation (`roll_guard`):** `RiskConfig` stores `wti_roll_days = (18, 24)`, `brent_roll_days_end = 28`, `brent_roll_days_start = 3`; the filter drops every bar whose `et_date` falls in either window. This is causal — it uses only the calendar day-of-month, not future information. `validate_signal()` also rejects any signal generated inside a roll window, so the same rule protects live dispatch.

### 4.3 Artifact 2 — `BZ=F` half-hour feed glitches

On 5-minute and 1-hour bars, Yahoo's `BZ=F` series **periodically ping-pongs $2.6–7.0/bbl across contract months** at characteristic times: 03:30, 05:30, 08:30, and 11:30 ET. On 2026-09-24 the feed printed +5.21, −5.33, +5.67 within a single session.

This is catastrophic for two reasons. First, the glitch times overlap the very session windows the strategies target (the 03:00 London window and the 08:30/09:00 NYMEX window). Second, the ping-pong prints look exactly like "spread shocks," so unfiltered backtests manufacture fake fade signals — and, because the glitch mean-reverts mechanically, **fake edge**.

**Mitigation (`glitch_guard`):** the filter drops any session (`et_date`) where `|d_spread| > thr_d` ($/bbl) or `|div_ret| > thr_r` on any bar, with `thr_d = 0.45 × s` and `thr_r = 0.008 × s`, where `s` is the median bar spacing in hours (so the per-hour calibration is preserved on 1h bars and relaxes ~24× on 1d bars — see Section 7.6). The base thresholds sit well above genuine hourly spread moves (~$0.10–0.30/bbl typical) and well below the glitch magnitudes ($2.6–7.0/bbl).

**Causality caveat (important).** Calling this filter "causal" is only half true. The *predicate* uses completed bars, but the *action* drops the **entire session** — so a 09:00 ET entry decision depends on whether any bar later that day (e.g., 13:00) printed a glitch. For strategies whose holding window lies inside the session, this is a mild form of lookahead: sessions containing large in-hold moves are removed *after the fact*, which can selectively delete losing trades (a fade that keeps losing into a big spread move often coincides with the session being dropped). A strictly causal variant would evaluate the predicate only on bars up to the entry timestamp, or drop only the glitch *bars*. This is flagged again in Section 13; for the ETF strategies it is moot because `glitch_guard` no-ops on `AssetClass.ETF`.

**Lesson generalized:** for any relative-value backtest on a retail/vendor continuous feed, audit the *difference series* for bimodal jump distributions before trusting anything. A histogram of `d_spread` with mass at ±$5 is the smoking gun.

### 4.4 Artifact 3 — The illiquid 18:00 ET "daily open"

On **daily bars**, `Open` is stamped at the 18:00 ET Globex reopen — the thinly traded reopen of the CME trading day. At that hour, `BZ=F` volume is near zero and bid-ask bounce dominates pricing.

The audit caught this the hard way: a naive "fade the daily opening relative gap" backtest produced a spectacular result — t = +8.66, +$0.31/bbl — until the 1D open prices were matched against 5-minute bars. Entering at liquid evening hours (19:00–20:00 ET, after the reopen settles) flips the edge **negative** (−$0.16 to −$0.20/bbl). The apparent edge was entirely bid-ask bounce at an untradeable timestamp.

**Lesson encoded in the strategy set:** entries happen at liquid session opens — the 09:30 ET ETF auction, or the 09:00 ET NYMEX RTH open — never at the daily bar's `Open` field. For daily strategies, entry is taken at the next session's open *after* the signal bar closes, which on continuous futures data is still the 18:00 reopen price; the futures daily strategies therefore rely on `spr_open` differences rather than intraday microstructure, and their results are interpreted accordingly.

### 4.5 Session liquidity profile

Hourly-bar volumes (2024–2026 sample) quantify where the strategies may trade:

| ET hour | WTI contracts/hr (approx.) | Brent contracts/hr (approx.) | Tradability |
|---|---|---|---|
| 03:00 | low | low–moderate | Tradable; London fix flow |
| 08:00–09:00 | rising | rising | Tradable; pre-RTH |
| 09:00–10:00 | **~28–31k** | **~3.6–4.4k** | Peak RTH liquidity |
| 11:30 | moderate | moderate | ETF fade exit |
| 14:00 | moderate | moderate | `london_ny_drift` exit |
| 18:00 | near zero (BZ) | near zero | **Do not trade** |

The Brent leg is consistently ~7–8× thinner than WTI in the Yahoo feed. Note that NYMEX `BZ` and `CL` futures are both 1,000-barrel contracts, so the gap reflects *trading activity*, not contract size — which makes the liquidity asymmetry more, not less, important for execution cost.

### 4.6 Cost model

Costs are charged per round trip and are deliberately conservative:

- **ETF strategies:** 6 bps round trip across both legs (`default_cost = 0.0006` in log-return units ≈ 6 bps of notional). This covers two ETF spreads (USO + BNO) plus retail commissions.
- **Futures strategies:** $0.04/bbl round trip across both legs (`default_cost = 0.04` in $/bbl units) — roughly 1–2 ticks on each leg plus exchange fees, assuming spread-leg limit orders at mid.

These are *modeled* costs, not measured slippage. Section 11 discusses why live slippage will be worse, particularly on the Brent leg and on fast-moving open prints.

---

## 5. Methodology: pair construction, filters, and the backtesting engine

### 5.1 Alignment and derived columns

`align_pair(wti_df, brent_df)` performs an **inner join** on timestamp after suffixing OHLCV columns (`_wti`, `_br`). Inner join is correct: a bar is only usable if *both* legs printed. It then computes:

```
spread   = Close_br − Close_wti          # $/bbl level
 d_spread = spread.diff()                # $/bbl hourly/daily change
div_ret  = ret_br − ret_wti              # relative return difference
et_date, et_day, et_hour                # America/New_York session fields
```

Session fields are computed in `America/New_York` regardless of the storage timezone, so all strategy logic keys on ET hours consistently.

### 5.2 The filter chain

Every strategy receives `filters: List[RiskFilterPlugin]` and applies them to the aligned frame before generating trades, in configured order. The shipped filters:

| Filter | What it removes | Trigger |
|---|---|---|
| `roll_guard` | CL roll days 18–24, BZ roll days 28–3 (~35–45% of days) | `et_day` in configured windows; futures only |
| `glitch_guard` | `BZ=F` ping-pong sessions | `|d_spread| > $0.45·s` or `|div_ret| > 80bps·s` on any bar in session, `s` = median bar spacing in hours — **session-level, so non-causal w.r.t. intraday entries (see §4.3 caveat); futures only** |
| `holiday_guard` | NYSE/NYMEX full-holiday sessions | `et_date` in 2024–2027 holiday table |
| `vol_regime` (optional) | Dead low-volatility bars | 20-bar `d_spread` std < $0.03 |

Filter rejections are counted per filter name and reported in `BacktestSummary.filtered_counts`, so the audit trail shows *how much* data was removed and *why*. Two important scoping facts:

- **Roll and glitch guards apply only to `AssetClass.FUTURES`.** Both plugins early-return for ETF strategies, so the USO/BNO backtests effectively run unfiltered (the `paper_etf.json` config lists them, but they no-op). This is correct in spirit — the artifacts are properties of the continuous *futures* feed, not the ETFs — but it means ETF results carry no roll/glitch protection and inherit whatever the ETF feed itself contains.
- **Roll exclusion is large, not "a few percent."** The union of CL days 18–24 and BZ days 28→3 covers roughly **35–45% of calendar days**. Futures strategies therefore run on roughly 339 clean days in the recent window — consistent with the `london_ny_follow` correlation sample. Anyone quoting "the backtest" should state which universe and which filters were active.

### 5.3 Strategy interface

All strategies implement the `StrategyPlugin` ABC with two methods:

```python
generate_trades(aligned_df, filters, cfg, params, cost_override)
    -> (List[TradeRecord], Dict[str, int] rejected_counts)

latest_signal(aligned_df, filters, cfg, params)
    -> Optional[Signal]
```

The dual interface is the framework's core design decision: `generate_trades` powers the backtest; `latest_signal` powers live dispatch. Because both call the *same* code path — same filters, same parameters, same math — a signal that is not reproducible in production cannot exist in research. This "parity by construction" eliminates the most common live-trading failure mode: research/live divergence.

`TradeRecord` captures entry/exit timestamps, side, per-leg entry/exit prices, gross PnL, cost, net PnL, unit (`bps` for ETFs, `$` for futures), and free-form `metadata` (z-scores, theta, exit reasons). `Signal` captures the intended side, entry/exit labels, signal value vs. threshold, and symbol routing.

### 5.4 Metrics

`compute_summary()` derives, from the ordered trade list:

- **Win rate** = fraction of trades with `net_pnl > 0`.
- **Avg net / total net** = mean and sum of per-trade net PnL (in the strategy's unit).
- **Profit factor (PF)** = gross wins / |gross losses|; capped at 99 for degenerate all-win samples.
- **Sharpe** = `(mean_net / std_net) × sqrt(trades_per_year)` — a *per-trade* Sharpe annualized by observed trade frequency, not a daily-return Sharpe. `trades_per_year = n / years` where `years` is the span from the **first to the last trade entry** (floored at 0.25 years), *not* the full data window — so the same trade list can print different Sharpes on different cache snapshots if the first or last trigger moves. This matters for interpretation (see Sections 7.6 and 9).
- **Sortino** = same with downside deviation.
- **t-stat** = `mean_net / (std_net / sqrt(n))` — the classical per-trade significance test.
- **Max drawdown** = min of cumulative net PnL minus running max (in PnL units).
- **Yearly breakdown** = per-calendar-year trade count, win rate, avg, and total.

One subtlety: `trades_per_year` uses `span_days/365.25` with a floor of 0.25 years, so annualization on short samples is coarse. All headline metrics should be read alongside the raw trade counts.

### 5.5 Sweep engine

`wb_arb.engine.sweep.run_sweep()` evaluates a Cartesian product of parameter grids (`--grid '{"gap_thresh_bps":[40,60,80]}'`), ranks results by profit factor and Sharpe, and is the tool used to select the headline thresholds reported in Table 7.1. Sweep results are used for *sensitivity* analysis; the final reported thresholds were chosen on the full sample and should be re-validated out-of-sample before capital deployment (Section 13).

---

## 6. Strategy specifications

Each strategy below gives: economic hypothesis, universe, exact rules, parameters, exit, and cost. Signals are computed on completed bars; note, however, that entries are assumed filled **at the open of the bar that defines the signal** — a print-realism concern analyzed in Section 7.4(iii) and §13.6. All sessions are ET.

### 6.1 `etf_open_fade` — the 09:30 ET opening-gap fade

**Universe:** USO (WTI ETF) vs BNO (Brent ETF), 1h bars. **Hypothesis:** overnight information gaps the two ETFs differently; the relative gap partially reverts during the first two U.S. hours.

**Construction.** For each ET session `d`, take the day's hourly bars. Define:

```
gap_d = ln(O_BNO,d / C_BNO,d−1) − ln(O_USO,d / C_USO,d−1)     [log relative gap]
ret_d = ln(X_BNO / O_BNO) − ln(X_USO / O_USO)                [intraday relative return]
```

where `O` is the session's first bar open (≈09:30 ET auction region on the 1h series), `C_{d−1}` the prior session's last close, and `X` the price at the exit bar (default `exit_bar_offset = 1`, i.e., the close of the 10:30–11:30 ET bar ≈ 11:30 ET).

**Rules.** If `|gap_d| > gap_thresh_bps` (default **60 bps**), take the opposite side: `gap > 0` → short BNO / long USO (`Side.SHORT_SPREAD`); `gap < 0` → long BNO / short USO. Hold from open to the exit bar; no stop.

**PnL.** `gross = −sign(gap) × ret_d` in log-return units; `net = gross − 0.0006` (6 bps).

**Parameters:** `gap_thresh_bps ∈ {50, 60}` reported; `exit_bar_offset = 1`.

### 6.2 `etf_daily_open_fade` — daily variant

Same hypothesis at daily frequency over ~16 years (601 trades at 60 bps). `gap` is the daily open-to-prior-close relative log gap; `intra` is the same-day open-to-close relative log return; enter at the daily open, exit at the same day's close. Result: PF 1.21, Sharpe 0.33, total +41.1% cumulative net over the sample — positive but with a −38.2% max drawdown, i.e., the daily version is a much weaker, regime-exposed variant. The 1h version dominates because it exits before the afternoon's macro noise.

### 6.3 `ou_spread_revert` — causal OU mean reversion

**Universe:** USO/BNO daily, log spread `s_t = ln BNO_t − ln USO_t`. **Hypothesis:** when the spread is temporarily extreme *and* the trailing data supports mean reversion, fade it.

**Estimation (strictly causal, per completed bar `t`):** over a rolling `ou_window = 126` days, regress `Δs_t` on `s_{t−1}`:

```
θ_t = −cov(s_{t−1}, Δs_t) / var(s_{t−1})          # mean-reversion speed
μ_t = x̄ − ȳ/slope                                 # long-run mean
half_life_t = ln 2 / θ_t    (only if θ_t > 0)
σ_t = std(s) over z_window = 60 days
z_t = (s_t − μ_t) / σ_t
```

**Validity gate:** trade only if `θ_t ≥ min_theta = 0.01`, `half_life ≤ 60` days, and `z` finite — i.e., the window must actually look mean-reverting, not a random walk.

**Entry:** at next session open after a completed bar with `|z| ≥ entry_z = 2.0`, faded. Optional `confirm_reversion` (default on) requires the z-score to have already ticked back toward zero versus the prior bar — avoiding catching a still-running move.

**Exit:** first next-open where `z` crosses `exit_z = 0.0` (the estimated mean), or `max_hold_days = 10`, whichever first; residual positions close at end of data.

### 6.4 `etf_spread_revert` — 60-day z-score fade

Simpler daily variant: `spr_ret_t = Δ(ln BNO − ln USO)`; `spr_z_t = spr_ret_t / std(spr_ret, 60d).shift(1)` — note the `.shift(1)` making the denominator strictly pre-sample (no lookahead). If yesterday's `|spr_z| > z_thresh = 2.0`, fade today's open→close. The shift(1) detail is a subtle but important causality guard worth highlighting: the z-score's denominator uses only returns *before* the current bar.

### 6.5 `futures_daily_spread_revert` — futures level z-score

**Universe:** CL/BZ daily, dollar spread `S_t = Close_BZ − Close_CL`. **Hypothesis:** extreme deviations of the spread *level* from its 180-day mean revert over ~10 days.

`spr_z` = rolling 180-day z-score of `S` (min 90 obs). Signal on day `t−1`'s close; enter at day `t`'s open spread `spr_open`; exit at the earlier of `t + hold_days − 1` filtered bars (`hold_days = 10`) or `max_hold_calendar_days = 21` calendar days — the calendar cap exists because a hold counted in filtered bars is not a time-stop (Section 7.6). Cost $0.04/bbl. Each emitted trade is flagged `spans_roll_window` when its hold crosses a contract-roll window.

**Expected weakness (confirmed in spirit by Section 8):** the Brent–WTI *level* trends structurally (Section 2.1), so a long-window level z-score mostly measures regime, not dislocation.

### 6.6 `london_open_fade` — the 03:00 ET London shock fade

**Universe:** CL/BZ 1h futures. **Hypothesis:** the first London-hours bar (03:00 ET) occasionally prints a spread shock (`|d_spread|` between `min_shock = $0.12` and `max_shock = $0.45`/bbl) that partially reverts over the next two hours.

**Rules:** on bars with `et_hour == 3`, require contiguous hourly spacing (`t_diff == 2` horizon check), volume above `min_wti_volume = 100` / `min_brent_volume = 50` on both entry and exit bars, and shock size in the band. Enter at that bar's close (≈04:00 ET), exit 2 bars later (≈06:00 ET). Fade direction: opposite the shock sign.

The **upper bound `max_shock = $0.45` is deliberate** — it coincides with `glitch_guard`'s ceiling; shocks above it are treated as data artifacts or genuine repricing, not fades. Only 17 trades result — the strategy is rare by construction, which is why its PF 2.74 carries wide error bars.

### 6.7 `london_ny_drift` — the London→New York drift fade

**Universe:** CL/BZ 1h futures. **Hypothesis:** the spread's move during European hours (03:00→09:00 ET, measured as `drift = S_09:00 − S_03:00` where `S_h = Open_BZ − Open_CL` at hour `h`) partially reverts during U.S. hours.

**Rules:** for each ET session with valid 03:00, 09:00, and 14:00 ET hourly bars and Brent volume above threshold at entry/exit hours: if `|drift| > drift_thresh = $0.25/bbl`, enter at the 09:00 ET bar open in the fade direction, exit at the 14:00 ET bar close. PnL = `−sign(drift) × (S_14:00 − S_09:00)` minus $0.04.

This is the cleanest *futures* expression of the session hypothesis and, on the current cache, produces 22 trades, PF 4.47, Sharpe 1.83, t = 2.51 — the only strategy in Table 7.1 that nominally clears the |t| > 2 convention, on the smallest futures sample (Section 7.6 discusses why this needs heavy discounting).

### 6.8 `london_ny_follow` — the momentum control

Identical mechanics to `london_ny_drift` but `direction = +sign(drift)` — trade *with* the London drift. Its purpose is falsification: if the fade's edge were a sign/data artifact, the mirror would show symmetric profitability. On the identical 22-trade sample it returns **PF ≈ 0.15, mean −$0.305/bbl, t ≈ −3.4** — deeply negative, as momentum continuation should be if the fade captures real reversion.

Two honest qualifications on what this control does and does not show. First, the mirror is *not* independent evidence: its per-trade net is `−(fade net) − 2·cost`, so its t-statistic is a deterministic function of the fade's — a mirror can never corroborate magnitude, only the sign of the cross-session correlation. Second, the −0.19 drift/NY-move correlation quoted in Section 7.4 is computed on a different (daily, ~339 clean-day) sample and is descriptive context, not the control itself. A genuinely independent falsification still requires a *placebo* — e.g., shifted-day entries, randomized drift signs, or the lagged-entry test of Section 15 — which remains future work.

---

## 7. Results

All results below are **net of the stated cost model**, on the public Yahoo cache. Filter scoping matters: the futures strategies run after `roll_guard` + `glitch_guard` + `holiday_guard` (per config); the ETF strategies run with **no effective data filters** because `roll_guard` and `glitch_guard` no-op on `AssetClass.ETF` (§5.2). Reproduction commands are in Appendix E.

### 7.1 Headline table

**Table 7.1 — All strategies, reproduced on the current `data/crude/` cache (through 2026-12).** These are the authoritative numbers for this paper; an earlier snapshot produced somewhat different figures, and the differences are discussed in Section 7.6.

| Strategy (config) | Trades | Win rate | Avg net | Total net | PF | Sharpe | t-stat | Max DD |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `etf_open_fade` 1h, gap>60bps → 11:30 ET (`paper_etf.json`) | 46 | 65.2% | +12.2 bps | +5.6% | 2.02 | 1.33 | 1.82 | −1.6% |
| `etf_open_fade` 1h, gap>50bps → 11:30 ET | 63 | 61.9% | +10.0 bps | +6.3% | 1.85 | 1.11 | 1.84 | −1.5% |
| `london_ny_drift` fade 03→09 ET drift @ 09→14 ET | 22 | 72.7% | +$0.225/bbl | +$4.96 | 4.47 | 1.83 | 2.51 | −$0.95 |
| `london_open_fade` 03:00 ET shock → +2h | 17 | 64.7% | +$0.069/bbl | +$1.18 | 2.74 | 1.11 | 1.51 | −$0.27 |
| `etf_daily_open_fade` 1d, gap>60bps → close | 601 | 51.6% | +6.8 bps | +41.1% | 1.21 | 0.33 | 1.34 | −38.2% |
| `etf_spread_revert` 60d z-score fade | 259 | 50.6% | +6.6 bps | +17.1% | 1.27 | 0.28 | 1.12 | −9.3% |
| `ou_spread_revert` causal OU | 48 | 29.2% | −118 bps | −56.7% | 0.23 | −0.50 | −1.98 | −55.5% |
| `futures_daily_spread_revert` **unguarded** (holiday only) | 695 | 59.7% | +$0.917/bbl | +$637.6 | 2.67 | 1.75 | **7.59** | −$92.5 |
| `futures_daily_spread_revert` **filtered** (roll+glitch+holiday on signal bars; holds still cross roll windows) | 403 | 60.5% | +$0.768/bbl | +$309.4 | 1.90 | 1.04 | n/a † | −$93.4 |

Units: ETF strategies in bps of pair notional; futures strategies in $/bbl per spread unit (1 unit = 1 bbl each leg; a CL+BZ spread position at 1 contract/leg moves $1,000 per $1/bbl). The unguarded `futures_daily_spread_revert` row is shown *only* to demonstrate the roll-artifact effect quantified in Section 8 — it is not a tradable result. † The filtered row's t-stat is reported as n/a: its holds overlap heavily and 373/403 cross roll windows, so the nominal t (≈4.4) treats dependent, artifact-contaminated trades as independent and is not meaningful (Section 7.6). Even setting inference aside, the 30 roll-clean holds (PF 0.66, t = −0.64) are too few to distinguish "no edge" from the full-sample mean — they show no detectable edge, not proof of a negative one. Neither futures-daily row should be read as evidence of edge.

### 7.2 Reading the numbers

**The 09:30 ET ETF fade is the most robust-looking result — with caveats.** Two thresholds (50 and 60 bps) give consistent PF ~1.85–2.02, t ~1.82–1.84, positive total returns, and shallow drawdowns (−1.5%). Important precision on the PnL columns: the table's "Avg net" is **net of the 6 bps cost**, so gross expectancy is roughly **16–18 bps** per trade — about 2.7–3.0× the modeled cost, not the "1.5–2×" a careless reading of net-vs-cost would suggest. The 60 bps threshold is more selective (46 vs 63 trades) with higher per-trade net expectancy (+12.2 vs +10.0 bps); note the two samples are **nested** (the 50 bps set contains the 60 bps trades plus 17 marginal ones averaging only ~+4 bps net — (63×10.0 − 46×12.2)/17 ≈ +4.1 bps), so they are not independent confirmations. Win rates of ~62–65% at Sharpe ~1.1–1.3 is the classic signature of a small, frequent, cost-sensitive edge — and equally of a noise process with a mild positive tilt.

**The London strategies are promising but thin.** `london_ny_drift` (22 trades, t = 2.51) is the only row clearing the ~2.0 convention, but on the smallest sample — 18 of its 22 trades are from 2026 — and `london_open_fade` (17 trades, t = 1.51) is weaker still; one or two outlier trades swing either PF materially.

**The daily variants are weaker, and the futures level result needs an asterisk.** `etf_daily_open_fade` shows the danger of long holding periods: +41% cumulative sounds good until the −38.2% max drawdown reveals the equity curve is dominated by a few bad regimes (Sharpe 0.33, t = 1.34). `ou_spread_revert` is unambiguously negative (PF 0.23, t = −1.98). `etf_spread_revert` is barely positive (PF 1.27, t = 1.12). The filtered `futures_daily_spread_revert` is the cautionary case: PF 1.90 over 403 trades — nominally the flashiest row — yet 373/403 of its holds cross roll windows, its t-stat is not meaningful under that overlap (n/a in Table 7.1), and the 30 roll-clean holds show no detectable edge (PF 0.66, t = −0.64, underpowered). The apparent profit cannot be separated from the artifact with the data available (Section 7.6).

### 7.3 Regime clustering — the 2026 problem

A crucial audit finding: **53 of the 63 `etf_open_fade` triggers at the 50 bps threshold cluster in 2026** (42 of 46 at the 60 bps threshold), a period of elevated crude volatility. The strategy's full-sample statistics are therefore substantially a statement about one regime. The framework exposes this via `wb-arb sweep` and yearly attribution, but the paper-level conclusion stands: the edge is regime-dependent, and position sizing should track the vol regime (`vol_regime` filter exists for exactly this reason).

### 7.4 Controls

| Control | Result | Interpretation |
|---|---|---|
| `london_ny_follow` (momentum mirror, identical 22 trades) | mean −$0.305/bbl, PF ≈ 0.15, t ≈ −3.4 | Rules out a sign error; **but carries no independent information — see below** |
| Daily open gap on 1D bars (naive) | t = +8.66, +$0.31/bbl | **Artifact** — vanishes (−$0.16 to −$0.20) at liquid hours |
| 24h rolling spread z-score fades at session opens | PF 0.22–0.91 | Level reversion fails; spread trends |
| First 5m/15m shock fades | PF 0.93–1.00 | Too noisy after costs |
| Hold USO/BNO to 16:00 ET | edge decays +14.8 → +8.0 bps | Reversion completes in first ~2h |

**Caveats on the control.** Three qualifications matter. (i) *The mirror is deterministic, not independent:* because `london_ny_follow` trades the identical 22 entries with `direction = +sign(drift)`, its per-trade net is `−(fade net) − 2·cost` exactly — its t = −3.4 is arithmetic, not corroboration, and its PF ≈ 0.15 is just the fade's PF reflected through the cost wedge. What it does establish is that the fade's sign is not a data/labeling artifact: had the drift sign been inverted in the pipeline, the "fade" would have been the loser. What it cannot do is distinguish genuine reversion from an untradeable-print artifact, because bid-ask bounce at the entry print penalizes *both* directions. A real placebo — shifted-day entries, randomized drift signs, or the lagged-entry test — is needed and is listed as future work. (ii) *Bid-ask bounce also makes the mirror lose:* microstructure noise at the entry print penalizes both directions symmetrically, so the control falsifies a sign/data error but cannot by itself prove tradeable edge. (iii) *Entry-print overlap:* both `london_ny_drift` and `etf_open_fade` compute their signal and their fill price from the **same opening print** (`S09`, `O`). Noise in that print enters the signal and the subsequent return with opposite signs, and thresholding on |signal| preferentially selects the noisiest prints — mechanically inducing a negative signal–return correlation even with no real edge. This is the same failure mode as Artifact 3 (the illiquid 18:00 open) at smaller scale. The decisive test — lag the entry by one bar or compare the 09:30 print against the 09:35 price on the ~60 days of 5-minute data — has not yet been run and is listed as future work.

The naive-daily-open row in the table above remains the single most instructive artifact result: a t-stat of +8.66 would headline any uncritical backtest, yet matching the entry timestamp against 5-minute bars revealed it was bid-ask bounce at an untradeable price — the apparent edge flipped to −$0.16 to −$0.20/bbl at liquid hours. One scoping note: that intraday check can only use the ~2-year 5-minute history, so it is evidence about *recent* microstructure applied to a ~19-year daily backtest — suggestive, not airtight.

### 7.5 What the numbers imply economically

Per-trade net expectancy of ~10–12 bps on the ETF fade over a ~2.9-year hourly sample implies ~16–22 triggers/year *on average* — but the yearly breakdown (Section 7.6) shows this is misleading: essentially all triggers cluster in 2025–2026 (~40–50/year in 2026, ~1–4/year before), so the realistic description is "rare outside volatile regimes." All of this is *if* the per-trade edge survives realistic fills, which Section 13 argues is unproven. Futures versions show higher per-trade $ expectancy but fewer trades and wider cost uncertainty (at a $0.10/bbl stress cost, `london_ny_drift` nets ≈ $0.17/trade, t ≈ 1.8, and `london_open_fade` ≈ $0.009, t ≈ 0.2 — the latter effectively zero). The strategy family is best understood as a **candidate liquidity-provision trade**: it would earn the spread between stale overnight relative pricing and the post-open equilibrium *if* entries are fillable near the signal print — a hypothesis the entry-lag test must confirm.

---

### 7.6 Reproduction, snapshot drift, and caveats on the headline numbers

Table 7.1 is the reproduced output of the commands in Appendix E on the current `data/crude/` cache (through 2026-12-01). An earlier revision of this paper quoted a previous snapshot; the differences are small for most strategies but material for `london_ny_drift` (44 → 22 trades) and worth documenting because they reveal how fragile small-sample results are.

**Config check on `london_ny_drift`.** The reproduced row was generated under `configs/live_futures.json`, while Appendix E's command uses `configs/default.json`. We verified the two are *equivalent for this strategy*: both resolve to `drift_thresh = 0.25`, hours 3/9/14, and the same `roll_guard` + `glitch_guard` + `holiday_guard` filter set (`default.json`'s `run.params` contains only `etf_open_fade` keys, which `london_ny_drift` ignores). Running the strategy under both configs on the current cache produces byte-identical trade lists (22 trades, t = 2.51).

The earlier 44-trade figure is **not** explained by configuration, filters, or volume minimums — we tested each on the current cache (all give the identical 22 trades), and `london_open_fade` on the same hourly data and guards produced an identical 17-trade list across snapshots, which rules out a sliding data window or changed session drops. The count is highly sensitive to `drift_thresh` on the current cache:

| `drift_thresh` | trades | win rate | avg net ($/bbl) | PF | t |
|---:|---:|---:|---:|---:|---:|
| 0.15 | 52 | 51.9% | +0.059 | 1.49 | 1.05 |
| 0.17 | 46 | 54.3% | +0.062 | 1.56 | 1.09 |
| 0.19 | 40 | 55.0% | +0.079 | 1.69 | 1.21 |
| **0.25** | **22** | **72.7%** | **+0.225** | **4.47** | **2.51** |

The reported t = 2.51 sits at the top of this sweep-selected grid — the threshold was chosen ex post, and these four grid points should be counted as additional trials in the multiple-testing discussion below. One nuance worth noting: lowering the threshold from 0.25 to 0.15 adds 30 trades averaging ≈ −$0.06/bbl each ((52×0.059 − 22×0.225)/30), i.e., the edge is concentrated in the largest drifts — consistent with a real signal, and equally consistent with a selected extreme. The earlier 44-trade numbers are **not reproducible** on the current cache under any tested configuration and are retracted; without the old snapshot or trade list we cannot determine which code state or data produced them.

**Multiple-testing context for t = 2.51.** On 21 degrees of freedom, t = 2.51 corresponds to a one-sided p ≈ 0.010 (two-sided ≈ 0.021). But this is the maximum of at least ~8–10 strategy variants (more counting sweep grid points) selected ex post: the probability that pure noise produces a best-of that family at least this extreme is roughly **10–20%**. t = 2.51 should therefore be read as "interesting," not "significant."

**Snapshot instability in `etf_open_fade`.** The 60 bps variant printed 47 trades on the earliest snapshot and 46 on the current one. We diffed the preserved December 2 trade log (`outputs/etf_trades.csv`) against a fresh run: all 46 trades are identical in entry date and PnL, so the set has been stable since at least December 2 — the lost trade dates to the earlier snapshot transition. All trade lists quoted in this paper are now archived under `paper/results/` together with `MANIFEST.txt` (SHA-256 hashes of every input CSV and the git revision), so future snapshot diffs are exact rather than inferential.

**A fourth artifact found while auditing this row: `glitch_guard` was miscalibrated on daily bars.** Its $0.45/bbl threshold is per-*hour* (Section 4.3), but on 1d bars `d_spread` is a full-day move — so the guard was deleting genuine macro sessions. In mid-2011, during the Brent–WTI spread blowout (daily spread moves of $0.5–2.3/bbl), it removed ~70% of all sessions, stretching "10-bar" holds to 164 calendar days. We fixed the filter to scale thresholds by median bar spacing (a linear-in-time approximation — adequate here because the artifact was documented on intraday bars and daily `d_spread` moves are an order of magnitude larger); on daily bars it now rejects essentially nothing (`glitch_day_bars: 0`), which is correct — the ping-pong artifact was documented on 5m/1h bars only. The corrected filtered run produces **403 trades, PF 1.90** — more trades and a higher nominal t than before, which is exactly why the next check matters.

**Overlapping holds *and* roll-crossing in `futures_daily_spread_revert`.** Two caveats remain. First, the strategy emits a trade on *every* bar whose prior close has |z| > 1.75 with a fixed hold and no position check, so consecutive signals produce heavily overlapping positions; we therefore report the t-stat as n/a rather than the nominal ≈4.4, which treats these dependent trades as independent. We also added a `max_hold_calendar_days = 21` cap, since a hold counted in filtered bars is not a time-stop (post-fix holds now span ≤21 calendar days, median ~20). Second — and decisive for interpretation — **373 of 403 holds still cross at least one roll window**: `roll_guard` deletes roll-window *bars*, but the filtered spread series still stitches across the gap, so the $3–14/bbl contract-jump sits inside nearly every trade's entry→exit PnL. The 30 holds that do *not* cross a roll window earn mean −$0.29/bbl, PF 0.66, t = −0.64 — but with n = 30 (rough 95% CI on the mean ≈ −$1.18 to +$0.60) this is consistent with both zero and the full-sample +$0.77 mean, and roll-free holds are selected by calendar position, confounding roll exposure with time of month. The honest statement is that the roll-clean subset **shows no detectable edge and is underpowered** — not that it proves the profit is "the artifact." The decisive test is to back-adjust the spread across roll boundaries (or build it from explicit contract months) and decompose crossing trades' PnL into the jump across the deleted window; until then this row is kept in Table 7.1 as a demonstration that signal-bar filtering is insufficient for multi-day holds, not as evidence of edge. The strategy flags `spans_roll_window` per trade in its metadata.

**Yearly attribution — the clustering is now fully visible:**

| Strategy | Pre-2026 trades | 2026 trades |
|---|---:|---:|
| `etf_open_fade` 60bps | 4 (all 2025, +0.5% total) | 42 (+5.1%) |
| `etf_open_fade` 50bps | 10 (2024–25, +1.1%) | 53 (+5.2%) |
| `london_ny_drift` | 4 (2024–25, +$0.47) | 18 (+$4.49) |
| `london_open_fade` | 1 (2025, −$0.01) | 16 (+$1.19) |
| `etf_daily_open_fade` | ~540 across 2010–2025 | 44 |
| `futures_daily_spread_revert` (filtered) | 367 across 2008–2025 (+$191.1) | 36 (+$118.3) |

Three results demand comment:

1. **The hourly strategies are essentially a 2025–2026 phenomenon.** For `etf_open_fade` 60bps, only 4 trades occurred before 2026 (all in 2025, total +0.5%), versus 42 in 2026 (+5.1%). For `london_ny_drift`, 4 pre-2026 trades earned +$0.47 versus +$4.49 in 2026. The "edge" is overwhelmingly a single-regime observation; the pre-2026 evidence is a handful of trades that neither confirm nor deny it.
2. **`futures_daily_spread_revert` is the audit's best demonstration.** With only `holiday_guard` (no roll/glitch guards), it reports PF 2.67, **t = 7.59** over 695 trades — a spectacular result produced substantially by roll-window spread stitches. Adding `roll_guard`+`glitch_guard` leaves 403 trades, PF 1.90 — but as shown above, 373 of those holds still cross roll windows in calendar time and the 30 roll-clean holds are too few to establish anything (PF 0.66, t = −0.64, underpowered). Both rows are artifacts or unresolvable: the first because signal bars sit inside stitch jumps, the second because the jumps sit inside the holds. The honest bottom line for level reversion is unchanged: weak, slow, regime-exposed, and unguarded versions are dominated by artifacts.
3. **`ou_spread_revert` is unambiguously negative** (PF 0.23, t = −1.98, avg −118 bps/trade): the OU gate did not rescue the daily ETF level trade. An earlier draft of this table showed −11.8 bps, which was a unit error — the correct per-trade average is ≈ −1.18% (−118 bps), consistent with the −56.7% total over 48 trades.

---

## 8. Negative results: what does not work, and why that is informative

The study's failures are as instructive as its successes. Each was investigated rather than discarded, and each teaches a transferable lesson.

### 8.1 Fading the spread *level* is weak and regime-dependent — not uniformly dead

Rolling z-score fades of the spread level mostly lose money or barely survive costs: the 24h rolling z-score at session opens produced PF 0.22–0.91, `ou_spread_revert` on the ETF pair is now clearly negative (PF 0.23, t = −1.98, Section 7.6), and `etf_spread_revert` is barely positive (PF 1.27, t = 1.12). The reason is structural: the Brent–WTI spread is **not stationary** — its equilibrium is set by pipeline capacity, export economics, sanctions regimes, and freight premia, so a level z-score conflates "temporarily dislocated" with "structurally repriced."

One nuance the reproduction surfaced (Section 7.6): even after fixing a `glitch_guard` miscalibration on daily bars and adding a calendar-time hold cap, the roll/glitch-*filtered* daily futures level strategy (`futures_daily_spread_revert`) still prints PF 1.90 over 403 trades — though its holds overlap, ~93% cross roll windows, its t-stat is not meaningful (n/a), and the small roll-clean subset shows no detectable edge. So the correct claim is narrower than "level reversion fails": **level reversion is weak, slow, and regime-exposed compared with the session-window trades, and unguarded versions are dominated by roll artifacts.**

This is the same lesson the companion state-space research (Section 14) formalizes: one must separate the *transient* component from the *moving equilibrium* before mean-reverting anything. The session-window strategies survive precisely because they trade *changes* (`d_spread`, `drift`, `gap`) over hours, not *levels* over months.

### 8.2 Sub-hourly fades are noise after costs

First-5-minute and first-15-minute shock fades produce PF 0.93–1.00 — statistically indistinguishable from zero after the 6–40 bps cost hurdle. At those horizons, the spread's bid-ask bounce and the legs' asynchronous quote updates dominate any genuine reversion. The edge requires either (a) the auction's information asymmetry resolution (09:30 ET, where the *relative* gap is the signal) or (b) a multi-hour session drift (03:00→09:00→14:00), not raw tick-level dislocations.

### 8.3 Holding to the close destroys the edge

For `etf_open_fade`, the 09:30 gap reversion is essentially complete within two hours: gross edge at gap>50bps is **+14.8 bps by 11:30 ET** but decays to **+8.0 bps by the 16:00 close**. Holding USO/BNO to the equity close gives back over 40% of the edge to afternoon macro noise (EIA prints at 10:30 already passed, but equity-driven risk flows continue). This decay curve is the empirical justification for the hard 11:30 ET exit — exits are not arbitrary; they are where the measured edge ends.

### 8.4 The daily-open artifact (revisited)

Section 4.4 documented the illiquid 18:00 ET open producing a fake t = +8.66. The deeper lesson: **entry timestamp realism is a first-order backtest input**, not a detail. On continuous futures data, "the daily open" is not a price anyone can trade; on ETF data, the 09:30 auction is real but its fill assumptions need scrutiny. Any backtest that cannot state *exactly when and at what price* the position was entered is not a backtest — it is a hypothesis.

---

## 9. Statistical interpretation: significance, sample size, and multiple testing

### 9.1 The t-statistics are suggestive, not conclusive

On the reproduced numbers (Table 7.1, Section 7.6), t-stats are 1.12–1.34 for the daily ETF variants (−1.98 for `ou_spread_revert`), 1.82–1.84 for the hourly ETF fades, 2.51 for `london_ny_drift` (22 trades — the only hourly strategy clearing the ~2.0 convention, on the smallest futures sample), 1.51 for `london_open_fade`, and the filtered daily futures strategy (whose t-stat is not meaningful under overlapping, roll-crossing holds — reported as n/a, Section 7.6). Under a classical normal approximation, |t| ≈ 1.65 is the 10% two-sided threshold and 1.96 the 5% threshold. Even granting `london_ny_drift`'s t = 2.51 at face value, it rests on 22 trades of which 18 are from a single year — the effective independent evidence is far thinner than the t-stat suggests — and as Section 7.6 shows, a best-of-~10-variants noise maximum reaches |t| ≈ 2.5 roughly 10–20% of the time by chance alone. This is the honest statistical state of the evidence, and it should be stated plainly. A 95% confidence interval on the 60 bps ETF mean (≈ +12 bps net, s.e. ≈ 6.7 bps) spans roughly −1 to +25 bps — the data cannot exclude zero.

Four further qualifications:

1. **The reported Sharpe is not independent evidence.** With per-trade metrics, `Sharpe = t / sqrt(years)` identically — the headline Sharpes (~1.1–1.8 for the session strategies) are just the t-stats restated, not corroboration. The annualization span is the *first-to-last-trade* window (e.g., ~1.9 years for `london_open_fade`'s 17 trades), not the ~2.4-year data window. Note that `london_open_fade`'s Sharpe printed 0.97 on the earlier snapshot and 1.11 now *with an identical trade list* — which is impossible under a fixed metric, so the earlier figure must have come from a different code state or trade set; the discrepancy is itself evidence that snapshot-level numbers should not be compared across revisions. Quote t-stats and archived trade lists (`paper/results/`), not bare Sharpes, for this reason.
2. **The threshold "agreement" is not independent.** The 50 and 60 bps samples are nested; the 17 extra trades average only ~+4 bps net. What agrees across specifications is the *sign*, not two separate confirmations.
3. **The controls are suggestive, not decisive.** The `london_ny_follow` mirror's t = −3.4 is significant against "no directional effect," but it runs on the identical trades as the fade — its magnitude is arithmetic (`−(fade net) − 2·cost`), not independent confirmation (Section 7.4).
4. **The sign is economically motivated.** Unlike a purely data-mined anomaly, the fade direction follows from a stated microstructure mechanism, which lowers — but does not eliminate — the multiple-testing prior.

### 9.2 Sample sizes and the clustering problem

Hourly-session trade counts of 17–63 are small, and the hourly samples span only ~2.4–2.9 years. Worse, the ETF trades cluster in time (53/63 in 2026 at the 50 bps threshold), so the *effective* independent sample is smaller than the count suggests — clustered trades share regime shocks. Implied frequency is ~16–22 triggers/year *on average* — but per Section 7.6's yearly breakdown this is entirely a 2025–2026 phenomenon (~40–50/year in 2026 vs ~1–4/year earlier). The daily variants' 259–601 trades (and the filtered futures strategy's 403 overlapping, roll-crossing "trades") are the only long-history evidence, and they show the weakest risk-adjusted results (t = 1.12–1.34 for the ETF dailies; the futures daily t is n/a because its overlapping, roll-crossing holds make inference meaningless — its roll-clean subset shows no detectable edge).

The honest summary: the evidence is **consistent with** a small positive cross-session effect but does not establish one at conventional significance, and no true out-of-sample test has been run. The right posture is exploratory: treat every reported figure as in-sample, forward-validate via `wb-arb paper` before any capital conclusion.

### 9.3 Per-trade Sharpe vs. portfolio Sharpe

The reported Sharpe ratios are **per-trade**, annualized by observed trade frequency over the first-to-last-trade span — not daily-marked portfolio Sharpes — and as noted in Section 9.1 they are algebraically `t/√years`, i.e., the same information as the t-statistic, not independent confirmation. A strategy triggering 63 times over a ~2.9-year hourly window has `trades_per_year ≈ 22`, concentrated in volatile stretches (and `london_open_fade`'s 17 trades span only ~1.9 years, so its Sharpe is annualized over that shorter window). For portfolio construction, one must additionally model the correlation of the ETF fade with equity beta (USO/BNO have equity-like session exposure at the 09:30 open) and with crude outright direction — the *spread* position is market-neutral to first order but not to crash/gap risk in one leg.

---

## 10. Regime dependence and the 2026 clustering problem

### 10.1 What the clustering means

The 1h `etf_open_fade` results are dominated by 2026. Two interpretations compete:

- **Bullish:** high crude volatility is exactly when opening gaps are large enough to exceed the 50–60 bps threshold; the strategy is *designed* to be selective, so clustering in volatile regimes is the mechanism working, not a flaw.
- **Bearish:** the full-sample statistics may not generalize to quiet regimes where few triggers fire, and the "edge" could partly reflect 2026-specific microstructure (e.g., elevated retail ETF flow).

The framework's answer is to expose, not hide, this: `yearly_breakdown` in every summary shows per-year trade counts and PnL, and `vol_regime` filtering lets a deployment gate trades on realized spread volatility. A live deployment would sensibly size by `d_spread` trailing volatility rather than trade fixed size.

### 10.2 Volatility regime as a feature

`vol_regime` (20-bar `d_spread` std ≥ $0.03) exists precisely because the strategies need *some* dislocation to fade. In dead regimes the thresholds simply don't trigger — which is the desired behavior. The clustering is therefore partly mechanical: the threshold-crossing count is proportional to vol.

### 10.3 Structural breaks

The deepest regime risk is a permanent shift in the Brent–WTI equilibrium (a new sanctions regime, a pipeline expansion, an export-policy change). Session-window fades are *locally* insulated — they trade changes over hours, so a level shift doesn't directly create a signal — but a regime shift can change the *dynamics* of the session reversion itself (e.g., if the two legs decouple). The 180-day level strategies are far more exposed; their poor showing partly reflects exactly this.

---

## 11. Execution architecture: from signal to order

### 11.1 Plugin architecture

The framework (`src/wb_arb/`) is organized as a registry of plugins:

```
wb_arbs/
  cli.py               # `wb-arb` typer CLI
  config.py            # pydantic AppConfig (JSON-loadable)
  models.py            # Signal, OrderIntent, TradeRecord, metrics
  engine/
    backtester.py      # run_backtest(): data -> filters -> strategy -> metrics
    runner.py          # evaluate_latest_signal() / evaluate_and_execute()
    metrics.py         # Sharpe/Sortino/PF/drawdown/yearly attribution
    sweep.py           # run_sweep(): param grid search
  plugins/
    base.py            # DataProvider / Strategy / RiskFilter / Execution ABCs
    data/              # csv, yfinance, ibkr providers
    strategies/        # the 8 strategies of Section 6
    filters/           # roll_guard, glitch_guard, holiday_guard, vol_regime
    execution/         # paper_sim (JSONL ledger), ibkr (dry-run + live skeleton)
configs/               # default.json, paper_etf.json, live_futures.json, futures_daily_spread_revert.json
tests/                 # pytest suite + CI (.github/workflows/tests.yml)
```

Everything registers through `wb_arb.plugins.registry`; built-ins self-register on import; users extend via `extra_plugins` paths or the `wb_arb.plugins` entry-point group. This is deliberate: the same registry serves research (`wb-arb backtest`), live signal generation (`wb-arb signal`), paper dispatch (`wb-arb paper`), and order routing (`ibkr` executor).

### 11.2 Execution parity

The IBKR executor (`ibkr_executor.py`, built on `ib_async`) consumes `Signal`/`OrderIntent` objects produced by the *same* `latest_signal()` code path used in research. `ibkr.dry_run` defaults to `true`: it builds and prints the exact orders without connecting to TWS/Gateway. Live orders require `dry_run: false`, a running TWS/Gateway (port 7497 paper / 7496 live / 4002 gateway paper), and `ib_async` installed. `flatten` requires `--live` or `dry_run: false` **plus** a `--yes` confirmation — a deliberate two-key safety on the destructive path.

For futures, `IBKRConfig` specifies `min_dte_days = 7` (never trade the front contract inside its expiry week) and explicit front-month symbols (e.g., CLZ6 vs BZZ6) rather than continuous tickers — the paper's verdict explicitly warns that live futures execution must use real contract months.

### 11.3 Paper simulation

`paper_sim` writes every dispatched intent to a JSONL ledger — the bridge between "signal generated" and "fill assumed." It is the recommended intermediate step before any live capital: run `wb-arb paper -c configs/paper_etf.json` daily and compare ledger fills against the backtest's assumed fills. Divergence here is the earliest warning of execution-cost underestimation.

### 11.4 Why parity matters for this strategy family

Session-window fades are *precisely* the strategies most vulnerable to execution divergence: the edge lives in the first minutes of a session, fills at the open are uncertain, and the two legs must be executed nearly simultaneously (leg risk). If research assumes mid-price fills at bar open but live fills are 5–10 bps worse on the Brent leg, a +9 bps edge becomes negative. Parity-by-construction doesn't solve slippage, but it guarantees the *signal* isn't the problem — any live/backtest gap is then attributable to execution, which is measurable and fixable.

---

## 12. Risk management

### 12.1 Configured limits

`RiskConfig` ships with:

| Limit | Value | Purpose |
|---|---|---|
| `max_daily_trades` | 1 | One spread position per day max |
| `max_notional_usd` | $25,000 | Cap gross exposure |
| `daily_loss_limit_usd` | $1,000 | Stop after daily loss |
| `min_wti_volume` / `min_brent_volume` | 100 / 50 | Skip illiquid bars |
| `max_hourly_spread_jump` / `max_hourly_div_ret` | $0.45 / 80bps | Glitch guard (Section 4.3) |
| roll windows | CL 18–24, BZ 28–3 | Roll guard (Section 4.2) |

### 12.2 Structural risks specific to this strategy

- **Leg risk.** A spread is two positions; if one leg fills and the other doesn't (or fills at a stale price), the trader holds outright crude directional risk. At the 09:30 open both ETFs are liquid, mitigating this; on futures, simultaneous leg execution via spread orders or synchronized limits is required.
- **Gap risk.** The strategies hold for 2–5 hours intraday; an overnight macro shock (OPEC announcement, invasion headline) can gap the spread through any stop. The daily variants hold overnight and carry this fully.
- **Correlation breakdown.** In a true crude crisis (2020 negative WTI, sanctions shock), Brent and WTI can decouple violently — the "spread" becomes two separate risk assets.
- **Cost asymmetry.** The Brent leg is ~7–8× thinner (Section 4.5); modeled $0.04/bbl round-trip may be optimistic for size. Stress the cost assumption to $0.08–0.10 before sizing.
- **Regime dependence.** Section 10: the edge concentrates in high-vol regimes; a quiet 2027 could produce near-zero triggers (opportunity cost, not loss) or a vol spike could produce clustered correlated losses.

### 12.3 Sizing guidance implied by the results

Given gross expectancy of ~16–18 bps (ETF) against the 6 bps modeled cost, the gross-to-cost ratio is ~2.7–3.0× — healthier than it first appears, **but** the relevant stress is on gross, not the ratio: at a realistic 15 bps round-trip cost for four executions including BNO at the open auction, net expectancy shrinks to ~1–3 bps, i.e., approximately breakeven. For futures, a $0.10/bbl stress cost leaves `london_ny_drift` at ≈ $0.17/trade (t ≈ 1.8) and `london_open_fade` at ≈ $0.009 (t ≈ 0.2). The edge margin over *realistic* costs is thin enough that cost realism, not signal quality, is the binding uncertainty.

---

## 13. Limitations and threats to validity

This section is deliberately blunt, because the paper's credibility rests on it.

1. **Modeled costs, not measured slippage.** All figures use flat modeled costs (6 bps ETF, $0.04/bbl futures). At a 15 bps ETF / $0.10-per-bbl futures stress, net expectancy approaches zero (Section 12.3). Real fills at the 09:30 open — including BNO at the equity auction — will differ; this is the binding uncertainty.
2. **Short effective samples.** Hourly futures history is ~2.4 years (WTI_1h begins 2024-07); ETF hourly ~2.9 years (USO/BNO_1h begin 2024-01); hourly trade counts 17–63 with heavy time-clustering. `london_ny_drift` (t = 2.51) is the only row that nominally clears |t| > 2, but it rests on a sample whose effective independence is far below the nominal count; the best t-stats remain within the range expected from selecting the maximum of at least ~8–10 noise variants (plus the `drift_thresh` grid points, §7.6).
3. **Vendor data risk.** Results reproduce on Yahoo's `CL=F`/`BZ=F`/`USO`/`BNO`. The `BZ=F` glitch artifact is vendor-specific — other feeds may have different artifacts requiring different guards. The feed is also unversioned: earlier revisions of this paper quoted materially different trade counts for the same strategies (§7.6), and without archived snapshots we cannot determine whether that reflects vendor restatement, code changes, or both. Any backtest on this feed is therefore only as stable as the vendor's last update. (A note carried over from the internal docs claims desk runs on licensed tick data show the same signs; that claim is *not* substantiated within this paper and is listed as future work in Section 15 — treat it as an assertion to verify, not evidence.)
4. **Parameter sensitivity / selection.** Thresholds (50/60 bps, $0.25 drift, $0.12–0.45 shock, z = 2.0) were selected via sweep on the full sample and the best-reported variants chosen ex post. They were not tuned on a held-out window, and no multiple-testing deflation (e.g., White's reality check, SPA) has been applied. True out-of-sample validation requires forward paper trading (`wb-arb paper`) accumulating live signals.
5. **Non-causal session-level filtering (futures).** `glitch_guard` drops an entire session based on any bar in that session — including bars *after* the entry. For intraday futures strategies this selectively removes sessions with large in-hold moves and can flatter results. A causal variant (predicate evaluated only on bars up to entry, or per-bar drops) has not been tested. The ETF strategies are unaffected only because the guard no-ops for `AssetClass.ETF`.
6. **Signal defined on the entry print.** `etf_open_fade` and `london_ny_drift` compute the signal and assume the fill at the *same* opening price (`O`, `S09`). Print noise therefore enters signal and return with opposite signs, and thresholding selects noisy prints — a mechanism that can mimic reversion without any tradeable edge (Section 7.4(iii)). The lagged-entry test is the decisive check and is pending.
7. **Event contamination.** The 09:30–11:30 ET ETF hold spans the 10:30 ET EIA Weekly Petroleum Status print every Wednesday — the single largest scheduled crude-specific volatility event. Results are not reported with Wednesdays excluded; a robustness split is needed.
8. **No independent placebo control.** The `london_ny_follow` mirror now runs on the identical 22-trade set (PF ≈ 0.15, mean −$0.305/bbl, t ≈ −3.4), which correctly rules out a sign/data-labeling artifact — but a same-trades mirror is deterministic (`mirror net = −fade net − 2·cost`), so it provides zero independent evidence about whether the edge is real. A placebo on *different* trades — shifted days, randomized signs, or lagged entries — has not been run.
9. **Survivorship/selection.** USO and BNO are the surviving, liquid ETF wrappers; the futures universes are the two most-traded crude benchmarks — no survivorship issue, but also no claim of universality beyond crude.
10. **The daily-open lesson generalizes as a warning.** Any result in this paper that cannot be tied to a specific, liquid, timestamped entry should be re-audited the way Section 4.4 was.

---

## 14. Related work in practice: the two-factor state-space extension

A companion research effort in the same workspace (documented separately in `paper/research_paper.md`, on its own 15-minute dataset — *not* the data inventory of Table 4.1) addresses the deepest limitation identified here — that spread *levels* are non-stationary — by decomposing the spread into a fast mean-reverting shock and a slow moving equilibrium:

```
S_t = ξ_t + χ_t
```

where `χ_t` is a fast OU shock (multi-day half-life) and `ξ_t` a slow OU equilibrium (multi-month half-life), estimated by constrained MLE and tracked causally via Kalman filter, with ADX-based momentum-exhaustion entry gates. On a 2021–2024 WTI/Brent 15-minute test it raised gross Sharpe from 0.89 to 1.24 versus a single-factor OU baseline.

The connection to *this* paper is direct: the session-window fades in Section 6 are the **practical, low-frequency expression** of the same insight — trade the transient (`d_spread`, `gap`, `drift`), not the level. The state-space model is the principled generalization; the session strategies are its deployable special case on the instruments (ETFs, front-month futures) actually available. Both share the framework's parity discipline: identical signal code for research and execution.

---

## 15. Future work

The following tests are ordered by how decisively they would change the conclusions:

0. **Entry-lag / print-realism test (highest priority).** Re-run `etf_open_fade` and `london_ny_drift` with entry delayed one bar (or priced at the 09:35 ET / second-bar price using the ~60 days of 5-minute data). If the edge collapses, the signal was measuring open-print noise (Section 7.4(iii), §13.6).
1. **Causal glitch filter.** Re-run futures strategies with `glitch_guard` evaluated only on bars up to entry, or per-bar drops instead of session drops (§13.5).
2. **Placebo control.** The `london_ny_follow` mirror is now run on the identical trade set, but a same-trades mirror is deterministic and provides no independent evidence (§13.8). Run a true placebo instead: entries on shifted days, randomized drift signs, or the lagged-entry variant (§15.0).
2b. **Roll-clean futures daily variant.** `futures_daily_spread_revert`'s holds cross roll windows in 373/403 cases (§7.6); excluding crossers leaves 30 trades at PF 0.66, t = −0.64 — underpowered, showing no detectable edge rather than proving a negative one. The decisive test is back-adjusting the spread across roll boundaries or building it from explicit contract months and decomposing crossing trades' PnL into the jump across the deleted window. Alternatively, restrict entries to windows where the full hold fits between roll periods — and always run one-position-at-a-time before quoting a t-stat.
3. **Wednesday/EIA split.** Report ETF-fade results excluding Wednesdays (10:30 ET EIA print inside the hold window) (§13.7).
4. **Full sweep disclosure.** Publish all sweep grid results, not only the selected 50/60 bps thresholds, and apply a multiple-testing deflation (§13.4).
5. **Forward paper validation.** Run `wb-arb paper` for 3–6 months to accumulate true out-of-sample signals and measured slippage on the paper_sim ledger.
6. **Licensed tick data.** Replace Yahoo cache with CME/ICE tick or at least licensed intraday data to (a) extend hourly history backward, (b) measure real spreads at the exact entry timestamps, (c) replace modeled costs with empirical ones.
7. **Explicit contract-month backtests.** The paper's verdict already flags this: build the spread from actual front-month CL/BZ contract pairs with correct roll dates, eliminating reliance on `roll_guard` exclusions.
8. **State-space upgrade.** Port the two-factor Kalman signal layer into `wb_arb` as a new `StrategyPlugin`, reusing the filter/execution infrastructure unchanged.
9. **Regime-conditional sizing.** Wire `vol_regime` output into position sizing rather than binary gating.
10. **Additional session windows.** The 08:30 EIA print (Wednesdays 10:30) and the 17:00 NYMEX close are unexplored; the framework makes adding them a one-file plugin.
11. **Multi-underlier generalization.** The audit+control methodology transfers to other relative-value pairs (crack spreads, gold/silver, equity pairs) — each will have its own artifact profile to discover the same way.

---

## 16. Conclusion

Opening-window statistical arbitrage on the Brent–WTI spread shows a suggestive but statistically under-powered pattern. After auditing away three data artifacts that would have manufactured or destroyed edges — asynchronous contract rolls, `BZ=F` feed ping-pongs, and the illiquid 18:00 ET "open" — the surviving *session-window* strategies earn profit factors of ~1.9–4.5 at per-trade Sharpe ~1.1–1.8 (t = 1.5–2.5, 17–63 trades), almost entirely on 2025–2026 data (hourly samples span only ~2.4–2.9 years). The *daily-frequency* strategies are weaker and should be read separately: the ETF daily variants sit at PF ~1.2–1.3, Sharpe ~0.3, t ~1.1–1.3, while the filtered futures level fade prints PF 1.90 over 403 trades with its t-stat reported as n/a — its holds overlap and ~93% span contract-roll windows, and the 30 roll-clean holds are too few to establish anything. One hourly strategy (`london_ny_drift`) prints t = 2.51, but on just 22 trades of which 18 are from a single year — a best-of-~10-variants noise maximum reaches that level 10–20% of the time by chance. The momentum-mirror control loses exactly as a sign check requires (PF ≈ 0.15, mean −$0.305/bbl, t ≈ −3.4 on the identical 22 trades), but a same-trades mirror is deterministic and provides no independent evidence; two further unresolved mechanisms — the signal being defined on the same print assumed as the fill, and the session-level (non-causal) glitch filter on futures — could each manufacture part of the measured edge.

The paper's durable contribution is methodological: a reproducible audit of a real vendor feed, a strategy family where every entry is tied to a liquid timestamp, controls designed to falsify rather than decorate, and a plugin architecture where the research signal and the live order are literally the same code. The honest bottom line for a practitioner: treat this as an exploratory result, not a deployable edge. The entry-lag test, the causal glitch filter, the Wednesday/EIA split, and forward paper trading are the four checks that will decide whether anything survives — and the framework is built so that running them requires changing parameters and data, not methodology.

---

## 17. References

- Gatev, E., Goetzmann, W. N., & Rouwenhorst, K. G. (2006). Pairs trading: performance of a relative-value arbitrage rule. *Review of Financial Studies*, 19(3), 797–827.
- Schwartz, E. S., & Smith, J. E. (2000). Short-term variations and long-term dynamics in commodity prices. *Management Science*, 46(7), 893–911.
- Ornstein, L. S., & Uhlenbeck, G. E. (1930). On the theory of the Brownian motion. *Physical Review*, 36(5), 823–841.
- Kalman, R. E. (1960). A new approach to linear filtering and prediction problems. *Journal of Basic Engineering*, 82(1), 35–45.
- Wilder, J. W. (1978). *New Concepts in Technical Trading Systems*. Trend Research.
- Dornbusch, R. (1976). Expectations and exchange rate dynamics. *Journal of Political Economy*, 84(6), 1161–1176.
- Barclay, C. J., & Hendershott, T. (2003). Price discovery and trading after hours. *Review of Financial Studies*, 16(4), 1041–1073.
- Hasbrouck, J. (2007). *Empirical Market Microstructure*. Oxford University Press.
- EIA (U.S. Energy Information Administration). Weekly Petroleum Status Report — Cushing, OK crude stocks series.
- S&P Global Platts / ICE. Brent crude oil assessment methodology.
- CME Group. WTI Crude Oil (CL) and Brent Crude Oil (BZ) futures contract specifications.
- NYSE Arca / issuer filings. USO and BNO ETF prospectuses (expense ratios, creation/redemption mechanics).

*(Repository-internal references: `docs/data_audit.md`, `paper/research_paper.md`, `README.md`.)*

---

---

# Appendices

## Appendix A. Mathematical notation and derivations

### A.1 Spread definitions

For prices `P_WTI,t`, `P_Brent,t` (any consistent quote convention — the strategies specify which):

```
Level spread (futures, $/bbl):   S_t  = P_Brent,t − P_WTI,t
Log spread (ETF):                s_t  = ln P_Brent,t − ln P_WTI,t
Relative gap (ETF open):         g_d  = ln(O_B,t / C_B,d−1) − ln(O_W,t / C_W,d−1)
Hourly change:                   ΔS_t = S_t − S_{t−1}
Divergence return:               div_ret_t = r_Brent,t − r_WTI,t
```

### A.2 Trade direction convention

All strategies use `direction = −sign(signal)` for fades (fade = opposite the dislocation) and `+sign(signal)` for the `london_ny_follow` control.

- `Side.SHORT_SPREAD` = short Brent leg + long WTI leg (profits when spread falls).
- `Side.LONG_SPREAD` = long Brent leg + short WTI leg (profits when spread rises).

PnL per trade:

```
ETF (bps units):   gross = direction × ret_pair ;  net = gross − 0.0006
Futures ($/bbl):   gross = direction × ΔS_hold   ;  net = gross − 0.04
```

where `ret_pair` is the log relative return of the pair over the holding window and `ΔS_hold` the dollar-spread change.

### A.3 OU discretization used by `ou_spread_revert`

Continuous OU: `ds_t = θ(μ − s_t)dt + σ dW_t`. On daily bars with step Δt = 1:

```
Δs_t = a + b·s_{t−1} + ε_t ,   b ≈ −θ,   a ≈ θμ
```

Rolling OLS over `ou_window = 126` days gives `b̂`; then `θ̂ = −b̂`, `μ̂ = −â/b̂` (equivalently `x̄ − ȳ/slope` as coded), `half_life = ln2/θ̂`. Stationary std `σ_s = σ_ε / sqrt(2θ̂)` motivates the z-score denominator (implemented as the simpler 60-day rolling std of `s`).

### A.4 z-score causality in `etf_spread_revert`

```
spr_ret_t = Δs_t
roll_std_t = std(spr_ret over 60d).shift(1)     # strictly pre-t information
spr_z_t   = spr_ret_t / roll_std_t
```

The `.shift(1)` ensures the denominator contains no information from bar `t` — a one-line guard that eliminates a subtle lookahead most hand-rolled z-score backtests contain.

### A.5 Session-time definitions

All session logic keys on `et_hour` in `America/New_York`:

- `03:00 ET` — London/ICE morning window (LondonOpenFade signal bar; LondonNYDrift `S_03` reference).
- `09:00 ET` — NYMEX RTH open hour (`london_ny_drift` entry bar; `S_09` reference).
- `09:30 ET` — US equity open / ETF auction (the 1h ETF bar covering 09:30–10:30 supplies `O` for the gap).
- `11:30 ET` — close of the second 1h bar (exit for `etf_open_fade` at `exit_bar_offset = 1`).
- `14:00 ET` — `london_ny_drift` exit bar close.
- `16:00 ET` — equity/ETF close (daily-fade exit).
- `18:00 ET` — Globex reopen; **excluded** as an entry (Artifact 3).

### A.6 Filter predicates (formal)

```
roll_guard:    drop bar if et_day ∈ [18,24] (CL) or et_day ∈ {28..31,1..3} (BZ)
glitch_guard:  drop session if ∃ bar: |ΔS| > thr_d or |div_ret| > thr_r
               where thr_d = 0.45 × (median bar spacing in hours),
               thr_r = 0.008 × (median bar spacing in hours)
               — thresholds are calibrated per-hour and scaled to the
               bar interval, so they are ~unchanged on 1h bars and
               ~24× larger on 1d bars (§7.6)
holiday_guard: drop session if et_date ∈ NYSE_HOLIDAYS (2024–2027 table)
vol_regime:    keep bar only if std(ΔS, 20 bars).shift(1) ≥ 0.03   (or NaN warmup)
```

---

## Appendix B. Full parameter tables

### B.1 `etf_open_fade` / `etf_daily_open_fade`

| Parameter | Default | Reported values |
|---|---|---|
| `gap_thresh_bps` | 60.0 | 50, 60 |
| `exit_bar_offset` (1h only) | 1 (≈11:30 ET) | 1 |
| cost | 0.0006 (6 bps RT) | — |
| unit | bps | — |

### B.2 `ou_spread_revert`

| Parameter | Default |
|---|---|
| `ou_window` | 126 days |
| `z_window` | 60 days |
| `entry_z` | 2.0 |
| `exit_z` | 0.0 |
| `min_theta` | 0.01 |
| `max_half_life` | 60 days |
| `max_hold_days` | 10 |
| `confirm_reversion` | True |
| cost | 0.0006 |

### B.3 `etf_spread_revert`

| Parameter | Default |
|---|---|
| `z_thresh` | 2.0 |
| `lookback` | 60 days |
| cost | 0.0006 |

### B.4 `futures_daily_spread_revert`

| Parameter | Default |
|---|---|
| `lookback` | 180 days (min 90) |
| `z_thresh` | 1.75 |
| `hold_days` | 10 (filtered bars) |
| `max_hold_calendar_days` | 21 |
| cost | $0.04/bbl RT |
| metadata | `spans_roll_window` flag per trade |

### B.5 `london_open_fade`

| Parameter | Default |
|---|---|
| `min_shock` | $0.12/bbl |
| `max_shock` | $0.45/bbl |
| `horizon_hours` | 2 |
| `open_hour` | 3 (ET) |
| cost | $0.04/bbl RT |

### B.6 `london_ny_drift` / `london_ny_follow`

| Parameter | Default |
|---|---|
| `drift_thresh` | $0.25/bbl |
| `london_hour` | 3 |
| `ny_entry_hour` | 9 |
| `ny_exit_hour` | 14 |
| cost | $0.04/bbl RT |

### B.7 Risk config defaults

`max_daily_trades=1`, `max_notional_usd=25000`, `daily_loss_limit_usd=1000`, `min_wti_volume=100`, `min_brent_volume=50`, `max_hourly_spread_jump=0.45`, `max_hourly_div_ret=0.008`, roll windows CL (18,24) / BZ (28→3), IBKR `min_dte_days=7`, `etf_notional_per_leg_usd=5000`, `futures_contracts=1`.

---

## Appendix C. Data dictionary

Aligned frame columns produced by `align_pair()`:

| Column | Definition |
|---|---|
| `Open_wti`, `High_wti`, `Low_wti`, `Close_wti`, `Volume_wti` | WTI leg OHLCV |
| `Open_br`, `High_br`, `Low_br`, `Close_br`, `Volume_br` | Brent leg OHLCV |
| `spread` | `Close_br − Close_wti` ($/bbl) |
| `d_spread` | `spread.diff()` |
| `ret_wti`, `ret_br` | leg simple returns |
| `div_ret` | `ret_br − ret_wti` |
| `et_date`, `et_day`, `et_hour` | America/New_York session fields |

`TradeRecord` fields: `strategy`, `entry_time`, `exit_time`, `side` (LONG_SPREAD/SHORT_SPREAD), `asset_class` (ETF/FUTURES), `signal_value`, `wti_entry/exit`, `brent_entry/exit`, `gross_pnl`, `cost`, `net_pnl`, `unit`, `metadata`.

---

## Appendix D. Strategy pseudocode

### D.1 `etf_open_fade` (1h)

```
for each et_date d in clean data:
    bars = session d hourly bars, sorted
    if len(bars) <= exit_bar_offset+1: continue
    O_W, C_W_prev = bars[0].Open_wti, prev_session.last.Close_wti
    O_B, C_B_prev = bars[0].Open_br,  prev_session.last.Close_br
    gap = ln(O_B/C_B_prev) − ln(O_W/C_W_prev)
    if |gap·10000| <= gap_thresh_bps: continue
    X_W, X_B = bars[exit_bar_offset].Close_wti/br
    ret = ln(X_B/O_B) − ln(X_W/O_W)
    gross = −sign(gap) · ret ; net = gross − cost
    emit TradeRecord(entry=bars[0].t, exit=bars[exit_bar_offset].t, ...)
```

### D.2 `london_ny_drift`

```
for each et_date d:
    by_hour = group bars by et_hour
    require hours {3,9,14} present and Brent volume > min at 9 and 14
    S03 = Open_br(3) − Open_wti(3);  S09 = Open_br(9) − Open_wti(9)
    S14 = Close_br(14) − Close_wti(14)
    drift = S09 − S03
    if |drift| <= drift_thresh: continue
    gross = −sign(drift) · (S14 − S09) ; net = gross − cost
    emit TradeRecord(entry=hour-9 bar, exit=hour-14 bar, ...)
```

### D.3 `ou_spread_revert` (state machine)

```
for i in 1..n-1:
    if active position:
        z = ou_z[i-1]  (signal on prior completed bar)
        if z crossed exit_z toward mean or hold >= max_hold_days:
            close at bar i open prices; active = None
    if no active position:
        entry = check_entry(df, i-1): |z|>=2, ou_valid, optional confirm
        if entry: open at bar i open; active = entry
flush residual at end_of_data
```

---

## Appendix E. Reproduction commands

```bash
# install
pip install -e .            # core
pip install -e '.[dev]'     # + pytest/ruff

# refresh public data cache
wb-arb pull --data-source yfinance

# list plugins / preflight
wb-arb plugins
wb-arb doctor -c configs/default.json

# headline backtests (net of modeled costs)
wb-arb backtest -s etf_open_fade -c configs/paper_etf.json -o trades.csv
wb-arb backtest -s etf_open_fade --params '{"gap_thresh_bps":50}'
wb-arb backtest -s london_ny_drift -c configs/default.json
wb-arb backtest -s london_open_fade
wb-arb backtest -s etf_daily_open_fade --params '{"gap_thresh_bps":60}'
wb-arb backtest -s futures_daily_spread_revert -c configs/futures_daily_spread_revert.json

# parameter sensitivity
wb-arb sweep -s etf_open_fade --grid '{"gap_thresh_bps":[40,50,60,80]}'

# live-ish path (paper only by default)
wb-arb signal -c configs/paper_etf.json
wb-arb paper  -c configs/paper_etf.json     # JSONL ledger, no broker
wb-arb flatten --executor paper_sim -y      # requires --live or dry_run:false + -y

# tests
pytest
```

Config files: `configs/default.json`, `configs/paper_etf.json`, `configs/live_futures.json`, `configs/futures_daily_spread_revert.json`.

---

## Appendix F. Figure index

| Figure | File | Purpose |
|---|---|---|
| 1 | `figures/fig1_architecture.png` | End-to-end architecture: data → spread → two-factor signal → IBKR execution (companion paper) |
| 2 | `figures/fig2_two_factor_decomposition.png` | Two-factor `S_t = ξ_t + χ_t` decomposition (companion paper) |
| 3 | `figures/fig3_static_vs_two_factor.png` | Static vs moving-equilibrium z-score behavior (companion paper) |
| 4 | `figures/fig4_signal_geometry.png` | Entry/exit geometry for shock-exhaustion signals (companion paper) |
| 5 | `figures/fig5_adx_exhaustion.png` | ADX rollover entry detail (companion paper) |
| 6 | `figures/fig6_results.png` | Reported Sharpe comparison (companion paper) |

Figures are generated by `paper/make_figures.py` and belong to the companion state-space paper (`research_paper.md`) — **they are not reproduced in this document**; they are listed here only for cross-reference. This paper's quantitative content is fully specified in the tables of Sections 4–7 and Appendices B–D. A proper figure set for this paper (equity curves, yearly attribution, session-timing diagrams, the `d_spread` artifact histogram) is future work.

---

## Appendix G. Glossary

- **BZ / Brent** — ICE Brent crude futures/assessment; the waterborne benchmark leg.
- **CL / WTI** — NYMEX WTI crude futures; the U.S. inland benchmark leg.
- **USO / BNO** — exchange-traded funds tracking WTI and Brent futures curves; roll-free, equity-auction traded proxies used for the ETF strategies.
- **Spread** — `P_Brent − P_WTI` in $/bbl, or its log analogue for ETFs.
- **LONG_SPREAD / SHORT_SPREAD** — the two directions of the pairs position.
- **Roll / roll_guard** — the monthly futures contract switch; CL and BZ roll asynchronously, creating artificial spread jumps.
- **Glitch** — vendor feed artifact where `BZ=F` ping-pongs across contract months intraday.
- **Opening-gap fade** — fading the relative overnight gap between the two legs at the 09:30 ET auction.
- **London→NY drift** — the spread's move during 03:00–09:00 ET European hours, faded during 09:00–14:00 ET U.S. hours.
- **OU process** — Ornstein–Uhlenbeck mean-reverting process; the basis of `ou_spread_revert`.
- **PF / Sharpe / t-stat** — profit factor, annualized per-trade Sharpe, per-trade t-statistic (see Section 5.4, 9.3).
- **Parity** — the design principle that research and live execution share identical signal code.
- **bps** — basis points; 1 bp = 0.01%.

---

---

## Appendix H. Extended analysis: worked examples, attribution, and robustness checklist

### H.1 Anatomy of an `etf_open_fade` trade

Consider a representative trigger (values illustrative of the trade-log schema):

```
strategy      = etf_open_fade
entry_time    = 2026-03-11 13:30 UTC   (09:30 ET auction bar open)
exit_time     = 2026-03-11 15:30 UTC   (11:30 ET bar close)
side          = SHORT_SPREAD           (gap > 0 → short BNO / long USO)
signal_value  = +82.8                  (gap bps)
gap_thresh    = 60.0
o_uso         = 118.42                 (USO open)
c_prev_uso    = 117.90                 (prior USO close)
o_bno         = 46.81                  (BNO open)
c_prev_bno    = 46.22                  (prior BNO close)
ret_pair      = ln(46.55/46.81) − ln(118.10/118.42)  ≈ −0.0029 (pair fell ~28.6 bps)
gross         = −sign(+82.8) · ret_pair ≈ +0.0029  → +28.6 bps
cost          = 0.0006                (6 bps)
net           = +22.6 bps
```

The mechanics worth noting: the *signal* is the overnight relative gap (BNO gapped up more than USO in log terms), the *position* is short the outperforming leg, and the *exit* is fixed at the second hourly bar close — not at a profit target, stop, or signal reversal. The strategy is a pure "hold the window" trade; its entire edge is the conditional expectation `E[−sign(gap)·ret_pair | |gap|>θ]` being positive.

### H.2 Anatomy of a `london_ny_drift` trade

```
entry_time = session day, 09:00 ET bar open
exit_time  = same day, 14:00 ET bar close
S03        = Brent−WTI spread at 03:00 ET bar open   (London reference)
S09        = spread at 09:00 ET bar open             (NY entry)
S14        = spread at 14:00 ET bar close            (NY exit)
drift      = S09 − S03                               (European-hours move)
gross      = −sign(drift) · (S14 − S09)
net        = gross − $0.04
```

Example shape: Brent sells off vs WTI during London hours (`drift = −$0.31`), triggering `LONG_SPREAD` at the NYMEX open; if U.S. hours see the spread recover (`S14 − S09 = +$0.22`), gross = +$0.22, net = +$0.18/bbl per unit. The trade monetizes the cross-session reversion hypothesis formalized in Section 6.8 (the −0.19 drift/NY-move correlation on the ~339 clean-day daily sample is descriptive context for the same effect).

### H.3 Per-year attribution (interpretation guide)

`BacktestSummary.yearly_breakdown` reports, per calendar year: trade count, win rate, average net, total net. For the ETF fade, expect the breakdown to show:

- **Sparse years** (quiet crude regimes): few or zero triggers — correct behavior for a threshold strategy.
- **2026 cluster**: the majority of trades and PnL — flagged in Section 10 as the regime-concentration caveat.
- **Drawdown years**: visible as negative `total_net` years; the 1h variant's −1.5% max DD implies at most a couple of modestly losing clusters.

When reading yearly tables, weight by trade count: a year with 2 trades and +$0.40 is noise; a year with 15 trades and −$0.30 is information.

### H.4 Robustness checklist applied to this study

| Check | Status | Where addressed |
|---|---|---|
| Entry timestamp is a real, liquid price | Partial | ETF 09:30 auction and NYMEX 09:00 bar are liquid, **but the signal is defined on the same print assumed as the fill** (§13.6); lagged-entry test pending |
| No lookahead in signals | Partial | Estimates on completed bars and `.shift(1)` z-denominators are clean, **but `glitch_guard` drops whole sessions based on bars after entry** for futures (§13.5) |
| Data artifacts removed | Partial | roll_guard + glitch_guard on futures only; ETF strategies run unfiltered by design (§5.2); and the hourly futures results still rest on ~1–2-year samples where artifact exposure is hardest to audit (§7.6) |
| Costs modeled | Weak | Flat modeled costs; 15bps/$0.10 stress ≈ breakeven (§12.3); real slippage unmeasured → paper_sim next |
| Controls falsify the idea | Partial | `london_ny_follow` loses as expected on the identical 22 trades (PF 0.15, t = −3.4) — but a same-trades mirror is deterministic and gives no independent evidence; bid-ask bounce penalizes the mirror too (§7.4) |
| Out-of-sample evidence | None | All results are full-sample/in-sample; forward paper run pending (§15.0, §15.5) |
| Multiple-testing awareness | Weak | ~8–10 variants explored, best reported; no deflation applied; thresholds sweep-selected (§13.4) |
| Statistical significance | Below conventional bar | Best hourly t = 2.51 on 22 trades (one-sided p ≈ 0.01); a best-of-~10-variants noise maximum reaches that ~10–20% of the time (§7.6, §9.1) |
| Regime dependence disclosed | Pass | 2026 clustering reported explicitly; Wednesday/EIA contamination flagged (§13.7) |

### H.5 Why the Brent leg is the binding constraint

`BZ=F` trades ~7–8× thinner than `CL=F` in the hourly feed (Section 4.5). In a spread trade both legs must fill; the expected cost of the package is dominated by the worse leg. Two practical implications:

1. **Execution sequencing:** work the Brent leg first or use exchange-supported spread orders where available (CME has no native CL/BZ inter-commodity spread; legs must be timed manually or via synthetic spread algorithms).
2. **Size limits:** the modeled $0.04/bbl assumes near-mid fills. At size, the Brent leg's spread widens first — stress tests should double the Brent-side cost before scaling beyond `max_notional_usd`.

For the ETF pair the asymmetry is milder (BNO is smaller than USO but both are Arca-listed and liquid at the open), which is one reason the ETF variant is the recommended first deployment.

### H.6 The deeper statistical point: what a t of 2.5 on 22 trades means

With n = 22 and per-trade Sharpe ~1.8, the standard error of the mean is `std/√n`; the observed t = 2.51 means the edge is ~2.5 standard errors from zero — nominally significant, but the sample is small enough that a couple of trades move it across the threshold either way, and 18 of the 22 trades sit in a single year. The control result does *not* strengthen this the way it might appear to: the momentum mirror's t = −3.4 is arithmetic on the identical trades (`mirror net = −fade net − 2·cost`), so it confirms only that the sign convention is consistent, not that the effect is real or tradeable. What would move the posterior is evidence the mirror cannot provide — a placebo on different trades, the lagged-entry test, or forward paper results. This is why the paper treats the control as a sign check, not co-equal evidence.

### H.7 Transferability of the methodology

The four-step recipe generalizes to any relative-value backtest:

1. **Audit the difference series first** — histogram `d_spread`; bimodal jump mass = artifact.
2. **Match entries to liquid timestamps** — verify the entry price exists in finer-grained data.
3. **Build the mirror control** — the momentum/fade opposite must lose for the right reason.
4. **Count filter rejections** — if cleaning removes >10% of bars, understand why before trusting the rest.

Each step caught a real problem in this study (Sections 4.2–4.4, 7.4). None require domain-specific machinery — which is the point of publishing the recipe alongside the results.

---

*End of appendices. Author: Aryan Sirsavkar.*



