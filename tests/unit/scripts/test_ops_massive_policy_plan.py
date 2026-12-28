"""The Massive switch plan builder without IBKR (todo 600 step 7): pure tests, no database."""

from __future__ import annotations

from datetime import date

import pytest

from scripts.ops.bars.ops_massive_policy_plan import (
    GapRow,
    LiveRow,
    build_forward_plan,
    build_plan,
    build_restore_plan,
    ibkr_rows,
    kept_off_massive,
    read_gap_list,
    read_snapshot,
    snapshot_rows,
    through_needed,
)
from scripts.ops.bars.ops_source_policy import parse_plan

_GAP = {"path": "data/ticker_entity_map/x/gap_list.csv", "sha256": "ab"}
_MANIFEST = {"path": "data/massive/manifest/manifest.jsonl", "sha256": "cd"}
_FP = {"through": "2026-11-10", "series": {"massive/sip_flat": {"rows": 1}}}
_END = date(2026, 11, 10)
_GAPS = [
    GapRow("AAL", "span", "before_first_event", date(2003, 9, 10), date(2013, 12, 9)),
    GapRow("A", "instrument", "event_chain_head_mismatch", None, None),
]


def _live():
    """Today's live 1d/5m shape: the IBKR default before 2016, Alpaca with the IBKR fallback after
    it, and one D-191-Q IBKR symbol row."""
    return [
        LiveRow("d-old", None, date(1990, 1, 1), date(2016, 1, 4), "ibkr", None, "seed", {}),
        LiveRow("d-new", None, date(2016, 1, 4), None, "alpaca", "ibkr", "seed", {}),
        LiveRow(
            "p-bhp", "BHP", date(2016, 1, 4), date(2022, 6, 2), "ibkr", None, "D-191-Q", {"c": 1}
        ),
    ]


def _plan(timeframe, live=None):
    plan = build_plan(
        timeframe=timeframe,
        live=live if live is not None else _live(),
        gaps=_GAPS,
        gap_list=_GAP,
        archive_end=_END,
        manifest=_MANIFEST,
    )
    if timeframe == "1d":
        plan["raw_fingerprint"] = _FP
    return plan


def _spans(plan):
    return [
        (r["valid_from"], r["valid_to"], r["primary"], r.get("fallback")) for r in plan["defaults"]
    ]


@pytest.mark.parametrize("timeframe", ["5m", "1d"])
def test_massive_serves_to_the_archive_end_then_alpaca_with_no_fallback(timeframe):
    plan = _plan(timeframe)
    parse_plan(plan)
    assert _spans(plan) == [
        ("1990-01-01", "2026-11-10", "massive", None),
        ("2026-11-10", None, "alpaca", None),
    ]
    assert plan["seam"] == "2026-11-10"
    assert plan["evidence"]["archive_end"] == "2026-11-10"


@pytest.mark.parametrize("timeframe", ["5m", "1d", "1m", "4h"])
def test_the_plan_leaves_no_ibkr_row_live(timeframe):
    plan = _plan(timeframe)
    assert ibkr_rows(plan) == []
    assert plan["keep_symbol_rows"] == []
    assert plan["retire_default_ids"] == ["d-new", "d-old"]
    assert [(r["policy_id"], r["disposition"]) for r in plan["retire_symbol_rows"]] == [
        ("p-bhp", "superseded_by_default")
    ]


@pytest.mark.parametrize("timeframe", ["5m", "1d"])
def test_gap_spans_keep_alpaca_from_2016_to_the_archive_end_and_are_gaps_before(timeframe):
    gaps = [
        *_GAPS,
        GapRow("LATE", "span", "before_first_event", date(2003, 9, 10), date(2019, 5, 1)),
        GapRow("LATE", "span", "ticker_claimed_by_other_security", date(2018, 1, 1), None),
        GapRow("BHP", "span", "x", date(2020, 1, 1), date(2021, 1, 1)),
    ]
    plan = build_plan(
        timeframe=timeframe,
        live=_live(),
        gaps=gaps,
        gap_list=_GAP,
        archive_end=_END,
        manifest=_MANIFEST,
    )
    rows = [
        (r["symbol"], r["valid_from"], r["valid_to"], r["primary"], r["fallback"])
        for r in plan["symbol_rows"]
    ]
    assert rows == [
        ("A", "2016-01-04", "2026-11-10", "alpaca", None),
        ("BHP", "2020-01-01", "2021-01-01", "alpaca", None),
        ("LATE", "2016-01-04", "2026-11-10", "alpaca", None),  # merged across its two spans
    ]  # AAL's span ends 2013: a gap, no row
    assert [(r["policy_id"], r["disposition"]) for r in plan["retire_symbol_rows"]] == [
        ("p-bhp", "replaced")
    ]
    if timeframe == "1d":
        plan["raw_fingerprint"] = _FP
        assert through_needed(plan) == _END
    parse_plan(plan)
    assert ibkr_rows(plan) == []


def test_1m_and_4h_get_no_gap_rows():
    assert _plan("1m")["symbol_rows"] == []


def test_ibkr_rows_finds_a_primary_or_a_fallback():
    plan = {
        "defaults": [{"primary": "alpaca", "fallback": "ibkr"}],
        "symbol_rows": [{"primary": "ibkr"}],
        "keep_symbol_rows": [],
    }
    assert len(ibkr_rows(plan)) == 2


@pytest.mark.parametrize("timeframe", ["1m", "4h"])
def test_1m_and_4h_get_one_massive_default_that_serves_nothing(timeframe):
    live = [LiveRow("d", None, date(1990, 1, 1), date(2026, 10, 15), "ibkr", None, "seed", {})]
    plan = _plan(timeframe, live)
    parse_plan(plan)
    assert _spans(plan) == [("1990-01-01", None, "massive", None)]
    assert plan["seam"] == "1990-01-01" and plan["retire_default_ids"] == ["d"]


def test_the_gap_list_is_pinned_in_the_evidence():
    plan = _plan("1d")
    assert plan["evidence"]["gap_list"] == _GAP
    assert "before 2003-09-10" in plan["evidence"]["coverage"]


def test_derived_timeframes_and_an_empty_policy_refuse():
    with pytest.raises(ValueError, match="no Massive switch plan"):
        _plan("15m")
    with pytest.raises(ValueError, match="no live default"):
        _plan("5m", live=[])


def test_read_gap_list_parses_both_scopes(tmp_path):
    path = tmp_path / "gap_list.csv"
    path.write_text(
        "symbol,scope,reason,valid_from,valid_to,detail\n"
        'A,instrument,event_chain_head_mismatch,,,"{}"\n'
        'AAL,span,before_first_event,2003-09-10,2013-12-09,"{}"\n'
    )
    assert read_gap_list(path) == [
        GapRow("A", "instrument", "event_chain_head_mismatch", None, None),
        GapRow("AAL", "span", "before_first_event", date(2003, 9, 10), date(2013, 12, 9)),
    ]


# --- the reverse plan (rollback; review 2026-11-11, finding 2) ---------------------------------


def _switched_live(plan):
    """The live policy after the switch apply, with new ids."""
    return [
        LiveRow(
            f"s-d{i}",
            None,
            date.fromisoformat(d["valid_from"]),
            date.fromisoformat(d["valid_to"]) if d["valid_to"] else None,
            d["primary"],
            d.get("fallback"),
            "switch",
            {},
        )
        for i, d in enumerate(plan["defaults"])
    ]


def test_restore_puts_the_pre_switch_policy_back_and_round_trips_the_snapshot():
    before = _live()
    snapshot = read_snapshot(snapshot_rows(before))
    assert snapshot == before
    live = _switched_live(_plan("1d"))  # the switch retired BHP's row
    plan = build_restore_plan(timeframe="1d", snapshot=snapshot, live=live, source="snap.json")
    plan["raw_fingerprint"] = _FP
    parse_plan(plan)
    assert _spans(plan) == [
        ("1990-01-01", "2016-01-04", "ibkr", None),
        ("2016-01-04", None, "alpaca", "ibkr"),
    ]
    assert plan["seam"] == "2016-01-04"
    assert plan["retire_default_ids"] == ["s-d0", "s-d1"]
    assert plan["symbol_rows"] == [
        {
            "symbol": "BHP",
            "valid_from": "2016-01-04",
            "valid_to": "2022-06-02",
            "primary": "ibkr",
            "fallback": None,
            "evidence": {"c": 1, "restored_from": "p-bhp"},
        }
    ]
    assert plan["retire_symbol_rows"] == [] and plan["keep_symbol_rows"] == []


def test_restore_refuses_a_snapshot_without_an_open_default():
    closed = [LiveRow("d", None, date(1990, 1, 1), date(2016, 1, 4), "ibkr", None, "x", {})]
    with pytest.raises(ValueError, match="open-ended default"):
        build_restore_plan(timeframe="5m", snapshot=closed, live=_live(), source="s")


def test_forward_plan_makes_massive_the_default_and_keeps_every_symbol_row():
    end = date(2026, 11, 16)
    live = [
        LiveRow("d1", None, date(1990, 1, 1), end, "massive", None, "seam", {}),
        LiveRow("d2", None, end, None, "alpaca", None, "seam", {}),
        LiveRow("s1", "AAA", date(2016, 1, 4), end, "alpaca", None, "gap", {}),
        LiveRow("s2", "BBB", date(2020, 1, 2), None, "alpaca", None, "ruled", {}),
    ]
    plan = build_forward_plan(live=live, archive_end=end)
    plan["raw_fingerprint"] = {"through": end.isoformat(), "series": {"massive/sip_flat": {}}}
    parsed = parse_plan(plan)  # the writer's own validation
    assert [(d["valid_from"], d["valid_to"], d["primary_source"]) for d in parsed.defaults] == [
        (date(1990, 1, 1), None, "massive")
    ]
    assert parsed.retire_default_ids == ("d1", "d2")
    assert parsed.retire_symbol_rows == () and parsed.symbol_rows == ()
    assert [k["policy_id"] for k in parsed.keep_symbol_rows] == ["s1", "s2"]
    assert all(k["reason"] for k in parsed.keep_symbol_rows)
    assert [r.symbol for r in kept_off_massive(live, end)] == ["BBB"]


def test_forward_plan_cites_the_ruling_in_force_in_its_reason_and_evidence():
    end = date(2026, 11, 16)
    live = [
        LiveRow("d1", None, date(1990, 1, 1), end, "massive", None, "seam", {}),
        LiveRow("d2", None, end, None, "alpaca", None, "seam", {}),
    ]
    plan = build_forward_plan(live=live, archive_end=end)
    assert plan["reason"] == (
        "1d forward feed: Massive primary, Alpaca where Massive does not serve "
        "(todo 650 T5; owner 2026-12-25, superseding 2026-12-23)"
    )
    assert plan["evidence"]["ruling"] == (
        "owner 2026-12-25, relayed: use both feeds; supersedes owner 2026-12-23: "
        "Massive only for now (todo 650)"
    )


def test_forward_plan_refuses_a_live_ibkr_symbol_row():
    live = [
        LiveRow("d1", None, date(1990, 1, 1), date(2026, 11, 16), "massive", None, "x", {}),
        LiveRow("d2", None, date(2026, 11, 16), None, "alpaca", None, "x", {}),
        LiveRow("s1", "AAA", date(2016, 1, 4), None, "ibkr", None, "x", {}),
    ]
    with pytest.raises(ValueError, match="IBKR"):
        build_forward_plan(live=live, archive_end=date(2026, 11, 16))


def test_forward_plan_refuses_defaults_that_would_change_history():
    live = [LiveRow("d1", None, date(1990, 1, 1), None, "alpaca", None, "x", {})]
    with pytest.raises(ValueError, match="live defaults"):
        build_forward_plan(live=live, archive_end=date(2026, 11, 16))
