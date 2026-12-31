"""Time-weighted quoted half-spread per name and 5-minute slot from a Massive quote day file (todo 442).

Costs only: no return is computed. The statistic is ledger 2026-12-19a declaration 3: half-spread
over mid in bp, valid when bid > 0, ask > bid and at most 2,000 bp, weighted by the time it stood
between 09:30 and 16:00 New York. `sample` draws the names (seeded, up to 200 a dollar-volume
bucket at a month-end); `extract` reads one day file as a stream. The outputs hold per-name vendor
figures and stay in the gitignored data directory.

    PYTHONPATH=. python scripts/research/quote_half_spread.py sample --out data/quote_spread_20261231
    PYTHONPATH=. python scripts/research/quote_half_spread.py extract --day 2026-04-15 \
        --out data/quote_spread_20261231
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import random
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import psycopg

from src.config.settings import Settings
from src.intelligence.research.member_store import mem_available_bytes

NEW_YORK = ZoneInfo("America/New_York")
EDGES = (2.5e6, 5e6, 10e6, 15e6, 25e6, 50e6, 100e6, 250e6)
DAYS = {"2026-04-15": "spring", "2026-11-17": "nov", "2026-11-24": "nov"}
AS_OF = {"nov": "2026-10-30", "spring": "2026-03-31"}  # the month-end each day's names come from
SEED = 20261219
NAMES_PER_BUCKET = 200
EXTRA_NAMES = Path("docs/research/family1-spread-sample-2026-09-29.csv")
QUOTES = Path("data/massive/tapes/quotes_v1")
MAX_HALF_SPREAD_BP = 2000.0
SLOTS = 78
SLOT_NS = 300 * 10**9
CHUNK_ROWS = 4_000_000


def draw(rows: list[tuple], key: str) -> list[dict]:
    """The seeded draw: up to NAMES_PER_BUCKET (symbol, type, volume, tier) rows a bucket."""
    rng = random.Random(SEED + len(key))
    bounds = (0.0, *EDGES, 1e18)
    out = []
    for i, (lo, hi) in enumerate(zip(bounds, bounds[1:], strict=False)):
        pool = sorted(r for r in rows if lo <= r[2] < hi)
        pick = rng.sample(pool, min(NAMES_PER_BUCKET, len(pool)))
        out.append({"bucket": i, "pool": len(pool), "names": [list(r) for r in pick]})
    return out


def sample(out: Path) -> None:
    with EXTRA_NAMES.open() as held:
        extra = [r["symbol"] for r in csv.DictReader(held)]
    drawn = {}
    with psycopg.connect(Settings().database_url) as conn:
        for key, as_of in AS_OF.items():
            rows = conn.execute(
                "SELECT symbol, security_type, median_dollar_volume, tier_5m "
                "FROM universe_membership WHERE as_of = %s AND symbol NOT LIKE '%%~%%'",
                (as_of,),
            ).fetchall()
            buckets = draw(rows, key)
            names = sorted({n[0] for b in buckets for n in b["names"]} | set(extra))
            drawn[key] = {"as_of": as_of, "buckets": buckets, "read": names}
    (out / "qsample.json").write_text(json.dumps(drawn))


class SlotSums:
    """Spread x seconds and valid seconds, [name, slot], from quotes that arrive in time order a
    name. A name's last quote of a chunk stands until its first quote of a later one."""

    def __init__(self, names: list[str], open_ns: int) -> None:
        self._index = {name: i for i, name in enumerate(names)}
        self._open, self._close = open_ns, open_ns + SLOTS * SLOT_NS
        self._carry: dict[str, tuple[int, bool, float]] = {}
        self.weighted = np.zeros((len(names), SLOTS))
        self.seconds = np.zeros((len(names), SLOTS))

    def _add(self, name, start, end, valid, half) -> None:
        start = np.clip(start, self._open, self._close)
        end = np.clip(end, self._open, self._close)
        use = (end > start) & valid
        name, start, end, half = name[use], start[use], end[use], half[use]
        first = (start - self._open) // SLOT_NS
        count = (end - 1 - self._open) // SLOT_NS - first + 1
        rep = np.repeat(np.arange(len(start)), count)
        slot = first[rep] + np.arange(len(rep)) - np.repeat(np.cumsum(count) - count, count)
        lo = np.maximum(start[rep], self._open + slot * SLOT_NS)
        hi = np.minimum(end[rep], self._open + (slot + 1) * SLOT_NS)
        held = (hi - lo) / 1e9
        np.add.at(self.weighted, (name[rep], slot), held * half[rep])
        np.add.at(self.seconds, (name[rep], slot), held)

    def add(self, ticker: np.ndarray, at: np.ndarray, bid: np.ndarray, ask: np.ndarray) -> None:
        keep = np.isin(ticker, list(self._index))
        if not keep.any():
            return
        ticker, at, bid, ask = ticker[keep], at[keep], bid[keep], ask[keep]
        valid = (bid > 0) & (ask > bid)
        mid2 = ask + bid
        half = np.where(valid, (ask - bid) / np.where(mid2 > 0, mid2, 1.0) * 1e4, 0.0)
        valid &= half <= MAX_HALF_SPREAD_BP
        carried = [(k, *self._carry.pop(k)) for k in np.unique(ticker) if k in self._carry]
        if carried:
            names, times, oks, halves = zip(*carried, strict=True)
            ticker = np.concatenate([np.array(names), ticker])
            at = np.concatenate([np.array(times), at])
            valid = np.concatenate([np.array(oks), valid])
            half = np.concatenate([np.array(halves), half])
        order = np.argsort(ticker, kind="stable")  # a carried quote stays before its name's rows
        ticker, at, valid, half = ticker[order], at[order], valid[order], half[order]
        last = np.r_[ticker[1:] != ticker[:-1], True]
        for i in np.nonzero(last)[0]:
            self._carry[ticker[i]] = (int(at[i]), bool(valid[i]), float(half[i]))
        name = np.array([self._index[t] for t in ticker[~last]], dtype=int)
        self._add(name, at[~last], np.r_[at[1:], 0][~last], valid[~last], half[~last])

    def finish(self) -> None:
        """Each name's last quote stands to the close."""
        for name, (at, valid, half) in self._carry.items():
            self._add(
                np.array([self._index[name]]),
                np.array([at]),
                np.array([self._close]),
                np.array([valid]),
                np.array([half]),
            )
        self._carry.clear()


def extract(day: str, out: Path, min_free_gib: float) -> None:
    names = json.loads((out / "qsample.json").read_text())[DAYS[day]]["read"]
    opened = dt.datetime.combine(dt.date.fromisoformat(day), dt.time(9, 30), NEW_YORK)
    sums = SlotSums(names, int(opened.timestamp()) * 10**9)
    rows = 0
    for chunk in pd.read_csv(
        QUOTES / day[:4] / day[5:7] / f"{day}.csv.gz",
        usecols=["ticker", "ask_price", "bid_price", "sip_timestamp"],
        dtype={"ticker": "str", "ask_price": "float64", "bid_price": "float64"},
        keep_default_na=False,
        na_values={"ask_price": [""], "bid_price": [""]},
        chunksize=CHUNK_ROWS,
    ):
        if mem_available_bytes() < min_free_gib * 2**30:
            raise SystemExit(f"under {min_free_gib} GiB of memory free: stopped")
        rows += len(chunk)
        sums.add(
            chunk.ticker.to_numpy(dtype=str),
            chunk.sip_timestamp.to_numpy(),
            chunk.bid_price.to_numpy(),
            chunk.ask_price.to_numpy(),
        )
    sums.finish()
    np.savez(
        out / f"q_{day}.npz",
        tick=np.array(names),
        NUM=sums.weighted,
        DEN=sums.seconds,
        rows=rows,
    )
    print(f"{day}: {rows} rows")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("sample", "extract"))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--day", choices=sorted(DAYS))
    parser.add_argument("--min-free-gib", type=float, default=20.0)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    if args.mode == "sample":
        sample(args.out)
    elif args.day is None:
        parser.error("extract needs --day")
    else:
        extract(args.day, args.out, args.min_free_gib)


if __name__ == "__main__":
    main()
