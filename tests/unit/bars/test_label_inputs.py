"""Unit tests for the D0 label-input read helper (plan 185-16, D-07).

The helper is a read-only asyncpg loader: one parameterized query per label
input, rows mapped into LabelInputs. A fake connection records every fetch so
the tests pin the SQL shape (ANY($1) array parameters, never inlined symbol
lists) and the row mapping without a database.
"""

from __future__ import annotations

import inspect
import re
from datetime import UTC, date, datetime

from src.intelligence.bars.label_inputs import LabelInputs, load_label_inputs
from tests.unit._migration_catalog import migration_files, strip_sql_comments


class FakeConn:
    """Records (sql, args) per fetch and returns queued row lists in order."""

    def __init__(self, results: list[list[tuple]]) -> None:
        self._results = list(results)
        self.calls: list[tuple[str, tuple]] = []
        self.codec_calls: list[str] = []

    async def set_type_codec(self, name: str, **kwargs) -> None:
        self.codec_calls.append(name)

    async def fetch(self, sql: str, *args) -> list[tuple]:
        self.calls.append((sql, args))
        return self._results.pop(0)


async def _run(results: list[list[tuple]]) -> tuple[LabelInputs, FakeConn]:
    conn = FakeConn(results)
    inputs = await load_label_inputs(
        conn,
        symbols=["AMD", "PEP", "SPY"],
        tf="1d",
        start=datetime(2006, 1, 1, tzinfo=UTC),
        end=datetime(2007, 1, 1, tzinfo=UTC),
    )
    return inputs, conn


async def test_load_label_inputs_maps_rows_and_uses_array_parameters() -> None:
    inputs, conn = await _run(
        [
            [("AMD", date(2015, 10, 1)), ("PEP", date(2017, 1, 1))],  # moved
            [("AMD", 1234567890), ("SPY", 987654321)],  # quarantine keys
            [("AMD", "ISLAND"), ("SPY", "ARCA")],  # exchange of
            [("d2-v1",), ("tradier-v1",)],  # d2 rule versions (lineage)
            [(datetime(2026, 10, 6, 9, 0, tzinfo=UTC),)],  # policy as of
            [(datetime(2026, 10, 7, 12, 40, tzinfo=UTC),)],  # verdict as of
            [("AMD", date(2007, 1, 1), date(2026, 9, 30))],  # dividend coverage
        ]
    )

    assert inputs.moved_symbols == frozenset({"AMD", "PEP"})
    assert inputs.move_dates == {"AMD": date(2015, 10, 1), "PEP": date(2017, 1, 1)}
    assert inputs.quarantine_keys == frozenset({("AMD", 1234567890), ("SPY", 987654321)})
    assert inputs.exchange_of == {"AMD": "ISLAND", "SPY": "ARCA"}
    assert inputs.d2_rule_version == "d2-v1,tradier-v1"
    assert inputs.policy_as_of == datetime(2026, 10, 6, 9, 0, tzinfo=UTC)
    assert inputs.verdict_as_of == datetime(2026, 10, 7, 12, 40, tzinfo=UTC)
    assert inputs.dividend_coverage == {"AMD": (date(2007, 1, 1), date(2026, 9, 30))}

    # Seven queries, every symbol list bound as an array parameter.
    assert len(conn.calls) == 7
    by_marker = {
        marker: (sql, args)
        for sql, args in conn.calls
        for marker in (
            "ohlcv_venue_head",
            "bar_quality_flag",
            "ohlcv_request",
            "bar_content_digest",
            "bar_source_policy",
            "integrity_monitor",
            "dividend_event_coverage",
        )
        if marker in sql
    }
    assert set(by_marker) == {
        "ohlcv_venue_head",
        "bar_quality_flag",
        "ohlcv_request",
        "bar_content_digest",
        "bar_source_policy",
        "integrity_monitor",
        "dividend_event_coverage",
    }
    for marker in (
        "ohlcv_venue_head",
        "bar_quality_flag",
        "ohlcv_request",
        "bar_content_digest",
        "bar_source_policy",
        "dividend_event_coverage",
    ):
        sql, args = by_marker[marker]
        assert "ANY($1)" in sql or "ANY($4)" in sql, f"{marker} must bind symbols as an array"
        assert "AMD" in args[0] or "AMD" in args[-1], f"{marker} must receive the symbol list"

    sql, args = by_marker["bar_quality_flag"]
    assert "quarantine" in sql
    assert args[0] == "1d"
    assert args[1] == datetime(2006, 1, 1, tzinfo=UTC)
    assert args[2] == datetime(2007, 1, 1, tzinfo=UTC)
    assert "AMD" in args[3]

    # The rule versions are the lineage view's digest lateral over the raw 1d table (todo 701),
    # span-bound, symbols as an array; the view itself is not read.
    sql, args = by_marker["bar_content_digest"]
    assert "canonical_bar_lineage" not in sql  # the shape is pinned by the contract test below
    assert "SELECT DISTINCT d.rule_version" in sql
    assert "bar_derivation_batch" not in sql
    assert "AMD" in args[0]
    assert args[1] == datetime(2006, 1, 1, tzinfo=UTC)
    assert args[2] == datetime(2007, 1, 1, tzinfo=UTC)

    # Policy: symbol rows plus the timeframe default, overlapping the span.
    sql, args = by_marker["bar_source_policy"]
    assert "max(greatest(recorded_at, closed_at, retired_at))" in sql.lower().replace("MAX", "max")
    assert "symbol IS NULL" in sql
    assert args == (["AMD", "PEP", "SPY"], "1d", date(2006, 1, 1), date(2007, 1, 1))

    # Verdicts: bar_integrity rows for the SYM|tf subjects.
    sql, args = by_marker["integrity_monitor"]
    assert "monitor_type = 'bar_integrity'" in sql
    assert args == (["AMD|1d", "PEP|1d", "SPY|1d"],)

    # Bare connections get the jsonb codecs registered (contract).
    assert conn.codec_calls == ["jsonb", "json"]


async def test_no_lineage_policy_or_verdict_yields_none() -> None:
    inputs, _ = await _run(
        [
            [],  # moved
            [],  # quarantine
            [],  # exchange
            [],  # no 1d bar in the span: None, never a guess
            [(None,)],  # max() over no rows is one NULL row
            [(None,)],
            [],  # dividends
        ]
    )
    assert inputs.d2_rule_version is None
    assert inputs.policy_as_of is None
    assert inputs.verdict_as_of is None
    assert inputs.moved_symbols == frozenset()
    assert inputs.quarantine_keys == frozenset()
    assert inputs.exchange_of == {}
    assert inputs.dividend_coverage == {}


async def test_one_rule_yields_that_rule_and_rules_are_sorted() -> None:
    inputs, _ = await _run([[], [], [], [("tradier-v1",), ("d2-v1",)], [(None,)], [(None,)], []])
    assert inputs.d2_rule_version == "d2-v1,tradier-v1"
    inputs, _ = await _run([[], [], [], [("d2-v2",)], [(None,)], [(None,)], []])
    assert inputs.d2_rule_version == "d2-v2"


async def test_a_bar_with_no_covering_digest_is_recorded_not_dropped() -> None:
    """Todo 701: the read yields NULL for a bar no digest covers; the pin records it as
    no_digest beside the rules (a disclosed limitation, D-04), never a silently complete set."""
    inputs, _ = await _run([[], [], [], [("d2-v6",), (None,)], [(None,)], [(None,)], []])
    assert inputs.d2_rule_version == "d2-v6,no_digest"
    inputs, _ = await _run([[], [], [], [(None,)], [(None,)], [(None,)], []])
    assert inputs.d2_rule_version == "no_digest"  # bars, none lineaged: not the no-bar None
    inputs, _ = await _run(
        [[], [], [], [("tradier-v1",), (None,), ("d2-v1",)], [(None,)], [(None,)], []]
    )
    assert inputs.d2_rule_version == "d2-v1,no_digest,tradier-v1"


async def test_non_daily_timeframe_keeps_the_grid_rule_read() -> None:
    conn = FakeConn([[], [], [], [("grid-v3",)], [(None,)], [(None,)], []])
    inputs = await load_label_inputs(
        conn,
        symbols=["AMD"],
        tf="5m",
        start=datetime(2006, 1, 1, tzinfo=UTC),
        end=datetime(2007, 1, 1, tzinfo=UTC),
    )
    assert inputs.d2_rule_version == "grid-v3"
    assert "bar_derivation_batch" in conn.calls[3][0]
    assert conn.calls[5][1] == (["AMD|5m"],)


def test_module_has_no_research_imports() -> None:
    """D-07 boundary: the read helper never reaches into the research layer."""
    from src.intelligence.bars import label_inputs

    assert "src.intelligence.research" not in inspect.getsource(label_inputs)


_VIEW_DDL = re.compile(
    r"\b(?P<op>CREATE (?:OR REPLACE )?VIEW|DROP VIEW(?: IF EXISTS)?) (?:public\.)?canonical_bar_lineage\b",
    re.IGNORECASE,
)


def _collapse_parens(text: str) -> str:
    """Each parenthesised group as `_`, innermost first, so only the outer query's clauses stay."""
    while (collapsed := re.sub(r"\([^()]*\)", "_", text)) != text:
        text = collapsed
    return text


def test_the_rule_version_read_is_the_lineage_views_own_digest_lateral() -> None:
    """Todo 701: the read returns exactly the view's DISTINCT rule_version set. In the view's
    latest definition every 1d bar of market_data_ohlcv reaches the digest lateral: the other
    outer joins are LEFT joins and one CROSS JOIN LATERAL aggregate (one row per bar). The read
    carries the same base, filter and lateral. A later migration that redefines or drops the view,
    changes the lateral or base, or adds a join that can drop bars fails here."""
    from src.intelligence.bars.label_inputs import _D2_LINEAGE_SQL

    view, name = None, None
    for path in migration_files():
        flat = re.sub(r"\s+", " ", strip_sql_comments(path.read_text()))
        for match in _VIEW_DDL.finditer(flat):
            created = match.group("op").upper().startswith("CREATE")
            view = (
                re.split(r"\sAS\s", flat[match.end() :], maxsplit=1, flags=re.I)[1].split(";")[0]
                if created
                else None
            )
            name = path.name
    assert view is not None, f"canonical_bar_lineage is dropped and not recreated ({name})"
    read = re.sub(r"\s+", " ", _D2_LINEAGE_SQL)
    lateral = read[
        read.index("FROM bar_content_digest c") : read.index(") d ON true") + len(") d ON true")
    ]
    assert lateral in view, name
    outer = _collapse_parens(view)
    assert view.lstrip().startswith(
        'SELECT m.symbol, m.timeframe, m."timestamp", d.rule_version,'
    ), name
    joins = [
        j.upper().strip()
        for j in re.findall(
            r"\b(?:LEFT JOIN LATERAL|CROSS JOIN LATERAL|LEFT JOIN|[A-Z]* ?JOIN)\b", outer, re.I
        )
    ]
    assert joins == ["LEFT JOIN", "CROSS JOIN LATERAL", "LEFT JOIN", "LEFT JOIN LATERAL"], (
        name,
        joins,
    )
    assert "," not in outer.split(" FROM ", 1)[1], name  # no comma join can drop bars
    assert re.search(r"FROM market_data_ohlcv m LEFT JOIN", outer), name
    assert outer.rstrip().endswith("WHERE m.timeframe = '1d'"), name
    scale = view[view.index("CROSS JOIN LATERAL (") :].split(") s ", 1)[0]
    assert "split_factor_product(" in scale and not re.search(
        r"\b(GROUP BY|HAVING|LIMIT|OFFSET|FETCH)\b", scale, re.I
    ), name
    assert "FROM market_data_ohlcv m" in read and "m.timeframe = '1d'" in read
