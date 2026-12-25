"""The split gap CSV to --apply-massive rows (todo 650 T5): pure, no database or network."""

from __future__ import annotations

from datetime import UTC, date, datetime

from scripts.ops.bars import ops_massive_split_rows as mod
from scripts.ops.bars.ops_split_calendar_audit import massive_rows
from src.intelligence.bars.corporate_actions import SplitRatioRule
from src.intelligence.bars.split_reconciliation import VendorSplit
from src.intelligence.bars.split_record_gap import GapParams

_DAY = date(2026, 11, 19)
_PARAMS = GapParams(10, 0.05, 0.2, 7, 14, 1.04, 400, 30, 1.5)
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
        _row("ODD", 1.048),
        _row("FLAT", 2.0),
        _row("MIS", 2.0, "misdated_split"),
    ]
    tapes = {"ODD": (104.8, 100.0), "FLAT": (100.0, 100.0)}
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
    proposed, _ = _build([_row("ODD", 1.048)], _tape(104.8, 100.0), {("ODD", _DAY): 1.048})
    assert (proposed[0]["tape"], proposed[0]["factor"]) == ("yahoo_witness", 1.048)
