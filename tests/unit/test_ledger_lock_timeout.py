"""take_ledger_lock's bound: lock_timeout is set before the lock, cleared after, and a refusal
is a named error (todo 728)."""

from __future__ import annotations

import psycopg.errors
import pytest

from services.bar_reconciliation_audit import _IntegrityParams
from services.ohlcv_coverage_writer import (
    _LEDGER_LOCK_EXCLUSIVE_SQL,
    _LEDGER_LOCK_SHARED_SQL,
    LedgerLockTimeout,
    take_ledger_lock,
)


class _Cursor:
    def __init__(self, refuse: bool = False) -> None:
        self.calls: list[tuple[str, object]] = []
        self._refuse = refuse

    def execute(self, sql: str, params: object = None) -> None:
        self.calls.append((sql, params))
        if self._refuse and "advisory" in sql:
            raise psycopg.errors.LockNotAvailable("canceling statement due to lock timeout")


def test_the_bound_is_set_before_the_lock_and_cleared_once_it_is_held():
    cur = _Cursor()
    take_ledger_lock(cur, exclusive=True, timeout_s=900)
    assert [sql for sql, _ in cur.calls][1] == _LEDGER_LOCK_EXCLUSIVE_SQL
    assert cur.calls[0][1] == ("900s",) and "set_config('lock_timeout'" in cur.calls[0][0]
    assert "'0'" in cur.calls[2][0]  # the bound covers the lock wait, not the rebuild after it


def test_a_refused_lock_is_a_named_error_and_leaves_no_bound_to_clear():
    with pytest.raises(LedgerLockTimeout, match="900 s"):
        take_ledger_lock(_Cursor(refuse=True), exclusive=True, timeout_s=900)


def test_without_a_bound_the_wait_is_unchanged():
    cur = _Cursor()
    take_ledger_lock(cur, exclusive=False)
    assert [sql for sql, _ in cur.calls] == [_LEDGER_LOCK_SHARED_SQL]


def test_the_audit_reads_the_bound_from_apr_with_the_migration_default():
    key = "infra.bar_integrity.coverage_cache_lock_timeout_s"
    assert _IntegrityParams.from_apr({key: 60}).coverage_cache_lock_timeout_s == 60
    assert _IntegrityParams.from_apr({}).coverage_cache_lock_timeout_s == 900
