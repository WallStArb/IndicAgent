"""Auction-hold replication list: the 201 names, drawn once with a seed fixed in this file. Read-only.

Pool: active names with compute_eligible_1d that are not compute_eligible (the 233 set), read from
`instruments` by identifier and flag only, then kept only if they hold at least one 5m bar in
market_data_ohlcv_tradeable (a traded, non-quarantined bar) inside the declared window (existence
only, applied before the draw so a shortfall never forces a redraw). More than 201 qualify, so the
list is a seeded sample of the sorted filtered pool; no return, volume or scan output is read. The
seed is a constant declared here before any run; changing it makes a different list and a different
sha256.

The filing is protected: fewer than 201 qualifying names refuses with exit 2 and nothing written, and
an existing output file is never overwritten (exit 3; remove it by hand to draw again).

Writes a one-name-per-line file and prints its path, the pool size, the seed and its sha256 for the
preregistration filing.
Usage, from the repo root:
    nice -n 19 .venv/bin/python -m scripts.research.build_replication_names --out PATH
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import random
import sys
from collections.abc import Sequence
from datetime import UTC, date, datetime, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.config.settings import Settings  # noqa: E402
from src.core.database_manager import connect_with_codecs  # noqa: E402

LIST_SIZE = 201
SEED = 20261220  # fixed before any run; the date the builder was written, not chosen from draws
FIVE_MIN_WINDOW = (
    "2025-12-01",
    "2025-12-10",
)  # half open [start, end): the closeout window, 2025-12-01..09
_CHUNK = 200  # symbols per existence read (long ANY arrays go superlinear)
_FIVE_MIN_SQL = (
    "SELECT DISTINCT symbol FROM market_data_ohlcv_tradeable WHERE timeframe = '5m' "
    "AND timestamp >= $1 AND timestamp < $2 AND symbol = ANY($3)"
)
_POOL_SQL = (
    "SELECT symbol FROM instruments "
    "WHERE is_active AND compute_eligible_1d AND NOT compute_eligible ORDER BY symbol"
)
EXIT_SHORT_POOL = 2
EXIT_OUTPUT_EXISTS = 3


def draw_names(pool: Sequence[str], size: int = LIST_SIZE, seed: int = SEED) -> list[str]:
    """A sorted sample of `size` names from the sorted pool; the whole pool when it is no larger."""
    ordered = sorted(set(pool))
    if len(ordered) <= size:
        return ordered
    return sorted(random.Random(seed).sample(ordered, size))


def file_text(names: Sequence[str]) -> str:
    return "".join(f"{name}\n" for name in names)


def sha256_of(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def window_bounds(window: tuple[str, str] = FIVE_MIN_WINDOW) -> tuple[datetime, datetime]:
    """The window's bounds as UTC instants (the column is timestamptz), half open."""
    lo, hi = (date.fromisoformat(d) for d in window)
    return datetime.combine(lo, time.min, tzinfo=UTC), datetime.combine(hi, time.min, tzinfo=UTC)


async def _pool(dsn: str) -> tuple[list[str], list[str]]:
    """The flag pool and the part of it with a 5m bar in the window (both sorted)."""
    conn = await connect_with_codecs(dsn)
    try:
        pool = sorted(r["symbol"] for r in await conn.fetch(_POOL_SQL))
        bounds = window_bounds()
        has_5m: set[str] = set()
        for i in range(0, len(pool), _CHUNK):
            rows = await conn.fetch(_FIVE_MIN_SQL, *bounds, pool[i : i + _CHUNK])
            has_5m.update(r["symbol"] for r in rows)
        return pool, sorted(has_5m)
    finally:
        await conn.close()


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", required=True, help="list file to write (never overwritten)")
    ap.add_argument("--dsn", default=None, help="default: Settings().database_url")
    args = ap.parse_args(argv)
    out = Path(args.out)
    if out.exists():
        print(f"refused: {out} exists; remove it by hand to draw again", file=sys.stderr)
        return EXIT_OUTPUT_EXISTS
    dsn = args.dsn or Settings().database_url.replace("postgresql+asyncpg://", "postgresql://")
    pool, filtered = asyncio.run(_pool(dsn))
    if len(filtered) < LIST_SIZE:
        print(
            f"refused: pool_before={len(pool)} pool_after_5m={len(filtered)} is below "
            f"{LIST_SIZE}; no list written",
            file=sys.stderr,
        )
        return EXIT_SHORT_POOL
    names = draw_names(filtered)
    text = file_text(names)
    with out.open("x") as handle:
        handle.write(text)
    print(
        f"path={args.out} pool_before={len(pool)} pool_after_5m={len(filtered)} "
        f"window={FIVE_MIN_WINDOW} drawn={len(names)} seed={SEED} sha256={sha256_of(text)}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
