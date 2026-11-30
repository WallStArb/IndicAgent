"""The D7 refactor equivalence replay (todo 702): its comparison and its read-only plumbing, on
fakes. The replay itself runs against the database by hand (scripts/ops/bars/)."""

from __future__ import annotations

import asyncio
import sys
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import NamedTuple

import pytest

from scripts.ops.bars import ops_d7_refactor_equivalence as eq
from services import bar_reconciliation_audit as audit
from services.bar_reconciliation_audit import findings_by_symbol

_TWE = datetime(2026, 11, 27, tzinfo=UTC)
_START = datetime(2026, 11, 28, 4, 58, tzinfo=UTC)


def _fact(subject, check, metric, passed=True, threshold=0.0):
    return ("bar_integrity", subject, check, metric, threshold, passed, _TWE)


class _Report(NamedTuple):
    facts: list
    failing_by_check: dict
    passing_by_check: dict
    timings: dict
    n_names: int
    names: tuple = ("AAA",)


def _report(facts, failing=None, passing=None, *, n_names=1, timings=None):
    return _Report(facts, failing or {}, passing or {}, timings or {}, n_names)


def _coverage_facts(names, drift, twe, *, flip=False):
    """The pre-refactor coverage_cache_facts (origin/main before todo 702), or a defect."""
    return [
        (
            "bar_integrity",
            f"{s}|5m",
            "coverage_cache",
            float(drift.get(s, 0)),
            0.0,
            (not drift.get(s)) != flip,
            twe,
        )
        for s in names
    ]


def test_identical_reports_compare_clean_and_nan_equals_nan():
    facts = [_fact("AAA|1d", "session_coverage", float("nan"))]
    assert eq.compare_reports(_report(facts), _report(list(facts))) == []
    assert (
        eq.compare_reports(
            _report([_fact("AAA|1d", "x", float("nan"))]),
            _report([_fact("AAA|1d", "x", float("nan"))]),
        )
        == []
    )


def test_a_differing_fact_order_count_or_counter_is_reported():
    a, b = _fact("AAA|1d", "x", 1.0), _fact("BBB|1d", "x", 1.0)
    assert eq.compare_reports(_report([a, b]), _report([b, a]))[0].startswith("2 facts differ")
    assert eq.compare_reports(_report([a, b]), _report([a])) == ["fact count 2 != 1"]
    diffs = eq.compare_reports(_report([a], {"x": 1}), _report([a], {"x": 2}))
    assert diffs == ["failing_by_check {'x': 1} != {'x': 2}"]


def test_every_other_report_field_but_the_timings_is_compared_and_types_count():
    a = _fact("AAA|1d", "x", 1.0)
    assert (
        eq.compare_reports(_report([a], timings={"x": 1.0}), _report([a], timings={"x": 2.0})) == []
    )
    assert eq.compare_reports(_report([a], n_names=1), _report([a], n_names=2)) == [
        "n_names 1 != 2"
    ]
    diffs = eq.compare_reports(_report([a]), _report([_fact("AAA|1d", "x", 1)]))
    assert diffs[0].startswith("1 facts differ")


def test_stored_agreement_counts_only_facts_with_a_stored_row():
    stored = {("AAA|1d", "x"): (1.0, 0.0, True), ("BBB|1d", "x"): (2.0, 0.0, True)}
    facts = [_fact("AAA|1d", "x", 1), _fact("BBB|1d", "x", 3.0), _fact("CCC|1d", "x", 1.0)]
    assert eq.stored_agreement(facts, stored) == (1, 2)


def test_seam_samples_rebuild_the_stored_seam_counts_per_name():
    stored = {
        ("AAA|1d", "unexplained_seam"): (2.0, 0.0, False),
        ("BBB|1d", "unexplained_seam"): (0.0, 0.0, True),
        ("CCC|5m", "unexplained_seam"): (4.0, 0.0, False),
        ("DDD|1d", "session_coverage"): (3.0, 0.98, True),
    }
    assert findings_by_symbol(eq.seam_samples(stored)) == {"AAA": 2}


def test_load_module_imports_a_separate_copy_under_its_own_name():
    source = Path(audit.__file__).read_text()
    name = "bar_reconciliation_audit_equivalence_test"
    old = eq.load_module(source, name)
    sys.modules.pop(name)
    assert old is not audit
    assert old.BarReconciliationAudit is not audit.BarReconciliationAudit
    assert old._MONITOR_TYPE_VERDICT == audit._MONITOR_TYPE_VERDICT


class _Txn:
    def __init__(self, conn, kwargs):
        self.conn, self.kwargs = conn, kwargs

    async def __aenter__(self):
        self.conn.open.append(dict(self.kwargs))
        return self

    async def __aexit__(self, *exc):
        self.conn.open.pop()
        return False


class _Conn:
    """One fake connection: its open transactions, the snapshot it imported, its reads."""

    def __init__(self):
        self.open: list[dict] = []
        self.reads: list[str] = []

    def transaction(self, **kwargs):
        return _Txn(self, kwargs)

    async def fetchval(self, sql, *args):
        assert sql == "SELECT pg_export_snapshot()"
        return "snap-1"

    async def execute(self, sql, *args):
        assert sql == "SET TRANSACTION SNAPSHOT 'snap-1'" and self.open
        self.open[-1]["snapshot"] = "snap-1"

    async def fetch(self, sql, *args):
        self.reads.append(sql)
        if sql != eq._STORED_SQL:
            return []
        assert args == ("bar_integrity", _TWE)
        return [
            {
                "subject": "AAA|1d",
                "metric_name": "unexplained_seam",
                "metric_value": 1.0,
                "threshold_value": 0.0,
                "passed": False,
            }
        ]


def _module(conn, calls, label, *, twe=_TWE, facts_1d=None, extra_read=False):
    """A stand-in audit module: each report reads once and records the transaction it ran in."""

    async def universe(_conn, clause):
        return ["AAA"]

    async def report_1d(logged, integ, window, names, seams, run_start, *, holds):
        await logged.fetch("SELECT 1d", names)
        if extra_read:
            await logged.fetch("SELECT extra")
        calls.append((label, "1d", dict(conn.open[-1]), names, seams, run_start, holds))
        return _report(facts_1d or [_fact("AAA|1d", "unexplained_seam", 1.0, False)])

    async def report_intraday(logged, integ, window, run_start, **kwargs):
        await logged.fetch("SELECT intraday")
        calls.append((label, "intraday", dict(conn.open[-1]), kwargs, run_start))
        return _report([_fact("AAA|5m", "slot_coverage", 1.0)])

    return SimpleNamespace(
        CANONICAL_1D_DIMENSION="canonical_1d",
        _Params=SimpleNamespace(from_apr=lambda apr: apr),
        _IntegrityParams=SimpleNamespace(from_apr=lambda apr: apr),
        _Window=SimpleNamespace(build=lambda now, params: SimpleNamespace(training_window_end=twe)),
        coverage_cache_facts=_coverage_facts,
        _FactCollector=audit._FactCollector,
        BarReconciliationAudit=SimpleNamespace(
            _universe=universe,
            _verdict_report_1d=report_1d,
            _verdict_report_intraday=report_intraday,
        ),
    )


def _replay(monkeypatch, old_kwargs=None, new_kwargs=None, *, intraday=True):
    async def held(_conn, timeframe):
        return {"AAA": ("hold",)}

    monkeypatch.setattr(eq, "read_held", held)
    monkeypatch.setattr(eq, "dimension_where_clause", lambda dim, alias: f"{dim}:{alias}")
    conns, calls = (_Conn(), _Conn()), []
    old = _module(conns[0], calls, "old", **(old_kwargs or {}))
    new = _module(conns[1], calls, "new", **(new_kwargs or {}))
    summary = asyncio.run(eq.replay_run(conns, old, new, _TWE, _START, {}, intraday=intraday))
    return conns, calls, summary


def test_old_and_new_read_one_shared_snapshot_inside_read_only_transactions(monkeypatch):
    conns, calls, summary = _replay(monkeypatch)
    exporter = {"isolation": "repeatable_read", "readonly": True}
    importer = {**exporter, "snapshot": "snap-1"}
    assert sorted(c[:3] for c in calls) == sorted(
        [
            ("old", "1d", exporter),
            ("new", "1d", importer),
            ("old", "intraday", exporter),
            ("new", "intraday", importer),
        ]
    )
    one_d = [c[3:] for c in calls if c[1] == "1d"]
    assert one_d[0] == one_d[1] == (["AAA"], ["AAA|stored"], _START, {"AAA": ("hold",)})
    intraday = {c[0]: c[3:] for c in calls if c[1] == "intraday"}
    assert intraday == {"old": ({"coverage_drift": None}, _START), "new": ({}, _START)}
    assert conns[1].reads == ["SELECT 1d", "SELECT intraday"]  # the new report reads apart
    assert summary["1d"] == {
        "facts": 1,
        "reads": 1,
        "differences": [],
        "stored_equal": 1,
        "stored_compared": 1,
        "stored_mismatches": {"differ_by_check": {}, "absent_by_check": {}},
    }
    assert eq.identical([summary])


def test_a_differing_new_report_fails_the_proof(monkeypatch):
    _conns, _calls, summary = _replay(
        monkeypatch, new_kwargs={"facts_1d": [_fact("AAA|1d", "unexplained_seam", 2.0, False)]}
    )
    assert summary["1d"]["differences"]
    assert not eq.identical([summary])


def test_a_differing_read_sequence_fails_the_proof(monkeypatch):
    _conns, _calls, summary = _replay(monkeypatch, new_kwargs={"extra_read": True})
    assert summary["1d"]["differences"][0].startswith("reads differ")
    assert not summary["intraday"]["differences"]


def test_the_logged_connection_has_no_write_path():
    log = eq.CallLog(_Conn())
    for write in ("execute", "executemany", "copy_records_to_table"):
        assert not hasattr(log, write)


def test_a_pinned_window_on_another_session_is_refused(monkeypatch):
    with pytest.raises(RuntimeError, match="not the stored"):
        _replay(monkeypatch, old_kwargs={"twe": datetime(2026, 11, 26, tzinfo=UTC)})


_STORED_DRIFT = {
    ("AAA|5m", "coverage_cache"): (0.0, 0.0, True),
    ("BBB|5m", "coverage_cache"): (3.0, 0.0, False),
    ("CCC|1d", "unexplained_seam"): (1.0, 0.0, False),
}


def test_the_coverage_cache_facts_compare_old_against_new_from_the_stored_drift():
    old = SimpleNamespace(coverage_cache_facts=_coverage_facts)
    result = eq.compare_coverage(old, audit, ("AAA", "BBB", "DDD"), _STORED_DRIFT, _TWE)
    assert result == {"facts": 3, "drifting": 1, "differences": []}


def test_a_differing_coverage_fact_fails_the_proof():
    old = SimpleNamespace(coverage_cache_facts=lambda n, d, t: _coverage_facts(n, d, t, flip=True))
    result = eq.compare_coverage(old, audit, ("AAA", "BBB"), _STORED_DRIFT, _TWE)
    assert result["differences"]


def test_a_report_field_that_changes_type_fails_the_proof():
    class _Run(NamedTuple):
        facts: list
        failing_by_check: dict
        passing_by_check: dict
        n_members: int | float

    old = _Run([], {}, {}, 1)
    assert eq.compare_reports(old, old) == []
    assert eq.compare_reports(old, old._replace(n_members=1.0))


def test_stored_mismatches_name_the_differing_and_the_unwritten_facts():
    facts = [
        _fact("AAA|1d", "session_coverage", 1.0),
        _fact("BBB|1d", "session_coverage", 0.5, passed=False),
        _fact("CCC|1d", "session_coverage", 1.0),
    ]
    stored = {
        ("AAA|1d", "session_coverage"): (1.0, 0.0, True),
        ("BBB|1d", "session_coverage"): (1.0, 0.0, True),
    }
    assert eq.stored_mismatches(facts, stored) == {
        "differ_by_check": {
            "session_coverage": {
                "n": 1,
                "samples": [["BBB|1d", [1.0, 0.0, True], [0.5, 0.0, False]]],
            }
        },
        "absent_by_check": {"session_coverage": 1},
    }


def test_a_1d_only_replay_runs_no_intraday_report_and_proves_only_the_1d_half(monkeypatch):
    conns, calls, summary = _replay(monkeypatch, intraday=False)
    assert sorted(c[:2] for c in calls) == [("new", "1d"), ("old", "1d")]
    assert conns[1].reads == ["SELECT 1d"]
    assert set(summary) == {"training_window_end", "run_start", "1d"}
    assert eq.identical([summary], eq.REPORTS["1d"])
    with pytest.raises(KeyError):  # the whole proof never passes on a 1d-only summary
        eq.identical([summary])


def test_a_1d_only_replay_still_fails_on_a_differing_1d_fact(monkeypatch):
    _conns, _calls, summary = _replay(
        monkeypatch,
        new_kwargs={"facts_1d": [_fact("AAA|1d", "unexplained_seam", 2.0, False)]},
        intraday=False,
    )
    assert summary["1d"]["differences"]
    assert not eq.identical([summary], eq.REPORTS["1d"])


def test_zero_runs_is_refused_before_any_read():
    with pytest.raises(SystemExit) as error:
        eq.main(["--runs", "0", "--reports", "1d"])
    assert error.value.code == 2
