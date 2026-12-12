"""Static figures for the report (matplotlib)."""
from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

# palette (validated reference palette: categorical slots 1-2, blue<->red diverging)
STRAT = "#2a78d6"     # strategy
BENCH = "#eb6834"     # buy & hold
NEG = "#e34948"
SURF = "#fcfcfb"; INK = "#0b0b0b"; INK2 = "#52514e"; GRID = "#e4e3df"; SHADE = "#f0efec"

plt.rcParams.update({
    "figure.facecolor": SURF, "axes.facecolor": SURF, "savefig.facecolor": SURF,
    "axes.edgecolor": GRID, "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6,
    "axes.spines.top": False, "axes.spines.right": False,
    "font.size": 10, "axes.titlesize": 12, "axes.titleweight": "bold", "axes.titlecolor": INK,
    "legend.frameon": False, "lines.linewidth": 2, "axes.axisbelow": True,
})


def _oos(ax, test_start, xmax):
    if test_start is None:
        return
    ax.axvspan(pd.Timestamp(test_start), xmax, color=SHADE, zorder=0, lw=0)
    ax.text(pd.Timestamp(test_start), 1.0, "  out-of-sample", transform=ax.get_xaxis_transform(),
            va="top", ha="left", color=INK2, fontsize=9)


def equity(daily, bh_daily, title, path, test_start=None):
    fig, ax = plt.subplots(figsize=(10, 4.2))
    _oos(ax, test_start, daily.index[-1])
    ax.plot(daily.index, daily["equity"], color=STRAT, label="Hybrid strategy")
    ax.plot(bh_daily.index, bh_daily["equity"], color=BENCH, label="Buy & hold", lw=1.6)
    ax.set_yscale("log"); ax.set_ylabel("Equity (USDT, log scale)")
    ax.set_title(title); ax.legend(loc="upper left")
    fig.tight_layout(); fig.savefig(path, dpi=150); plt.close(fig)


def drawdowns(daily, bh_daily, title, path, test_start=None):
    fig, ax = plt.subplots(figsize=(10, 3.2))
    _oos(ax, test_start, daily.index[-1])
    for d, col, lab in ((bh_daily, BENCH, "Buy & hold"), (daily, STRAT, "Hybrid strategy")):
        dd = 100 * (d["equity"] / d["equity"].cummax() - 1)
        ax.plot(dd.index, dd, color=col, label=lab, lw=1.6)
    ax.set_ylabel("Drawdown %"); ax.set_title(title); ax.legend(loc="lower left")
    fig.tight_layout(); fig.savefig(path, dpi=150); plt.close(fig)


def signal_panel(df, sig, daily, p, title, path):
    fig, axes = plt.subplots(3, 1, figsize=(10, 8.4), sharex=True,
                             gridspec_kw={"height_ratios": [2.2, 1.1, 1.1]})
    ax = axes[0]
    leg = sig["leg"].astype(str)
    trend = leg.str.contains("trend").to_numpy(); ou = leg.str.contains("ou").to_numpy()
    ax.fill_between(df.index, 0, 1, where=trend, color="#cde2fb", transform=ax.get_xaxis_transform(),
                    lw=0, label="Trend leg on")
    ax.fill_between(df.index, 0, 1, where=ou & ~trend, color="#fbdccd", transform=ax.get_xaxis_transform(),
                    lw=0, label="OU dip leg on")
    ax.plot(df.index, df["close"], color=INK2, lw=1.0, label="Close")
    ax.plot(df.index, np.exp(sig["level"]), color=STRAT, lw=1.6, label="Kalman level")
    ax.set_yscale("log"); ax.set_ylabel("Price (log)"); ax.set_title(title)
    ax.legend(loc="upper left", ncol=4, fontsize=8)

    ax = axes[1]
    ax.plot(df.index, sig["z"], color=STRAT, lw=1.2)
    ax.axhline(p.z_entry, color=INK2, ls="--", lw=1); ax.axhline(p.z_exit, color=INK2, ls=":", lw=1)
    ax.text(1.0, p.z_entry, f" entry {p.z_entry:g}", va="center", ha="left", color=INK2, fontsize=8,
            transform=ax.get_yaxis_transform())
    ax.text(1.0, p.z_exit, f" exit {p.z_exit:g}", va="center", ha="left", color=INK2, fontsize=8,
            transform=ax.get_yaxis_transform())
    ax.set_ylabel("Trend t-stat z")

    ax = axes[2]
    ax.plot(df.index, sig["ou_halflife"], color=INK, lw=0.9)
    ok = (sig["ou_df_t"] < p.ou_df_crit).to_numpy()
    ax.fill_between(df.index, 0, 1, where=ok, color=SHADE, transform=ax.get_xaxis_transform(), lw=0)
    if (sig["ou_halflife"] > 0).any():
        ax.set_yscale("log")
    ax.set_ylabel("OU half-life (days)")
    ax.set_title("Fitted OU half-life of the deviation (shaded = Dickey-Fuller rejects unit root)",
                 fontsize=10)
    fig.tight_layout(); fig.savefig(path, dpi=150); plt.close(fig)


def ou_panel(df, sig, trades, title, path, test_start=None):
    """Deviation X = log P - Kalman level, with every Leung-Li trade's frozen
    entry (d*), take-profit (b*) and stop (L) levels drawn over its life."""
    fig, ax = plt.subplots(figsize=(10, 3.8))
    _oos(ax, test_start, df.index[-1])
    ax.plot(df.index, 100 * sig["dev"], color=INK2, lw=0.9, label="X = log P − Kalman level (%)")
    t = trades[trades["entry_reason"].str.contains("ENTRY_OU", na=False)] if len(trades) else trades
    for _, r in t.iterrows():
        d0 = df.index[df.index.get_loc(r["entry_date"]) - 1]          # decision day
        d1 = r["exit_date"] if pd.notna(r["exit_date"]) else df.index[-1]
        th, s = sig.at[d0, "ou_theta"], sig.at[d0, "ou_s"]
        if not np.isfinite(th):
            continue
        for lvl, col in (("ou_b", STRAT), ("ou_L", NEG)):
            ax.plot([d0, d1], [100 * (th + s * sig.at[d0, lvl])] * 2, color=col, lw=1.6)
        ax.plot([d0], [100 * sig.at[d0, "dev"]], marker="^", color=STRAT, ms=6)
    ax.plot([], [], color=STRAT, label="take-profit b*"); ax.plot([], [], color=NEG, label="stop-loss L")
    ax.set_ylabel("% deviation"); ax.set_title(title); ax.legend(loc="lower left", ncol=3, fontsize=8)
    fig.tight_layout(); fig.savefig(path, dpi=150); plt.close(fig)


def quarterly_bars(q: pd.DataFrame, title, path):
    fig, ax = plt.subplots(figsize=(10, 3.6))
    cols = [STRAT if v >= 0 else NEG for v in q["excess_%"]]
    ax.bar(range(len(q)), q["excess_%"], color=cols, width=0.7)
    ax.axhline(0, color=INK2, lw=0.8)
    ax.set_xticks(range(len(q))); ax.set_xticklabels(q.index, rotation=60, fontsize=8)
    ax.set_ylabel("Strategy − B&H (pp)")
    ax.set_title(f"{title}  —  beat B&H in {q['beat'].sum()}/{len(q)} quarters")
    fig.tight_layout(); fig.savefig(path, dpi=150); plt.close(fig)


def heatmap(grid: pd.DataFrame, chosen: tuple, title, path):
    fig, ax = plt.subplots(figsize=(6.4, 4.4))
    im = ax.imshow(grid.to_numpy(), cmap="Blues", aspect="auto", origin="lower")
    ax.set_xticks(range(grid.shape[1])); ax.set_xticklabels(grid.columns)
    ax.set_yticks(range(grid.shape[0])); ax.set_yticklabels([f"{v:g}" for v in grid.index])
    ax.set_xlabel("z_entry"); ax.set_ylabel("q_slope"); ax.grid(False)
    vmax = np.nanmax(grid.to_numpy())
    for i in range(grid.shape[0]):
        for j in range(grid.shape[1]):
            v = grid.iat[i, j]
            ax.text(j, i, f"{v:.2f}", ha="center", va="center", fontsize=8,
                    color="white" if v > 0.6 * vmax else INK)
    i, j = list(grid.index).index(chosen[0]), list(grid.columns).index(chosen[1])
    ax.add_patch(plt.Rectangle((j - .5, i - .5), 1, 1, fill=False, ec=NEG, lw=2))
    fig.colorbar(im, ax=ax, label="Train Sharpe")
    ax.set_title(title)
    fig.tight_layout(); fig.savefig(path, dpi=150); plt.close(fig)


def trade_hist(trades: pd.DataFrame, title, path):
    t = trades[trades["closed"]]
    if not len(t):
        return
    fig, ax = plt.subplots(figsize=(7, 3.4))
    vals = t["return_pct"]
    bins = np.linspace(vals.min(), vals.max(), 25)
    ax.hist(vals[vals > 0], bins=bins, color=STRAT, label="Winning trades")
    ax.hist(vals[vals <= 0], bins=bins, color=NEG, label="Losing trades")
    ax.set_xlabel("Trade return % (price move, before costs)"); ax.set_ylabel("Count")
    ax.set_title(title); ax.legend()
    fig.tight_layout(); fig.savefig(path, dpi=150); plt.close(fig)
