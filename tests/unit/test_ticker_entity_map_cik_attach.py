"""``--attach-cik`` (todo 650, R2): which names get a CIK, and that a different listing CIK flags."""

from datetime import date

from scripts.ops.bars import ops_massive_identity_check as ic
from services.ticker_entity_map_writer import plan_cik_attach

SERVED = date(2026, 11, 10)
SINCE = date(2020, 1, 1)


def _answer(cik: str | None, ticker: str) -> dict:
    return {"cik": cik, "ticker": ticker, "served": SERVED, "reference_raw_id": "r1"}


def test_attaches_from_the_overview_answer():
    rows, skipped = plan_cik_attach(
        ["ACGL"], [("ACGL", "ACGL", SINCE)], [], {"ACGL": _answer("947484", "ACGL")}
    )
    assert rows == [("ACGL", "0000947484:ACGL", SERVED, "r1")]
    assert skipped == {}


def test_names_without_usable_evidence_are_skipped_with_a_reason():
    spans = [(s, t, SINCE) for s, t in ("AA", "BB", "CC", "DD", ("D", "D2"), "EE")]
    answers = {
        "B": _answer(None, "B"),
        "C": _answer("1", "OTHER"),
        "D": _answer("2", "D"),
        "E": _answer("3", "E"),
    }
    rows, skipped = plan_cik_attach(list("ABCDE"), spans, [("E", "0000000009:E")], answers)
    assert rows == []
    assert set(skipped) == set("ABCDE")


def test_an_answer_older_than_the_span_is_not_attached():
    rows, skipped = plan_cik_attach(
        ["X"], [("X", "X", date(2026, 11, 11))], [], {"X": _answer("5", "X")}
    )
    assert rows == []
    assert "predates the span" in skipped["X"]


def test_a_value_another_name_holds_is_not_attached():
    rows, skipped = plan_cik_attach(
        ["X"], [("X", "X", SINCE)], [("Y", "0000000005:X")], {"X": _answer("5", "X")}
    )
    assert rows == []
    assert "another name" in skipped["X"]


def test_a_listing_with_a_different_cik_still_flags_the_name():
    rows, _ = plan_cik_attach(
        ["ACGL"], [("ACGL", "ACGL", SINCE)], [], {"ACGL": _answer("947484", "ACGL")}
    )
    ids = {"ACGL": {"cik_ticker": {rows[0][1]}}}
    same = {"ACGL": {"cik": "0000947484"}}
    other = {"ACGL": {"cik": "0000000001"}}
    assert ic.doubtful([("ACGL", "ACGL")], ids, same, {}, {}) == {}
    assert "ACGL" in ic.doubtful([("ACGL", "ACGL")], ids, other, {}, {})
    assert ic.unlisted([("ACGL", "ACGL")], same, ids, {}) == {}
