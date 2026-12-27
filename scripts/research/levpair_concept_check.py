"""One-off concept check declared in ledger 2026-12-26f: short a synthetic +3x and -3x daily-reset pair, reset at 10:00.

Runs once. ``--synthetic`` runs the same code on made-up prices and reads no database.
"""

from __future__ import annotations

import argparse
import asyncio
from datetime import date

import numpy as np
import pandas as pd

SYMBOLS = ("QQQ", "SOXX", "XLF", "IWM", "TLT")
FIRST, LAST = date(2015, 1, 2), date(2025, 12, 23)  # LAST is before alpha.validation.oos_start
SPLIT_LIMIT = 0.30  # a segment beyond this is a price-basis break, not a move
BASIS_LIMIT = 0.01  # last 5m close against the 1d close, on full sessions
LAGS = 5
# XLF's 2016-09-19 real estate spin-off reads as a price fall: the gap into that session is not a move
DISTRIBUTION = ("XLF", date(2016, 9, 19))


def pair_pnl(
    frame: pd.DataFrame, sessions: list[date], symbol: str = ""
) -> tuple[pd.DataFrame, dict[str, int]]:
    """PnL per gross dollar by entry date; `frame` is indexed by date with `ten` and `close`."""
    f = frame.reindex(sessions)
    m = f.ten / f.close.shift(1) - 1
    a = f.close / f.ten - 1
    b = m.shift(-1)
    day = (1 + m) * (1 + a) - 1

    def leg(lev: int) -> pd.Series:
        return (1 + lev * day) / (1 + lev * m) * (1 + lev * b) - 1

    out = pd.DataFrame(
        {"pnl": -(leg(3) + leg(-3)) / 2, "morning": 9 * a * m, "overnight": -9 * a * b}
    )
    broken = (m.abs() > SPLIT_LIMIT) | (a.abs() > SPLIT_LIMIT) | (b.abs() > SPLIT_LIMIT)
    off = pd.Series(False, index=f.index)
    if "last5m" in f:
        full = f.last_time == "15:55"
        off = full & ((f.last5m / f.close - 1).abs() > BASIS_LIMIT)
    off = off | off.shift(1, fill_value=False) | off.shift(-1, fill_value=False)
    missing = out.pnl.isna()
    counts = {
        "missing": int(missing.sum()),
        "break": int((broken & ~missing).sum()),
        "basis": int((off & ~missing & ~broken).sum()),
    }
    if symbol == DISTRIBUTION[0] and DISTRIBUTION[1] in f.index:
        at = f.index.get_loc(DISTRIBUTION[1])
        broken.iloc[at - 1 : at + 1] = True
    for label, mask in (
        ("missing", missing),
        ("break", broken & ~missing),
        ("basis", off & ~missing & ~broken),
    ):
        if mask.any():
            print(f"  {symbol} {label}: {' '.join(str(d) for d in f.index[mask])}")
    out[broken | off] = np.nan
    return out, counts


def hac_t(x: np.ndarray, lags: int = LAGS) -> float:
    """Newey-West t of the mean."""
    e = x - x.mean()
    n = len(x)
    v = e @ e / n
    for k in range(1, lags + 1):
        v += 2 * (1 - k / (lags + 1)) * (e[k:] @ e[:-k]) / n
    return float(x.mean() / np.sqrt(v / n))


def summary(s: pd.Series) -> str:
    x = s.dropna().to_numpy()
    sharpe = x.mean() / x.std(ddof=1) * np.sqrt(252)
    return f"days={len(x)} annual={x.mean() * 25200:+.2f}% t={hac_t(x):+.2f} sharpe={sharpe:+.2f}"


def report(frames: dict[str, pd.DataFrame]) -> None:
    sessions = sorted(frames["QQQ"].index)
    results = {}
    for symbol in SYMBOLS:
        out, counts = pair_pnl(frames[symbol], sessions, symbol)
        results[symbol] = out
        print(f"{symbol:5s} {summary(out.pnl)} dropped={counts}")
    basket = {
        k: pd.concat([r[k] for r in results.values()], axis=1).mean(axis=1)
        for k in ("pnl", "morning", "overnight")
    }
    print(f"BASKET {summary(basket['pnl'])}")
    print(f"  of which 9am {summary(basket['morning'])}")
    print(f"  of which -9ab {summary(basket['overnight'])}")
    pnl = basket["pnl"].dropna()
    for year, group in pnl.groupby([d.year for d in pnl.index]):
        print(f"  {year} {summary(group)}")


async def load() -> dict[str, pd.DataFrame]:
    from src.config.settings import get_settings
    from src.core.database_manager import DatabaseManager

    db = DatabaseManager(get_settings().database_url)
    await db.initialize()
    frames = {}
    try:
        for symbol in SYMBOLS:
            intraday = await db.execute_query(
                "SELECT (timestamp AT TIME ZONE 'America/New_York')::date AS d, "
                "max(close) FILTER (WHERE (timestamp AT TIME ZONE 'America/New_York')::time = '09:55') AS ten, "
                "(array_agg(close ORDER BY timestamp DESC))[1] AS last5m, "
                "to_char(max(timestamp AT TIME ZONE 'America/New_York'), 'HH24:MI') AS last_time "
                "FROM market_data_ohlcv_tradeable WHERE symbol = $1 AND timeframe = '5m' "
                "AND timestamp >= $2 AND timestamp < $3 "
                "AND (timestamp AT TIME ZONE 'America/New_York')::time BETWEEN '09:30' AND '15:55' GROUP BY 1",
                symbol,
                pd.Timestamp(FIRST, tz="America/New_York"),
                pd.Timestamp("2025-12-24", tz="America/New_York"),
            )
            daily = await db.execute_query(
                "SELECT (timestamp AT TIME ZONE 'UTC')::date AS d, close FROM market_data_ohlcv_tradeable "
                "WHERE symbol = $1 AND timeframe = '1d' AND timestamp >= $2 AND timestamp < $3",
                symbol,
                pd.Timestamp("2014-12-31", tz="UTC"),
                pd.Timestamp("2025-12-24", tz="UTC"),
            )
            i = pd.DataFrame([dict(r) for r in intraday]).set_index("d")
            c = pd.DataFrame([dict(r) for r in daily]).set_index("d")
            frame = c.join(i, how="left")
            frames[symbol] = frame.astype({"close": float, "ten": float, "last5m": float})
    finally:
        await db.close()
    return frames


def synthetic() -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(1226)
    sessions = [d.date() for d in pd.bdate_range("2014-12-31", LAST)]
    frames = {}
    for symbol in SYMBOLS:
        m = rng.standard_normal(len(sessions)) * 0.008
        a = rng.standard_normal(len(sessions)) * 0.009 + 0.1 * m
        close = 100 * np.cumprod((1 + m) * (1 + a))
        frames[symbol] = pd.DataFrame({"close": close, "ten": close / (1 + a)}, index=sessions)
    return frames


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--synthetic", action="store_true")
    report(synthetic() if args.parse_args().synthetic else asyncio.run(load()))
