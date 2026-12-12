"""
Data acquisition and preprocessing for BTC/USDT and ETH/USDT daily bars.

Two ways to get data:
  1. download_binance(symbol)  -> pulls daily klines from Binance's public REST API
  2. load_csv(path)            -> loads any CSV with columns: date/open/high/low/close/volume

Everything downstream works on a clean, gap-free, UTC-indexed daily DataFrame
with columns [open, high, low, close, volume].
"""
from __future__ import annotations

import json
import time
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

START = "2021-01-01"
END = "2025-12-31"


# --------------------------------------------------------------------------- #
# 1. Acquisition
# --------------------------------------------------------------------------- #
def download_binance(symbol: str, start: str = START, end: str = END,
                     out_dir: str | Path = "data") -> Path:
    """Download daily klines for `symbol` (e.g. 'BTCUSDT') and save as CSV.

    Uses https://api.binance.com/api/v3/klines (no API key needed),
    paginating 1000 bars at a time.
    """
    url = "https://api.binance.com/api/v3/klines"
    start_ms = int(pd.Timestamp(start, tz="UTC").timestamp() * 1000)
    end_ms = int((pd.Timestamp(end, tz="UTC") + pd.Timedelta(days=1)).timestamp() * 1000) - 1

    rows: list[list] = []
    cursor = start_ms
    while cursor <= end_ms:
        q = f"{url}?symbol={symbol}&interval=1d&startTime={cursor}&endTime={end_ms}&limit=1000"
        with urllib.request.urlopen(q, timeout=30) as r:
            batch = json.loads(r.read())
        if not batch:
            break
        rows.extend(batch)
        cursor = batch[-1][0] + 24 * 3600 * 1000
        time.sleep(0.2)  # be polite to the API

    cols = ["open_time", "open", "high", "low", "close", "volume", "close_time",
            "quote_volume", "n_trades", "taker_base", "taker_quote", "ignore"]
    df = pd.DataFrame(rows, columns=cols)
    df["date"] = pd.to_datetime(df["open_time"], unit="ms", utc=True).dt.tz_localize(None)
    df = df[["date", "open", "high", "low", "close", "volume"]]

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{symbol}_1d.csv"
    df.to_csv(path, index=False)
    return path


# --------------------------------------------------------------------------- #
# 2. Loading + preprocessing
# --------------------------------------------------------------------------- #
def _parse_time(col: pd.Series) -> pd.Series:
    """Accept ISO strings or epoch timestamps in s / ms / µs (Binance's public
    data dumps switched spot timestamps to microseconds from 2025)."""
    if np.issubdtype(col.dtype, np.number):
        v = col.astype("int64")
        unit = np.where(v > 1e14, "us", np.where(v > 1e11, "ms", "s"))
        out = pd.Series(pd.NaT, index=col.index, dtype="datetime64[ns]")
        for u in ("s", "ms", "us"):
            m = unit == u
            if m.any():
                out[m] = pd.to_datetime(v[m], unit=u)
        return out
    return pd.to_datetime(col, utc=True).dt.tz_localize(None)


def load_csv(path: str | Path, start: str = START, end: str = END) -> tuple[pd.DataFrame, dict]:
    """Load and clean a daily OHLCV CSV. Returns (df, data_quality_report)."""
    raw = pd.read_csv(path)
    raw.columns = [c.strip().lower() for c in raw.columns]
    tcol = next(c for c in ("date", "open_time", "timestamp", "time") if c in raw.columns)
    raw["date"] = _parse_time(raw[tcol]).dt.normalize()
    df = raw[["date", "open", "high", "low", "close", "volume"]].copy()
    for c in ["open", "high", "low", "close", "volume"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return clean(df.set_index("date"), start, end)


def clean(df: pd.DataFrame, start: str = START, end: str = END) -> tuple[pd.DataFrame, dict]:
    """Make the series gap-free and internally consistent.

    Steps (each logged in the returned report):
      - sort, drop duplicate dates (keep last)
      - restrict to [start, end]
      - drop rows with non-positive or NaN prices
      - repair OHLC consistency (high >= max(open, close), low <= min(open, close))
      - reindex to a complete daily calendar (crypto trades 24/7);
        missing days are forward-filled with a flat bar and zero volume
      - flag extreme one-day moves (> 8 sigma of rolling returns) for review
        (flagged, not removed: crypto genuinely has huge days)
    """
    rep: dict = {}
    df = df.sort_index()
    rep["raw_rows"] = len(df)
    rep["duplicates_dropped"] = int(df.index.duplicated(keep="last").sum())
    df = df[~df.index.duplicated(keep="last")]
    df = df.loc[start:end]

    bad = df[["open", "high", "low", "close"]].le(0).any(axis=1) | df[["open", "high", "low", "close"]].isna().any(axis=1)
    rep["bad_price_rows_dropped"] = int(bad.sum())
    df = df[~bad].copy()

    hi_fix = df["high"] < df[["open", "close"]].max(axis=1)
    lo_fix = df["low"] > df[["open", "close"]].min(axis=1)
    rep["ohlc_repairs"] = int(hi_fix.sum() + lo_fix.sum())
    df["high"] = df[["high", "open", "close"]].max(axis=1)
    df["low"] = df[["low", "open", "close"]].min(axis=1)

    full = pd.date_range(df.index.min(), df.index.max(), freq="D")
    missing = full.difference(df.index)
    rep["missing_days_filled"] = len(missing)
    rep["missing_dates"] = [str(d.date()) for d in missing[:20]]
    df = df.reindex(full)
    df["close"] = df["close"].ffill()
    for c in ["open", "high", "low"]:
        df[c] = df[c].fillna(df["close"])
    df["volume"] = df["volume"].fillna(0.0)
    df.index.name = "date"

    r = np.log(df["close"]).diff()
    z = (r - r.rolling(60, min_periods=20).mean()) / r.rolling(60, min_periods=20).std()
    rep["extreme_moves_flagged"] = [str(d.date()) for d in z[z.abs() > 8].index]
    rep["final_rows"] = len(df)
    rep["first_date"] = str(df.index.min().date())
    rep["last_date"] = str(df.index.max().date())
    return df, rep


# --------------------------------------------------------------------------- #
# 3. Synthetic data (ONLY for testing the pipeline when real data is absent)
# --------------------------------------------------------------------------- #
def synthetic(seed: int = 7, start: str = START, end: str = END, s0: float = 30000.0) -> pd.DataFrame:
    """Regime-switching price path with volatility clustering.
    Used purely to test the code; results on it mean nothing about BTC/ETH."""
    rng = np.random.default_rng(seed)
    idx = pd.date_range(start, end, freq="D")
    n = len(idx)
    drifts = np.array([0.004, -0.003, 0.0])        # bull, bear, sideways (daily)
    P = np.array([[0.985, 0.005, 0.010],
                  [0.007, 0.983, 0.010],
                  [0.010, 0.010, 0.980]])
    s = np.zeros(n, dtype=int)
    for t in range(1, n):
        s[t] = rng.choice(3, p=P[s[t - 1]])
    # GARCH(1,1)-style volatility
    h = np.empty(n); eps = np.empty(n)
    h[0] = 0.035 ** 2
    for t in range(n):
        if t:
            h[t] = 2e-5 + 0.10 * eps[t - 1] ** 2 + 0.88 * h[t - 1]
        eps[t] = np.sqrt(h[t]) * rng.standard_t(5) / np.sqrt(5 / 3)
    r = drifts[s] + eps
    close = s0 * np.exp(np.cumsum(r))
    open_ = np.r_[s0, close[:-1]] * np.exp(rng.normal(0, 0.002, n))
    span = np.abs(rng.normal(0, np.sqrt(h)))
    high = np.maximum(open_, close) * np.exp(span)
    low = np.minimum(open_, close) * np.exp(-span)
    vol = rng.lognormal(10, 0.4, n)
    return pd.DataFrame({"open": open_, "high": high, "low": low, "close": close, "volume": vol},
                        index=pd.DatetimeIndex(idx, name="date"))
