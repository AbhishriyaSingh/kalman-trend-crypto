# ETHUSDT — Hybrid Kalman trend + Leung-Li optimal mean-reversion results

Periods: train 2021-04-01 → 2023-12-31, test 2024-01-01 → 2025-12-31.
Execution at next day's open, 0.15% cost on every transaction, starting capital 100,000 USDT.

## Parameters (q_slope, z_entry chosen on train; OU window averaged over 45/60/90/120 days; others fixed a priori)
```
{
  "q_slope": 0.003,
  "q_level": 0.0,
  "z_entry": 1.5,
  "z_exit": -0.5,
  "use_trend": true,
  "use_gate": false,
  "vr_window": 90,
  "vr_k": 5,
  "vr_min": 1.0,
  "use_ou": true,
  "q_dev": 0.001,
  "ou_window": 60,
  "ou_r": 0.1,
  "ou_stop_sd": 2.0,
  "ou_df_crit": -2.57,
  "ou_trend_floor": 0.0,
  "ou_time_mult": 3.0,
  "use_vol_sizing": true,
  "vol_estimator": "parkinson",
  "vol_halflife": 20.0,
  "target_vol": 0.5,
  "w_max": 1.0,
  "rebalance_band": 0.25,
  "use_stop": true,
  "stop_mult": 3.0,
  "dd_brake": 0.15,
  "stack_sleeves": true,
  "allow_short": false,
  "warmup": 90
}
```

## Required metrics
| Metric | Strategy (train) | Strategy (test) | Strategy (full) | B&H (full) |
|---|---|---|---|---|
| Net Profit (USDT, equity) | 61,742.76 | 34,933.75 | 96,676.51 | 50,844.13 |
| Total Return % | 61.74 | 21.60 | 96.68 | 50.84 |
| CAGR % | 19.12 | 10.28 | 15.30 | 9.04 |
| Gross Profit (USDT) | 118,879.78 | 124,408.85 | 243,288.63 | 0.00 |
| Gross Loss (USDT) | -57,137.02 | -89,475.10 | -146,612.11 | 0.00 |
| Net Profit (USDT, closed trades) | 61,742.76 | 34,933.75 | 96,676.51 | 0.00 |
| Total Closed Trades | 22.00 | 15.00 | 37.00 | 0.00 |
| Win Rate % | 54.55 | 40.00 | 48.65 | — |
| Average Winning Trade (USDT) | 9,906.65 | 20,734.81 | 13,516.03 | — |
| Average Losing Trade (USDT) | -5,713.70 | -9,941.68 | -7,716.43 | — |
| Largest Winning Trade (USDT) | 31,923.85 | 51,067.33 | 51,067.33 | — |
| Largest Losing Trade (USDT) | -20,151.19 | -32,401.48 | -32,401.48 | — |
| Profit Factor | 2.08 | 1.39 | 1.66 | — |
| Max Drawdown % | -26.01 | -26.81 | -26.81 | -79.35 |
| Longest Underwater (days) | 504.00 | 502.00 | 565.00 | 1,382.00 |
| Longest Completed Recovery (days) | 257.00 | 502.00 | 565.00 | 1,382.00 |
| Sharpe Ratio | 0.81 | 0.55 | 0.71 | 0.50 |
| Sortino Ratio | 1.24 | 0.81 | 1.07 | 0.73 |
| Calmar Ratio | 0.73 | 0.38 | 0.57 | 0.11 |
| Annual Volatility % | 25.47 | 22.31 | 24.18 | 76.43 |
| Average Holding Duration (days) | 20.64 | 20.00 | 20.38 | — |
| Maximum Holding Duration (days) | 56.00 | 44.00 | 56.00 | — |
| Time in Market % | 45.17 | 41.04 | 43.43 | 99.94 |
| Total Costs Paid (USDT) | 4,844.09 | 4,932.28 | 9,776.38 | 150.00 |
| Buy-and-Hold Return % (this asset) | 15.95 | 26.34 | 50.99 | 50.99 |
| Buy-and-Hold Return % (BTC) | -27.99 | 98.39 | 49.26 | 49.26 |
| Quarters Beating B&H % | 45.45 | 50.00 | 47.37 | 52.63 |

## Diagnostics: market efficiency per year (variance ratio, DFA Hurst)
| period | n_days | ann_vol_% | lag1_autocorr | H_returns | H_null(shuffled) | H_range_vol | VR(2) | z*(2) | VR(5) | z*(5) | VR(10) | z*(10) | VR(20) | z*(20) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| ALL | 1825 | 79.13 | -0.04 | 0.53 | 0.56 | 0.84 | 0.96 | -1.34 | 0.96 | -0.52 | 0.94 | -0.55 | 0.94 | -0.41 |
| 2021 | 364 | 108.74 | -0.09 | 0.51 | 0.55 | 0.95 | 0.91 | -1.40 | 0.88 | -0.89 | 0.81 | -0.85 | 0.75 | -0.77 |
| 2022 | 365 | 87.42 | -0.01 | 0.59 | 0.55 | 0.85 | 0.99 | -0.09 | 1.08 | 0.50 | 1.09 | 0.41 | 1.09 | 0.31 |
| 2023 | 365 | 46.53 | -0.11 | 0.52 | 0.56 | 0.72 | 0.90 | -1.87 | 0.88 | -1.06 | 0.84 | -0.92 | 0.72 | -1.06 |
| 2024 | 366 | 64.13 | 0.00 | 0.58 | 0.55 | 0.78 | 1.01 | 0.09 | 1.09 | 0.71 | 1.08 | 0.42 | 1.09 | 0.34 |
| 2025 | 365 | 74.44 | -0.02 | 0.48 | 0.56 | 0.73 | 0.98 | -0.30 | 0.94 | -0.42 | 0.98 | -0.12 | 1.13 | 0.46 |

## Why we average OU windows: train Sharpe of the dip leg per single window
| ou_window | Sharpe [train] | MaxDD% [train] | trades [train] |
|---|---|---|---|
| 45.00 | -0.46 | -18.51 | 9.00 |
| 60.00 | 0.58 | -12.53 | 13.00 |
| 90.00 | -0.19 | -23.98 | 18.00 |
| 120.00 | 0.70 | -12.97 | 15.00 |

## Legs on train (evidence; final always uses trend + OU)
| legs | Sharpe [train] | Calmar [train] | MaxDD% [train] |
|---|---|---|---|
| trend only | 0.90 | 0.83 | -25.51 |
| OU only | 0.32 | 0.25 | -10.77 |
| trend + OU | 0.81 | 0.73 | -26.01 |

## Exits by reason (full period)
| exit_reason | count | sum | mean |
|---|---|---|---|
| ou120:EXIT_OU_TAKE_PROFIT | 1 | 5,729.25 | 5,729.25 |
| ou120:EXIT_OU_TIME | 5 | 21,845.41 | 4,369.08 |
| ou45:EXIT_OU_TIME | 1 | -1,318.79 | -1,318.79 |
| ou60:EXIT_OU_STOP;ou90:EXIT_OU_STOP | 1 | -1,855.92 | -1,855.92 |
| ou60:EXIT_OU_TAKE_PROFIT;ou90:EXIT_OU_TAKE_PROFIT;ou120:EXIT_OU_TAKE_PROFIT | 1 | 2,901.00 | 2,901.00 |
| ou60:EXIT_OU_TIME | 2 | -8,834.39 | -4,417.20 |
| ou90:EXIT_OU_STOP | 1 | -3,808.41 | -3,808.41 |
| ou90:EXIT_OU_STOP;ou120:EXIT_OU_STOP | 1 | -20,920.32 | -20,920.32 |
| ou90:EXIT_OU_TAKE_PROFIT;ou120:EXIT_OU_TAKE_PROFIT | 1 | 40,327.85 | 40,327.85 |
| ou90:EXIT_OU_TIME | 4 | -5,851.39 | -1,462.85 |
| ou90:EXIT_OU_TIME;ou120:EXIT_OU_TIME | 6 | -5,980.37 | -996.73 |
| trend:EXIT_TREND_SIGNAL | 3 | 13,234.77 | 4,411.59 |
| trend:EXIT_TREND_STOP | 8 | 55,294.69 | 6,911.84 |
| trend:EXIT_TREND_STOP;ou45:EXIT_OU_STOP | 1 | -4,985.88 | -4,985.88 |
| trend:EXIT_TREND_STOP;ou90:EXIT_OU_STOP | 1 | 10,899.01 | 10,899.01 |

Leung-Li planned risk-reward (b*-d*)/(d*-L) at OU entries: mean 2.76, range 2.76-2.77 over 11 trades. Realised: avg win / |avg loss| = 1.69.

## Ablation (what each component adds)
| variant | CAGR % [full] | Sharpe Ratio [full] | Sortino Ratio [full] | Max Drawdown % [full] | CAGR % [test] | Sharpe Ratio [test] | Sortino Ratio [test] | Max Drawdown % [test] |
|---|---|---|---|---|---|---|---|---|
| 0 Buy & hold | 9.04 | 0.50 | 0.73 | -79.35 | 12.43 | 0.51 | 0.78 | -63.80 |
| 1 Kalman trend leg only | 32.19 | 0.84 | 1.32 | -51.90 | 15.41 | 0.55 | 0.90 | -34.96 |
| 2 Leung-Li OU leg only (window-averaged) | 4.63 | 0.39 | 0.57 | -21.28 | 6.10 | 0.51 | 0.78 | -17.74 |
| 3 trend + OU | 29.38 | 0.78 | 1.22 | -53.93 | 15.11 | 0.54 | 0.88 | -36.48 |
| 4 + vol sizing (close-to-close) | 18.96 | 0.69 | 1.05 | -37.31 | 11.94 | 0.51 | 0.80 | -32.60 |
| 5 + Parkinson range vol | 18.36 | 0.68 | 1.04 | -36.33 | 12.14 | 0.52 | 0.81 | -31.12 |
| 6 + trailing stop | 19.33 | 0.73 | 1.13 | -33.51 | 11.29 | 0.50 | 0.77 | -33.51 |
| 7 + drawdown brake | 15.30 | 0.71 | 1.07 | -26.81 | 10.28 | 0.55 | 0.81 | -26.81 |
| 8 + variance-ratio gate (not used) | 0.29 | 0.10 | 0.15 | -28.71 | -0.78 | 0.03 | 0.05 | -28.71 |
| 9 single OU window 60d (no averaging) | 13.23 | 0.63 | 0.94 | -28.35 | 5.16 | 0.33 | 0.48 | -28.35 |
| FINAL | 15.30 | 0.71 | 1.07 | -26.81 | 10.28 | 0.55 | 0.81 | -26.81 |

## Baselines (untuned textbook rules, same costs)
| strategy | CAGR % [test] | Sharpe Ratio [test] | Sortino Ratio [test] | Max Drawdown % [test] | Total Closed Trades [test] | Win Rate % [test] |
|---|---|---|---|---|---|---|
| Buy & hold | 12.43 | 0.51 | 0.78 | -63.80 | 0 | — |
| SMA 20/50 crossover | 36.00 | 0.91 | 1.48 | -38.58 | 7 | 71.43 |
| TSMOM 28d | 20.64 | 0.64 | 1.07 | -45.24 | 30 | 36.67 |
| Donchian 20/10 | -2.76 | 0.12 | 0.19 | -48.64 | 17 | 35.29 |
| Bollinger MR 20/2 | 4.92 | 0.32 | 0.47 | -37.81 | 14 | 64.29 |
| Hybrid (final) | 10.28 | 0.55 | 0.81 | -26.81 | 15 | 40.00 |

## Sensitivity (one parameter at a time)
| param | value | is_default | Sharpe [train] | Sharpe [test] | MaxDD% [test] |
|---|---|---|---|---|---|
| ou_r | 0.02 | False | 0.83 | 0.50 | -26.81 |
| ou_r | 0.10 | True | 0.81 | 0.55 | -26.81 |
| ou_r | 0.30 | False | 0.85 | 0.52 | -25.73 |
| ou_r | 1.00 | False | 0.85 | 0.52 | -25.73 |
| ou_stop_sd | 1.50 | False | 0.89 | 0.25 | -25.09 |
| ou_stop_sd | 2.00 | True | 0.81 | 0.55 | -26.81 |
| ou_stop_sd | 2.50 | False | 0.66 | 0.42 | -26.50 |
| ou_stop_sd | 3.00 | False | 0.85 | 0.14 | -27.11 |
| ou_df_crit | -3.43 | False | 0.85 | 0.23 | -28.17 |
| ou_df_crit | -2.86 | False | 0.86 | 0.36 | -24.59 |
| ou_df_crit | -2.57 | True | 0.81 | 0.55 | -26.81 |
| ou_df_crit | -2.00 | False | 0.69 | 0.44 | -27.82 |
| ou_time_mult | 2.00 | False | 0.81 | 0.55 | -22.54 |
| ou_time_mult | 3.00 | True | 0.81 | 0.55 | -26.81 |
| ou_time_mult | 5.00 | False | 0.88 | 0.85 | -22.64 |
| ou_trend_floor | -1.00 | False | 0.81 | 0.51 | -27.47 |
| ou_trend_floor | 0.00 | True | 0.81 | 0.55 | -26.81 |
| ou_trend_floor | 1.00 | False | 0.81 | 0.49 | -24.93 |
| q_dev | 0.00 | False | 0.85 | 0.45 | -24.54 |
| q_dev | 0.00 | True | 0.81 | 0.55 | -26.81 |
| q_dev | 0.01 | False | 0.98 | 0.41 | -27.00 |
| stop_mult | 2.00 | False | 0.71 | 1.02 | -24.45 |
| stop_mult | 3.00 | True | 0.81 | 0.55 | -26.81 |
| stop_mult | 4.00 | False | 0.82 | 0.45 | -24.80 |
| stop_mult | 5.00 | False | 0.88 | 0.44 | -25.22 |
| target_vol | 0.30 | False | 0.82 | 0.48 | -20.44 |
| target_vol | 0.50 | True | 0.81 | 0.55 | -26.81 |
| target_vol | 0.70 | False | 0.87 | 0.47 | -29.04 |
| vol_halflife | 10.00 | False | 0.57 | 0.41 | -26.61 |
| vol_halflife | 20.00 | True | 0.81 | 0.55 | -26.81 |
| vol_halflife | 40.00 | False | 0.77 | 0.30 | -25.88 |
| dd_brake | 0.00 | False | 0.90 | 0.50 | -33.51 |
| dd_brake | 0.10 | False | 0.81 | 0.62 | -23.60 |
| dd_brake | 0.15 | True | 0.81 | 0.55 | -26.81 |
| dd_brake | 0.25 | False | 0.90 | 0.38 | -31.20 |

## Quarterly returns vs buy & hold
| quarter | strategy_% | buy_hold_% | excess_% | beat |
|---|---|---|---|---|
| 2021Q2 | 28.12 | 15.63 | 12.48 | True |
| 2021Q3 | 16.51 | 31.86 | -15.34 | False |
| 2021Q4 | 12.67 | 22.52 | -9.85 | False |
| 2022Q1 | 0.02 | -10.74 | 10.75 | True |
| 2022Q2 | -4.67 | -67.36 | 62.69 | True |
| 2022Q3 | 0.30 | 24.06 | -23.76 | False |
| 2022Q4 | -2.31 | -9.98 | 7.67 | True |
| 2023Q1 | 1.48 | 52.28 | -50.81 | False |
| 2023Q2 | -2.59 | 6.16 | -8.75 | False |
| 2023Q3 | 0.87 | -13.60 | 14.46 | True |
| 2023Q4 | 3.24 | 36.57 | -33.32 | False |
| 2024Q1 | 28.57 | 59.75 | -31.18 | False |
| 2024Q2 | 0.61 | -5.68 | 6.29 | True |
| 2024Q3 | -11.33 | -24.31 | 12.99 | True |
| 2024Q4 | 0.43 | 28.27 | -27.84 | False |
| 2025Q1 | -4.44 | -45.40 | 40.96 | True |
| 2025Q2 | 9.96 | 36.38 | -26.43 | False |
| 2025Q3 | 20.31 | 66.78 | -46.47 | False |
| 2025Q4 | -16.49 | -28.31 | 11.82 | True |

## Five worst trades (for failure analysis)
| entry_date | exit_date | holding_days | net_pnl | entry_reason | exit_reason | signal_z |
|---|---|---|---|---|---|---|
| 2025-10-06 00:00:00 | 2025-10-11 00:00:00 | 5 | -32,401.48 | trend:ENTRY_TREND | trend:EXIT_TREND_STOP | 1.78 |
| 2024-07-17 00:00:00 | 2024-08-05 00:00:00 | 19 | -20,920.32 | trend:ENTRY_TREND | ou90:EXIT_OU_STOP;ou120:EXIT_OU_STOP | 2.02 |
| 2022-09-11 00:00:00 | 2022-09-26 00:00:00 | 15 | -20,151.19 | trend:ENTRY_TREND | ou120:EXIT_OU_TIME | 1.76 |
| 2022-02-06 00:00:00 | 2022-02-25 00:00:00 | 19 | -10,337.66 | trend:ENTRY_TREND | ou120:EXIT_OU_TIME | 2.16 |
| 2025-01-06 00:00:00 | 2025-01-10 00:00:00 | 4 | -8,265.48 | trend:ENTRY_TREND | trend:EXIT_TREND_STOP | 1.52 |
