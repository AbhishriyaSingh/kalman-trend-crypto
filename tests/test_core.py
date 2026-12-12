"""Sanity tests. Run:  python -m pytest -q tests   (or: python tests/test_core.py)"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.backtest import run as backtest, COST_RATE, CAPITAL  # noqa: E402
from src.data import synthetic  # noqa: E402
from src.indicators import kalman_trend, variance_ratio_full  # noqa: E402
from src.strategy import Params, hybrid_strategy, ensemble_strategy, buy_and_hold  # noqa: E402
from src.ou import ou_mle, optimal_levels, _F, _G  # noqa: E402

DF = synthetic(seed=1)


def test_buy_and_hold_cost_accounting():
    sig = buy_and_hold(DF, warmup=0)
    res = backtest(DF, sig)
    o1, cN = DF["open"].iloc[1], DF["close"].iloc[-1]
    expected = CAPITAL * cN / o1 - COST_RATE * CAPITAL   # one buy at day-1 open, then hold
    assert abs(res.daily["equity"].iloc[-1] - expected) < 1e-6 * CAPITAL
    assert res.daily["cost"].gt(0).sum() == 1             # no daily rebalancing costs


def test_round_trip_pnl_matches_equity():
    w = np.zeros(len(DF)); w[100:150] = 1.0
    sig = pd.DataFrame({"target_w": w, "reason": [""] * len(DF)}, index=DF.index)
    res = backtest(DF, sig)
    tr = res.trades
    assert len(tr) == 1 and bool(tr["closed"].iloc[0])
    assert abs(tr["net_pnl"].iloc[0] - (res.daily["equity"].iloc[-1] - CAPITAL)) < 1e-6
    # entry executes the day AFTER the decision, at the open
    assert tr["entry_date"].iloc[0] == DF.index[101]
    assert tr["exit_date"].iloc[0] == DF.index[151]
    # costs = 0.15% of entry notional + 0.15% of exit notional
    units = res.daily["units"].iloc[101]
    exp_cost = COST_RATE * units * (DF["open"].iloc[101] + DF["open"].iloc[151])
    assert abs(tr["costs"].iloc[0] - exp_cost) < 1e-6


def test_no_lookahead():
    """Signals computed on data up to day k must equal the full-sample signals
    on those same days. If any indicator peeked at the future, this fails."""
    p = Params()
    full = ensemble_strategy(DF, p)
    for k in (200, 700, 1300):
        part = ensemble_strategy(DF.iloc[:k], p)
        for col in ("target_w", "z", "level", "dev", "ou_theta", "ou_halflife"):
            a, b = part[col].to_numpy(), full[col].iloc[:k].to_numpy()
            assert np.allclose(a, b, equal_nan=True), (col, k)


def test_kalman_recovers_linear_trend():
    idx = pd.date_range("2021-01-01", periods=400, freq="D")
    rng = np.random.default_rng(0)
    logp = pd.Series(10 + 0.002 * np.arange(400) + rng.normal(0, 0.01, 400), index=idx)
    kf = kalman_trend(logp, pd.Series(0.01 ** 2, index=idx), q_level=0.0, q_slope=1e-4)
    assert abs(kf["slope"].iloc[-50:].mean() - 0.002) < 0.0005
    assert kf["z"].iloc[-1] > 3


def test_variance_ratio_behaviour():
    rng = np.random.default_rng(0)
    iid = pd.Series(rng.normal(0, 0.02, 3000))
    vr, z = variance_ratio_full(iid, 5)
    assert abs(vr - 1) < 0.1 and abs(z) < 2.5
    e = rng.normal(0, 0.02, 3000); ar = np.zeros(3000)
    for t in range(1, 3000):
        ar[t] = 0.3 * ar[t - 1] + e[t]
    vr2, z2 = variance_ratio_full(pd.Series(ar), 5)
    assert vr2 > 1.3 and z2 > 3


def test_ou_mle_recovers_parameters():
    rng = np.random.default_rng(3)
    mu, sigma, theta, n = 0.1, 0.02, 0.3, 20000
    B = np.exp(-mu); sd = sigma * np.sqrt((1 - B * B) / (2 * mu))
    x = np.empty(n); x[0] = theta
    for t in range(1, n):
        x[t] = theta + B * (x[t - 1] - theta) + sd * rng.normal()
    th, m, sg, s, dft = ou_mle(x)
    assert abs(th - theta) < 0.01 and abs(m - mu) / mu < 0.1 and abs(sg - sigma) / sigma < 0.05
    assert dft < -10                       # strongly rejects a unit root
    rw = np.cumsum(rng.normal(size=500))   # random walk: should usually NOT reject
    assert not (ou_mle(rw)[4] < -3.43)


def test_leung_li_levels_match_brute_force():
    """b* must maximise the expected discounted exit value (paper eq. 3.8),
    and L < a* <= d* < b* (Theorem 5.5)."""
    a, c, L = 0.02, 0.03, -2.0
    lv = optimal_levels(a, c, c, L)
    assert L < lv.a_star <= lv.d_star < lv.b_star

    def val(x, b):   # E[e^{-r tau}(X_tau - c)] for exit at b (take-profit) or L (stop)
        den = _F(L, a) * _G(b, a) - _F(b, a) * _G(L, a)
        return ((L - c) * (_F(x, a) * _G(b, a) - _F(b, a) * _G(x, a))
                + (b - c) * (_F(L, a) * _G(x, a) - _F(x, a) * _G(L, a))) / den
    bs = np.linspace(-1.5, 4, 5501)
    assert abs(bs[np.argmax([val(-0.5, b) for b in bs])] - lv.b_star) < 2e-3


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn(); print("PASS", name)
