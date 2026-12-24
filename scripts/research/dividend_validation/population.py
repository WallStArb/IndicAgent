"""Who is in the panel, who Massive is silent on, and the preregistered V1 sample. Pure."""

from __future__ import annotations

import hashlib
import pickle
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from src.intelligence.bars import massive_dividends_v2 as v2
from src.intelligence.bars.massive_symbol_map import TickerSpan

FIRST_MEMBER_DAY = date(2004, 1, 1)
LAST_MEMBER_DAY = date(2025, 12, 23)  # the review's universe: 12,857 names, 976,346 cells
SAMPLE_PER_TYPE = 200


@dataclass
class Inputs:
    capture_date: date
    index: v2.CompanyIndex
    collapsed: v2.Collapsed
    records: list
    spans: list[TickerSpan]
    identities: list[v2.SymbolIdentity]
    instruments: dict[str, bool]  # symbol -> is_active
    membership: list[tuple[str, date, str]]  # (symbol, as_of, member type)
    prev_close: dict[str, dict[date, float]]
    yahoo_coverage: dict[str, tuple[date, date]]
    yahoo_events: list[tuple[str, date, float, float]]


def load_inputs(path: Path) -> Inputs:
    """Load the extract and map the whole capture (a contested record names other symbols)."""
    d = pickle.loads(path.read_bytes())
    index = v2.CompanyIndex(d["spans"], d["identities"], d["capture_date"])
    collapsed = v2.collapse_events(d["records"], index, d["capture_date"])
    return Inputs(index=index, collapsed=collapsed, **d)


def member_cells(inputs: Inputs) -> list[tuple[str, date]]:
    return [(s, a) for s, a, _ in inputs.membership if FIRST_MEMBER_DAY <= a <= LAST_MEMBER_DAY]


def is_live(spans: list[TickerSpan]) -> bool:
    """Live: the last ticker span is open. Dead: it is closed (not instruments.is_active)."""
    return max(spans, key=lambda s: s.valid_from).valid_to is None


def current_ticker(spans: list[TickerSpan]) -> str:
    return max(spans, key=lambda s: s.valid_from).ticker


def massive_silent(collapsed: v2.Collapsed, symbol: str) -> bool:
    """No listed or contested ex-date maps to the symbol under the v2 mapping."""
    return not (collapsed.reported_dates.get(symbol) or collapsed.contested_dates.get(symbol))


def silent_trading_members(inputs: Inputs) -> list[str]:
    """Member names Massive is silent on, inactive in instruments, with an open ticker span."""
    members = {s for s, _ in member_cells(inputs)}
    return sorted(
        s
        for s in members
        if s in inputs.index.by_symbol
        and not inputs.instruments[s]
        and is_live(inputs.index.by_symbol[s])
        and massive_silent(inputs.collapsed, s)
    )


def v1_sample(
    names: list[str], types: dict[str, str | None], per_type: int = SAMPLE_PER_TYPE
) -> list[str]:
    """Plan V1: per type (CS, ETF, ADRC), the first `per_type` names by md5(symbol + "v1")."""
    by_type: dict[str, list[str]] = defaultdict(list)
    for name in names:
        if types.get(name) in v2.CLAIMABLE_TYPES:
            by_type[types[name]].append(name)
    return sorted(
        name
        for group in by_type.values()
        for name in sorted(group, key=lambda s: hashlib.md5(f"{s}v1".encode()).hexdigest())[
            :per_type
        ]
    )
