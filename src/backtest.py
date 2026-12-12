"""
Self-written backtester (no external backtesting/trading libraries).

Timing convention (prevents lookahead):
  - The strategy decides target_w[t] using information up to the CLOSE of day t.
  - The order is filled at the OPEN of day t+1.
  - Equity is marked to market at every close.

Costs: 0.15% (fee + slippage combined) of traded notional on EVERY transaction,
i.e. each buy, sell or resize pays cost_rate * |units traded| * fill price.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

COST_RATE = 0.0015
CAPITAL = 100_000.0


@dataclass
class Result:
    daily: pd.DataFrame       # equity, units, weight, costs per day
    trades: pd.DataFrame      # one row per round-trip trade (decision log)
    signals: pd.DataFrame     # the strategy frame that produced it


def run(df: pd.DataFrame, sig: pd.DataFrame, cost_rate: float = COST_RATE,
        capital: float = CAPITAL) -> Result:
    o = df["open"].to_numpy(float); c = df["close"].to_numpy(float)
    tw = sig["target_w"].to_numpy(float)
    reasons = sig["reason"].to_numpy(object)
    n = len(df); idx = df.index

    cash = capital; units = 0.0
    eq = np.empty(n); un = np.empty(n); cost_day = np.zeros(n); traded_notional = np.zeros(n)

    trades: list[dict] = []
    cur: dict | None = None

    for t in range(n):
        # 1) execute yesterday's decision at today's open
        # Only trade when the strategy CHANGES its target weight. Holding a
        # constant target does not rebalance daily (that would pay costs on drift).
        if t > 0 and (t == 1 or tw[t - 1] != tw[t - 2]):
            w_target = tw[t - 1]
            eq_open = cash + units * o[t]
            new_units = w_target * eq_open / o[t] if eq_open > 0 else 0.0
            d_units = new_units - units
            if abs(d_units) * o[t] > 1e-9:
                fee = cost_rate * abs(d_units) * o[t]
                cash -= d_units * o[t] + fee
                cost_day[t] = fee
                traded_notional[t] = abs(d_units) * o[t]

                # ---- trade bookkeeping (round trips) ----
                opening = units == 0 and new_units != 0
                closing = units != 0 and (new_units == 0 or np.sign(new_units) != np.sign(units))
                if closing and cur is not None:
                    close_units = -units
                    cur["cash_flow"] += -close_units * o[t]
                    cur["costs"] += fee if new_units == 0 else fee * abs(units) / abs(d_units)
                    cur.update(exit_date=idx[t], exit_price=o[t],
                               exit_reason=reasons[t - 1] or "EXIT")
                    cur["net_pnl"] = cur["cash_flow"] - cur["costs"]
                    cur["gross_pnl"] = cur["cash_flow"]
                    cur["holding_days"] = (cur["exit_date"] - cur["entry_date"]).days
                    trades.append(cur); cur = None
                if opening or (closing and new_units != 0):
                    open_units = new_units
                    entry_fee = fee if opening else fee * abs(new_units) / abs(d_units)
                    s = sig.iloc[t - 1]
                    cur = dict(entry_date=idx[t], side="LONG" if new_units > 0 else "SHORT",
                               entry_price=o[t], entry_weight=w_target,
                               entry_reason=reasons[t - 1] or "ENTRY",
                               signal_z=s.get("z", np.nan), vr=s.get("vr", np.nan),
                               vr_z=s.get("vr_z", np.nan), vol_ann=s.get("vol_ann", np.nan),
                               leg=s.get("leg", ""), rr=s.get("rr", np.nan),
                               ou_halflife=s.get("ou_halflife", np.nan), ou_df_t=s.get("ou_df_t", np.nan),
                               cash_flow=-open_units * o[t], costs=entry_fee, n_resizes=0)
                elif cur is not None and not closing:      # resize inside a trade
                    cur["cash_flow"] += -d_units * o[t]
                    cur["costs"] += fee
                    cur["n_resizes"] += 1
                units = new_units

        # 2) mark to market at the close
        eq[t] = cash + units * c[t]
        un[t] = units

    # an open trade at the end is reported separately (not a closed trade)
    open_trade = None
    if cur is not None:
        cur.update(exit_date=pd.NaT, exit_price=c[-1], exit_reason="OPEN_AT_END")
        cur["gross_pnl"] = cur["cash_flow"] + units * c[-1]
        cur["net_pnl"] = cur["gross_pnl"] - cur["costs"]
        cur["holding_days"] = (idx[-1] - cur["entry_date"]).days
        open_trade = cur

    daily = pd.DataFrame({"equity": eq, "units": un, "price": c,
                          "weight": un * c / np.where(eq != 0, eq, np.nan),
                          "cost": cost_day, "traded_notional": traded_notional}, index=idx)
    daily["ret"] = daily["equity"].pct_change().fillna(0.0)

    cols = ["entry_date", "exit_date", "side", "entry_price", "exit_price", "entry_weight",
            "holding_days", "gross_pnl", "costs", "net_pnl", "entry_reason", "exit_reason",
            "signal_z", "vr", "vr_z", "vol_ann", "leg", "rr", "ou_halflife", "ou_df_t", "n_resizes"]
    tr = pd.DataFrame(trades + ([open_trade] if open_trade else []))
    if len(tr):
        tr["closed"] = tr["exit_reason"] != "OPEN_AT_END"
        tr["return_pct"] = 100 * (tr["exit_price"] / tr["entry_price"] - 1) * np.where(tr["side"] == "LONG", 1, -1)
        tr = tr[cols + ["closed", "return_pct"]]
    else:
        tr = pd.DataFrame(columns=cols + ["closed", "return_pct"])
    return Result(daily=daily, trades=tr, signals=sig)
