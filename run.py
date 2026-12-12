"""
Hybrid Kalman-trend + Leung-Li optimal mean-reversion strategy for BTC/USDT and
ETH/USDT — full pipeline.

Usage
  python run.py --download                 # fetch 2021-2025 daily data from Binance, then run
  python run.py --data-dir data            # use data/BTCUSDT_1d.csv and data/ETHUSDT_1d.csv
  python run.py --synthetic                # pipeline test on fake data (results meaningless)

  # evaluate frozen parameters on new / hidden data:
  python run.py --apply-params results/BTCUSDT/params.json --data hidden_btc.csv --symbol BTCUSDT

Outputs per asset in results/<SYMBOL>/ :
  summary.md, metrics.csv, trades.csv (decision log), quarterly.csv, ablation.csv,
  baselines.csv, sensitivity.csv, diagnostics.csv, grid_train_sharpe.csv,
  params.json, data_quality.json, daily.csv, figures/*.png
"""
from __future__ import annotations

import argparse
import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

from src import data as D
from src import plots as PL
from src.backtest import run as backtest
from src.indicators import variance_ratio_full, dfa_hurst
from src.metrics import perf, quarterly
from src.strategy import Params, hybrid_strategy, ensemble_strategy, buy_and_hold, tsmom, donchian, bollinger_mr, sma_cross

SYMBOLS = ["BTCUSDT", "ETHUSDT"]
TRAIN_END = "2023-12-31"
TEST_START = "2024-01-01"
GRID_Q = [1e-4, 3e-4, 1e-3, 3e-3, 1e-2, 3e-2]
GRID_Z = [0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 3.5]
GRID_X = [0.0, -0.5, -1.0]          # trend-leg exit threshold z_exit
GRID_W = [45, 60, 90, 120]
LEGS = {"trend only": dict(use_trend=True, use_ou=False),
        "OU only": dict(use_trend=False, use_ou=True),
        "trend + OU": dict(use_trend=True, use_ou=True)}
KEY = ["CAGR %", "Sharpe Ratio", "Sortino Ratio", "Max Drawdown %", "Total Closed Trades",
       "Win Rate %", "Time in Market %", "Quarters Beating B&H %", "Total Costs Paid (USDT)"]


def periods(df: pd.DataFrame, warmup: int) -> dict:
    s = df.index[warmup]
    return {"train": (s, TRAIN_END), "test": (TEST_START, df.index[-1]), "full": (s, df.index[-1])}


def diagnostics(df: pd.DataFrame) -> pd.DataFrame:
    """Market-efficiency diagnostics per year.

    VR(k): Lo-MacKinlay variance ratio with robust z*.
    H_returns: DFA Hurst exponent of daily returns (Bariviera 2017).
    H_null: mean DFA Hurst of 200 random shuffles of the same returns
            (removes any memory -> the small-sample value of H under a random walk).
    H_range_vol: DFA Hurst of log(high/low), Bariviera's volatility proxy.
    """
    r = np.log(df["close"]).diff().dropna()
    rv = np.log(df["high"] / df["low"]).reindex(r.index)
    rng = np.random.default_rng(0)
    rows = []
    for label, rr in [("ALL", r)] + [(str(y), r[r.index.year == y]) for y in sorted(set(r.index.year))]:
        x = rr.to_numpy()
        row = {"period": label, "n_days": len(rr), "ann_vol_%": 100 * rr.std() * np.sqrt(365),
               "lag1_autocorr": rr.autocorr(1),
               "H_returns": dfa_hurst(x),
               "H_null(shuffled)": float(np.mean([dfa_hurst(rng.permutation(x)) for _ in range(200)])),
               "H_range_vol": dfa_hurst(rv.loc[rr.index].to_numpy())}
        for k in (2, 5, 10, 20):
            vr, z = variance_ratio_full(rr, k)
            row[f"VR({k})"] = vr; row[f"z*({k})"] = z
        rows.append(row)
    return pd.DataFrame(rows)


def eda_by_year(frames: dict) -> pd.DataFrame:
    """Calendar-year EDA per asset: return, volatility, max drawdown, worst day,
    excess kurtosis (fat tails), autocorrelation of |returns| (volatility clustering), CVaR 5%."""
    rows = []
    for sym, df in frames.items():
        r = np.log(df["close"]).diff().dropna()
        for y in ["ALL"] + sorted(set(r.index.year)):
            rr = r if y == "ALL" else r[r.index.year == y]
            eq = np.exp(rr.cumsum())
            rows.append(dict(asset=sym[:3], year=y, ret=100 * (np.exp(rr.sum()) - 1),
                             vol=100 * rr.std() * np.sqrt(365), maxdd=100 * (eq / eq.cummax() - 1).min(),
                             worst_day=100 * (np.exp(rr.min()) - 1), kurt=rr.kurt(),
                             acf_abs1=rr.abs().autocorr(1), acf_abs10=rr.abs().autocorr(10),
                             cvar5=100 * rr[rr <= rr.quantile(0.05)].mean()))
    return pd.DataFrame(rows).round(2)


def grid_search(df, base: Params, train) -> tuple[pd.DataFrame, pd.DataFrame, tuple]:
    """Train-period Sharpe of the FINAL strategy over (q_slope, z_entry, z_exit).
    For each z_exit, smooth over the 3x3 (q_slope, z_entry) neighbourhood and pick
    the centre of the best plateau, not the single best cell."""
    best = None
    for zx in GRID_X:
        g = pd.DataFrame(index=GRID_Q, columns=GRID_Z, dtype=float)
        for q in GRID_Q:
            for z in GRID_Z:
                p = replace(base, q_slope=q, z_entry=z, z_exit=zx)
                res = backtest(df, ensemble_strategy(df, p, GRID_W))
                g.loc[q, z] = perf(res.daily, res.trades, df["close"], *train)["Sharpe Ratio"]
        a = g.to_numpy()
        smooth = np.full_like(a, np.nan)
        for i in range(a.shape[0]):
            for j in range(a.shape[1]):
                smooth[i, j] = np.nanmean(a[max(i - 1, 0):i + 2, max(j - 1, 0):j + 2])
        i, j = np.unravel_index(np.nanargmax(smooth), a.shape)
        print(f"    z_exit={zx:+.1f}: best plateau train Sharpe {smooth[i, j]:.2f} at q={GRID_Q[i]:g}, z={GRID_Z[j]}")
        if best is None or smooth[i, j] > best[0]:
            best = (smooth[i, j], g, pd.DataFrame(smooth, index=g.index, columns=g.columns),
                    (GRID_Q[i], GRID_Z[j], zx))
    return best[1], best[2], best[3]


def summarize(res, df, pr, btc_close):
    return {k: perf(res.daily, res.trades, df["close"], *pr[k], btc_price=btc_close) for k in pr}


def run_asset(sym: str, df: pd.DataFrame, out: Path, btc_close: pd.Series, base: Params,
              dq: dict | None = None) -> dict:
    out.mkdir(parents=True, exist_ok=True); (out / "figures").mkdir(exist_ok=True)
    pr = periods(df, base.warmup)
    print(f"\n=== {sym}: {df.index[0].date()} -> {df.index[-1].date()} ({len(df)} days)")

    # 1) diagnostics
    diag = diagnostics(df); diag.to_csv(out / "diagnostics.csv", index=False)

    # 2) parameter choice on TRAIN only
    g, gs, (q_best, z_best, zx_best) = grid_search(df, base, pr["train"])
    g.to_csv(out / "grid_train_sharpe.csv"); gs.to_csv(out / "grid_train_sharpe_plateau.csv")
    p = replace(base, q_slope=q_best, z_entry=z_best, z_exit=zx_best)
    print(f"  stage 1 chosen on train: q_slope={q_best:g}, z_entry={z_best}, z_exit={zx_best}")
    if q_best in (GRID_Q[0], GRID_Q[-1]) or z_best in (GRID_Z[0], GRID_Z[-1]):
        print("  WARNING: chosen parameters sit on the edge of the grid -> consider widening it")

    # stage 2: OU window (dip leg alone), train only
    rows = []
    for wdw in GRID_W:
        rv = backtest(df, hybrid_strategy(df, replace(p, use_trend=False, use_ou=True, ou_window=wdw)))
        mv = perf(rv.daily, rv.trades, df["close"], *pr["train"])
        rows.append({"ou_window": wdw, "Sharpe [train]": mv["Sharpe Ratio"],
                     "MaxDD% [train]": mv["Max Drawdown %"], "trades [train]": mv["Total Closed Trades"]})
    wtab = pd.DataFrame(rows); wtab.to_csv(out / "ou_window_train.csv", index=False)
    print("  stage 2: OU leg train Sharpe by window "
          + ", ".join(f"{int(r.ou_window)}d={r['Sharpe [train]']:.2f}" for _, r in wtab.iterrows())
          + "  -> not selected: the final strategy averages all windows")

    # stage 3: which legs to run on this market, train only
    rows = []
    for name, kw in LEGS.items():
        rv = backtest(df, ensemble_strategy(df, replace(p, **kw), GRID_W))
        mv = perf(rv.daily, rv.trades, df["close"], *pr["train"])
        rows.append({"legs": name, "Sharpe [train]": mv["Sharpe Ratio"],
                     "Calmar [train]": mv["Calmar Ratio"], "MaxDD% [train]": mv["Max Drawdown %"]})
    ltab = pd.DataFrame(rows); ltab.to_csv(out / "legs_train.csv", index=False)
    print("  stage 3: train Sharpe by legs "
          + ", ".join(f"{r.legs}={r['Sharpe [train]']:.2f}" for _, r in ltab.iterrows())
          + "  -> final = trend + OU (fixed a priori, stacked sleeves)")
    (out / "params.json").write_text(json.dumps(p.to_dict(), indent=2))

    # 3) final strategy and benchmark
    sig = ensemble_strategy(df, p, GRID_W)
    res = backtest(df, sig)
    bh = backtest(df, buy_and_hold(df, p.warmup))
    m = summarize(res, df, pr, btc_close); mb = summarize(bh, df, pr, btc_close)
    metrics = pd.DataFrame({f"strategy_{k}": v for k, v in m.items()} |
                           {f"buyhold_{k}": v for k, v in mb.items()})
    metrics.to_csv(out / "metrics.csv")
    res.trades.to_csv(out / "trades.csv", index=False)
    res.daily.join(sig.drop(columns=["target_w"])).to_csv(out / "daily.csv")
    q = quarterly(res.daily.loc[pr["full"][0]:], df["close"].loc[pr["full"][0]:])
    q.to_csv(out / "quarterly.csv")

    # 4) ablation: add one component at a time
    variants = [
        ("1 Kalman trend leg only", replace(p, use_trend=True, use_ou=False, use_vol_sizing=False,
                                            use_stop=False, dd_brake=0.0)),
        ("2 Leung-Li OU leg only (window-averaged)", replace(p, use_trend=False, use_ou=True,
                                                             use_vol_sizing=False, dd_brake=0.0)),
        ("3 trend + OU", replace(p, use_trend=True, use_ou=True, use_vol_sizing=False, use_stop=False,
                                 dd_brake=0.0)),
        ("4 + vol sizing (close-to-close)", replace(p, use_trend=True, use_ou=True, vol_estimator="close",
                                                    use_stop=False, dd_brake=0.0)),
        ("5 + Parkinson range vol", replace(p, use_trend=True, use_ou=True, use_stop=False, dd_brake=0.0)),
        ("6 + trailing stop", replace(p, use_trend=True, use_ou=True, dd_brake=0.0)),
        ("7 + drawdown brake", replace(p, use_trend=True, use_ou=True)),
        ("8 + variance-ratio gate (not used)", replace(p, use_trend=True, use_ou=True, use_gate=True)),
        ("9 single OU window 60d (no averaging)", None),
        ("FINAL", p),
    ]
    rows = [{"variant": "0 Buy & hold", **{f"{k} [{s}]": mb[s][k] for s in ("full", "test") for k in KEY}}]
    for name, pv in variants:
        rv = (backtest(df, ensemble_strategy(df, p, (60,))) if pv is None
              else backtest(df, ensemble_strategy(df, pv, GRID_W)))
        mv = summarize(rv, df, pr, btc_close)
        rows.append({"variant": name, **{f"{k} [{s}]": mv[s][k] for s in ("full", "test") for k in KEY}})
    abl = pd.DataFrame(rows); abl.to_csv(out / "ablation.csv", index=False)

    # 5) baselines (textbook parameters, untuned)
    rows = []
    for name, s in [("Buy & hold", buy_and_hold(df, p.warmup)),
                    ("SMA 20/50 crossover", sma_cross(df, warmup=p.warmup)),
                    ("TSMOM 28d", tsmom(df, warmup=p.warmup)),
                    ("Donchian 20/10", donchian(df, warmup=p.warmup)),
                    ("Bollinger MR 20/2", bollinger_mr(df, warmup=p.warmup)),
                    ("Hybrid (final)", sig)]:
        rv = backtest(df, s); mv = summarize(rv, df, pr, btc_close)
        rows.append({"strategy": name, **{f"{k} [{x}]": mv[x][k] for x in ("full", "test") for k in KEY}})
    base_tbl = pd.DataFrame(rows); base_tbl.to_csv(out / "baselines.csv", index=False)

    # 6) one-at-a-time sensitivity of the untuned parameters
    rows = []
    for name, vals in [("ou_r", [0.02, 0.10, 0.30, 1.0]), ("ou_stop_sd", [1.5, 2.0, 2.5, 3.0]),
                       ("ou_df_crit", [-3.43, -2.86, -2.57, -2.0]), ("ou_time_mult", [2.0, 3.0, 5.0]),
                       ("ou_trend_floor", [-1.0, 0.0, 1.0]), ("q_dev", [1e-4, 1e-3, 1e-2]),
                       ("stop_mult", [2.0, 3.0, 4.0, 5.0]), ("target_vol", [0.3, 0.5, 0.7]),
                       ("vol_halflife", [10, 20, 40]), ("dd_brake", [0.0, 0.10, 0.15, 0.25])]:
        for v in vals:
            pv = replace(p, **{name: v}); rv = backtest(df, ensemble_strategy(df, pv, GRID_W))
            mv = summarize(rv, df, pr, btc_close)
            rows.append({"param": name, "value": v, "is_default": getattr(p, name) == v,
                         "Sharpe [train]": mv["train"]["Sharpe Ratio"], "Sharpe [test]": mv["test"]["Sharpe Ratio"],
                         "MaxDD% [test]": mv["test"]["Max Drawdown %"]})
    sens = pd.DataFrame(rows); sens.to_csv(out / "sensitivity.csv", index=False)

    # 7) figures
    f = out / "figures"
    PL.equity(res.daily.loc[pr["full"][0]:], bh.daily.loc[pr["full"][0]:],
              f"{sym}: hybrid strategy vs buy & hold (0.15% costs)", f / "equity.png", TEST_START)
    PL.drawdowns(res.daily.loc[pr["full"][0]:], bh.daily.loc[pr["full"][0]:],
                 f"{sym}: drawdowns", f / "drawdown.png", TEST_START)
    PL.signal_panel(df, sig, res.daily, p, f"{sym}: price, Kalman level and positions", f / "signal.png")
    PL.ou_panel(df, sig, res.trades, f"{sym}: Leung-Li dip leg (deviation from Kalman level)", f / "ou_trades.png",
                TEST_START)
    PL.quarterly_bars(q, f"{sym}: quarterly excess return vs B&H", f / "quarterly.png")
    PL.heatmap(g, (q_best, z_best), f"{sym}: train Sharpe (box = chosen plateau)", f / "heatmap.png")
    PL.trade_hist(res.trades, f"{sym}: distribution of trade returns", f / "trade_returns.png")

    if dq:
        (out / "data_quality.json").write_text(json.dumps(dq, indent=2))
    write_summary(sym, out, p, m, mb, diag, abl, base_tbl, sens, q, res.trades, dq, wtab, ltab)
    for k in ("train", "test"):
        print(f"  {k:5s} Sharpe {m[k]['Sharpe Ratio']:.2f} (B&H {mb[k]['Sharpe Ratio']:.2f}) | "
              f"MaxDD {m[k]['Max Drawdown %']:.1f}% (B&H {mb[k]['Max Drawdown %']:.1f}%) | "
              f"trades {m[k]['Total Closed Trades']} | quarters beat {m[k]['Quarters Beating B&H %']:.0f}%")
    return m


def _fmt(x):
    if isinstance(x, (float, np.floating)):
        return "—" if not np.isfinite(x) else f"{x:,.2f}"
    return str(x)


def _md(df: pd.DataFrame) -> str:
    cols = list(df.columns)
    lines = ["| " + " | ".join(map(str, cols)) + " |", "|" + "---|" * len(cols)]
    for _, r in df.iterrows():
        lines.append("| " + " | ".join(_fmt(r[c]) for c in cols) + " |")
    return "\n".join(lines)


def write_summary(sym, out, p, m, mb, diag, abl, base_tbl, sens, q, trades, dq, wtab, ltab):
    rows = [{"Metric": k, "Strategy (train)": m["train"][k], "Strategy (test)": m["test"][k],
             "Strategy (full)": m["full"][k], "B&H (full)": mb["full"].get(k, np.nan)}
            for k in m["full"] if k not in ("start", "end")]
    worst = trades[trades["closed"]].nsmallest(5, "net_pnl")[
        ["entry_date", "exit_date", "holding_days", "net_pnl", "entry_reason", "exit_reason", "signal_z"]]
    tc = trades[trades["closed"]]
    by_exit = (tc.groupby("exit_reason")["net_pnl"].agg(["count", "sum", "mean"]).reset_index()
               if len(tc) else pd.DataFrame())
    ou_tr = tc[tc["entry_reason"].str.contains("ENTRY_OU", na=False)] if len(tc) else tc
    rr_txt = (f"Leung-Li planned risk-reward (b*-d*)/(d*-L) at OU entries: mean {ou_tr['rr'].mean():.2f}, "
              f"range {ou_tr['rr'].min():.2f}-{ou_tr['rr'].max():.2f} over {len(ou_tr)} trades. "
              f"Realised: avg win / |avg loss| = "
              f"{(ou_tr[ou_tr.net_pnl > 0].net_pnl.mean() / -ou_tr[ou_tr.net_pnl <= 0].net_pnl.mean()):.2f}."
              if len(ou_tr) and "rr" in ou_tr else "No OU trades.")
    txt = f"""# {sym} — Hybrid Kalman trend + Leung-Li optimal mean-reversion results

Periods: train {m['train']['start']} → {m['train']['end']}, test {m['test']['start']} → {m['test']['end']}.
Execution at next day's open, 0.15% cost on every transaction, starting capital 100,000 USDT.

## Parameters (q_slope, z_entry chosen on train; OU window averaged over 45/60/90/120 days; others fixed a priori)
```
{json.dumps(p.to_dict(), indent=2)}
```

## Required metrics
{_md(pd.DataFrame(rows))}

## Diagnostics: market efficiency per year (variance ratio, DFA Hurst)
{_md(diag)}

## Why we average OU windows: train Sharpe of the dip leg per single window
{_md(wtab)}

## Legs on train (evidence; final always uses trend + OU)
{_md(ltab)}

## Exits by reason (full period)
{_md(by_exit)}

{rr_txt}

## Ablation (what each component adds)
{_md(abl[["variant"] + [c for c in abl.columns if c.endswith("[full]")][:4] + [c for c in abl.columns if c.endswith("[test]")][:4]])}

## Baselines (untuned textbook rules, same costs)
{_md(base_tbl[["strategy"] + [c for c in base_tbl.columns if c.endswith("[test]")][:6]])}

## Sensitivity (one parameter at a time)
{_md(sens)}

## Quarterly returns vs buy & hold
{_md(q.reset_index().rename(columns={"index": "quarter"}))}

## Five worst trades (for failure analysis)
{_md(worst)}
"""
    (out / "summary.md").write_text(txt)


def apply_params(params_path: str, data_path: str, sym: str, out: Path):
    """Run FROZEN parameters on new data (e.g. hidden segments) — no re-tuning."""
    p = Params(**json.loads(Path(params_path).read_text()))
    df, dq = D.load_csv(data_path, start="1900-01-01", end="2100-01-01")
    res = backtest(df, ensemble_strategy(df, p, GRID_W)); bh = backtest(df, buy_and_hold(df, p.warmup))
    s = df.index[min(p.warmup, len(df) - 1)]
    m = perf(res.daily, res.trades, df["close"], s, None); mb = perf(bh.daily, bh.trades, df["close"], s, None)
    out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame({"strategy": m, "buy_hold": mb}).to_csv(out / f"{sym}_unseen_metrics.csv")
    res.trades.to_csv(out / f"{sym}_unseen_trades.csv", index=False)
    print(pd.DataFrame({"strategy": m, "buy_hold": mb}).to_string())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default="data")
    ap.add_argument("--download", action="store_true")
    ap.add_argument("--synthetic", action="store_true")
    ap.add_argument("--out", default="results")
    ap.add_argument("--allow-short", action="store_true", help="unused by the hybrid (long/flat)")
    ap.add_argument("--apply-params"); ap.add_argument("--data"); ap.add_argument("--symbol", default="BTCUSDT")
    a = ap.parse_args()

    if a.apply_params:
        apply_params(a.apply_params, a.data, a.symbol, Path(a.out)); return

    base = Params(allow_short=a.allow_short, stack_sleeves=True)
    frames, dqs = {}, {}
    for i, sym in enumerate(SYMBOLS):
        if a.synthetic:
            frames[sym], dqs[sym] = D.synthetic(seed=7 + i, s0=30000 if i == 0 else 1000), {"note": "SYNTHETIC"}
        else:
            if a.download:
                D.download_binance(sym, out_dir=a.data_dir)
            frames[sym], dqs[sym] = D.load_csv(Path(a.data_dir) / f"{sym}_1d.csv")
    btc = frames["BTCUSDT"]["close"]
    Path(a.out).mkdir(parents=True, exist_ok=True)
    eda_by_year(frames).to_csv(Path(a.out) / "eda_by_year.csv", index=False)
    for sym in SYMBOLS:
        run_asset(sym, frames[sym], Path(a.out) / sym, btc, base, dqs[sym])
    print(f"\nDone. See {a.out}/<SYMBOL>/summary.md and figures/")


if __name__ == "__main__":
    main()
