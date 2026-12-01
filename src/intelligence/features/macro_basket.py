"""The macro basket: which instrument holds each macro role (todo 475).

The daily macro builders read six reference instruments by role (`kernels.macro.MACRO_ROLES`).
Membership is ITR data: one human row of `instrument_tags` per role, tag `macro_basket_<role>`
(migration 641 seeds today's six). `read_macro_basket` reads it once at the builder edge, as of a
horizon, and refuses unless every role has exactly one active member with enough 1d history; the
kernels below stay pure functions of the arguments they are handed. The basket enters every unit's
input digest, so a changed member re-keys the units that read it and old rows are never reused.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from src.intelligence.features.kernels.macro import MACRO_ROLES, MacroBasket

TAG_PREFIX = "macro_basket_"

# Callers map roles to symbols by position (`zip(MACRO_ROLES, basket)`): the two orders must agree.
if MacroBasket._fields != MACRO_ROLES:
    raise ImportError("MacroBasket fields and MACRO_ROLES differ in order")

_MEMBERS_SQL = """
SELECT tag, symbol FROM instrument_tags
WHERE tag = ANY(%s) AND source = 'human'
  AND valid_from <= %s AND (valid_to IS NULL OR valid_to > %s)
ORDER BY tag, symbol
"""
_COVERAGE_SQL = """
SELECT count(*) FROM market_data_ohlcv_tradeable
WHERE symbol = %s AND timeframe = '1d' AND timestamp < %s
"""


class MacroBasketError(ValueError):
    """The basket is not exactly one covered member per role."""


def tag_for(role: str) -> str:
    return f"{TAG_PREFIX}{role}"


def read_macro_basket(conn: Any, as_of: datetime, min_bars: int) -> MacroBasket:
    """The basket as of `as_of`. Raises `MacroBasketError` naming every problem: a missing role, a
    role with more than one active member, or a member with fewer than `min_bars` daily bars
    before `as_of` (the history the beta and cross-asset windows need)."""
    if as_of.tzinfo is None:
        raise ValueError("read_macro_basket: as_of must be tz-aware")
    tags = [tag_for(role) for role in MACRO_ROLES]
    with conn.cursor() as cur:
        cur.execute(_MEMBERS_SQL, (tags, as_of, as_of))
        rows = cur.fetchall()
    members: dict[str, list[str]] = {role: [] for role in MACRO_ROLES}
    for tag, symbol in rows:
        members[tag.removeprefix(TAG_PREFIX)].append(symbol)
    problems = [f"role {r}: no active member" for r, m in members.items() if not m]
    problems += [f"role {r}: {len(m)} members {m}" for r, m in members.items() if len(m) > 1]
    if not problems:
        chosen = {r: m[0] for r, m in members.items()}
        if len(set(chosen.values())) != len(chosen):
            problems.append(f"one instrument holds two roles: {chosen}")
        with conn.cursor() as cur:
            for role, symbol in chosen.items():
                cur.execute(_COVERAGE_SQL, (symbol, as_of))
                bars = int(cur.fetchone()[0])
                if bars < min_bars:
                    problems.append(
                        f"role {role}: {symbol} has {bars} daily bars before {as_of:%Y-%m-%d}, "
                        f"needs {min_bars}"
                    )
    if problems:
        raise MacroBasketError("macro basket is not usable: " + "; ".join(problems))
    return MacroBasket(
        equity=chosen["equity"],
        long_rate=chosen["long_rate"],
        short_rate=chosen["short_rate"],
        inflation_linked=chosen["inflation_linked"],
        high_yield=chosen["high_yield"],
        investment_grade=chosen["investment_grade"],
    )
