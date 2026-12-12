"""
Ornstein-Uhlenbeck estimation and the Leung-Li optimal trading levels.

Leung & Li, "Optimal Mean Reversion Trading with Transaction Costs and
Stop-Loss Exit" (arXiv:1411.5062), Theorems 4.2, 5.1 and 5.5.

Model    dX_t = mu (theta - X_t) dt + sigma dB_t
Exit     V_L(x) = sup_tau  E[ e^{-r (tau ^ tau_L)} (X_{tau ^ tau_L} - c) ]
Entry    J_L(x) = sup_nu   E[ e^{-r nu} (V_L(X_nu) - X_nu - c_hat) ]

The answer is three levels: buy when X enters [a*, d*], sell when X reaches
b* (take-profit) or falls to L (stop-loss).

Everything is solved in STANDARDISED units
    z = (x - theta) / s,     s = sigma / sqrt(2 mu)   (stationary std-dev)
in which, with theta = 0 (X measured as a deviation from equilibrium), the
problem depends only on
    a  = r / mu          (discount rate relative to the speed of reversion)
    c~ = c / s           (cost in units of the stationary std-dev)
    L~ = (L - theta) / s (stop-loss in std-devs).

The fundamental solutions of  L u = r u  (paper eq. 3.3-3.4) have a closed form
in parabolic-cylinder functions D_v:
    F(z) = int_0^inf u^{a-1} e^{z u - u^2/2} du = Gamma(a) e^{z^2/4} D_{-a}(-z)
    F'(z)= int_0^inf u^{a}   e^{z u - u^2/2} du = Gamma(a+1) e^{z^2/4} D_{-a-1}(-z)
    G(z) = F(-z),  G'(z) = -F'(-z)
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from scipy.optimize import brentq
from scipy.special import gamma, pbdv


# --------------------------------------------------------------------------- #
# Fundamental solutions
# --------------------------------------------------------------------------- #
def _F(z: float, a: float) -> float:
    return gamma(a) * np.exp(z * z / 4.0) * pbdv(-a, -z)[0]


def _dF(z: float, a: float) -> float:
    return gamma(a + 1.0) * np.exp(z * z / 4.0) * pbdv(-a - 1.0, -z)[0]


def _G(z: float, a: float) -> float:
    return _F(-z, a)


def _dG(z: float, a: float) -> float:
    return -_dF(-z, a)


def _roots(f, lo: float, hi: float, n: int = 400) -> list[float]:
    """All sign changes of f on [lo, hi], refined with Brent's method."""
    xs = np.linspace(lo, hi, n)
    ys = np.array([f(x) for x in xs])
    out = []
    for i in range(n - 1):
        if np.isfinite(ys[i]) and np.isfinite(ys[i + 1]) and ys[i] * ys[i + 1] < 0:
            out.append(brentq(f, xs[i], xs[i + 1], xtol=1e-10))
    return out


# --------------------------------------------------------------------------- #
# Optimal levels
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class Levels:
    a_star: float   # lower edge of entry interval   (standardised units)
    d_star: float   # upper edge of entry interval   -> buy when a* <= z <= d*
    b_star: float   # optimal take-profit level      -> sell when z >= b*
    L: float        # stop-loss level                -> sell when z <= L


def exit_level_no_stop(a: float, c: float) -> float:
    """Theorem 4.2: b* solves F(b) = (b - c) F'(b)."""
    f = lambda b: _F(b, a) - (b - c) * _dF(b, a)
    r = _roots(f, max(c, 0.0) + 1e-6, 8.0)
    return r[0] if r else np.nan


def exit_level_with_stop(a: float, c: float, L: float) -> float:
    """Theorem 5.1, eq. (5.5)."""
    GL, FL = _G(L, a), _F(L, a)

    def f(b):
        Gb, Fb = _G(b, a), _F(b, a)
        lhs = ((L - c) * Gb - (b - c) * GL) * _dF(b, a) + ((b - c) * FL - (L - c) * Fb) * _dG(b, a)
        return lhs - (Gb * FL - GL * Fb)

    L_star = (a * c) / (1.0 + a)       # (mu theta + r c)/(mu + r) with theta = 0, in z units
    r = _roots(f, max(L_star, c, L) + 1e-6, 8.0)
    return r[0] if r else np.nan


@lru_cache(maxsize=20000)
def optimal_levels(a: float, c_exit: float, c_entry: float, L: float) -> Levels:
    """Theorems 5.1 + 5.5: (a*, d*, b*, L) in standardised units.

    a        : r / mu
    c_exit   : exit cost / s
    c_entry  : entry cost / s
    L        : stop-loss in standardised units (negative, e.g. -2.5)
    Returns NaNs when the problem has no interior entry region.
    """
    nan = Levels(np.nan, np.nan, np.nan, L)
    b = exit_level_with_stop(a, c_exit, L)
    if not np.isfinite(b):
        return nan
    FL, GL, Fb, Gb = _F(L, a), _G(L, a), _F(b, a), _G(b, a)
    den = Fb * GL - FL * Gb
    C = ((b - c_exit) * GL - (L - c_exit) * Gb) / den
    D = ((L - c_exit) * Fb - (b - c_exit) * FL) / den
    V = lambda x: C * _F(x, a) + D * _G(x, a)
    dV = lambda x: C * _dF(x, a) + D * _dG(x, a)

    # eq. (5.16): upper entry level d*,  eq. (5.15): lower entry level a*
    fd = lambda x: _G(x, a) * (dV(x) - 1.0) - _dG(x, a) * (V(x) - x - c_entry)
    fa = lambda x: _F(x, a) * (dV(x) - 1.0) - _dF(x, a) * (V(x) - x - c_entry)
    lo, hi = L + 1e-6, b - 1e-6
    rd, ra = _roots(fd, lo, hi), _roots(fa, lo, hi)
    if not rd:
        return nan
    d = rd[-1]
    a_ = ra[0] if ra and ra[0] < d else L
    # entering must have positive expected value
    if V(d) - d - c_entry <= 0:
        return nan
    return Levels(a_, d, b, L)


def levels_cached(a: float, c_exit: float, c_entry: float, L: float, grid: int = 400) -> Levels:
    """Round inputs onto a fine grid so the daily rolling loop hits the cache."""
    q = lambda x, k=grid: round(x * k) / k
    return optimal_levels(max(q(a, 4000), 1 / 4000), q(c_exit), q(c_entry), q(L))


# --------------------------------------------------------------------------- #
# OU estimation (exact discretisation, Leung-Li eq. 2.2)
# --------------------------------------------------------------------------- #
def ou_mle(x: np.ndarray, dt: float = 1.0) -> tuple[float, float, float, float, float]:
    """MLE of (theta, mu, sigma) from equally spaced observations.

    The exact OU transition is AR(1):  x_i = A + B x_{i-1} + eps,
    B = e^{-mu dt}, A = theta (1 - B), Var(eps) = sigma^2 (1 - B^2) / (2 mu),
    so the Gaussian MLE equals OLS on that regression (closed form).
    Returns (theta, mu, sigma, s, df_t): s = stationary std-dev and df_t the
    Dickey-Fuller t-statistic (B - 1) / se(B) of the unit-root test
    H0: B = 1 (random walk, no mean reversion). NaNs if B is not in (0, 1).
    """
    x0, x1 = x[:-1], x[1:]
    n = len(x1)
    mx0, mx1 = x0.mean(), x1.mean()
    sxx = ((x0 - mx0) ** 2).sum()
    if sxx <= 0:
        return (np.nan,) * 5
    B = ((x0 - mx0) * (x1 - mx1)).sum() / sxx
    if not (0.0 < B < 1.0):
        return (np.nan,) * 5
    A = mx1 - B * mx0
    resid = x1 - A - B * x0
    v = (resid @ resid) / n
    mu = -np.log(B) / dt
    theta = A / (1.0 - B)
    sigma = np.sqrt(v * 2.0 * mu / (1.0 - B * B))
    s = sigma / np.sqrt(2.0 * mu)
    se_B = np.sqrt((resid @ resid) / (n - 2) / sxx)
    return theta, mu, sigma, s, (B - 1.0) / se_B
