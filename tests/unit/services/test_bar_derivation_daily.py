"""Tests for services/bar_derivation.py --stage daily on d2-v2 (phase 185 plans 17, 27 and 36).

Fakes only, no DB (todo 494): a fake pool answering the daily stage's reads (APR rows,
1d-eligible instruments, bar_source_policy, D1 ALPACA/SMART/LEGACY_IMPORT TRADES
observations, splits with their evidence, stored 1d rows of every canonical source, the
revision waiver, bar_content_digest_current, flag rules) and a fake
connection that applies bar writes to an in-memory store. The contract under test: every name
runs d2-v2 (no name is skipped); stored rows are classified by the write
contract with removal inside the name's derived span; a dry run writes nothing and reports per
name; the apply path writes one ohlcv_load row, old values to ohlcv_revision before any bar
change, new rows by insert and changed rows by the upsert, never canonical_bar_lineage; the
revision-ratio refusal and its waiver.
"""

from __future__ import annotations

import asyncio
import contextlib
import csv
import json
import re
from datetime import UTC, date, datetime

import numpy as np
import pytest

import services.bar_derivation as bar_derivation_module
from services.bar_derivation import BarDerivation
from services.capture_universe import CAPTURE_UNIVERSE_SQL
from src.intelligence.bars.daily_rule import RULE_VERSION
from src.intelligence.bars.digest import DIGEST_ALGORITHM, bar_content_digest
from tests.unit._apr_rows import apr_records

_BATCH_ID = "22222222-2222-2222-2222-222222222222"
_FETCHED = datetime(2026, 10, 3, tzinfo=UTC)
_D1 = date(2024, 5, 1)  # stored alpaca, equal
_D2 = date(2024, 5, 2)  # stored alpaca, close differs
_D3 = date(2024, 6, 3)  # not stored: new
_D4 = date(2024, 6, 4)  # stored massive/sip_flat_adj with equal values: changes source only
_D5 = date(2024, 6, 5)  # stored, inside the span, no observation: removed
_D6 = date(2024, 6, 6)  # Alpaca observation (span end)
_D0 = date(2024, 4, 1)  # stored before the span: untouched

_DEFAULT_POLICY = {
    "timeframe": "1d",
    "symbol": None,
    "valid_from": date(1990, 1, 1),
    "valid_to": None,
    "ingress_mode": "observed",
    "primary_source": "alpaca",
    "fallback_source": "ibkr",
}


@pytest.fixture(autouse=True)
def _no_stage_lock(monkeypatch):
    """Writing runs take a stage-wide advisory lock on a real connection; these fake-pool tests
    stub it (the lock itself is tested in test_bar_derivation_stage_lock.py)."""

    class _Released:
        async def close(self) -> None:
            return None

    async def _lock(dsn, stage):
        return _Released()

    monkeypatch.setattr("services.bar_derivation.acquire_stage_lock", _lock)


@pytest.fixture(autouse=True)
def split_doubts(monkeypatch):
    """No splits capture or database behind these fake pools; a test fills the two maps."""
    doubts = bar_derivation_module.SplitDoubts({}, {})
    monkeypatch.setattr(bar_derivation_module, "read_split_doubts", lambda *_: doubts)
    return doubts


def _ts(day: date) -> datetime:
    return datetime(day.year, day.month, day.day, tzinfo=UTC)


_ROUTE_SERIES = {
    "TRADIER": ("tradier", "consolidated"),  # daily_rule still decodes it; no fixture feeds it
    "SMART": ("ibkr", "smart_trades"),
    "LEGACY_IMPORT": ("ibkr", "smart_trades"),
    "ARCA": ("ibkr", "venue_arca"),
    "ALPACA": ("alpaca", "sip_rth"),
    "IEX": ("alpaca", "iex_rth"),
    "MASSIVE": ("massive", "sip_flat"),
}


def _obs(day: date, close: float, *, route: str = "ALPACA", volume: int | None = 100) -> dict:
    """A current ohlcv_raw 1d row as the daily read returns it (phase 191 plan 08)."""
    vendor, kind = _ROUTE_SERIES[route]
    return {
        "request_id": f"{route}-{day.isoformat()}",
        "vendor": vendor,
        "kind": kind,
        "bar_date": day,
        "open": close,
        "high": close,
        "low": close,
        "close": close,
        "volume": volume,
        "served_at": _FETCHED,
        "legacy": route == "LEGACY_IMPORT",
    }


# sources.CANONICAL_1D_SOURCES' arrays: Alpaca SIP and Massive's canonical (massive, sip_flat_adj).
_1D_VENDORS = ("alpaca", "massive")
_1D_KINDS = ("sip_adj", "sip_flat_adj", "sip_rth")


def _row(
    close: float, vendor: str = "alpaca", kind: str = "sip_rth", volume: int | None = 100
) -> dict:
    return {
        "open": close,
        "high": close,
        "low": close,
        "close": close,
        "volume": volume,
        "base": "USD",
        "vendor": vendor,
        "kind": kind,
    }


def _fixture() -> tuple[dict[str, list[dict]], dict[str, dict[date, dict]]]:
    observations = {
        "TEST": [
            _obs(_D1, 10.0),
            _obs(_D2, 11.0),
            _obs(_D3, 12.0),
            _obs(_D4, 13.0),
            _obs(_D6, 14.0),
        ]
    }
    stored = {
        "TEST": {
            _D0: _row(9.0),
            _D1: _row(10.0),
            _D2: _row(11.5),
            _D4: _row(13.0, vendor="massive", kind="sip_flat_adj"),
            _D5: _row(13.5),
            _D6: _row(14.0),
        }
    }
    return observations, stored


class FakeConn:
    """asyncpg.Connection-shaped fake with an in-memory canonical 1d store."""

    def __init__(
        self,
        *,
        observations: dict[str, list[dict]],
        stored: dict[str, dict[date, dict]] | None = None,
        splits: dict[str, list[dict]] | None = None,
        policy: list[dict] | None = None,
        current_digests: dict[str, list[tuple[datetime, str]]] | None = None,
        flag_rules: dict[str, list[tuple[datetime, str, bool]]] | None = None,
        changed_since: dict[str, bool] | None = None,
        waived: bool = False,
        apr: dict[str, str] | None = None,
        held: dict[str, list[dict]] | None = None,
        loads: list[dict] | None = None,
    ) -> None:
        self.loads = loads  # None: migration 702 not applied
        self.held = held or {}
        self.observations = observations
        self.stored = stored or {}
        self.splits = splits or {}
        self.policy = [dict(_DEFAULT_POLICY)] if policy is None else policy
        self.current_digests = current_digests or {}
        self.flag_rules = flag_rules or {}
        self.changed_since = changed_since
        self.waived = waived
        self.apr = {
            "infra.bar_derivation.daily_symbol_batch": "25",
            "infra.bar_derivation.daily_write_method": "upsert",
            "threshold.bar_integrity.fallback_basis_window_sessions": "20",
            "threshold.bar_integrity.fallback_basis_tolerance_bp": "10",
            "threshold.bar_integrity.max_revision_ratio": "0.02",
            "threshold.bar_integrity.revision_ratio_min_stored": "500",
            "threshold.bar_scrub.quarantine_rules": json.dumps(
                ["ohlc_invariant", "price_sanity", "pre_split_unrefetched"]
            ),
            **(apr or {}),
        }
        self.calls: list[tuple[str, str]] = []
        self.statements: list[tuple[str, tuple]] = []
        self.executemany_calls: list[tuple[str, list[tuple]]] = []
        self.digest_rows: list[tuple] = []
        self.flag_inserts: list[tuple] = []
        self.digest_read_sources: list[tuple] = []
        self.stored_read_sources: list[tuple] = []

    class _Txn:
        def __init__(self, outer: FakeConn) -> None:
            self.outer = outer

        async def __aenter__(self) -> None:
            self.outer.calls.append(("<begin>", ""))

        async def __aexit__(self, *exc: object) -> bool:
            self.outer.calls.append(("<commit>" if not exc[0] else "<rollback>", ""))
            return False

    def transaction(self) -> FakeConn._Txn:
        return self._Txn(self)

    def _stored_rows(self, symbol: str, vendors: tuple, kinds: tuple) -> list[dict]:
        return [
            {**row, "timestamp": _ts(day)}
            for day, row in sorted(self.stored.get(symbol, {}).items())
            if row["vendor"] in vendors and row["kind"] in kinds
        ]

    async def fetch(self, sql: str, *args: object) -> list[object]:
        self.calls.append(("fetch", sql))
        if "ohlcv_feed_load_current" in sql:
            return self.loads or []
        if "SELECT factor FROM bar_hold_current" in sql:
            return []  # record_hold's "already held" probe
        if "bar_hold_current" in sql:
            assert args == ("1d",)
            return [row for rows in self.held.values() for row in rows]
        if "config_state" in sql:
            return apr_records(self.apr)
        if sql == bar_derivation_module.DERIVED_1D_SYMBOLS_SQL or "FROM instruments" in sql:
            return [(symbol,) for symbol in sorted(self.observations)]
        if "FROM bar_source_policy" in sql:
            return self.policy
        if "FROM ohlcv_raw" in sql:
            series = set(zip(args[1], args[2], strict=True))  # type: ignore[arg-type]
            return [
                o
                for o in self.observations.get(str(args[0]), [])
                if (o["vendor"], o["kind"]) in series
            ]
        if "corporate_action_current" in sql:
            return self.splits.get(str(args[0]), [])
        if "/* stray_1d */" in sql:
            vendors, kinds = tuple(args[1]), tuple(args[2])  # type: ignore[arg-type]
            return [
                {"timestamp": _ts(t), "vendor": r["vendor"], "kind": r["kind"]}
                for t, r in sorted(self.stored.get(str(args[0]), {}).items())
                if not (r["vendor"] in vendors and r["kind"] in kinds)
            ][:1]
        if "/* stored_1d */" in sql:
            vendors, kinds = tuple(args[1]), tuple(args[2])  # type: ignore[arg-type]
            self.stored_read_sources.append((vendors, kinds))
            return self._stored_rows(str(args[0]), vendors, kinds)
        if "vendor = ANY($2" in sql:
            vendors, kinds = tuple(args[1]), tuple(args[2])  # type: ignore[arg-type]
            self.digest_read_sources.append((vendors, kinds))
            return self._stored_rows(str(args[0]), vendors, kinds)
        if "bar_content_digest_current" in sql:
            return [
                {
                    "range_start": entry[0],
                    "digest": entry[1],
                    "rule_version": entry[2] if len(entry) > 2 else RULE_VERSION,
                }
                for entry in self.current_digests.get(str(args[0]), [])
            ]
        if "bar_quality_flag" in sql:
            return [
                {"timestamp": t, "rule": rule, "quarantine": q}
                for t, rule, q in self.flag_rules.get(str(args[0]), [])
            ]
        raise AssertionError(f"unexpected fetch: {sql}")

    async def fetchrow(self, sql: str, *args: object) -> object:
        self.calls.append(("fetchrow", sql))
        if "changed_since" in sql:
            since = (self.changed_since or {}).get(str(args[0]), True)
            return {
                "has_obs": bool(self.observations.get(str(args[0]))),
                "obs_since": since,
                "action_since": False,
                "policy_since": False,
            }
        if "bar_hold_current" in sql:  # release_hold
            return next(r for rows in self.held.values() for r in rows if r["hold_id"] == args[0])
        raise AssertionError(f"unexpected fetchrow: {sql}")

    async def fetchval(self, sql: str, *args: object) -> object:
        self.calls.append(("fetchval", sql))
        if "/* revision_waiver */" in sql:
            return self.waived
        if "bar_kind_cutover" in sql:
            return False  # migration 687 not reached: no cutover, the pre-gate behaviour
        if "to_regclass('ohlcv_feed_load')" in sql:
            return self.loads is not None
        assert "bar_derivation_batch" in sql, f"unexpected fetchval: {sql}"
        return _BATCH_ID

    async def execute(self, sql: str, *args: object) -> str:
        self.calls.append(("execute", sql))
        self.statements.append((sql, tuple(args)))
        if "DELETE FROM market_data_ohlcv" in sql:
            symbol, keys = str(args[0]), list(args[1])  # type: ignore[arg-type]
            for ts in keys:
                del self.stored[symbol][ts.date()]
            return f"DELETE {len(keys)}"
        if "INSERT INTO ohlcv_load" in sql:
            return "INSERT 0 1"
        return "UPDATE 1"

    async def executemany(self, sql: str, args_seq: object) -> str:
        args = [tuple(a) for a in args_seq]
        self.calls.append(("executemany", sql))
        self.executemany_calls.append((sql, args))
        if "INSERT INTO market_data_ohlcv" in sql:
            for row in args:
                self.stored.setdefault(row[1], {})[row[0].date()] = {
                    "open": row[3],
                    "high": row[4],
                    "low": row[5],
                    "close": row[6],
                    "volume": row[7],
                    "vendor": row[8],
                    "kind": row[9],
                    "base": row[10],
                }
        elif "INSERT INTO bar_content_digest" in sql:
            self.digest_rows.extend(args)
        elif "INSERT INTO bar_quality_flag" in sql:
            self.flag_inserts.extend(args)
        return f"INSERT {len(args)}"

    # -- views over what was written --------------------------------------------------------

    def executed(self, fragment: str) -> list[tuple]:
        return [args for sql, args in self.statements if fragment in sql]

    def many(self, fragment: str) -> list[tuple]:
        return [row for sql, rows in self.executemany_calls if fragment in sql for row in rows]

    def order(self, *fragments: str) -> list[int]:
        flat = [sql for _kind, sql in self.calls]
        return [next(i for i, sql in enumerate(flat) if f in sql) for f in fragments]


class FakePool:
    def __init__(self, conn: FakeConn) -> None:
        self.conn = conn

    class _Acquire:
        def __init__(self, conn: FakeConn) -> None:
            self.conn = conn

        async def __aenter__(self) -> FakeConn:
            return self.conn

        async def __aexit__(self, *exc: object) -> bool:
            return False

    def acquire(self) -> FakePool._Acquire:
        return self._Acquire(self.conn)


def _run(conn: FakeConn, **overrides: object):
    scrub_calls: list[dict] = []
    scrub_effect = overrides.pop("scrub_effect", None)

    async def fake_scrub(pool, **kwargs):
        scrub_calls.append(kwargs)
        pool.conn.calls.append(("scrub", ""))
        if scrub_effect is not None:
            scrub_effect(pool.conn)  # type: ignore[operator]
        return {}

    writer = BarDerivation(
        "postgresql://unused",
        stage="daily",
        symbols=overrides.pop("symbols", None),
        changed_only=overrides.pop("changed_only", False),
        apply=overrides.pop("apply", True),
        report_path=overrides.pop("report_path", None),
        rewrite_digests=overrides.pop("rewrite_digests", False),
    )
    original = bar_derivation_module.scrub_symbols
    bar_derivation_module.scrub_symbols = fake_scrub
    try:
        result = asyncio.run(writer.execute(FakePool(conn)))
    finally:
        bar_derivation_module.scrub_symbols = original
    return result, scrub_calls


def _digest(days: list[date], closes: list[float]) -> str:
    ts = np.array([int(_ts(d).timestamp()) for d in days], dtype=np.int64)
    arr = np.array(closes, dtype=np.float64)
    vol = np.array([100.0] * len(days), dtype=np.float64)
    return bar_content_digest(ts, arr, arr, arr, arr, vol, [()] * len(days))


# --- dry run -----------------------------------------------------------------------------------


def test_dry_run_classifies_every_canonical_source_and_writes_nothing(tmp_path):
    observations, stored = _fixture()
    conn = FakeConn(observations=observations, stored=stored)
    report = tmp_path / "dryrun.tsv"
    result, scrub_calls = _run(conn, apply=False, report_path=str(report))
    assert result["rows"] == {
        "new": 1,  # _D3
        "changed": 2,  # _D2 value, _D4 source only
        "unchanged": 2,  # _D1, _D6
        "removed": 1,  # _D5; _D0 sits before the span and stays
    }
    assert result["totals"]["derived"] == 1
    assert conn.stored_read_sources == [(_1D_VENDORS, _1D_KINDS)]
    # Nothing written: no statement, no batch, no scrub.
    assert conn.statements == [] and conn.executemany_calls == [] and scrub_calls == []
    assert not any("pg_class" in sql for _kind, sql in conn.calls)
    rows = list(csv.DictReader(report.open(), delimiter="\t"))
    assert [r["symbol"] for r in rows] == ["TEST"]
    (row,) = rows
    assert row["group"] == "mixed"
    assert (row["new"], row["changed"], row["unchanged"], row["removed"]) == ("1", "2", "2", "1")
    assert row["changed_source_only"] == "1" and row["outside_span"] == "1"
    assert row["refused_interior"] == "0" and row["would_refuse"] == "false"


def test_dry_run_reports_refused_interior_dates_and_groups(tmp_path):
    days = [date(2024, 1, d) for d in (2, 3, 4, 5, 8, 9, 10)]
    hole = days[3]
    obs = [_obs(d, 100.0) for d in days if d != hole]
    obs += [_obs(d, 101.0, route="SMART") for d in days]  # 100 bp away: refused
    conn = FakeConn(
        observations={"TEST": obs, "ONLY": [_obs(d, 5.0, route="SMART") for d in days]},
        stored={"TEST": {d: _row(100.0) for d in days if d != hole}},
    )
    report = tmp_path / "dryrun.tsv"
    result, _ = _run(conn, apply=False, report_path=str(report))
    rows = {r["symbol"]: r for r in csv.DictReader(report.open(), delimiter="\t")}
    assert rows["TEST"]["refused_interior"] == "1"
    assert rows["TEST"]["refused_dates"] == hole.isoformat()
    assert rows["TEST"]["group"] == "alpaca_only"
    # No stored rows and no Alpaca answer: every IBKR bar is a head.
    assert rows["ONLY"]["group"] == "none" and rows["ONLY"]["head"] == str(len(days))
    assert result["refused_interior"] == 1


def test_dry_run_reports_refused_heads(tmp_path):
    # 2:1 basis between the vendors over the overlap (XLY-like): the IBKR head is refused.
    days = [date(2024, 1, d) for d in (2, 3, 4, 5, 8, 9, 10)]
    obs = [_obs(d, 100.0) for d in days[2:]]
    obs += [_obs(d, 200.0, route="SMART") for d in days]
    conn = FakeConn(
        observations={"TEST": obs},
        stored={"TEST": {d: _row(200.0, vendor="massive", kind="sip_flat_adj") for d in days}},
    )
    report = tmp_path / "dryrun.tsv"
    result, _ = _run(conn, apply=False, report_path=str(report))
    (row,) = csv.DictReader(report.open(), delimiter="\t")
    assert row["head"] == "0" and row["refused_head"] == "2"
    assert row["removed"] == "2"
    assert result["refused_head"] == 2


def _restated_fixture() -> FakeConn:
    """Alpaca old scale fetched before a recorded 2:1 split, IBKR re-fetched on the new scale."""
    days = [date(2024, 1, d) for d in (2, 3, 4, 5, 8, 9, 10)]
    refetch = datetime(2026, 10, 9, tzinfo=UTC)
    obs = [_obs(d, 20.0) for d in days]
    obs += [{**_obs(d, 10.0, route="SMART"), "served_at": refetch} for d in days]
    split = {
        "effective_date": date(2026, 10, 15),
        "recorded_at": datetime(2026, 10, 8, tzinfo=UTC),
        "factor": 2.0,
        "evidence_request_ids": [],
        # _SELECT_DAILY_SPLITS_SQL's row: a split the nightly overlap detected (the stale class).
        "inferred_by": "nightly_overlap",
        "operator_rows_file": False,
    }
    return FakeConn(
        observations={"TEST": obs},
        stored={"TEST": {d: _row(20.0) for d in days}},
        splits={"TEST": [split]},
    )


def test_dry_run_reports_restated_dates(tmp_path):
    # d2-v3 (plan 185-52): the stale-only Alpaca dates take the restated IBKR answer.
    conn = _restated_fixture()
    report = tmp_path / "dryrun.tsv"
    result, _ = _run(conn, apply=False, report_path=str(report))
    (row,) = csv.DictReader(report.open(), delimiter="\t")
    assert row["restated"] == "7" and row["changed"] == "7" and row["removed"] == "0"
    assert result["restated"] == 7


def test_apply_records_restated_dates_in_the_load_detail():
    conn = _restated_fixture()
    _run(conn)
    ((load_args),) = conn.executed("INSERT INTO ohlcv_load")
    detail = json.loads(load_args[14])
    assert detail["rule_version"] == "d2-v6" and len(detail["restated"]) == 7
    assert {(r["vendor"], r["kind"]) for r in conn.stored["TEST"].values()} == {
        ("ibkr", "fallback")
    }


def _unserved_fixture():
    # todo 566 class B: an IBKR symbol row names no fallback; the session Alpaca answered and
    # IBKR did not is unserved_primary in the load detail.
    days = [_D1, _D2, _D3, _D4, _D5, _D6]
    policy = [{**_DEFAULT_POLICY, "primary_source": "ibkr", "fallback_source": None}]
    observations = {
        "TEST": [_obs(d, 10.0, route="SMART") for d in days if d != _D5]
        + [_obs(d, 10.0) for d in days]
    }
    stored = {"TEST": {d: _row(10.0, vendor="massive", kind="sip_flat_adj") for d in days}}
    return observations, stored, policy


def test_apply_records_unserved_primary_dates_in_the_load_detail():
    observations, stored, policy = _unserved_fixture()
    conn = FakeConn(observations=observations, stored=stored, policy=policy)
    _run(conn)
    ((load_args),) = conn.executed("INSERT INTO ohlcv_load")
    detail = json.loads(load_args[14])
    assert detail["unserved_primary"] == [_D5.isoformat()]


def test_splits_are_read_from_the_current_view_so_void_rows_never_reach_the_rule():
    sql = " ".join(bar_derivation_module._SELECT_DAILY_SPLITS_SQL.split())
    assert "FROM corporate_action_current" in sql
    assert "FROM corporate_action " not in sql + " "


def test_a_missing_policy_row_fails_the_symbol_loud():
    observations, stored = _fixture()
    conn = FakeConn(observations=observations, stored=stored, policy=[])
    with pytest.raises(RuntimeError, match="no bar_source_policy row"):
        _run(conn, apply=False)


def test_a_stray_ibkr_1d_row_fails_the_symbol_naming_the_row_not_a_key_collision():
    observations, stored = _fixture()
    stored["TEST"][_D3] = _row(12.0, vendor="ibkr", kind="named")  # outside the canonical pairs
    conn = FakeConn(observations=observations, stored=stored)
    with pytest.raises((ValueError, RuntimeError), match=r"TEST.*2024-06-03 ibkr/named"):
        _run(conn, apply=True)
    assert not any("INSERT INTO market_data_ohlcv" in sql for sql, _args in conn.statements)
    assert conn.executemany_calls == []


# --- apply -----------------------------------------------------------------------------------


def test_apply_writes_the_contract_and_no_lineage():
    observations, stored = _fixture()
    conn = FakeConn(observations=observations, stored=stored)
    result, scrub_calls = _run(conn)
    # One ohlcv_load row: derived 1d into market_data_ohlcv, the four counts, the batch.
    ((load_args),) = conn.executed("INSERT INTO ohlcv_load")
    load = dict(
        zip(
            (
                "load_id symbol timeframe source requested_start requested_end outcome n_bars "
                "n_new n_changed n_unchanged n_removed first_bar last_bar detail caller batch_id "
                "destination"
            ).split(),
            load_args,
        )
    )
    assert (load["symbol"], load["timeframe"], load["source"]) == ("TEST", "1d", "derived")
    assert (load["outcome"], load["destination"], load["batch_id"]) == (
        "applied",
        "market_data_ohlcv",
        _BATCH_ID,
    )
    assert (load["n_new"], load["n_changed"], load["n_unchanged"], load["n_removed"]) == (
        1,
        2,
        2,
        1,
    )
    assert json.loads(load["detail"])["rule_version"] == RULE_VERSION
    # Old values of changed and removed rows, origin load, under the load row. New revision
    # rows carry the composite "vendor/kind" token in old_source (the grid and raw-writer
    # convention); historical rows keep their labels.
    revisions = conn.many("INSERT INTO ohlcv_revision")
    assert {(r[3].date(), r[7], r[9], r[10], r[11], r[12]) for r in revisions} == {
        (_D2, 11.5, "alpaca/sip_rth", "load", "alpaca", "sip_rth"),
        (_D4, 13.0, "massive/sip_flat_adj", "load", "massive", "sip_flat_adj"),
        (_D5, 13.5, "alpaca/sip_rth", "load", "alpaca", "sip_rth"),
    }
    assert {r[0] for r in revisions} == {load["load_id"]}
    # Removed by key, new by insert, changed by the upsert on the changed set only.
    ((delete_args),) = conn.executed("DELETE FROM market_data_ohlcv")
    assert [ts.date() for ts in delete_args[1]] == [_D5]
    inserts = [
        row
        for sql, rows in conn.executemany_calls
        if "INSERT INTO market_data_ohlcv" in sql and "ON CONFLICT" not in sql
        for row in rows
    ]
    assert [r[0].date() for r in inserts] == [_D3]
    upserts = conn.many("ON CONFLICT")
    assert sorted(r[0].date() for r in upserts) == [_D2, _D4]
    assert {r[0].date(): r[8] for r in upserts}[_D4] == "alpaca"
    # Revisions land before any bar change, all inside the role switch.
    role, load_i, revision, delete, upsert = conn.order(
        "SET LOCAL ROLE bar_derivation_writer",
        "INSERT INTO ohlcv_load",
        "INSERT INTO ohlcv_revision",
        "DELETE FROM market_data_ohlcv",
        "ON CONFLICT",
    )
    assert role < load_i < revision < delete < upsert
    assert not any("INTO canonical_bar_lineage" in sql for _kind, sql in conn.calls)
    assert conn.stored["TEST"][_D2]["close"] == 11.0 and _D5 not in conn.stored["TEST"]
    assert scrub_calls and scrub_calls[0]["symbols"] == ["TEST"]
    assert result["totals"]["derived"] == 1


def test_a_second_apply_over_the_same_answers_writes_no_bar():
    observations, stored = _fixture()
    conn = FakeConn(observations=observations, stored=stored)
    _run(conn)
    conn.statements.clear()
    conn.executemany_calls.clear()
    _run(conn)
    ((load_args),) = conn.executed("INSERT INTO ohlcv_load")
    assert load_args[8:12] == (0, 0, 5, 0)
    assert not conn.executed("DELETE FROM market_data_ohlcv")
    assert not conn.many("INSERT INTO market_data_ohlcv")
    assert not conn.many("INSERT INTO ohlcv_revision")


def test_open_batch_gets_rule_d2v4_and_the_integrity_and_scrub_keys(monkeypatch):
    observations, stored = _fixture()
    conn = FakeConn(observations=observations, stored=stored)
    seen: dict = {}

    async def fake_open(conn, **kwargs):
        seen.update(kwargs)
        return _BATCH_ID

    monkeypatch.setattr(bar_derivation_module, "open_batch", fake_open)
    _run(conn)
    assert seen["stage"] == "daily" and seen["rule_version"] == "d2-v6"
    keys = set(seen["apr_snapshot"])
    assert "threshold.bar_integrity.fallback_basis_tolerance_bp" in keys
    assert "threshold.bar_integrity.max_revision_ratio" in keys
    assert "threshold.bar_scrub.quarantine_rules" in keys
    assert "infra.bar_derivation.daily_symbol_batch" in keys


def _ratio_fixture(**conn_kwargs) -> FakeConn:
    observations, stored = _fixture()
    return FakeConn(
        observations=observations,
        stored=stored,
        apr={"threshold.bar_integrity.revision_ratio_min_stored": "5"},
        **conn_kwargs,
    )


def test_a_vendor_restatement_above_the_ratio_is_applied_and_flagged():
    # Todo 535 item 40 (GYRE), D-191-O: changed values with no removal are a vendor restatement,
    # applied last-wins like raw; the ratio only flags the load.
    observations, stored = _fixture()
    del stored["TEST"][_D5]  # no removal: only the changed share remains
    conn = FakeConn(
        observations=observations,
        stored=stored,
        apr={"threshold.bar_integrity.revision_ratio_min_stored": "5"},
        waived=False,
    )
    result, _scrub = _run(conn)
    ((load_args),) = conn.executed("INSERT INTO ohlcv_load")
    assert load_args[6] == "applied"
    assert json.loads(load_args[14])["revision_flag"] is True
    assert conn.stored["TEST"][_D2]["close"] == 11.0
    assert conn.many("INSERT INTO ohlcv_revision")
    assert result["totals"]["derived"] == 1 and result["revision_flag"] == 1
    assert not any("/* revision_waiver */" in sql for _kind, sql in conn.calls)


def test_a_refused_name_never_discards_another_names_writes():
    # Per-name isolation (D-191-O): one refused name; the other name's rows land and the batch
    # closes partial, not failed.
    observations, stored = _fixture()
    observations["OK"] = [dict(o, symbol="OK") for o in observations["TEST"]]
    conn = FakeConn(
        observations=observations,
        stored=stored,
        apr={"threshold.bar_integrity.revision_ratio_min_stored": "5"},
        waived=False,
    )
    with pytest.raises(RuntimeError, match="1 symbol failure"):
        _run(conn, symbols=["TEST", "OK"])
    assert conn.stored["OK"][_D2]["close"] == 11.0
    assert conn.executed("UPDATE bar_derivation_batch")[-1][1] == "partial"


def test_a_removal_breach_writes_only_a_refused_load():
    conn = _ratio_fixture(waived=False)
    with pytest.raises(RuntimeError, match="refused"):
        _run(conn)
    ((load_args),) = conn.executed("INSERT INTO ohlcv_load")
    assert load_args[6] == "refused"
    assert not conn.many("INSERT INTO market_data_ohlcv")
    assert not conn.many("INSERT INTO ohlcv_revision")
    assert not conn.executed("DELETE FROM market_data_ohlcv")
    assert not conn.flag_inserts


def test_revision_ratio_is_waived_by_a_recorded_action_or_a_first_load():
    conn = _ratio_fixture(waived=True)
    _run(conn)
    ((load_args),) = conn.executed("INSERT INTO ohlcv_load")
    assert load_args[6] == "applied"
    assert conn.many("ON CONFLICT")


def test_revision_ratio_applies_only_at_or_above_min_stored():
    observations, stored = _fixture()
    conn = FakeConn(observations=observations, stored=stored, waived=False)  # min_stored 500
    _run(conn)
    assert conn.executed("INSERT INTO ohlcv_load")[0][6] == "applied"
    assert not any("/* revision_waiver */" in sql for _kind, sql in conn.calls)


def test_the_waiver_reads_corporate_actions_and_policy_after_the_last_applied_load():
    from services.bar_derivation import _SELECT_REVISION_WAIVER_SQL as sql

    assert "corporate_action" in sql and "bar_source_policy" in sql
    assert "outcome = 'applied'" in sql and "source = 'derived'" in sql


def test_a_restore_after_the_last_daily_load_waives_the_next_re_derivation():
    # Plan 185-38: a snapshot restore is a recorded operator rollback; re-deriving after it
    # re-applies the reviewed cutover, and the restore's own load is not the baseline.
    from services.bar_derivation import _SELECT_REVISION_WAIVER_SQL as sql

    flat = " ".join(sql.split())
    assert "caller = 'bar_derivation-daily'" in flat
    assert "caller = 'bar_derivation-restore'" in flat


def test_derivation_flags_go_through_write_flags_with_rule_d2v2():
    days = [date(2024, 1, d) for d in (2, 3, 4, 5, 8)]
    observations = {
        "TEST": [_obs(days[0], 10.0, route="SMART")]
        + [_obs(d, 10.0) for d in days[1:]]
        + [_obs(d, 10.0, route="SMART") for d in days[1:]]
    }
    conn = FakeConn(observations=observations, stored={})
    _run(conn)
    by_rule = {(r[3], r[2].date()): r for r in conn.flag_inserts}
    seam = by_rule[("fallback_seam", days[1])]
    assert seam[4] == RULE_VERSION and seam[6] is False
    detail = json.loads(seam[7])
    assert detail["n_head_bars"] == 1 and detail["median_ratio"] == 1.0
    head_bar = conn.stored["TEST"][days[0]]
    assert (head_bar["vendor"], head_bar["kind"]) == ("ibkr", "fallback")


def test_a_null_volume_ibkr_primary_bar_is_flagged_no_provider_volume():
    # Under an Alpaca primary a bar without volume is never served; an IBKR primary serves it
    # flagged (d2-v3).
    policy = [{**_DEFAULT_POLICY, "primary_source": "ibkr", "fallback_source": None}]
    day = date(2024, 1, 9)
    conn = FakeConn(
        observations={
            "TEST": [
                _obs(date(2024, 1, 8), 10.0, route="SMART"),
                _obs(day, 10.0, route="SMART", volume=None),
            ]
        },
        stored={},
        policy=policy,
    )
    _run(conn)
    by_rule = {(r[3], r[2].date()): r for r in conn.flag_inserts}
    assert by_rule[("no_provider_volume", day)][6] is False


def test_scrub_then_digests_at_d2v2_after_the_writes():
    observations, stored = _fixture()
    conn = FakeConn(observations=observations, stored=stored)

    def add_flag(c: FakeConn) -> None:
        c.flag_rules.setdefault("TEST", []).append((_ts(_D1), "volume_spike", False))

    _run(conn, scrub_effect=add_flag)
    kinds = [kind for kind, sql in conn.calls if kind == "scrub" or "bar_content_digest" in sql]
    assert kinds.index("scrub") < kinds.index("executemany")
    assert {r[6] for r in conn.digest_rows} == {RULE_VERSION}
    assert {r[5] for r in conn.digest_rows} == {DIGEST_ALGORITHM}
    may = [r for r in conn.digest_rows if r[2].month == 5]
    ts = np.array([int(_ts(d).timestamp()) for d in (_D1, _D2)], dtype=np.int64)
    arr = np.array([10.0, 11.0], dtype=np.float64)
    vol = np.array([100.0, 100.0], dtype=np.float64)
    assert may[0][4] == bar_content_digest(ts, arr, arr, arr, arr, vol, [("volume_spike",), ()])


def test_digest_failure_fails_the_run_after_the_scrub(monkeypatch):
    observations, stored = _fixture()
    conn = FakeConn(observations=observations, stored=stored)

    async def boom(conn, **kwargs):
        raise RuntimeError("digest write refused")

    monkeypatch.setattr(bar_derivation_module, "write_1d_digests", boom)
    with pytest.raises(RuntimeError, match="digest TEST"):
        _run(conn)


def test_a_failed_scrub_writes_no_digest_and_fails_the_run():
    observations, stored = _fixture()
    conn = FakeConn(observations=observations, stored=stored)

    def refuse(_conn: FakeConn) -> None:
        raise RuntimeError("scrub refused")

    with pytest.raises(RuntimeError, match="scrub: scrub refused"):
        _run(conn, scrub_effect=refuse)
    assert not conn.digest_rows
    assert conn.executed("UPDATE bar_derivation_batch")[-1][1] == "partial"


def test_changed_only_skips_symbol_without_new_answers():
    observations, stored = _fixture()
    conn = FakeConn(observations=observations, stored=stored, changed_since={"TEST": False})
    result, _ = _run(conn, changed_only=True)
    assert result["totals"]["unchanged"] == 1
    assert not any("FROM ohlcv_raw r" in sql for kind, sql in conn.calls if kind == "fetch")
    assert not conn.statements or all("ohlcv_load" not in sql for sql, _ in conn.statements)


def test_no_observations_counts_and_moves_on():
    conn = FakeConn(observations={"TEST": []}, stored={})
    result, _ = _run(conn)
    assert result["totals"]["no_observations"] == 1
    assert not conn.executed("INSERT INTO ohlcv_load")


# --- statements ------------------------------------------------------------------------------


def test_changed_since_probe_has_no_tradier_owned_column():
    # Plan 185-48: the Tradier loader is deleted and the fetcher stopped reading Tradier
    # ownership (189-10), so the probe carries only what the daily stage reads.
    import services.bar_derivation as derivation

    sql = derivation._SELECT_DAILY_CHANGED_SINCE_SQL
    assert "tradier_owned" not in sql
    assert not hasattr(derivation, "TRADIER_OWNED_SQL")
    assert "AS policy_since" in sql and "bar_source_policy" in sql


def test_waiver_and_probe_share_the_per_symbol_baseline_and_see_closes():
    # Plan 185-50: one baseline (the symbol's last applied daily load, at its batch start) and
    # a policy row counts as changed at GREATEST(recorded_at, closed_at).
    from services.bar_derivation import _SELECT_DAILY_CHANGED_SINCE_SQL as probe
    from services.bar_derivation import _SELECT_REVISION_WAIVER_SQL as waiver

    for sql in (probe, waiver):
        flat = " ".join(sql.split())
        assert "l.caller = 'bar_derivation-daily'" in flat
        assert "COALESCE(b.started_at, l.loaded_at)" in flat
        assert (
            "GREATEST(p.recorded_at, p.closed_at, p.retired_at)" in flat
        )  # retirement is a change (520)
    assert "max(finished_at)" not in probe


def test_daily_stage_calls_d2v2_and_writes_no_lineage():
    from tests.unit._source_grep_helpers import read_source

    source = read_source("services", "bar_derivation.py")
    assert "derive_daily" in source
    assert "_UPSERT_LINEAGE_SQL" not in source
    assert not re.search(r"(?:INSERT\s+INTO|UPDATE|COPY)\s+canonical_bar_lineage\b", source)


def test_daily_read_takes_the_raw_d2v4_series_and_excludes_test_callers():
    from services.bar_derivation import _SELECT_DAILY_RAW_SQL as sql
    from src.intelligence.bars.daily_rule import RAW_DAILY_SERIES

    assert set(RAW_DAILY_SERIES) == {
        ("tradier", "consolidated"),
        ("ibkr", "smart_trades"),
        ("alpaca", "sip_rth"),
        ("alpaca", "sip_raw"),  # todo 770: the as-traded day row
        ("massive", "sip_flat"),  # d2-v6: Massive's served day bar, unadjusted
    }
    flat = " ".join(sql.split())
    assert "FROM ohlcv_raw r" in flat and "ohlcv_observation" not in flat
    assert "LEFT JOIN ohlcv_request q ON q.request_id = r.request_id" in flat
    # A NULL request_id (legacy migrated row) is no test row; a test caller's value never is.
    assert "(q.caller IS NULL OR q.caller NOT LIKE 'test-%')" in flat
    assert "COALESCE(q.route = 'LEGACY_IMPORT', false) AS legacy" in flat


def test_changed_since_reads_raw_serves_not_observations():
    from services.bar_derivation import _SELECT_DAILY_CHANGED_SINCE_SQL as sql

    flat = " ".join(sql.split())
    assert "ohlcv_observation" not in flat
    assert "r.served_at > COALESCE((SELECT at FROM last_load)" in flat


def test_venue_rows_never_reach_the_rule():
    observations, stored = _fixture()
    observations["TEST"].append(_obs(_D5, 99.0, route="ARCA"))
    conn = FakeConn(observations=observations, stored=stored)
    result, _ = _run(conn)
    plain = FakeConn(observations=_fixture()[0], stored=_fixture()[1])
    expected, _ = _run(plain)
    assert result["rows"] == expected["rows"]


def test_legacy_import_value_ranks_below_smart_and_is_stale_across_a_split():
    from src.intelligence.bars.daily_rule import observation_from_raw

    common = dict(
        request_id="r1",
        vendor="ibkr",
        kind="smart_trades",
        bar_date=_D1,
        open=1.0,
        high=1.0,
        low=1.0,
        close=1.0,
        volume=1,
        served_at=_FETCHED,
    )
    assert observation_from_raw(**common, legacy=True).route == "LEGACY_IMPORT"
    assert observation_from_raw(**common, legacy=True).legacy
    assert observation_from_raw(**common, legacy=False).route == "SMART"
    tradier = observation_from_raw(
        **{**common, "vendor": "tradier", "kind": "consolidated"}, legacy=False
    )
    assert tradier.route == "TRADIER" and tradier.fetched_at == _FETCHED
    with pytest.raises(ValueError, match="not a d2-v4 input"):
        observation_from_raw(**{**common, "kind": "venue_arca"}, legacy=False)
    with pytest.raises(ValueError, match="no served_at"):
        observation_from_raw(**{**common, "served_at": None}, legacy=False)
    assert observation_from_raw(**{**common, "request_id": None}, legacy=False).request_id == ""


def test_write_1d_digests_reads_every_canonical_source():
    from services.bar_derivation import write_1d_digests

    stored = {_D1: _row(10.0), _D2: _row(11.0)}
    conn = FakeConn(observations={}, stored={"TEST": stored})
    n = asyncio.run(write_1d_digests(conn, symbol="TEST", batch_id=_BATCH_ID))
    assert n == 1
    assert conn.digest_read_sources == [(_1D_VENDORS, _1D_KINDS)]
    (row,) = conn.digest_rows
    assert row[4] == _digest([_D1, _D2], [10.0, 11.0])
    assert row[6] == RULE_VERSION and row[7] == 2 and row[8] == _BATCH_ID
    assert ("execute", "SET LOCAL ROLE bar_derivation_writer") in conn.calls
    conn.current_digests = {"TEST": [(row[2], row[4])]}
    assert asyncio.run(write_1d_digests(conn, symbol="TEST", batch_id=_BATCH_ID)) == 0


def test_write_1d_digests_relabels_an_unchanged_month_on_another_rule_version():
    # Todo 714: the d2-v6 bump wrote only changed months, so MSGS kept 20 unchanged months on
    # d2-v3 and digest_fresh failed them on every audit. The default path relabels them.
    from services.bar_derivation import write_1d_digests

    may = _digest([_D1, _D2], [10.0, 11.0])
    june = _digest([_D3], [12.0])
    conn = FakeConn(
        observations={},
        stored={"TEST": {_D1: _row(10.0), _D2: _row(11.0), _D3: _row(12.0)}},
        current_digests={
            "TEST": [(_ts(date(2024, 5, 1)), may, "d2-v3"), (_ts(date(2024, 6, 1)), june)]
        },
    )
    n = asyncio.run(write_1d_digests(conn, symbol="TEST", batch_id=_BATCH_ID))
    # May: equal content on the old label, relabelled. June: equal content on the current label.
    assert n == 1
    assert [(r[2].month, r[4], r[6]) for r in conn.digest_rows] == [(5, may, RULE_VERSION)]


# --- rewrite digests and restore (plan 185-38 Task 2) -----------------------------------------


def test_rewrite_digests_rewrites_every_month_at_d2v2_even_when_content_is_equal():
    stored = {_D1: _row(10.0), _D2: _row(11.0), _D3: _row(12.0)}
    may = _digest([_D1, _D2], [10.0, 11.0])
    june = _digest([_D3], [12.0])
    conn = FakeConn(
        observations={"TEST": [_obs(_D1, 10.0)]},
        stored={"TEST": stored},
        current_digests={
            "TEST": [(_ts(date(2024, 5, 1)), may, "alpaca-v1"), (_ts(date(2024, 6, 1)), june)]
        },
    )
    result, scrub_calls = _run(conn, rewrite_digests=True, symbols=["TEST"])
    # May's content is equal but its rule is alpaca-v1; June is already d2-v2 and equal.
    assert [(r[2].month, r[4], r[6]) for r in conn.digest_rows] == [(5, may, RULE_VERSION)]
    assert result["digests_written"] == 1
    assert not conn.many("INSERT INTO market_data_ohlcv") and scrub_calls == []
    assert not conn.executed("INSERT INTO ohlcv_load")


def test_rewrite_digests_dry_run_counts_without_writing():
    stored = {_D1: _row(10.0)}
    conn = FakeConn(
        observations={"TEST": [_obs(_D1, 10.0)]},
        stored={"TEST": stored},
        current_digests={"TEST": [(_ts(date(2024, 5, 1)), _digest([_D1], [10.0]), "d2-v1")]},
    )
    result, _ = _run(conn, rewrite_digests=True, symbols=["TEST"], apply=False)
    assert result["digests_written"] == 1 and conn.digest_rows == []


def test_the_snapshot_restore_arm_is_gone():
    # Plan 191-23: the only 1d snapshot is mostly the retired vendor's rows; a restore would
    # reinstate bars the rule can no longer produce. Re-derive instead.
    import inspect

    assert "restore_snapshot" not in inspect.signature(BarDerivation.__init__).parameters
    assert not hasattr(bar_derivation_module, "_read_1d_snapshot")
    assert not hasattr(BarDerivation, "_execute_restore")


# --- held names (plan 185-51, todo 515) ----------------------------------------------------


def _hold(symbol: str, **over: object) -> dict:
    return {
        "hold_id": "aaaaaaaa-0000-0000-0000-000000000001",
        "symbol": symbol,
        "timeframe": "1d",
        "reason": "unclassified_rescale",
        "factor": 39 / 7,
        "first_affected_date": date(2019, 5, 24),
        "last_affected_date": date(2026, 9, 30),
        "action_id": None,
        "detail": {},
        "recorded_by": "ops_split_detect",
        "recorded_at": datetime(2026, 10, 8, tzinfo=UTC),
    } | over


def _held_fixture() -> FakeConn:
    observations, stored = _fixture()
    observations["CTVA"] = [_obs(_D1, 13.94), _obs(_D2, 13.0)]
    stored["CTVA"] = {_D1: _row(77.65), _D2: _row(72.0)}
    return FakeConn(observations=observations, stored=stored, held={"CTVA": [_hold("CTVA")]})


@pytest.mark.parametrize("symbols", [None, ["CTVA", "TEST"]])
def test_a_held_name_is_skipped_scoped_or_not_and_its_bars_are_never_read(tmp_path, symbols):
    conn = _held_fixture()
    report = tmp_path / "dryrun.tsv"
    result, _ = _run(conn, apply=False, symbols=symbols, report_path=str(report))
    assert result["totals"]["held"] == 1 and result["totals"]["derived"] == 1
    rows = {r["symbol"]: r for r in csv.DictReader(report.open(), delimiter="\t")}
    held = rows["CTVA"]
    assert held["outcome"] == "held"
    assert (held["new"], held["changed"], held["removed"]) == ("0", "0", "0")
    assert held["error"] == "" and "unclassified_rescale" in held["held"]  # the cause
    read_for = [sql for kind, sql in conn.calls if kind == "fetch" and "FROM ohlcv_raw r" in sql]
    assert len(read_for) == 1  # TEST only


def test_an_identity_doubt_hold_stops_the_daily_derivation():
    # flagged names load raw (todo 857): this hold is what keeps their rows out of canonical 1d
    conn = _held_fixture()
    conn.held = {"CTVA": [_hold("CTVA", reason="identity_doubt", factor=None)]}
    result, _ = _run(conn, apply=True)
    assert result["totals"]["held"] == 1
    assert [args[1] for args in conn.executed("INSERT INTO ohlcv_load")] == ["TEST"]


def test_an_apply_writes_nothing_for_a_held_name_and_does_not_fail_the_run():
    conn = _held_fixture()
    result, scrub_calls = _run(conn, apply=True)
    assert result["totals"]["held"] == 1
    loads = conn.executed("INSERT INTO ohlcv_load")
    assert [args[1] for args in loads] == ["TEST"]
    assert conn.stored["CTVA"][_D1]["close"] == 77.65  # frozen at the raw bar
    assert scrub_calls[0]["symbols"] == ["TEST"]


# --- d2-v4 (D-191-Q, todo 545 step 3) --------------------------------------------------------


def test_daily_read_dates_each_series_by_its_session_zone():
    """Alpaca stamps 1d at midnight New York, IBKR and Tradier at 00:00 UTC: the read takes the
    session date in each series' own zone, so the rule compares sessions, never stamps."""
    from services.bar_derivation import (
        _RAW_DAILY_KINDS,
        _RAW_DAILY_VENDORS,
        _RAW_DAILY_ZONES,
        _SELECT_DAILY_RAW_SQL,
    )
    from src.intelligence.bars.daily_rule import RAW_DAILY_SESSION_ZONE

    flat = " ".join(_SELECT_DAILY_RAW_SQL.split())
    assert "unnest($2::text[], $3::text[], $4::text[]) AS s(vendor, kind, zone)" in flat
    assert '(r."timestamp" AT TIME ZONE s.zone)::date AS bar_date' in flat
    zones = dict(zip(zip(_RAW_DAILY_VENDORS, _RAW_DAILY_KINDS, strict=True), _RAW_DAILY_ZONES))
    assert zones == RAW_DAILY_SESSION_ZONE
    assert zones[("alpaca", "sip_rth")] == "America/New_York"
    assert zones[("ibkr", "smart_trades")] == "UTC"


def test_alpaca_primary_writes_one_utc_midnight_row_per_session():
    alpaca_policy = {**_DEFAULT_POLICY, "primary_source": "alpaca", "fallback_source": "ibkr"}
    days = [_D1, _D2, _D3, _D4, _D6]
    observations = {
        "TEST": [_obs(d, 10.0 + i, route="SMART") for i, d in enumerate(days)]
        + [_obs(d, 10.0 + i, route="ALPACA", volume=500) for i, d in enumerate(days)]
        + [_obs(_D4, 99.0, route="IEX")]
    }
    conn = FakeConn(observations=observations, stored={}, policy=[alpaca_policy])
    _run(conn)
    stored = conn.stored["TEST"]
    assert sorted(stored) == days
    assert {(r["vendor"], r["kind"]) for r in stored.values()} == {("alpaca", "sip_rth")}
    assert {r["volume"] for r in stored.values()} == {500}
    written = conn.many("INSERT INTO market_data_ohlcv")
    assert {row[0].time() for row in written} == {datetime.min.time()}
    assert {row[0].tzinfo for row in written} == {UTC}


def test_a_zero_volume_alpaca_bar_never_reaches_canonical():
    alpaca_policy = {**_DEFAULT_POLICY, "primary_source": "alpaca", "fallback_source": "ibkr"}
    days = [_D1, _D2, _D3, _D4, _D6]
    observations = {
        "TEST": [_obs(d, 10.0, route="SMART") for d in days if d != _D3]
        + [_obs(d, 10.0, route="ALPACA", volume=0 if d == _D3 else 500) for d in days]
    }
    conn = FakeConn(observations=observations, stored={}, policy=[alpaca_policy])
    result, _ = _run(conn)
    assert _D3 not in conn.stored["TEST"]
    assert result["zero_volume"] == 1
    ((load_args),) = conn.executed("INSERT INTO ohlcv_load")
    detail = json.loads(load_args[14])
    assert detail["rule_version"] == "d2-v6"
    assert detail["zero_volume"] == [_D3.isoformat()]


def test_the_daily_stage_derives_every_name_d7_judges():
    """2026-11-05: the daily stage derived one set while D7 judged another (todo 502), so 27
    judged names kept stale digests. One query serves both: the 1d capture set (todo 650), which
    holds every active name and every closed-list candidate with a live span."""
    from services import bar_reconciliation_audit as audit
    from services.bar_derivation import CANONICAL_1D_SYMBOLS_SQL
    from services.capture_universe import CAPTURE_UNIVERSE_SQL

    assert CAPTURE_UNIVERSE_SQL["1d"] in CANONICAL_1D_SYMBOLS_SQL
    assert CANONICAL_1D_SYMBOLS_SQL.startswith("SELECT DISTINCT symbol")
    assert "compute_eligible_1d" not in CANONICAL_1D_SYMBOLS_SQL
    assert audit.CANONICAL_1D_SYMBOLS_SQL is CANONICAL_1D_SYMBOLS_SQL


def test_stored_group_names_the_canonical_vendors_only():
    from services.bar_derivation import _stored_group

    assert _stored_group(set()) == "none"
    assert _stored_group({"massive"}) == "massive_only"
    assert _stored_group({"alpaca"}) == "alpaca_only"
    assert _stored_group({"alpaca", "massive"}) == "mixed"


# -- R1 (todo 650): Massive after the archive end needs a recorded, identity-checked load -------

_NEW = [date(2026, 11, 17), date(2026, 11, 18)]  # after the archive end pin
_SWITCHED = [
    {**_DEFAULT_POLICY, "primary_source": "massive", "fallback_source": None},
]


def _switched(loads: list[dict] | None, policy: list[dict] | None = None) -> FakeConn:
    return FakeConn(
        observations={"TEST": [_obs(d, 10.0, route="MASSIVE") for d in _NEW]},
        policy=_SWITCHED if policy is None else policy,
        loads=loads,
    )


def _load(file_days: list[date], unresolved: dict[str, str] | None = None) -> dict:
    return {"month": date(2026, 11, 1), "file_days": file_days, "unresolved": unresolved or {}}


@pytest.mark.parametrize(
    "loads",
    [
        None,  # migration 702 not applied
        [],  # the month was never recorded: a flagged name's raw rows, no load
        [_load(_NEW, {"TEST": "identity doubt"})],
        [_load(_NEW[:1])],  # the second session is in no recorded load
    ],
    ids=["no_table", "no_record", "unresolved", "day_not_loaded"],
)
def test_raw_rows_for_a_flagged_name_with_no_recorded_load_are_not_derived(loads):
    conn = _switched(loads)
    result, _ = _run(conn)
    assert result["totals"]["held"] == 1 and result["totals"]["derived"] == 0
    assert not conn.executemany_calls


def test_a_stored_bar_with_no_massive_row_is_not_removed_without_a_recorded_load():
    conn = FakeConn(
        observations={"TEST": [_obs(_NEW[0], 10.0)]},  # Alpaca answered; no Massive row at all
        stored={"TEST": {_NEW[0]: _row(10.0)}},
        policy=_SWITCHED,
        loads=[],
    )
    result, _ = _run(conn)
    assert result["totals"]["held"] == 1
    assert not conn.executemany_calls


def test_a_recorded_load_that_resolved_the_name_derives_its_massive_sessions():
    conn = _switched([_load(_NEW)])
    result, _ = _run(conn)
    assert result["totals"]["derived"] == 1


def test_massive_raw_the_policy_does_not_take_needs_no_record():
    conn = _switched([], policy=[dict(_DEFAULT_POLICY)])
    result, _ = _run(conn)
    assert result["totals"]["held"] == 0


# -- the persisted unresolved_load hold (todo 650, lead ruling 2026-12-25) ------------------------


@pytest.mark.parametrize(
    ("loads", "held"),
    [
        ([_load(_NEW, {"TEST": "identity: TEST: no identifier"})], True),
        ([], False),  # no recorded load: stays a refusal
        ([_load(_NEW[:1], {"TEST": "identity: TEST: no identifier"})], False),  # interrupted
        ([_load(_NEW, {"TEST": "unrecorded_split 2026-11-18"})], False),
        ([_load(_NEW, {"TEST": "excluded from the load"})], False),
    ],
    ids=["unresolved", "no_record", "interrupted", "split", "excluded"],
)
def test_only_a_recorded_unresolved_name_gets_a_hold_row(loads, held):
    conn = _switched(loads)
    _run(conn, apply=True)
    recorded = [a for a in conn.executed("INSERT INTO bar_hold") if a[3] != "release"]
    assert bool(recorded) is held
    assert all(a[5:7] == (_NEW[0], None) for a in recorded)  # open-ended


def test_a_load_hold_is_released_and_derived_once_a_load_vouches():
    conn = _switched([_load(_NEW)])
    conn.held = {"TEST": [_hold("TEST", reason="unresolved_load", factor=None)]}
    result, _ = _run(conn, apply=True)
    assert result["totals"]["derived"] == 1
    ((args),) = conn.executed("INSERT INTO bar_hold")
    assert args[3] == "release"


# -- F6 (todo 650): the splits list is judged again at derivation, not only at the load -----------


@pytest.mark.parametrize("policy", [None, [dict(_DEFAULT_POLICY)]], ids=["massive", "alpaca"])
def test_a_second_split_row_holds_the_name_whatever_the_source(split_doubts, policy):
    split_doubts.duplicated["TEST"] = "duplicate_split 2026-11-18"
    conn = _switched([_load(_NEW)], policy=policy)
    result, _ = _run(conn, apply=True)
    assert result["totals"]["held"] == 1 and not conn.executemany_calls


@pytest.mark.parametrize("policy", [None, [dict(_DEFAULT_POLICY)]], ids=["massive", "alpaca"])
def test_an_unrecorded_split_holds_the_name_whatever_supplies_the_new_sessions(
    split_doubts, policy
):
    """Alpaca restates what it serves after a split, so its new sessions step off the unadjusted
    history too (AAOG x40 on 2026-11-17)."""
    split_doubts.unsettled["TEST"] = "unrecorded_split 2026-11-18"
    conn = _switched([_load(_NEW)], policy=policy)
    assert _run(conn)[0]["totals"]["held"] == 1


@pytest.mark.parametrize(
    ("policy", "held"),
    [(None, 1), ([dict(_DEFAULT_POLICY)], 0)],
    ids=["massive", "alpaca"],
)
def test_a_misdated_split_holds_only_where_massive_supplies_the_new_sessions(
    split_doubts, policy, held
):
    """The Alpaca seam rows (SNDK, VIXM, SITM) are misdated on purpose."""
    split_doubts.unsettled["TEST"] = "misdated_split 2026-11-18"
    conn = _switched([_load(_NEW)], policy=policy)
    assert _run(conn)[0]["totals"]["held"] == held


@pytest.mark.parametrize(
    ("policy", "held"),
    [(None, 1), ([dict(_DEFAULT_POLICY)], 0)],
    ids=["massive", "alpaca"],
)
def test_with_no_usable_splits_capture_only_massive_names_are_held(monkeypatch, policy, held):
    monkeypatch.setattr(
        bar_derivation_module,
        "read_split_doubts",
        lambda *_: bar_derivation_module.SplitDoubts({}, None),
    )
    conn = _switched([_load(_NEW)], policy=policy)
    assert _run(conn)[0]["totals"]["held"] == held


def test_an_old_splits_capture_leaves_the_list_unjudged_and_does_not_raise(monkeypatch):
    bd = bar_derivation_module
    capture = bd.massive_reference.ListCapture("20000101", date(2000, 1, 1), ())
    rows = {"TEST": [(date(2019, 3, 1), 2.0), (date(2019, 3, 8), 2.0)]}
    monkeypatch.undo()  # the real reader, on a stubbed database and capture
    monkeypatch.setattr(bd.psycopg, "connect", lambda *_, **__: contextlib.nullcontext())
    monkeypatch.setattr(bd.split_gap, "market_split_rows", lambda _: rows)
    monkeypatch.setattr(bd.massive_reference, "newest_list_capture", lambda *_: capture)
    doubts = bd.read_split_doubts("unused", date(2026, 11, 16), 1)
    assert doubts.unsettled is None
    assert list(doubts.duplicated) == ["TEST"]  # before the archive end, and with no capture


def test_a_duplicate_only_the_list_can_see_still_holds_whatever_the_source(monkeypatch):
    bd = bar_derivation_module
    today = datetime.now(UTC).date()
    capture = bd.massive_reference.ListCapture("x", today, ())
    row = {"symbol": "TEST", "status": bd.split_gap.DUPLICATE, "execution_date": date(2026, 12, 1)}
    monkeypatch.undo()
    monkeypatch.setattr(bd.psycopg, "connect", lambda *_, **__: contextlib.nullcontext())
    monkeypatch.setattr(bd.split_gap, "market_split_rows", lambda _: {})
    monkeypatch.setattr(bd.massive_reference, "newest_list_capture", lambda *_: capture)
    monkeypatch.setattr(bd.split_gap, "captured_splits", lambda *_: [])
    monkeypatch.setattr(bd.split_gap, "gap_against_database", lambda *_: ([row], []))
    doubts = bd.read_split_doubts("unused", date(2026, 11, 16), 1)
    assert (list(doubts.duplicated), doubts.unsettled) == (["TEST"], {})


def test_an_unscoped_run_derives_the_captured_names_the_capture_query_answers():
    """Todo 650: the names come from the capture set, which holds inactive candidates, not from
    the active instruments."""
    observations, stored = _fixture()
    conn = FakeConn(observations=observations, stored=stored)
    result, _ = _run(conn, apply=False, symbols=None)
    assert ("fetch", bar_derivation_module.DERIVED_1D_SYMBOLS_SQL) in conn.calls
    assert result["totals"]["derived"] == len(observations)


def test_the_derived_names_are_the_capture_set_and_every_name_massive_serves():
    """Owner 2026-12-26, load all names: the capture set gates verdicts, not loading."""
    bd = bar_derivation_module
    assert bd.CANONICAL_1D_SYMBOLS_SQL.split(" ORDER BY")[0].endswith("capture")
    assert CAPTURE_UNIVERSE_SQL["1d"] in bd.DERIVED_1D_SYMBOLS_SQL
    for part in ("vendor = 'massive'", "kind = 'sip_flat'", '"timestamp" >= $1'):
        assert part in bd.DERIVED_1D_SYMBOLS_SQL


# -- the split_doubt hold (todo 650, lead ruling 2026-12-27) --------------------------------------

_UNRECORDED = "unrecorded_split 2026-11-18"


def _inserted(conn: FakeConn) -> list[str]:
    return [a[3] for a in conn.executed("INSERT INTO bar_hold")]


@pytest.mark.parametrize(
    "loads",
    [[_load(_NEW)], [_load(_NEW, {"TEST": _UNRECORDED})]],
    ids=["vouched", "load_left_it_unresolved_for_the_split"],
)
def test_a_name_held_for_a_split_doubt_gets_a_reason_coded_hold(split_doubts, loads):
    split_doubts.unsettled["TEST"] = _UNRECORDED
    conn = _switched(loads)
    assert _run(conn, apply=True)[0]["totals"]["held"] == 1
    ((args),) = conn.executed("INSERT INTO bar_hold")
    assert args[3] == "split_doubt" and args[5:7] == (_NEW[0], None)


@pytest.mark.parametrize(
    ("loads", "apply"),
    [([_load(_NEW)], False), ([], True), ([_load(_NEW[:1])], True)],
    ids=["dry_run", "month_never_loaded", "a_day_in_no_load"],
)
def test_no_split_hold_on_a_dry_run_or_over_a_day_no_load_holds(split_doubts, loads, apply):
    split_doubts.unsettled["TEST"] = _UNRECORDED
    conn = _switched(loads)
    _run(conn, apply=apply)
    assert not conn.executed("INSERT INTO bar_hold")


def test_a_duplicate_with_no_session_after_the_archive_end_is_held_without_a_hold_row(
    split_doubts,
):
    split_doubts.duplicated["TEST"] = "duplicate_split 2026-11-18"
    conn = FakeConn(observations={"TEST": [_obs(date(2026, 11, 13), 10.0)]})
    assert _run(conn, apply=True)[0]["totals"]["held"] == 1
    assert not conn.executed("INSERT INTO bar_hold")


def test_a_missing_splits_capture_writes_no_hold(monkeypatch):
    monkeypatch.setattr(
        bar_derivation_module,
        "read_split_doubts",
        lambda *_: bar_derivation_module.SplitDoubts({}, None),
    )
    conn = _switched([_load(_NEW)])
    assert _run(conn, apply=True)[0]["totals"]["held"] == 1
    assert not conn.executed("INSERT INTO bar_hold")


def test_a_split_hold_is_released_and_derived_once_the_doubt_is_gone():
    conn = _switched([_load(_NEW)])
    conn.held = {"TEST": [_hold("TEST", reason="split_doubt", factor=None)]}
    assert _run(conn, apply=True)[0]["totals"]["derived"] == 1
    assert _inserted(conn) == ["release"]


def test_a_recorded_split_releases_the_hold_though_the_load_record_is_stale():
    """The record still names the split until the month is loaded again: the name stays held,
    with no open hold to excuse it."""
    conn = _switched([_load(_NEW, {"TEST": _UNRECORDED})])
    conn.held = {"TEST": [_hold("TEST", reason="split_doubt", factor=None)]}
    assert _run(conn, apply=True)[0]["totals"]["held"] == 1
    assert _inserted(conn) == ["release"]
