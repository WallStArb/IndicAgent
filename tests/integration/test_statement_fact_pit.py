"""statement_fact_pit on a small fixture, in a rolled-back transaction on the live database
(draft migration production/migrations_draft/statement_fact.sql; nothing is committed)."""

import asyncio
import json
import re
from pathlib import Path

import asyncpg
import pytest

from src.config.settings import Settings

_BODY = re.sub(
    r"(?m)^\s*(BEGIN|COMMIT);\s*$",
    "",
    (
        Path(__file__).resolve().parents[2] / "production/migrations_draft/statement_fact.sql"
    ).read_text(),
)
_CAPTURES = ["20260101", "20260102", "20260103", "20260104"]


def _hash(tag: str) -> str:
    return (tag * 64)[:64]


async def _run(check):
    dsn = Settings().database_url.replace("postgresql+asyncpg://", "postgresql://")
    try:
        conn = await asyncpg.connect(dsn, timeout=5)
    except (OSError, asyncpg.PostgresError):
        pytest.skip("database not reachable")
    tx = conn.transaction()
    await tx.start()
    try:
        await conn.execute(_BODY)
        for capture in _CAPTURES:
            await conn.execute(
                "INSERT INTO statement_capture (kind, capture_id, records, fields, status) "
                "VALUES ('income', $1, 6, ARRAY['revenue'], 'ok')",
                capture,
            )
        # key -> {capture: usable hash letter}
        keys = {
            "A": {0: "a", 1: "a", 2: "a", 3: "a"},  # stable all four
            "B": {0: "b", 1: "b", 2: "c", 3: "c"},  # restated at the third capture
            "C": {3: "a"},  # new in the newest capture
            "D": {0: "a", 1: "a", 2: "a"},  # gone from the newest capture
            "E": {1: "a", 2: "a", 3: "a"},  # first seen at the second capture
            "F": {0: "a", 1: "a", 3: "a"},  # a gap
        }
        for cik, seen in keys.items():
            for tag in sorted(set(seen.values())):
                first = _CAPTURES[min(i for i, t in seen.items() if t == tag)]
                await conn.execute(
                    "INSERT INTO statement_fact (kind, cik, period_end, timeframe, fiscal_year, "
                    "fiscal_quarter, lines_hash, usable_hash, filing_date, first_capture_id, "
                    "lines, excluded_lines, labels) VALUES ('income', $1, '2025-12-31', 'quarterly', "
                    "2025, 4, $2, $2, '2026-01-01', $3, $4::jsonb, $5::jsonb, '{}'::jsonb)",
                    cik,
                    _hash(tag),
                    first,
                    f'{{"revenue": {ord(tag)}}}',
                    '{"basic_shares_outstanding": 1.0}',
                )
            for i, tag in seen.items():
                await conn.execute(
                    "INSERT INTO statement_seen (kind, cik, period_end, timeframe, fiscal_year, "
                    "fiscal_quarter, capture_id, lines_hash, usable_hash) VALUES ('income', $1, "
                    "'2025-12-31', 'quarterly', 2025, 4, $2, $3, $3)",
                    cik,
                    _CAPTURES[i],
                    _hash(tag),
                )
        await check(conn)
    finally:
        await tx.rollback()
        await conn.close()


async def _rows(conn, as_of):
    out = await conn.fetch("SELECT * FROM statement_fact_pit($1) ORDER BY basis, cik", as_of)
    return {(r["basis"], r["cik"]): r for r in out}


def test_two_bases_as_of_the_newest_capture():
    async def check(conn):
        got = await _rows(conn, "20260104")
        assert {k for k in got if k[0] == "historical"} == {
            ("historical", "A"),
            ("historical", "E"),
        }
        assert {k for k in got if k[0] == "forward"} == {
            ("forward", "A"),
            ("forward", "B"),
            ("forward", "E"),
        }
        assert got[("forward", "B")]["forward_capture_id"] == "20260103"  # the restater re-enters
        assert got[("forward", "A")]["forward_capture_id"] == "20260101"
        assert got[("historical", "E")]["forward_capture_id"] == "20260102"
        assert json.loads(got[("forward", "B")]["lines"]) == {"revenue": ord("c")}
        assert all("basic_shares_outstanding" not in r["lines"] for r in got.values())

    asyncio.run(_run(check))


def test_a_read_as_of_an_earlier_capture_never_sees_later_ones():
    async def check(conn):
        got = await _rows(conn, "20260102")
        assert {k for k in got if k[0] == "historical"} == {
            ("historical", c) for c in ("A", "B", "D", "F")
        }
        assert all(r["forward_capture_id"] <= "20260102" for r in got.values())

    asyncio.run(_run(check))


def test_a_malformed_as_of_raises():
    async def check(conn):
        with pytest.raises(asyncpg.PostgresError, match="capture id"):
            await conn.fetch("SELECT * FROM statement_fact_pit('2026-01-04')")

    asyncio.run(_run(check))
