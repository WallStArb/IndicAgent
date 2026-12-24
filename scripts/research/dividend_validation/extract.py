"""Read-only extract of everything the dividend V1-V5 scorers need, saved once to files.

    python -m scripts.research.dividend_validation.extract --out DIR inputs|statements

``statements`` is one scan of the captured statements: flat annual rows, zeros and missing
values kept, split into one file per half (a CIK shared by both halves is in both). Prior closes
are read for development-half names only.
"""

from __future__ import annotations

import argparse
import asyncio
import gzip
import json
import pickle
from pathlib import Path

import asyncpg

from scripts.research.dividend_validation.halves import DEVELOPMENT, HELD_OUT, half_of
from services import dividend_event_writer as writer
from src.config.settings import Settings
from src.intelligence.bars import massive_dividends, massive_dividends_v2
from src.intelligence.bars.massive_symbol_map import TickerSpan
from src.intelligence.security_type import TYPE_RULE_ID

_STATEMENTS_SQL = """
SELECT c.endpoint, x->>'cik' AS cik, x->>'period_end' AS period_end,
       x->>'filing_date' AS filed_on, x->>'dividends' AS dividends,
       x->>'preferred_stock_dividends_declared' AS preferred
FROM reference_raw_current c JOIN reference_raw r USING (reference_raw_id)
CROSS JOIN LATERAL jsonb_array_elements(r.body->'results') x
WHERE c.vendor = 'massive' AND c.endpoint IN ('cash_flow_statements', 'income_statements')
  AND c.http_status = 200 AND x->>'timeframe' = 'annual'
"""


async def _identities(conn: asyncpg.Connection) -> list:
    types = {
        r["symbol"]: r["security_type"]
        for r in await conn.fetch(writer._V2_SECURITY_TYPES_SQL, TYPE_RULE_ID)
    }
    return writer.company_identities(await conn.fetch(writer._V2_IDENTITY_SQL), types)


async def extract_inputs(conn: asyncpg.Connection, out: Path) -> None:
    capture = writer.massive_capture(await conn.fetch(writer._MASSIVE_PAGES_SQL))
    spans = [
        TickerSpan(r["ticker_event_id"], r["symbol"], r["ticker"], r["valid_from"], r["valid_to"])
        for r in await conn.fetch(writer._MASSIVE_SPANS_SQL)
    ]
    records: list = []
    for page, raw_id in sorted(capture.page_ids.items()):
        body = json.loads(await conn.fetchval(writer._MASSIVE_BODY_SQL, raw_id))
        records += massive_dividends.parse_page(body, page)
    identities = await _identities(conn)
    index = massive_dividends_v2.CompanyIndex(spans, identities, capture.capture_date)
    collapsed = massive_dividends_v2.collapse_events(records, index, capture.capture_date)
    development = {s for s in index.by_symbol if half_of(s) == DEVELOPMENT}
    prev_close = await writer.MassiveDividendWriter._prev_closes(conn, collapsed, development, 7)
    data = {
        "capture_date": capture.capture_date,
        "spans": spans,
        "identities": identities,
        "records": records,
        "instruments": {
            r["symbol"]: r["is_active"]
            for r in await conn.fetch("SELECT symbol, is_active FROM instruments")
        },
        "membership": [
            (r["symbol"], r["as_of"], r["security_type"])
            for r in await conn.fetch(
                "SELECT symbol, as_of, security_type FROM universe_membership"
            )
        ],
        "prev_close": prev_close,
        "yahoo_coverage": {
            r["symbol"]: (r["covered_from"], r["covered_to"])
            for r in await conn.fetch(
                "SELECT symbol, covered_from, covered_to FROM dividend_event_coverage "
                "WHERE source = 'yahoo'"
            )
        },
        "yahoo_events": [
            (r["symbol"], r["ex_date"], r["amount"], r["prev_close"])
            for r in await conn.fetch(
                "SELECT symbol, ex_date, amount, prev_close FROM dividend_events "
                "WHERE source = 'yahoo'"
            )
        ],
    }
    (out / "inputs.pkl").write_bytes(pickle.dumps(data))
    print(f"records {len(records)} spans {len(spans)} member rows {len(data['membership'])}")


async def extract_statements(conn: asyncpg.Connection, out: Path) -> None:
    halves: dict[str, set[str]] = {}
    for identity in await _identities(conn):
        for cik in identity.ciks:
            halves.setdefault(cik, set()).add(half_of(identity.symbol))
    files = {h: gzip.open(out / f"statements_{h}.jsonl.gz", "wt") for h in (DEVELOPMENT, HELD_OUT)}
    try:
        async with conn.transaction():
            async for row in conn.cursor(_STATEMENTS_SQL, prefetch=5000):
                for h in halves.get(row["cik"], ()):
                    files[h].write(json.dumps(dict(row)) + "\n")
    finally:
        for f in files.values():
            f.close()


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("what", choices=("inputs", "statements"))
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    dsn = Settings().database_url.replace("postgresql+asyncpg://", "postgresql://")
    conn = await asyncpg.connect(dsn, server_settings={"default_transaction_read_only": "on"})
    try:
        await {"inputs": extract_inputs, "statements": extract_statements}[args.what](
            conn, args.out
        )
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
