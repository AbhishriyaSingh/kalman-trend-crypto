# Kalman Trend + Leung–Li Optimal Mean Reversion — BTC/USDT & ETH/USDT

IIT Guwahati Tech Board · Inter IIT Bootcamp · Quant PS.
The strategy is purely mathematical and statistical, with no machine learning. The backtester is our own, written with numpy and pandas only (no backtrader or backtesting.py).

## 1. How to run

Requirements: Python 3.10+ and `make` (preinstalled on macOS/Linux). The price data is already included in `data/`.

```bash
unzip regime_quant_submission.zip && cd regime_quant
make            # = make all: install deps -> run tests -> full backtest  (~2 min)
```

**Easiest option: Jupyter notebook.** Open `strategy_walkthrough.ipynb` from this folder and choose *Run All*. It goes step by step through data → EDA → strategy → backtest → all PS metrics → figures → hidden-data evaluation → tests, using the same code as `make` (identical numbers). It is already saved with outputs, so it can be read without running.

Individual steps:

| Command | What it does |
|---|---|
| `make install` | `pip install -r requirements.txt` (numpy, pandas, matplotlib, scipy) |
| `make test` | 7 sanity tests: costs, next-open timing, no-lookahead, Kalman, variance ratio, OU MLE, Leung–Li vs brute force |
| `make run` | Full pipeline for BTC and ETH → `results/<SYMBOL>/` (all PS metrics, trade log, figures, `summary.md`) |
| `make notebook` | Execute the notebook top to bottom (needs `jupyter`) |
| `make apply SYMBOL=BTCUSDT DATA=hidden_btc.csv` | Run the **frozen** strategy on new/hidden data, no re-tuning → `results/unseen/` |
| `make download` | Re-download 2021–2025 daily candles from Binance, then run |
| `make clean` | Delete generated outputs |

Without `make` (e.g. Windows):

```bash
pip install -r requirements.txt
python tests/test_core.py
python run.py --data-dir data --out results
python run.py --apply-params results/BTCUSDT/params.json --data hidden_btc.csv --symbol BTCUSDT
```

**What's in the zip:** `strategy_walkthrough.ipynb` (notebook), `run.py` (pipeline), `src/` (strategy, Kalman filter, OU / Leung–Li solver, backtester, metrics, plots), `tests/`, `data/` (BTCUSDT and ETHUSDT daily OHLCV, 2021–2025), `results/` (pre-computed outputs: metrics, trade logs, figures), `Makefile`.

The CSV format is flexible. It needs a date or `open_time` column (ISO date, or epoch in s, ms or µs) and the columns `open`, `high`, `low`, `close` and `volume`.

## 2. The strategy in one paragraph

A **Kalman filter** splits log price into a trend (level + slope) and a deviation X = log P − level. The position is the sum of two sleeves, capped at 100% (no leverage):

- **Trend sleeve:** long while the slope's t-statistic z > z_entry, with a volatility-scaled trailing stop.
- **Dip sleeve:** each day, an Ornstein–Uhlenbeck process is fitted to X by exact MLE over 45, 60, 90 and 120 days. If a **Dickey–Fuller test** rejects a random walk and the trend is not negative, we solve the **Leung–Li optimal double-stopping problem with transaction costs**. That gives the optimal entry band [a\*, d\*], take-profit b\* and stop-loss L. We buy when X is in the band, with the levels frozen at entry. The four windows' decisions are averaged.

Exposure is scaled to a 50% volatility target using **Parkinson high–low volatility**, with no leverage. A drawdown brake halves exposure below −15%.

The full write-up and slides are submitted separately.

## 3. Components, equations and the paper behind each

| Component | Maths | Source |
|---|---|---|
| Trend | Local-linear-trend Kalman filter on log close; z = slope / sd(slope) | Benhamou, arXiv:1808.03297 |
| Dip timing | OU MLE (exact AR(1)); optimal levels from Thm 5.1 and 5.5. F(z) = Γ(a)e^{z²/4}D₋ₐ(−z) (parabolic-cylinder), Brent root-finding | Leung & Li, arXiv:1411.5062 |
| Model validity | Dickey–Fuller t = (B−1)/se(B) < −2.57 | Dickey & Fuller (1979) |
| Window choice | Average over 45/60/90/120-day OU fits (model averaging, no selection) | — |
| Sizing | w = min(1, 0.5 / σ_Parkinson) | Moreira & Muir (w22208); Parkinson (1980) |
| Diagnostics | DFA Hurst of returns and of range volatility, against a shuffled null; variance ratios | Bariviera, arXiv:1709.08090; Lo & MacKinlay |

### Parameters

| Parameter | Value | How it was set |
|---|---|---|
| `q_slope`, `z_entry`, `z_exit` | BTC 0.03 / 2.5 / −0.5, ETH 0.003 / 1.5 / −0.5 | Train-only grid on the final strategy, plateau centre |
| `stack_sleeves` | true | Sleeves add up (capped at 1) instead of 50/50; chosen on train |
| `ou_window` | averaged over 45, 60, 90, 120 | Fixed (model averaging) |
| `ou_stop_sd` | 2.0 | Leung & Li's example |
| `ou_df_crit` | −2.57 | DF 10% critical value |
| `ou_r` | 10% / yr | Fixed; insensitive (see sensitivity.csv) |
| `ou_time_mult` | 3 half-lives | Fixed |
| `target_vol`, `vol_halflife` | 50%, 20 d | Fixed |
| `stop_mult` | 3 daily vols | Fixed |
| `dd_brake` | 15% | Fixed |

## 4. Protocol against overfitting

- **Train:** 2021-04-01 → 2023-12-31. **Test (out-of-sample):** 2024-01-01 → 2025-12-31. The test period is never used for tuning.
- **Plateau selection:** we pick the centre of the best 3×3 neighbourhood of the (q_slope, z_entry) grid, not the single best cell (`figures/heatmap.png`).
- **One-at-a-time sensitivity** for every untuned parameter, on train and test.
- **No selection on noise:** the OU window is averaged over 45/60/90/120 days and both sleeves always run. `ou_window_train.csv` and `legs_train.csv` show why: train results jump around between neighbouring choices.
- **Ablation:** components are added one at a time (trend → OU → both → vol sizing → Parkinson → stop → drawdown brake, plus the rejected VR gate), so each one has to show it is useful.
- **Baselines:** untuned textbook rules (TSMOM 28d, Donchian 20/10, Bollinger mean reversion) run with the same costs.
- **`--apply-params`** runs the frozen parameters on unseen data.

## 5. Backtest conventions

- The decision is made at the **close of day t** and filled at the **open of day t+1**. The tests check that no indicator uses future data.
- **0.15% cost on every transaction:** each buy, sell or resize is charged on the traded notional.
- Positions change only when the strategy's target changes, so holding a position does not cause daily rebalancing costs.
- Long or flat only. Starting capital is 100,000 USDT. Sharpe and Sortino use 365 days per year and a zero risk-free rate.

## 6. Outputs (`results/<SYMBOL>/`)

| File | Contents |
|---|---|
| `summary.md` | All tables in one place: metrics, diagnostics, ablation, baselines, sensitivity, quarters, worst trades |
| `metrics.csv` | Every metric required by the PS, for train, test and full periods, strategy vs buy & hold |
| `trades.csv` | **Decision log:** for every trade, entry/exit dates and prices, active sleeve, trend z-stat, volatility, weight, Leung–Li planned risk-reward, OU half-life and DF t-stat at entry, exit reason, costs and P&L |
| `quarterly.csv` | Strategy vs buy & hold return for each quarter |
| `ablation.csv`, `baselines.csv`, `sensitivity.csv`, `grid_train_sharpe.csv` | Explainability and robustness evidence |
| `diagnostics.csv` | Variance-ratio tests by year (is there trend persistence at all?) |
| `daily.csv` | Daily equity, position and all signal values (Kalman z, deviation X, OU θ/s/half-life/DF-t, d\*/b\*/L, sleeve exposure) |
| `ou_window_train.csv`, `legs_train.csv` | Evidence for averaging the OU window instead of selecting it |
| `figures/` | equity, drawdown, signal panel (price + Kalman level + active sleeves, z-stat, OU half-life + DF gate), `ou_trades.png` (every Leung–Li trade with its frozen take-profit and stop), quarterly excess, train heatmap, trade-return histogram |

## 7. Known limitations

- Signals use daily closes only. Stops are checked at the close, not intraday, so a gap can exceed the stop distance.
- Benhamou's results are on S&P 500 futures, Moreira & Muir's on equities and FX. Whether they transfer to crypto is what this backtest tests, so it should not be assumed.
- The variance-ratio gate was tested and dropped: it lowers Sharpe on both coins (see the ablation).
- Leung–Li assumes continuous monitoring. With daily closes we widen the entry band by one day of OU diffusion, √(1−e^{−2μ}).
- OU parameters are estimated on short windows and treated as known in the stopping problem.
