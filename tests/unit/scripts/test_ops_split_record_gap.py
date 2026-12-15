"""The finder's scan against a fake reference (todo 781): the effective date is the previous
session, the forward span is never read, and the check fails until the split is recorded."""

from __future__ import annotations

from contextlib import nullcontext
from datetime import UTC, date, datetime
from types import SimpleNamespace
from typing import Any

import pytest

from scripts.ops.bars import ops_split_record_gap as finder
from src.intelligence.bars.split_reconciliation import StringSpan, VendorSplit
from src.intelligence.bars.split_record_gap import APR_PREFIX

_APR = {
    APR_PREFIX + k: v
    for k, v in {
        "record_window_days": "45",
        "level_tol": "0.1",
        "visible_tol": "0.25",
        "max_gap_days": "7",
        "visible_max_gap_days": "60",
        "min_ratio": "1.5",
        "member_before_days": "62",
        "member_after_days": "397",
        "reverse_residual_ratio": "1.5",
    }.items()
} | {"alpha.validation.oos_start": "2025-12-24T05:15:00Z"}


def _split(day: date) -> VendorSplit:
    return VendorSplit(f"E{day}", day, 2.0, "CALM", "CALM", None, frozenset({"splits"}), ("raw1",))


class _Conn:
    def __init__(self, before: float = 14.31) -> None:
        self.asked: list[date] = []
        self.before = before
        self.sql: list[str] = []

    def cursor(self) -> Any:
        return nullcontext()

    def execute(self, sql: str, params: Any = None) -> Any:
        rows: list
        if "universe_membership" in sql:
            rows = [("CALM", date(2004, 12, 31))]
        else:
            self.asked.append(params["x"])
            self.sql.append(sql)
            rows = [(date(2004, 4, 23), self.before), (date(2004, 4, 26), 6.96)]
        return _R(rows)


class _R(list):
    def fetchall(self) -> list:
        return list(self)


def _reference(actions: list) -> SimpleNamespace:
    return SimpleNamespace(
        active=frozenset(),
        member_spans={"CALM": (StringSpan("CALM", "CALM", date(2003, 9, 10), None),)},
        chains={},
        list_dates={},
        splits=[_split(date(2004, 4, 26)), _split(date(2026, 3, 2))],
        actions=actions,
        scope=frozenset({"CALM"}),
        served_at={"raw1": datetime(2026, 11, 10, tzinfo=UTC)},
        apr={
            finder.audit.REL_TOL_KEY: "0.002",
            "infra.backfill.split_ratio_max_numerator": "50",
            "infra.backfill.split_ratio_max_denominator": "4",
            "infra.backfill.split_ratio_rel_tol": "0.002",
        },
    )


@pytest.fixture(autouse=True)
def _apr(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(finder, "read_apr", lambda cur, **kw: dict(_APR))


def test_an_unrecorded_split_fails_the_check_and_is_proposed(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(finder.audit, "load_reference", lambda conn: _reference([]))
    conn = _Conn()
    found = finder.scan(conn)
    assert [g.verdict for g in finder.unresolved(found)] == ["confirmed"]
    assert found.counts["forward_span_excluded"] == 1
    assert conn.asked == [date(2004, 4, 26)]  # the 2026 split's closes are never read
    (line,) = finder.proposed_rows(found, all_member_names=False)
    assert (line["effective_date"], line["factor"], line["action_type"]) == (
        "2004-04-23",
        2.0,
        "split",
    )
    assert line["tape"] == "level_step"


def test_a_recorded_split_passes(monkeypatch: pytest.MonkeyPatch):
    row = ("a", "CALM", "split", date(2004, 4, 23), 2.0, "massive_reference", False, True)
    monkeypatch.setattr(finder.audit, "load_reference", lambda conn: _reference([row]))
    assert finder.unresolved(finder.scan(_Conn(before=7.15))) == []  # re-derived
    # The row is written and canonical not yet re-derived: still failing, never proposed again.
    found = finder.scan(_Conn())
    assert [g.recorded for g in finder.unresolved(found)] == [True]
    assert finder.proposed_rows(found, all_member_names=False) == []


def test_a_visible_gap_no_member_session_reads_passes_and_is_counted(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr(finder.audit, "load_reference", lambda conn: _reference([]))
    monkeypatch.setattr(finder.gap, "touches_membership", lambda *args: False)
    found = finder.scan(_Conn())
    assert finder.unresolved(found) == []
    assert found.counts["visible_no_member_session"] == 1


def test_an_odd_ratio_is_proposed_only_when_witnessed(monkeypatch: pytest.MonkeyPatch):
    reference = _reference([])
    reference.splits = [
        VendorSplit(
            "E1", date(2004, 4, 26), 2.06, "CALM", "CALM", None, frozenset({"splits"}), ("raw1",)
        )
    ]
    monkeypatch.setattr(finder.audit, "load_reference", lambda conn: reference)
    monkeypatch.setattr(finder.writer, "witnessed_splits", lambda path: {})
    found = finder.scan(_Conn())
    assert [g.verdict for g in finder.unresolved(found)] == ["confirmed"]
    assert finder.proposed_rows(found, all_member_names=False) == []
    key = ("CALM", date(2004, 4, 26))
    monkeypatch.setattr(finder.writer, "witnessed_splits", lambda path: {key: 2.06})
    (line,) = finder.proposed_rows(found, all_member_names=False)
    assert (line["tape"], line["factor"]) == ("yahoo_witness", 2.06)


def test_the_writer_takes_an_odd_ratio_only_from_the_witnessed_list(tmp_path, monkeypatch):
    monkeypatch.setattr(finder.audit, "load_reference", lambda conn: _reference([]))
    found = finder.scan(_Conn())
    (line,) = finder.proposed_rows(found, all_member_names=False)
    path = tmp_path / "rows.csv"
    finder.audit.write_csv(
        path,
        [line | {"factor": 2.06, "tape": "yahoo_witness", "status": "proposed", "guard_skip": ""}],
        finder.audit.PROPOSED_COLUMNS,
    )
    rule = finder.audit.split_rule_from_apr(found.reference.apr)
    with pytest.raises(ValueError, match="not witnessed"):
        finder.writer.massive_rows(path, rule, {}, {})
    (row,) = finder.writer.massive_rows(path, rule, {}, {("CALM", date(2004, 4, 26)): 2.06})
    assert row["factor"] == 2.06


@pytest.mark.parametrize("claimed", [False, True])
def test_a_nearby_row_blocks_a_proposal_only_when_no_vendor_event_claims_it(
    monkeypatch: pytest.MonkeyPatch, claimed: bool
):
    row = ("a", "CALM", "split", date(2004, 5, 14), 3.0, "massive_reference", False, True)
    reference = _reference([row])
    if claimed:
        reference.splits.append(
            VendorSplit(
                "E2", date(2004, 5, 17), 3.0, "CALM", "CALM", None, frozenset({"splits"}), ("raw1",)
            )
        )
    monkeypatch.setattr(finder.audit, "load_reference", lambda conn: reference)
    found = finder.scan(_Conn())
    first, *_ = [g for g in found.gaps if g.match.vendor.execution_date == date(2004, 4, 26)]
    assert first.blocked_by_row is (not claimed)
    proposed = [r["execution_date"] for r in finder.proposed_rows(found, all_member_names=False)]
    assert ("2004-04-26" in proposed) is claimed


def test_the_operator_lists_are_disjoint_and_readable():
    witnessed = finder.writer.witnessed_splits(finder.writer.WITNESSED_SPLITS)
    disposed = finder.writer.operator_list(finder.DISPOSITIONS)
    spin_offs = finder.writer.operator_list(finder.writer.SPIN_OFF_EXCLUSIONS)
    assert not set(witnessed) & (set(disposed) | set(spin_offs))
    assert set(disposed.values()) == {
        "unwitnessed",
        "possible_spin_off",
        "identity_hole_unwitnessed",
        "member_split_unwitnessed_past_bound",
    }


@pytest.mark.parametrize("written", [True, False])
def test_a_reverse_split_near_its_factor_is_written_on_tape_and_vendor(
    tmp_path, monkeypatch: pytest.MonkeyPatch, written: bool
):
    """1:10 reverse against a close of 6.96 the day after: 0.84 is 1.2 off, 0.45 is 0.65."""
    reference = _reference([])
    reference.splits = [
        VendorSplit(
            "E1", date(2004, 4, 26), 0.1, "CALM", "CALM", None, frozenset({"splits"}), ("raw1",)
        )
    ]
    monkeypatch.setattr(finder.audit, "load_reference", lambda conn: reference)
    monkeypatch.setattr(finder.writer, "witnessed_splits", lambda path: {})
    # residual ln(before / 6.96 / 0.1)
    found = finder.scan(_Conn(before=0.84 if written else 0.45))
    lines = finder.proposed_rows(found, all_member_names=False)
    assert [r["tape"] for r in lines] == (["tape_vendor"] if written else [])
    if not written:
        return
    path = tmp_path / "rows.csv"
    finder.audit.write_csv(
        path, [lines[0] | {"status": "proposed", "guard_skip": ""}], finder.audit.PROPOSED_COLUMNS
    )
    rule = finder.audit.split_rule_from_apr(found.reference.apr)
    (row,) = finder.writer.massive_rows(path, rule, {}, {}, 1.5)
    assert row["factor"] == 0.1
    with pytest.raises(ValueError, match="is not"):
        finder.writer.massive_rows(path, rule, {}, {}, 1.05)


def test_a_voided_row_beside_a_visible_step_is_gated_and_never_proposed(
    monkeypatch: pytest.MonkeyPatch,
):
    row = ("a", "CALM", "void", date(2004, 4, 23), 1.0, "calendar_audit", False, True)
    monkeypatch.setattr(finder.audit, "load_reference", lambda conn: _reference([row]))
    found = finder.scan(_Conn())
    assert [g.blocked_by_row for g in finder.unresolved(found)] == [True]
    assert found.counts["row_beside_visible_step"] == 1
    assert finder.proposed_rows(found, all_member_names=False) == []
    assert finder.unresolved(finder.scan(_Conn(before=7.15))) == []  # no step, no gate


@pytest.mark.parametrize(
    ("timeframe", "zone"), [("1d", "AT TIME ZONE 'UTC'"), ("5m", "America/New_York")]
)
def test_the_check_reads_the_closes_of_its_timeframe(
    monkeypatch: pytest.MonkeyPatch, timeframe: str, zone: str
):
    """A 5m stamp after hours is the next UTC day: its session date is New York's."""
    row = ("a", "CALM", "split", date(2004, 4, 23), 2.0, "massive_reference", False, True)
    monkeypatch.setattr(finder.audit, "load_reference", lambda conn: _reference([row]))
    conn = _Conn()
    found = finder.scan(conn, timeframe=timeframe)
    assert [g.recorded for g in finder.unresolved(found)] == [True]
    assert f"timeframe = '{timeframe}'" in conn.sql[0]
    assert zone in conn.sql[0]
    assert "{" not in conn.sql[0]


class _SessionConn(_Conn):
    """An execution session with more than one 5m bar, in time order."""

    def __init__(self, before: float, opening: float, close: float) -> None:
        super().__init__(before)
        self.after = [(date(2004, 4, 26), opening), (date(2004, 4, 26), close)]

    def execute(self, sql: str, params: Any = None) -> Any:
        if "universe_membership" in sql:
            return super().execute(sql, params)
        return _R([(date(2004, 4, 23), self.before), *self.after])


@pytest.mark.parametrize(
    ("factor", "before", "opening", "close", "gated"),
    [
        # DRYS 2017-07-21: the split-day rally puts the open past reach, the close does not.
        (1 / 7, 0.43, 1.42, 2.14, True),
        # DDD 2013-02-25, already rescaled: an opening gap looks like the step, the close does not.
        (1.5, 37.93, 33.29, 34.51, False),
    ],
)
def test_the_5m_check_judges_the_execution_session_close_not_its_open(
    monkeypatch: pytest.MonkeyPatch,
    factor: float,
    before: float,
    opening: float,
    close: float,
    gated: bool,
):
    reference = _reference(
        [("a", "CALM", "split", date(2004, 4, 23), factor, "massive_reference", False, True)]
    )
    reference.splits = [
        VendorSplit(
            "E1", date(2004, 4, 26), factor, "CALM", "CALM", None, frozenset({"splits"}), ("raw1",)
        )
    ]
    monkeypatch.setattr(finder.audit, "load_reference", lambda conn: reference)
    monkeypatch.setattr(finder.writer, "witnessed_splits", lambda path: {})
    found = finder.scan(_SessionConn(before, opening, close), timeframe="5m")
    assert bool(finder.unresolved(found)) is gated


def test_rows_are_never_proposed_from_5m_closes():
    with pytest.raises(SystemExit):
        finder.main(["--timeframe", "5m"])
