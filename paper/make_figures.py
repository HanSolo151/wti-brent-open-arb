"""Generate figures for the regime-aware spread-trading research paper."""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

OUT = Path(__file__).parent / "figures"
OUT.mkdir(parents=True, exist_ok=True)

plt.rcParams.update(
    {
        "figure.dpi": 160,
        "savefig.dpi": 220,
        "font.family": "DejaVu Sans",
        "font.size": 10,
        "axes.titlesize": 12,
        "axes.labelsize": 10,
        "axes.edgecolor": "#333333",
        "axes.linewidth": 0.8,
        "grid.color": "#dddddd",
        "grid.linewidth": 0.6,
        "legend.frameon": False,
    }
)

BLUE = "#1f77b4"
ORANGE = "#ff7f0e"
GREEN = "#2ca02c"
RED = "#d62728"
PURPLE = "#9467bd"
GRAY = "#7f7f7f"


def box(ax, xy, w, h, text, color, fontsize=9.5, tc="white"):
    x, y = xy
    ax.add_patch(
        FancyBboxPatch(
            (x, y),
            w,
            h,
            boxstyle="round,pad=0.02,rounding_size=0.08",
            linewidth=1.2,
            edgecolor=color,
            facecolor=color,
            alpha=0.92,
        )
    )
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", color=tc, fontsize=fontsize)


def arrow(ax, p1, p2, color=GRAY):
    ax.add_patch(FancyArrowPatch(p1, p2, arrowstyle="-|>", mutation_scale=14, linewidth=1.4, color=color))


def fig_architecture():
    fig, ax = plt.subplots(figsize=(11.2, 6.4))
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 7)
    ax.axis("off")

    ax.set_title("Regime-aware two-factor spread-trading architecture", fontsize=14, pad=16)

    specs = [
        (0.4, 5.55, 2.2, 0.9, "Market data\n15-min CL/BZ futures\nsoy crush; dual-listed equity", BLUE),
        (3.1, 5.55, 2.1, 0.9, "Spread construction\nS_t = P1 - beta_t P2\nrolling OLS beta, no intercept", PURPLE),
        (5.8, 5.55, 2.2, 0.9, "Two-factor state space\nS_t = xi_t + chi_t\nSchwartz-Smith + Kalman", GREEN),
        (0.4, 3.55, 2.2, 0.9, "Signal layer\nz = chi / sigma_fast\nADX > 40 peaks then rolls over\n|z| >= 2 -> enter", ORANGE),
        (3.1, 3.55, 2.1, 0.9, "Risk & causality\nstrictly causal filters\nparameter recovery checks", RED),
        (5.8, 3.55, 2.2, 0.9, "Execution\nIBKR ibapi\nsame signal module\npaper/live order routing", BLUE),
        (3.1, 1.55, 4.2, 0.9, "Research outputs\ntrade ledger, MLflow runs, Monte Carlo verification, OOS reports", GRAY),
    ]
    for x, y, w, h, text, color in specs:
        box(ax, (x, y), w, h, text, color)

    arrow(ax, (2.6, 6.0), (3.1, 6.0), BLUE)
    arrow(ax, (5.2, 6.0), (5.8, 6.0), PURPLE)
    arrow(ax, (6.9, 5.55), (6.9, 4.45), GREEN)
    arrow(ax, (5.8, 4.0), (3.1, 4.0), GREEN)
    arrow(ax, (2.6, 4.0), (0.4, 4.0), ORANGE)
    arrow(ax, (1.5, 3.55), (1.5, 2.45), RED)
    arrow(ax, (4.15, 3.55), (4.15, 2.45), GRAY)
    arrow(ax, (5.15, 2.45), (6.4, 2.45), GRAY)
    arrow(ax, (6.9, 3.55), (6.9, 3.1), BLUE)

    ax.text(
        5.0,
        0.55,
        "Design principle: model structure is fixed by economic mechanism; filters are not retuned to past shocks.",
        ha="center",
        fontsize=10,
        style="italic",
        color="#333333",
    )
    fig.tight_layout()
    fig.savefig(OUT / "fig1_architecture.png", bbox_inches="tight")
    plt.close(fig)


def ou_path(n, theta, mu, sigma, x0=0.0, rng=None):
    rng = rng or np.random.default_rng(0)
    x = np.empty(n)
    x[0] = x0
    for t in range(1, n):
        x[t] = x[t - 1] + theta * (mu - x[t - 1]) + sigma * rng.standard_normal()
    return x


def fig_two_factor():
    rng = np.random.default_rng(7)
    n = 2200
    # Illustrative 15-minute-bar timescales: fast shock ~ days, slow baseline ~ months.
    theta_fast, theta_slow = 0.012, 0.00045
    stat_fast = np.sqrt(2 * theta_fast)
    chi = ou_path(n, theta_fast, 0.0, stat_fast * 1.0, rng=rng)
    xi = ou_path(n, theta_slow, 0.0, np.sqrt(2 * theta_slow) * 2.0, rng=rng)
    xi += 1.6 * (np.arange(n) >= 700) + 1.1 * (np.arange(n) >= 1500)
    spread = xi + chi

    fig, axes = plt.subplots(3, 1, figsize=(10.5, 7.2), sharex=True)
    axes[0].plot(spread, color=BLUE, lw=1.0, label=r"$S_t = \xi_t + \chi_t")
    axes[0].plot(xi, color=GREEN, lw=1.4, label=r"$\xi_t$ slow equilibrium")
    axes[0].axvline(700, color=RED, ls="--", lw=1.0)
    axes[0].axvline(1500, color=RED, ls="--", lw=1.0)
    axes[0].text(705, axes[0].get_ylim()[1] * 0.9, "structural shift", color=RED, fontsize=8.5)
    axes[0].set_ylabel("spread")
    axes[0].legend(loc="upper left", ncol=2)
    axes[0].set_title("Two-factor decomposition separates transient shocks from equilibrium drift")

    axes[1].plot(chi, color=ORANGE, lw=1.0)
    axes[1].axhline(0, color=GRAY, lw=0.8, ls=":")
    axes[1].set_ylabel(r"$\chi_t$ fast shock")
    axes[1].fill_between(np.arange(n), chi, 0, where=chi > 0, color=ORANGE, alpha=0.15)
    axes[1].fill_between(np.arange(n), chi, 0, where=chi < 0, color=BLUE, alpha=0.15)

    axes[2].plot(xi, color=GREEN, lw=1.4, label=r"$\xi_t$")
    axes[2].plot(spread - xi, color=ORANGE, lw=1.0, alpha=0.75, label=r"$\chi_t = S_t-\xi_t$")
    axes[2].set_ylabel("components")
    axes[2].set_xlabel("15-minute bar")
    axes[2].legend(loc="upper left", ncol=2)

    fig.tight_layout()
    fig.savefig(OUT / "fig2_two_factor_decomposition.png", bbox_inches="tight")
    plt.close(fig)


def fig_static_vs_two_factor():
    rng = np.random.default_rng(11)
    n = 1400
    xi = ou_path(n, 0.0007, 0.0, 0.025, rng=rng)
    xi += 2.0 * (np.arange(n) >= 700)
    chi = ou_path(n, 0.015, 0.0, 0.75, rng=rng)
    spread = xi + chi

    win = 160
    static_mean = pd_rolling_mean(spread, win)
    static_z = (spread - static_mean) / pd_rolling_std(spread - static_mean, win)
    fast_std = np.sqrt(2 * 0.015) * 1.0
    two_z = chi / fast_std

    fig, axes = plt.subplots(2, 1, figsize=(10.5, 6.4), sharex=True)
    axes[0].plot(spread, color=BLUE, lw=1.0, label="observed spread")
    axes[0].plot(xi, color=GREEN, lw=1.5, label="two-factor equilibrium $\\xi_t$")
    axes[0].plot(static_mean, color=RED, lw=1.2, ls="--", label="static rolling mean")
    axes[0].axvline(700, color=GRAY, ls=":", lw=1.0)
    axes[0].text(705, axes[0].get_ylim()[1] * 0.9, "equilibrium shifts", fontsize=8.5, color=GRAY)
    axes[0].set_ylabel("spread")
    axes[0].legend(loc="upper left", ncol=3)
    axes[0].set_title("A moving baseline avoids reading structural breaks as extreme deviations")

    axes[1].plot(static_z, color=RED, lw=1.0, label="single-factor z-score")
    axes[1].plot(two_z, color=GREEN, lw=1.0, label=r"two-factor $z_t=\chi_t/\sigma_{fast}$")
    axes[1].axhline(2.0, color=GRAY, ls=":", lw=1.0)
    axes[1].axhline(-2.0, color=GRAY, ls=":", lw=1.0)
    axes[1].axvline(700, color=GRAY, ls=":", lw=1.0)
    axes[1].set_ylabel("standardized distance")
    axes[1].set_xlabel("15-minute bar")
    axes[1].legend(loc="upper left", ncol=2)

    fig.tight_layout()
    fig.savefig(OUT / "fig3_static_vs_two_factor.png", bbox_inches="tight")
    plt.close(fig)


def pd_rolling_mean(x, win):
    s = pd_series(x)
    return s.rolling(win, min_periods=win).mean().to_numpy()


def pd_rolling_std(x, win):
    s = pd_series(x)
    return s.rolling(win, min_periods=win).std().to_numpy()


def pd_series(x):
    import pandas as pd

    return pd.Series(x)


def wilder_adx(close_like, period=14):
    d = np.diff(close_like, prepend=close_like[0])
    tr = np.abs(d)
    plus_dm = np.where(d > 0, d, 0.0)
    minus_dm = np.where(d < 0, -d, 0.0)

    def wilder(x):
        out = np.empty_like(x, dtype=float)
        out[:period] = np.nan
        out[period - 1] = np.nansum(x[:period])
        for i in range(period, len(x)):
            out[i] = out[i - 1] - out[i - 1] / period + x[i]
        return out

    tr_s = wilder(tr)
    plus_s = wilder(plus_dm)
    minus_s = wilder(minus_dm)
    plus_di = 100 * plus_s / np.where(tr_s == 0, np.nan, tr_s)
    minus_di = 100 * minus_s / np.where(tr_s == 0, np.nan, tr_s)
    dx = 100 * np.abs(plus_di - minus_di) / np.where(plus_di + minus_di == 0, np.nan, plus_di + minus_di)
    adx = np.full_like(dx, np.nan)
    valid = np.isfinite(dx)
    if valid.sum() >= period:
        first = np.flatnonzero(valid)[period - 1]
        adx[first] = np.nanmean(dx[first - period + 1 : first + 1])
        for i in range(first + 1, len(dx)):
            if np.isfinite(dx[i]):
                adx[i] = (adx[i - 1] * (period - 1) + dx[i]) / period
    return adx, plus_di, minus_di


def fig_signal_geometry():
    rng = np.random.default_rng(21)
    n = 1600
    xi = ou_path(n, 0.0006, 0.0, 0.03, rng=rng)
    chi = ou_path(n, 0.014, 0.0, 0.8, rng=rng)
    # Inject one clean exhaustion-and-reversion episode for readability.
    t0 = 880
    bump = np.exp(-0.5 * ((np.arange(n) - t0) / 55.0) ** 2)
    chi += 2.4 * bump * np.sin(np.linspace(0, np.pi, n))
    spread = xi + chi
    fast_std = np.sqrt(2 * 0.014)
    z = chi / fast_std

    adx, plus_di, minus_di = wilder_adx(spread, period=14)
    entry_idx = t0 + 45
    exit_candidates = np.flatnonzero((np.arange(n) > entry_idx) & (np.sign(chi) != np.sign(chi[entry_idx])))
    exit_idx = int(exit_candidates[0]) if len(exit_candidates) else n - 1

    fig, axes = plt.subplots(3, 1, figsize=(10.5, 7.0), sharex=True)
    axes[0].plot(spread, color=BLUE, lw=1.0, label=r"$S_t$")
    axes[0].plot(xi, color=GREEN, lw=1.4, label=r"$\xi_t$ equilibrium")
    axes[0].axvline(entry_idx, color=GREEN, ls="--", lw=1.3)
    axes[0].axvline(exit_idx, color=RED, ls="--", lw=1.3)
    axes[0].text(entry_idx + 8, axes[0].get_ylim()[1] * 0.92, "entry", color=GREEN, fontsize=9)
    axes[0].text(exit_idx + 8, axes[0].get_ylim()[1] * 0.78, "exit", color=RED, fontsize=9)
    axes[0].set_ylabel("spread")
    axes[0].legend(loc="upper left", ncol=2)
    axes[0].set_title("Signal geometry: enter after shock exhaustion, exit as the fast component reverts")

    axes[1].plot(z, color=ORANGE, lw=1.0)
    axes[1].axhline(2.0, color=GRAY, ls=":", lw=1.0)
    axes[1].axhline(-2.0, color=GRAY, ls=":", lw=1.0)
    axes[1].axhline(0.0, color=GRAY, lw=0.7, ls=":")
    axes[1].axvline(entry_idx, color=GREEN, ls="--", lw=1.3)
    axes[1].axvline(exit_idx, color=RED, ls="--", lw=1.3)
    axes[1].set_ylabel(r"$z_t=\chi_t/\sigma_{fast}$")
    axes[1].fill_between(np.arange(n), z, 0, where=z > 0, color=ORANGE, alpha=0.12)
    axes[1].fill_between(np.arange(n), z, 0, where=z < 0, color=BLUE, alpha=0.12)

    axes[2].plot(adx, color=PURPLE, lw=1.4, label="ADX")
    axes[2].plot(plus_di, color=GREEN, lw=1.0, label="+DI")
    axes[2].plot(minus_di, color=RED, lw=1.0, label="-DI")
    axes[2].axhline(40, color=GRAY, ls=":", lw=1.0)
    axes[2].axvline(entry_idx, color=GREEN, ls="--", lw=1.3)
    axes[2].axvline(exit_idx, color=RED, ls="--", lw=1.3)
    axes[2].set_ylabel("trend / directional index")
    axes[2].set_xlabel("15-minute bar")
    axes[2].legend(loc="upper left", ncol=3)

    fig.tight_layout()
    fig.savefig(OUT / "fig4_signal_geometry.png", bbox_inches="tight")
    plt.close(fig)


def fig_adx_exhaustion():
    rng = np.random.default_rng(31)
    n = 1600
    xi = ou_path(n, 0.0006, 0.0, 0.03, rng=rng)
    chi = ou_path(n, 0.014, 0.0, 0.8, rng=rng)
    t0 = 860
    bump = np.exp(-0.5 * ((np.arange(n) - t0) / 60.0) ** 2)
    chi += 2.6 * bump * np.sin(np.linspace(0, np.pi, n))
    spread = xi + chi
    z = chi / np.sqrt(2 * 0.014)
    adx, plus_di, minus_di = wilder_adx(spread, period=14)

    window = slice(t0 - 80, t0 + 320)
    peak_idx = t0 + int(np.nanargmax(adx[window]))
    rollover_candidates = np.flatnonzero(
        (np.arange(n) > peak_idx) & (adx < np.roll(adx, 1)) & (adx > 40) & np.isfinite(z)
    )
    rollover_idx = int(rollover_candidates[0]) if len(rollover_candidates) else peak_idx + 5
    entry_candidates = np.flatnonzero((np.arange(n) >= rollover_idx) & (np.abs(z) >= 2.0))
    entry_idx = int(entry_candidates[0]) if len(entry_candidates) else rollover_idx
    sign_changes = np.flatnonzero((np.arange(n) > entry_idx) & (np.sign(chi) != np.sign(chi[entry_idx])))
    exit_idx = int(sign_changes[0]) if len(sign_changes) else n - 1

    fig, axes = plt.subplots(2, 1, figsize=(10.5, 6.2), sharex=True)
    axes[0].plot(z, color=ORANGE, lw=1.2)
    axes[0].axhline(2.0, color=GRAY, ls=":", lw=1.0)
    axes[0].axhline(-2.0, color=GRAY, ls=":", lw=1.0)
    axes[0].axhline(0.0, color=GRAY, lw=0.7, ls=":")
    axes[0].axvline(peak_idx, color=PURPLE, ls="--", lw=1.1)
    axes[0].axvline(entry_idx, color=GREEN, ls="--", lw=1.4)
    axes[0].axvline(exit_idx, color=RED, ls="--", lw=1.4)
    axes[0].text(peak_idx + 6, axes[0].get_ylim()[1] * 0.9, "ADX peak", color=PURPLE, fontsize=9)
    axes[0].text(entry_idx + 6, axes[0].get_ylim()[1] * 0.72, "entry", color=GREEN, fontsize=9)
    axes[0].text(exit_idx + 6, axes[0].get_ylim()[1] * 0.55, "exit", color=RED, fontsize=9)
    axes[0].set_ylabel(r"$z_t=\chi_t/\sigma_{fast}$")
    axes[0].set_title("ADX as a non-parametric momentum-exhaustion filter")

    axes[1].plot(adx, color=PURPLE, lw=1.8, label="ADX")
    axes[1].plot(plus_di, color=GREEN, lw=0.9, alpha=0.8, label="+DI")
    axes[1].plot(minus_di, color=RED, lw=0.9, alpha=0.8, label="-DI")
    axes[1].axhline(40, color=GRAY, ls=":", lw=1.1)
    axes[1].axvspan(peak_idx, entry_idx, color=GREEN, alpha=0.08)
    axes[1].axvline(peak_idx, color=PURPLE, ls="--", lw=1.1)
    axes[1].axvline(entry_idx, color=GREEN, ls="--", lw=1.4)
    axes[1].axvline(exit_idx, color=RED, ls="--", lw=1.4)
    axes[1].set_ylabel("trend / directional index")
    axes[1].set_xlabel("15-minute bar")
    axes[1].legend(loc="upper left", ncol=3)

    fig.tight_layout()
    fig.savefig(OUT / "fig5_adx_exhaustion.png", bbox_inches="tight")
    plt.close(fig)


def fig_results():
    fig, ax = plt.subplots(figsize=(9.6, 5.6))
    labels = ["single-factor OU\n(grid-searched)", "two-factor Kalman\n(fixed ADX rules)"]
    sharpes = [0.89, 1.24]
    colors = [GRAY, GREEN]
    bars = ax.bar(labels, sharpes, color=colors, width=0.52)
    for bar, val in zip(bars, sharpes, strict=True):
        ax.text(bar.get_x() + bar.get_width() / 2, val + 0.03, f"{val:.2f}", ha="center", fontsize=12, fontweight="bold")
    ax.annotate("+0.35 gross Sharpe", xy=(1, 1.24), xytext=(0.55, 1.42), arrowprops=dict(arrowstyle="->", color=RED), fontsize=10, color=RED)
    ax.set_ylabel("annualized gross Sharpe ratio")
    ax.set_ylim(0, 1.55)
    ax.set_title("Reported out-of-sample result: WTI/Brent, Jan 2021 - Dec 2024")
    ax.text(
        0.02,
        0.03,
        "~800 round-trip trades; gross of bid-ask, slippage, off-hours liquidity, and roll costs.",
        transform=ax.transAxes,
        fontsize=9,
        color="#444444",
    )
    fig.tight_layout()
    fig.savefig(OUT / "fig6_results.png", bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    fig_architecture()
    fig_two_factor()
    fig_static_vs_two_factor()
    fig_signal_geometry()
    fig_adx_exhaustion()
    fig_results()
    print(f"wrote figures to {OUT}")
