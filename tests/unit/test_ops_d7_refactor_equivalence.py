"""The D7 refactor equivalence replay (todo 702): its comparison and its read-only plumbing, on
fakes. The replay itself runs against the database by hand (scripts/ops/bars/)."""

from __future__ import annotations

import asyncio
import json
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


def test_both_windows_on_another_session_is_an_unpinnable_run_a_skip(monkeypatch):
    other = {"twe": datetime(2026, 11, 26, tzinfo=UTC)}
    with pytest.raises(eq.UnpinnableRun, match="not the stored"):
        _replay(monkeypatch, old_kwargs=other, new_kwargs=other)


@pytest.mark.parametrize("side", ["old_kwargs", "new_kwargs"])
def test_windows_that_differ_between_old_and_new_stop_the_proof_and_are_never_a_skip(
    monkeypatch, side
):
    with pytest.raises(RuntimeError, match="a refactor difference") as raised:
        _replay(monkeypatch, **{side: {"twe": datetime(2026, 11, 26, tzinfo=UTC)}})
    assert not isinstance(raised.value, eq.UnpinnableRun)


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


class _RunsConn:
    """The replay's setup connection: it serves the stored runs, newest first."""

    def __init__(self, runs):
        self.runs, self.asked = runs, None

    async def execute(self, sql, *args):
        return None

    async def fetch(self, sql, *args):
        self.asked = args
        return self.runs

    async def close(self):
        return None


def _stored_runs(*days):
    return [
        {"training_window_end": datetime(2026, 11, d, tzinfo=UTC), "run_start": _START}
        for d in days
    ]


def _patch_replay(monkeypatch, runs, unpinnable=()):
    conn = _RunsConn(runs)

    async def connect(dsn):
        return conn

    async def load_apr(_conn, patterns):
        return {}

    async def replay_run(conns, old, new, twe, run_start, apr, *, intraday):
        if twe.day in unpinnable:
            raise eq.UnpinnableRun(f"old: run start gives another window, not the stored {twe}")
        return {"training_window_end": str(twe), "1d": {"differences": []}}

    monkeypatch.setattr(eq, "connect_with_codecs", connect)
    monkeypatch.setattr(eq, "load_apr_dict_async", load_apr)
    monkeypatch.setattr(eq, "replay_run", replay_run)
    return conn


def test_an_unpinnable_run_is_skipped_listed_and_replaced_by_the_next_older_one(monkeypatch):
    conn = _patch_replay(monkeypatch, _stored_runs(27, 25, 21, 20, 19), unpinnable={21, 20})
    checkpoints = []
    summaries, skipped = asyncio.run(
        eq.replay(
            "dsn",
            None,
            3,
            intraday=False,
            checkpoint=lambda done, skip: checkpoints.append((len(done), len(skip))),
        )
    )
    assert [s["training_window_end"][:10] for s in summaries] == [
        "2026-11-27",
        "2026-11-25",
        "2026-11-19",
    ]
    assert [s["training_window_end"][:10] for s in skipped] == ["2026-11-21", "2026-11-20"]
    assert conn.asked[1] == 3 * eq._CANDIDATES_PER_RUN  # enough candidates to replace skips
    assert checkpoints == [(1, 0), (2, 0), (2, 1), (2, 2), (3, 2)]  # after every run, no more


def test_too_few_pinnable_runs_leave_the_replay_short_and_the_proof_failed(monkeypatch):
    _patch_replay(monkeypatch, _stored_runs(27, 21), unpinnable={21})
    summaries, skipped = asyncio.run(eq.replay("dsn", None, 2, intraday=False))
    assert len(summaries) == 1 and len(skipped) == 1  # main() fails: 1 run is not the 2 asked for


def test_the_json_is_written_after_every_run_and_survives_a_late_failure(monkeypatch, tmp_path):
    monkeypatch.setattr(eq, "git_source", lambda ref, path: "old source")
    monkeypatch.setattr(eq, "load_module", lambda source, name: None)
    out = tmp_path / "proof.json"

    async def replay(dsn, old, n_runs, *, intraday, checkpoint, prior):
        done = [{"training_window_end": "2026-11-27", "1d": {"differences": []}}]
        checkpoint(done, [])
        raise RuntimeError("late failure")

    monkeypatch.setattr(eq, "replay", replay)
    with pytest.raises(RuntimeError, match="late failure"):
        eq.main(["--runs", "2", "--reports", "1d", "--out", str(out)])
    saved = json.loads(out.read_text())
    assert saved["identical"] is None and len(saved["runs"]) == 1 and saved["skipped"] == []


def _run_main(monkeypatch, tmp_path, summaries, skipped, argv_runs):
    monkeypatch.setattr(eq, "git_source", lambda ref, path: "old source")
    monkeypatch.setattr(eq, "load_module", lambda source, name: None)

    async def replay(dsn, old, n_runs, *, intraday, checkpoint, prior):
        return summaries, skipped

    monkeypatch.setattr(eq, "replay", replay)
    out = tmp_path / "proof.json"
    code = eq.main(["--runs", str(argv_runs), "--reports", "1d", "--out", str(out)])
    return code, json.loads(out.read_text())


def test_main_passes_only_with_every_run_asked_for_and_writes_the_verdict_and_skips(
    monkeypatch, tmp_path
):
    run = {"training_window_end": "2026-11-27", "1d": {"differences": []}}
    skip = [{"training_window_end": "2026-11-21", "reason": "rerun"}]
    code, saved = _run_main(monkeypatch, tmp_path, [run, run], skip, 2)
    assert code == 0 and saved["identical"] is True and saved["skipped"] == skip
    code, saved = _run_main(monkeypatch, tmp_path, [run], skip, 2)  # one run short of the 2 asked
    assert code == 1 and saved["identical"] is False
    differing = {"training_window_end": "2026-11-27", "1d": {"differences": ["x"]}}
    code, saved = _run_main(monkeypatch, tmp_path, [run, differing], [], 2)
    assert code == 1 and saved["identical"] is False


def _window(day):
    return str(datetime(2026, 11, day, tzinfo=UTC))


def test_a_resumed_replay_keeps_the_prior_runs_and_replays_only_the_older_windows(monkeypatch):
    # 12-01 is a D7 run that happened after the stop: it must not shift the set
    conn = _patch_replay(monkeypatch, _stored_runs(27, 25, 24, 23, 22), unpinnable=())
    prior = (
        [
            {"training_window_end": _window(27), "1d": {"differences": []}},
            {"training_window_end": _window(25), "1d": {"differences": []}},
        ],
        [{"training_window_end": _window(26), "reason": "rerun"}],
    )
    checkpoints = []
    summaries, skipped = asyncio.run(
        eq.replay(
            "dsn",
            None,
            4,
            intraday=False,
            prior=prior,
            checkpoint=lambda done, skip: checkpoints.append(len(done)),
        )
    )
    assert [s["training_window_end"] for s in summaries] == [
        _window(27),
        _window(25),
        _window(24),
        _window(23),
    ]
    assert skipped == prior[1]
    assert conn.asked[2] == datetime(2026, 11, 27, tzinfo=UTC)  # at or before the newest prior
    assert checkpoints == [3, 4]


def test_resume_refuses_another_ref_another_reports_or_a_finished_replay(tmp_path):
    out = tmp_path / "proof.json"

    def save(**fields):
        out.write_text(
            json.dumps(
                {
                    "old_ref": "r1",
                    "new_head": "h1",
                    "reports": ["1d"],
                    "runs": [],
                    "skipped": [],
                    "identical": None,
                    **fields,
                }
            )
        )

    save()
    assert eq.load_prior(out, "r1", ("1d",), "h1") == ([], [])
    save(old_ref="r0")
    with pytest.raises(SystemExit, match="not ref r1"):
        eq.load_prior(out, "r1", ("1d",), "h1")
    save()
    with pytest.raises(SystemExit, match="not ref r1"):
        eq.load_prior(out, "r1", ("1d", "intraday", "coverage_cache"), "h1")
    save()
    with pytest.raises(SystemExit, match="replayed on commit h1, this checkout is h2"):
        eq.load_prior(out, "r1", ("1d",), "h2")
    save(identical=True)
    with pytest.raises(SystemExit, match="finished"):
        eq.load_prior(out, "r1", ("1d",), "h1")


def test_the_report_records_the_commit_of_the_code_under_test(monkeypatch, tmp_path):
    monkeypatch.setattr(eq, "current_head", lambda: "abc123")
    _code, saved = _run_main(monkeypatch, tmp_path, [], [], 1)
    assert saved["new_head"] == "abc123"


def test_report_is_the_out_flag_under_the_name_the_launcher_reads(monkeypatch, tmp_path):
    code, saved = _run_main(monkeypatch, tmp_path, [], [], 1)
    assert code == 1  # sanity: the helper's --out form still works
    monkeypatch.setattr(eq, "git_source", lambda ref, path: "old source")
    monkeypatch.setattr(eq, "load_module", lambda source, name: None)

    async def replay(dsn, old, n_runs, *, intraday, checkpoint, prior):
        return [{"training_window_end": _window(27), "1d": {"differences": []}}], []

    monkeypatch.setattr(eq, "replay", replay)
    report = tmp_path / "r.json"
    assert eq.main(["--runs", "1", "--reports", "1d", "--report", str(report)]) == 0
    assert json.loads(report.read_text())["identical"] is True


def test_resume_without_out_is_a_usage_error():
    with pytest.raises(SystemExit):
        eq.main(["--resume"])
