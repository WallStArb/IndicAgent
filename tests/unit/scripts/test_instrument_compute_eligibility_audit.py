"""The compute-eligibility audit reads its timeframe stack and verdict window from APR, and the gate
it reports applies the latest-load freshness rule."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock

import pytest

from scripts.infrastructure.instrument_compute_eligibility_audit import (
    load_compute_timeframes,
    load_report_max_age_hours,
)
from src.intelligence.bars.verdict_gate import REQUIRED_CHECKS, fetch_verdict_scan
from tests.unit._apr_rows import apr_rows


def _conn_with_apr(apr):
    """A psycopg connection whose cursor answers the apr_read select with `apr`'s rows."""
    cursor = MagicMock()
    cursor.fetchall.return_value = apr_rows(apr)
    conn = MagicMock()
    conn.cursor.return_value.__enter__.return_value = cursor
    return conn, cursor


def test_load_compute_timeframes_reads_the_factory_key():
    conn, cursor = _conn_with_apr({"feature.factory.target_timeframes": ["1h", "1d"]})
    assert load_compute_timeframes(conn) == ["1h", "1d"]
    assert cursor.execute.call_args.args[1] == (["feature.factory.target_timeframes"],)


def test_load_compute_timeframes_fails_loudly_when_unset():
    conn, _ = _conn_with_apr({})
    with pytest.raises(RuntimeError, match="not set"):
        load_compute_timeframes(conn)


def test_load_report_max_age_hours_reads_the_apr_key_and_fails_loudly():
    key = "threshold.bar_integrity.report_max_age_hours"
    conn, cursor = _conn_with_apr({key: 30})
    assert load_report_max_age_hours(conn) == 30.0
    assert cursor.execute.call_args.args[1] == ([key],)
    conn, _ = _conn_with_apr({})
    with pytest.raises(RuntimeError, match="not set"):
        load_report_max_age_hours(conn)
    conn, _ = _conn_with_apr({key: 0})
    with pytest.raises(RuntimeError, match="positive"):
        load_report_max_age_hours(conn)


class _GateConn:
    """A fake psycopg connection answering the gate's two reads in order of their SQL."""

    def __init__(self, verdicts, loads=()):
        self.verdicts = verdicts
        self.loads = loads
        self._last = ""

    def cursor(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql, params=None):
        self._last = sql
        self._params = params

    def fetchall(self):
        if "integrity_monitor" in self._last:
            wanted = set(self._params["subjects"])
            return [v for v in self.verdicts if v[0] in wanted]
        return list(self.loads)


def _fresh_1d_verdicts(symbol):
    at = datetime.now(UTC) - timedelta(hours=1)
    return [(f"{symbol}|1d", check, True, at) for check in sorted(REQUIRED_CHECKS["1d"])]


def test_fetch_verdict_failures_applies_the_latest_load_freshness_rule():
    loaded = datetime.now(UTC) - timedelta(minutes=10)
    conn = _GateConn(_fresh_1d_verdicts("AAA"), loads=[("AAA", "1d", loaded)])
    scan = fetch_verdict_scan(conn, ["AAA"], ["1d"], 30.0)
    failures = scan.failures
    assert len(failures["AAA"]) == len(REQUIRED_CHECKS["1d"]) and all(
        "newer load" in r for r in failures["AAA"]
    )
