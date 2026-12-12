"""
Hybrid "Trend + Optimal Mean-Reversion" strategy + simple baselines.

Every strategy returns a DataFrame indexed by date with at least:
  target_w : position (fraction of equity) decided at the CLOSE of date t.
             The backtester executes it at the OPEN of date t+1 (no lookahead).
  reason   : why the position changed on that date (decision log), '' otherwise.

The strategy, in one paragraph
------------------------------
A Kalman filter splits log price into a smooth trend (level + slope) and a
deviation X_t = log P_t - level_t. Two legs share one position:

  TREND leg  (Benhamou 2016): long while the Kalman slope t-stat z > z_entry;
             exit when z < z_exit or on a volatility-scaled trailing stop.
  DIP leg    (Leung & Li 2015): when the trend is not significantly negative,
             fit an Ornstein-Uhlenbeck process to X over the last ou_window
             days by exact MLE. If a Dickey-Fuller test rejects a unit root
             (the OU model is statistically valid), compute the Leung-Li
             optimal entry interval [a*, d*], take-profit b* and stop-loss L
             (with the 0.15% cost) and buy the dip when X is in the entry band.
             The levels are FROZEN at entry, so the trade has a pre-computed
             take-profit, stop-loss and therefore risk-reward ratio.

Size = min(w_max, target_vol / sigma), where sigma is a Parkinson (high-low)
range volatility (Moreira & Muir 2017; Bariviera 2017). A drawdown brake
halves the size while the strategy equity is more than dd_brake below its peak.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict

import numpy as np
import pandas as pd

from .indicators import kalman_trend, variance_ratio, ewma_var, parkinson_var
from .ou import ou_mle, levels_cached


@dataclass
class Params:
    # --- Kalman trend signal ---
    q_slope: float = 1e-3      # slope noise ratio: speed at which the trend can change
    q_level: float = 0.0       # extra level noise ratio (0 = level follows slope only)
    z_entry: float = 1.0       # trend leg: enter when trend t-stat exceeds this
    z_exit: float = 0.0        # trend leg: exit when trend t-stat drops below this (hysteresis)
    use_trend: bool = True
    # --- optional variance-ratio gate on the trend leg (off: it hurt in ablation) ---
    use_gate: bool = False
    vr_window: int = 90
    vr_k: int = 5
    vr_min: float = 1.0
    # --- OU / Leung-Li dip leg ---
    use_ou: bool = True
    q_dev: float = 1e-3        # Kalman slope noise for the detrending filter of the dip leg
    ou_window: int = 60        # days of X used for the rolling OU fit
    ou_r: float = 0.10         # annual discount rate r = r_hat in the optimal-stopping problem
    ou_stop_sd: float = 2.0    # stop-loss L = theta - ou_stop_sd * s  (Leung-Li use 2 sd)
    ou_df_crit: float = -2.57  # Dickey-Fuller t must be below this (10% level) to trust the OU fit
    ou_trend_floor: float = 0.0  # only buy dips when the Kalman slope t-stat >= this
    ou_time_mult: float = 3.0  # time stop: exit after ou_time_mult half-lives
    # --- sizing ---
    use_vol_sizing: bool = True
    vol_estimator: str = "parkinson"  # 'parkinson' (high-low range) or 'close' (close-to-close)
    vol_halflife: float = 20.0  # EWMA half-life (days) for volatility
    target_vol: float = 0.50    # annualised volatility target of the position
    w_max: float = 1.0          # max position (1.0 = no leverage)
    rebalance_band: float = 0.25  # resize only if target weight moved by more than this
    # --- risk ---
    use_stop: bool = True
    stop_mult: float = 3.0      # trend-leg trailing stop distance in daily-volatility units
    dd_brake: float = 0.15      # halve exposure while strategy drawdown exceeds this (0 = off)
    stack_sleeves: bool = False  # False: each sleeve owns 50% of capital; True: sleeves add up, capped at 100%
    allow_short: bool = False   # trend sleeve may also short significant down-trends
    warmup: int = 90            # days before the first trade is allowed

    def to_dict(self) -> dict:
        return asdict(self)


def hybrid_strategy(df: pd.DataFrame, p: Params) -> pd.DataFrame:
    close = df["close"]
    logp = np.log(close)
    r = logp.diff()
    var_cc = ewma_var(r, p.vol_halflife).fillna(r.iloc[1:31].var())
    if p.vol_estimator == "parkinson":
        var_d = parkinson_var(df["high"], df["low"], p.vol_halflife).fillna(var_cc)
    else:
        var_d = var_cc
    kf = kalman_trend(logp, var_cc, p.q_level, p.q_slope)
    kf_dev = kf if p.q_dev == p.q_slope else kalman_trend(logp, var_cc, p.q_level, p.q_dev)
    vr = variance_ratio(r, p.vr_window, p.vr_k) if p.use_gate else pd.DataFrame(
        {"vr": np.nan, "vr_z": np.nan}, index=df.index)

    n = len(df)
    z = kf["z"].to_numpy(); zdev = kf_dev["z"].to_numpy()
    X = (logp - kf_dev["level"]).to_numpy()
    vrv = vr["vr"].to_numpy(); vrz = vr["vr_z"].to_numpy()
    sd = np.sqrt(var_d.to_numpy()); sa = sd * np.sqrt(365)
    lp = logp.to_numpy(); cv = close.to_numpy()

    cols = {k: np.full(n, np.nan) for k in
            ("ou_theta", "ou_s", "ou_halflife", "ou_df_t", "ou_z", "ou_d", "ou_b", "ou_L", "rr")}
    target = np.zeros(n); reason = np.array([""] * n, dtype=object)
    leg = np.array([""] * n, dtype=object)

    trend_on = False; armed = True; peak = np.nan
    short_on = False; armed_s = True; trough = np.nan
    ou_on = False; ou_lv = None; t_in = 0; hl_in = 0.0
    w_cur = 0.0; eq = 1.0; eq_peak = 1.0; w_prev = 0.0

    def size(t: int) -> float:
        w = p.w_max if not p.use_vol_sizing else float(min(p.w_max, p.target_vol / max(sa[t], 1e-9)))
        if p.dd_brake > 0 and eq / eq_peak - 1.0 < -p.dd_brake:
            w *= 0.5
        return w

    for t in range(n):
        # mark-to-market of yesterday's target (approximate equity for the drawdown brake)
        if t > 0:
            eq *= 1.0 + w_prev * (cv[t] / cv[t - 1] - 1.0)
            eq_peak = max(eq_peak, eq)
        if t < p.warmup or not np.isfinite(z[t]):
            continue
        why = []

        # ---------------- trend leg ----------------
        gate = (not p.use_gate) or (np.isfinite(vrv[t]) and vrv[t] >= p.vr_min)
        if z[t] < p.z_exit:
            armed = True
        if trend_on:
            peak = max(peak, lp[t])
            if p.use_stop and lp[t] < peak - p.stop_mult * sd[t]:
                trend_on, armed = False, False; why.append("EXIT_TREND_STOP")
            elif z[t] < p.z_exit:
                trend_on = False; why.append("EXIT_TREND_SIGNAL")
        elif p.use_trend and armed and gate and z[t] > p.z_entry:
            trend_on, peak = True, lp[t]; why.append("ENTRY_TREND")

        # mirror image: short a statistically significant DOWN-trend (optional)
        if z[t] > -p.z_exit:
            armed_s = True
        if short_on:
            trough = min(trough, lp[t])
            if p.use_stop and lp[t] > trough + p.stop_mult * sd[t]:
                short_on, armed_s = False, False; why.append("EXIT_SHORT_STOP")
            elif z[t] > -p.z_exit:
                short_on = False; why.append("EXIT_SHORT_SIGNAL")
        elif p.use_trend and p.allow_short and armed_s and gate and z[t] < -p.z_entry:
            short_on, trough = True, lp[t]; why.append("ENTRY_SHORT")

        # ---------------- OU / Leung-Li dip leg ----------------
        if ou_on:
            th, s, b, L = ou_lv
            zz = (X[t] - th) / s
            cols["ou_z"][t] = zz
            if zz >= b:
                ou_on = False; why.append("EXIT_OU_TAKE_PROFIT")
            elif zz <= L:
                ou_on = False; why.append("EXIT_OU_STOP")
            elif t - t_in > p.ou_time_mult * hl_in:
                ou_on = False; why.append("EXIT_OU_TIME")
        elif p.use_ou and t >= p.ou_window and zdev[t] >= p.ou_trend_floor:
            th, mu, sig, s, dft = ou_mle(X[t - p.ou_window + 1: t + 1])
            if np.isfinite(mu):
                cols["ou_df_t"][t] = dft
                cols["ou_halflife"][t] = np.log(2) / mu
            if np.isfinite(mu) and dft < p.ou_df_crit:
                lv = levels_cached(p.ou_r / 365.0 / mu, 0.0015 / s, 0.0015 / s, -p.ou_stop_sd)
                zz = (X[t] - th) / s
                cols["ou_theta"][t], cols["ou_s"][t], cols["ou_z"][t] = th, s, zz
                if np.isfinite(lv.d_star):
                    cols["ou_d"][t], cols["ou_b"][t], cols["ou_L"][t] = lv.d_star, lv.b_star, lv.L
                    cols["rr"][t] = (lv.b_star - lv.d_star) / (lv.d_star - lv.L)
                    # discrete-monitoring correction: with daily sampling the path can jump
                    # over the (often very narrow) band [a*, d*]; widen it downwards by one
                    # day of OU diffusion in stationary units, sqrt(1 - e^{-2 mu}).
                    lo = max(lv.a_star - np.sqrt(1.0 - np.exp(-2.0 * mu)), lv.L + 0.25)
                    if lo <= zz <= lv.d_star:
                        ou_on, ou_lv, t_in, hl_in = True, (th, s, lv.b_star, lv.L), t, np.log(2) / mu
                        why.append("ENTRY_OU")

        # ---------------- combine ----------------
        direction = 1.0 if (trend_on or ou_on) else (-1.0 if short_on else 0.0)
        leg[t] = "+".join(k for k, v in (("trend", trend_on), ("ou", ou_on), ("short", short_on)) if v)
        if direction == 0:
            w_cur = 0.0
        elif w_cur == 0 or np.sign(w_cur) != direction:
            w_cur = direction * size(t)
        else:
            w_new = direction * size(t)
            if abs(w_new - w_cur) > p.rebalance_band:
                w_cur = w_new; why.append("RESIZE")
        reason[t] = ",".join(why)
        target[t] = w_cur
        w_prev = w_cur

    out = pd.DataFrame({
        "target_w": target, "reason": reason, "leg": leg,
        "z": z, "level": kf["level"].to_numpy(), "slope": kf["slope"].to_numpy(),
        "dev": X, "vr": vrv, "vr_z": vrz, "vol_ann": sa, **cols,
    }, index=df.index)
    return out


_OU_CACHE: dict = {}


def ensemble_strategy(df: pd.DataFrame, p: Params,
                      windows: tuple[int, ...] = (45, 60, 90, 120),
                      trend_share: float = 0.5) -> pd.DataFrame:
    """Model-averaged hybrid: no single OU estimation window is chosen.

    exposure_t = trend_share * 1[trend leg on]
               + (1 - trend_share) * mean_W 1[Leung-Li leg with window W on]
    target_t   = exposure_t * min(w_max, target_vol / sigma_t) * brake_t

    The OU estimation window is the noisiest choice in the model (train Sharpe
    jumps around between neighbouring windows), so instead of picking one we
    average the optimal-stopping decisions over several windows. This is
    standard model averaging: it lowers the variance of the decision without
    adding a free parameter.
    """
    binary = dict(use_vol_sizing=False, dd_brake=0.0, w_max=1.0)
    from dataclasses import replace
    subs = {}
    if p.use_trend:
        subs["trend"] = hybrid_strategy(df, replace(p, use_ou=False, **binary))
    if p.use_ou:
        for w in windows:
            # the OU sleeve does not depend on the trend-leg settings -> cache it across grid runs
            key = (len(df), df.index[-1], float(df["close"].iloc[-1]), w, p.q_dev, p.ou_r, p.ou_stop_sd,
                   p.ou_df_crit, p.ou_trend_floor, p.ou_time_mult, p.vol_halflife, p.warmup)
            if key not in _OU_CACHE:
                _OU_CACHE[key] = hybrid_strategy(df, replace(p, use_trend=False, ou_window=w, **binary))
            subs[f"ou{w}"] = _OU_CACHE[key]
    n = len(df)
    tr = subs["trend"]["target_w"].to_numpy() if "trend" in subs else np.zeros(n)
    ou_keys = [k for k in subs if k.startswith("ou")]
    ou = np.mean([subs[k]["target_w"].to_numpy() for k in ou_keys], axis=0) if ou_keys else np.zeros(n)
    if p.use_trend and p.use_ou:
        expo = np.clip(tr + ou, -1.0, 1.0) if p.stack_sleeves else trend_share * tr + (1 - trend_share) * ou
    else:
        expo = tr if p.use_trend else ou

    ref = next(iter(subs.values()))
    sa = ref["vol_ann"].to_numpy(); cv = df["close"].to_numpy()
    target = np.zeros(n); reason = np.array([""] * n, dtype=object)
    w_cur = 0.0; eq = 1.0; eq_peak = 1.0; w_prev = 0.0; e_prev = 0.0
    for t in range(n):
        if t > 0:
            eq *= 1.0 + w_prev * (cv[t] / cv[t - 1] - 1.0)
            eq_peak = max(eq_peak, eq)
        why = [f"{k}:{subs[k]['reason'].iat[t]}" for k in subs if subs[k]["reason"].iat[t]]
        size = float(min(p.w_max, p.target_vol / max(sa[t], 1e-9))) if p.use_vol_sizing else p.w_max
        if p.dd_brake > 0 and eq / eq_peak - 1.0 < -p.dd_brake:
            size *= 0.5
        w_new = expo[t] * size
        if expo[t] == 0:
            w_cur = 0.0
        elif expo[t] != e_prev or abs(w_new - w_cur) > p.rebalance_band * max(abs(expo[t]), 1e-9):
            w_cur = w_new
            if expo[t] == e_prev:
                why.append("RESIZE")
        e_prev = expo[t]
        target[t] = w_cur; w_prev = w_cur
        reason[t] = ";".join(why)

    out = ref.drop(columns=["target_w", "reason", "leg"]).copy()
    if "trend" in subs:
        for c in ("z", "level", "slope"):
            out[c] = subs["trend"][c]
    # OU diagnostics from the middle window, for plots
    mid = ou_keys[len(ou_keys) // 2] if ou_keys else None
    if mid:
        for c in ("ou_theta", "ou_s", "ou_halflife", "ou_df_t", "ou_z", "ou_d", "ou_b", "ou_L", "rr", "dev"):
            out[c] = subs[mid][c]
    out.insert(0, "target_w", target); out.insert(1, "reason", reason)
    out["exposure"] = expo; out["trend_on"] = tr; out["ou_frac"] = ou
    out["leg"] = np.where(tr > 0, "trend", "") + np.where(ou > 0, np.where(tr > 0, "+ou", "ou"), "")
    # mean planned risk-reward of the OU sub-strategies that are entering today
    rr = np.full(n, np.nan)
    for k in ou_keys:
        ent = subs[k]["reason"].str.contains("ENTRY_OU").to_numpy()
        rr = np.where(ent & np.isnan(rr), subs[k]["rr"].to_numpy(), rr)
    out["rr"] = rr
    return out


# backward-compatible name used by older scripts
kalman_strategy = hybrid_strategy


# --------------------------------------------------------------------------- #
# Baselines (textbook parameters, NOT tuned) for the comparison table
# --------------------------------------------------------------------------- #
def _positions_to_frame(df: pd.DataFrame, w: np.ndarray, warmup: int) -> pd.DataFrame:
    w = w.astype(float).copy()
    w[:warmup] = 0.0
    prev = np.r_[0.0, w[:-1]]
    reason = np.where((w != 0) & (prev == 0), "ENTRY_LONG",
                      np.where((w == 0) & (prev != 0), "EXIT_SIGNAL", ""))
    return pd.DataFrame({"target_w": w, "reason": reason}, index=df.index)


def buy_and_hold(df: pd.DataFrame, warmup: int = 90) -> pd.DataFrame:
    return _positions_to_frame(df, np.ones(len(df)), warmup)


def tsmom(df: pd.DataFrame, lookback: int = 28, warmup: int = 90) -> pd.DataFrame:
    """Time-series momentum: long if the past `lookback`-day return is positive
    (Moskowitz, Ooi & Pedersen 2012; Liu & Tsyvinski find crypto momentum at
    daily/weekly horizons)."""
    ret = np.log(df["close"]).diff(lookback).to_numpy()
    return _positions_to_frame(df, (np.nan_to_num(ret) > 0).astype(float), warmup)


def sma_cross(df: pd.DataFrame, fast: int = 20, slow: int = 50, warmup: int = 90) -> pd.DataFrame:
    """Moving-average crossover: long while SMA(fast) > SMA(slow), else cash."""
    c = df["close"]
    w = (c.rolling(fast).mean() > c.rolling(slow).mean()).to_numpy().astype(float)
    return _positions_to_frame(df, w, warmup)


def donchian(df: pd.DataFrame, entry_n: int = 20, exit_n: int = 10, warmup: int = 90) -> pd.DataFrame:
    """Channel breakout: enter on a new `entry_n`-day high close, exit on a new
    `exit_n`-day low close (single-lookback simplification of the ensemble in
    Zarattini, Pagani & Barbon, 'Catching Crypto Trends')."""
    c = df["close"]
    hi = c.shift(1).rolling(entry_n).max().to_numpy()
    lo = c.shift(1).rolling(exit_n).min().to_numpy()
    cv = c.to_numpy()
    w = np.zeros(len(c)); pos = 0
    for t in range(len(c)):
        if pos == 0 and np.isfinite(hi[t]) and cv[t] > hi[t]:
            pos = 1
        elif pos == 1 and np.isfinite(lo[t]) and cv[t] < lo[t]:
            pos = 0
        w[t] = pos
    return _positions_to_frame(df, w, warmup)


def bollinger_mr(df: pd.DataFrame, n: int = 20, k: float = 2.0, warmup: int = 90) -> pd.DataFrame:
    """Mean reversion: buy when close < SMA - k*std, sell when close > SMA."""
    c = df["close"]
    ma = c.rolling(n).mean().to_numpy(); sd = c.rolling(n).std().to_numpy()
    cv = c.to_numpy(); w = np.zeros(len(c)); pos = 0
    for t in range(len(c)):
        if not np.isfinite(ma[t]):
            continue
        if pos == 0 and cv[t] < ma[t] - k * sd[t]:
            pos = 1
        elif pos == 1 and cv[t] > ma[t]:
            pos = 0
        w[t] = pos
    return _positions_to_frame(df, w, warmup)
