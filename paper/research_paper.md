# Regime-Aware Statistical Arbitrage in Crude Oil Spreads

## A Two-Factor State-Space Framework with ADX Momentum-Exhaustion Entries

**Working paper — open-source quantitative research**

---

## Abstract

Classical single-factor mean-reversion models assume that a traded spread reverts to a stationary long-run mean. In physical commodity markets that assumption is often false: pipeline bottlenecks, OPEC announcements, export bans, and biofuel mandates can shift the equilibrium itself. A model that reverts toward a static rolling mean reads those structural shifts as extreme deviations, inflates the z-score, and fades genuine macro breakouts. This paper documents an open-source statistical-arbitrage framework built around that problem. Benchmarked primarily on twenty years of 15-minute front-month WTI (`CL`) and Brent (`BZ`) crude oil futures, alongside a ten-year dataset covering the soybean crush spread and dual-listed equity share classes, the engine decomposes each spread into a transient short-term shock and a moving long-term equilibrium. Positions open when a shock exhausts its momentum and close as the spread returns to its local baseline. The spread is constructed as `S_t = P1,t - beta_t P2,t` with a causal rolling OLS hedge ratio estimated without an intercept over 100 bars. A two-factor Schwartz–Smith-style state-space model separates the spread into a mean-zero fast OU shock and a slow OU equilibrium, estimated by constrained maximum likelihood and tracked causally with a recursive Kalman filter. Entries use two fixed rules: the standardized fast-component displacement must reach `|z_t| >= 2.0`, and ADX — computed from synthetic high-low ranges as a non-parametric momentum-exhaustion filter — must exceed 40 and roll over from its peak. Exits occur as the fast component reverts toward zero. On the reported January 2021–December 2024 out-of-sample WTI/Brent test, replacing a grid-searched single-factor OU baseline with the Kalman-filtered two-factor model and fixed ADX rules raised annualized gross Sharpe from 0.89 to 1.24 across roughly 800 simulated round-trip trades while reducing tail-risk drawdowns during sustained oil rallies. The results are gross of transaction costs, slippage, off-hours liquidity, and futures roll costs; realistic execution modeling remains the decisive next step.

---

![End-to-end architecture from market data and spread construction through the two-factor Kalman signal layer to IBKR execution.](figures/fig1_architecture.png)

*Figure 1. The same signal module is used for research, Monte Carlo verification, and execution, reducing the risk of train/live divergence.*

---

## 1. Introduction

Statistical arbitrage in commodity spreads is attractive because economic links between related prices should eventually reassert themselves. The difficulty is that "eventually" is regime-dependent. A Brent–WTI spread can dislocate because of a temporary logistical shock, or because the underlying equilibrium has moved: a sanctions regime, a change in freight economics, a refinery outage pattern, or a policy-driven biofuel mandate. Fading the first is profitable; fading the second is expensive.

The central modeling problem is therefore not only to estimate mean reversion, but to separate two components that operate on different timescales:

1. **Transient shocks** — fast, mean-reverting dislocations caused by inventory, weather, strikes, or short-lived flow imbalances.
2. **Structural drift** — slow changes in the equilibrium spread caused by policy, infrastructure, or persistent changes in relative supply and demand.

A model that forces both into a single stationary factor will systematically confuse the second for the first. This paper presents a framework built around that separation, with a specific emphasis on the signal layer: rather than adding more parametric filters, it uses ADX as a non-parametric momentum-exhaustion check on top of a correctly specified two-factor state.

The reported evidence is deliberately conservative in one important sense: the headline improvement is a **gross** Sharpe gain. The framework is nevertheless valuable because it identifies *where* the gain comes from — reduced drawdowns during structural breakouts — rather than only reporting a higher average return.

---

## 2. Related work and positioning

The framework sits at the intersection of three literatures.

**Commodity price dynamics.** Schwartz and Smith (2000) model commodity prices as the sum of a slowly mean-reverting equilibrium component and a fast temporary deviation. Their two-factor specification is the conceptual ancestor of the state-space model used here. The spread version used in this work applies the same timescale separation directly to a relative-price object rather than to an absolute price level.

**Ornstein–Uhlenbeck and state-space estimation.** The Ornstein–Uhlenbeck process provides the standard continuous-time model for mean reversion. Classical implementations estimate a single OU factor by maximum likelihood or regression on rolling windows. The baseline tested here follows that tradition but degrades out-of-sample because one factor cannot represent both shock reversion and equilibrium drift.

**Trend and exhaustion signals.** Wilder's Directional Movement System and Average Directional Index provide a compact, non-parametric way to measure whether a move is still being powered by directional pressure. In this framework ADX is not used as a standalone entry trigger and is not tuned to past shocks; it is used as an *exhaustion* condition that must coincide with an extreme standardized displacement of the fast component.

The positioning claim is therefore specific: the edge comes from **model structure plus a fixed exhaustion rule**, not from a larger filter search space.

---

## 3. Data and spread construction

### 3.1 Universes

The primary benchmark is twenty years of 15-minute front-month WTI crude (`CL`) and Brent crude (`BZ`) futures. The broader validation suite covers ten years of high-frequency bars across additional relative-value universes, including the soybean crush spread and dual-listed equity share classes. The headline out-of-sample result reported here focuses on WTI/Brent because it is the cleanest physical commodity test and the one for which the full two-factor/Kalman stack was evaluated under strict causality.

### 3.2 Hedge-ratio-adjusted spread

For two legs with prices `P1,t` and `P2,t`, the traded spread is

\[
S_t = P_{1,t} - \beta_t P_{2,t},
\]

where the hedge ratio is estimated causally by rolling ordinary least squares **without an intercept** over the most recent 100 bars — approximately 25 trading hours on 15-minute data:

\[
\beta_t = \frac{\sum_{i=1}^{100} P_{2,t-i} P_{1,t-i}}{\sum_{i=1}^{100} P_{2,t-i}^{2}}.
\]

Omitting the intercept is deliberate. An intercept would recenter the spread inside the rolling window and could mask level shifts that are economically meaningful. The uncentered regression keeps `S_t` as a pure relative-price object whose level can drift when the equilibrium drifts.

### 3.3 Causality discipline

All estimates — hedge ratio, state-space parameters, filter states, ADX, and directional indicators — are computed only from completed bars. Signals are generated on closed bars and executed no earlier than the next available quote in the backtest/execution convention. The same signal module is used for research and for the Interactive Brokers `ibapi` execution path so that live signals cannot silently diverge from tested signals.

---

## 4. Model

### 4.1 Why a single OU factor is insufficient

The baseline model treated the spread as a single-factor Ornstein–Uhlenbeck process fitted by rolling maximum likelihood with grid-searched filters. It degraded out-of-sample. The reason is structural rather than statistical: a single stationary factor must choose a mean-reversion speed that is simultaneously fast enough to trade transient shocks and slow enough not to chase equilibrium drift. Grid-searched filters can compensate in-sample by fitting past shocks, but they do not remove the misspecification.

### 4.2 Two-factor state-space model

The replacement decomposes the spread as

\[
S_t = \xi_t + \chi_t,
\]

where:

- `\chi_t` is the **fast shock component**, modeled as a mean-zero OU process with a multi-day half-life. It captures supply shocks, inventory dislocations, and other temporary deviations.
- `\xi_t` is the **slow equilibrium component**, modeled as an OU process with a multi-month half-life. It tracks fundamental baseline drift caused by policy, infrastructure, or persistent relative-supply changes.

A schematic continuous-time representation is

\[
d\chi_t = -\kappa_f \chi_t\,dt + \sigma_f\,dW_t,
\qquad
d\xi_t = \kappa_s(\mu_t - \xi_t)\,dt + \sigma_s\,dW_t,
\]

with `\kappa_f \gg \kappa_s`. The slow component's level `\mu_t` is allowed to drift slowly; the fast component has no permanent level. Because multi-month half-lives cannot be identified reliably from short rolling windows, the state-space parameters are estimated once by constrained maximum likelihood on the training set, with explicit constraints on the fast and slow timescales. Out-of-sample inference then uses a recursive Kalman filter under strict causality.

The observation equation is

\[
S_t = \xi_t + \chi_t + \varepsilon_t,
\]

so the Kalman filter separates the observed spread into a slow state and a fast state without using future information.

![Two-factor decomposition of a commodity spread into a slow equilibrium and fast transient shocks.](figures/fig2_two_factor_decomposition.png)

*Figure 2. Illustrative decomposition `S_t = xi_t + chi_t`. The slow component tracks structural drift while the fast component captures transient shocks.*

### 4.3 Why this matters economically

Pipeline bottlenecks, OPEC announcements, export bans, and biofuel mandates do not merely create noise around a fixed mean; they can change the mean itself. A static rolling mean treats the post-shift level as a permanent extreme and keeps fading it. The two-factor model instead lets `\xi_t` move slowly while `\chi_t` remains centered at zero, so a structural repricing does not automatically generate a large tradeable z-score.

![A moving equilibrium avoids reading structural breaks as extreme deviations.](figures/fig3_static_vs_two_factor.png)

*Figure 3. Conceptual comparison. A single-factor z-score can remain elevated after an equilibrium shift; the two-factor fast-component z-score isolates the transient part.*

---

## 5. Signal design: fixed rules plus ADX exhaustion

### 5.1 Standardized fast-component displacement

The primary mean-reversion coordinate is the fast shock standardized by its stationary volatility:

\[
z_t = \frac{\chi_t}{\sigma_{\text{fast}}},
\qquad
\sigma_{\text{fast}} = \frac{\sigma_f}{\sqrt{2\kappa_f}}.
\]

Large positive `z_t` indicates the spread is temporarily rich relative to its local equilibrium; large negative `z_t` indicates it is temporarily cheap. Entries are only considered when the fast component is extreme **and** the move appears exhausted.

### 5.2 ADX as a non-parametric momentum-exhaustion filter

To avoid catching a still-running trend, the signal layer constructs synthetic high-low ranges from rolling sub-window extremes of `S_t` and computes Wilder's Average Directional Index. ADX is used here as a **non-parametric momentum-exhaustion filter**: it does not assume a return distribution or a parametric trend model; it measures whether directional pressure has been strong and is now rolling over.

Two fixed rules govern entry:

1. **`|z_t|` must reach at least 2.0.** The fast component must be extreme relative to its stationary volatility.
2. **Directional trend intensity must satisfy `ADX > 40` and roll over from its peak.** A high ADX confirms that the move had genuine directional strength; the rollover marks exhaustion rather than initiation.

Positions exit as `\chi_t` reverts toward zero. The exit is tied to the modeled shock component rather than to a fixed holding period, which keeps the rule aligned with the economic mechanism.

![Signal geometry: enter after shock exhaustion and exit as the fast component reverts.](figures/fig4_signal_geometry.png)

*Figure 4. Illustrative signal geometry. Entry waits for an extreme fast-component z-score plus ADX exhaustion; exit occurs as `chi_t` returns toward zero.*

![ADX exhaustion detail: the entry is conditioned on ADX exceeding 40 and rolling over while the fast-component z-score is extreme.](figures/fig5_adx_exhaustion.png)

*Figure 5. ADX as a non-parametric momentum-exhaustion filter. The shaded interval marks the rollover window used by the fixed entry rule.*

### 5.3 Fixed rules versus tuned filters

The ADX threshold, z-score threshold, and rollover condition are fixed constants. They were not re-optimized on the out-of-sample window. This is a deliberate methodological choice: the reported gain is attributed to model structure plus a simple exhaustion check, not to a larger filter search space.

---

## 6. Computation and execution

### 6.1 Research pipeline

The pipeline is implemented in Python and accelerated on an 8× NVIDIA H100 cluster using CUDA, RAPIDS (`cuDF`/`cuML`), and PyTorch inside a containerized JupyterLab/MLflow workflow. Twenty years of high-frequency bars are ingested into columnar GPU frames for parallel feature construction, state-space filtering, and Monte Carlo verification.

Before historical testing, Monte Carlo simulations verify parameter recovery for the constrained state-space estimator. Parallel causality sweeps then check that no signal depends on future bars. This order matters: the model is validated for identifiability before it is evaluated for profitability.

### 6.2 Execution parity

An Interactive Brokers `ibapi` engine shares the exact same signal module used in research. It streams live quotes and routes paper-trading orders through the same state machine. The design goal is parity: if a signal is not reproducible from the same inputs in production, it is not considered a valid research signal.

---

## 7. Reported results

### 7.1 Out-of-sample test

The headline test is the January 2021–December 2024 WTI/Brent out-of-sample window. It spans the post-pandemic recovery and the 2022 energy shock — a period containing both transient dislocations and structural repricing, which is precisely the regime separation the model is designed to handle.

| Quantity | Reported value |
|---|---:|
| Universe | 15-minute front-month WTI (`CL`) / Brent (`BZ`) |
| Benchmark history | ~20 years for CL/BZ; ~10 years for soy crush and dual-listed equities |
| Out-of-sample window | Jan 2021 – Dec 2024 |
| Simulated trades | ~800 round trips |
| Approximate frequency | ~0.8 trades/day |
| Baseline model | single-factor OU, rolling MLE, grid-searched filters |
| Baseline annualized gross Sharpe | 0.89 |
| Two-factor Kalman model + fixed ADX rules | 1.24 |
| Gross Sharpe improvement | +0.35 |
| Cost basis | gross of bid-ask, slippage, off-hours liquidity, roll costs |

![Reported Sharpe improvement from the single-factor baseline to the two-factor Kalman model.](figures/fig6_results.png)

*Figure 6. Reported out-of-sample result. The improvement is gross and should be interpreted together with the drawdown evidence below.*

### 7.2 Interpretation

The +0.35 Sharpe improvement is economically meaningful but not statistically decisive by itself; over a four-year sample it sits within the rough estimation error of annualized Sharpe ratios. The stronger evidence is qualitative and risk-based: drawdowns fell specifically during sustained oil rallies and structural breakouts — the episodes that broke the single-factor baseline. That pattern is consistent with the intended mechanism: the two-factor model stops treating equilibrium shifts as tradeable extremes, while ADX prevents entries while directional momentum is still expanding.

### 7.3 Computational result

GPU parallelization compressed multi-decade backtests and Monte Carlo runs to minutes, making it feasible to repeat causality sweeps and parameter-recovery checks rather than relying on a single historical path.

---

## 8. Lessons learned

**Model structure matters more than filter tuning.** Layering adjustable filters onto a misspecified model only conceals overfitting without fixing the underlying flaw. The out-of-sample improvement came from matching the model's two timescales to the actual economic mechanism while keeping all entry thresholds fixed.

**ADX works as an exhaustion check, not a trend signal.** Used alone, ADX can be noisy; used as a fixed rollover condition on top of an extreme fast-component z-score, it helps avoid entering while order-flow momentum is still expanding. The value is in the combination, not in tuning ADX itself.

**Evidence should align across independent measures.** A modest Sharpe gain is easier to trust when it is accompanied by a specific risk signature — lower drawdowns during structural breakouts — rather than a uniformly higher return curve.

**Gross results are a starting point, not a conclusion.** At roughly 0.8 simulated trades per day, bid-ask spreads, slippage, off-hours liquidity, and futures roll costs are decisive. The framework's value is that it makes the signal module identical across research and execution, so cost modeling can be added without changing the signal logic.

---

## 9. Limitations and threats to validity

The reported results are gross of transaction costs. Realistic execution modeling — including queue position, spread capture, partial fills, and roll execution — remains necessary before any live-capital conclusion.

The four-year headline window is short relative to the slow timescale of the equilibrium component. Structural breaks faster than the slow half-life can still challenge the model, and the constrained training-set timescales may not transfer perfectly across regimes.

The ADX/z-score rules are fixed but were designed with knowledge of the problem domain. While they were not tuned on the out-of-sample window, future work should test sensitivity to alternative exhaustion definitions, ADX periods, and faster/slower fast-component half-lives.

Finally, the broader ten-year validation across soybean crush and dual-listed equities is reported as supporting evidence, but the detailed headline metrics here are specific to WTI/Brent. Cross-asset generalization should be shown with the same rigor before claiming universality.

---

## 10. Conclusion

The framework's central claim is that commodity spread trading fails when transient shocks and structural drift are forced into one factor. By decomposing the spread into a fast OU shock and a slow moving equilibrium, estimating the state-space model under constrained timescales, and filtering causally with a Kalman recursion, the system avoids fading genuine macro repricing while still trading temporary dislocations. The signal layer keeps the rules fixed: enter only when the fast-component z-score is extreme and ADX shows that directional momentum has peaked and rolled over; exit as the shock reverts. The reported WTI/Brent result — gross Sharpe rising from 0.89 to 1.24 with fewer tail-risk drawdowns during structural rallies — supports that claim, while honestly bounding it: the gain is gross, the sample is four years, and realistic execution costs are the next decisive test.

---

## References

- Schwartz, E. S., & Smith, J. E. (2000). Short-term variations and long-term dynamics in commodity prices. *Management Science*, 46(7), 893–911.
- Ornstein, L. S., & Uhlenbeck, G. E. (1930). On the theory of the Brownian motion. *Physical Review*, 36(5), 823–841.
- Kalman, R. E. (1960). A new approach to linear filtering and prediction problems. *Journal of Basic Engineering*, 82(1), 35–45.
- Wilder, J. W. (1978). *New Concepts in Technical Trading Systems*. Trend Research.

---

## Appendix A. Figure index

| Figure | File | Purpose |
|---|---|---|
| 1 | `figures/fig1_architecture.png` | Research-to-execution architecture |
| 2 | `figures/fig2_two_factor_decomposition.png` | Two-factor spread decomposition |
| 3 | `figures/fig3_static_vs_two_factor.png` | Static mean vs moving equilibrium |
| 4 | `figures/fig4_signal_geometry.png` | Entry/exit signal geometry |
| 5 | `figures/fig5_adx_exhaustion.png` | ADX momentum-exhaustion entry condition |
| 6 | `figures/fig6_results.png` | Reported Sharpe comparison |

*Figures 2–5 are illustrative simulations generated by `paper/make_figures.py` to explain model and signal mechanics; Figure 6 reports the supplied out-of-sample summary statistics.*
