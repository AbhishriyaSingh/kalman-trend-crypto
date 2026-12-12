"""Performance metrics required by the problem statement (plus a few extras)."""
from __future__ import annotations

import numpy as np
import pandas as pd

ANN = 365  # crypto trades every day


def drawdown(equity: pd.Series) -> pd.Series:
    return equity / equity.cummax() - 1.0


def _underwater_spells(equity: pd.Series) -> tuple[int, int]:
    """(longest underwater spell in days, longest completed time-to-recovery in days)."""
    peak = equity.cummax()
    under = equity < peak
    longest, longest_rec, start = 0, 0, None
    for d, u in under.items():
        if u and start is None:
            start = d
        elif not u and start is not None:
            span = (d - start).days
            longest = max(longest, span); longest_rec = max(longest_rec, span)
            start = None
    if start is not None:
        longest = max(longest, (equity.index[-1] - start).days)
    return longest, longest_rec


def perf(daily: pd.DataFrame, trades: pd.DataFrame, price: pd.Series,
         start=None, end=None, btc_price: pd.Series | None = None) -> dict:
    d = daily.loc[start:end]
    px = price.loc[start:end]
    eq = d["equity"]
    rets = eq.pct_change().dropna()
    years = max((eq.index[-1] - eq.index[0]).days / 365.25, 1e-9)

    sd = rets.std()
    downside = np.sqrt((np.minimum(rets, 0) ** 2).mean())
    total_ret = eq.iloc[-1] / eq.iloc[0] - 1
    cagr = (1 + total_ret) ** (1 / years) - 1
    dd = drawdown(eq)
    uw, rec = _underwater_spells(eq)

    t = trades.copy()
    if len(t):
        t = t[t["closed"]]
        t = t[(t["exit_date"] >= eq.index[0]) & (t["exit_date"] <= eq.index[-1])]
    wins = t[t["net_pnl"] > 0] if len(t) else t
    losses = t[t["net_pnl"] <= 0] if len(t) else t

    bh = px.iloc[-1] / px.iloc[0] - 1
    m = {
        "start": str(eq.index[0].date()), "end": str(eq.index[-1].date()),
        "Net Profit (USDT, equity)": eq.iloc[-1] - eq.iloc[0],
        "Total Return %": 100 * total_ret,
        "CAGR %": 100 * cagr,
        "Gross Profit (USDT)": wins["net_pnl"].sum() if len(t) else 0.0,
        "Gross Loss (USDT)": losses["net_pnl"].sum() if len(t) else 0.0,
        "Net Profit (USDT, closed trades)": t["net_pnl"].sum() if len(t) else 0.0,
        "Total Closed Trades": int(len(t)),
        "Win Rate %": 100 * len(wins) / len(t) if len(t) else np.nan,
        "Average Winning Trade (USDT)": wins["net_pnl"].mean() if len(wins) else np.nan,
        "Average Losing Trade (USDT)": losses["net_pnl"].mean() if len(losses) else np.nan,
        "Largest Winning Trade (USDT)": wins["net_pnl"].max() if len(wins) else np.nan,
        "Largest Losing Trade (USDT)": losses["net_pnl"].min() if len(losses) else np.nan,
        "Profit Factor": (wins["net_pnl"].sum() / -losses["net_pnl"].sum())
                         if len(losses) and losses["net_pnl"].sum() < 0 else np.nan,
        "Max Drawdown %": 100 * dd.min(),
        "Longest Underwater (days)": uw,
        "Longest Completed Recovery (days)": rec,
        "Sharpe Ratio": np.sqrt(ANN) * rets.mean() / sd if sd > 0 else np.nan,
        "Sortino Ratio": np.sqrt(ANN) * rets.mean() / downside if downside > 0 else np.nan,
        "Calmar Ratio": cagr / abs(dd.min()) if dd.min() < 0 else np.nan,
        "Annual Volatility %": 100 * sd * np.sqrt(ANN),
        "Average Holding Duration (days)": t["holding_days"].mean() if len(t) else np.nan,
        "Maximum Holding Duration (days)": t["holding_days"].max() if len(t) else np.nan,
        "Time in Market %": 100 * (d["units"].abs() > 0).mean(),
        "Total Costs Paid (USDT)": d["cost"].sum(),
        "Buy-and-Hold Return % (this asset)": 100 * bh,
    }
    if btc_price is not None:
        b = btc_price.loc[eq.index[0]:eq.index[-1]]
        m["Buy-and-Hold Return % (BTC)"] = 100 * (b.iloc[-1] / b.iloc[0] - 1)
    q = quarterly(daily.loc[start:end], px)
    m["Quarters Beating B&H %"] = 100 * q["beat"].mean() if len(q) else np.nan
    return m


def quarterly(daily: pd.DataFrame, price: pd.Series) -> pd.DataFrame:
    """Return of the strategy vs buy-and-hold in every calendar quarter."""
    eq = daily["equity"]
    s = eq.resample("QE").last(); s0 = eq.resample("QE").first()
    p = price.resample("QE").last(); p0 = price.resample("QE").first()
    # use previous quarter's close as base where available (true quarter return)
    base_s = s.shift(1).fillna(s0); base_p = p.shift(1).fillna(p0)
    out = pd.DataFrame({"strategy_%": 100 * (s / base_s - 1), "buy_hold_%": 100 * (p / base_p - 1)})
    out["excess_%"] = out["strategy_%"] - out["buy_hold_%"]
    out["beat"] = out["strategy_%"] > out["buy_hold_%"]
    out.index = [f"{d.year}Q{d.quarter}" for d in out.index]
    return out
