"""Live-DB proof of the three-way atomic write (phase 189 plan 01, CD-04, CD-05, CD-14).

Runs on indicagent_test (rebuilt by the integration conftest; moved here from tests/unit/scripts
in plan 185-39, todo 494: it used to write the live database, and the ingress contract's
ohlcv_load rows would have left ZZ189 residue there). Real tables, real NOLOGIN roles and
grants: a request row, the raw rows and the ohlcv_coverage row either all commit or none do. Since
phase 191 plan 06 the ledger is per source: a row counts the provider's own ohlcv_raw rows.
Every fixture asserts the database name before any write.

Each case uses its own synthetic symbol (ZZ189 + random hex) at the current UTC hour, so the
raw rows land in an uncompressed chunk and no real series is touched. ohlcv_request has an
FK to instruments, so the case registers the symbol as an inactive instrument first.

Cleanup: ohlcv_request (migration 380) is append-only by trigger, so removing the synthetic rows
needs session_replication_role = replica for that DELETE, inside a transaction scoped to the test
symbol. That bypass is test-only; production code never deletes a request.
"""

from __future__ import annotations

import re
import threading
import uuid
from datetime import UTC, datetime, timedelta

import psycopg
import pytest

from scripts.infrastructure.backfill import _intraday_persist
from scripts.infrastructure.backfill._intraday_persist import persist_chunk_atomically
from services.ohlcv_coverage_writer import (
    CoverageDelta,
    rebuild_from_stored_state,
    record_fetch_outcome,
    refresh_1d_bounds,
    upsert_coverage,
)
from services.ohlcv_raw_writer import RawRow
from tests.integration.db import TEST_DB_NAME, TEST_DB_URL

_N_BARS = 3
_DAY = timedelta(days=1)

pytestmark = pytest.mark.integration


def _symbol() -> str:
    return f"ZZ189{uuid.uuid4().hex[:6].upper()}"


def _register(conn: psycopg.Connection, symbol: str) -> None:
    conn.execute(
        "INSERT INTO instruments (symbol, base, is_active, contract_details) "
        'VALUES (%s, %s, false, \'{"asset_class": "test"}\'::jsonb)',
        (symbol, symbol),
    )


def _cleanup(conn: psycopg.Connection, symbol: str) -> None:
    with conn.transaction():
        conn.execute("DELETE FROM ohlcv_coverage WHERE symbol = %s", (symbol,))
        conn.execute("DELETE FROM market_data_ohlcv WHERE symbol = %s", (symbol,))
        conn.execute("DELETE FROM ohlcv_raw WHERE symbol = %s", (symbol,))
        # The ingress contract writes ohlcv_load (FK RESTRICT on instruments) and revisions.
        conn.execute("DELETE FROM ohlcv_revision WHERE symbol = %s", (symbol,))
        conn.execute("DELETE FROM ohlcv_load WHERE symbol = %s", (symbol,))
        conn.execute("SET LOCAL session_replication_role = replica")
        conn.execute("DELETE FROM ohlcv_request WHERE symbol = %s", (symbol,))
        conn.execute("SET LOCAL session_replication_role = origin")
        conn.execute("DELETE FROM instruments WHERE symbol = %s", (symbol,))


def _counts(conn: psycopg.Connection, symbol: str) -> tuple[int, int, int]:
    return tuple(
        conn.execute(f"SELECT count(*) FROM {table} WHERE symbol = %s", (symbol,)).fetchone()[0]
        for table in ("ohlcv_request", "ohlcv_raw", "ohlcv_coverage")
    )


def _chunk(
    symbol: str,
    timeframe: str = "15m",
    stamps: list[datetime] | None = None,
    *,
    step: timedelta = timedelta(minutes=15),
) -> tuple[list[tuple], list[RawRow]]:
    """One answered ibkr page: by default 15m bars from the current hour."""
    if stamps is None:
        hour = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
        stamps = [hour + step * i for i in range(_N_BARS)]
    now = datetime.now(UTC)
    request = (
        uuid.uuid4(),
        uuid.uuid4(),
        symbol,
        timeframe,
        "ibkr",
        "SMART",
        "TRADES",
        None,
        stamps[0],
        stamps[-1] + step,
        None,
        "bars",
        None,
        None,
        len(stamps),
        None,
        "test-189-01",
        now,
        now,
        None,  # ask_id (migration 581): not an ask
        None,  # page_index
        None,  # terminal
        None,  # partial_bars (migration 479)
    )
    bars = [
        RawRow(ts, symbol, timeframe, "ibkr", "generic", 10.0, 11.0, 9.0, 10.5, 100)
        for ts in stamps
    ]
    return [request], bars


@pytest.fixture()
def live():
    conn = psycopg.connect(TEST_DB_URL, autocommit=True)
    assert conn.execute("SELECT current_database()").fetchone()[0] == TEST_DB_NAME
    symbol = _symbol()
    _register(conn, symbol)
    try:
        yield conn, symbol
    finally:
        _cleanup(conn, symbol)
        conn.close()


def _persist(
    conn: psycopg.Connection,
    symbol: str,
    *,
    timeframe: str = "15m",
    stamps: list[datetime] | None = None,
    step: timedelta = timedelta(minutes=15),
) -> tuple[int, int]:
    requests, bars = _chunk(symbol, timeframe, stamps, step=step)
    result = persist_chunk_atomically(
        conn,
        request_rows=requests,
        raw_rows=bars,
        coverage=CoverageDelta(
            symbol=symbol, timeframe=timeframe, destination="raw", fetched_at=datetime.now(UTC)
        ),
    )
    return result.n_requests, result.n_rows


def test_request_bars_and_coverage_commit_together(live):
    conn, symbol = live
    assert _persist(conn, symbol) == (1, _N_BARS)
    assert _counts(conn, symbol) == (1, _N_BARS, 1)
    row = conn.execute(
        "SELECT row_count, last_fetch_status, consecutive_failures, "
        "earliest_timestamp < latest_timestamp FROM ohlcv_coverage WHERE symbol = %s",
        (symbol,),
    ).fetchone()
    assert row == (_N_BARS, "ok", 0, True)


def test_coverage_failure_after_the_bar_insert_commits_none_of_the_three(live, monkeypatch):
    conn, symbol = live

    def _boom(*_args, **_kwargs):
        raise RuntimeError("forced coverage failure")

    monkeypatch.setattr(_intraday_persist, "upsert_coverage", _boom)
    with pytest.raises(RuntimeError, match="forced coverage failure"):
        _persist(conn, symbol)
    assert _counts(conn, symbol) == (0, 0, 0)


def test_no_data_never_increments_consecutive_failures(live):
    conn, symbol = live
    observed = []
    for status in ("error", "error", "no_data", "error"):
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute("SET LOCAL ROLE bar_derivation_writer")
                record_fetch_outcome(cur, symbol, "15m", status, datetime.now(UTC))
        observed.append(
            conn.execute(
                "SELECT consecutive_failures FROM ohlcv_coverage "
                "WHERE symbol = %s AND timeframe = '15m'",
                (symbol,),
            ).fetchone()[0]
        )
    assert observed == [1, 2, 0, 1]


def _insert_raw(conn, symbol, timeframe, vendor, kind, stamps, volume=100):
    conn.cursor().executemany(
        "INSERT INTO ohlcv_raw "
        '("timestamp", symbol, timeframe, vendor, kind, open, high, low, close, volume) '
        "VALUES (%s, %s, %s, %s, %s, 10, 11, 9, 10.5, %s)",
        [(ts, symbol, timeframe, vendor, kind, volume) for ts in stamps],
    )


def test_refresh_1d_bounds_recomputes_from_the_providers_own_raw_rows(live):
    """The fetcher recomputes the 1d ledger row from the vendor's raw rows (a 1d answer carries
    no coverage delta); the fetch status and failure counter are left alone. A slot counts once
    whatever its kinds, zero-volume rows count (raw holds everything the vendor served), and
    another vendor's rows never enter the row."""
    conn, symbol = live
    today = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    days = [today - timedelta(days=d) for d in (3, 2, 1)]
    with conn.transaction():
        _insert_raw(conn, symbol, "1d", "ibkr", "smart_trades", [days[0], days[1]])
        _insert_raw(conn, symbol, "1d", "ibkr", "smart_adjusted", [days[1]])
        _insert_raw(conn, symbol, "1d", "ibkr", "venue_nyse", [days[2]], volume=0)
        _insert_raw(conn, symbol, "1d", "tradier", "consolidated", [today - timedelta(days=9)])
        conn.execute("SET LOCAL ROLE bar_derivation_writer")
        cur = conn.cursor()
        record_fetch_outcome(cur, symbol, "1d", "error", datetime.now(UTC))
        assert refresh_1d_bounds(cur, [symbol, symbol]) == 1
        assert refresh_1d_bounds(cur, [symbol], provider="tradier") == 1
    row = conn.execute(
        "SELECT earliest_timestamp, latest_timestamp, row_count, last_fetch_status, "
        "consecutive_failures FROM ohlcv_coverage "
        "WHERE symbol = %s AND timeframe = '1d' AND provider = 'ibkr'",
        (symbol,),
    ).fetchone()
    assert row == (days[0], days[2], 3, "error", 1)
    assert conn.execute(
        "SELECT row_count FROM ohlcv_coverage WHERE symbol = %s AND provider = 'tradier'",
        (symbol,),
    ).fetchone() == (1,)


def test_refresh_1d_bounds_with_no_symbols_issues_no_sql():
    class _NoSql:
        def execute(self, *args, **kwargs):  # pragma: no cover - must not run
            raise AssertionError("no SQL expected")

    assert refresh_1d_bounds(_NoSql(), []) == 0


def _days(n: int) -> list[datetime]:
    """n session stamps, one a day, ending yesterday: the current chunk, uncompressed."""
    today = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    return [today - timedelta(days=d) for d in range(n, 0, -1)]


def _ledger_1d(conn: psycopg.Connection, symbol: str) -> tuple | None:
    return conn.execute(
        "SELECT earliest_timestamp, latest_timestamp, row_count FROM ohlcv_coverage "
        "WHERE symbol = %s AND timeframe = '1d' AND provider = 'ibkr'",
        (symbol,),
    ).fetchone()


def _recompute_1d(conn: psycopg.Connection, symbol: str) -> None:
    with conn.transaction():
        conn.execute("SET LOCAL ROLE bar_derivation_writer")
        refresh_1d_bounds(conn.cursor(), [symbol], provider="ibkr")


def _store_1d_page(conn: psycopg.Connection, symbol: str, stamps: list[datetime]) -> None:
    _persist(conn, symbol, timeframe="1d", stamps=stamps, step=_DAY)


def test_a_1d_page_extends_the_ledger_to_what_a_recompute_would_hold(live):
    """The insert path. A vendor page only adds stamps, so its delta leaves the 1d ledger exactly
    where the recompute would: bounds extend by the new stamps, a stamp already held adds none."""
    conn, symbol = live
    d = _days(5)
    with conn.transaction():
        _insert_raw(conn, symbol, "1d", "ibkr", "generic", d[:2])
    _recompute_1d(conn, symbol)
    assert _ledger_1d(conn, symbol) == (d[0], d[1], 2)

    _store_1d_page(conn, symbol, [d[1], d[3], d[4]])
    assert _ledger_1d(conn, symbol) == (d[0], d[4], 4)
    _store_1d_page(conn, symbol, [d[4]])  # nothing new: nothing moves
    assert _ledger_1d(conn, symbol) == (d[0], d[4], 4)

    _recompute_1d(conn, symbol)
    assert _ledger_1d(conn, symbol) == (d[0], d[4], 4)


def test_a_replaced_1d_span_is_set_right_only_by_the_recompute(live):
    """The replace path (a reload that drops days and serves others): raw changed without a page,
    the delta cannot see it, and the recompute resets the bounds and the count."""
    conn, symbol = live
    d = _days(5)
    with conn.transaction():
        _insert_raw(conn, symbol, "1d", "ibkr", "generic", d[:2])
    _recompute_1d(conn, symbol)
    with conn.transaction():
        conn.execute(
            'DELETE FROM ohlcv_raw WHERE symbol = %s AND timeframe = %s AND "timestamp" = %s',
            (symbol, "1d", d[0]),
        )
        _insert_raw(conn, symbol, "1d", "ibkr", "generic", [d[3]])
    assert _ledger_1d(conn, symbol) == (d[0], d[1], 2)  # stale until recomputed
    _recompute_1d(conn, symbol)
    assert _ledger_1d(conn, symbol) == (d[1], d[3], 2)


@pytest.mark.parametrize(("dropped", "lo", "hi"), [(0, 1, 3), (-1, 0, 2)])
def test_a_1d_row_deleted_at_either_end_is_set_right_only_by_the_recompute(live, dropped, lo, hi):
    """The delete path (the 512 exclusion's tombstone, once it is built): a bound shrinks only
    through the recompute."""
    conn, symbol = live
    d = _days(4)
    with conn.transaction():
        _insert_raw(conn, symbol, "1d", "ibkr", "generic", d)
    _recompute_1d(conn, symbol)
    with conn.transaction():
        conn.execute(
            'DELETE FROM ohlcv_raw WHERE symbol = %s AND timeframe = %s AND "timestamp" = %s',
            (symbol, "1d", d[dropped]),
        )
    assert _ledger_1d(conn, symbol) == (d[0], d[3], 4)  # stale until recomputed
    _recompute_1d(conn, symbol)
    assert _ledger_1d(conn, symbol) == (d[lo], d[hi], 3)


class _RecordingCursor:
    """Keeps every ledger statement with its parameters; the lock statement is not ledger SQL."""

    rowcount = 1

    def __init__(self) -> None:
        self.calls: list[tuple[str, object]] = []

    def execute(self, sql: str, params: object = None) -> None:
        if "pg_advisory_xact_lock" not in sql:
            self.calls.append((sql, params))


# The two statements refresh_1d_bounds issued before it probed the named symbols: an aggregate
# over raw and a zeroing UPDATE whose NOT EXISTS read every 1d row of the vendor.
_OLD_UPSERT = """
INSERT INTO ohlcv_coverage (symbol, timeframe, earliest_timestamp, latest_timestamp, row_count, provider)
SELECT symbol, '1d', min("timestamp"), max("timestamp"), count(DISTINCT "timestamp"), %s
FROM ohlcv_raw
WHERE vendor = %s AND timeframe = '1d' AND kind <> ALL(%s) AND symbol = ANY(%s)
GROUP BY symbol
ON CONFLICT (symbol, timeframe, provider) DO UPDATE SET
    earliest_timestamp = EXCLUDED.earliest_timestamp,
    latest_timestamp = EXCLUDED.latest_timestamp,
    row_count = EXCLUDED.row_count
"""
_OLD_ZERO = """
UPDATE ohlcv_coverage c SET earliest_timestamp = NULL, latest_timestamp = NULL, row_count = 0
WHERE c.provider = %s AND c.timeframe = '1d' AND c.symbol = ANY(%s)
  AND (c.row_count <> 0 OR c.earliest_timestamp IS NOT NULL OR c.latest_timestamp IS NOT NULL)
  AND NOT EXISTS (SELECT 1 FROM ohlcv_raw m WHERE m.symbol = c.symbol AND m.timeframe = c.timeframe
                  AND m.vendor = c.provider AND NOT (m.timeframe = '1d' AND m.kind = ANY(%s)))
"""


def _ledger_rows(conn: psycopg.Connection, names: list[str]) -> list[tuple]:
    return conn.execute(
        "SELECT symbol, timeframe, provider, earliest_timestamp, latest_timestamp, row_count, "
        "last_fetch_status, consecutive_failures FROM ohlcv_coverage "
        "WHERE symbol = ANY(%s) ORDER BY 1, 2, 3",
        (names,),
    ).fetchall()


def test_the_1d_recompute_equals_the_two_statements_it_replaces(live):
    """One statement now does what the aggregate and the zeroing UPDATE did: covering rows set the
    bounds and the count, a row held only under an adjusted kind or none at all zeroes an existing
    ledger row, a symbol with neither gets no row, an unnamed symbol is not touched, and the
    fetch status and the failure counter stay the fetcher's."""
    conn, named = live
    covered, adjusted_only, bare, never_seen, unnamed = (
        named,
        _symbol(),
        _symbol(),
        _symbol(),
        _symbol(),
    )
    names = [covered, adjusted_only, bare, never_seen, unnamed]
    for extra in names[1:]:
        _register(conn, extra)
    d = _days(4)
    try:
        with conn.transaction():
            _insert_raw(conn, covered, "1d", "ibkr", "smart_trades", d[:2])
            _insert_raw(conn, covered, "1d", "ibkr", "smart_adjusted", [d[2]])
            _insert_raw(conn, adjusted_only, "1d", "ibkr", "smart_adjusted", [d[0]])
            _insert_raw(conn, unnamed, "1d", "ibkr", "smart_trades", d)
            for name, count in ((covered, 9), (adjusted_only, 1), (bare, 7), (unnamed, 40)):
                conn.execute(
                    "INSERT INTO ohlcv_coverage (symbol, timeframe, provider, earliest_timestamp, "
                    "latest_timestamp, row_count, last_fetch_status, consecutive_failures) "
                    "VALUES (%s, '1d', 'ibkr', %s, %s, %s, 'error', 3)",
                    (name, d[0], d[1], count),
                )
        asked = [covered, adjusted_only, bare, never_seen]
        kinds = ["smart_adjusted"]
        old = [
            (_OLD_UPSERT, ("ibkr", "ibkr", kinds, sorted(asked))),
            (_OLD_ZERO, ("ibkr", sorted(asked), kinds)),
        ]
        recorder = _RecordingCursor()
        refresh_1d_bounds(recorder, asked, provider="ibkr")
        assert len(recorder.calls) == 1

        def ledger_after(statements: list[tuple[str, object]]) -> dict[str, tuple]:
            with conn.transaction(force_rollback=True):
                conn.execute("SET LOCAL ROLE bar_derivation_writer")
                conn.execute(
                    "SELECT pg_advisory_xact_lock_shared(hashtextextended('ohlcv_coverage_ledger', 0))"
                )
                for sql, params in statements:
                    conn.cursor().execute(sql, params)
                return {row[0]: row for row in _ledger_rows(conn, names)}

        want = {
            row[0]: row
            for row in (
                (covered, "1d", "ibkr", d[0], d[1], 2, "error", 3),
                (adjusted_only, "1d", "ibkr", None, None, 0, "error", 3),
                (bare, "1d", "ibkr", None, None, 0, "error", 3),
                (unnamed, "1d", "ibkr", d[0], d[1], 40, "error", 3),  # not named: not touched
            )
        }
        assert ledger_after(old) == want
        assert ledger_after(recorder.calls) == want
    finally:
        for extra in names[1:]:
            _cleanup(conn, extra)


def test_every_raw_scan_of_the_1d_recompute_carries_the_symbol_as_its_own_condition(live):
    """The plan, not the row counts: on any data size each scan of raw must filter by the symbol
    itself. The zeroing UPDATE it replaces met the symbol only as a join condition, so the planner
    read every 1d row of the vendor on each call."""
    conn, symbol = live
    with conn.transaction():
        _insert_raw(conn, symbol, "1d", "ibkr", "smart_trades", _days(2))
    recorder = _RecordingCursor()
    refresh_1d_bounds(recorder, [symbol], provider="ibkr")
    ((sql, params),) = recorder.calls
    plan = "\n".join(
        line for (line,) in conn.execute("EXPLAIN (COSTS OFF) " + sql, params).fetchall()
    ).splitlines()
    scans = [
        (i, len(line) - len(line.lstrip()))
        for i, line in enumerate(plan)
        if re.search(r"->.*\bScan\b.* on _hyper_\d+_\d+_chunk\b", line)
    ]
    assert scans, plan
    for i, depth in scans:
        conditions = []
        for line in plan[i + 1 :]:
            if len(line) - len(line.lstrip()) <= depth:
                break
            conditions.append(line)
        assert any(
            ("Index Cond:" in c or "Filter:" in c) and "symbol" in c for c in conditions
        ), plan


def test_rebuild_from_stored_state_recomputes_stale_rows_in_place(live):
    """189-06: a writer that stored bars around the ledger (the todo 449 lane, coverage=None)
    leaves the row stale; the rebuild recomputes its bounds and count from the vendor's raw
    rows and keeps the failure counter, and a scoped rebuild touches only its symbol."""
    conn, symbol = live
    _persist(conn, symbol)  # ledger row: _N_BARS rows, ok, 0 failures
    hour = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
    # Two more raw rows stored with no coverage delta, as the lane did, plus one charged failure.
    with conn.transaction():
        _insert_raw(
            conn,
            symbol,
            "15m",
            "ibkr",
            "named",
            [hour + timedelta(minutes=15 * i) for i in (_N_BARS, _N_BARS + 1)],
        )
    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute("SET LOCAL ROLE bar_derivation_writer")
            record_fetch_outcome(cur, symbol, "15m", "error", datetime.now(UTC))
    before = conn.execute(
        "SELECT row_count, latest_timestamp FROM ohlcv_coverage "
        "WHERE symbol = %s AND timeframe = '15m'",
        (symbol,),
    ).fetchone()
    assert before[0] == _N_BARS
    other_before = conn.execute(
        "SELECT count(*), sum(row_count) FROM ohlcv_coverage WHERE symbol <> %s", (symbol,)
    ).fetchone()

    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute("SET LOCAL ROLE bar_derivation_writer")
            assert rebuild_from_stored_state(cur, [symbol], provider="ibkr") == 1
            assert rebuild_from_stored_state(cur, [], provider="ibkr") == 0

    row = conn.execute(
        "SELECT earliest_timestamp, latest_timestamp, row_count, consecutive_failures, "
        "last_fetch_status FROM ohlcv_coverage WHERE symbol = %s AND timeframe = '15m'",
        (symbol,),
    ).fetchone()
    assert row[0] == hour
    assert row[1] == hour + timedelta(minutes=15 * (_N_BARS + 1))
    assert row[2] == _N_BARS + 2
    # The failure counter is the fetcher's own; the request (older) does not override the
    # newer error outcome.
    assert row[3:] == (1, "error")
    assert (
        conn.execute(
            "SELECT count(*), sum(row_count) FROM ohlcv_coverage WHERE symbol <> %s", (symbol,)
        ).fetchone()
        == other_before
    )


def test_rebuild_counts_each_providers_own_raw_rows_whatever_is_canonical(live):
    """Raw is per source: the ibkr row counts every ibkr raw row of the series, including slots
    alpaca also holds (and might win canonically), and the alpaca row counts alpaca's. A rebuild
    with provider None covers every provider, and an unknown provider raises before any SQL."""
    conn, symbol = live
    hour = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
    slots = [hour + timedelta(minutes=5 * i) for i in range(6)]
    with conn.transaction():
        _insert_raw(conn, symbol, "5m", "ibkr", "named", slots[:4])
        _insert_raw(conn, symbol, "5m", "alpaca", "sip_rth", slots[2:], volume=0)
    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute("SET LOCAL ROLE bar_derivation_writer")
            assert rebuild_from_stored_state(cur, [symbol]) == 2
            with pytest.raises(ValueError, match="unknown coverage provider"):
                rebuild_from_stored_state(cur, [symbol], provider="tradier")
    rows = conn.execute(
        "SELECT provider, row_count, earliest_timestamp, latest_timestamp FROM ohlcv_coverage "
        "WHERE symbol = %s AND timeframe = '5m' ORDER BY provider",
        (symbol,),
    ).fetchall()
    assert rows == [("alpaca", 4, slots[2], slots[5]), ("ibkr", 4, slots[0], slots[3])]
    for provider, count, earliest, latest in rows:
        assert conn.execute(
            'SELECT count(*), min("timestamp"), max("timestamp") FROM ohlcv_raw '
            "WHERE symbol = %s AND timeframe = '5m' AND vendor = %s",
            (symbol, provider),
        ).fetchone() == (count, earliest, latest)


# ---------------------------------------------------------------------------
# The live post-flip shape (phase 190 plan 02, applied at the 190-06 cutover): a second
# provider upserts a DISTINCT row. Through waves 1-4 this case simulated the WHOLE flip
# inside one force-rolled-back transaction (465 was committed but un-applied); since the
# cutover the live schema carries the (symbol, timeframe, provider) PK and the writer
# targets it, so the assertion runs directly against indicagent_test. upsert_coverage is
# called directly: persist_chunk_atomically demands an idle connection and the fixture
# owns cleanup.
# ---------------------------------------------------------------------------


def test_a_second_provider_upserts_a_distinct_row(live):
    conn, symbol = live
    now = datetime.now(UTC)
    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute("SET LOCAL ROLE bar_derivation_writer")
            delta = dict(symbol=symbol, timeframe="15m", destination="raw", fetched_at=now)
            upsert_coverage(
                cur,
                CoverageDelta(**delta, provider="ibkr"),
                earliest=now,
                latest=now,
                n_new_rows=3,
            )
            upsert_coverage(
                cur,
                CoverageDelta(**delta, provider="alpaca"),
                earliest=now,
                latest=now,
                n_new_rows=2,
            )
            rows = cur.execute(
                "SELECT provider, row_count FROM ohlcv_coverage "
                "WHERE symbol = %s AND timeframe = '15m' ORDER BY provider",
                (symbol,),
            ).fetchall()
            assert rows == [("alpaca", 2), ("ibkr", 3)]


def test_rebuild_zeroes_a_provider_row_with_no_raw_and_no_requests(live):
    """Review finding 4 (plan 191-06): a pre-191 Tradier-era 1d bound under the ibkr label, with
    no ibkr raw row and no ibkr request, is zeroed; a row that still has raw is untouched, and
    the fetcher's own state (status, failure counter) is never touched."""
    conn, symbol = live
    day = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    with conn.transaction():
        _insert_raw(conn, symbol, "1d", "tradier", "consolidated", [day - timedelta(days=2)])
        conn.execute(
            "INSERT INTO ohlcv_coverage (symbol, timeframe, earliest_timestamp, latest_timestamp, "
            "row_count, provider, last_fetch_status, consecutive_failures) "
            "VALUES (%s, '1d', %s, %s, 2954, 'ibkr', 'error', 6)",
            (symbol, day - timedelta(days=9), day - timedelta(days=2)),
        )
    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute("SET LOCAL ROLE bar_derivation_writer")
            assert rebuild_from_stored_state(cur, [symbol], provider="ibkr") == 1
    assert conn.execute(
        "SELECT earliest_timestamp, latest_timestamp, row_count, last_fetch_status, "
        "consecutive_failures FROM ohlcv_coverage WHERE symbol = %s AND provider = 'ibkr'",
        (symbol,),
    ).fetchone() == (None, None, 0, "error", 6)


def _rebuilder(symbol: str, started: threading.Event, finished: threading.Event) -> None:
    with psycopg.connect(TEST_DB_URL) as conn:
        with conn.cursor() as cur:
            cur.execute("SET LOCAL ROLE bar_derivation_writer")
            started.set()
            rebuild_from_stored_state(cur, [symbol], provider="alpaca")
    finished.set()


def test_a_rebuild_waits_for_an_open_delta_and_does_not_overwrite_it(live):
    """The ledger lock (todo 640): a delta's raw row and coverage upsert are uncommitted when a
    rebuild starts. Without the lock the rebuild's snapshot misses the raw row, blocks on the
    ledger row, and after the delta commits overwrites its row_count with the stale aggregate
    (1 instead of 2). With it the rebuild waits for the delta to commit, then counts both."""
    conn, symbol = live
    hour = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
    first, second = hour + timedelta(minutes=5), hour + timedelta(minutes=10)
    with conn.transaction():
        _insert_raw(conn, symbol, "5m", "alpaca", "sip_rth", [first])
    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute("SET LOCAL ROLE bar_derivation_writer")
            rebuild_from_stored_state(cur, [symbol], provider="alpaca")  # the row exists: 1
    started, finished = threading.Event(), threading.Event()
    rebuilder = threading.Thread(target=_rebuilder, args=(symbol, started, finished))
    with conn.transaction():
        _insert_raw(conn, symbol, "5m", "alpaca", "sip_rth", [second])
        with conn.cursor() as cur:
            cur.execute("SET LOCAL ROLE bar_derivation_writer")
            delta = CoverageDelta(symbol, "5m", "raw", datetime.now(UTC), "alpaca")
            upsert_coverage(cur, delta, earliest=first, latest=second, n_new_rows=1)
            rebuilder.start()
            assert started.wait(10)
            assert not finished.wait(1.0), "the rebuild ran while a delta was open"
    rebuilder.join(timeout=10)
    assert finished.is_set()
    assert conn.execute(
        "SELECT row_count FROM ohlcv_coverage WHERE symbol = %s AND provider = 'alpaca'", (symbol,)
    ).fetchone() == (2,)
