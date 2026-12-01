"""Todo 475: the macro basket is ITR data read at the builder edge, and the builders take it as
arguments (no kernel module names a ticker)."""

from __future__ import annotations

import ast
import re
from datetime import UTC, datetime
from pathlib import Path

import pytest

from src.intelligence.features.kernels import macro
from src.intelligence.features.kernels.macro import MACRO_ROLES, build_symbol_beta_series
from src.intelligence.features.macro_basket import (
    MacroBasketError,
    read_macro_basket,
    tag_for,
)
from tests.unit.intelligence.macro_basket_fixture import SEEDED_BASKET
from tests.unit.intelligence.test_beta_series_gaps import CONFIG, _bars, _walk

AS_OF = datetime(2026, 11, 30, tzinfo=UTC)
MIN_BARS = 312


class _Conn:
    """The two reads of `read_macro_basket`: the role tags' members and each member's 1d bars."""

    def __init__(self, members: list[tuple[str, str]], bars: dict[str, int] | None = None):
        self.members, self.bars, self._row = members, bars or {}, None

    def cursor(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql, params):
        if "FROM instrument_tags" in sql:
            self._row = list(self.members)
        else:
            self._row = (self.bars.get(params[0], 5000),)

    def fetchall(self):
        return self._row

    def fetchone(self):
        return self._row


def _members(**override: str | None) -> list[tuple[str, str]]:
    chosen = dict(zip(MACRO_ROLES, SEEDED_BASKET, strict=True)) | override
    return [(tag_for(role), sym) for role, sym in chosen.items() if sym is not None]


def test_the_basket_is_read_by_role():
    assert read_macro_basket(_Conn(_members()), AS_OF, MIN_BARS) == SEEDED_BASKET


def test_a_missing_role_is_refused_by_name():
    with pytest.raises(MacroBasketError, match="role high_yield: no active member"):
        read_macro_basket(_Conn(_members(high_yield=None)), AS_OF, MIN_BARS)


def test_a_duplicated_role_is_refused_not_resolved():
    members = _members() + [(tag_for("equity"), "QQQ")]
    with pytest.raises(MacroBasketError, match=r"role equity: 2 members \['SPY', 'QQQ'\]"):
        read_macro_basket(_Conn(members), AS_OF, MIN_BARS)


def test_one_instrument_in_two_roles_is_refused():
    with pytest.raises(MacroBasketError, match="one instrument holds two roles"):
        read_macro_basket(_Conn(_members(short_rate="TLT")), AS_OF, MIN_BARS)


def test_a_member_without_history_coverage_is_refused():
    conn = _Conn(_members(), bars={"HYG": 100})
    with pytest.raises(MacroBasketError, match="role high_yield: HYG has 100 daily bars"):
        read_macro_basket(conn, AS_OF, MIN_BARS)


def test_every_problem_is_reported_together():
    conn = _Conn(_members(equity=None, long_rate=None))
    with pytest.raises(MacroBasketError) as raised:
        read_macro_basket(conn, AS_OF, MIN_BARS)
    assert "role equity: no active member" in str(raised.value)
    assert "role long_rate: no active member" in str(raised.value)


def test_the_reader_needs_a_tz_aware_horizon():
    with pytest.raises(ValueError, match="tz-aware"):
        read_macro_basket(_Conn(_members()), datetime(2026, 11, 30), MIN_BARS)


def test_the_self_regression_exclusion_follows_the_basket_not_a_ticker():
    """A symbol is excluded from the equity beta because it IS the basket's equity member: the
    name SPY earns no exclusion when another instrument holds the role."""
    sym, eq, rate = (_bars(_walk(80, seed)) for seed in (1, 2, 3))
    as_equity = build_symbol_beta_series(sym, eq, rate, "AAA", CONFIG, "AAA", "TLT")
    assert as_equity and all(pair[0] is None for pair in as_equity.values())
    as_spy_with_other_member = build_symbol_beta_series(sym, eq, rate, "SPY", CONFIG, "QQQ", "TLT")
    assert any(pair[0] is not None for pair in as_spy_with_other_member.values())
    as_long_rate = build_symbol_beta_series(sym, eq, rate, "AAA", CONFIG, "SPY", "AAA")
    assert as_long_rate and all(pair[1] is None for pair in as_long_rate.values())


def test_the_role_names_are_the_code_identity_and_no_kernel_names_a_ticker():
    assert macro._CLOSE_EXTERNALS == tuple(f"ref_{role}_close" for role in MACRO_ROLES)
    root = Path(macro.__file__).parent
    pattern = re.compile(r"^(SPY|TLT|SHY|TIP|HYG|LQD)$")
    for path in root.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                assert not pattern.match(node.value), f"{path.name}: ticker {node.value!r} in code"


def test_the_migration_seeds_exactly_the_six_roles_with_a_horizon_safe_valid_from():
    sql = (
        Path(__file__).parents[3] / "production/migrations/641_macro_basket_tags.sql"
    ).read_text()
    for role, symbol in zip(MACRO_ROLES, SEEDED_BASKET, strict=True):
        assert f"('{symbol}', '{tag_for(role)}')" in sql
        assert f"('{tag_for(role)}', 'signal_role'" in sql
    assert "TIMESTAMPTZ '2000-01-01 00:00:00+00'" in sql  # not now(): the reader is point in time
    assert sql.count("ON CONFLICT") == 2 and "'definitional'" in sql
