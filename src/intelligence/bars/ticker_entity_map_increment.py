"""Daily increment of the ticker-entity map (todo 857): the tickers the day files trade after the
closed list's last list that no live span holds. Pure compute, no I/O, no clock.

``plan_pit_map`` is built from month-end lists and nothing reran it, so a name listed since had no
span and no raw bar (owner 2026-12-26: every name loads; flags gate compute only). The increment is
additive: it places new securities (a new listing, or a ticker another security now holds) as a
``PitPlan`` the pit install writes. A security whose identifier is already live (a rename or a
return) needs a span ended or added on that symbol and is reported, never placed.

A span starts at the first traded day after the last capture that gave another
security under the ticker (a list without the ticker says nothing about who traded it) and after
the ticker's last live span. Where someone held the ticker before (a span, or trading up to the
floor), it is the first day of the unbroken run (no absence of ``gap_sessions`` or more sessions,
no close-to-close step of ``price_jump`` times). Never on or before
``LAST_LIST_DATE``: the closed list at that date does not move, and earlier history is todos 848
and 851.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta

from src.core.canonical_json import canonical_json
from src.intelligence.bars.ticker_entity_map_backfill import trading_floor
from src.intelligence.bars.ticker_entity_map_pit import (
    CIK_TICKER,
    COMPOSITE_FIGI,
    SHARE_CLASS_FIGI,
    LiveState,
    PitIdentifier,
    PitPlan,
    PitRecord,
    PitSecurity,
    PitSpan,
    security_key,
    symbol_tag,
)
from src.intelligence.bars.ticker_entity_map_refusals import (
    NEW,
    RENAME,
    TEST_TICKERS,
    rule_cik_keyed,
)
from src.intelligence.universe_membership import LAST_LIST_DATE

INCREMENT_RULE_ID = "pit-increment-2026-12-26"
INCREMENT_MAP_VERSION = "pit-increment-1"
_FUND_TYPES = frozenset({"ETF", "ETN", "ETV", "ETS"})
FLOOR = LAST_LIST_DATE + timedelta(days=1)
_STOCK_TYPES = frozenset({"CS", "ADRC"})
_WAITING_SESSIONS = 5  # a held stock older than this is reported for a person

Capture = tuple[date, Mapping[str, PitRecord]]  # the active list of one day, {ticker: record}


@dataclass(frozen=True)
class Increment:
    plan: PitPlan
    existing: tuple[tuple[str, str], ...]  # (ticker, the symbol that holds its identifier)
    unkeyed: tuple[str, ...]  # no composite FIGI and no CIK in any capture
    claimed_twice: tuple[str, ...]  # one identifier under two unplaced tickers
    # CIK-keyed, of a symbol or issuer we already hold, and not admitted: (ticker, the rule)
    cik_held: tuple[tuple[str, str], ...]
    # CIK-keyed renames by rule 1b, for a person to apply: (ticker, the held symbol)
    renames: tuple[tuple[str, str], ...]
    # held common stocks and ADRs that have traded for over _WAITING_SESSIONS
    held_stocks: tuple[str, ...]
    # (ticker, the issuer's symbol it takes over from): a rename, whatever its new FIGI
    continuations: tuple[tuple[str, str], ...]
    # placed, with earlier days left uncovered (an earlier holder, or a break)
    before_break: tuple[str, ...]


@dataclass(frozen=True)
class _Found:
    ticker: str
    record: PitRecord
    key: tuple[str, str]
    listed_on: date
    start: date
    end: date | None
    admitted_by: str = ""  # the refusal rule that let a held issuer's ticker in


def _key(record: PitRecord) -> tuple[str, str] | None:
    return security_key(record.composite_figi, record.cik, record.ticker)


def _taken_over(
    ticker: str,
    symbols: Iterable[str],
    closes: Mapping[str, Mapping[date, float]],
    listed: Mapping[str, PitRecord],
) -> str | None:
    """The issuer's symbol whose ticker stopped trading before ``ticker`` started and left the
    newest capture, if any: one security under a new ticker. One still listed is another."""
    first = min(closes[ticker])
    for symbol in sorted(symbols):
        was = symbol.split("~")[0]
        if was != ticker and was not in listed and was in closes and max(closes[was]) < first:
            return symbol
    return None


def _other_holder(earlier: PitRecord, now: PitRecord) -> bool:
    """Whether the two records name different securities; one that lacks the identifier to
    compare says nothing."""
    if earlier.composite_figi and now.composite_figi:
        return earlier.composite_figi != now.composite_figi
    return bool(earlier.cik and now.cik and earlier.cik != now.cik)


def _covered(day: date, spans: Sequence[tuple[date, date | None]]) -> bool:
    return any(start <= day and (end is None or day < end) for start, end in spans)


def plan_increment(
    days: Mapping[date, Mapping[str, float]],
    captures: Sequence[Capture],
    live: LiveState,
    *,
    gap_sessions: int,
    price_jump: float,
    split_days: Mapping[str, Collection[date]],
) -> Increment:
    """``days`` is every session's {ticker: close}, ``captures`` ascending by date."""
    sessions = sorted(days)
    spans: dict[str, list[tuple[date, date | None]]] = {}
    for ticker, start, end in live.spans:
        spans.setdefault(ticker, []).append((start, end))
    closes: dict[str, dict[date, float]] = {}
    for day in sessions:
        for ticker, close in days[day].items():
            closes.setdefault(ticker, {})[day] = close

    found: list[_Found] = []
    existing: list[tuple[str, str]] = []
    unkeyed: list[str] = []
    before_break: list[str] = []
    cik_held: list[tuple[str, str]] = []
    renames: list[tuple[str, str]] = []
    held_stocks: list[str] = []
    latest = {t: r for _, records in captures for t, r in records.items()}  # ascending: last wins
    newest = captures[-1][1]
    unspanned = [t for t in newest if t in closes and t not in spans]

    def waiting(ticker: str, record: PitRecord) -> None:
        traded = sum(d >= min(closes[ticker]) for d in sessions)
        if record.type in _STOCK_TYPES and traded > _WAITING_SESSIONS:
            held_stocks.append(ticker)

    continuations: list[tuple[str, str]] = []
    issuers: dict[str, set[str]] = {}  # CIK -> the symbols held under it
    for held_as, cik in live.ciks.items():
        issuers.setdefault(cik, set()).add(held_as.split()[0])
    for ticker in sorted(closes):
        if ticker in TEST_TICKERS:
            continue
        held = spans.get(ticker, [])
        open_days = [d for d in closes[ticker] if d >= FLOOR and not _covered(d, held)]
        if not open_days:
            continue
        listing = next(
            (
                (as_of, records[ticker])
                for as_of, records in reversed(captures)
                if ticker in records
            ),
            None,
        )
        key = _key(listing[1]) if listing else None
        if listing is None or key is None:
            unkeyed.append(ticker)
            if listing is not None:
                waiting(ticker, listing[1])
            continue
        listed_on, record = listing
        holder = live.identifiers.get(key) or live.identifiers.get(
            (SHARE_CLASS_FIGI, record.share_class_figi or "")
        )
        if holder:
            existing.append((ticker, holder))
            continue
        ours = key in live.stage2_symbols  # an instrument of this very key, kept by a rollback
        admitted = ""
        if key[0] == CIK_TICKER and not ours and (ticker in live.symbols or record.cik in issuers):
            ruling = rule_cik_keyed(
                ticker,
                record,
                held={
                    s: live.tickers.get(s, s.split("~")[0])
                    for s in issuers.get(record.cik or "", ())
                },
                own_symbol=ticker in live.symbols,
                records=latest,
                listed=newest,
                closes=closes,
                sessions=sessions,
                new_tickers=unspanned,
                price_jump=price_jump,
            )
            if ruling.verdict == RENAME:
                renames.append((ticker, ruling.renamed_from))
                continue
            if ruling.verdict != NEW:
                cik_held.append((ticker, ruling.rule))
                waiting(ticker, record)
                continue
            admitted = ruling.rule
        before = (
            None  # a fund's CIK is its trust, shared by many products: it says nothing
            if ours or admitted or record.type in _FUND_TYPES
            else _taken_over(ticker, issuers.get(record.cik or "", ()), closes, captures[-1][1])
        )
        if before:
            continuations.append((ticker, before))
            continue
        bounds = [FLOOR - timedelta(days=1)]
        bounds += [end - timedelta(days=1) for _, end in held if end is not None]
        bounds += [
            as_of
            for as_of, records in captures
            if as_of < listed_on and ticker in records and _other_holder(records[ticker], record)
        ]
        traded = {d: c for d, c in closes[ticker].items() if d > max(bounds)}
        if not traded:
            continue
        first, last = min(traded), max(traded)
        # A break in trading separates two holders; a ticker no one held before has only one.
        if held or min(closes[ticker]) < FLOOR:
            floor, _ = trading_floor(
                traded,
                sessions,
                last,
                gap_sessions=gap_sessions,
                price_jump=price_jump,
                split_days=split_days.get(ticker, ()),
            )
            first = floor or last
        if first > min(open_days):
            before_break.append(ticker)
        gone = ticker not in captures[-1][1] and last < sessions[-1]
        found.append(
            _Found(
                ticker,
                record,
                key,
                listed_on,
                first,
                last + timedelta(days=1) if gone else None,
                admitted,
            )
        )

    claims = Counter(f.key for f in found)
    claimed_twice = tuple(f.ticker for f in found if claims[f.key] > 1)
    return Increment(
        _plan([f for f in found if claims[f.key] == 1], live, captures),
        tuple(existing),
        tuple(unkeyed),
        claimed_twice,
        tuple(cik_held),
        tuple(renames),
        tuple(held_stocks),
        tuple(continuations),
        tuple(before_break),
    )


def _plan(found: Sequence[_Found], live: LiveState, captures: Sequence[Capture]) -> PitPlan:
    taken = set(live.symbols)
    share_claims = Counter(f.record.share_class_figi for f in found if f.record.share_class_figi)
    securities: list[PitSecurity] = []
    identifiers: list[PitIdentifier] = []
    planned: list[PitSpan] = []
    for f in sorted(found, key=lambda f: (f.start, f.ticker)):
        kind, value = f.key
        record = f.record
        symbol = live.stage2_symbols.get(f.key)
        if symbol is None:
            symbol = f.ticker if f.ticker not in taken else f"{f.ticker}~{symbol_tag(kind, value)}"
            if symbol in taken:
                raise ValueError(f"symbol {symbol} for {f.key} is already taken")
        taken.add(symbol)
        types = (record.type,) if record.type else ()
        securities.append(
            PitSecurity(
                symbol, kind, value, record.cik, record.composite_figi, record.share_class_figi,
                record.name, record.primary_exchange, types, f.start,
                f.end, (f.ticker,),
            )
        )  # fmt: skip
        ref = record.reference_raw_id
        identifiers.append(PitIdentifier(symbol, kind, value, f.start, f.end, ref))
        share = record.share_class_figi
        if kind == COMPOSITE_FIGI and share and share_claims[share] == 1:
            identifiers.append(PitIdentifier(symbol, SHARE_CLASS_FIGI, share, f.start, f.end, ref))
        evidence = canonical_json(
            {
                "map_version": INCREMENT_MAP_VERSION, "rule": INCREMENT_RULE_ID,
                "anchor": "tickers_active", "key_kind": kind, "key": value, "symbol": symbol,
                "cik": record.cik, "composite_figi": record.composite_figi,
                "share_class_figi": share, "types": list(types),
                "listed_on": f.listed_on.isoformat(), "open": f.end is None,
                "first_snapshot_answer": ref,
                **({"admitted_by": f.admitted_by} if f.admitted_by else {}),
            }
        )  # fmt: skip
        planned.append(PitSpan(symbol, f.ticker, f.start, f.end, ref, evidence))
    return PitPlan(
        tuple(securities),
        tuple(identifiers),
        tuple(sorted(planned, key=lambda s: (s.symbol, s.start, s.ticker))),
        accounting=(),
        residual={},
        ambiguous_cik_ticker={},
        snapshots=len(captures),
        first_as_of=captures[0][0],
        last_as_of=captures[-1][0],
        rule_id=INCREMENT_RULE_ID,
        map_version=INCREMENT_MAP_VERSION,
    )
