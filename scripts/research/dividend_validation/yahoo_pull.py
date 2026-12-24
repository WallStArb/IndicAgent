"""Yahoo dividend histories for the member names Massive is silent on that still trade.

    python -m scripts.research.dividend_validation.yahoo_pull --inputs inputs.pkl --out DIR

Files only. The V1 sample list is written before the first request. Held-out payloads (every
sampled name, and every odd-half name) go to DIR/sealed and are never read back here; nothing
about their content is counted or printed. A rerun skips names that already have an answer.
"""

from __future__ import annotations

import argparse
import asyncio
import gzip
import hashlib
import json
import time
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

from scripts.research.dividend_validation import population
from scripts.research.dividend_validation.halves import DEVELOPMENT, half_of
from src.providers import yahoo

SEALED = "sealed"
OPEN = "development"
_CONCURRENCY = 3
_ATTEMPTS = 3


def folder(symbol: str, sample: set[str]) -> str:
    return SEALED if symbol in sample or half_of(symbol) != DEVELOPMENT else OPEN


async def _pull(symbol: str, ticker: str, path: Path, gate: asyncio.Semaphore) -> str:
    async with gate:
        for attempt in range(_ATTEMPTS):
            rows, error = await yahoo.fetch_daily_close_and_dividends(ticker)
            if error is None:
                body = "".join(f"{d.isoformat()},{c!r},{v!r}\n" for d, c, v in rows)
                path.write_bytes(gzip.compress(("date,close,dividend\n" + body).encode()))
                return "ok"
            if yahoo.is_permanent_no_data(error):
                return "no_data"
            await asyncio.sleep(20 * (attempt + 1))
        return f"failed: {error.split(':')[0]}"


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    inputs = population.load_inputs(args.inputs)
    names = population.silent_trading_members(inputs)
    types = {i.symbol: i.security_type for i in inputs.identities}
    sample = set(population.v1_sample(names, types))
    for sub in (OPEN, SEALED):
        (args.out / sub).mkdir(parents=True, exist_ok=True)
    (args.out / "v1_sample.json").write_text(json.dumps(sorted(sample)))
    manifest = args.out / "manifest.jsonl"
    done = set()
    if manifest.exists():
        done = {
            m["symbol"]
            for m in map(json.loads, manifest.read_text().splitlines())
            if not m["status"].startswith("failed")
        }
    todo = [s for s in names if s not in done]
    print(f"names {len(names)} sample {len(sample)} to pull {len(todo)}", flush=True)
    gate = asyncio.Semaphore(_CONCURRENCY)
    started = time.monotonic()

    async def one(symbol: str) -> None:
        ticker = population.current_ticker(inputs.index.by_symbol[symbol])
        sub = folder(symbol, sample)
        path = args.out / sub / f"{hashlib.md5(symbol.encode()).hexdigest()}.csv.gz"
        status = await _pull(symbol, ticker, path, gate)
        line = {
            "symbol": symbol,
            "ticker": ticker,
            "folder": sub,
            "status": status,
            "file": f"{sub}/{path.name}" if status == "ok" else None,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest() if status == "ok" else None,
            "fetched_at": datetime.now(UTC).isoformat(),
        }
        with manifest.open("a") as f:
            f.write(json.dumps(line) + "\n")

    await asyncio.gather(*(one(s) for s in todo))
    statuses = Counter(
        m["status"]
        for m in map(json.loads, manifest.read_text().splitlines())
        if m["folder"] == OPEN
    )
    print(f"development statuses {dict(statuses)} seconds {time.monotonic() - started:.0f}")


if __name__ == "__main__":
    asyncio.run(main())
