"""Todo 437: compare the daily-bar and trade-price spread estimators with the quoted medians.

Reads daily bars and pre-2026 trade windows only; computes no signal or strategy return and
writes nothing. The calibration's quotes are from 2026 and these inputs from 2025, so the
comparison is of levels and ranking across buckets, not matched dates.

Run: PYTHONPATH=. python scripts/research/trading_cost_validation.py \
    --calibration docs/research/trading-cost-calibration-2026-12-19.json \
    --trades-dir data/massive/tapes_windows_46/trades_v1 --trade-days 2025-01-17,2025-01-21,2025-01-22 \
    --membership-as-of 2025-09-30 --start 2025-09-26 --end 2025-12-22 \
    --names-per-bucket 200 --seed 437
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import random
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import psycopg

from src.config.settings import Settings
from src.intelligence.trading_cost import (
    SpreadCalibrationSpec,
    SpreadEstimateResult,
    abdi_ranaldo,
    roll,
)

NEW_YORK = ZoneInfo("America/New_York")
LAST_ALLOWED = dt.date(2025, 12, 22)


def summarize(estimates: dict, sample: dict[int, list[str]]) -> list[dict]:
    """Per bucket: median over estimable names, pooled signed estimate, unestimable share."""
    rows = []
    for bucket, names in sorted(sample.items()):
        got = [estimates[n] for n in names if n in estimates and estimates[n].observations > 1]
        values = [e.half_spread_bp for e in got if e.half_spread_bp is not None]
        pooled = np.mean([e.mean_square for e in got]) if got else np.nan
        signed = float(np.median([e.mean_square for e in got])) if got else np.nan
        rows.append(
            {
                "names": len(got),
                "median_estimable": float(np.median(values)) if values else None,
                "median_all": float(np.sqrt(signed) / 2e-4) if signed > 0 else None,
                "pooled": float(np.sqrt(pooled) / 2e-4) if pooled > 0 else None,
                "negative_share": 1 - len(values) / len(got) if got else None,
            }
        )
    return rows


def trade_estimates(paths: list[Path], names: set[str]) -> dict:
    """Roll per name on 09:30-09:45 ET trades, averaged over days with equal weight."""
    days: dict[str, list] = {}
    for path in paths:
        day = dt.date.fromisoformat(path.name.split(".")[0])
        start = dt.datetime.combine(day, dt.time(9, 30), NEW_YORK)
        lo = int(start.timestamp()) * 10**9
        frame = pd.read_csv(path, usecols=["ticker", "price", "sip_timestamp"])
        in_window = (frame.sip_timestamp >= lo) & (frame.sip_timestamp < lo + 900 * 10**9)
        frame = frame[in_window & frame.ticker.isin(names)].sort_values(
            "sip_timestamp", kind="stable"
        )
        for name, group in frame.groupby("ticker"):
            estimate = roll(group.price.to_numpy())
            if estimate.observations > 1:
                days.setdefault(name, []).append(estimate)
    return {
        name: SpreadEstimateResult(
            float(np.mean([x.mean_square for x in e])), sum(x.observations for x in e)
        )
        for name, e in days.items()
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--calibration", type=Path, required=True)
    ap.add_argument("--trades-dir", type=Path, required=True)
    ap.add_argument(
        "--trade-days",
        type=lambda v: [dt.date.fromisoformat(d) for d in v.split(",")],
        required=True,
        help="explicit dates, so a tape pull adding files cannot change the result",
    )
    ap.add_argument("--membership-as-of", type=dt.date.fromisoformat, required=True)
    ap.add_argument("--start", type=dt.date.fromisoformat, required=True)
    ap.add_argument("--end", type=dt.date.fromisoformat, required=True)
    ap.add_argument("--names-per-bucket", type=int, required=True)
    ap.add_argument("--seed", type=int, required=True)
    args = ap.parse_args()
    if args.end > LAST_ALLOWED:
        ap.error(f"--end is past {LAST_ALLOWED}: later data is the forward span")
    if max(args.trade_days) > args.end:
        ap.error("--trade-days must not be after --end")
    paths = [args.trades_dir / f"{d:%Y/%m}" / f"{d}.csv.gz" for d in args.trade_days]
    calibration = SpreadCalibrationSpec.from_dict(json.loads(args.calibration.read_text()))

    with psycopg.connect(Settings().database_url, options="-c statement_timeout=120000") as conn:
        conn.read_only = True
        members = conn.execute(
            "SELECT symbol, median_dollar_volume FROM universe_membership "
            "WHERE as_of = %s AND median_dollar_volume > 0 AND symbol NOT LIKE '%%~%%' "
            "ORDER BY symbol",
            (args.membership_as_of,),
        ).fetchall()
        buckets: dict[int, list[str]] = {}
        for symbol, volume in members:
            buckets.setdefault(calibration.bucket(float(volume)), []).append(symbol)
        rng = random.Random(args.seed)
        sample = {
            b: rng.sample(names, min(args.names_per_bucket, len(names)))
            for b, names in sorted(buckets.items())
        }
        chosen = {name for names in sample.values() for name in names}
        bars = pd.DataFrame(
            conn.execute(
                'SELECT symbol, "timestamp", high, low, close FROM market_data_ohlcv_tradeable '
                "WHERE timeframe = '1d' AND symbol = ANY(%s) "
                'AND "timestamp" >= %s AND "timestamp" < %s ORDER BY symbol, "timestamp"',
                (list(chosen), args.start, args.end + dt.timedelta(days=1)),
            ).fetchall(),
            columns=["symbol", "timestamp", "high", "low", "close"],
        )

    daily = {
        name: abdi_ranaldo(*(g[c].to_numpy(float) for c in ("high", "low", "close")))
        for name, g in bars.groupby("symbol")
    }
    ar = summarize(daily, sample)
    trades = summarize(trade_estimates(paths, chosen), sample)
    print(f"trade days: {[p.name.split('.')[0] for p in paths]}")
    print(f"bars: {len(bars)} rows, {bars.timestamp.min()} to {bars.timestamp.max()}")
    quote = calibration.windows
    for b, (a, t) in enumerate(zip(ar, trades, strict=True)):
        print(
            json.dumps(
                {
                    "bucket": b,
                    "quote_all": quote["all_day"].buckets[b][0.5],
                    "quote_open": quote["open"].buckets[b][0.5],
                    "ar": a,
                    "roll_open": t,
                },
                default=float,
            )
        )


if __name__ == "__main__":
    main()
