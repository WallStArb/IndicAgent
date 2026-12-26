"""The split gap CSV to --apply-massive rows (todo 650 T5): pure, no database or network."""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest

from scripts.ops.bars import ops_massive_split_rows as mod
from scripts.ops.bars.ops_split_calendar_audit import massive_rows
from src.intelligence.bars.corporate_actions import SplitRatioRule
from src.intelligence.bars.split_reconciliation import VendorSplit
from src.intelligence.bars.split_record_gap import GapParams

_DAY = date(2026, 11, 19)
_PARAMS = GapParams(45, 0.1, 0.25, 7, 60, 1.5, 62, 397, 1.5)  # live APR values
_RULE = SplitRatioRule(max_numerator=50, max_denominator=50, rel_tol=1e-6)
_SERVED = {"page": datetime(2026, 11, 20, tzinfo=UTC)}


def _row(symbol: str, factor: float, status: str = "unrecorded_split") -> dict[str, str]:
    return {
        "symbol": symbol,
        "ticker": symbol,
        "execution_date": _DAY.isoformat(),
        "factor": str(factor),
        "adjustment_type": "forward_split",
        "active": "True",
        "status": status,
        "recorded_date": "",
    }


def _split(ticker: str, factor: float) -> VendorSplit:
    return VendorSplit(ticker, _DAY, factor, None, ticker, None, frozenset({"v3"}), ("page",))


def _build(rows, closes, witnessed=None):
    return mod.build(
        rows,
        [_split(r["ticker"], float(r["factor"])) for r in rows if r["symbol"] != "NOPAGE"],
        _SERVED,
        closes,
        params=_PARAMS,
        rule=_RULE,
        witnessed=witnessed or {},
    )


def _tape(before: float, after: float):
    return lambda ticker, day: ((date(2026, 11, 18), before), (day, after))


def test_a_confirmed_split_passes_the_writers_own_checks(tmp_path):
    proposed, blocked = _build([_row("AAA", 2.0)], _tape(100.0, 50.0))
    assert not blocked
    path = tmp_path / "proposed.csv"
    mod.audit.write_csv(path, proposed, mod.audit.PROPOSED_COLUMNS)
    [row] = massive_rows(path, _RULE, excluded=(), witnessed={})
    assert (row["effective_date"], row["factor"]) == (date(2026, 11, 18), 2.0)


def test_every_refusal_is_listed_with_its_reason():
    rows = [
        _row("NOPAGE", 2.0),
        _row("ODD", 1.73),
        _row("FLAT", 2.0),
        _row("MIS", 2.0, "misdated_split"),
    ]
    tapes = {"ODD": (173.0, 100.0), "FLAT": (100.0, 100.0)}
    _, blocked = _build(rows, lambda t, d: _tape(*tapes[t])(t, d))
    assert {r["symbol"]: r["reason"] for r in blocked} == {
        "NOPAGE": "no_stored_reference_page",
        "ODD": "needs_witnessed_entry",
        "FLAT": "tape_no_step",
    }


def test_no_bar_and_unread_tape_block():
    assert _build([_row("AAA", 2.0)], lambda t, d: (None, None))[1][0]["reason"] == "no_bar"
    assert _build([_row("AAA", 2.0)], None)[1][0]["reason"] == "tape_not_read"


def test_a_witnessed_odd_ratio_is_proposed_at_the_vendor_factor():
    proposed, _ = _build([_row("ODD", 1.73)], _tape(173.0, 100.0), {("ODD", _DAY): 1.73})
    assert (proposed[0]["tape"], proposed[0]["factor"]) == ("yahoo_witness", 1.73)


def test_a_witnessed_ratio_under_the_level_tests_minimum_stays_blocked():
    _, blocked = _build([_row("SD", 1.05)], _tape(105.0, 100.0), {("SD", _DAY): 1.05})
    assert blocked[0]["reason"] == "tape_small_ratio"


def test_an_announcement_is_blocked_before_any_close_is_read():
    def closes(ticker, day):
        raise AssertionError("a forward close was read for an announced split")

    proposed, blocked = mod.build(
        [_row("AAA", 2.0)],
        [_split("AAA", 2.0)],
        {"page": datetime(2026, 11, 10, 21, tzinfo=UTC)},
        closes,
        params=_PARAMS,
        rule=_RULE,
        witnessed={},
    )
    assert not proposed
    assert blocked[0]["reason"] == "announced"


def test_a_split_row_near_the_execution_date_blocks():
    proposed, blocked = mod.build(
        [_row("AAA", 2.0)],
        [_split("AAA", 2.0)],
        _SERVED,
        _tape(100.0, 50.0),
        params=_PARAMS,
        rule=_RULE,
        witnessed={},
        recorded={"AAA": [date(2026, 10, 20)]},
    )
    assert not proposed
    assert blocked[0]["reason"] == "recorded_nearby"


def test_an_issuer_declared_small_ratio_is_proposed_without_reading_a_close(tmp_path):
    """CBSH 1.05 (lead ruling 2026-12-26): the tape cannot confirm so small a step, so the
    issuer's declaration is the witness and is stored with the row."""

    def closes(ticker, day):
        raise AssertionError("an issuer-witnessed split reads no close")

    proposed, blocked = mod.build(
        [_row("SD", 1.05)],
        [_split("SD", 1.05)],
        _SERVED,
        closes,
        params=_PARAMS,
        rule=_RULE,
        witnessed={("SD", _DAY): 1.05},
        issuer={("SD", _DAY)},
    )
    assert not blocked
    path = tmp_path / "proposed.csv"
    mod.audit.write_csv(path, proposed, mod.audit.PROPOSED_COLUMNS)
    [row] = massive_rows(
        path,
        _RULE,
        excluded=(),
        witnessed={("SD", _DAY): 1.05},
        issuer={("SD", _DAY): "url"},
        min_ratio=_PARAMS.min_ratio,
    )
    assert (row["effective_date"], row["factor"]) == (date(2026, 11, 18), 1.05)
    assert row["detail"]["witness_evidence"] == "url"
    assert row["detail"]["tape_level_step"] is None
    with pytest.raises(ValueError, match="no issuer declaration"):
        massive_rows(path, _RULE, excluded=(), witnessed={("SD", _DAY): 1.05}, issuer={})


def test_the_committed_witnessed_list_holds_cbsh_as_an_issuer_declaration():
    key = ("CBSH", date(2026, 12, 1))
    assert mod.writer.witnessed_splits(mod.writer.WITNESSED_SPLITS)[key] == 1.05
    assert (
        "investor.commercebank.com"
        in mod.writer.issuer_declarations(mod.writer.WITNESSED_SPLITS)[key]
    )

    with pytest.raises(ValueError, match="the tape can see"):
        massive_rows(
            path,
            _RULE,
            excluded=(),
            witnessed={("SD", _DAY): 1.05},
            issuer={("SD", _DAY): "url"},
            min_ratio=1.01,
        )
