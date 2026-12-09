"""Integration: a Massive operator split row applies under the writer role (fixes ab9490844).

`_apply_decided` sets `bar_derivation_writer` before it enriches a row, and the Massive row's
judge needs the audit parameters. Since todo 700 `read_apr` joins `config_schema`, which that
role cannot select, so every Massive operator row failed at apply while the unit tests (a
stub connection) passed. This runs the real path on the disposable test cluster: a dry run
(commit False) of one calendar_market row, judged against a stored canonical step, must report
its row instead of raising a permission error.
"""

from __future__ import annotations

import csv
import math
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import psycopg
import pytest

from scripts.ops.bars import ops_split_calendar_audit as audit
from tests.integration.db import TEST_DB_NAME, TEST_DB_URL

pytestmark = [pytest.mark.integration, pytest.mark.requires_db]

_DAY = datetime(2021, 3, 2, tzinfo=UTC)  # the split's last old-scale canonical session
_REAL_MOVE = math.log(0.98)  # the day's real move across the date


@pytest.fixture()
def symbol():
    conn = psycopg.connect(TEST_DB_URL, autocommit=True)
    assert conn.execute("SELECT current_database()").fetchone()[0] == TEST_DB_NAME
    name = f"ZZSPL{uuid.uuid4().hex[:6].upper()}"
    conn.execute(
        "INSERT INTO instruments (symbol, base, is_active, contract_details) "
        'VALUES (%s, %s, false, \'{"asset_class": "test"}\'::jsonb)',
        (name, name),
    )
    # Massive stamps its day bar at midnight New York (window_start); EST is UTC-5 in March.
    for back in range(3):
        stamp = datetime(2021, 3, 2, 5, 0, tzinfo=UTC) - timedelta(days=back)
        conn.execute(
            "INSERT INTO ohlcv_raw (timestamp, symbol, timeframe, vendor, kind, open, high, low, close, volume) "
            "VALUES (%s, %s, '1d', 'massive', 'sip_flat', 300, 301, 299, 300, 1000)",
            (stamp, name),
        )
    # Canonical: old scale on the effective date, the new scale (one third, less the real move) after it.
    for stamp, close in ((_DAY, 300.0), (_DAY + timedelta(days=1), 100.0 * math.exp(_REAL_MOVE))):
        conn.execute(
            "INSERT INTO market_data_ohlcv (timestamp, symbol, timeframe, open, high, low, close, volume, vendor, kind) "
            "VALUES (%s, %s, '1d', %s, %s, %s, %s, 1000, 'massive', 'sip_flat')",
            (stamp, name, close, close, close, close),
        )
    try:
        yield name
    finally:
        conn.execute("DELETE FROM market_data_ohlcv WHERE symbol = %s", (name,))
        conn.execute("DELETE FROM ohlcv_raw WHERE symbol = %s", (name,))
        conn.execute("DELETE FROM instruments WHERE symbol = %s", (name,))


def test_a_massive_operator_row_is_judged_under_the_writer_role(
    symbol: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    rows = tmp_path / "rows.csv"
    with rows.open("w", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(audit.OPERATOR_ROWS_COLUMNS)
        writer.writerow(
            [symbol, "2021-03-02", 3, audit.MASSIVE_ROUTE, _REAL_MOVE, "test split", "synthetic"]
        )
    settings = SimpleNamespace(database_url=TEST_DB_URL)
    assert audit.apply_rows(settings, rows, commit=False) == 0
    assert "dry run, would write 1 of 1 decided rows" in capsys.readouterr().out
