"""Ticker-entity map writer: the one writer of ``security_identifier`` and ``ticker_event``.

Admission design section 6, step 3b (stage 1, current names). Reads the reference answers
(``reference_raw_current``: Massive overview, events and the delisted universe; IBKR contract
details; OpenFIGI's ISIN mapping), hands them to the pure
``src.intelligence.bars.ticker_entity_map.propose_ticker_entity_map``, and inserts what it
proposes: identifiers first, then the spans that resolve to them, in one transaction.

The gate is checked before anything is written: every instrument is mapped (it has a span) or
is on the gap list, and the counts add up to the instrument count. The gap list and the
partition are written to ``data/ticker_entity_map/<YYYYMMDD>_<digest12>/`` on every run. A run
over tables already holding exactly the proposed rows is a no-op; any other existing row
refuses the run (a correction retires and replaces rows, which is not this writer's job yet).
A run without --apply does everything inside the transaction and rolls it back.

    .venv/bin/python -m services.ticker_entity_map_writer            # rolled-back rehearsal
    .venv/bin/python -m services.ticker_entity_map_writer --apply    # write

``--amend SPANS_CSV --amend-sha256 HEX --amend-candidates CSV --gap-list CSV`` is the additive
amendment of design section 8c (identity witness, lead ruling 2026-11-13): each ``placed`` span
of the witness run becomes one ``ticker_event`` row under the name's existing composite FIGI
identifier, with the witness evidence; a name without one gets its FIGI identifiers minted from
its captured OpenFIGI answer only when exactly one entry matches its ticker on exchange US (any
other name stays a gap, listed). Any overlap with a live span (of the name, or of the ticker
under another name) refuses the run. The gap list is rewritten without the placed spans into a
new dated map directory. One transaction; rehearsal by default, --apply to write.

``--documentary PLACEMENTS_CSV`` is the documentary amendment of design section 8c (2026-11-14):
the pinned map (its gap list directory plus the live ``ticker_event`` spans, read only) and the
witness's ``documentary_placements.csv`` and ``documentary_spans.csv`` give a new map version
under ``--out``, never the database and never ``data/ticker_entity_map``. Inside each witness
span that holds a placement, the old spans are cut out and the placements put in (a rename splits
a span at the first and last file day of each ticker); what the cut removed and no placement
re-covers becomes an ``identity_unplaced`` gap row; spans of unplaced witness decisions are left
as they are. ``--witness-archive-end DAY`` reopens the spans of the 2026-11-13 witness
amendment that stop on DAY, the archive end that run read (the witness clips an open-ended gap row
to it). Every old span, gap row and placement is accounted in ``span_accounting.csv``.
``--install MAP_DIR --install-digest D --install-spans-sha256 H --untouched NAMES --lost-1d
--lost-5m --coverage-summary [--hidden-1d ...]`` applies a scratch map version to the live rows
(design 8c; section "Install" below): rehearsal unless ``--apply``; ``--rollback INSTALL_ID`` undoes a recorded install. Both refuse loudly and
write nothing on any gate failure.

``--pit-increment`` (arguments as ``--pit-anchor``) builds the scratch map of the securities
listed since the closed list from the loaded ``tickers_active`` captures and the day files
(``ticker_entity_map_increment``, todo 857): new securities only, with the renames, unkeyed and
twice-claimed tickers listed in ``span_accounting.csv``. ``--pit-install`` installs it, with the
same rehearsal and rollback proof. It is run by hand: the nightly does not call it yet.

``--end-span SYMBOL --ticker T --valid-to DAY --reason TEXT`` ends one open span before DAY, the
first day the ticker is no longer that name's: the ruling on a confirmed reassigned ticker (todo
650), which no witness region can express. ``--valid-to open`` reopens a span this command ended.
The row is retired and copied with the new end, its evidence kept and ``span_close`` added.
DAY is after the closed list's date and not after today; ``--rollback`` of an install refuses while one
of its spans is ended. Rehearsal unless ``--apply``. Raw rows of every vendor and canonical bars
from DAY on are counted, not moved: they need a source-policy row, then
``ops_split_detect --release-hold`` of both holds. Afterwards rerun the identity check before a
hand load (an earlier check file would hold the name again) and load the closed months again (the
name was left out while flagged; the nightly does not reload them).

``--end-spans ENDS_CSV --end-spans-sha256 HEX`` ends every span of a plan written by
``ops_span_end_plan`` (todo 857: delisted names) in one transaction: one refusal writes nothing. A
name with a stored bar of any vendor from its end on refuses, since that is a reassigned ticker and
needs ``--end-span`` and its policy row. A row with a ``new_ticker`` is a rename: the same name takes a
span under that ticker from the same day, on the evidence of a loaded ``tickers_active`` page that lists
the ticker under a FIGI the name holds. Reopening its old span retires the new one. Rehearsal unless
``--apply``.

``--open-span SYMBOL --ticker T --valid-from DAY --reason TEXT`` opens one span by hand on an
identifier the name holds or held: a closed name that is back, or a name with a verified span the
map never had. The newest loaded ``tickers_active`` capture must list the ticker and confirm it by
FIGI with nothing that differs (a CIK alone confirms only a listing with no FIGI, under the
ticker the held CIK was keyed with), be no older than the newest day file, and have confirmed it
by ``--valid-from``, with no capture since naming another holder. Identity and start date are
two proofs, ``--identity-proof TEXT`` and ``--start-proof TEXT``, each answering only its own
check. A listing under another FIGI or CIK than the name holds
refuses. Closed identifiers it confirms are opened again. No live span of the name or the ticker
may overlap and the closed list's candidates must not move. The way back is ``--retract-span
SYMBOL --ticker T --reason TEXT`` (with ``--valid-from D`` when the name holds two hand spans on
the ticker), which refuses when loads cite any row of the span unless ``--accept-loaded-rows`` (``--valid-to open`` takes the same flag
for a rename that has loaded). Rehearsal unless ``--apply``; the output is the row.

``--open-span ... --valid-to D`` writes a closed span, D the first day not the name's; a
delisted record's ``delisted_utc`` date is that day (checked 2027-01-01: of 174 sampled common
stocks and ADRs that traded around it, all 174 last traded the session before, none on it, for
both stamp forms, 04:00/05:00Z and 00:00Z). The output lists the captures from D on that still
list the security (``listed_after``: a move to another venue or a rename, so read it before
--apply) and the record's date (``listed_end``). The listing
is the newest delisted list's record ending the ticker on D, which proves the end; else a later
record or a capture taken inside the span, with ``--end-proof TEXT``. A record ending inside the
span refuses. A name holding no identifier takes the listing's, on ``--identity-proof``.

Both modes read the captured month-end lists (``pit_snapshots``): another security under the
ticker in a list inside the span refuses; the last different holder before the span, and a changed
CIK under one share class or a match by CIK alone (both need ``--identity-proof``), are in
``evidence.month_end``. A closed span takes each identifier from the last list inside it that
carries it, and where that differs from the delisted record (``record_differs``) the lists are
taken. With no delisted record and no capture the lists stand as the listing, on ``--end-proof``:
the name already holds the share class, every list inside shows the ticker under it, the next
list does not (or the name's own live span starts at D), and the one before ``--valid-from`` does
not (or ``--start-proof``).

The other-holder check compares only identifiers both the newest listing and the capture carry:
a newest listing without a FIGI cannot see an earlier holder's FIGI.

A ``--documentary`` install that clips the front of a hand-opened span writes a copy with a later
start, whose loads ``--retract-span`` does not see. A second retract from the same start, after
one accepted with loads, refuses again.

A hand span retracted from an identifier a pit install created leaves a retired row on it, and
that install's ``--rollback`` then refuses for good.

``--attach-cik NAMES_FILE`` adds the ``cik_ticker`` identifier of each listed name that has none,
from its newest Massive overview answer served before the archive end, so the identity check has
something to compare for a name whose listing gives a CIK alone (todo 650). A name with no such
answer stays unresolved. Rehearsal unless ``--apply``.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import hashlib
import io
import json
import os
import re
import shutil
from collections import Counter
from collections.abc import Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import asyncpg
import psycopg

from scripts.ops.bars import ops_massive_identity_check as identity
from services.universe_membership_writer import candidates_at_l
from src.config.instrument_onboarding import Stage2Instrument, onboard_stage2_instruments
from src.config.settings import Settings
from src.core.agent.base_batch import BaseBatch
from src.core.canonical_json import canonical_json
from src.intelligence.bars import ticker_entity_map_increment as increment
from src.intelligence.bars import ticker_entity_map_pit as pit
from src.intelligence.bars.archive_end import add_archive_end_argument, resolve_archive_end
from src.intelligence.bars.ticker_entity_map import (
    SPAN_SCHEME,
    Answer,
    DelistedTicker,
    MapInputs,
    Proposal,
    propose_ticker_entity_map,
)
from src.intelligence.universe_membership import LAST_LIST_DATE, candidates_digest
from src.observability.otel import OTelInitError, init_otel_providers

_JOB = "ticker-entity-map-writer"
_REPO_ROOT = Path(__file__).resolve().parents[1]
_OUT_ROOT = _REPO_ROOT / "data" / "ticker_entity_map"

_INSTRUMENTS_SQL = "SELECT symbol, contract_details->>'asset_class' AS asset_class FROM instruments"
_ANSWERS_SQL = """
SELECT reference_raw_id::text AS id, request_key, served_at, body
  FROM reference_raw_current
 WHERE vendor = $1 AND endpoint = $2
   AND ($3::text[] IS NULL OR split_part(request_key, '@', 1) = ANY($3))
"""
_DELISTED_SQL = """
SELECT r.reference_raw_id::text AS id, x->>'ticker' AS ticker, x->>'delisted_utc' AS delisted_utc
  FROM reference_raw_current r, jsonb_array_elements(r.body->'results') AS x
 WHERE r.vendor = 'massive' AND r.endpoint = 'tickers_delisted'
"""
# Every page of the delisted universe must be an OK answer: a failed page would silently take
# its tickers out of the reused-ticker check.
_DELISTED_PAGES_SQL = """
SELECT count(*) FILTER (WHERE body->>'status' = 'OK' AND jsonb_typeof(body->'results') = 'array')
           AS ok,
       count(*) AS pages
  FROM reference_raw_current WHERE vendor = 'massive' AND endpoint = 'tickers_delisted'
"""
_EVENTS_STATUS_SQL = """
SELECT CASE WHEN split_part(request_key, '@', 2) = 'active' THEN 'active' ELSE 'dated' END
           AS query, body->>'status' AS status, count(*) AS n
  FROM reference_raw_current WHERE vendor = 'massive' AND endpoint = 'events' GROUP BY 1, 2
"""
_CURRENT_IDENTIFIERS_SQL = """
SELECT symbol, scheme, value, valid_from, valid_to, reference_raw_id::text AS id
  FROM security_identifier_current
"""
_CURRENT_SPANS_SQL = """
SELECT symbol, ticker, valid_from, valid_to, reference_raw_id::text AS id, evidence
  FROM ticker_event_current WHERE vendor = 'massive'
"""
_INSERT_IDENTIFIERS_SQL = """
INSERT INTO security_identifier (symbol, scheme, value, valid_from, reference_raw_id)
SELECT * FROM unnest($1::text[], $2::text[], $3::text[], $4::date[], $5::uuid[])
RETURNING security_identifier_id, symbol, scheme
"""
_INSERT_SPANS_SQL = """
INSERT INTO ticker_event (security_identifier_id, symbol, vendor, ticker, valid_from, valid_to,
                          reference_raw_id, evidence)
SELECT i, s, 'massive', t, f, v, r, e::jsonb
  FROM unnest($1::uuid[], $2::text[], $3::text[], $4::date[], $5::date[], $6::uuid[], $7::text[])
       AS u(i, s, t, f, v, r, e)
"""


_AMEND_OVERVIEW_SQL = """
SELECT split_part(request_key, '@', 1) AS symbol, reference_raw_id::text AS id
  FROM reference_raw_current
 WHERE vendor = 'massive' AND endpoint = 'overview' AND request_key LIKE '%@active'
"""
_AMEND_FIGI_SQL = """
SELECT request_key AS isin, reference_raw_id::text AS id, body
  FROM reference_raw_current WHERE vendor = 'openfigi' AND endpoint = 'mapping_isin_us'
"""
_AMEND_IDS_SQL = """
SELECT security_identifier_id, symbol, scheme, value FROM security_identifier_current
"""
_AMEND_SPANS_SQL = """
SELECT symbol, ticker, valid_from, valid_to FROM ticker_event_current WHERE vendor = 'massive'
"""
WITNESS_CODE, WITNESS_RULE = "07bfd963b", "8d10bd030"
WITNESS_AMENDMENT = "design 8c identity witness (lead ruling 2026-11-13)"


@dataclass(frozen=True)
class PlacedSpan:
    symbol: str
    reason: str
    start: date
    end: date | None  # None when the gap row it fills is open-ended
    ticker: str
    evidence: dict[str, Any]


@dataclass
class Amendment:
    """What an --amend run writes: identifiers to mint, spans to insert, gap rows removed, and the
    placed names left as gaps (no unambiguous FIGI)."""

    mint: list[tuple[str, str, str, str]] = field(
        default_factory=list
    )  # symbol, scheme, value, ref
    spans: list[PlacedSpan] = field(default_factory=list)
    removed_gaps: list[dict[str, str]] = field(default_factory=list)
    kept_as_gap: list[tuple[str, str]] = field(default_factory=list)  # symbol, why


def read_placed(spans_csv: bytes, candidates_csv: bytes, sha256: str) -> list[PlacedSpan]:
    """The witness run's placed spans with their placing candidate's evidence; refuses unless the
    spans file hashes to ``sha256``."""
    digest = hashlib.sha256(spans_csv).hexdigest()
    if digest != sha256:
        raise ValueError(f"witness spans file sha256 {digest} is not the pinned {sha256}")
    evidence: dict[tuple[str, str, str], dict[str, str]] = {
        (c["symbol"], c["span_start"], c["candidate"]): c
        for c in csv.DictReader(io.StringIO(candidates_csv.decode()))
    }
    out = []
    for r in csv.DictReader(io.StringIO(spans_csv.decode())):
        if r["decision"] != "placed":
            continue
        c = evidence[(r["symbol"], r["span_start"], r["placing_ticker"])]
        out.append(
            PlacedSpan(
                r["symbol"],
                r["reason"],
                date.fromisoformat(r["span_start"]),
                date.fromisoformat(r["span_end"]),
                r["placing_ticker"],
                {
                    "amendment": WITNESS_AMENDMENT,
                    "witness_code": WITNESS_CODE,
                    "witness_rule": WITNESS_RULE,
                    "witness_spans_sha256": digest,
                    "gap_reason": r["reason"],
                    "list_date": r["list_date"],
                    "ibkr_sessions": int(r["ibkr_sessions"]),
                    **{k: c[k] for k in ("pairs", "agreeing", "correlation", "level_median",
                                         "level_iqr", "n_splits")},  # fmt: skip
                },
            )
        )
    return out


def single_figi(body: Any, ticker: str) -> tuple[str, str] | None:
    """(composite, share class) when exactly one captured OpenFIGI entry names ``ticker`` on
    exchange US, else None."""
    entries = [
        e
        for block in (body or [])
        for e in (block.get("data") or [])
        if e.get("ticker") == ticker and e.get("exchCode") == "US"
    ]
    pairs = {(e.get("compositeFIGI"), e.get("shareClassFIGI")) for e in entries}
    if len(entries) != 1 or None in next(iter(pairs)):
        return None
    return next(iter(pairs))


def _overlaps(a: date, b: date | None, c: date, d: date | None) -> bool:
    return (b is None or c < b) and (d is None or a < d)


def plan_amendment(
    placed: Sequence[PlacedSpan],
    identifiers: Mapping[str, Mapping[str, str]],
    isin_answers: Mapping[str, tuple[str, Any]],
    live_spans: Sequence[tuple[str, str, date, date | None]],
    gap_rows: Sequence[dict[str, str]],
    archive_start: date,
    archive_end: date,
) -> Amendment:
    """The amendment (module docstring). Raises on any overlap with a live span."""
    amendment = Amendment()
    clashes = [
        f"{p.symbol} {p.ticker} {p.start}..{p.end} overlaps {sym} {tick} {a}..{b}"
        for p in placed
        for sym, tick, a, b in live_spans
        if (sym == p.symbol or tick == p.ticker) and _overlaps(p.start, p.end, a, b)
    ]
    clashes += [
        f"{p.symbol} {p.start}..{p.end} overlaps placed {q.symbol} {q.start}..{q.end}"
        for i, p in enumerate(placed)
        for q in placed[i + 1 :]
        if (p.symbol == q.symbol or p.ticker == q.ticker)
        and _overlaps(p.start, p.end, q.start, q.end)
    ]
    if clashes:
        raise ValueError(f"{len(clashes)} overlap(s) with live or placed spans: {clashes}")
    placed_keys = set()
    for p in placed:
        ids = identifiers.get(p.symbol, {})
        if SPAN_SCHEME not in ids:
            isin = ids.get("isin")
            answer = isin_answers.get(isin) if isin else None
            figi = single_figi(answer[1], p.symbol) if answer else None
            if figi is None:
                amendment.kept_as_gap.append((p.symbol, "no single captured OpenFIGI answer"))
                continue
            for scheme, value in zip(("composite_figi", "share_class_figi"), figi, strict=True):
                if (p.symbol, scheme, value, answer[0]) not in amendment.mint:
                    amendment.mint.append((p.symbol, scheme, value, answer[0]))
        # The witness clips an open-ended gap row to the archive end it read, so a span that ends
        # there fills a row that has no end: it stays open, as the unplaced spans do, and does
        # not stop at a horizon that the next day file moves.
        still_open = p.end == archive_end and any(
            g["symbol"] == p.symbol
            and g["reason"] == p.reason
            and not g["valid_to"]
            and (date.fromisoformat(g["valid_from"]) if g["valid_from"] else archive_start)
            == p.start
            for g in gap_rows
        )
        amendment.spans.append(replace(p, end=None) if still_open else p)
        placed_keys.add((p.symbol, p.reason, p.start, p.end))
    for g in gap_rows:
        start = max(date.fromisoformat(g["valid_from"]) if g["valid_from"] else archive_start,
                    archive_start)  # fmt: skip
        end = min(date.fromisoformat(g["valid_to"]) if g["valid_to"] else archive_end, archive_end)
        if (g["symbol"], g["reason"], start, end) in placed_keys:
            amendment.removed_gaps.append(g)
    return amendment


# ---------------------------------------------------------------------------------------------
# Documentary amendment (design 8c, 2026-11-14): pure planning, then one render.
# ---------------------------------------------------------------------------------------------

_OPEN = date.max  # an open end inside the interval algebra; written back as an empty cell
IDENTITY_UNPLACED = "identity_unplaced"
DOC_PLACED = frozenset({"placed", "placed_partial"})
DOC_AMENDMENT = "design 8c documentary witness (lead ruling 2026-11-14)"
GAP_FIELDS = ("symbol", "scope", "reason", "valid_from", "valid_to", "detail")
SPAN_FIELDS = (
    "symbol", "ticker", "valid_from", "valid_to", "origin", "composite_figi", "reference_raw_id",
    "evidence",
)  # fmt: skip
ACCOUNT_FIELDS = (
    "kind", "symbol", "ticker", "valid_from", "valid_to", "disposition", "reason", "pieces",
)  # fmt: skip

Interval = tuple[date, date]  # [start, end), end date.max when open


@dataclass(frozen=True)
class OldSpan:
    symbol: str
    ticker: str
    start: date
    end: date  # date.max when open
    composite_figi: str
    reference_raw_id: str
    evidence: str  # canonical JSON


@dataclass(frozen=True)
class WitnessRegion:
    """One row of ``documentary_spans.csv``: the span the witness judged."""

    symbol: str
    start: date
    end: date
    decision: str
    placed_sessions: int


@dataclass(frozen=True)
class DocPlacement:
    """One row of ``documentary_placements.csv``."""

    symbol: str
    ticker: str
    start: date
    end: date
    sessions: int
    reason: str
    documentary_identity: str
    corroboration: str
    lead_read: str


@dataclass(frozen=True)
class NewSpan:
    symbol: str
    ticker: str
    start: date
    end: date
    origin: str  # kept | clipped | reopened | placement
    composite_figi: str
    reference_raw_id: str
    evidence: str


@dataclass(frozen=True)
class GapRow:
    symbol: str
    scope: str
    reason: str
    start: date | None
    end: date | None
    detail: str


@dataclass
class DocumentaryMap:
    spans: list[NewSpan]
    gaps: list[GapRow]
    accounting: list[dict[str, str]]


def _cut(a: date, b: date, c: date, d: date) -> list[Interval]:
    """[a, b) minus [c, d)."""
    if c >= b or d <= a:
        return [(a, b)]
    return [p for p in ((a, min(b, c)), (max(a, d), b)) if p[0] < p[1]]


def _minus(base: Sequence[Interval], cuts: Sequence[Interval]) -> list[Interval]:
    out = list(base)
    for c, d in cuts:
        out = [piece for a, b in out for piece in _cut(a, b, c, d)]
    return out


def _union(items: Sequence[Interval]) -> list[Interval]:
    """Sorted, touching and overlapping intervals merged."""
    merged: list[Interval] = []
    for a, b in sorted(items):
        if merged and a <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], b))
        else:
            merged.append((a, b))
    return merged


def _meet(a: Sequence[Interval], b: Sequence[Interval]) -> list[Interval]:
    return [(max(x, z), min(y, w)) for x, y in a for z, w in b if max(x, z) < min(y, w)]


def _iso(d: date | None) -> str:
    return "" if d is None or d in (_OPEN, date.min) else d.isoformat()


def _pieces(items: Sequence[Interval]) -> str:
    return ";".join(f"{_iso(a)}..{_iso(b)}" for a, b in items)


def _doc_date(cell: str) -> date:
    return date.fromisoformat(cell) if cell else _OPEN


def read_old_spans(rows: Sequence[Mapping[str, str]]) -> list[OldSpan]:
    return [
        OldSpan(
            r["symbol"], r["ticker"], date.fromisoformat(r["valid_from"]),
            _doc_date(r["valid_to"]), r["composite_figi"], r["reference_raw_id"], r["evidence"],
        )
        for r in rows
    ]  # fmt: skip


def _require_sha(data: bytes, sha256: str, what: str) -> None:
    digest = hashlib.sha256(data).hexdigest()
    if digest != sha256:
        raise ValueError(f"{what} sha256 {digest} is not the pinned {sha256}")


def read_witness_regions(csv_bytes: bytes, sha256: str) -> list[WitnessRegion]:
    _require_sha(csv_bytes, sha256, "documentary_spans.csv")
    return [
        WitnessRegion(
            r["symbol"], date.fromisoformat(r["span_start"]), date.fromisoformat(r["span_end"]),
            r["decision"], int(r["placed_sessions"]),
        )
        for r in csv.DictReader(io.StringIO(csv_bytes.decode()))
    ]  # fmt: skip


def read_doc_placements(csv_bytes: bytes, sha256: str) -> list[DocPlacement]:
    _require_sha(csv_bytes, sha256, "documentary_placements.csv")
    return [
        DocPlacement(
            r["symbol"], r["file_ticker"], date.fromisoformat(r["start"]),
            date.fromisoformat(r["end"]), int(r["sessions"]), r["reason"],
            r["documentary_identity"], r["corroboration"], r["lead_read"],
        )
        for r in csv.DictReader(io.StringIO(csv_bytes.decode()))
    ]  # fmt: skip


def read_gap_rows(gap_bytes: bytes) -> list[GapRow]:
    return [
        GapRow(
            r["symbol"], r["scope"], r["reason"],
            date.fromisoformat(r["valid_from"]) if r["valid_from"] else None,
            date.fromisoformat(r["valid_to"]) if r["valid_to"] else None, r["detail"],
        )
        for r in csv.DictReader(io.StringIO(gap_bytes.decode()))
    ]  # fmt: skip


def check_pinned_map(map_dir_name: str, gap_bytes: bytes, claimed_digest: str) -> None:
    """The placements were made against the pinned map ``claimed_digest`` (12 hex digits of its
    gap list); refuses unless the map directory is that map and is internally consistent."""
    actual = hashlib.sha256(gap_bytes).hexdigest()[:12]
    if not map_dir_name.endswith(f"_{actual}"):
        raise ValueError(f"map directory {map_dir_name} holds a gap list with digest {actual}")
    if actual != claimed_digest:
        raise ValueError(
            f"the placements are pinned to map digest {claimed_digest}, the map given is {actual}"
        )


def _validate_documentary_inputs(
    regions: Sequence[WitnessRegion],
    placements: Sequence[DocPlacement],
    figi_by_symbol: Mapping[str, str],
) -> dict[WitnessRegion, list[DocPlacement]]:
    """Each placement sits inside one placed witness span of its name, the sessions add up, no
    placements overlap, and every placed name has a composite FIGI. Returns placements by span."""
    by_region: dict[WitnessRegion, list[DocPlacement]] = {r: [] for r in regions}
    if len(by_region) != len(regions):
        raise ValueError("duplicate witness span rows")
    for p in placements:
        homes = [
            r for r in regions if r.symbol == p.symbol and r.start <= p.start and p.end <= r.end
        ]
        if len(homes) != 1:
            raise ValueError(
                f"placement {p.symbol} {p.ticker} {p.start}..{p.end} lies in {len(homes)} "
                "witness spans, not one"
            )
        if homes[0].decision not in DOC_PLACED:
            raise ValueError(f"placement {p.symbol} {p.start} sits in a {homes[0].decision} span")
        if p.symbol not in figi_by_symbol:
            raise ValueError(f"placement {p.symbol} {p.ticker}: no composite FIGI in the map")
        by_region[homes[0]].append(p)
    for r, held in by_region.items():
        if (r.decision in DOC_PLACED) != bool(held):
            raise ValueError(
                f"witness span {r.symbol} {r.start} is {r.decision} with {len(held)} placements"
            )
        if sum(p.sessions for p in held) != r.placed_sessions:
            raise ValueError(
                f"witness span {r.symbol} {r.start}: placements hold "
                f"{sum(p.sessions for p in held)} sessions, the span says {r.placed_sessions}"
            )
        ranges = sorted((p.start, p.end) for p in held)
        if any(ranges[i][1] > ranges[i + 1][0] for i in range(len(ranges) - 1)):
            raise ValueError(f"placements overlap inside {r.symbol} {r.start}")
    return by_region


def _gap_account(
    g: GapRow, disposition: str, reason: str, pieces: Sequence[Interval]
) -> dict[str, str]:
    return {
        "kind": "gap", "symbol": g.symbol, "ticker": g.reason, "valid_from": _iso(g.start),
        "valid_to": _iso(g.end), "disposition": disposition, "reason": reason,
        "pieces": _pieces(pieces),
    }  # fmt: skip


def plan_documentary_map(
    old_spans: Sequence[OldSpan],
    gap_rows: Sequence[GapRow],
    regions: Sequence[WitnessRegion],
    placements: Sequence[DocPlacement],
    placements_sha256: str,
    witness_archive_end: date | None = None,
) -> DocumentaryMap:
    """The new map version (module docstring). Pure; raises on any input it cannot account.

    ``witness_archive_end`` is the archive end the 2026-11-13 witness run read. A span that run
    placed and that stops on that day filled an open-ended gap row (the witness clips an open end
    to the archive end), so the new map reopens it, as the unplaced spans are."""
    figi = {s.symbol: s.composite_figi for s in old_spans}
    by_region = _validate_documentary_inputs(regions, placements, figi)
    cuts: dict[str, list[Interval]] = {}
    for r, held in by_region.items():
        if held:
            cuts.setdefault(r.symbol, []).append((r.start, r.end))
    placed_of: dict[str, list[Interval]] = {}
    for p in placements:
        placed_of.setdefault(p.symbol, []).append((p.start, p.end))

    spans: list[NewSpan] = []
    accounting: list[dict[str, str]] = []
    reopened = {
        s
        for s in old_spans
        if witness_archive_end is not None
        and s.end == witness_archive_end
        and json.loads(s.evidence or "{}").get("amendment") == WITNESS_AMENDMENT
    }
    held_spans = [replace(s, end=_OPEN) if s in reopened else s for s in old_spans]
    for s in sorted(old_spans, key=lambda x: (x.symbol, x.start, x.ticker)):
        reopen = s in reopened
        end = _OPEN if reopen else s.end
        pieces = _minus([(s.start, end)], cuts.get(s.symbol, ()))
        whole = pieces == [(s.start, end)]
        origin = "clipped" if not whole else ("reopened" if reopen else "kept")
        spans.extend(
            NewSpan(
                s.symbol, s.ticker, a, b, origin, s.composite_figi, s.reference_raw_id, s.evidence
            )
            for a, b in pieces
        )  # fmt: skip
        if whole and reopen:
            disposition, reason = "reopened", "witness span ended at the archive end it read"
        elif whole:
            disposition, reason = "kept", ""
        elif not pieces:
            disposition, reason = "removed", "inside a witness span that holds placements"
        else:
            disposition = "split" if len(pieces) > 1 else "clipped"
            reason = "witness span cut out"
        accounting.append(
            {
                "kind": "span", "symbol": s.symbol, "ticker": s.ticker,
                "valid_from": _iso(s.start), "valid_to": _iso(s.end),
                "disposition": disposition, "reason": reason, "pieces": _pieces(pieces),
            }
        )  # fmt: skip
    for p in sorted(placements, key=lambda x: (x.symbol, x.start, x.ticker)):
        evidence = {
            "amendment": DOC_AMENDMENT,
            "placements_sha256": placements_sha256,
            "gap_reason": p.reason,
            "documentary_identity": p.documentary_identity,
            "corroboration": p.corroboration,
            "lead_read": p.lead_read,
            "sessions": p.sessions,
        }
        spans.append(
            NewSpan(
                p.symbol, p.ticker, p.start, p.end, "placement", figi[p.symbol], "",
                canonical_json(evidence),
            )
        )  # fmt: skip
        accounting.append(
            {
                "kind": "placement", "symbol": p.symbol, "ticker": p.ticker,
                "valid_from": _iso(p.start), "valid_to": _iso(p.end), "disposition": "added",
                "reason": f"{p.sessions} sessions, {p.documentary_identity}",
                "pieces": _pieces([(p.start, p.end)]),
            }
        )  # fmt: skip

    gaps: list[GapRow] = []
    for g in gap_rows:
        own = placed_of.get(g.symbol, ())
        whole_range = [(g.start or date.min, g.end or _OPEN)]
        pieces = _minus(whole_range, own) if g.scope == "span" else whole_range
        for a, b in pieces:
            gaps.append(
                GapRow(
                    g.symbol, g.scope, g.reason, None if a == date.min else a,
                    None if b == _OPEN else b, g.detail,
                )
            )  # fmt: skip
        disposition = "kept" if pieces == whole_range else ("clipped" if pieces else "removed")
        reason = "" if disposition == "kept" else "placements cover it"
        accounting.append(_gap_account(g, disposition, reason, pieces))
    for r, held in by_region.items():
        if r.decision != "placed_partial":
            continue
        lost = _meet(
            [(s.start, s.end) for s in held_spans if s.symbol == r.symbol], [(r.start, r.end)]
        )
        # Only dated gap rows that overlap this witness span already record lost coverage here;
        # a name-wide undated row (start and end empty) records none of it.
        existing = [
            (g.start or date.min, g.end or _OPEN)
            for g in gaps
            if g.symbol == r.symbol
            and (g.start or g.end)
            and (g.start or date.min) < r.end
            and (g.end or _OPEN) > r.start
        ]
        for a, b in _union(_minus(_minus(lost, [(p.start, p.end) for p in held]), existing)):
            detail = canonical_json(
                {"decision": r.decision, "witness_span": [_iso(r.start), _iso(r.end)]}
            )
            row = GapRow(r.symbol, "span", IDENTITY_UNPLACED, a, b, detail)
            gaps.append(row)
            accounting.append(
                _gap_account(row, "added", "old coverage cut out, not placed", [(a, b)])
            )
    result = DocumentaryMap(
        sorted(spans, key=lambda x: (x.symbol, x.start, x.ticker)),
        sorted(gaps, key=lambda g: (g.symbol, g.start or date.min, g.reason, g.end or _OPEN)),
        accounting,
    )
    _audit(result, held_spans, cuts, placed_of, len(gap_rows))
    return result


def _audit(
    result: DocumentaryMap,
    old_spans: Sequence[OldSpan],
    cuts: Mapping[str, Sequence[Interval]],
    placed_of: Mapping[str, Sequence[Interval]],
    n_gap_rows: int,
) -> None:
    """The new map is the old one with the witness spans cut out and the placements put in, per
    name; spans of a name never overlap; a ticker is held by one name at a time."""
    for symbol in sorted({s.symbol for s in old_spans}):
        old = [(s.start, s.end) for s in old_spans if s.symbol == symbol]
        expect = _union(_minus(old, cuts.get(symbol, ())) + list(placed_of.get(symbol, ())))
        new = sorted((s.start, s.end) for s in result.spans if s.symbol == symbol)
        if any(new[i][1] > new[i + 1][0] for i in range(len(new) - 1)):
            raise RuntimeError(f"{symbol}: spans of one name overlap")
        if _union(new) != expect:
            raise RuntimeError(
                f"{symbol}: new coverage differs from old minus cuts plus placements"
            )
    holders: dict[str, list[tuple[date, date, str]]] = {}
    for s in result.spans:
        holders.setdefault(s.ticker, []).append((s.start, s.end, s.symbol))
    for ticker, held in holders.items():
        for a, b, sym in held:
            for c, d, other in held:
                if sym < other and a < d and c < b:
                    raise RuntimeError(
                        f"ticker {ticker} held by {sym} and {other} over {max(a, c)}"
                    )
    spans_in = sum(r["kind"] == "span" for r in result.accounting)
    gaps_in = sum(r["kind"] == "gap" and r["disposition"] != "added" for r in result.accounting)
    if (spans_in, gaps_in) != (len(old_spans), n_gap_rows):
        raise RuntimeError(f"accounted {spans_in} spans and {gaps_in} gap rows of the input")


def _csv_bytes(fields: Sequence[str], rows: Sequence[Mapping[str, str]]) -> bytes:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, list(fields), lineterminator="\r\n")
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue().encode()


def spans_csv(spans: Sequence[NewSpan | OldSpan]) -> bytes:
    return _csv_bytes(
        SPAN_FIELDS,
        [
            {
                "symbol": s.symbol, "ticker": s.ticker, "valid_from": _iso(s.start),
                "valid_to": _iso(s.end), "origin": getattr(s, "origin", "pinned"),
                "composite_figi": s.composite_figi, "reference_raw_id": s.reference_raw_id,
                "evidence": s.evidence,
            }
            for s in spans
        ],
    )  # fmt: skip


def gap_list_csv(gaps: Sequence[GapRow]) -> bytes:
    return _csv_bytes(
        GAP_FIELDS,
        [
            {
                "symbol": g.symbol, "scope": g.scope, "reason": g.reason,
                "valid_from": _iso(g.start), "valid_to": _iso(g.end), "detail": g.detail,
            }
            for g in gaps
        ],
    )  # fmt: skip


def map_diff(old_spans: Sequence[OldSpan], result: DocumentaryMap) -> dict[str, Any]:
    """Old map against new: span rows added and removed, what became of each old span, and the
    sessions the placements cover (as the witness counted them)."""
    old_keys = {(s.symbol, s.ticker, s.start, s.end) for s in old_spans}
    new_keys = {(s.symbol, s.ticker, s.start, s.end) for s in result.spans}
    by_disposition = Counter(r["disposition"] for r in result.accounting if r["kind"] == "span")
    placements = [r for r in result.accounting if r["kind"] == "placement"]
    changed = {
        r["symbol"] for r in result.accounting if r["kind"] != "gap" and r["disposition"] != "kept"
    }
    return {
        "old_spans": len(old_spans),
        "new_spans": len(result.spans),
        "span_rows_removed": len(old_keys - new_keys),
        "span_rows_added": len(new_keys - old_keys),
        "old_spans_by_disposition": dict(sorted(by_disposition.items())),
        "placements_added": len(placements),
        "sessions_newly_covered": sum(int(r["reason"].split()[0]) for r in placements),
        "gap_rows": len(result.gaps),
        "gap_rows_identity_unplaced": sum(g.reason == IDENTITY_UNPLACED for g in result.gaps),
        "names_changed": sorted(changed),
    }


def reconcile_coverage(
    spans: Sequence[NewSpan],
    rows: Mapping[str, Sequence[tuple[str, str, str]]],
    expected: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    """Per timeframe, how many map_gap rows (symbol, session, file ticker) a new span of that
    name and ticker holds, against ``coverage_summary.json``."""
    held: dict[tuple[str, str], list[Interval]] = {}
    for s in spans:
        held.setdefault((s.symbol, s.ticker), []).append((s.start, s.end))
    out: dict[str, Any] = {}
    for tf, items in rows.items():
        covered = sum(
            any(a <= date.fromisoformat(session) < b for a, b in held.get((symbol, ticker), ()))
            for symbol, session, ticker in items
        )
        want = expected[tf]
        out[tf] = {
            "map_gap_rows": len(items),
            "covered": covered,
            "expected_map_gap_rows": want["map_gap_rows"],
            "expected_covered": want["covered"],
            "reconciles": (len(items), covered) == (want["map_gap_rows"], want["covered"]),
        }
    return out


def render_documentary_map(
    old_spans: Sequence[OldSpan],
    result: DocumentaryMap,
    inputs: Mapping[str, Any],
    reconciliation: Mapping[str, Any] | None,
    version_date: str,
) -> tuple[str, dict[str, bytes]]:
    """The directory name (``<version_date>_<digest12>``, the digest of the gap list as the
    amender derives it) and every file's bytes. No clock is read."""
    gap = gap_list_csv(result.gaps)
    new_spans = spans_csv(result.spans)
    pinned = spans_csv(old_spans)
    doc = {
        "inputs": dict(inputs),
        "pinned_spans_sha256": hashlib.sha256(pinned).hexdigest(),
        "gap_list_sha256": hashlib.sha256(gap).hexdigest(),
        "spans_sha256": hashlib.sha256(new_spans).hexdigest(),
        "diff": map_diff(old_spans, result),
        "reconciliation": reconciliation,
    }
    files = {
        "gap_list.csv": gap,
        "spans.csv": new_spans,
        "pinned_spans.csv": pinned,
        "span_accounting.csv": _csv_bytes(ACCOUNT_FIELDS, result.accounting),
        "map_diff.json": (json.dumps(doc, indent=2, sort_keys=True) + "\n").encode(),
    }
    return f"{version_date}_{hashlib.sha256(gap).hexdigest()[:12]}", files


def _answers(rows: list) -> dict[str, Answer]:
    return {r["request_key"]: Answer(r["id"], r["served_at"], r["body"]) for r in rows}


def _identifier_rows(proposal: Proposal) -> set[tuple]:
    return {
        (i.symbol, i.scheme, i.value, i.valid_from, None, i.reference_raw_id)
        for i in proposal.identifiers
    }


def _span_rows(proposal: Proposal) -> set[tuple]:
    return {
        (
            s.symbol,
            s.ticker,
            s.valid_from,
            s.valid_to,
            s.reference_raw_id,
            canonical_json(s.evidence),
        )
        for s in proposal.spans
    }


def write_gap_list(proposal: Proposal, partition: dict, out_root: Path) -> Path:
    """The gap list (one row per gap) and the partition, under a directory named by digest."""
    out = out_root / f"{datetime.now(UTC):%Y%m%d}_{proposal.digest[:12]}"
    out.mkdir(parents=True, exist_ok=True)
    with (out / "gap_list.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["symbol", "scope", "reason", "valid_from", "valid_to", "detail"])
        for gap in proposal.gaps:
            writer.writerow(
                [
                    gap.symbol,
                    "instrument" if gap.valid_from is None else "span",
                    gap.reason,
                    gap.valid_from.isoformat() if gap.valid_from else "",
                    gap.valid_to.isoformat() if gap.valid_to else "",
                    canonical_json(gap.detail),
                ]
            )
    (out / "partition.json").write_text(json.dumps(partition, indent=2, sort_keys=True) + "\n")
    return out


class _WriterBatch(BaseBatch):
    """Every run of this writer. A rehearsal did no work, so it publishes neither success nor
    failure: a refused one raised OneshotJobFailed."""

    publishes = True

    def _emit_completion(self, status: str, elapsed_s: float) -> None:
        if self.publishes:
            super()._emit_completion(status, elapsed_s)


def run_batch(batch: _WriterBatch, args: argparse.Namespace) -> None:
    # the scratch builds take no --apply and do real work
    batch.publishes = bool(args.apply or args.pit_anchor or args.pit_increment or args.documentary)
    asyncio.run(batch.run())


class TickerEntityMapWriter(_WriterBatch):
    """Batch service: reference answers -> security_identifier and ticker_event."""

    job_name = _JOB
    compute_version = "1.0.0"

    def __init__(self, db_dsn: str, apply: bool, out_root: Path = _OUT_ROOT):
        super().__init__(db_dsn)
        self._apply = apply
        self._out_root = out_root

    async def _inputs(self, conn: asyncpg.Connection) -> MapInputs:
        instruments = {r["symbol"]: r["asset_class"] for r in await conn.fetch(_INSTRUMENTS_SQL)}
        pages = await conn.fetchrow(_DELISTED_PAGES_SQL)
        if not pages["pages"] or pages["ok"] != pages["pages"]:
            raise RuntimeError(f"delisted universe pages: {pages['ok']} OK of {pages['pages']}")
        delisted = tuple(
            DelistedTicker(r["ticker"], r["delisted_utc"], r["id"])
            for r in await conn.fetch(_DELISTED_SQL)
        )
        return MapInputs(
            instruments=instruments,
            # Overview: our symbols' answers only. Events: every answer, which the
            # FIGI-grouping needs.
            overview=_answers(
                await conn.fetch(_ANSWERS_SQL, "massive", "overview", sorted(instruments))
            ),
            events=_answers(await conn.fetch(_ANSWERS_SQL, "massive", "events", None)),
            delisted=delisted,
            contract_details=_answers(
                await conn.fetch(_ANSWERS_SQL, "ibkr", "contract_details", None)
            ),
            figi_mapping=_answers(
                await conn.fetch(_ANSWERS_SQL, "openfigi", "mapping_isin_us", None)
            ),
        )

    async def _write(self, conn: asyncpg.Connection, proposal: Proposal) -> str:
        current_ids = {tuple(r.values()) for r in await conn.fetch(_CURRENT_IDENTIFIERS_SQL)}
        current_spans = {
            (
                r["symbol"],
                r["ticker"],
                r["valid_from"],
                r["valid_to"],
                r["id"],
                canonical_json(r["evidence"]),
            )
            for r in await conn.fetch(_CURRENT_SPANS_SQL)
        }
        if current_ids or current_spans:
            if current_ids == _identifier_rows(proposal) and current_spans == _span_rows(proposal):
                return "already_applied"
            raise RuntimeError(
                f"security_identifier/ticker_event already hold {len(current_ids)}/"
                f"{len(current_spans)} unretired rows that differ from the proposal; a "
                "correction retires and replaces rows and is not this writer's job"
            )
        ids = proposal.identifiers
        returned = await conn.fetch(
            _INSERT_IDENTIFIERS_SQL,
            [i.symbol for i in ids],
            [i.scheme for i in ids],
            [i.value for i in ids],
            [i.valid_from for i in ids],
            [i.reference_raw_id for i in ids],
        )
        id_for = {(r["symbol"], r["scheme"]): r["security_identifier_id"] for r in returned}
        spans = proposal.spans
        evidence = [canonical_json(s.evidence) for s in spans]
        await conn.execute(
            _INSERT_SPANS_SQL,
            [id_for[(s.symbol, SPAN_SCHEME)] for s in spans],
            [s.symbol for s in spans],
            [s.ticker for s in spans],
            [s.valid_from for s in spans],
            [s.valid_to for s in spans],
            [s.reference_raw_id for s in spans],
            evidence,
        )
        return "inserted"

    async def execute(self, pool: asyncpg.Pool) -> None:
        async with pool.acquire() as conn:
            inputs = await self._inputs(conn)
            proposal = propose_ticker_entity_map(inputs)
            partition = proposal.partition()
            if sum(partition.values()) != len(inputs.instruments):
                raise RuntimeError(
                    f"partition {partition} does not cover {len(inputs.instruments)}"
                )
            status_rows = await conn.fetch(_EVENTS_STATUS_SQL)
            events_status = {f"{r['query']}:{r['status']}": r["n"] for r in status_rows}
            not_found = sum(r["n"] for r in status_rows if r["status"] == "NOT_FOUND")
            report = {
                "digest": proposal.digest,
                "apply": self._apply,
                "instruments": len(inputs.instruments),
                "partition": partition,
                "span_gaps": proposal.span_gaps(),
                "identifiers": len(proposal.identifiers),
                "spans": len(proposal.spans),
                "unreadable_events_chains": list(proposal.unreadable_chains),
                "events_answers_by_query_and_body_status": events_status,
                "events_not_found_rate": round(not_found / max(sum(events_status.values()), 1), 6),
            }
            out = write_gap_list(proposal, report, self._out_root)
            # The cross-security check is only as complete as the chains it could read: an
            # unreadable chain or a failed events ask (neither OK nor NOT_FOUND) could hide a
            # rival claim, so the apply refuses while any exists.
            failed = {
                k: n for k, n in events_status.items() if not k.endswith((":OK", ":NOT_FOUND"))
            }
            if self._apply and (proposal.unreadable_chains or failed):
                raise RuntimeError(
                    f"refusing --apply: unreadable chains {list(proposal.unreadable_chains)}, "
                    f"failed events answers {failed}"
                )
            try:
                async with conn.transaction():
                    outcome = await self._write(conn, proposal)
                    if not self._apply:
                        raise _Rehearsal
            except _Rehearsal:
                outcome = "rolled_back"
        self.logger.info("ticker_entity_map.run_done", outcome=outcome, out=str(out), **report)
        print(json.dumps({"outcome": outcome, "out": str(out), **report}, indent=2, default=str))


class TickerEntityMapAmender(_WriterBatch):
    """The --amend run (module docstring): additive rows from the identity witness."""

    job_name = _JOB
    compute_version = "1.0.0"

    def __init__(self, db_dsn: str, apply: bool, args: argparse.Namespace,
                 out_root: Path = _OUT_ROOT):  # fmt: skip
        super().__init__(db_dsn)
        self._apply = apply
        self._args = args
        self._out_root = out_root

    async def execute(self, pool: asyncpg.Pool) -> None:
        from src.intelligence.bars.ticker_entity_map import MASSIVE_ARCHIVE_START

        args = self._args
        placed = read_placed(
            args.amend.read_bytes(), args.amend_candidates.read_bytes(), args.amend_sha256
        )
        gap_bytes = args.gap_list.read_bytes()
        gap_rows = list(csv.DictReader(io.StringIO(gap_bytes.decode())))
        if self._apply and args.archive_end is not None:
            raise ValueError(
                "--archive-end is a rehearsal override and cannot be combined with --apply"
            )
        archive_end = resolve_archive_end(args.archive_end)
        async with pool.acquire() as conn:
            identifiers: dict[str, dict[str, str]] = {}
            id_rows = {}
            for r in await conn.fetch(_AMEND_IDS_SQL):
                identifiers.setdefault(r["symbol"], {})[r["scheme"]] = r["value"]
                id_rows[(r["symbol"], r["scheme"])] = r["security_identifier_id"]
            isin_answers = {
                r["isin"]: (r["id"], r["body"]) for r in await conn.fetch(_AMEND_FIGI_SQL)
            }
            live = [tuple(r.values()) for r in await conn.fetch(_AMEND_SPANS_SQL)]
            overview = {r["symbol"]: r["id"] for r in await conn.fetch(_AMEND_OVERVIEW_SQL)}
            plan = plan_amendment(
                placed, identifiers, isin_answers, live, gap_rows, MASSIVE_ARCHIVE_START,
                archive_end,
            )  # fmt: skip
            if len(plan.removed_gaps) != len(plan.spans):
                raise RuntimeError(
                    f"{len(plan.spans)} spans placed but {len(plan.removed_gaps)} gap rows "
                    "match them: the gap list is not the one the witness read"
                )
            missing = sorted({p.symbol for p in plan.spans} - overview.keys())
            if missing:
                raise RuntimeError(f"no captured overview answer to cite for {missing}")
            report = {
                "apply": self._apply,
                "spans_to_insert": len(plan.spans),
                "identifiers_to_mint": len(plan.mint),
                "gap_rows_removed": len(plan.removed_gaps),
                "kept_as_gap": plan.kept_as_gap,
                "gap_list_in": {"path": str(args.gap_list),
                                "sha256": hashlib.sha256(gap_bytes).hexdigest()},
                "witness_spans_sha256": args.amend_sha256,
            }  # fmt: skip
            removed = {id(g) for g in plan.removed_gaps}
            kept_rows = [g for g in gap_rows if id(g) not in removed]
            buf = io.StringIO()
            writer = csv.DictWriter(buf, list(gap_rows[0]), lineterminator="\r\n")
            writer.writeheader()
            writer.writerows(kept_rows)
            new_gap = buf.getvalue().encode()
            out = self._out_root / (
                f"{datetime.now(UTC):%Y%m%d}_{hashlib.sha256(new_gap).hexdigest()[:12]}"
            )
            try:
                async with conn.transaction():
                    if plan.mint:
                        for r in await conn.fetch(
                            _INSERT_IDENTIFIERS_SQL,
                            [m[0] for m in plan.mint],
                            [m[1] for m in plan.mint],
                            [m[2] for m in plan.mint],
                            [datetime.now(UTC).date()] * len(plan.mint),
                            [m[3] for m in plan.mint],
                        ):
                            id_rows[(r["symbol"], r["scheme"])] = r["security_identifier_id"]
                    spans = plan.spans
                    await conn.execute(
                        _INSERT_SPANS_SQL,
                        [id_rows[(p.symbol, SPAN_SCHEME)] for p in spans],
                        [p.symbol for p in spans],
                        [p.ticker for p in spans],
                        [p.start for p in spans],
                        [p.end for p in spans],
                        [overview[p.symbol] for p in spans],
                        [canonical_json(p.evidence) for p in spans],
                    )
                    if not self._apply:
                        raise _Rehearsal
                outcome = "inserted"
            except _Rehearsal:
                outcome = "rolled_back"
        if self._apply:
            out.mkdir(parents=True, exist_ok=True)
            (out / "gap_list.csv").write_bytes(new_gap)
            (out / "amendment.json").write_text(
                json.dumps({**report, "outcome": outcome, "minted": plan.mint}, indent=2,
                           default=str) + "\n")  # fmt: skip
        self.logger.info("ticker_entity_map.amend_done", outcome=outcome, out=str(out))
        print(json.dumps({"outcome": outcome, "out": str(out), **report}, indent=2, default=str))


_DOC_SPANS_SQL = """
SELECT e.ticker_event_id, e.symbol, e.ticker, e.valid_from, e.valid_to,
       e.reference_raw_id::text AS reference_raw_id, e.evidence, e.security_identifier_id,
       i.value AS composite_figi
  FROM ticker_event_current e
  JOIN security_identifier_current i
    ON i.security_identifier_id = e.security_identifier_id AND i.scheme = 'composite_figi'
 WHERE e.vendor = 'massive'
"""


def live_old_spans(rows: Sequence[Mapping[str, Any]]) -> list[OldSpan]:
    """The live spans (``_DOC_SPANS_SQL`` rows) as the pinned map's ``OldSpan`` list, in the
    pinned file's order, so ``spans_csv`` of it is byte-comparable to ``pinned_spans.csv``."""
    return read_old_spans(
        sorted(
            (
                {
                    "symbol": r["symbol"],
                    "ticker": r["ticker"],
                    "valid_from": r["valid_from"].isoformat(),
                    "valid_to": r["valid_to"].isoformat() if r["valid_to"] else "",
                    "composite_figi": r["composite_figi"],
                    "reference_raw_id": r["reference_raw_id"],
                    "evidence": canonical_json(r["evidence"]),
                }
                for r in rows
            ),
            key=lambda r: (r["symbol"], r["valid_from"], r["ticker"]),
        )
    )


def refuse_install_path(out: Path, out_root: Path) -> None:
    """The documentary run writes a scratch directory only; installing a map is a separate step."""
    if out.resolve().is_relative_to(out_root.resolve()):
        raise ValueError(f"--out {out} is inside {out_root}: this run writes a scratch map only")


def write_map_files(out: Path, files: Mapping[str, bytes]) -> None:
    """Write the files; an existing file with other bytes refuses (a map version is immutable)."""
    out.mkdir(parents=True, exist_ok=True)
    for name, data in files.items():
        target = out / name
        if target.exists() and target.read_bytes() != data:
            raise RuntimeError(f"{target} exists with other bytes")
        target.write_bytes(data)


def _read_lost_rows(data: bytes, ticker_column: str) -> list[tuple[str, str, str]]:
    """The map_gap rows of a classified lost-slot file as (symbol, session, file ticker)."""
    return [
        (r["symbol"], r["session"], r[ticker_column])
        for r in csv.DictReader(io.StringIO(data.decode()))
        if r["class"] == "map_gap"
    ]


@dataclass(frozen=True)
class ReconcileInputs:
    """The bytes of every file the coverage reconciliation reads, read once so the hash that is
    pinned and the rows that are judged are the same bytes."""

    lost_1d: bytes
    lost_5m: bytes
    coverage_summary: bytes
    hidden_1d: tuple[str, ...]

    @classmethod
    def read(cls, args: argparse.Namespace) -> ReconcileInputs:
        return cls(
            args.lost_1d.read_bytes(), args.lost_5m.read_bytes(),
            args.coverage_summary.read_bytes(), tuple(sorted(args.hidden_1d)),
        )  # fmt: skip

    def pins(self) -> dict[str, Any]:
        """What ``map_diff.json`` records under ``inputs`` and an install verifies."""
        return {
            "lost_1d_sha256": hashlib.sha256(self.lost_1d).hexdigest(),
            "lost_5m_sha256": hashlib.sha256(self.lost_5m).hexdigest(),
            "coverage_summary_sha256": hashlib.sha256(self.coverage_summary).hexdigest(),
            "hidden_1d": list(self.hidden_1d),
        }

    def rows(self) -> dict[str, list[tuple[str, str, str]]]:
        hidden = [tuple(h.split(":")) for h in self.hidden_1d]
        return {
            "1d": _read_lost_rows(self.lost_1d, "file_ticker") + hidden,
            "5m": _read_lost_rows(self.lost_5m, "alt_ticker"),
        }

    def expected(self) -> dict[str, Any]:
        return json.loads(self.coverage_summary)


def manifest_sha256(files: Mapping[str, bytes]) -> str:
    """One digest over every file of a map version, ``map_diff.json`` (which records the hashes
    of the spans, the pinned spans, the gap list and the reconciliation inputs) included. The
    directory name stays the gap list digest; this is the pin an install checks."""
    return hashlib.sha256(
        "".join(f"{n} {hashlib.sha256(files[n]).hexdigest()}\n" for n in sorted(files)).encode()
    ).hexdigest()


class TickerEntityMapDocumentary(_WriterBatch):
    """The --documentary run (module docstring): a new map version in a scratch directory. Reads
    the live spans; writes no table."""

    job_name = _JOB
    compute_version = "1.0.0"

    def __init__(self, db_dsn: str, args: argparse.Namespace, out_root: Path = _OUT_ROOT):
        super().__init__(db_dsn)
        self._args = args
        self._out_root = out_root

    async def execute(self, pool: asyncpg.Pool) -> None:
        args = self._args
        refuse_install_path(args.out, self._out_root)
        gap_bytes = (args.map_dir / "gap_list.csv").read_bytes()
        check_pinned_map(args.map_dir.name, gap_bytes, args.pinned_map_digest)
        placements = read_doc_placements(args.documentary.read_bytes(), args.documentary_sha256)
        regions = read_witness_regions(args.regions.read_bytes(), args.regions_sha256)
        async with pool.acquire() as conn:
            rows = await conn.fetch(_DOC_SPANS_SQL)
        old_spans = live_old_spans(rows)
        live_sha = hashlib.sha256(spans_csv(old_spans)).hexdigest()
        if args.pinned_spans_sha256 and args.pinned_spans_sha256 != live_sha:
            raise ValueError(f"live spans sha256 {live_sha} is not {args.pinned_spans_sha256}")
        result = plan_documentary_map(
            old_spans,
            read_gap_rows(gap_bytes),
            regions,
            placements,
            args.documentary_sha256,
            args.witness_archive_end,
        )
        reconcile = ReconcileInputs.read(args)
        reconciliation = reconcile_coverage(result.spans, reconcile.rows(), reconcile.expected())
        require_reconciled(reconciliation)
        inputs = {
            "pinned_map": args.map_dir.name,
            "pinned_map_gap_list_sha256": hashlib.sha256(gap_bytes).hexdigest(),
            "placements_sha256": args.documentary_sha256,
            "witness_spans_sha256": args.regions_sha256,
            "witness_archive_end": _iso(args.witness_archive_end),
            **reconcile.pins(),
        }
        name, files = render_documentary_map(
            old_spans, result, inputs, reconciliation, args.version_date
        )
        write_map_files(args.out / name, files)
        self.logger.info("ticker_entity_map.documentary_done", out=str(args.out / name))
        print(json.dumps({"out": str(args.out / name), "install_spans_sha256": manifest_sha256(files),
                          **json.loads(files["map_diff.json"])}, indent=2, sort_keys=True))  # fmt: skip


# ---------------------------------------------------------------------------------------------
# Install (design 8c, 2026-11-14): a scratch map version becomes the live ``ticker_event`` rows.
# ---------------------------------------------------------------------------------------------

INSTALL_REASON = "ticker_map_install"
ROLLBACK_REASON = "ticker_map_rollback"
PIT_KIND = "pit_anchor"  # the map_install lineage kind of a pit-anchor install
_PIT_RETIRE_IDENTIFIERS_SQL = """
UPDATE security_identifier SET retired_reason = $2
 WHERE symbol = ANY($1::text[]) AND retired_at IS NULL
RETURNING security_identifier_id
"""
_FOREIGN_SPANS_SQL = """
SELECT count(*) FROM ticker_event
 WHERE security_identifier_id = ANY($1::uuid[]) AND NOT (ticker_event_id = ANY($2::uuid[]))
"""
MAP_FILES = (
    "gap_list.csv", "spans.csv", "pinned_spans.csv", "span_accounting.csv", "map_diff.json",
)  # fmt: skip
_MAP_NAME = re.compile(r"^\d{8}_([0-9a-f]{12})$")
_ROLLED_BACK_ROOT = _REPO_ROOT / "data" / "ticker_entity_map_rolled_back"

SpanKey = tuple[str, str, date, date]  # symbol, ticker, start, end (date.max when open)


class InstallRefused(ValueError):
    """The install or rollback cannot proceed; nothing was written."""


@dataclass(frozen=True)
class MapFiles:
    """A scratch map directory, read and checked against its own recorded hashes."""

    name: str
    digest: str
    raw: Mapping[str, bytes]
    diff: Mapping[str, Any]

    @property
    def pinned_sha256(self) -> str:
        return hashlib.sha256(self.raw["pinned_spans.csv"]).hexdigest()

    @property
    def manifest_sha256(self) -> str:
        return manifest_sha256(self.raw)

    def require_pins(self, install_spans_sha256: str, reconcile: ReconcileInputs) -> None:
        """The install runs only on the map the lead pinned (every file of it) and on the
        reconciliation inputs the map was built from."""
        if self.manifest_sha256 != install_spans_sha256:
            raise InstallRefused(
                f"the map's files hash to {self.manifest_sha256}, --install-spans-sha256 says "
                f"{install_spans_sha256}"
            )
        recorded = self.diff.get("inputs", {})
        for key, value in reconcile.pins().items():
            if recorded.get(key) != value:
                raise InstallRefused(
                    f"reconciliation input {key} is {value!r}, the map recorded "
                    f"{recorded.get(key)!r}: rebuild the map with --documentary on these inputs"
                )


@dataclass(frozen=True)
class InstallPlan:
    status: str  # install | already_installed
    retire: tuple[tuple[SpanKey, str], ...]  # key, disposition of the old span
    insert: tuple[NewSpan, ...]
    live_before: int
    live_after: int
    new_keys: frozenset[SpanKey]

    @property
    def touched_symbols(self) -> set[str]:
        return {k[0] for k, _ in self.retire} | {s.symbol for s in self.insert}


@dataclass(frozen=True)
class HistoryRow:
    """One ``ticker_event`` row as the rollback reads it."""

    ticker_event_id: str
    security_identifier_id: Any
    symbol: str
    ticker: str
    start: date
    end: date | None
    reference_raw_id: str
    evidence: dict[str, Any]
    retired_reason: str | None

    @property
    def key(self) -> SpanKey:
        return (self.symbol, self.ticker, self.start, self.end or _OPEN)


@dataclass(frozen=True)
class RollbackPlan:
    install_id: str
    retire_ids: tuple[str, ...]  # the rows the install inserted, to retire
    restore: tuple[HistoryRow, ...]  # the rows the install retired, to insert back as copies
    pre_install_sha256: str
    map_dir: str
    # symbols whose instrument rows a pit install created: their identifiers retire with the spans
    new_symbols: tuple[str, ...] = ()


def require_reconciled(reconciliation: Mapping[str, Any] | None) -> None:
    """A map whose spans do not reproduce the lost-slot coverage counts is refused."""
    if not reconciliation:
        raise InstallRefused("the map carries no coverage reconciliation")
    bad = sorted(tf for tf, v in reconciliation.items() if not v["reconciles"])
    if bad:
        raise InstallRefused(f"coverage does not reconcile for {bad}: {reconciliation}")


def read_map_dir(path: Path) -> MapFiles:
    """The scratch map's files, refused unless the name, gap list digest and every hash its own
    ``map_diff.json`` records agree."""
    match = _MAP_NAME.match(path.name)
    if not match:
        raise InstallRefused(f"{path.name} is not a <YYYYMMDD>_<digest12> map directory")
    raw = {name: (path / name).read_bytes() for name in MAP_FILES}
    extra = sorted(p.name for p in path.iterdir() if p.name not in MAP_FILES)
    if extra:
        raise InstallRefused(f"{path} holds files that are not part of a map version: {extra}")
    doc = json.loads(raw["map_diff.json"])
    for name, field_name in (
        ("gap_list.csv", "gap_list_sha256"),
        ("spans.csv", "spans_sha256"),
        ("pinned_spans.csv", "pinned_spans_sha256"),
    ):
        if hashlib.sha256(raw[name]).hexdigest() != doc[field_name]:
            raise InstallRefused(f"{path / name} does not hash to {field_name} in map_diff.json")
    if not doc["gap_list_sha256"].startswith(match.group(1)):
        raise InstallRefused(f"{path.name} does not carry its gap list digest")
    return MapFiles(path.name, match.group(1), raw, doc)


def _span_rows(csv_bytes: bytes) -> dict[SpanKey, dict[str, str]]:
    listed = list(csv.DictReader(io.StringIO(csv_bytes.decode())))
    rows = {
        (r["symbol"], r["ticker"], date.fromisoformat(r["valid_from"]), _doc_date(r["valid_to"])): r
        for r in listed
    }
    if len(rows) != len(listed):
        raise InstallRefused("a span file holds a duplicate (symbol, ticker, valid_from, valid_to)")
    return rows


def verify_install_reconciliation(
    files: MapFiles,
    rows: Mapping[str, Sequence[tuple[str, str, str]]],
    expected: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    """Recompute the coverage reconciliation from the map's own ``spans.csv`` and the lost-slot
    inputs, refuse unless it holds and equals what the map recorded."""
    spans = [
        NewSpan(k[0], k[1], k[2], k[3], r["origin"], r["composite_figi"], "", "")
        for k, r in _span_rows(files.raw["spans.csv"]).items()
    ]
    recomputed = reconcile_coverage(spans, rows, expected)
    require_reconciled(recomputed)
    if files.diff.get("reconciliation") != recomputed:
        raise InstallRefused("the recomputed coverage reconciliation is not the one the map holds")
    return recomputed


def _require_installed_identity(
    files: MapFiles, live_old: Sequence[OldSpan], new_rows: Mapping[SpanKey, Mapping[str, str]]
) -> None:
    """Live rows that carry the map's keys count as installed only when they also carry its
    identifiers and, for every row the map added, this map's install lineage."""
    for s in live_old:
        row = new_rows[(s.symbol, s.ticker, s.start, s.end)]
        lineage = json.loads(s.evidence).get("map_install", {})
        if s.composite_figi != row["composite_figi"] or (
            row["origin"] != "kept" and lineage.get("map_digest") != files.digest
        ):
            raise InstallRefused(
                f"{s.symbol} {s.ticker} {s.start}: the live row has the map's dates but not its "
                "identifier or install lineage; it is not this map"
            )


def plan_install(
    files: MapFiles, live_old: Sequence[OldSpan], untouched: Collection[str]
) -> InstallPlan:
    """Retire the old spans the map cut and insert the spans it adds; the kept spans are not
    touched. Refuses when the live spans are not the pinned ones (drift), when the plan does not
    reconcile to ``span_accounting.csv`` and ``map_diff.json``, or when it touches a name in
    ``untouched``. A live set that already equals the map is a no-op."""
    live_keys = {(s.symbol, s.ticker, s.start, s.end) for s in live_old}
    new_rows = _span_rows(files.raw["spans.csv"])
    new_keys = frozenset(new_rows)
    if live_keys == new_keys:
        _require_installed_identity(files, live_old, new_rows)
        return InstallPlan("already_installed", (), (), len(live_keys), len(live_keys), new_keys)
    live_sha = hashlib.sha256(spans_csv(live_old)).hexdigest()
    if live_sha != files.pinned_sha256:
        raise InstallRefused(
            f"the live spans (sha256 {live_sha}) are not the map's pinned spans "
            f"({files.pinned_sha256}): the table moved since the map was built"
        )
    old_keys = set(_span_rows(files.raw["pinned_spans.csv"]))
    accounted = {
        (r["symbol"], r["ticker"], date.fromisoformat(r["valid_from"]), _doc_date(r["valid_to"])): r
        for r in csv.DictReader(io.StringIO(files.raw["span_accounting.csv"].decode()))
        if r["kind"] == "span"
    }
    retire_keys = old_keys - new_keys
    insert_keys = new_keys - old_keys
    cut = {k for k, r in accounted.items() if r["disposition"] != "kept"}
    diff = files.diff["diff"]
    if (
        set(accounted) != old_keys
        or cut != retire_keys
        or len(retire_keys) != diff["span_rows_removed"]
        or len(insert_keys) != diff["span_rows_added"]
        or len(new_keys) != diff["new_spans"]
        or len(old_keys) != diff["old_spans"]
    ):
        raise InstallRefused(
            "the span diff does not reconcile to span_accounting.csv/map_diff.json"
        )
    insert = tuple(
        NewSpan(
            k[0], k[1], k[2], k[3], new_rows[k]["origin"], new_rows[k]["composite_figi"],
            new_rows[k]["reference_raw_id"], new_rows[k]["evidence"],
        )
        for k in sorted(insert_keys)
    )  # fmt: skip
    if not insert:
        raise InstallRefused("the map inserts no rows: an install with no lineage cannot be undone")
    if any(s.origin == "kept" for s in insert):
        raise InstallRefused("a span the map marks kept is not among the live spans")
    plan = InstallPlan(
        "install",
        tuple((k, accounted[k]["disposition"]) for k in sorted(retire_keys)),
        insert,
        len(old_keys),
        len(new_keys),
        new_keys,
    )
    hit = sorted(plan.touched_symbols & set(untouched))
    if hit:
        raise InstallRefused(f"the plan touches names that must stay as they are: {hit}")
    if len(old_keys) - len(plan.retire) + len(plan.insert) != len(new_keys):
        raise InstallRefused("row balance: live - retired + inserted is not the map's span count")
    return plan


def verify_balance(plan: InstallPlan, live_after: Collection[SpanKey]) -> None:
    """After the writes, before the commit: the live rows are exactly the map's spans."""
    keys = set(live_after)
    if len(live_after) != plan.live_after or keys != plan.new_keys:
        raise InstallRefused(
            f"row balance: {len(live_after)} live rows after the writes, the map has "
            f"{plan.live_after}; {len(keys - plan.new_keys)} extra, "
            f"{len(plan.new_keys - keys)} missing"
        )


def new_install_id(digest: str, now: datetime) -> str:
    return f"{digest}-{now:%Y%m%dT%H%M%SZ}"


def content_sha256(rows: Sequence[Mapping[str, Any]]) -> str:
    """Hash of a live span set by content, not by row id or recorded_at: what a rollback must
    reproduce."""
    lines = sorted(
        "|".join(
            (
                r["symbol"], r["ticker"], r["valid_from"].isoformat(),
                r["valid_to"].isoformat() if r["valid_to"] else "",
                str(r["security_identifier_id"]), str(r["reference_raw_id"]),
                canonical_json(r["evidence"]),
            )
        )
        for r in rows
    )  # fmt: skip
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()


def install_evidence(span: NewSpan, lineage: Mapping[str, Any]) -> str:
    """The new row's evidence: the map's own, plus the install lineage under ``map_install``."""
    body = json.loads(span.evidence)
    if "map_install" in body:
        raise InstallRefused(f"{span.symbol} {span.ticker}: evidence already holds map_install")
    return canonical_json({**body, "map_install": {**lineage, "origin": span.origin}})


def retire_reason(install_id: str, digest: str, disposition: str) -> str:
    return f"{INSTALL_REASON} {install_id} map {digest}: old span {disposition}"


def _install_new_symbols(
    lineage: Mapping[str, Any], inserted: Sequence[HistoryRow]
) -> tuple[str, ...]:
    """The symbols whose identifiers a pit install created and a rollback retires. A P1 span sits
    on an existing instrument whose identifier the install did not create, so the lineage names
    them; an install recorded before P1 has no list and created every symbol it wrote."""
    if lineage.get("kind") != PIT_KIND:
        return ()
    if "new_symbols" in lineage:
        return tuple(sorted(lineage["new_symbols"]))
    return tuple(sorted({r.symbol for r in inserted}))


def plan_rollback(install_id: str, rows: Sequence[HistoryRow]) -> RollbackPlan:
    """Undo an install: retire the rows it inserted and insert back copies of the rows it
    retired (same content, new ids and a new recorded_at: the copy is recorded when restored). Refuses unless the table still holds exactly the install's result (a later install
    or amendment must be rolled back first)."""
    mark = f"{INSTALL_REASON} {install_id} "
    inserted = [
        r for r in rows if r.evidence.get("map_install", {}).get("install_id") == install_id
    ]
    live_inserted = [r for r in inserted if r.retired_reason is None]
    retired = [r for r in rows if r.retired_reason and r.retired_reason.startswith(mark)]
    if not inserted:
        raise InstallRefused(f"no rows were inserted by install {install_id}")
    lineage = {k: v for k, v in inserted[0].evidence["map_install"].items() if k != "origin"}
    if any(
        {k: v for k, v in r.evidence["map_install"].items() if k != "origin"} != lineage
        for r in inserted
    ):
        raise InstallRefused(f"install {install_id}: rows carry inconsistent lineage")
    if len(retired) != lineage["rows_retired"]:
        raise InstallRefused(
            f"install {install_id} retired {len(retired)} rows now, {lineage['rows_retired']} "
            "recorded: it was already rolled back or the history is damaged"
        )
    if len(live_inserted) != lineage["rows_inserted"]:
        raise InstallRefused(
            f"only {len(live_inserted)} of the {lineage['rows_inserted']} rows install "
            f"{install_id} inserted are live: it was already rolled back, or a later change retired them "
            "(roll that back first)"
        )
    ended = sorted(r.symbol for r in live_inserted if "span_close" in r.evidence)
    if ended:
        raise InstallRefused(
            f"install {install_id}: {ended} have a span ended by --end-span; rolling back would "
            "undo that ruling unsaid, so reopen those spans first (--valid-to open)"
        )
    return RollbackPlan(
        install_id,
        tuple(r.ticker_event_id for r in live_inserted),
        tuple(sorted(retired, key=lambda r: r.key)),
        lineage["pre_install_sha256"],
        lineage["map_dir"],
        _install_new_symbols(lineage, live_inserted),
    )


def check_install_target(target: Path, raw: Mapping[str, bytes]) -> bool:
    """True when ``target`` already holds exactly the map (nothing to copy); False when absent;
    refuses when it exists with other content."""
    if not target.exists():
        return False
    held = {p.name: p.read_bytes() for p in target.iterdir() if p.is_file()}
    if held != dict(raw):
        raise InstallRefused(f"{target} exists with content other than this map")
    return True


_INSTALL_ROWS_SQL = """
SELECT ticker_event_id::text AS id, security_identifier_id, symbol, ticker, valid_from, valid_to,
       reference_raw_id::text AS reference_raw_id, evidence, retired_reason
  FROM ticker_event
 WHERE vendor = 'massive'
   AND (evidence->'map_install'->>'install_id' = $1 OR starts_with(retired_reason, $2))
"""
_RETIRE_SQL = """
UPDATE ticker_event SET retired_reason = u.reason
  FROM unnest($1::uuid[], $2::text[]) AS u(id, reason)
 WHERE ticker_event.ticker_event_id = u.id AND ticker_event.retired_at IS NULL
"""
_LOCK_SQL = "LOCK TABLE ticker_event IN SHARE ROW EXCLUSIVE MODE"
_LIVE_SQL = """
SELECT symbol, ticker, valid_from, valid_to, security_identifier_id,
       reference_raw_id::text AS reference_raw_id, evidence
  FROM ticker_event_current WHERE vendor = 'massive'
"""


# A Massive load cites every ticker_event id it loaded under in ``ohlcv_load.detail``
# (``"ticker_events": {"<id>": "<ticker>"}``, ops_massive_load lineage).
_LOADS_CITING_SQL = """
SELECT symbol, count(*)::int AS loads FROM ohlcv_load
 WHERE caller LIKE 'massive%' AND symbol = ANY($1::text[])
   AND EXISTS (SELECT 1 FROM unnest($2::text[]) AS u(id) WHERE position(u.id IN detail) > 0)
 GROUP BY symbol
"""
_RECENT_MASSIVE_LOAD_SQL = """
SELECT count(*)::int FROM ohlcv_load
 WHERE caller LIKE 'massive%' AND loaded_at > clock_timestamp() - make_interval(mins => $1)
"""
# An interlock on the procedure, not a tunable: a Massive load writes under the spans an install
# retires, and a knob here would invite loosening it after seeing a refusal.
_MASSIVE_QUIET_MINUTES = 30
# The loader itself and the nightly leaf, which runs the loader in-process under its own argv.
_MASSIVE_LOAD_MODULES = (
    b"scripts.ops.bars.ops_massive_load",
    b"scripts.ops.bars.ops_massive_nightly",
)
_MASSIVE_LOAD_FILES = (b"ops_massive_load.py", b"ops_massive_nightly.py")


def massive_load_pids() -> list[int]:
    """Python processes on this host running the Massive loader, by module or script argument
    (this process excluded; an editor or ``tail`` that merely names the file does not count)."""
    found = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit() or int(entry.name) == os.getpid():
            continue
        try:
            argv = (entry / "cmdline").read_bytes().split(b"\0")
        except OSError:
            continue  # the process ended between the listing and the read
        if b"python" in os.path.basename(argv[0]) and any(
            a in _MASSIVE_LOAD_MODULES or os.path.basename(a) in _MASSIVE_LOAD_FILES
            for a in argv[1:]
        ):
            found.append(int(entry.name))
    return found


async def require_massive_quiet(conn: asyncpg.Connection) -> None:
    """No Massive load runs during an install or rollback: it would write raw under spans the
    run retires. Refuses on a visible loader process or a Massive load row of the last minutes."""
    pids = massive_load_pids()
    if pids:
        raise InstallRefused(f"ops_massive_load is running (pids {pids}); stop it first")
    recent = await conn.fetchval(_RECENT_MASSIVE_LOAD_SQL, _MASSIVE_QUIET_MINUTES)
    if recent:
        raise InstallRefused(
            f"{recent} Massive load rows were written in the last {_MASSIVE_QUIET_MINUTES} "
            "minutes: wait until the loader has been quiet that long"
        )


async def loads_citing(
    conn: asyncpg.Connection, spans: Sequence[tuple[str, str]]
) -> dict[str, int]:
    """Massive load rows whose detail cites any of the ``(symbol, ticker_event_id)`` spans,
    counted per symbol."""
    if not spans:
        return {}
    rows = await conn.fetch(
        _LOADS_CITING_SQL, sorted({s for s, _ in spans}), sorted({i for _, i in spans})
    )
    return {r["symbol"]: r["loads"] for r in rows}


def _row_key(r: Mapping[str, Any]) -> SpanKey:
    return (r["symbol"], r["ticker"], r["valid_from"], r["valid_to"] or _OPEN)


async def _retire(conn: asyncpg.Connection, ids: Sequence[Any], reasons: Sequence[str]) -> None:
    status = await conn.execute(_RETIRE_SQL, list(ids), list(reasons))
    if status != f"UPDATE {len(ids)}":
        raise InstallRefused(f"{status} rows retired, expected {len(ids)}")


def _stage(staging: Path, raw: Mapping[str, bytes]) -> None:
    shutil.rmtree(staging, ignore_errors=True)
    write_map_files(staging, raw)


def _install_report(
    plan: InstallPlan, files: MapFiles, install_id: str, apply: bool
) -> dict[str, Any]:
    return {
        "mode": "install", "apply": apply, "install_id": install_id, "map": files.name,
        "status": plan.status, "pinned_spans_sha256": files.pinned_sha256,
        "balance": {"live_before": plan.live_before, "retire": len(plan.retire),
                    "insert": len(plan.insert), "live_after_expected": plan.live_after},
        "retire_by_disposition": dict(Counter(d for _, d in plan.retire)),
        "insert_by_origin": dict(Counter(s.origin for s in plan.insert)),
        "names_touched": sorted(plan.touched_symbols),
        "retire": [[k[0], k[1], k[2].isoformat(), _iso(k[3]), d] for k, d in plan.retire],
        "insert": [[s.symbol, s.ticker, s.start.isoformat(), _iso(s.end), s.origin]
                   for s in plan.insert],
    }  # fmt: skip


class TickerEntityMapInstaller(_WriterBatch):
    """The --install and --rollback runs (module docstring). One transaction on one connection,
    a table lock for its whole length, rehearsal (rolled back) unless --apply."""

    job_name = _JOB
    compute_version = "1.0.0"

    def __init__(self, db_dsn: str, args: argparse.Namespace, out_root: Path = _OUT_ROOT,
                 rolled_back_root: Path = _ROLLED_BACK_ROOT):  # fmt: skip
        super().__init__(db_dsn)
        self._args = args
        self._apply = args.apply
        self._out_root = out_root
        self._rolled_back_root = rolled_back_root

    async def execute(self, pool: asyncpg.Pool) -> None:
        report = await (self._rollback(pool) if self._args.rollback else self._install(pool))
        self.logger.info(
            "ticker_entity_map.install_done", mode=report["mode"], outcome=report["outcome"]
        )
        print(json.dumps(report, indent=2, sort_keys=True, default=str))

    def _verified_map(self) -> MapFiles:
        args = self._args
        files = read_map_dir(args.install)
        if files.digest != args.install_digest:
            raise InstallRefused(
                f"the map is {files.digest}, --install-digest says {args.install_digest}"
            )
        reconcile = ReconcileInputs.read(args)
        files.require_pins(args.install_spans_sha256, reconcile)
        verify_install_reconciliation(files, reconcile.rows(), reconcile.expected())
        return files

    async def _install(self, pool: asyncpg.Pool) -> dict[str, Any]:
        files = self._verified_map()
        untouched = [s for s in self._args.untouched.split(",") if s]
        target = self._out_root / files.name
        present = check_install_target(target, files.raw)
        install_id = new_install_id(files.digest, datetime.now(UTC))
        staging = self._out_root.parent / f".staging_{install_id}"
        pre_sha = ""
        outcome = "no_op"
        copy = self._apply and not present
        if copy:
            _stage(staging, files.raw)
        async with pool.acquire() as conn:
            try:
                async with conn.transaction():
                    await conn.execute(_LOCK_SQL)
                    rows = await conn.fetch(_DOC_SPANS_SQL)
                    plan = plan_install(files, live_old_spans(rows), untouched)
                    report = _install_report(plan, files, install_id, self._apply)
                    if plan.status == "already_installed":
                        raise _Rehearsal  # writes nothing: no quiet loader needed
                    await require_massive_quiet(conn)
                    ids = {_row_key(r): r["ticker_event_id"] for r in rows}
                    # the same query and hash the rollback reads: every live row, identifier or not
                    pre_sha = content_sha256(await conn.fetch(_LIVE_SQL))
                    report["loaded_under_retired_spans"] = await loads_citing(
                        conn, [(k[0], str(ids[k])) for k, _ in plan.retire]
                    )
                    lineage = {
                        "install_id": install_id, "map_digest": files.digest,
                        "map_dir": files.name, "pre_install_sha256": pre_sha,
                        "rows_retired": len(plan.retire), "rows_inserted": len(plan.insert),
                    }  # fmt: skip
                    await _retire(
                        conn,
                        [ids[k] for k, _ in plan.retire],
                        [retire_reason(install_id, files.digest, d) for _, d in plan.retire],
                    )
                    await self._insert(conn, plan, lineage)
                    live_after = await conn.fetch(_DOC_SPANS_SQL)
                    verify_balance(plan, [_row_key(r) for r in live_after])
                    if not self._apply:
                        raise _Rehearsal
                outcome = "installed"
            except _Rehearsal:
                if plan.status != "already_installed":
                    outcome = "rolled_back"
            except BaseException:
                shutil.rmtree(staging, ignore_errors=True)
                raise
        if copy and outcome in ("installed", "no_op"):
            # the commit is done: name the install before the directory move can fail
            self.logger.info("ticker_entity_map.install_committed", install_id=install_id)
            try:
                self._out_root.mkdir(parents=True, exist_ok=True)
                os.rename(staging, target)
            except OSError as error:
                raise RuntimeError(
                    f"install {install_id} is committed but {target} was not written ({error}); "
                    "rerun the same install to copy the directory, or --rollback it"
                ) from error
        elif copy:
            shutil.rmtree(staging, ignore_errors=True)
        return {**report, "outcome": outcome, "pre_install_sha256": pre_sha,
                "map_dir_installed": str(target) if copy and outcome != "rolled_back" else None}  # fmt: skip

    async def _insert(
        self, conn: asyncpg.Connection, plan: InstallPlan, lineage: Mapping[str, Any]
    ) -> None:
        sids = {
            (r["symbol"], r["value"]): r["security_identifier_id"]
            for r in await conn.fetch(_AMEND_IDS_SQL)
            if r["scheme"] == SPAN_SCHEME
        }
        overview = {r["symbol"]: r["id"] for r in await conn.fetch(_AMEND_OVERVIEW_SQL)}
        spans = plan.insert
        missing = [
            (s.symbol, s.composite_figi) for s in spans if (s.symbol, s.composite_figi) not in sids
        ]
        if missing:
            raise InstallRefused(f"no live {SPAN_SCHEME} identifier for {missing}")
        absent = sorted({s.symbol for s in spans if not s.reference_raw_id} - overview.keys())
        if absent:
            raise InstallRefused(f"no captured overview answer to cite for {absent}")
        await conn.execute(
            _INSERT_SPANS_SQL,
            [sids[(s.symbol, s.composite_figi)] for s in spans],
            [s.symbol for s in spans],
            [s.ticker for s in spans],
            [s.start for s in spans],
            [None if s.end == _OPEN else s.end for s in spans],
            [s.reference_raw_id or overview[s.symbol] for s in spans],
            [install_evidence(s, lineage) for s in spans],
        )

    async def _rollback(self, pool: asyncpg.Pool) -> dict[str, Any]:
        install_id = self._args.rollback
        async with pool.acquire() as conn:
            try:
                async with conn.transaction():
                    report = await rollback_in_transaction(
                        conn, install_id, self._args.accept_loaded_rows
                    )
                    if not self._apply:
                        raise _Rehearsal
                outcome = "rolled_back_install"
            except _Rehearsal:
                outcome = "rehearsed_rollback"
        if outcome == "rolled_back_install":
            source = self._out_root / report["map_dir"]
            if source.exists():
                self._rolled_back_root.mkdir(parents=True, exist_ok=True)
                os.rename(source, self._rolled_back_root / f"{report['map_dir']}__{install_id}")
        return {"mode": "rollback", "apply": self._apply, "outcome": outcome, **report}


async def retire_install_identifiers(
    conn: asyncpg.Connection, symbols: Sequence[str], span_ids: Sequence[str], reason: str
) -> int:
    """Retire the identifiers of a pit install's symbols. The retire matches by symbol, so it must
    not take an identifier the install did not create: every span on a retired identifier is one
    of ``span_ids`` (the spans the rollback just retired), else the transaction is refused."""
    retired = [
        r["security_identifier_id"]
        for r in await conn.fetch(_PIT_RETIRE_IDENTIFIERS_SQL, list(symbols), reason)
    ]
    foreign = await conn.fetchval(_FOREIGN_SPANS_SQL, retired, list(span_ids))
    if foreign:
        raise InstallRefused(
            f"rollback would retire identifiers that {foreign} spans outside the install still "
            "use; nothing was written"
        )
    return len(retired)


async def rollback_in_transaction(
    conn: asyncpg.Connection, install_id: str, accept_loaded_rows: bool
) -> dict[str, Any]:
    """The body of ``--rollback``, inside the caller's transaction and table lock: retire the rows
    the install inserted (a pit install's identifiers after its spans, the trigger refuses an
    identifier a live span still uses), insert back the rows it retired, and refuse unless the
    live rows then hash to the pre-install value. The pit install's rehearsal runs this inside
    its own transaction to prove the rollback before it rolls everything back."""
    await conn.execute(_LOCK_SQL)
    await require_massive_quiet(conn)
    rows = [
        HistoryRow(r["id"], r["security_identifier_id"], r["symbol"], r["ticker"],
                   r["valid_from"], r["valid_to"], r["reference_raw_id"],
                   r["evidence"], r["retired_reason"])
        for r in await conn.fetch(_INSTALL_ROWS_SQL, install_id, f"{INSTALL_REASON} {install_id} ")
    ]  # fmt: skip
    plan = plan_rollback(install_id, rows)
    # every row the install inserted, the ones an end and reopen replaced included
    loaded = await loads_citing(
        conn,
        [
            (r.symbol, r.ticker_event_id)
            for r in rows
            if r.evidence.get("map_install", {}).get("install_id") == install_id
        ],
    )
    if loaded and not accept_loaded_rows:
        raise InstallRefused(
            f"Massive load rows cite spans this install inserted: {loaded}; "
            "rolling back leaves that raw under retired spans. Read the "
            "counts, pass --accept-loaded-rows, then reload that raw under the "
            "restored spans"
        )
    live_before = await conn.fetch(_LIVE_SQL)
    before_keys = {_row_key(r) for r in live_before}
    reason = f"{ROLLBACK_REASON} {install_id}: restores the rows it retired"
    await _retire(conn, plan.retire_ids, [reason] * len(plan.retire_ids))
    await conn.execute(
        _INSERT_SPANS_SQL,
        [r.security_identifier_id for r in plan.restore],
        [r.symbol for r in plan.restore],
        [r.ticker for r in plan.restore],
        [r.start for r in plan.restore],
        [r.end for r in plan.restore],
        [r.reference_raw_id for r in plan.restore],
        [canonical_json(r.evidence) for r in plan.restore],
    )
    identifiers_retired = 0
    if plan.new_symbols:
        identifiers_retired = await retire_install_identifiers(
            conn,
            plan.new_symbols,
            # every row of the install, the ones an end and reopen replaced included
            [
                r.ticker_event_id
                for r in rows
                if r.evidence.get("map_install", {}).get("install_id") == install_id
            ],
            reason,
        )
    live_after = await conn.fetch(_LIVE_SQL)
    inserted_keys = {r.key for r in rows if r.ticker_event_id in plan.retire_ids}
    expected = (before_keys - inserted_keys) | {r.key for r in plan.restore}
    after_sha = content_sha256(live_after)
    after_keys = [_row_key(r) for r in live_after]
    if set(after_keys) != expected or len(after_keys) != len(expected):
        raise InstallRefused("rollback row balance does not reconcile")
    if after_sha != plan.pre_install_sha256:
        raise InstallRefused(
            f"the rows after the rollback (sha256 {after_sha}) are not the rows "
            f"before the install ({plan.pre_install_sha256})"
        )
    return {
        "install_id": install_id, "map_dir": plan.map_dir, "rows_retired": len(plan.retire_ids),
        "rows_restored": len(plan.restore), "identifiers_retired": identifiers_retired,
        "live_before": len(live_before), "live_after": len(live_after),
        "post_rollback_sha256": after_sha, "pre_install_sha256": plan.pre_install_sha256,
        "loaded_rows_citing_inserted": loaded, "accepted_loaded_rows": bool(loaded),
    }  # fmt: skip


SPAN_END_REASON = "ticker_span_end"
_OPEN_END = "open"
_SPAN_ROWS_SQL = """
SELECT ticker_event_id::text AS id, security_identifier_id, symbol, ticker, valid_from, valid_to,
       reference_raw_id::text AS reference_raw_id, evidence
  FROM ticker_event_current
 WHERE vendor = 'massive' AND symbol = $1 AND ticker = $2
 ORDER BY valid_from
"""
# every vendor: after the span ends, a vendor asked by ticker may also have served the other security
_RAW_FROM_SQL = """
SELECT vendor, timeframe, count(*)::int AS bars,
       min(("timestamp" AT TIME ZONE 'UTC')::date) AS first,
       max(("timestamp" AT TIME ZONE 'UTC')::date) AS last
  FROM ohlcv_raw
 WHERE symbol = $1 AND "timestamp" >= ($2::date::timestamp AT TIME ZONE 'UTC')
 GROUP BY vendor, timeframe ORDER BY vendor, timeframe
"""
_CANONICAL_FROM_SQL = """
SELECT timeframe, count(*)::int AS bars
  FROM market_data_ohlcv_tradeable
 WHERE symbol = $1 AND "timestamp" >= ($2::date::timestamp AT TIME ZONE 'UTC')
 GROUP BY timeframe ORDER BY timeframe
"""


# The newest loaded active page that lists the ticker under an identifier the name holds.
_LISTED_AS_SQL = """
SELECT r.reference_raw_id::text AS id, i.scheme
  FROM reference_raw r
  CROSS JOIN LATERAL jsonb_array_elements(r.body->'results') AS listed
  JOIN security_identifier_current i
    ON i.symbol = $1 AND i.valid_to IS NULL
   AND i.scheme IN ('share_class_figi', 'composite_figi')
   AND listed->>i.scheme = i.value
 WHERE r.vendor = 'massive' AND r.endpoint = 'tickers_active' AND listed->>'ticker' = $2
 ORDER BY r.served_at DESC, i.scheme DESC
 LIMIT 1
"""


async def end_span_in_transaction(
    conn: asyncpg.Connection,
    symbol: str,
    ticker: str,
    valid_to: date | None,
    reason: str,
    accept_loaded_rows: bool = False,
) -> dict[str, Any]:
    """The body of ``--end-span``, inside the caller's transaction."""
    await conn.execute(_LOCK_SQL)
    await require_massive_quiet(conn)
    return await _end_span(
        conn, symbol, ticker, valid_to, reason, accept_loaded_rows=accept_loaded_rows
    )


_CITING_ROWS_SQL = """
SELECT load_id::text AS load_id, caller, loaded_at FROM ohlcv_load
 WHERE caller LIKE 'massive%' AND symbol = $1
   AND EXISTS (SELECT 1 FROM unnest($2::text[]) AS u(id) WHERE position(u.id IN detail) > 0)
 ORDER BY loaded_at, load_id
"""
# an end or a reopen retires a row and writes a copy under a new id, so loads may cite any of them
_SPAN_IDS_SQL = """
SELECT ticker_event_id::text AS id FROM ticker_event
 WHERE vendor = 'massive' AND symbol = $1 AND ticker = $2 AND valid_from >= $3
   AND ($4::date IS NULL OR valid_from < $4)
"""


async def _loaded_under(
    conn: asyncpg.Connection,
    symbol: str,
    ticker: str,
    since: date,
    accept: bool,
    until: date | None = None,
) -> list[dict[str, str]]:
    """The load rows that cite any row, retired ones included, of the name's ``ticker`` spans from
    ``since`` on (and starting before ``until``); refuses on any unless accepted."""
    ids = [r["id"] for r in await conn.fetch(_SPAN_IDS_SQL, symbol, ticker, since, until)]
    rows = [
        {
            "load_id": r["load_id"],
            "caller": r["caller"],
            "loaded_at": r["loaded_at"].isoformat(),
        }
        for r in await conn.fetch(_CITING_ROWS_SQL, symbol, ids)
    ]
    if rows and not accept:
        raise InstallRefused(
            f"{symbol}: {len(rows)} loads used its {ticker} span; their bars would stay under "
            "the name. Read them, pass --accept-loaded-rows"
        )
    return rows


_LISTING_SQL = """
SELECT r.reference_raw_id::text AS id, (r.served_at AT TIME ZONE 'UTC')::date AS captured,
       listed->>'composite_figi' AS composite_figi,
       listed->>'share_class_figi' AS share_class_figi, listed->>'cik' AS cik
  FROM reference_raw r
  CROSS JOIN LATERAL jsonb_array_elements(r.body->'results') AS listed
 WHERE r.vendor = 'massive' AND r.endpoint = 'tickers_active' AND listed->>'ticker' = $1
   AND r.manifest_path = (
       SELECT manifest_path FROM reference_raw
        WHERE vendor = 'massive' AND endpoint = 'tickers_active'
        ORDER BY served_at DESC LIMIT 1)
 LIMIT 1
"""
# the earliest loaded capture that lists the ticker under what matched
_FIRST_CONFIRMED_SQL = """
SELECT min((r.served_at AT TIME ZONE 'UTC')::date)
  FROM reference_raw r
  CROSS JOIN LATERAL jsonb_array_elements(r.body->'results') AS listed
 WHERE r.vendor = 'massive' AND r.endpoint = 'tickers_active' AND listed->>'ticker' = $1
   AND (listed->>'composite_figi' = $2 OR listed->>'share_class_figi' = $3
        OR (listed->>'composite_figi' IS NULL AND listed->>'share_class_figi' IS NULL
            AND lpad(listed->>'cik', 10, '0') = $4))
"""
# a loaded capture since the start that lists the ticker under something the newest one does not
_OTHER_HOLDER_SQL = """
SELECT min((r.served_at AT TIME ZONE 'UTC')::date)
  FROM reference_raw r
  CROSS JOIN LATERAL jsonb_array_elements(r.body->'results') AS listed
 WHERE r.vendor = 'massive' AND r.endpoint = 'tickers_active' AND listed->>'ticker' = $1
   AND (r.served_at AT TIME ZONE 'UTC')::date >= $2
   AND ($6::date IS NULL OR (r.served_at AT TIME ZONE 'UTC')::date < $6)
   AND (listed->>'composite_figi' <> $3 OR listed->>'share_class_figi' <> $4
        OR lpad(listed->>'cik', 10, '0') <> lpad($5, 10, '0'))
"""
# a closed span's listing: the newest delisted list's records of the ticker, and the last capture
# taken inside the span that listed it
_DELISTED_LISTING_SQL = """
SELECT r.reference_raw_id::text AS id, (listed->>'delisted_utc')::timestamptz AS delisted_utc,
       listed->>'composite_figi' AS composite_figi,
       listed->>'share_class_figi' AS share_class_figi, listed->>'cik' AS cik
  FROM reference_raw r
  CROSS JOIN LATERAL jsonb_array_elements(r.body->'results') AS listed
 WHERE r.vendor = 'massive' AND r.endpoint = 'tickers_delisted' AND listed->>'ticker' = $1
   AND r.manifest_path = (
       SELECT manifest_path FROM reference_raw
        WHERE vendor = 'massive' AND endpoint = 'tickers_delisted'
        ORDER BY served_at DESC LIMIT 1)
 ORDER BY 2
"""
_CAPTURE_INSIDE_SQL = """
SELECT r.reference_raw_id::text AS id, listed->>'composite_figi' AS composite_figi,
       listed->>'share_class_figi' AS share_class_figi, listed->>'cik' AS cik
  FROM reference_raw r
  CROSS JOIN LATERAL jsonb_array_elements(r.body->'results') AS listed
 WHERE r.vendor = 'massive' AND r.endpoint = 'tickers_active' AND listed->>'ticker' = $1
   AND (r.served_at AT TIME ZONE 'UTC')::date >= $2
   AND (r.served_at AT TIME ZONE 'UTC')::date < $3
 ORDER BY r.served_at DESC
 LIMIT 1
"""
# captures from a closed span's end on that list its security: a span that should have gone on
_LISTED_AFTER_SQL = """
SELECT listed->>'ticker' AS ticker, min((r.served_at AT TIME ZONE 'UTC')::date) AS first_capture
  FROM reference_raw r
  CROSS JOIN LATERAL jsonb_array_elements(r.body->'results') AS listed
 WHERE r.vendor = 'massive' AND r.endpoint = 'tickers_active'
   AND (r.served_at AT TIME ZONE 'UTC')::date >= $1
   AND (listed->>'composite_figi' = $2 OR listed->>'share_class_figi' = $3
        OR (listed->>'ticker' = $4 AND lpad(listed->>'cik', 10, '0') = lpad($5, 10, '0')))
 GROUP BY 1 ORDER BY 2, 1
"""
_OWN_SPAN_FROM_SQL = """
SELECT 1 FROM ticker_event_current
 WHERE vendor = 'massive' AND symbol = $1 AND ticker = $2 AND valid_from = $3
"""
_FIGI_ELSEWHERE_SQL = """
SELECT DISTINCT symbol FROM security_identifier_current
 WHERE symbol <> $1 AND ((scheme = 'composite_figi' AND value = $2)
                      OR (scheme = 'share_class_figi' AND value = $3)
                      OR (scheme = 'cik_ticker' AND value = $4))
 ORDER BY symbol
"""
# every month-end active list's record of the ticker: who held it, and when
_MONTH_END_SQL = """
SELECT split_part(r.request_key, '@', 1)::date AS as_of, r.reference_raw_id::text AS id,
       listed->>'composite_figi' AS composite_figi,
       listed->>'share_class_figi' AS share_class_figi, listed->>'cik' AS cik
  FROM reference_raw r
  CROSS JOIN LATERAL jsonb_array_elements(r.body->'results') AS listed
 WHERE r.vendor = 'massive' AND r.endpoint = 'pit_snapshots' AND r.request_key LIKE '%@active'
   AND listed->>'ticker' = $1
 ORDER BY 1
"""
_NAME_IDENTIFIERS_SQL = """
SELECT security_identifier_id, scheme, value, valid_to FROM security_identifier_current
 WHERE symbol = $1 ORDER BY valid_from
"""
_OPEN_IDENTIFIER_SQL = """
INSERT INTO security_identifier (symbol, scheme, value, valid_from, reference_raw_id, valid_to)
VALUES ($1, $2, $3, $4, $5, $6) RETURNING security_identifier_id
"""
_RETIRE_IDENTIFIERS_BY_ID_SQL = """
UPDATE security_identifier SET retired_reason = $2
 WHERE security_identifier_id = ANY($1::uuid[]) AND retired_at IS NULL
"""
# the scheme a span hangs on, most specific first
_DAY_LOOKBACK = timedelta(days=14)  # covers a holiday week
_ATTACH_ORDER = (SPAN_SCHEME, "share_class_figi", pit.CIK_TICKER)


def match_listing(
    listed: Mapping[str, Any],
    held: Collection[Mapping[str, Any]],
    ticker: str,
    identity_proof: str,
) -> tuple[list[Mapping[str, Any]], str, dict[str, str]]:
    """(the name's identifiers to hang the span on, what matched, what the listing says that the
    name never held). Any identifier both sides carry that differs means another security, and no
    proof overrides it. A FIGI match confirms. A CIK is shared by every security of an issuer, so
    it confirms alone only a listing with no FIGI under the very ticker the held CIK was keyed
    with. Anything else needs a written proof of identity."""
    newest = {r["scheme"]: r for r in held}  # held is in valid_from order
    figis = {k: listed[k] for k in ("composite_figi", "share_class_figi") if listed[k]}
    says = dict(figis)
    if str(listed["cik"] or "").isdigit():
        says[pit.CIK_TICKER] = f"{int(listed['cik']):010d}"
    # a held cik_ticker is ``cik:ticker``
    differs = {
        k: v for k, v in says.items() if k in newest and newest[k]["value"].split(":")[0] != v
    }
    if differs:
        raise InstallRefused(f"{ticker} is listed under {differs}: another security")
    unmatched = {k: v for k, v in says.items() if k not in newest}
    found = [newest[k] for k in _ATTACH_ORDER if k in says and k in newest]
    confirmed = any(r["scheme"] in figis for r in found) or (
        not figis and bool(found) and found[0]["value"] == f"{says[pit.CIK_TICKER]}:{ticker}"
    )
    if confirmed:
        return found, found[0]["scheme"], unmatched
    found = found or [newest[k] for k in _ATTACH_ORDER if k in newest][:1]
    if not identity_proof or not found:
        raise InstallRefused(
            f"{ticker} is not confirmed by an identifier the name holds (listed, never held: "
            f"{unmatched or 'nothing'}): a hand comparison opens it, write it in --identity-proof"
        )
    return found, "hand_proof", unmatched


_MONTH_END_DATES_SQL = """
SELECT DISTINCT split_part(request_key, '@', 1)::date AS as_of FROM reference_raw
 WHERE vendor = 'massive' AND endpoint = 'pit_snapshots' AND request_key LIKE '%@active'
 ORDER BY 1
"""


_IDENTITY_KEYS = ("composite_figi", "share_class_figi", "cik")


def _identity(record: Mapping[str, Any]) -> dict[str, str | None]:
    cik = str(record["cik"] or "")
    return {
        "composite_figi": record["composite_figi"],
        "share_class_figi": record["share_class_figi"],
        "cik": f"{int(cik):010d}" if cik.isdigit() else None,
    }


def _same_security(listed: Mapping[str, Any], other: Mapping[str, Any]) -> bool | None:
    """Whether two records of one ticker are one security, None where nothing compares. The share
    class decides; a composite FIGI alone does not, since the lists contradict the newer records
    on it for the same company."""
    a, b = _identity(listed), _identity(other)
    if a["share_class_figi"] and b["share_class_figi"]:
        return a["share_class_figi"] == b["share_class_figi"]
    if a["composite_figi"] and a["composite_figi"] == b["composite_figi"]:
        return True
    for key in ("cik", "composite_figi"):
        if a[key] and b[key]:
            return a[key] == b[key]
    return None


def _by_cik_only(listed: Mapping[str, Any], other: Mapping[str, Any]) -> bool:
    """A match that no FIGI carries: a CIK is shared by every security of an issuer."""
    a, b = _identity(listed), _identity(other)
    return not any(a[k] and a[k] == b[k] for k in ("composite_figi", "share_class_figi"))


def _last_unlike(
    listed: Mapping[str, Any], rows: Sequence[Mapping[str, Any]], verdict: bool | None
) -> dict[str, Any] | None:
    found = [r for r in rows if _same_security(listed, r) is verdict]
    return {"as_of": found[-1]["as_of"].isoformat(), **_identity(found[-1])} if found else None


def check_month_ends(
    ticker: str,
    listed: Mapping[str, Any],
    lists: Sequence[Mapping[str, Any]],
    dates: Sequence[date],
    valid_from: date,
    valid_to: date | None,
) -> tuple[dict[str, Any], dict[str, str], dict[str, Any]]:
    """(the listing with each identifier from the last month-end list inside the span that carries
    it, the raw row of each such identifier, what the lists say). ``lists`` are the ticker's
    records, ``dates`` every month-end captured. Refuses another security inside the span."""

    def covered(day: date) -> bool:
        return day >= valid_from and (valid_to is None or day < valid_to)

    inside = [r for r in lists if covered(r["as_of"])]
    for row in inside:
        if _same_security(listed, row) is False:
            raise InstallRefused(
                f"the {row['as_of']} month-end list holds another security as {ticker}: "
                f"{_identity(row)}"
            )
    record = _identity(listed)
    same = [r for r in inside if _same_security(listed, r)]
    before = [r for r in lists if r["as_of"] < valid_from]
    in_span = [d for d in dates if covered(d)]
    shown = {r["as_of"] for r in inside}
    effective = {**dict(listed), **record}
    sources: dict[str, str] = {}
    as_of: dict[str, date] = {}
    for row in same:  # date order, so the last carrier wins
        for key, value in _identity(row).items():
            if value:
                effective[key], sources[key], as_of[key] = value, row["id"], row["as_of"]
    composites = sorted({c for r in same if (c := r["composite_figi"])})
    report: dict[str, Any] = {
        "lists_inside": len(inside),
        "month_ends_in_span": len(in_span),
        "missing_dates": [d.isoformat() for d in in_span if d not in shown],
        "unidentified": sum(_same_security(listed, r) is None for r in inside),
        "cik_only": sum(_by_cik_only(listed, r) for r in same),
        "as_of": max(as_of.values()).isoformat() if as_of else None,
        "record_differs": {
            k: {"record": record[k], "month_end": effective[k]}
            for k in _IDENTITY_KEYS
            if k in sources and effective[k] != record[k]
        },
        "composite_changed": composites if len(composites) > 1 else [],
        "changed_cik": sorted(
            {c for r in same if (c := _identity(r)["cik"]) and record["cik"] not in (None, c)}
        ),
        "holder_before": _last_unlike(listed, before, False),
        "unidentified_before": _last_unlike(listed, before, None),
    }
    return effective, sources, report


async def _month_end_listing(
    conn: asyncpg.Connection,
    symbol: str,
    ticker: str,
    lists: Sequence[Mapping[str, Any]],
    dates: Sequence[date],
    valid_from: date,
    valid_to: date,
    start_proof: str,
) -> Mapping[str, Any] | None:
    """A closed span's listing from the month-end lists, for a ticker no delisted record or
    capture covers: the name holds the share class, every list inside the span shows the ticker
    under it, and the span's ends fall where the lists change. None where the lists cannot serve."""
    held = {
        r["value"]
        for r in await conn.fetch(_NAME_IDENTIFIERS_SQL, symbol)
        if r["scheme"] == "share_class_figi"
    }
    ours = {r["as_of"]: r for r in lists if r["share_class_figi"] in held}
    inside = [d for d in dates if valid_from <= d < valid_to]
    if not inside or any(d not in ours for d in inside):
        return None
    after = next((d for d in dates if d >= valid_to), None)
    if after is None or after in ours:
        # the name's own live span on the ticker takes over where this one ends
        if not await conn.fetchval(_OWN_SPAN_FROM_SQL, symbol, ticker, valid_to):
            return None
    previous = next((d for d in reversed(dates) if d < valid_from), None)
    if not start_proof and (previous is None or previous in ours):
        raise InstallRefused(
            f"{ticker}: the month-end lists do not show that it began at {valid_from}; write what "
            "proves the earlier days in --start-proof"
        )
    return ours[inside[-1]]


async def _closed_listing(
    conn: asyncpg.Connection,
    ticker: str,
    valid_from: date,
    valid_to: date,
    end_proof: str,
    month_ends: Sequence[Mapping[str, Any]],
) -> Mapping[str, Any] | None:
    """The listing that proves a closed span's name: the delisted record that ends it on
    ``valid_to``, which proves the end too, else a later record that a month-end list inside the
    span confirms, or a capture taken inside the span, with the end written in ``end_proof``. A
    record ending inside the span refuses."""
    records = [
        r
        for r in await conn.fetch(_DELISTED_LISTING_SQL, ticker)
        if r["delisted_utc"] and r["delisted_utc"].astimezone(UTC).date() > valid_from
    ]
    ends = [r["delisted_utc"].astimezone(UTC).date() for r in records]
    if inside := [d for d in ends if d < valid_to]:
        raise InstallRefused(
            f"the delisted list ends {ticker} on {inside[0]}, before --valid-to {valid_to}"
        )
    at_end = [r for r, d in zip(records, ends, strict=True) if d == valid_to]
    if len({(r["composite_figi"], r["share_class_figi"], r["cik"]) for r in at_end}) > 1:
        raise InstallRefused(f"the delisted list holds two securities as {ticker} on {valid_to}")
    if at_end:
        return at_end[0]
    # a later record may be a later holder's: it names ours only if a list inside the span does
    later = records[0] if records else None
    confirmed = later is not None and any(
        _same_security(later, r) for r in month_ends if valid_from <= r["as_of"] < valid_to
    )
    listed = (
        later
        if confirmed
        else await conn.fetchrow(_CAPTURE_INSIDE_SQL, ticker, valid_from, valid_to)
    )
    if listed is not None and not end_proof:
        raise InstallRefused(
            f"{ticker}: no delisted record ends it on {valid_to}; write what proves the end in "
            "--end-proof"
        )
    return listed


def _listed_identifiers(listed: Mapping[str, Any], ticker: str) -> list[dict[str, Any]]:
    """The identifiers a listing gives a name that holds none: its FIGIs, else its CIK."""
    rows = {k: listed[k] for k in ("composite_figi", "share_class_figi") if listed[k]}
    if not rows and str(listed["cik"] or "").isdigit():
        rows = {pit.CIK_TICKER: f"{int(listed['cik']):010d}:{ticker}"}
    return [
        {"security_identifier_id": None, "scheme": k, "value": rows[k], "valid_to": None}
        for k in _ATTACH_ORDER
        if k in rows
    ]


async def open_span_in_transaction(
    conn: asyncpg.Connection,
    symbol: str,
    ticker: str,
    valid_from: date,
    reason: str,
    identity_proof: str = "",
    start_proof: str = "",
    *,
    newest_day: date,
    valid_to: date | None = None,
    end_proof: str = "",
) -> dict[str, Any]:
    """The body of ``--open-span``, inside the caller's transaction: one open span of ``ticker``
    for the name, on the newest loaded active capture, which must list it and be no older than the
    newest day file. A closed identifier the listing confirms is opened again from
    ``valid_from``, since the identity check reads open ones. A start before the first capture
    that confirms it needs a proof of the date, which says nothing about identity: today's
    listing says who holds the ticker today. A capture since the start that names another holder
    refuses.

    With ``valid_to`` (the first day not the name's) the span is closed and the listing is
    ``_closed_listing``'s, not the newest active capture; a name holding no identifier takes the
    listing's on a written proof of identity."""
    await conn.execute(_LOCK_SQL)
    await conn.execute(_PIT_LOCK_IDENTIFIERS_SQL)
    await require_massive_quiet(conn)
    if valid_from > (today := datetime.now(UTC).date()):
        raise InstallRefused(f"--valid-from {valid_from} is after today {today}")
    month_ends = await conn.fetch(_MONTH_END_SQL, ticker)
    dates = [r["as_of"] for r in await conn.fetch(_MONTH_END_DATES_SQL)]
    by_lists = False
    if valid_to is None:
        if end_proof:
            raise InstallRefused("--end-proof belongs to a closed span: give --valid-to")
        listed = await conn.fetchrow(_LISTING_SQL, ticker)
        if listed is None:
            raise InstallRefused(f"the newest tickers_active capture does not list {ticker}")
        if listed["captured"] < newest_day:
            raise InstallRefused(
                f"the newest loaded capture ({listed['captured']}) is older than the newest day "
                f"file ({newest_day}): load it with services.reference_raw_writer first"
            )
    else:
        if not valid_from < valid_to <= today:
            raise InstallRefused(f"--valid-to must be after --valid-from and not after {today}")
        listed = await _closed_listing(conn, ticker, valid_from, valid_to, end_proof, month_ends)
        if listed is None:
            listed = await _month_end_listing(
                conn, symbol, ticker, month_ends, dates, valid_from, valid_to, start_proof
            )
            if listed is None:
                raise InstallRefused(
                    f"{ticker}: no delisted record and no capture taken from {valid_from} to "
                    f"{valid_to} lists it, and the month-end lists cannot stand for one"
                )
            if not end_proof:
                raise InstallRefused(f"{ticker}: write what proves the end in --end-proof")
            by_lists = True
    effective, sources, month_end = check_month_ends(
        ticker, listed, month_ends, dates, valid_from, valid_to
    )
    # the lists stand as the listing on FIGIs alone: no written proof of identity carries them
    weak = [
        what
        for what, found in (
            (f"CIK {month_end['changed_cik']} under the same security", month_end["changed_cik"]),
            (f"{month_end['cik_only']} lists matched by CIK alone", month_end["cik_only"]),
        )
        if found
    ]
    if weak and (by_lists or not identity_proof):
        raise InstallRefused(
            f"{ticker}: the month-end lists give {' and '.join(weak)}: a hand comparison opens "
            "it, write it in --identity-proof"
        )
    # a closed span's identifiers are the lists' of its own time, an open one's today's
    if valid_to is None:
        sources = {}
    else:
        source = listed["id"]
        listed = {**effective, "id": source}
    figis = (listed["composite_figi"], listed["share_class_figi"])
    cik_key = f"{cik}:{ticker}" if (cik := _identity(listed)["cik"]) else None
    if elsewhere := await conn.fetch(_FIGI_ELSEWHERE_SQL, symbol, *figis, cik_key):
        names = ", ".join(r["symbol"] for r in elsewhere)
        raise InstallRefused(f"{ticker} is listed under a FIGI or CIK key held by {names}")
    held = await conn.fetch(_NAME_IDENTIFIERS_SQL, symbol)
    if valid_to is not None and not held and (given := _listed_identifiers(listed, ticker)):
        if not identity_proof:
            raise InstallRefused(
                f"{symbol} holds no identifier to compare {ticker} with: a hand comparison opens "
                "it, write it in --identity-proof"
            )
        found, matched_on = given, "hand_proof"
        unmatched = {r["scheme"]: r["value"] for r in given}
    else:
        found, matched_on, unmatched = match_listing(listed, held, ticker, identity_proof)
    if other := await conn.fetchval(
        _OTHER_HOLDER_SQL,
        ticker,
        valid_from,
        listed["composite_figi"],
        listed["share_class_figi"],
        listed["cik"],
        valid_to,
    ):
        raise InstallRefused(f"{ticker} had another holder in the capture of {other}")
    if not start_proof and not by_lists:
        values = {r["scheme"]: r["value"] for r in found}
        first = await conn.fetchval(
            _FIRST_CONFIRMED_SQL,
            ticker,
            values.get("composite_figi"),
            values.get("share_class_figi"),
            values[pit.CIK_TICKER].split(":")[0] if matched_on == pit.CIK_TICKER else None,
        )
        if first is None or valid_from < first:
            raise InstallRefused(
                f"{symbol} {ticker}: --valid-from {valid_from} is before the first capture that "
                f"confirms it ({first}); write what proves the earlier days in --start-proof"
            )
    ids: list[Any] = []
    opened: list[str] = []
    try:
        for row in found:
            identifier = row["security_identifier_id"]
            ends = row["valid_to"]
            if identifier is None or (ends is not None and (valid_to is None or ends < valid_to)):
                identifier = await conn.fetchval(
                    _OPEN_IDENTIFIER_SQL,
                    symbol,
                    row["scheme"],
                    row["value"],
                    valid_from,
                    sources.get(
                        "cik" if row["scheme"] == pit.CIK_TICKER else row["scheme"], listed["id"]
                    ),
                    valid_to,
                )
                opened.append(str(identifier))
            ids.append(identifier)
        evidence: dict[str, Any] = {
            "span_open": {
                "reason": reason,
                "matched_on": matched_on,
                "identifiers_opened": opened,
                "unmatched": unmatched,
                "month_end": month_end,
            }
        }
        if by_lists:
            evidence["span_open"]["listing"] = "month_end_lists"
        for key, proof in (
            ("identity_proof", identity_proof),
            ("start_proof", start_proof),
            ("end_proof", end_proof),
        ):
            if proof:
                evidence["span_open"][key] = proof
        span_id = await conn.fetchval(
            _INSERT_SPANS_SQL + " RETURNING ticker_event_id::text",
            [ids[0]],
            [symbol],
            [ticker],
            [valid_from],
            [valid_to],
            [listed["id"]],
            [canonical_json(evidence)],
        )
    except asyncpg.exceptions.ExclusionViolationError as error:
        raise InstallRefused(
            f"{symbol} {ticker} from {valid_from} overlaps a live span or identifier: "
            f"{error.detail}"
        ) from error
    closed: dict[str, Any] = {}
    if valid_to is not None:
        after = await conn.fetch(
            _LISTED_AFTER_SQL,
            valid_to,
            listed["composite_figi"],
            listed["share_class_figi"],
            ticker,
            listed["cik"],
        )
        ended = listed.get("delisted_utc")
        closed = {
            "listed_end": ended.astimezone(UTC).date().isoformat() if ended else None,
            "listed_after": [
                {"ticker": r["ticker"], "first_capture": r["first_capture"].isoformat()}
                for r in after
            ],
        }
    return {
        **closed,
        "symbol": symbol,
        "ticker": ticker,
        "valid_from": valid_from.isoformat(),
        "valid_to": valid_to.isoformat() if valid_to else "",
        "ticker_event_id": span_id,
        "security_identifier_id": str(ids[0]),
        "reference_raw_id": listed["id"],
        "evidence": evidence,
    }


async def retract_span_in_transaction(
    conn: asyncpg.Connection,
    symbol: str,
    ticker: str,
    reason: str,
    accept_loaded_rows: bool,
    *,
    valid_from: date | None = None,
) -> dict[str, Any]:
    """The way back of ``--open-span``: retire the one live span it opened, named by
    ``valid_from`` when the name holds several on the ticker."""
    await conn.execute(_LOCK_SQL)
    await require_massive_quiet(conn)
    found = [
        r
        for r in await conn.fetch(_SPAN_ROWS_SQL, symbol, ticker)
        if "span_open" in r["evidence"] and valid_from in (None, r["valid_from"])
    ]
    if len(found) != 1:
        raise InstallRefused(
            f"{symbol} {ticker}: {len(found)} hand-opened spans, need exactly one (name it with "
            "--valid-from)"
        )
    loaded = await _loaded_under(
        conn,
        symbol,
        ticker,
        found[0]["valid_from"],
        accept_loaded_rows,
        until=found[0]["valid_to"],
    )
    why = f"{SPAN_END_REASON}: retracted: {reason}"
    await _retire(conn, [found[0]["id"]], [why])
    # the identifiers the open wrote go with it; the trigger refuses one another span now uses
    await conn.execute(
        _RETIRE_IDENTIFIERS_BY_ID_SQL, found[0]["evidence"]["span_open"]["identifiers_opened"], why
    )
    return {
        "symbol": symbol,
        "ticker": ticker,
        "retired_ticker_event_id": found[0]["id"],
        "loaded_rows": loaded,
    }


async def _end_span(
    conn: asyncpg.Connection,
    symbol: str,
    ticker: str,
    valid_to: date | None,
    reason: str,
    new_ticker: str = "",
    accept_loaded_rows: bool = False,
) -> dict[str, Any]:
    """Under the caller's lock: retire the one span named and insert its copy ending at
    ``valid_to`` (None reopens a span an earlier run ended, and retires the renamed one that took
    over). With ``new_ticker`` the name goes on under that ticker from ``valid_to``."""
    if valid_to is not None:
        today = datetime.now(UTC).date()
        # An end on or before the closed list's date moves its pinned candidates, so every later
        # month-end would refuse: that is a dated map amendment, not a reassigned ticker.
        if not LAST_LIST_DATE < valid_to <= today:
            raise InstallRefused(
                f"--valid-to {valid_to} must be after the closed list {LAST_LIST_DATE} and not "
                f"after today {today}"
            )
    rows = await conn.fetch(_SPAN_ROWS_SQL, symbol, ticker)
    if valid_to is None:
        found = [r for r in rows if r["valid_to"] is not None and "span_close" in r["evidence"]]
    else:
        found = [r for r in rows if r["valid_to"] is None]
    if len(found) != 1:
        raise InstallRefused(
            f"{symbol} {ticker}: {len(found)} spans to {'reopen' if valid_to is None else 'end'}, "
            "need exactly one"
        )
    row = found[0]
    loaded: list[dict[str, str]] = []
    if valid_to is not None and valid_to <= row["valid_from"]:
        raise InstallRefused(
            f"{symbol} {ticker}: --valid-to {valid_to} is not after the span start "
            f"{row['valid_from']}; a span that was never the name's is a map correction"
        )
    # a reopen takes the mark off, so the row hashes as before the end (rollback and map pins)
    evidence = {k: v for k, v in row["evidence"].items() if k != "span_close"}
    if valid_to is not None:
        evidence["span_close"] = {"reason": reason, "replaces": row["id"]}
        if new_ticker:
            evidence["span_close"]["renamed_to"] = new_ticker
    elif renamed_to := row["evidence"]["span_close"].get("renamed_to"):
        after = [
            r
            for r in await conn.fetch(_SPAN_ROWS_SQL, symbol, renamed_to)
            if r["valid_from"] == row["valid_to"] and "renamed_from" in r["evidence"]
        ]
        if len(after) != 1 or after[0]["valid_to"] is not None:
            raise InstallRefused(f"{symbol} {renamed_to}: no open renamed span to retire")
        loaded = await _loaded_under(
            conn, symbol, renamed_to, after[0]["valid_from"], accept_loaded_rows
        )
        await _retire(
            conn, [after[0]["id"]], [f"{SPAN_END_REASON}: reopened as {ticker}: {reason}"]
        )
    await _retire(conn, [row["id"]], [f"{SPAN_END_REASON}: {reason}"])
    await conn.execute(
        _INSERT_SPANS_SQL,
        [row["security_identifier_id"]],
        [symbol],
        [ticker],
        [row["valid_from"]],
        [valid_to],
        [row["reference_raw_id"]],
        [canonical_json(evidence)],
    )
    if new_ticker:
        listed = await conn.fetchrow(_LISTED_AS_SQL, symbol, new_ticker)
        if listed is None:
            raise InstallRefused(
                f"{symbol}: no loaded tickers_active page lists {new_ticker} under an identifier it holds"
            )
        await conn.execute(
            _INSERT_SPANS_SQL,
            [row["security_identifier_id"]],
            [symbol],
            [new_ticker],
            [valid_to],
            [None],
            [listed["id"]],
            [
                canonical_json(
                    {
                        "renamed_from": {
                            "ticker": ticker,
                            "replaces": row["id"],
                            "matched_on": listed["scheme"],
                        }
                    }
                )
            ],
        )
    raw = canonical = []
    if valid_to is not None:
        raw = await conn.fetch(_RAW_FROM_SQL, symbol, valid_to)
        canonical = await conn.fetch(_CANONICAL_FROM_SQL, symbol, valid_to)
    return {
        "symbol": symbol,
        "ticker": ticker,
        "valid_from": row["valid_from"].isoformat(),
        "was_valid_to": _iso(row["valid_to"] or _OPEN),
        "valid_to": _iso(valid_to or _OPEN),
        "replaced_ticker_event_id": row["id"],
        "loaded_rows": loaded,
        "loads_citing_replaced": await loads_citing(conn, [(symbol, row["id"])]),
        "raw_from_valid_to": [
            [r["vendor"], r["timeframe"], r["bars"], r["first"].isoformat(), r["last"].isoformat()]
            for r in raw
        ],
        "canonical_from_valid_to": [[r["timeframe"], r["bars"]] for r in canonical],
    }


def read_span_ends(path: Path, sha256: str) -> list[tuple[str, str, date, str, str]]:
    """The (symbol, ticker, valid_to, reason, new_ticker) rows of a pinned ends.csv."""
    body = path.read_bytes()
    if (found := hashlib.sha256(body).hexdigest()) != sha256:
        raise InstallRefused(f"{path} hashes to {found}, --end-spans-sha256 says {sha256}")
    rows = [
        (r["symbol"], r["ticker"], date.fromisoformat(r["valid_to"]), r["reason"], r["new_ticker"])
        for r in csv.DictReader(io.StringIO(body.decode()))
    ]
    if not rows:
        raise InstallRefused(f"{path} lists no spans")
    return rows


async def end_spans_in_transaction(
    conn: asyncpg.Connection, rows: Sequence[tuple[str, str, date, str, str]]
) -> dict[str, Any]:
    """The body of ``--end-spans``, inside the caller's transaction: one lock, one quiet check."""
    await conn.execute(_LOCK_SQL)
    await require_massive_quiet(conn)
    stored: dict[str, Any] = {}
    for symbol, ticker, valid_to, reason, new_ticker in rows:
        report = await _end_span(conn, symbol, ticker, valid_to, reason, new_ticker)
        if bars := report["raw_from_valid_to"] or report["canonical_from_valid_to"]:
            stored[symbol] = bars
    if stored:
        raise InstallRefused(f"bars are stored after the end of {len(stored)} name(s): {stored}")
    return {
        "ended": len(rows),
        "by_reason": dict(Counter(row[3].split(":")[0] for row in rows)),
    }


class TickerEntityMapSpanEnds(_WriterBatch):
    """The --end-spans run: one transaction, rehearsal unless --apply."""

    job_name = _JOB
    compute_version = "1.0.0"

    def __init__(self, db_dsn: str, args: argparse.Namespace):
        super().__init__(db_dsn)
        self._args = args

    async def execute(self, pool: asyncpg.Pool) -> None:
        args = self._args
        rows = read_span_ends(args.end_spans, args.end_spans_sha256)
        async with pool.acquire() as conn:
            try:
                async with conn.transaction():
                    report = await end_spans_in_transaction(conn, rows)
                    if not args.apply:
                        raise _Rehearsal
                outcome = "written"
            except _Rehearsal:
                outcome = "rolled_back"
        self.logger.info("ticker_entity_map.span_ends_done", outcome=outcome, **report)
        print(json.dumps({"outcome": outcome, "apply": args.apply, **report}, indent=2))


class TickerEntityMapSpanEnd(_WriterBatch):
    """The --end-span run (module docstring): one transaction, rehearsal unless --apply."""

    job_name = _JOB
    compute_version = "1.0.0"

    def __init__(self, db_dsn: str, args: argparse.Namespace):
        super().__init__(db_dsn)
        self._args = args

    async def execute(self, pool: asyncpg.Pool) -> None:
        args = self._args
        valid_to = None if args.valid_to == _OPEN_END else date.fromisoformat(args.valid_to)
        async with pool.acquire() as conn:
            try:
                async with conn.transaction():
                    report = await end_span_in_transaction(
                        conn,
                        args.end_span,
                        args.ticker,
                        valid_to,
                        args.reason,
                        args.accept_loaded_rows,
                    )
                    if not args.apply:
                        raise _Rehearsal
                outcome = "written"
            except _Rehearsal:
                outcome = "rolled_back"
        self.logger.info("ticker_entity_map.span_end_done", outcome=outcome, **report)
        print(json.dumps({"outcome": outcome, "apply": args.apply, **report}, indent=2))


def _newest_day_file(data_root: Path) -> date:
    since = datetime.now(UTC).date() - _DAY_LOOKBACK
    return max(identity.read_day_closes(data_root / "files", since))  # none at all raises


class TickerEntityMapSpanOpen(_WriterBatch):
    """The --open-span and --retract-span runs: one transaction, rehearsal unless --apply. A run
    that moves the closed list's pinned candidates is refused, as every later month end would
    refuse on it."""

    job_name = _JOB
    compute_version = "1.0.0"

    def __init__(self, db_dsn: str, args: argparse.Namespace):
        super().__init__(db_dsn)
        self._args = args

    async def execute(self, pool: asyncpg.Pool) -> None:
        args = self._args
        async with pool.acquire() as conn:
            try:
                async with conn.transaction():
                    before = candidates_digest(await candidates_at_l(conn))
                    if args.open_span:
                        report = await open_span_in_transaction(
                            conn,
                            args.open_span,
                            args.ticker,
                            date.fromisoformat(args.valid_from),
                            args.reason,
                            args.identity_proof or "",
                            args.start_proof or "",
                            newest_day=await asyncio.to_thread(_newest_day_file, args.data_root),
                            valid_to=date.fromisoformat(args.valid_to) if args.valid_to else None,
                            end_proof=args.end_proof or "",
                        )
                    else:
                        report = await retract_span_in_transaction(
                            conn,
                            args.retract_span,
                            args.ticker,
                            args.reason,
                            args.accept_loaded_rows,
                            valid_from=(
                                date.fromisoformat(args.valid_from) if args.valid_from else None
                            ),
                        )
                    if candidates_digest(await candidates_at_l(conn)) != before:
                        raise InstallRefused(
                            "this moves the closed list's candidates: that is a dated map "
                            "amendment"
                        )
                    if not args.apply:
                        raise _Rehearsal
                outcome = "written"
            except _Rehearsal:
                outcome = "rolled_back"
        self.logger.info("ticker_entity_map.span_open_done", outcome=outcome, **report)
        print(json.dumps({"outcome": outcome, "apply": args.apply, **report}, indent=2))


# ---------------------------------------------------------------------------------------------
# CIK attach (todo 650, R2): the identity check compares the listing with the identifiers a name
# already holds; a name with none in common is unresolved. The evidence must predate the archive
# end, so the listing under test cannot vouch for itself.

_CIK_SPANS_SQL = """
SELECT symbol, ticker, valid_from FROM ticker_event_current
 WHERE vendor = 'massive' AND valid_to IS NULL AND symbol = ANY($1::text[])
"""
_CIK_HELD_SQL = """
SELECT symbol, value FROM security_identifier_current
 WHERE scheme = 'cik_ticker' AND valid_to IS NULL
"""
_CIK_ANSWERS_SQL = """
SELECT DISTINCT ON (split_part(request_key, '@', 1))
       split_part(request_key, '@', 1) AS symbol, reference_raw_id,
       body->'results'->>'cik' AS cik, body->'results'->>'ticker' AS ticker,
       (served_at AT TIME ZONE 'UTC')::date AS served
  FROM reference_raw_current
 WHERE vendor = 'massive' AND endpoint = 'overview' AND request_key LIKE '%@active'
   AND http_status = 200 AND split_part(request_key, '@', 1) = ANY($1::text[])
   AND served_at < ($2::date)::timestamp AT TIME ZONE 'UTC'
 ORDER BY split_part(request_key, '@', 1), served_at DESC
"""


def plan_cik_attach(
    names: Collection[str],
    spans: Collection[tuple[str, str, date]],
    held: Collection[tuple[str, str]],
    answers: Mapping[str, Mapping[str, Any]],
) -> tuple[list[tuple[str, str, date, Any]], dict[str, str]]:
    """(rows as (symbol, value, valid_from, reference_raw_id), {skipped symbol: why}). ``held`` is
    the open (symbol, cik_ticker value) rows; ``answers`` the newest overview answer per symbol."""
    tickers: dict[str, set[str]] = {}
    since: dict[str, date] = {}
    for symbol, ticker, first in spans:
        tickers.setdefault(symbol, set()).add(ticker)
        since[symbol] = first
    has_cik = {symbol for symbol, _ in held}
    taken = {value for _, value in held}
    rows: list[tuple[str, str, date, Any]] = []
    skipped: dict[str, str] = {}
    for symbol in sorted(set(names)):
        open_tickers = tickers.get(symbol, set())
        answer = answers.get(symbol)
        if symbol in has_cik:
            skipped[symbol] = "already holds an open cik_ticker"
        elif len(open_tickers) != 1:
            skipped[symbol] = f"{len(open_tickers)} open Massive spans"
        elif answer is None or not str(answer["cik"] or "").isdigit():
            skipped[symbol] = "no overview answer with a CIK before the archive end"
        elif answer["ticker"] not in open_tickers:
            skipped[symbol] = f"overview answered for {answer['ticker']}, not the span's ticker"
        elif answer["served"] < since[symbol]:
            skipped[symbol] = "the overview answer predates the span"
        else:
            value = f"{int(answer['cik']):010d}:{answer['ticker']}"
            if value in taken:
                skipped[symbol] = f"{value} is another name's"
                continue
            taken.add(value)
            rows.append((symbol, value, answer["served"], answer["reference_raw_id"]))
    return rows, skipped


async def attach_cik_in_transaction(
    conn: asyncpg.Connection, names: Collection[str], archive_end: date
) -> dict[str, Any]:
    """Add each name's cik_ticker identifier from its captured overview answer."""
    await conn.execute(_PIT_LOCK_IDENTIFIERS_SQL)
    wanted = sorted(set(names))
    rows, skipped = plan_cik_attach(
        wanted,
        [
            (r["symbol"], r["ticker"], r["valid_from"])
            for r in await conn.fetch(_CIK_SPANS_SQL, wanted)
        ],
        [(r["symbol"], r["value"]) for r in await conn.fetch(_CIK_HELD_SQL)],
        {r["symbol"]: r for r in await conn.fetch(_CIK_ANSWERS_SQL, wanted, archive_end)},
    )
    if rows:
        await conn.fetch(
            _PIT_INSERT_IDENTIFIERS_SQL,
            [symbol for symbol, *_ in rows],
            ["cik_ticker"] * len(rows),
            [value for _, value, *_ in rows],
            [since for _, _, since, _ in rows],
            [None] * len(rows),
            [reference for *_, reference in rows],
        )
    return {"asked": len(wanted), "attached": len(rows), "skipped": skipped}


def read_name_list(path: Path) -> list[str]:
    """One symbol per line; blank lines and ``#`` comments ignored."""
    names = [line.split("#", 1)[0].strip() for line in path.read_text().splitlines()]
    names = [name for name in names if name]
    if not names:
        raise ValueError(f"{path} lists no names")
    return names


class TickerEntityMapCikAttach(_WriterBatch):
    """The --attach-cik run: one transaction, rehearsal unless --apply."""

    job_name = _JOB
    compute_version = "1.0.0"

    def __init__(self, db_dsn: str, args: argparse.Namespace):
        super().__init__(db_dsn)
        self._args = args

    async def execute(self, pool: asyncpg.Pool) -> None:
        args = self._args
        names = read_name_list(args.attach_cik)
        archive_end = resolve_archive_end(args.archive_end)
        async with pool.acquire() as conn:
            try:
                async with conn.transaction():
                    report = await attach_cik_in_transaction(conn, names, archive_end)
                    if not args.apply:
                        raise _Rehearsal
                outcome = "written"
            except _Rehearsal:
                outcome = "rolled_back"
        self.logger.info("ticker_entity_map.cik_attach_done", outcome=outcome, **report)
        print(json.dumps({"outcome": outcome, "apply": args.apply, **report}, indent=2))


class _Rehearsal(Exception):
    """Raised inside the transaction to roll it back on a run without --apply."""


# ---------------------------------------------------------------------------------------------
# Pit anchor (todo 609, stage 2; docs/plans/2026-11-15-pit-anchor-map-and-stage2-instruments.md).
# --pit-anchor builds a scratch map version from the captured point-in-time ticker lists and
# writes no table. --pit-install recomputes the same plan from the live tables under the table
# locks, refuses unless it equals the scratch directory byte for byte, then writes the stage 2
# instrument rows, identifiers and spans in one transaction (rehearsal unless --apply; the
# rehearsal also proves the rollback and a reinstall of the same plan before it rolls back).
# --rollback undoes an install (rollback_in_transaction).
# ---------------------------------------------------------------------------------------------

_PIT_PAGES_SQL = """
SELECT as_of, request_key, page, reference_raw_id::text AS id, body::text AS body
  FROM reference_raw_current
 WHERE vendor = 'massive' AND endpoint = 'pit_snapshots'
 ORDER BY as_of, request_key, page
"""
_PIT_FILES_SQL = """
SELECT reference_raw_id::text AS id, file_sha256
  FROM reference_raw_current
 WHERE vendor = 'massive' AND endpoint = 'pit_snapshots' ORDER BY 1
"""
_PIT_LIVE_SPANS_SQL = """
SELECT e.ticker_event_id, e.symbol, e.ticker, e.valid_from, e.valid_to,
       e.reference_raw_id::text AS reference_raw_id, e.evidence, e.security_identifier_id,
       COALESCE(i.value, '') AS composite_figi
  FROM ticker_event_current e
  LEFT JOIN security_identifier_current i
    ON i.security_identifier_id = e.security_identifier_id AND i.scheme = 'composite_figi'
 WHERE e.vendor = 'massive'
"""
_PIT_LIVE_IDENTIFIERS_SQL = "SELECT scheme, value, symbol FROM security_identifier_current"
_PIT_INSTRUMENTS_SQL = """
SELECT symbol, contract_details->>'asset_class' AS asset_class,
       contract_details->>'name' AS name
  FROM instruments
"""
# Gap reasons of an instrument whose own pit runs rule P1 places (amendment 2026-11-21b): a
# missing identity, or a ticker another security claimed (`no_span_survived`, which may leave the
# instrument with spans for earlier years). The gap list names the instruments; no symbol is
# listed here.
P1_GAP_REASONS = frozenset(
    {"massive_no_figi", "event_chain_head_mismatch", "events_malformed", "no_span_survived"}
)
_PIT_OVERVIEW_CIKS_SQL = """
SELECT split_part(request_key, '@', 1) AS symbol, body->'results'->>'cik' AS cik
  FROM reference_raw_current
 WHERE vendor = 'massive' AND endpoint = 'overview' AND request_key LIKE '%@active'
   AND split_part(request_key, '@', 1) = ANY($1::text[])
"""
_PIT_ATTACH_IDENTIFIERS_SQL = """
SELECT symbol, value, security_identifier_id FROM security_identifier_current
 WHERE scheme = 'composite_figi' AND symbol = ANY($1::text[])
"""
_PIT_STAGE2_SQL = """
SELECT symbol, contract_details->'provider_meta'->>'key_kind' AS key_kind,
       contract_details->'provider_meta'->>'key' AS key
  FROM instruments
 WHERE universe_cohort = 'stage2_pit' AND contract_details->'provider_meta'->>'key' IS NOT NULL
"""
_PIT_INSERT_IDENTIFIERS_SQL = """
INSERT INTO security_identifier (symbol, scheme, value, valid_from, valid_to, reference_raw_id)
SELECT * FROM unnest($1::text[], $2::text[], $3::text[], $4::date[], $5::date[], $6::uuid[])
RETURNING security_identifier_id, symbol, scheme
"""
_PIT_LOCK_IDENTIFIERS_SQL = "LOCK TABLE security_identifier IN SHARE ROW EXCLUSIVE MODE"


def iter_pit_snapshots(dsn: str) -> Iterator[pit.PitSnapshot]:
    """The captured month-end lists in date order, one snapshot at a time (a server-side cursor,
    so the planner never holds more than one month of records)."""
    kinds = ("active", "inactive")
    with psycopg.connect(dsn) as conn, conn.cursor(name="pit_pages") as cur:
        cur.itersize = 100
        cur.execute(_PIT_PAGES_SQL)
        current: date | None = None
        pages: dict[str, list[tuple[int, str, Any]]] = {k: [] for k in kinds}

        def snapshot(as_of: date) -> pit.PitSnapshot:
            return pit.PitSnapshot(
                as_of,
                pit.records_from_pages(as_of, "active", pages["active"]),
                pit.records_from_pages(as_of, "inactive", pages["inactive"]),
            )

        for as_of, request_key, page, raw_id, body in cur:
            kind = request_key.split("@")[1]
            if kind not in kinds:
                raise pit.PitPlanError(f"pit snapshot request key {request_key!r}")
            if current is not None and as_of != current:
                yield snapshot(current)
                pages = {k: [] for k in kinds}
            current = as_of
            pages[kind].append((page, raw_id, json.loads(body)))
        if current is not None:
            yield snapshot(current)


def pit_by_year(plan: pit.PitPlan) -> list[dict[str, Any]]:
    """The owner's report (amendment item 7): per year, month-end ticker records placed, unplaced
    for want of a key, unplaced because a composite FIGI was claimed twice, left to the live map,
    clipped by a live span, and the placed (CIK, ticker) records of a multi-class issuer. Counted
    by observation (one ticker at one month-end); no bar, price or return is read."""
    years: dict[int, Counter[str]] = {}
    for (year, _typ, reason), n in plan.residual.items():
        years.setdefault(year, Counter())[reason] += n
    out = []
    for year in sorted(set(years) | set(plan.ambiguous_cik_ticker)):
        c = years.get(year, Counter())
        out.append({
            "year": year,
            "placed": c[pit.PLACED] + c[pit.PLACED_PARTIAL],
            "unplaced_no_key": c[pit.NO_KEY] + c[pit.BAD_TICKER],
            "unplaced_figi_collision": c[pit.CLAIMED_TWICE],
            "left_to_live_map": c[pit.ALREADY_LIVE],
            "clipped_by_live_span": c[pit.CLIPPED_BY_LIVE_SPAN],
            "ambiguous_cik_ticker": plan.ambiguous_cik_ticker.get(year, 0),
        })  # fmt: skip
    return out


def pit_stage2_rows(plan: pit.PitPlan) -> list[Stage2Instrument]:
    return [
        Stage2Instrument(
            s.symbol, s.name, s.exchange, s.key_kind, s.key_value, s.cik, s.first.isoformat(),
            s.last.isoformat() if s.last else None, s.types, plan.rule_id,
        )
        for s in plan.securities
    ]  # fmt: skip


def render_pit_map(
    old_spans: Sequence[OldSpan],
    plan: pit.PitPlan,
    inputs: Mapping[str, Any],
    gap_bytes: bytes,
    version_date: str,
) -> tuple[str, dict[str, bytes]]:
    """The scratch map version: the pinned map's gap list and spans unchanged plus the pit spans
    (origin ``pit``). The name is ``<version_date>_<gap list digest>``, so it carries the digest
    of the map it extends. No clock is read."""
    kept = [
        NewSpan(s.symbol, s.ticker, s.start, s.end, "kept", s.composite_figi,
                s.reference_raw_id, s.evidence)
        for s in old_spans
    ]  # fmt: skip
    ids = {(s.symbol, s.key_kind): s.key_value for s in plan.securities}
    added = [
        NewSpan(
            s.symbol, s.ticker, s.start, s.end or _OPEN, "pit",
            ids.get((s.symbol, pit.COMPOSITE_FIGI)) or plan.attached_figi.get(s.symbol, ""),
            s.reference_raw_id, s.evidence,
        )
        for s in plan.spans
    ]  # fmt: skip
    spans = sorted([*kept, *added], key=lambda s: (s.symbol, s.start, s.ticker))
    spans_bytes = spans_csv(spans)
    pinned = spans_csv(old_spans)
    accounting = [
        {"kind": "span", "symbol": s.symbol, "ticker": s.ticker, "valid_from": _iso(s.start),
         "valid_to": _iso(s.end), "disposition": "kept", "reason": "", "pieces": ""}
        for s in old_spans
    ]  # fmt: skip
    accounting += list(plan.accounting)
    by_kind = Counter(s.key_kind for s in plan.securities)
    doc = {
        "kind": PIT_KIND,
        "inputs": dict(inputs),
        "pinned_spans_sha256": hashlib.sha256(pinned).hexdigest(),
        "gap_list_sha256": hashlib.sha256(gap_bytes).hexdigest(),
        "spans_sha256": hashlib.sha256(spans_bytes).hexdigest(),
        "diff": {
            "old_spans": len(old_spans), "new_spans": len(spans), "span_rows_removed": 0,
            "span_rows_added": len(added), "old_spans_by_disposition": {"kept": len(old_spans)},
            "new_securities": len(plan.securities), "new_identifiers": len(plan.identifiers),
            "new_securities_by_key_kind": dict(sorted(by_kind.items())),
            "suffixed_symbols": sum("~" in s.symbol for s in plan.securities),
            "spans_on_existing_instruments": sum(s.symbol in plan.attached_figi for s in plan.spans),
            "existing_instruments_placed": len(plan.attached_figi),
            "names_changed": [],
        },  # fmt: skip
        "reconciliation": None,
        "pit": {
            "rule": plan.rule_id, "map_version": plan.map_version,
            "snapshots": plan.snapshots, "first_as_of": plan.first_as_of.isoformat(),
            "last_as_of": plan.last_as_of.isoformat(), "by_year": pit_by_year(plan),
            "bridged_months": plan.bridged_months, "cik_renames_split": plan.cik_renames_split,
            "residual": plan.residual_report(), "plan_pins": pit.pins(plan),
        },  # fmt: skip
    }
    if plan.map_version != pit.PIT_MAP_VERSION:  # the anchor's files stay byte for byte
        doc["planner"] = plan.map_version
    files = {
        "gap_list.csv": gap_bytes,
        "spans.csv": spans_bytes,
        "pinned_spans.csv": pinned,
        "span_accounting.csv": _csv_bytes(ACCOUNT_FIELDS, accounting),
        "map_diff.json": (json.dumps(doc, indent=2, sort_keys=True) + "\n").encode(),
    }
    return f"{version_date}_{hashlib.sha256(gap_bytes).hexdigest()[:12]}", files


@dataclass(frozen=True)
class PitBuild:
    name: str
    files: Mapping[str, bytes]
    plan: pit.PitPlan
    old_spans: Sequence[OldSpan]


async def _pinned_live_spans(
    conn: asyncpg.Connection, pinned_spans_sha256: str | None
) -> tuple[list[OldSpan], str]:
    old_spans = live_old_spans(await conn.fetch(_PIT_LIVE_SPANS_SQL))
    live_sha = hashlib.sha256(spans_csv(old_spans)).hexdigest()
    if pinned_spans_sha256 and pinned_spans_sha256 != live_sha:
        raise InstallRefused(f"live spans sha256 {live_sha} is not {pinned_spans_sha256}")
    return old_spans, live_sha


def _identifiers_sha256(identifiers: Mapping[tuple[str, str], str]) -> str:
    return hashlib.sha256(
        canonical_json(sorted(f"{k[0]}|{k[1]}|{v}" for k, v in identifiers.items())).encode()
    ).hexdigest()


def _files_sha256(rows: Sequence[Mapping[str, Any]]) -> str:
    return hashlib.sha256(
        "".join(f"{r['id']} {r['file_sha256']}\n" for r in rows).encode()
    ).hexdigest()


async def build_pit_map(
    conn: asyncpg.Connection,
    dsn: str,
    gap_bytes: bytes,
    pinned_map: str,
    version_date: str,
    pinned_spans_sha256: str | None,
) -> PitBuild:
    """Read the live tables and the pit capture, plan, render. Reads only; the caller holds the
    locks when this runs inside an install."""
    old_spans, live_sha = await _pinned_live_spans(conn, pinned_spans_sha256)
    stage2 = {(r["key_kind"], r["key"]): r["symbol"] for r in await conn.fetch(_PIT_STAGE2_SQL)}
    instruments = await conn.fetch(_PIT_INSTRUMENTS_SQL)
    p1_symbols = frozenset(
        g.symbol
        for g in read_gap_rows(gap_bytes)
        if g.scope == "instrument" and g.reason in P1_GAP_REASONS
    )
    ciks = {
        r["symbol"]: r["cik"]
        for r in await conn.fetch(_PIT_OVERVIEW_CIKS_SQL, sorted(p1_symbols))
        if r["cik"]
    }
    live = pit.LiveState(
        frozenset(r["symbol"] for r in instruments),
        {(r["scheme"], r["value"]): r["symbol"] for r in await conn.fetch(_PIT_LIVE_IDENTIFIERS_SQL)},
        [(s.ticker, s.start, None if s.end == _OPEN else s.end) for s in old_spans],
        stage2,
        frozenset(s.symbol for s in old_spans),
        non_equity_symbols=frozenset(
            r["symbol"] for r in instruments if r["asset_class"] not in (None, "equity")
        ),
        p1_symbols=p1_symbols,
        names={r["symbol"]: r["name"] for r in instruments if r["name"]},
        ciks=ciks,
    )  # fmt: skip
    plan = await asyncio.to_thread(pit.plan_pit_map, iter_pit_snapshots(dsn), live)
    # the capture is append-only; the pin is read after the plan so it describes what was read
    files_pin = _files_sha256(await conn.fetch(_PIT_FILES_SQL))
    inputs = {
        "pinned_map": pinned_map,
        "pinned_map_gap_list_sha256": hashlib.sha256(gap_bytes).hexdigest(),
        "pit_snapshots_sha256": files_pin,
        "live_spans_sha256": live_sha,
        "live_identifiers_sha256": _identifiers_sha256(live.identifiers),
        "p1_overview_ciks_sha256": hashlib.sha256(canonical_json(sorted(ciks.items())).encode()).hexdigest(),
        "rule": pit.PIT_RULE_ID,
    }  # fmt: skip
    name, files = render_pit_map(old_spans, plan, inputs, gap_bytes, version_date)
    return PitBuild(name, files, plan, old_spans)


_CAPTURE_PAGES_SQL = """
SELECT manifest_path, page, reference_raw_id::text AS id, served_at, body::text AS body,
       file_sha256
  FROM reference_raw
 WHERE vendor = 'massive' AND endpoint = 'tickers_active'
 ORDER BY manifest_path, page
"""  # reference_raw, not _current: every capture is evidence of who held a ticker that day
_SPLIT_DAYS_SQL = "SELECT symbol, effective_date FROM corporate_action WHERE action_type = 'split'"


# every issuer CIK we hold, from each place a symbol's CIK is recorded
_ISSUER_CIKS_SQL = """
SELECT symbol, split_part(value, ':', 1) AS cik
  FROM security_identifier_current WHERE scheme = 'cik_ticker'
 UNION
SELECT symbol, contract_details->'provider_meta'->>'cik' FROM instruments
 UNION
SELECT split_part(request_key, '@', 1), body->'results'->>'cik'
  FROM reference_raw_current
 WHERE vendor = 'massive' AND endpoint = 'overview' AND request_key LIKE '%@active'
"""


def ticker_captures(rows: Sequence[Mapping[str, Any]]) -> list[increment.Capture]:
    """Each loaded capture's active list as (day served, {ticker: record}), ascending."""
    pages: dict[str, list[Mapping[str, Any]]] = {}
    for row in rows:
        pages.setdefault(row["manifest_path"], []).append(row)
    captures = []
    for group in pages.values():
        as_of = min(r["served_at"] for r in group).date()
        records = pit.records_from_pages(
            as_of, "active", [(r["page"], r["id"], json.loads(r["body"])) for r in group]
        )
        captures.append((as_of, {r.ticker: r for r in records}))
    return sorted(captures, key=lambda c: c[0])


async def build_increment_map(
    conn: asyncpg.Connection,
    data_root: Path,
    gap_bytes: bytes,
    pinned_map: str,
    version_date: str,
    pinned_spans_sha256: str | None,
) -> PitBuild:
    """The increment over the live tables, the loaded captures and the day files on disk
    (src/intelligence/bars/ticker_entity_map_increment.py). Reads only, like ``build_pit_map``."""
    old_spans, live_sha = await _pinned_live_spans(conn, pinned_spans_sha256)
    identifiers = {
        (r["scheme"], r["value"]): r["symbol"] for r in await conn.fetch(_PIT_LIVE_IDENTIFIERS_SQL)
    }
    live = pit.LiveState(
        frozenset(r["symbol"] for r in await conn.fetch(_PIT_INSTRUMENTS_SQL)),
        identifiers,
        [(s.ticker, s.start, None if s.end == _OPEN else s.end) for s in old_spans],
        {(r["key_kind"], r["key"]): r["symbol"] for r in await conn.fetch(_PIT_STAGE2_SQL)},
        tickers={s.symbol: s.ticker for s in sorted(old_spans, key=lambda s: s.start)},
        # keyed by (symbol, CIK): a symbol may carry several, and every one is an issuer we hold
        ciks={
            f"{r['symbol']} {r['cik']}": r["cik"]
            for r in await conn.fetch(_ISSUER_CIKS_SQL)
            if r["cik"]
        },
    )
    pages = await conn.fetch(_CAPTURE_PAGES_SQL)
    captures = ticker_captures(pages)
    if not captures:
        raise InstallRefused("no tickers_active capture is loaded in reference_raw")
    days = await asyncio.to_thread(
        identity.read_day_closes, data_root / "files", increment.FLOOR - timedelta(days=1)
    )
    if captures[-1][0] < max(days):
        raise InstallRefused(
            f"the newest loaded capture ({captures[-1][0]}) is older than the newest day file "
            f"({max(days)}): load it with services.reference_raw_writer first"
        )
    splits: dict[str, set[date]] = {}
    for row in await conn.fetch(_SPLIT_DAYS_SQL):
        splits.setdefault(row["symbol"], set()).add(row["effective_date"])
    got = increment.plan_increment(
        days, captures, live, gap_sessions=identity.GAP_SESSIONS,
        price_jump=identity.PRICE_JUMP, split_days=splits,
    )  # fmt: skip
    reported = [
        {"kind": "increment", "symbol": symbol, "ticker": ticker, "valid_from": "",
         "valid_to": "", "disposition": why, "reason": "", "pieces": ""}
        for why, rows in (
            (pit.ALREADY_LIVE, got.existing),
            (pit.NO_KEY, [(t, "") for t in got.unkeyed]),
            ("continuation", list(got.continuations)),
            *((f"held_{rule}", [(t, "")]) for t, rule in got.cik_held),
            ("rename_proposed", list(got.renames)),
            ("held_stock", [(t, "") for t in got.held_stocks]),
            (pit.CLAIMED_TWICE, [(t, "") for t in got.claimed_twice]),
            ("before_break", [(t, "") for t in got.before_break]),
        )
        for ticker, symbol in rows
    ]  # fmt: skip
    plan = replace(got.plan, accounting=tuple(reported))
    inputs = {
        "pinned_map": pinned_map,
        "pinned_map_gap_list_sha256": hashlib.sha256(gap_bytes).hexdigest(),
        "captures_sha256": _files_sha256(pages),
        "day_closes_sha256": hashlib.sha256(
            canonical_json({d.isoformat(): days[d] for d in sorted(days)}).encode()
        ).hexdigest(),
        "live_spans_sha256": live_sha,
        "live_identifiers_sha256": _identifiers_sha256(identifiers),
        "rule": increment.INCREMENT_RULE_ID,
    }
    name, files = render_pit_map(old_spans, plan, inputs, gap_bytes, version_date)
    return PitBuild(name, files, plan, old_spans)


def _pit_report(build: PitBuild) -> dict[str, Any]:
    doc = json.loads(build.files["map_diff.json"])
    return {
        "map": build.name,
        "install_spans_sha256": manifest_sha256(build.files),
        "diff": doc["diff"],
        "pit": doc["pit"],
    }


class TickerEntityMapPitBuilder(_WriterBatch):
    """The --pit-anchor run: a scratch map version from the pit capture; writes no table."""

    job_name = _JOB
    compute_version = "1.0.0"

    def __init__(self, db_dsn: str, args: argparse.Namespace, out_root: Path = _OUT_ROOT):
        super().__init__(db_dsn)
        self._dsn = db_dsn
        self._args = args
        self._out_root = out_root

    async def execute(self, pool: asyncpg.Pool) -> None:
        args = self._args
        refuse_install_path(args.out, self._out_root)
        gap_bytes = (args.map_dir / "gap_list.csv").read_bytes()
        check_pinned_map(args.map_dir.name, gap_bytes, args.pinned_map_digest)
        if args.version_date == args.map_dir.name.split("_")[0]:
            raise ValueError(
                f"--version-date {args.version_date} names the pinned map's own directory"
            )
        async with pool.acquire() as conn:
            if args.pit_increment:
                build = await build_increment_map(
                    conn, args.data_root, gap_bytes, args.map_dir.name, args.version_date,
                    args.pinned_spans_sha256,
                )  # fmt: skip
            else:
                build = await build_pit_map(
                    conn, self._dsn, gap_bytes, args.map_dir.name, args.version_date,
                    args.pinned_spans_sha256,
                )  # fmt: skip
        write_map_files(args.out / build.name, build.files)
        self.logger.info("ticker_entity_map.pit_done", out=str(args.out / build.name))
        print(json.dumps({"out": str(args.out / build.name), **_pit_report(build)},
                         indent=2, sort_keys=True))  # fmt: skip


def attached_identifier_ids(
    rows: Sequence[Mapping[str, Any]], attached: Mapping[str, str]
) -> dict[str, Any]:
    """The live composite FIGI identifier row each P1 symbol's spans attach to. Refuses unless
    every symbol has exactly the composite FIGI the plan named: nothing is attached to a guess."""
    found: dict[str, Mapping[str, Any]] = {}
    for r in rows:
        if r["symbol"] in found:
            raise InstallRefused(f"{r['symbol']} carries two live composite FIGIs")
        found[r["symbol"]] = r
    ids: dict[str, Any] = {}
    for symbol, figi in sorted(attached.items()):
        row = found.get(symbol)
        if row is None or row["value"] != figi:
            raise InstallRefused(
                f"{symbol}: no live composite FIGI identifier {figi} to attach its spans to"
            )
        ids[symbol] = row["security_identifier_id"]
    return ids


async def install_pit_plan(
    conn: asyncpg.Connection, build: PitBuild, lineage: Mapping[str, Any]
) -> dict[str, Any]:
    """Write the plan in the caller's transaction: instrument rows (the stage 2 exception),
    identifiers, then spans. Refuses unless the live spans are then exactly the pinned spans plus
    the plan's and every instrument row the plan names exists."""
    plan = build.plan
    before = {_row_key(r) for r in await conn.fetch(_LIVE_SQL)}
    result = await onboard_stage2_instruments(conn, pit_stage2_rows(plan))
    idents = plan.identifiers
    got = await conn.fetch(
        _PIT_INSERT_IDENTIFIERS_SQL, [i.symbol for i in idents], [i.scheme for i in idents],
        [i.value for i in idents], [i.valid_from for i in idents], [i.valid_to for i in idents],
        [i.reference_raw_id for i in idents],
    )  # fmt: skip
    if len(got) != len(idents):
        raise InstallRefused(f"{len(got)} identifiers written, {len(idents)} planned")
    sid = {(r["symbol"], r["scheme"]): r["security_identifier_id"] for r in got}
    kind = {s.symbol: s.key_kind for s in plan.securities}
    attached = attached_identifier_ids(
        await conn.fetch(_PIT_ATTACH_IDENTIFIERS_SQL, sorted(plan.attached_figi)),
        plan.attached_figi,
    )
    spans = [
        NewSpan(s.symbol, s.ticker, s.start, s.end or _OPEN, "pit", "", s.reference_raw_id,
                s.evidence)
        for s in plan.spans
    ]  # fmt: skip
    await conn.execute(
        _INSERT_SPANS_SQL,
        [
            attached[s.symbol] if s.symbol in attached else sid[(s.symbol, kind[s.symbol])]
            for s in spans
        ],
        [s.symbol for s in spans], [s.ticker for s in spans], [s.start for s in spans],
        [None if s.end == _OPEN else s.end for s in spans],
        [s.reference_raw_id for s in spans], [install_evidence(s, lineage) for s in spans],
    )  # fmt: skip
    after = {_row_key(r) for r in await conn.fetch(_LIVE_SQL)}
    want = before | {(s.symbol, s.ticker, s.start, s.end) for s in spans}
    if after != want or len(after) != len(before) + len(spans):
        raise InstallRefused("row balance: the live spans are not the pinned spans plus the plan's")
    return {
        "instruments_inserted": result.inserted, "instruments_already_present": result.already_present,
        "identifiers_inserted": len(got), "spans_inserted": len(spans),
        "spans_on_existing_instruments": sum(s.symbol in attached for s in spans),
        "live_spans_after": len(after),
    }  # fmt: skip


class TickerEntityMapPitInstaller(_WriterBatch):
    """The --pit-install run. One transaction, both tables locked, rehearsal unless --apply."""

    job_name = _JOB
    compute_version = "1.0.0"

    def __init__(self, db_dsn: str, args: argparse.Namespace, out_root: Path = _OUT_ROOT):
        super().__init__(db_dsn)
        self._dsn = db_dsn
        self._args = args
        self._apply = args.apply
        self._out_root = out_root

    async def execute(self, pool: asyncpg.Pool) -> None:
        args = self._args
        files = read_map_dir(args.pit_install)
        if files.digest != args.install_digest:
            raise InstallRefused(
                f"the map is {files.digest}, --install-digest says {args.install_digest}"
            )
        if files.manifest_sha256 != args.install_spans_sha256:
            raise InstallRefused(
                f"the map's files hash to {files.manifest_sha256}, --install-spans-sha256 says "
                f"{args.install_spans_sha256}"
            )
        if files.diff.get("kind") != PIT_KIND:
            raise InstallRefused(f"{files.name} is not a pit-anchor map")
        version_date = files.name.split("_")[0]
        pinned_map = files.diff["inputs"]["pinned_map"]
        target = self._out_root / files.name
        present = check_install_target(target, files.raw)
        install_id = new_install_id(files.digest, datetime.now(UTC))
        copy = self._apply and not present
        outcome = "rolled_back"
        proof: dict[str, Any] = {}
        async with pool.acquire() as conn:
            try:
                async with conn.transaction():
                    await conn.execute(_LOCK_SQL)
                    await conn.execute(_PIT_LOCK_IDENTIFIERS_SQL)
                    build = await self._rebuild(conn, files, pinned_map, version_date)
                    if dict(build.files) != dict(files.raw):
                        differ = sorted(n for n in MAP_FILES if build.files[n] != files.raw[n])
                        raise InstallRefused(
                            f"the plan recomputed from the live tables is not this map: {differ} differ"
                        )
                    await require_massive_quiet(conn)
                    pre_sha = content_sha256(await conn.fetch(_LIVE_SQL))
                    lineage = {
                        "install_id": install_id, "map_digest": files.digest,
                        "map_dir": files.name, "pre_install_sha256": pre_sha,
                        "rows_retired": 0, "rows_inserted": len(build.plan.spans),
                        "kind": PIT_KIND,
                        "new_symbols": sorted(s.symbol for s in build.plan.securities),
                    }  # fmt: skip
                    written = await install_pit_plan(conn, build, lineage)
                    if not self._apply:
                        proof = await self._prove_rollback(conn, build, files, install_id, pre_sha)
                        raise _Rehearsal
                outcome = "installed"
            except _Rehearsal:
                outcome = "rolled_back"
        if copy and outcome == "installed":
            self.logger.info("ticker_entity_map.pit_install_committed", install_id=install_id)
            staging = self._out_root.parent / f".staging_{install_id}"
            _stage(staging, files.raw)
            self._out_root.mkdir(parents=True, exist_ok=True)
            os.rename(staging, target)
        print(json.dumps({
            "mode": "pit_install", "apply": self._apply, "outcome": outcome,
            "install_id": install_id, "map": files.name, "written": written,
            "by_year": pit_by_year(build.plan), "rollback_proof": proof,
        }, indent=2, sort_keys=True, default=str))  # fmt: skip

    async def _rebuild(
        self, conn: asyncpg.Connection, files: MapFiles, pinned_map: str, version_date: str
    ) -> PitBuild:
        """The plan recomputed by the planner that built this map, from the pinned inputs."""
        gap_bytes = files.raw["gap_list.csv"]
        pinned = hashlib.sha256(files.raw["pinned_spans.csv"]).hexdigest()
        if files.diff.get("planner") == increment.INCREMENT_MAP_VERSION:
            return await build_increment_map(
                conn, self._args.data_root, gap_bytes, pinned_map, version_date, pinned
            )
        return await build_pit_map(conn, self._dsn, gap_bytes, pinned_map, version_date, pinned)

    async def _prove_rollback(
        self,
        conn: asyncpg.Connection,
        build: PitBuild,
        files: MapFiles,
        install_id: str,
        pre_sha: str,
    ) -> dict[str, Any]:
        """Inside the rehearsal transaction: roll the install back, require the live rows to hash
        to their pre-install value, plan again from the tables as the rollback left them (the
        inactive instrument rows stay; the plan reuses their symbols) and require the same files
        byte for byte, then install that plan again and check the balance."""
        rolled = await rollback_in_transaction(conn, install_id, False)
        again = await self._rebuild(
            conn, files, files.diff["inputs"]["pinned_map"], files.name.split("_")[0]
        )
        differ = sorted(n for n in MAP_FILES if again.files[n] != files.raw[n])
        same = not differ
        if not same:
            raise InstallRefused(
                f"a plan after the rollback is not the plan that was installed: {differ} differ"
            )
        lineage = {
            "install_id": f"{install_id}-reinstall", "map_digest": files.digest,
            "map_dir": files.name, "pre_install_sha256": pre_sha, "rows_retired": 0,
            "rows_inserted": len(again.plan.spans), "kind": PIT_KIND,
            "new_symbols": sorted(s.symbol for s in again.plan.securities),
        }  # fmt: skip
        if rolled["identifiers_retired"] != len(build.plan.identifiers):
            raise InstallRefused(
                f"the rollback retired {rolled['identifiers_retired']} identifiers, the install "
                f"inserted {len(build.plan.identifiers)}"
            )
        reinstall = await install_pit_plan(conn, again, lineage)
        return {
            "rollback": rolled,
            "pre_install_sha256": pre_sha,
            "live_rows_equal_pre_install": rolled["post_rollback_sha256"] == pre_sha,
            "replan_files_identical": same,
            "reinstall": reinstall,
        }


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the stage 1 ticker-entity map")
    parser.add_argument("--apply", action="store_true", help="commit; default rolls back")
    parser.add_argument("--amend", type=Path, help="the identity witness spans CSV (design 8c)")
    parser.add_argument("--amend-sha256", help="--amend: the pinned sha256 of the spans CSV")
    parser.add_argument("--amend-candidates", type=Path, help="--amend: the candidates CSV")
    parser.add_argument("--gap-list", type=Path, help="--amend: the gap list the witness read")
    add_archive_end_argument(parser)
    parser.add_argument("--documentary", type=Path, help="documentary_placements.csv (design 8c)")
    parser.add_argument("--documentary-sha256", help="--documentary: the pinned sha256")
    parser.add_argument("--regions", type=Path, help="--documentary: documentary_spans.csv")
    parser.add_argument("--regions-sha256", help="--documentary: its pinned sha256")
    parser.add_argument("--map-dir", type=Path, help="--documentary: the pinned map directory")
    parser.add_argument("--pinned-map-digest", help="--documentary: its 12-digit digest")
    parser.add_argument("--pinned-spans-sha256", help="--documentary: sha256 of the live spans")
    parser.add_argument("--out", type=Path, help="--documentary: scratch output root")
    parser.add_argument(
        "--witness-archive-end", type=date.fromisoformat,
        help="--documentary: the archive end the 2026-11-13 witness run read (YYYY-MM-DD); its "
        "placed spans that stop there reopen",
    )  # fmt: skip
    parser.add_argument("--version-date", help="--documentary: YYYYMMDD of the new map name")
    parser.add_argument("--lost-1d", type=Path, help="--documentary: 1d classified lost rows")
    parser.add_argument("--lost-5m", type=Path, help="--documentary: 5m classified lost rows")
    parser.add_argument(
        "--hidden-1d",
        action="append",
        default=[],
        help="--documentary: SYMBOL:SESSION:TICKER, a 1d row the classification hid as no bar",
    )
    parser.add_argument(
        "--coverage-summary", type=Path, help="--documentary: coverage_summary.json"
    )
    parser.add_argument("--install", type=Path, help="install this scratch map version (8c)")
    parser.add_argument("--install-digest", help="--install: the map's 12-digit digest")
    parser.add_argument(
        "--install-spans-sha256",
        help="--install: the map's file manifest digest, printed by the --documentary run",
    )
    parser.add_argument(
        "--accept-loaded-rows",
        action="store_true",
        help="--rollback: proceed although Massive load rows cite the spans being rolled back",
    )
    parser.add_argument(
        "--untouched",
        help="--install: comma-separated names the plan must not touch (may be empty)",
    )
    parser.add_argument("--rollback", metavar="INSTALL_ID", help="undo a recorded install")
    parser.add_argument(
        "--pit-anchor", action="store_true",
        help="build a scratch map version from the pit snapshots (needs --map-dir, "
        "--pinned-map-digest, --pinned-spans-sha256, --out, --version-date); writes no table",
    )  # fmt: skip
    parser.add_argument(
        "--pit-increment", action="store_true",
        help="build a scratch map of the securities listed since the closed list (todo 857), from "
        "the loaded captures and day files; arguments as --pit-anchor; writes no table",
    )  # fmt: skip
    parser.add_argument("--data-root", type=Path, default=identity.DATA_ROOT, help="Massive data")
    parser.add_argument(
        "--pit-install",
        type=Path,
        help="install a pit-anchor scratch map (needs --install-digest, --install-spans-sha256)",
    )
    parser.add_argument("--end-span", metavar="SYMBOL", help="end one open span of the name")
    parser.add_argument("--end-spans", type=Path, metavar="ENDS_CSV", help="end a planned list")
    parser.add_argument("--end-spans-sha256", help="--end-spans: the sha256 the plan printed")
    parser.add_argument("--open-span", metavar="SYMBOL", help="open one span of the name by hand")
    parser.add_argument(
        "--retract-span", metavar="SYMBOL", help="retire the span --open-span wrote"
    )
    parser.add_argument(
        "--valid-from", help="--open-span, --retract-span: the span's first day (YYYY-MM-DD)"
    )
    parser.add_argument(
        "--identity-proof",
        help="--open-span: the comparison that stands in for a listed identifier",
    )
    parser.add_argument(
        "--start-proof",
        help="--open-span: what proves the days before a loaded capture confirmed the ticker",
    )
    parser.add_argument(
        "--end-proof",
        help="--open-span --valid-to: what proves the end when no delisted record does",
    )
    parser.add_argument(
        "--ticker", help="--end-span, --open-span, --retract-span: the span's ticker"
    )
    parser.add_argument(
        "--valid-to",
        help="--end-span, --open-span: first day not the name's (YYYY-MM-DD); --end-span takes "
        "'open' to reopen",
    )
    parser.add_argument("--reason", help="--end-span: the ruling, stored on both rows")
    parser.add_argument(
        "--attach-cik",
        type=Path,
        metavar="NAMES_FILE",
        help="add the cik_ticker identifier of each listed name from its overview answer",
    )
    args = parser.parse_args()
    span_args = (args.ticker, args.reason)
    others = (
        "amend", "documentary", "install", "rollback", "pit_anchor", "pit_increment", "pit_install",
    )  # fmt: skip
    one_span = [n for n in ("end_span", "open_span", "retract_span") if getattr(args, n)]
    if one_span:
        if len(one_span) > 1 or not all(span_args) or any(getattr(args, n) for n in others):
            parser.error(
                "--end-span, --open-span and --retract-span each need --ticker and --reason, "
                "and are runs of their own"
            )
    elif any(span_args):
        parser.error("--ticker and --reason belong to --end-span, --open-span and --retract-span")
    if args.end_span and not args.valid_to:
        parser.error("--end-span and --valid-to go together")
    if args.valid_to and not (args.end_span or args.open_span):
        parser.error("--valid-to belongs to --end-span and --open-span")
    if args.open_span and args.valid_to == _OPEN_END:
        parser.error("--open-span --valid-to takes a date")
    if args.open_span and not args.valid_from:
        parser.error("--open-span and --valid-from go together")
    if args.valid_from and not (args.open_span or args.retract_span):
        parser.error("--valid-from belongs to --open-span and --retract-span")
    if (args.identity_proof or args.start_proof or args.end_proof) and not args.open_span:
        parser.error("--identity-proof, --start-proof and --end-proof belong to --open-span")
    if args.end_spans or args.end_spans_sha256:
        if one_span or args.attach_cik or any(getattr(args, n) for n in others):
            parser.error("--end-spans is a run of its own")
        if not (args.end_spans and args.end_spans_sha256):
            parser.error("--end-spans and --end-spans-sha256 go together")
    if args.attach_cik:
        if one_span or any(getattr(args, n) for n in others):
            parser.error("--attach-cik is a run of its own")
    scratch = args.pit_anchor or args.pit_increment
    if scratch and (args.pit_install or args.install or args.rollback or args.documentary):
        parser.error("--pit-anchor and --pit-increment are runs of their own")
    if scratch:
        needed = ("map_dir", "pinned_map_digest", "out", "version_date")
        if args.pit_anchor:
            needed += ("pinned_spans_sha256",)  # the increment may take the live spans as they are
        if (
            args.apply
            or (args.pit_anchor and args.pit_increment)
            or not all(getattr(args, n) for n in needed)
        ):
            parser.error(f"--pit-anchor or --pit-increment needs {needed} and takes no --apply")
    if args.pit_install:
        if args.install or args.rollback or args.documentary or args.amend:
            parser.error("--pit-install is a run of its own")
        if not (args.install_digest and args.install_spans_sha256):
            parser.error("--pit-install needs --install-digest and --install-spans-sha256")
    if args.install and args.rollback:
        parser.error("--install and --rollback are separate runs")
    if (args.install or args.rollback) and (args.documentary or args.amend):
        parser.error("--install and --rollback take no --documentary or --amend")
    reopen = args.end_span and args.valid_to == _OPEN_END
    if args.accept_loaded_rows and not (args.rollback or args.retract_span or reopen):
        parser.error(
            "--accept-loaded-rows belongs to --rollback, --retract-span and --valid-to open"
        )
    if args.install:
        needed = (
            "install_digest",
            "install_spans_sha256",
            "lost_1d",
            "lost_5m",
            "coverage_summary",
        )
        if [n for n in needed if not getattr(args, n)] or args.untouched is None:
            parser.error(f"--install needs --untouched and {needed}")
    if args.documentary:
        needed = ("documentary_sha256", "regions", "regions_sha256", "map_dir",
                  "pinned_map_digest", "out", "version_date", "pinned_spans_sha256", "lost_1d", "lost_5m",
                  "coverage_summary")  # fmt: skip
        if args.apply or args.amend or [n for n in needed if not getattr(args, n)]:
            parser.error(f"--documentary needs {needed} and takes no --apply or --amend")
    if args.amend and not (args.amend_sha256 and args.amend_candidates and args.gap_list):
        parser.error("--amend needs --amend-sha256, --amend-candidates and --gap-list")
    try:
        init_otel_providers(f"indicagent-{_JOB}")
    except OTelInitError:
        pass
    settings = Settings()
    db_dsn = settings.database_url.replace("postgresql+asyncpg://", "postgresql://")
    batch: _WriterBatch
    if args.end_span:
        batch = TickerEntityMapSpanEnd(db_dsn, args)
    elif args.open_span or args.retract_span:
        batch = TickerEntityMapSpanOpen(db_dsn, args)
    elif args.end_spans:
        batch = TickerEntityMapSpanEnds(db_dsn, args)
    elif args.attach_cik:
        batch = TickerEntityMapCikAttach(db_dsn, args)
    elif scratch:
        batch = TickerEntityMapPitBuilder(db_dsn, args)
    elif args.pit_install:
        batch = TickerEntityMapPitInstaller(db_dsn, args)
    elif args.install or args.rollback:
        batch = TickerEntityMapInstaller(db_dsn, args)
    elif args.documentary:
        batch = TickerEntityMapDocumentary(db_dsn, args)
    elif args.amend:
        batch = TickerEntityMapAmender(db_dsn, args.apply, args)
    else:
        batch = TickerEntityMapWriter(db_dsn, args.apply)
    run_batch(batch, args)


if __name__ == "__main__":
    main()
