"""
Mathematical building blocks. Every function here is CAUSAL: the value at
date t uses only prices up to and including the close of date t.

  kalman_trend      - local-linear-trend Kalman filter (Benhamou, "Trend Without Hiccups")
  variance_ratio    - Lo-MacKinlay variance ratio with heteroskedasticity-robust z-stat
                      (regime gate; motivated by Bariviera's long-memory study of Bitcoin)
  ewma_vol          - exponentially weighted volatility (sizing; Moreira & Muir)
"""
from __future__ import annotations

import numpy as np
import pandas as pd


# --------------------------------------------------------------------------- #
# Kalman filter: local linear trend on log price
# --------------------------------------------------------------------------- #
def kalman_trend(log_price: pd.Series, obs_var: pd.Series,
                 q_level: float, q_slope: float) -> pd.DataFrame:
    """Forward (filtering) pass of a local-linear-trend model.

    State   x_t = [level_t, slope_t]
    State   x_t = F x_{t-1} + w_t,   F = [[1, 1], [0, 1]],  w_t ~ N(0, Q_t)
    Observe y_t = level_t + v_t,                            v_t ~ N(0, R_t)

    y_t  = log(close_t)
    R_t  = obs_var_t                (today's estimate of daily return variance)
    Q_t  = R_t * diag(q_level, q_slope)

    Because Q is expressed as a multiple of R, the two parameters are
    scale-free "signal-to-noise ratios":
      q_slope : how fast the trend (slope) is allowed to change. Larger = reacts
                faster but is noisier; smaller = smoother but lags more.
      q_level : how much the level may jump beyond what the slope explains.

    Output
      level, slope        : filtered state estimates (slope = trend in log-price per day)
      slope_sd            : filtered standard deviation of the slope estimate
      z                   : slope / slope_sd  -> a t-statistic: how many standard
                            errors the estimated trend is away from zero.

    NOTE: this is the *filtered* estimate (uses data up to t). A Kalman
    *smoother* would use future data and must never be used for signals.
    """
    y = log_price.to_numpy(dtype=float)
    R = obs_var.to_numpy(dtype=float)
    n = len(y)
    F = np.array([[1.0, 1.0], [0.0, 1.0]])
    H = np.array([1.0, 0.0])

    level = np.full(n, np.nan); slope = np.full(n, np.nan); slope_sd = np.full(n, np.nan)
    gain_level = np.full(n, np.nan)

    x = np.array([y[0], 0.0])
    r0 = R[0] if np.isfinite(R[0]) else np.nanmean(R[:30])
    P = np.diag([r0 * 10.0, r0])
    for t in range(n):
        Rt = R[t] if np.isfinite(R[t]) and R[t] > 0 else r0
        Q = Rt * np.diag([q_level, q_slope])
        # predict
        x = F @ x
        P = F @ P @ F.T + Q
        # update with today's close
        S = H @ P @ H + Rt                 # innovation variance
        K = (P @ H) / S                    # Kalman gain
        innov = y[t] - H @ x
        x = x + K * innov
        P = P - np.outer(K, H @ P)
        P = 0.5 * (P + P.T)                # keep symmetric
        level[t], slope[t] = x
        slope_sd[t] = np.sqrt(max(P[1, 1], 1e-18))
        gain_level[t] = K[0]

    out = pd.DataFrame({"level": level, "slope": slope, "slope_sd": slope_sd,
                        "gain": gain_level}, index=log_price.index)
    out["z"] = out["slope"] / out["slope_sd"]
    return out


# --------------------------------------------------------------------------- #
# Variance ratio (Lo & MacKinlay, 1988)
# --------------------------------------------------------------------------- #
def _vr_stat(r: np.ndarray, k: int) -> tuple[float, float]:
    """Variance ratio VR(k) and heteroskedasticity-robust z* for one window."""
    T = len(r)
    mu = r.mean()
    d = r - mu
    var1 = (d @ d) / (T - 1)
    if var1 <= 0:
        return np.nan, np.nan
    # overlapping k-period sums
    cs = np.cumsum(np.r_[0.0, r])
    rk = cs[k:] - cs[:-k]
    m = k * (T - k + 1) * (1 - k / T)
    vark = ((rk - k * mu) ** 2).sum() / m
    vr = vark / var1
    # robust asymptotic variance
    d2 = d ** 2
    denom = (d2.sum()) ** 2
    theta = 0.0
    for j in range(1, k):
        delta = T * (d2[j:] * d2[:-j]).sum() / denom
        theta += (2.0 * (k - j) / k) ** 2 * delta
    z = (vr - 1.0) / np.sqrt(theta / T) if theta > 0 else np.nan
    return vr, z


def variance_ratio(log_ret: pd.Series, window: int, k: int) -> pd.DataFrame:
    """Rolling VR(k) over the last `window` daily log returns (causal).

    VR > 1  -> returns are positively autocorrelated (persistence / trending)
    VR < 1  -> negatively autocorrelated (mean reversion)
    VR = 1  -> random walk
    z*      -> how significant the deviation from 1 is (|z*| > 1.96 ~ 5% level)
    """
    r = log_ret.to_numpy(dtype=float)
    vr = np.full(len(r), np.nan); z = np.full(len(r), np.nan)
    for t in range(window, len(r)):
        w = r[t - window + 1: t + 1]
        if np.isfinite(w).all():
            vr[t], z[t] = _vr_stat(w, k)
    return pd.DataFrame({"vr": vr, "vr_z": z}, index=log_ret.index)


def variance_ratio_full(log_ret: pd.Series, k: int) -> tuple[float, float]:
    """VR(k) and z* on a whole sample (used for diagnostics tables)."""
    r = log_ret.dropna().to_numpy(dtype=float)
    return _vr_stat(r, k)


# --------------------------------------------------------------------------- #
# Volatility
# --------------------------------------------------------------------------- #
def ewma_var(log_ret: pd.Series, halflife: float) -> pd.Series:
    """EWMA estimate of daily return variance (causal)."""
    return (log_ret ** 2).ewm(halflife=halflife, min_periods=10, adjust=False).mean()


def ewma_vol(log_ret: pd.Series, halflife: float, periods: int = 365) -> pd.Series:
    """Annualised EWMA volatility. Crypto trades every day -> 365 periods/year."""
    return np.sqrt(ewma_var(log_ret, halflife) * periods)


# --------------------------------------------------------------------------- #
# Range-based volatility (Parkinson 1980)
# --------------------------------------------------------------------------- #
def parkinson_var(high: pd.Series, low: pd.Series, halflife: float) -> pd.Series:
    """EWMA of the Parkinson daily variance  (ln(H/L))^2 / (4 ln 2).

    Uses the intraday range, which is ~5x more statistically efficient than
    close-to-close returns for the same number of days. Bariviera (2017) finds
    that this range-based volatility of Bitcoin has long memory (H > 0.5) in
    every sub-period, i.e. it is persistent and therefore forecastable, which
    is exactly what volatility-managed sizing (Moreira & Muir) needs.
    """
    pv = np.log(high / low) ** 2 / (4.0 * np.log(2.0))
    return pv.ewm(halflife=halflife, min_periods=10, adjust=False).mean()


# --------------------------------------------------------------------------- #
# Detrended fluctuation analysis (Peng et al. 1994) -> Hurst exponent
# --------------------------------------------------------------------------- #
def dfa_hurst(x: np.ndarray, scales: tuple[int, ...] = (4, 6, 8, 12, 16, 24, 32)) -> float:
    """Hurst exponent of a return series by DFA-1 (as in Bariviera 2017).

    1. profile Y(i) = cumsum(x - mean x)
    2. cut Y into boxes of size n, remove a linear fit in each box
    3. F(n) = RMS of the residuals;  F(n) ~ n^H
    H = 0.5 random walk, H > 0.5 persistent (trending), H < 0.5 anti-persistent.
    """
    x = np.asarray(x, float)
    y = np.cumsum(x - x.mean())
    Fs, ns = [], []
    for n in scales:
        m = len(y) // n
        if m < 2:
            continue
        seg = y[: m * n].reshape(m, n)
        t = np.arange(n)
        A = np.vstack([t, np.ones(n)]).T
        coef, *_ = np.linalg.lstsq(A, seg.T, rcond=None)
        res = seg.T - A @ coef
        Fs.append(np.sqrt((res ** 2).mean())); ns.append(n)
    if len(ns) < 3:
        return np.nan
    return float(np.polyfit(np.log(ns), np.log(Fs), 1)[0])


def rolling_hurst(log_ret: pd.Series, window: int) -> pd.Series:
    """Causal rolling DFA Hurst exponent of daily log returns."""
    r = log_ret.to_numpy(float)
    out = np.full(len(r), np.nan)
    for t in range(window, len(r)):
        w = r[t - window + 1: t + 1]
        if np.isfinite(w).all():
            out[t] = dfa_hurst(w)
    return pd.Series(out, index=log_ret.index)
