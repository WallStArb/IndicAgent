"""Data adjacency diff: what a source could serve versus what we hold (todo 603, rung 0).

The register doc `docs/reference/data-adjacency-register.md` holds the same rows with the
availability-time, history-start and retrieval-cost columns; SERVED_FIELDS below is the
machine-readable half. The two must move together: tests/unit/test_ops_adjacency_diff.py
asserts every field here appears in a register table row, and every column target names a
known storage table.

A field is held at one of three depths: typed columns (`targets`, checked against
information_schema), as-served JSON in `reference_raw` (`raw`, Massive endpoint names checked
against the endpoints present), or as-served files on disk only (`disk`, which this script cannot
see; the register doc records the evidence). A field with none of the three is the scouting list.

Read-only: SELECTs against information_schema and `reference_raw` on a session set
`default_transaction_read_only = on`. Nothing is written; the report goes to stdout.

Run: .venv/bin/python scripts/ops/ops_adjacency_diff.py
Exit 0 always: a diff is a report, not a gate.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

import psycopg

project_root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(project_root))

from src.config.settings import get_settings  # noqa: E402


@dataclass(frozen=True)
class ServedField:
    """One register row. Field names match the register doc's field column (its lead wording)."""

    source: str
    field: str
    targets: tuple[tuple[str, str], ...] = ()
    raw: tuple[str, ...] = ()
    disk: bool = False


def _cols(table: str, *columns: str) -> tuple[tuple[str, str], ...]:
    return tuple((table, column) for column in columns)


_OHLC = _cols("ohlcv_raw", "open", "high", "low", "close")

SERVED_FIELDS: tuple[ServedField, ...] = (
    # Massive flat files (minute_aggs_v1, day_aggs_v1).
    ServedField("massive flat files", "open, high, low, close (per-minute)", _OHLC),
    ServedField("massive flat files", "volume (per-minute)", _cols("ohlcv_raw", "volume")),
    ServedField("massive flat files", "transactions (trade count)", disk=True),
    ServedField(
        "massive flat files", "window_start (bar timestamp)", _cols("ohlcv_raw", "timestamp")
    ),
    ServedField("massive flat files", "extended-hours rows", disk=True),
    ServedField("massive flat files", "listing_end", _cols("listing_end", "last_session")),
    # Alpaca bars.
    ServedField(
        "alpaca",
        "open, high, low, close, volume (SIP 5m, 1d)",
        _OHLC + _cols("ohlcv_raw", "volume"),
    ),
    ServedField("alpaca", "vwap"),
    ServedField("alpaca", "trade count"),
    ServedField("alpaca", "extended-hours bars", _OHLC),
    ServedField("alpaca", "quote fields"),
    # Massive trades and quotes.
    ServedField("massive tapes", "trades and quotes tapes", disk=True),
    # Massive REST.
    ServedField(
        "massive rest",
        "splits",
        _cols("corporate_action", "effective_date", "factor"),
        raw=("splits",),
    ),
    ServedField(
        "massive rest",
        "dividends: ex date, amount",
        _cols("dividend_events", "ex_date", "amount"),
        raw=("dividends",),
    ),
    ServedField(
        "massive rest",
        "dividends: declaration date",
        _cols("dividend_events", "declared_on"),
        raw=("dividends",),
    ),
    ServedField("massive rest", "dividends: record and pay dates", raw=("dividends",)),
    ServedField(
        "massive rest",
        "ticker events",
        _cols("ticker_event", "ticker", "valid_from"),
        raw=("events",),
    ),
    ServedField(
        "massive rest",
        "identifiers: CIK, composite and share-class FIGI",
        _cols("security_identifier", "scheme", "value"),
        raw=("overview",),
    ),
    ServedField(
        "massive rest",
        "ticker type",
        _cols("security_type", "security_type"),
        raw=("pit_snapshots",),
    ),
    ServedField("massive rest", "month-end ticker lists", raw=("pit_snapshots",)),
    ServedField("massive rest", "ticker overview, current", raw=("overview",)),
    # Dated answers are held for delisted names only (as of the last active day), so the sweep
    # the register leads with stays on the scouting list rather than hiding behind `overview`.
    ServedField("massive rest", "ticker overview, dated"),
    ServedField("massive rest", "short interest", raw=("short_interest",)),
    ServedField("massive rest", "short volume (by venue)", raw=("short_volume",)),
    ServedField("massive rest", "float", raw=("float",)),
    ServedField("massive rest", "ratios", raw=("ratios",)),
    ServedField(
        "massive rest",
        "income statements, balance sheets, cash flow",
        raw=("income_statements", "balance_sheets", "cash_flow_statements"),
    ),
    ServedField("massive rest", "IPOs", raw=("ipos",)),
    ServedField("massive rest", "market holidays", raw=("/v1/marketstatus/upcoming",)),
    ServedField("massive rest", "news", disk=True),
    ServedField("massive rest", "filings text", disk=True),
    ServedField("massive rest", "related companies", disk=True),
    ServedField("massive rest", "options contracts", disk=True),
    ServedField("massive rest", "options daily aggregates"),
    ServedField("massive rest", "earnings (Benzinga partner feed)"),
    ServedField("massive rest", "corporate events"),
    ServedField("massive rest", "economy: treasury yields", disk=True),
    # SEC EDGAR direct.
    ServedField("sec edgar", "8-K Item 2.02 acceptance timestamp"),
    ServedField("sec edgar", "filing index"),
    # Yahoo.
    ServedField("yahoo", "dividend dates", _cols("dividend_events", "ex_date", "amount")),
    ServedField("yahoo", "index closes", _cols("economic_series_observation", "value")),
    # FRED and NY Fed macro layer.
    ServedField(
        "fred / ny fed",
        "economic series",
        _cols("economic_series_observation", "value", "available_at"),
    ),
    ServedField("cboe / fred", "index and volatility series"),
    ServedField("exchange calendars", "index rebalances"),
    # FINRA direct.
    ServedField("finra", "short volume (daily files)"),
    ServedField("finra", "short interest with publication dates"),
)

STORED, PARTIAL, RAW, DISK, NOT_STORED = "stored", "partial", "raw", "disk", "not stored"
VERDICTS = (STORED, PARTIAL, RAW, DISK, NOT_STORED)


def load_stored_columns(conn: psycopg.Connection) -> dict[str, set[str]]:
    rows = conn.execute(
        "select table_name, column_name from information_schema.columns"
        " where table_schema = 'public'"
    ).fetchall()
    stored: dict[str, set[str]] = {}
    for table_name, column_name in rows:
        stored.setdefault(table_name, set()).add(column_name)
    return stored


def load_raw_endpoints(conn: psycopg.Connection) -> frozenset[str]:
    """Massive endpoints with at least one as-served page in `reference_raw`."""
    rows = conn.execute(
        "select distinct endpoint from reference_raw where vendor = 'massive'"
    ).fetchall()
    return frozenset(endpoint for (endpoint,) in rows)


def field_verdict(
    field: ServedField,
    stored: dict[str, set[str]],
    raw_endpoints: frozenset[str] = frozenset(),
) -> tuple[str, list[str]]:
    """Return (verdict, missing column targets). Typed columns win over raw, raw over disk."""
    missing = [
        f"{table}.{column}"
        for table, column in field.targets
        if column not in stored.get(table, set())
    ]
    if field.targets and len(missing) < len(field.targets):
        return (PARTIAL, missing) if missing else (STORED, [])
    if any(endpoint in raw_endpoints for endpoint in field.raw):
        return RAW, missing
    if field.disk:
        return DISK, missing
    return NOT_STORED, missing


def diff(
    fields: tuple[ServedField, ...],
    stored: dict[str, set[str]],
    raw_endpoints: frozenset[str] = frozenset(),
) -> dict[str, dict[str, list[str]]]:
    """Group verdicts by source: {source: {verdict: [field names]}}."""
    by_source: dict[str, dict[str, list[str]]] = {}
    for field in fields:
        verdict, _missing = field_verdict(field, stored, raw_endpoints)
        by_source.setdefault(field.source, {}).setdefault(verdict, []).append(field.field)
    return by_source


def print_report(
    fields: tuple[ServedField, ...], stored: dict[str, set[str]], raw_endpoints: frozenset[str]
) -> None:
    by_source = diff(fields, stored, raw_endpoints)
    print("Data adjacency diff (stored = typed columns, raw = reference_raw, disk = files only)")
    print()
    header = f"{'source':<20} {'servable':>8}" + "".join(f" {v:>10}" for v in VERDICTS)
    print(header)
    print("-" * len(header))
    for source in dict.fromkeys(field.source for field in fields):
        verdicts = by_source.get(source, {})
        servable = sum(len(v) for v in verdicts.values())
        counts = "".join(f" {len(verdicts.get(v, [])):>10}" for v in VERDICTS)
        print(f"{source:<20} {servable:>8}{counts}")
    totals = "".join(
        f" {sum(len(v.get(verdict, [])) for v in by_source.values()):>10}" for verdict in VERDICTS
    )
    print("-" * len(header))
    print(f"{'total':<20} {len(fields):>8}{totals}")
    print()
    print("Not stored (the scouting list):")
    for field in fields:
        verdict, missing = field_verdict(field, stored, raw_endpoints)
        if verdict == NOT_STORED:
            note = f" (missing: {', '.join(missing)})" if missing else ""
            print(f"  {field.source:<20} {field.field}{note}")
        elif verdict == PARTIAL:
            print(f"  {field.source:<20} {field.field} [partial] (missing: {', '.join(missing)})")


def main() -> int:
    with psycopg.connect(get_settings().database_url) as conn:
        conn.execute("SET default_transaction_read_only = on")
        stored = load_stored_columns(conn)
        raw_endpoints = load_raw_endpoints(conn)
    print_report(SERVED_FIELDS, stored, raw_endpoints)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
