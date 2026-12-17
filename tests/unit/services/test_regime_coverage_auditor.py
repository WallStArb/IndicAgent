"""Unit tests for regime_coverage_auditor. CI-clean: no DB, no network."""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import MagicMock

sys.path.insert(0, str(Path(__file__).parents[3]))

import json
from datetime import UTC, date, datetime, timedelta

import numpy as np
import pytest

import services.backfill_feature_factory as backfill_feature_factory
import services.regime_coverage_auditor as auditor
from scripts.infrastructure.features_regime_kernel_coverage_sweep import _run_series
from services.regime_coverage_auditor import (
    KIND_PERMANENT,
    KIND_REBUILD,
    _fetch_coverage_gaps,
    evaluate_gaps,
    parse_known_exceptions,
)
from tests.unit.intelligence.regime_kernel_fixtures import SMALL_HMM_APR


def _mock_cursor(gap_rows: list[dict]) -> MagicMock:
    cur = MagicMock()
    cur.fetchall.return_value = gap_rows
    return cur


def test_no_gap_returns_empty_list():
    cur = _mock_cursor([])
    assert _fetch_coverage_gaps(cur) == []
    cur.execute.assert_called_once()


def test_gap_found_returns_symbol_list():
    cur = _mock_cursor(
        [
            {"symbol": "LQD", "total_rows": 100, "non_null_regime_rows": 0},
            {"symbol": "SPY", "total_rows": 200, "non_null_regime_rows": 0},
        ]
    )
    assert _fetch_coverage_gaps(cur) == ["LQD", "SPY"]


def test_gap_sql_judges_active_names_only():
    """Todo 664: an inactive name with all-NULL regime rows must not reach the gap list, so the
    query joins instruments on is_active and groups by the joined feature symbol."""
    cur = _mock_cursor([])
    _fetch_coverage_gaps(cur)
    sql = " ".join(cur.execute.call_args.args[0].split())
    assert "JOIN instruments i ON i.symbol = fv.symbol AND i.is_active" in sql
    assert "HAVING count(fv.regime) = 0" in sql


TODAY = date(2026, 10, 1)


def _entry(symbol="BIL", expires="2026-12-01", **extra):
    return {
        "symbol": symbol,
        "kind": KIND_REBUILD,
        "reason": "degenerate fit",
        "expires": expires,
        "clears_on": "186-26 rebuild",
        "todo": "341",
        **extra,
    }


def _permanent(symbol="XYZ", **extra):
    return {"symbol": symbol, "kind": KIND_PERMANENT, "reason": "flat price, no variance", **extra}


def test_gap_covered_by_a_live_exception_does_not_fail():
    result = evaluate_gaps(["BIL"], parse_known_exceptions([_entry()]), TODAY)
    assert not result.failed
    assert [e.symbol for e in result.excepted] == ["BIL"]
    assert result.unregistered == [] and result.expired == []


def test_unregistered_gap_fails():
    result = evaluate_gaps(["BIL", "ABC"], parse_known_exceptions([_entry()]), TODAY)
    assert result.failed
    assert result.unregistered == ["ABC"]


def test_expired_exception_fails_but_the_expiry_day_itself_is_honored():
    exceptions = parse_known_exceptions([_entry("BIL", "2026-09-30"), _entry("EMLC", "2026-10-01")])
    result = evaluate_gaps(["BIL", "EMLC"], exceptions, TODAY)
    assert result.expired == ["BIL"]
    assert [e.symbol for e in result.excepted] == ["EMLC"]
    assert result.failed


def test_a_permanent_exception_never_expires():
    exceptions = parse_known_exceptions([_permanent()])
    assert exceptions[0].expires is None and exceptions[0].kind == KIND_PERMANENT
    result = evaluate_gaps(["XYZ"], exceptions, date(2099, 1, 1))
    assert not result.failed and [e.symbol for e in result.excepted] == ["XYZ"]


def test_stale_exception_is_reported_and_does_not_fail():
    result = evaluate_gaps([], parse_known_exceptions([_entry()]), TODAY)
    assert not result.failed
    assert [e.symbol for e in result.stale_exceptions] == ["BIL"]


def test_fields_are_parsed():
    (entry,) = parse_known_exceptions([_entry()])
    assert (entry.kind, entry.clears_on, entry.expires, entry.todo) == (
        KIND_REBUILD,
        "186-26 rebuild",
        date(2026, 12, 1),
        "341",
    )


@pytest.mark.parametrize(
    "bad",
    [
        [{**_entry(), "symbol": ""}],
        [{k: v for k, v in _entry().items() if k != "symbol"}],
        [{k: v for k, v in _entry().items() if k != "reason"}],
        [{k: v for k, v in _entry().items() if k != "kind"}],
        [{**_entry(), "kind": "forever"}],
        [{k: v for k, v in _entry().items() if k != "expires"}],  # rebuild_pending needs expires
        [{k: v for k, v in _entry().items() if k != "clears_on"}],  # and the trigger it clears on
        [_entry(expires="01/12/2026")],
        [{k: v for k, v in _permanent().items() if k != "reason"}],
        [_permanent(expires="2026-12-01")],  # permanent has no expiry
        [_entry(), _entry()],
        {"symbol": "BIL"},
        ["BIL"],
    ],
)
def test_malformed_exception_list_raises(bad):
    with pytest.raises(ValueError):
        parse_known_exceptions(bad)


def test_permanent_exceptions_are_capped():
    entries = [_permanent("AAA"), _permanent("BBB"), _permanent("CCC")]
    assert len(parse_known_exceptions(entries, max_permanent=3)) == 3
    with pytest.raises(ValueError, match="permanent"):
        parse_known_exceptions(entries, max_permanent=2)


def test_exception_list_parses_from_a_json_string_or_a_parsed_list():
    assert parse_known_exceptions(json.dumps([_entry()])) == parse_known_exceptions([_entry()])
    assert parse_known_exceptions("[]") == []


class _Gauges:
    def __init__(self, monkeypatch):
        self.live = []
        self.days = []
        monkeypatch.setattr(
            auditor._EXCEPTIONS_LIVE, "set", lambda value, *a, **k: self.live.append(value)
        )
        monkeypatch.setattr(
            auditor._DAYS_TO_EARLIEST_EXPIRY, "set", lambda value, *a, **k: self.days.append(value)
        )


def _run_main(
    monkeypatch, gaps, raw_exceptions, max_permanent=5, has_rows=True, short=(), rebuilding=False
):
    class _Cfg:
        def get_sync(self, key, default=None):
            if key == auditor._EXCEPTIONS_KEY:
                return raw_exceptions
            if key == auditor._REBUILD_GRACE_KEY:
                return 7
            assert key == auditor._MAX_PERMANENT_KEY
            return max_permanent

    class _Conn:
        def close(self):
            pass

    class _Cursor:
        def __enter__(self):
            return self

        def __exit__(self, *_exc):
            return False

    conn = _Conn()
    conn.cursor = lambda **_kwargs: _Cursor()  # type: ignore[method-assign]
    monkeypatch.setattr(auditor, "Settings", lambda: object())
    monkeypatch.setattr(auditor, "_connect_db", lambda _settings: conn)
    monkeypatch.setattr(auditor, "load_config_service_sync", lambda _conn: _Cfg())
    monkeypatch.setattr(auditor, "_table_has_rows", lambda _cur: has_rows)
    monkeypatch.setattr(auditor, "_rebuild_in_progress", lambda _cur, _days: rebuilding)
    monkeypatch.setattr(auditor, "_fetch_coverage_gaps", lambda _cur: gaps)
    monkeypatch.setattr(auditor, "_fetch_short_history", lambda _cur, _gaps, _params: short)
    monkeypatch.setattr(auditor.HmmConfig, "from_values", lambda _get: None)
    monkeypatch.setattr(auditor, "init_otel_providers", lambda **_kw: None)
    monkeypatch.setattr(auditor, "flush_and_shutdown_metrics", lambda: None)
    statuses = []
    monkeypatch.setattr(
        auditor.JOB_COMPLETED_TOTAL, "add", lambda _n, attrs: statuses.append(attrs["status"])
    )
    with pytest.raises(SystemExit) as exit_info:
        auditor.main()
    return exit_info.value.code, statuses[-1]


@pytest.mark.parametrize(
    "rebuilding, expected", [(False, (1, "empty_table")), (True, (0, "empty_rebuild_in_progress"))]
)
def test_main_an_empty_table_is_never_a_clean_audit(monkeypatch, rebuilding, expected):
    """Nothing audited fails the job unless a rebuild is filling the table."""
    assert _run_main(monkeypatch, [], "[]", has_rows=False, rebuilding=rebuilding) == expected


@pytest.mark.parametrize("in_progress", [True, False])
def test_rebuild_signal_is_the_newest_started_corpus_run_within_the_grace(in_progress):
    cur = MagicMock()
    cur.fetchone.return_value = {"in_progress": in_progress}
    assert auditor._rebuild_in_progress(cur, 7) is in_progress
    sql, params = cur.execute.call_args[0]
    assert "ORDER BY created_at DESC LIMIT 1" in sql and "'started'" in sql and params == (7,)


def _defect(**extra):
    return {
        "symbol": "KDP",
        "kind": "known_defect",
        "reason": "special dividend",
        "expires": "2027-01-31",
        "todo": "783",
        **extra,
    }


def test_known_defect_is_excepted_until_its_expiry_and_red_after():
    entries = auditor.parse_known_exceptions([_defect()])
    assert not auditor.evaluate_gaps(["KDP"], entries, date(2027, 1, 31)).failed
    assert auditor.evaluate_gaps(["KDP"], entries, date(2027, 2, 1)).expired == ["KDP"]


@pytest.mark.parametrize("missing", ["todo", "expires"])
def test_known_defect_needs_a_todo_and_an_expiry(missing):
    with pytest.raises(ValueError, match=missing):
        auditor.parse_known_exceptions([_defect(**{missing: ""})])


def test_main_keeps_the_expiry_gauges_live_on_an_empty_table(monkeypatch):
    gauges = _Gauges(monkeypatch)
    _run_main(monkeypatch, [], json.dumps([_permanent()]), has_rows=False)
    assert gauges.live == [1]


def test_main_exits_zero_when_every_gap_is_excepted(monkeypatch):
    code, status = _run_main(monkeypatch, ["BIL"], json.dumps([_entry(expires="2999-01-01")]))
    assert (code, status) == (0, "success")


def test_main_exits_one_on_an_unregistered_gap(monkeypatch):
    code, status = _run_main(
        monkeypatch, ["BIL", "NEW"], json.dumps([_entry(expires="2999-01-01")])
    )
    assert (code, status) == (1, "gap_found")


def test_main_exits_one_with_failure_status_on_a_malformed_list(monkeypatch):
    code, status = _run_main(monkeypatch, [], json.dumps([{"symbol": "BIL"}]))
    assert (code, status) == (1, "failure")


def test_main_exits_one_with_failure_status_when_the_permanent_cap_is_exceeded(monkeypatch):
    raw = json.dumps([_permanent("AAA"), _permanent("BBB")])
    assert _run_main(monkeypatch, [], raw, max_permanent=1) == (1, "failure")


def test_main_emits_the_live_count_and_days_to_the_earliest_expiry(monkeypatch):
    gauges = _Gauges(monkeypatch)
    today = datetime.now(UTC).date()
    raw = json.dumps(
        [
            _entry("BIL", (today + timedelta(days=40)).isoformat()),
            _entry("EMLC", (today + timedelta(days=12)).isoformat()),
            _entry("OLD", (today - timedelta(days=1)).isoformat()),  # expired: not live
            _permanent("XYZ"),
        ]
    )
    _run_main(monkeypatch, ["BIL"], raw)
    assert gauges.live == [3]  # BIL, EMLC and the permanent entry; the expired one is not live
    assert gauges.days == [12]


def test_main_sets_no_days_gauge_when_nothing_expires(monkeypatch):
    gauges = _Gauges(monkeypatch)
    _run_main(monkeypatch, [], json.dumps([_permanent()]))
    assert gauges.live == [1] and gauges.days == []


def test_main_lists_the_permanent_exceptions_every_run(monkeypatch):
    events = []
    monkeypatch.setattr(
        auditor._logger, "info", lambda event, **kw: events.append((event, kw)), raising=False
    )
    _run_main(monkeypatch, [], json.dumps([_permanent("XYZ")]))
    listed = [kw for event, kw in events if event == "regime_coverage_auditor.permanent_exceptions"]
    assert listed and listed[0]["symbols"] == ["XYZ"]


def test_short_history_needs_no_entry_and_makes_one_stale():
    result = evaluate_gaps(
        ["NEW", "BIL"], parse_known_exceptions([_entry()]), TODAY, {"NEW", "BIL"}
    )
    assert not result.failed
    assert result.short_history == ["NEW", "BIL"]
    assert [e.symbol for e in result.stale_exceptions] == ["BIL"]


def test_main_exits_zero_on_a_short_history_gap_with_no_entry(monkeypatch):
    assert _run_main(monkeypatch, ["NEW"], "[]", short={"NEW": {"1d": "10/543"}}) == (0, "success")


class _ShortCursor:
    """feature_vectors tfs with their tradeable bar counts, and one proven-start fact."""

    def __init__(self, bars_by_tf, facts=(), newest="end", total=2000):
        self.bars_by_tf, self.facts, self.floors = bars_by_tf, list(facts), []
        self.newest, self.total = newest, total
        self._rows = []

    def execute(self, sql, params):
        if sql == auditor._PROVEN_STARTS_SQL:
            self._rows = self.facts
        elif sql == auditor._STORED_END_SQL:
            self._rows = [{"tf": tf, "last_bar": "end"} for tf in self.bars_by_tf]
        elif sql == auditor._NEWEST_STORED_SQL:
            self._rows = [{"last_bar": self.newest}]
        elif sql == auditor._TOTAL_BARS_SQL:
            self._rows = [{"n_bars": self.total}]
        else:
            _symbol, tf, floor, _last, limit = params
            self.floors.append(floor)
            self._rows = [{"n_bars": min(self.bars_by_tf[tf], limit)}]

    def fetchall(self):
        return self._rows

    def fetchone(self):
        return self._rows[0]


def _trend_spec():
    return auditor.FAMILY_SPECS[auditor.FAMILY_TREND]


@pytest.mark.parametrize(("extra", "short"), [(0, True), (1, False)])
def test_history_is_short_up_to_the_first_labelable_row(extra, short):
    params = auditor.HmmConfig.from_values(SMALL_HMM_APR.get)
    needed = _trend_spec().first_labelled_row(params, "1d")
    found = auditor._fetch_short_history(_ShortCursor({"1d": needed + extra}), ["NEW"], params)
    assert ("NEW" in found) is short


@pytest.mark.parametrize("bars", [{"1d": 0}, {"1d": 5, "1h": 10**6}, {}])
def test_no_bars_no_rows_or_one_long_timeframe_is_not_short(bars):
    params = auditor.HmmConfig.from_values(SMALL_HMM_APR.get)
    assert auditor._fetch_short_history(_ShortCursor(bars), ["NEW"], params) == {}


def test_bars_are_counted_from_a_passing_proven_start_only():
    params = auditor.HmmConfig.from_values(SMALL_HMM_APR.get)
    day = date(2026, 3, 2)
    for passed, floor in ((True, day), (False, date(1970, 1, 1))):
        fact = {"split_part": "NEW", "metric_value": float(day.toordinal()), "passed": passed}
        cur = _ShortCursor({"1d": 5}, [fact])
        auditor._fetch_short_history(cur, ["NEW"], params)
        assert cur.floors == [datetime(floor.year, floor.month, floor.day, tzinfo=UTC)]


@pytest.mark.parametrize(("extra", "attempted"), [(0, 0), (1, 1)])
def test_the_threshold_is_the_kernels_own(extra, attempted):
    """The kernel lays out no segment on `needed` bars and one on `needed + 1`."""
    params = auditor.HmmConfig.from_values(SMALL_HMM_APR.get)
    n = _trend_spec().first_labelled_row(params, "1d") + extra
    rng = np.random.default_rng(0)
    close = 100.0 * np.exp(np.cumsum(rng.normal(0.0, 0.01, n)))
    (cell,) = _run_series(
        {
            "symbol": "X",
            "tf": "1d",
            "families": (auditor.FAMILY_TREND,),
            "points": [("base", params)],
            "close": close,
            "volume": rng.uniform(1e5, 2e5, n),
        }
    )
    assert cell["summary"]["attempted"] == attempted


def test_the_proven_start_read_is_the_writers():
    assert auditor._PROVEN_STARTS_SQL == backfill_feature_factory._PROVEN_STARTS_SQL


def test_a_name_that_stopped_short_of_the_newest_stored_row_is_not_short():
    params = auditor.HmmConfig.from_values(SMALL_HMM_APR.get)
    cur = _ShortCursor({"1d": 5}, newest="later")
    assert auditor._fetch_short_history(cur, ["NEW"], params) == {}


def test_the_logged_cell_carries_the_total_bar_count():
    params = auditor.HmmConfig.from_values(SMALL_HMM_APR.get)
    needed = _trend_spec().first_labelled_row(params, "1d")
    cur = _ShortCursor({"1d": 5}, total=1980)
    found = auditor._fetch_short_history(cur, ["NEW"], params)
    assert found == {"NEW": {"1d": f"5/{needed} (1980 total)"}}
