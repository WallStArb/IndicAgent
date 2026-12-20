"""Auction-hold replication list: the 201 names, drawn once with a seed fixed in this file. Read-only.

Pool: active names with compute_eligible_1d that are not compute_eligible (the 233 set), read from
`instruments` by identifier and flag only (no returns, volume or scan output). More than 201
qualify, so the list is a seeded sample of the sorted pool. The seed is a constant declared here
before any run; changing it makes a different list and a different sha256. Writes a one-name-per-line
file and prints its path, the pool size, the seed and its sha256 for the preregistration filing.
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
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.config.settings import Settings  # noqa: E402
from src.core.database_manager import connect_with_codecs  # noqa: E402

LIST_SIZE = 201
SEED = 20261220  # fixed before any run; the date the builder was written, not chosen from draws
_POOL_SQL = (
    "SELECT symbol FROM instruments "
    "WHERE is_active AND compute_eligible_1d AND NOT compute_eligible ORDER BY symbol"
)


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


async def _pool(dsn: str) -> list[str]:
    conn = await connect_with_codecs(dsn)
    try:
        return [r["symbol"] for r in await conn.fetch(_POOL_SQL)]
    finally:
        await conn.close()


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", required=True, help="list file to write")
    ap.add_argument("--dsn", default=None, help="default: Settings().database_url")
    args = ap.parse_args(argv)
    dsn = args.dsn or Settings().database_url.replace("postgresql+asyncpg://", "postgresql://")
    pool = asyncio.run(_pool(dsn))
    names = draw_names(pool)
    text = file_text(names)
    Path(args.out).write_text(text)
    print(
        f"path={args.out} pool={len(set(pool))} drawn={len(names)} seed={SEED} sha256={sha256_of(text)}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
