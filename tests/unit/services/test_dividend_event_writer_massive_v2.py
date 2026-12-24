"""The writer's explicit v2 path: identity evidence, planning, dry run and per-symbol write."""

from __future__ import annotations

import asyncio
import json
from datetime import date

import pytest

import services.dividend_event_writer as w
from src.intelligence.bars import massive_dividends_v2 as md
from tests.unit.services.test_dividend_event_writer_massive import DAYS, _Conn, _Pool

CS_ALL = frozenset(md.Group("CS", e, s) for e in md.ERAS for s in md.STATES)


class _V2Conn(_Conn):
    async def fetch(self, sql, *args):
        if "WITH overview" in sql:
            return [
                {"symbol": "ACME", "span_cik": "1", "overview_cik": None, "list_date": "2000-01-03"}
            ]
        if "FROM security_type" in sql:
            return [{"symbol": "ACME", "security_type": "CS"}]
        if "WITH page" in sql:
            assert args[0] == ["ACME"]
            # paid in 2015 with no listed event: unknown from the filing date
            return [{"cik": "1", "period_end": date(2015, 12, 31), "filed_on": date(2016, 2, 1)}]
        return await super().fetch(sql, *args)


def _writer(dry_run, claimed=CS_ALL):
    return w.MassiveDividendWriter("postgresql://unused", [], dry_run, "v2", claimed)


def test_the_v2_dry_run_writes_nothing_and_names_its_rule(capsys):
    conn = _V2Conn()
    asyncio.run(_writer(True, frozenset()).execute(_Pool(conn)))
    summary = json.loads(capsys.readouterr().out)
    assert conn.writes == [] and summary["rule_id"] == md.RULE_ID
    assert summary["events"] == len(DAYS) and summary["claimed_groups"] == 0
    assert summary["member_months_covered"] == 0  # no group passed: no zero is claimed


def test_the_v2_write_keeps_the_source_and_stores_the_new_rule_and_reasons():
    conn = _V2Conn()
    asyncio.run(_writer(False).execute(_Pool(conn)))
    events = next(rows for sql, rows in conn.writes if "INSERT INTO dividend_events" in sql)
    assert {e[2] for e in events} == {"massive"} and md.RULE_ID in events[0][5]
    claim = next(a for sql, a in conn.writes if "INSERT INTO dividend_event_coverage (" in sql)
    assert claim[1:4] == ("massive", date(2003, 9, 10), date(2026, 11, 10))
    assert claim[-1] == md.RULE_ID
    gaps = next(
        rows for sql, rows in conn.writes if "INSERT INTO dividend_event_coverage_gap" in sql
    )
    assert gaps[-1][2] == date(2016, 2, 1) and md.GAP_VETO in gaps[-1][4]


def test_v2_refuses_a_stored_event_with_another_amount():
    conn = _V2Conn(stored={DAYS[0]: 0.123})
    with pytest.raises(RuntimeError, match="delete the old rows first"):
        asyncio.run(_writer(False).execute(_Pool(conn)))


def test_a_name_massive_lists_nothing_for_is_planned():
    spans = [md.TickerSpan("t", "QUIET", "QUIET", date(2010, 1, 4), None)]
    index = md.CompanyIndex(
        spans, [md.SymbolIdentity("QUIET", frozenset(), "CS", None)], date(2020, 1, 2)
    )
    args = (md.Collapsed(), index, {}, {"QUIET"}, {}, date(2020, 1, 2))
    loads, _ = w.plan_massive_v2_loads(*args, CS_ALL)
    assert [(x.symbol, x.events) for x in loads] == [("QUIET", [])]
    assert w.plan_massive_v2_loads(*args, frozenset())[0] == []


def test_the_span_evidence_beats_the_overview_and_the_earliest_listing_stands():
    rows = [
        {"symbol": "A", "span_cik": "1", "overview_cik": "2", "list_date": "2010-01-04"},
        {"symbol": "A", "span_cik": None, "overview_cik": "3", "list_date": "2004-01-05"},
        {"symbol": "B", "span_cik": None, "overview_cik": "4", "list_date": None},
    ]
    a, b = w.company_identities(rows, {"A": "CS"})
    assert (a.ciks, a.security_type, a.listed_on) == (frozenset({"1"}), "CS", date(2004, 1, 5))
    assert (b.ciks, b.security_type, b.listed_on) == (frozenset({"4"}), None, None)


@pytest.mark.parametrize(
    "argv",
    [
        ["--massive-rule", "v2"],
        ["--sources", "massive", "--massive-rule", "v2"],  # a write names its groups
        ["--sources", "massive", "--claimed-groups", "x.json"],
    ],
)
def test_v2_must_be_asked_for_in_full(monkeypatch, argv):
    monkeypatch.setattr("sys.argv", ["writer", *argv])
    with pytest.raises(SystemExit):
        w.main()


def test_the_default_rule_is_v1_and_the_groups_file_is_strict(tmp_path):
    writer = w.MassiveDividendWriter("postgresql://unused", [], True)
    assert not writer._v2 and "coverage-v1" in writer.compute_version
    path = tmp_path / "groups.json"
    path.write_text('["CS|2013-2025|after_event"]')
    assert w.read_claimed_groups(path) == {md.Group("CS", "2013-2025", "after_event")}
    path.write_text('["CS|2013-2030|after_event"]')
    with pytest.raises(ValueError):
        w.read_claimed_groups(path)


def test_an_old_claim_with_no_known_day_is_listed_then_removed_only_when_asked(capsys):
    conn = _V2Conn(claims=("ACME", "GONE"))
    asyncio.run(_writer(True).execute(_Pool(conn)))
    assert json.loads(capsys.readouterr().out)["claims_to_remove_symbols"] == ["GONE"]
    with pytest.raises(RuntimeError, match="nothing written"):
        asyncio.run(_writer(False).execute(_Pool(conn)))
    assert conn.writes == []
    writer = w.MassiveDividendWriter("postgresql://unused", [], False, "v2", CS_ALL, True)
    asyncio.run(writer.execute(_Pool(conn)))
    sql, args = conn.writes[0]
    assert sql.startswith("DELETE FROM dividend_event_coverage ") and args == (["GONE"],)
