# BTCUSDT — Hybrid Kalman trend + Leung-Li optimal mean-reversion results

Periods: train 2021-04-01 → 2023-12-31, test 2024-01-01 → 2025-12-31.
Execution at next day's open, 0.15% cost on every transaction, starting capital 100,000 USDT.

## Parameters (q_slope, z_entry chosen on train; OU window averaged over 45/60/90/120 days; others fixed a priori)
```
{
  "q_slope": 0.03,
  "q_level": 0.0,
  "z_entry": 2.5,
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
| Net Profit (USDT, equity) | 82,137.52 | 50,780.44 | 132,917.97 | 49,113.54 |
| Total Return % | 82.14 | 27.88 | 132.92 | 49.11 |
| CAGR % | 24.37 | 13.09 | 19.48 | 8.77 |
| Gross Profit (USDT) | 100,700.30 | 114,766.42 | 215,466.71 | 0.00 |
| Gross Loss (USDT) | -18,562.78 | -63,985.97 | -82,548.75 | 0.00 |
| Net Profit (USDT, closed trades) | 82,137.52 | 50,780.44 | 132,917.97 | 0.00 |
| Total Closed Trades | 19.00 | 22.00 | 41.00 | 0.00 |
| Win Rate % | 47.37 | 50.00 | 48.78 | — |
| Average Winning Trade (USDT) | 11,188.92 | 10,433.31 | 10,773.34 | — |
| Average Losing Trade (USDT) | -1,856.28 | -5,816.91 | -3,930.89 | — |
| Largest Winning Trade (USDT) | 54,318.56 | 30,987.97 | 54,318.56 | — |
| Largest Losing Trade (USDT) | -7,816.03 | -17,236.26 | -17,236.26 | — |
| Profit Factor | 5.42 | 1.79 | 2.61 | — |
| Max Drawdown % | -19.42 | -14.92 | -19.42 | -76.73 |
| Longest Underwater (days) | 536.00 | 403.00 | 536.00 | 846.00 |
| Longest Completed Recovery (days) | 536.00 | 242.00 | 536.00 | 846.00 |
| Sharpe Ratio | 1.26 | 0.73 | 1.03 | 0.43 |
| Sortino Ratio | 2.23 | 1.19 | 1.75 | 0.62 |
| Calmar Ratio | 1.26 | 0.88 | 1.00 | 0.11 |
| Annual Volatility % | 18.62 | 19.44 | 18.96 | 56.28 |
| Average Holding Duration (days) | 15.63 | 8.09 | 11.59 | — |
| Maximum Holding Duration (days) | 62.00 | 17.00 | 62.00 | — |
| Time in Market % | 29.55 | 24.35 | 27.36 | 99.94 |
| Total Costs Paid (USDT) | 3,303.12 | 9,639.48 | 12,942.60 | 150.00 |
| Buy-and-Hold Return % (this asset) | -27.99 | 98.39 | 49.26 | 49.26 |
| Buy-and-Hold Return % (BTC) | -27.99 | 98.39 | 49.26 | 49.26 |
| Quarters Beating B&H % | 45.45 | 37.50 | 42.11 | 52.63 |

## Diagnostics: market efficiency per year (variance ratio, DFA Hurst)
| period | n_days | ann_vol_% | lag1_autocorr | H_returns | H_null(shuffled) | H_range_vol | VR(2) | z*(2) | VR(5) | z*(5) | VR(10) | z*(10) | VR(20) | z*(20) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| ALL | 1825 | 58.56 | -0.04 | 0.54 | 0.56 | 0.77 | 0.96 | -1.31 | 0.98 | -0.36 | 0.97 | -0.26 | 0.99 | -0.04 |
| 2021 | 364 | 81.03 | -0.06 | 0.53 | 0.56 | 0.85 | 0.94 | -1.22 | 0.93 | -0.65 | 0.93 | -0.37 | 1.00 | 0.01 |
| 2022 | 365 | 64.41 | -0.02 | 0.57 | 0.55 | 0.79 | 0.99 | -0.18 | 1.02 | 0.12 | 0.96 | -0.20 | 0.89 | -0.39 |
| 2023 | 365 | 43.57 | 0.01 | 0.58 | 0.56 | 0.74 | 1.01 | 0.20 | 1.17 | 1.27 | 1.28 | 1.40 | 1.18 | 0.62 |
| 2024 | 366 | 52.68 | -0.05 | 0.54 | 0.55 | 0.74 | 0.95 | -0.77 | 0.98 | -0.19 | 0.97 | -0.13 | 1.07 | 0.24 |
| 2025 | 365 | 41.67 | -0.08 | 0.50 | 0.56 | 0.80 | 0.93 | -1.00 | 0.86 | -0.98 | 0.78 | -1.04 | 0.78 | -0.73 |

## Why we average OU windows: train Sharpe of the dip leg per single window
| ou_window | Sharpe [train] | MaxDD% [train] | trades [train] |
|---|---|---|---|
| 45.00 | -0.40 | -19.83 | 7.00 |
| 60.00 | 0.19 | -17.00 | 8.00 |
| 90.00 | -0.18 | -22.41 | 15.00 |
| 120.00 | 0.19 | -17.33 | 12.00 |

## Legs on train (evidence; final always uses trend + OU)
| legs | Sharpe [train] | Calmar [train] | MaxDD% [train] |
|---|---|---|---|
| trend only | 1.56 | 4.56 | -6.61 |
| OU only | -0.06 | -0.04 | -17.76 |
| trend + OU | 1.26 | 1.26 | -19.42 |

## Exits by reason (full period)
| exit_reason | count | sum | mean |
|---|---|---|---|
| ou120:EXIT_OU_TIME | 3 | -735.33 | -245.11 |
| ou45:EXIT_OU_STOP | 1 | -1,059.09 | -1,059.09 |
| ou45:EXIT_OU_STOP;ou60:EXIT_OU_STOP;ou90:EXIT_OU_STOP;ou120:EXIT_OU_STOP | 1 | -9,013.59 | -9,013.59 |
| ou45:EXIT_OU_TAKE_PROFIT;ou60:EXIT_OU_TAKE_PROFIT;ou90:EXIT_OU_TAKE_PROFIT;ou120:EXIT_OU_TAKE_PROFIT | 1 | 22,443.85 | 22,443.85 |
| ou45:EXIT_OU_TIME | 4 | -2,066.67 | -516.67 |
| ou45:EXIT_OU_TIME;ou60:EXIT_OU_TIME | 1 | -1,355.66 | -1,355.66 |
| ou60:EXIT_OU_STOP | 1 | -1,122.18 | -1,122.18 |
| ou60:EXIT_OU_TAKE_PROFIT;ou90:EXIT_OU_TAKE_PROFIT | 1 | 11,515.86 | 11,515.86 |
| ou60:EXIT_OU_TAKE_PROFIT;ou90:EXIT_OU_TAKE_PROFIT;ou120:EXIT_OU_TAKE_PROFIT | 1 | 25,891.81 | 25,891.81 |
| ou60:EXIT_OU_TIME | 4 | 19,055.38 | 4,763.85 |
| ou60:EXIT_OU_TIME;ou120:EXIT_OU_TIME | 1 | -696.45 | -696.45 |
| ou60:EXIT_OU_TIME;ou90:EXIT_OU_TIME;ou120:EXIT_OU_TIME | 1 | -7,816.03 | -7,816.03 |
| ou90:EXIT_OU_STOP | 2 | -208.33 | -104.16 |
| ou90:EXIT_OU_STOP;ou120:EXIT_OU_STOP | 3 | -18,467.62 | -6,155.87 |
| ou90:EXIT_OU_TAKE_PROFIT;ou120:EXIT_OU_TAKE_PROFIT | 1 | 2,752.69 | 2,752.69 |
| ou90:EXIT_OU_TIME | 7 | 2,353.24 | 336.18 |
| ou90:EXIT_OU_TIME;ou120:EXIT_OU_TIME | 4 | 52,618.32 | 13,154.58 |
| trend:EXIT_TREND_SIGNAL | 2 | 47,658.15 | 23,829.07 |
| trend:EXIT_TREND_STOP | 1 | -17,236.26 | -17,236.26 |
| trend:EXIT_TREND_STOP;ou120:EXIT_OU_STOP | 1 | 8,405.88 | 8,405.88 |

Leung-Li planned risk-reward (b*-d*)/(d*-L) at OU entries: mean 2.77, range 2.75-2.77 over 30 trades. Realised: avg win / |avg loss| = 1.44.

## Ablation (what each component adds)
| variant | CAGR % [full] | Sharpe Ratio [full] | Sortino Ratio [full] | Max Drawdown % [full] | CAGR % [test] | Sharpe Ratio [test] | Sortino Ratio [test] | Max Drawdown % [test] |
|---|---|---|---|---|---|---|---|---|
| 0 Buy & hold | 8.77 | 0.43 | 0.62 | -76.73 | 40.95 | 0.96 | 1.47 | -32.05 |
| 1 Kalman trend leg only | 22.70 | 1.15 | 2.09 | -13.40 | 7.33 | 0.50 | 0.79 | -13.40 |
| 2 Leung-Li OU leg only (window-averaged) | 1.06 | 0.15 | 0.22 | -23.77 | 1.99 | 0.23 | 0.38 | -10.36 |
| 3 trend + OU | 22.58 | 1.04 | 1.78 | -27.01 | 13.14 | 0.71 | 1.15 | -16.87 |
| 4 + vol sizing (close-to-close) | 20.13 | 1.04 | 1.79 | -21.79 | 12.51 | 0.71 | 1.15 | -14.76 |
| 5 + Parkinson range vol | 20.40 | 1.05 | 1.81 | -21.49 | 13.09 | 0.73 | 1.19 | -14.92 |
| 6 + trailing stop | 20.40 | 1.05 | 1.81 | -21.49 | 13.09 | 0.73 | 1.19 | -14.92 |
| 7 + drawdown brake | 19.48 | 1.03 | 1.75 | -19.42 | 13.09 | 0.73 | 1.19 | -14.92 |
| 8 + variance-ratio gate (not used) | 13.81 | 0.83 | 1.35 | -20.01 | 8.88 | 0.55 | 0.88 | -15.09 |
| 9 single OU window 60d (no averaging) | 23.48 | 1.17 | 1.99 | -19.49 | 21.56 | 1.06 | 1.84 | -12.69 |
| FINAL | 19.48 | 1.03 | 1.75 | -19.42 | 13.09 | 0.73 | 1.19 | -14.92 |

## Baselines (untuned textbook rules, same costs)
| strategy | CAGR % [test] | Sharpe Ratio [test] | Sortino Ratio [test] | Max Drawdown % [test] | Total Closed Trades [test] | Win Rate % [test] |
|---|---|---|---|---|---|---|
| Buy & hold | 40.95 | 0.96 | 1.47 | -32.05 | 0 | — |
| SMA 20/50 crossover | 21.67 | 0.72 | 1.12 | -38.76 | 9 | 66.67 |
| TSMOM 28d | 14.60 | 0.56 | 0.87 | -36.20 | 40 | 35.00 |
| Donchian 20/10 | 36.18 | 1.20 | 1.98 | -27.57 | 14 | 35.71 |
| Bollinger MR 20/2 | 21.35 | 0.94 | 1.55 | -20.09 | 14 | 85.71 |
| Hybrid (final) | 13.09 | 0.73 | 1.19 | -14.92 | 22 | 50.00 |

## Sensitivity (one parameter at a time)
| param | value | is_default | Sharpe [train] | Sharpe [test] | MaxDD% [test] |
|---|---|---|---|---|---|
| ou_r | 0.02 | False | 1.26 | 0.73 | -14.92 |
| ou_r | 0.10 | True | 1.26 | 0.73 | -14.92 |
| ou_r | 0.30 | False | 1.26 | 0.73 | -14.92 |
| ou_r | 1.00 | False | 1.25 | 0.74 | -14.92 |
| ou_stop_sd | 1.50 | False | 0.99 | 0.48 | -17.88 |
| ou_stop_sd | 2.00 | True | 1.26 | 0.73 | -14.92 |
| ou_stop_sd | 2.50 | False | 1.36 | 0.18 | -17.21 |
| ou_stop_sd | 3.00 | False | 1.54 | 0.21 | -16.76 |
| ou_df_crit | -3.43 | False | 1.39 | 0.68 | -13.26 |
| ou_df_crit | -2.86 | False | 1.33 | 0.57 | -15.45 |
| ou_df_crit | -2.57 | True | 1.26 | 0.73 | -14.92 |
| ou_df_crit | -2.00 | False | 1.21 | 0.19 | -21.12 |
| ou_time_mult | 2.00 | False | 1.17 | 0.64 | -16.22 |
| ou_time_mult | 3.00 | True | 1.26 | 0.73 | -14.92 |
| ou_time_mult | 5.00 | False | 1.09 | 0.64 | -18.03 |
| ou_trend_floor | -1.00 | False | 1.16 | 0.70 | -14.92 |
| ou_trend_floor | 0.00 | True | 1.26 | 0.73 | -14.92 |
| ou_trend_floor | 1.00 | False | 1.58 | 0.53 | -17.52 |
| q_dev | 0.00 | False | 1.30 | 0.56 | -13.16 |
| q_dev | 0.00 | True | 1.26 | 0.73 | -14.92 |
| q_dev | 0.01 | False | 1.53 | 0.32 | -19.52 |
| stop_mult | 2.00 | False | 1.06 | 0.65 | -13.80 |
| stop_mult | 3.00 | True | 1.26 | 0.73 | -14.92 |
| stop_mult | 4.00 | False | 1.26 | 0.73 | -14.92 |
| stop_mult | 5.00 | False | 1.26 | 0.73 | -14.92 |
| target_vol | 0.30 | False | 1.33 | 0.56 | -12.61 |
| target_vol | 0.50 | True | 1.26 | 0.73 | -14.92 |
| target_vol | 0.70 | False | 1.18 | 0.66 | -16.85 |
| vol_halflife | 10.00 | False | 1.14 | 0.67 | -17.26 |
| vol_halflife | 20.00 | True | 1.26 | 0.73 | -14.92 |
| vol_halflife | 40.00 | False | 1.19 | 0.36 | -19.44 |
| dd_brake | 0.00 | False | 1.29 | 0.73 | -14.92 |
| dd_brake | 0.10 | False | 1.23 | 0.54 | -15.52 |
| dd_brake | 0.15 | True | 1.26 | 0.73 | -14.92 |
| dd_brake | 0.25 | False | 1.29 | 0.73 | -14.92 |

## Quarterly returns vs buy & hold
| quarter | strategy_% | buy_hold_% | excess_% | beat |
|---|---|---|---|---|
| 2021Q2 | -0.35 | -40.32 | 39.97 | True |
| 2021Q3 | 12.40 | 25.05 | -12.65 | False |
| 2021Q4 | 4.73 | 5.46 | -0.73 | False |
| 2022Q1 | -4.24 | -1.53 | -2.71 | False |
| 2022Q2 | -6.96 | -56.18 | 49.22 | True |
| 2022Q3 | -1.84 | -2.61 | 0.76 | True |
| 2022Q4 | -1.03 | -14.83 | 13.80 | True |
| 2023Q1 | 21.23 | 72.08 | -50.85 | False |
| 2023Q2 | 3.39 | 7.05 | -3.66 | False |
| 2023Q3 | -1.71 | -11.52 | 9.81 | True |
| 2023Q4 | 45.63 | 56.82 | -11.19 | False |
| 2024Q1 | 16.31 | 68.58 | -52.27 | False |
| 2024Q2 | 2.12 | -11.94 | 14.06 | True |
| 2024Q3 | -5.05 | 0.89 | -5.94 | False |
| 2024Q4 | 19.78 | 47.76 | -27.98 | False |
| 2025Q1 | -1.26 | -11.78 | 10.52 | True |
| 2025Q2 | 9.20 | 29.80 | -20.59 | False |
| 2025Q3 | -3.38 | 6.44 | -9.83 | False |
| 2025Q4 | -9.13 | -23.15 | 14.02 | True |

## Five worst trades (for failure analysis)
| entry_date | exit_date | holding_days | net_pnl | entry_reason | exit_reason | signal_z |
|---|---|---|---|---|---|---|
| 2025-10-03 00:00:00 | 2025-10-11 00:00:00 | 8 | -17,236.26 | trend:ENTRY_TREND | trend:EXIT_TREND_STOP | 2.63 |
| 2025-09-23 00:00:00 | 2025-09-26 00:00:00 | 3 | -9,013.59 | ou60:ENTRY_OU;ou90:ENTRY_OU;ou120:ENTRY_OU | ou45:EXIT_OU_STOP;ou60:EXIT_OU_STOP;ou90:EXIT_OU_STOP;ou120:EXIT_OU_STOP | -1.03 |
| 2022-04-07 00:00:00 | 2022-04-15 00:00:00 | 8 | -7,816.03 | ou60:ENTRY_OU;ou90:ENTRY_OU;ou120:ENTRY_OU | ou60:EXIT_OU_TIME;ou90:EXIT_OU_TIME;ou120:EXIT_OU_TIME | -1.02 |
| 2024-03-18 00:00:00 | 2024-03-20 00:00:00 | 2 | -7,765.87 | ou90:ENTRY_OU;ou120:ENTRY_OU | ou90:EXIT_OU_STOP;ou120:EXIT_OU_STOP | -0.90 |
| 2024-07-17 00:00:00 | 2024-08-03 00:00:00 | 17 | -7,219.78 | trend:ENTRY_TREND | ou90:EXIT_OU_STOP;ou120:EXIT_OU_STOP | 2.80 |
