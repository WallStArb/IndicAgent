"""Gate the stored feature columns of feature_vectors per timeframe and name (todo 564 done-when
3; todo 584 design D3, gates G1-G3). A column that carries no information, starts far later than
its declared memory, or is mostly an exact 0.0 fill reads as real to the S0 read; the gates name
it when it appears in a stage's output or in a pilot chunk before a full pass.

Screened columns are the registry's numeric feature columns (`feature_vectors_numeric_columns`).
Per (tf, name) and column:
- G1 dead: all NULL, no finite value (all NaN or infinite), or one value across its finite rows
  (NaN warmup and infinities do not make a constant column live), outside the registry's declared
  applicable outputs for the timeframe. A name whose column is constant, or an object-dependent
  column that is all NULL on the name (its object never formed there), fails G1 only when the column is
  dead on every judged name (the report's `dead`); otherwise it is disclosed in
  `constant_disclosed` (ledger 2026-11-25a, the 2026-11-20 materiality rule; G6 gives the names
  with no object). A covered name that never paid a dividend is a known zero, not a constant. The control canary_constant must
  hold its declared value on every row.
- G2 warmup gap: the first finite row index minus the column's declared warmup, above
  `threshold.pilot_gate.warmup_gap_bars`. The warmup is the first row the rebuild can store
  (backfill_feature_factory.stored_first_row): the memory of a column it masks inside it, or a
  path-dependent column's definition warmup (the HMM's first refit boundary, a session or week
  anchor), so every column is judged the same way. An object-dependent column is not judged by
  G2: its first finite row is where the market first forms its object (a zone, a swing, a model
  segment), which no declared clock states; G6 reports the share of rows where it exists
  (ledger 2026-11-25a).
- G6 (`--null-gate`): the NULL or non-finite share of the rows past each column's warmup per
  (tf, column), at `infra.corpus_rerun.max_null_fraction`. An object-dependent column is judged
  here only on not being entirely NULL; its share is judged on the rows where its object exists,
  from the units' provenance unit_stats (services/corpus_rerun.py object_share_gate).
- G3 fill audit: the exact-0.0 share of finite post-warmup rows, above
  `threshold.pilot_gate.zero_share_max`, for a column a 0.0 can stand in for. Skipped, each by a
  declared kernel property and never a column list: `zero_is_state` (0.0 is the measured state)
  and the outputs of an `acausal_control` kernel (a deliberate-lookahead control, not a feature).
  `object_dependent` columns are NOT skipped: a 0.0 returned for an absent or unobservable
  object (todo 652's trace found two, fixed in todos 659 and 660) is exactly what G3 exists to
  catch; a column whose 0.0 is a measured state declares `zero_is_state` instead.
- Context clock (G2, G6): the cross-asset record columns (`macro.RECORD_COLUMNS`) are date
  functions of the same series for every name, so a NaN before the first date on which any
  screened name holds a finite value is an input that does not exist yet (HYG begins in 2007),
  never filled. Each name's warmup for them is at least its rows before that date; a name that is
  NaN after it still fails G2. The date is read from the screened rows themselves.
- Dividend coverage (G1, G6): `dividend_yield` is NaN for a name with no `dividend_event_coverage`
  row of a source the feature layer reads (Yahoo or Massive, `DIVIDEND_COVERAGE_ORDER`; unknown,
  never 0.0), so every row of such a name is before its input exists and the name is not judged
  on that column; the count is in the report as `dividend_uncovered_names`. A covered name's first
  finite row is `window - 1` bars after its earliest coverage start when that start is inside its
  stored rows (`covered_dividend_clock`).
- Inherited clock (G2, G6): a column computed from a context column starts no earlier than it
  (`CLOCK_INHERITS`).
- Daily record clock (G2, G6, intraday tfs): a column read from a daily record (an external input
  aligned DAILY_ASOF_CLOSE: beta, residual, distribution, bar statistics, dividend yield) declares
  its warmup in daily rows, and intraday rows repeat the record. Per name the warmup is at least
  the intraday rows through the session of the name's stored 1d row where the record should
  exist: the last row at which the 1d G2 passes a first value (the column's 1d declared warmup,
  or for dividend_yield its coverage clock if later, plus the G2 gap). The position is counted,
  never read from the stored values, so a late 1d fill does not widen the intraday warmup, with
  or without the 1d screen in the same run. A name with fewer 1d rows keeps the declared warmup,
  so it still fails. A column computed from a daily record column takes the latest of its
  sources' clocks, derived from the registry's kernel inputs (todo 652).
- Ruled cells (G1-G3): a failing (gate, column, name) cell that a ledger ruling names in
  `RULED_DISCLOSED` is moved to the report's `ruled` and not counted as a failure; a ruling that
  matches no failing cell is listed in `ruled_stale`. A ruling is a stopgap until the declaration
  it stands in for lands at a re-pin; a ruling the registry's declarations already cover fails the
  unit tests, so the list only shrinks.
A name with no more rows than a column's declared memory is not judged on that column (empty is
expected). Names with fewer than --min-name-rows rows on a timeframe are not judged at all.

The screen is one pass grouped by (tf, symbol): per column the non-null and finite counts, the
first finite row number, finite min and max, and the zero and finite counts after warmup. The row
number is a window over a Merge Append of the chunks' primary-key indexes (EXPLAIN-checked, no sort
of the wide rows). It runs serially, in one snapshot, with no statement timeout. --tf, --symbol and
--pilot filters are served by the primary key (symbol, tf, bar_ts); with none of them the pass
reads the whole hypertable, so run that after the rebuild stops writing. --pilot reads the name
list from the APR key `infra.pilot_gate.names` (JSON list).

Run: .venv/bin/python scripts/ops/ops_feature_column_screen.py [--pilot | --symbol SPY ...]
     [--tf 1d ...] [--min-rows 1000] [--min-name-rows 252]
     [--min-judged-names 65]
Output: a JSON report under logs/ and the gate counts on stdout. Exit 0 when every gate passes,
1 when any gate fails, 2 when nothing was screened, a requested --tf was missing or below
--min-rows, or a timeframe judged fewer than --min-judged-names names, so the completion record can gate on it.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from datetime import UTC, date, datetime
from itertools import batched, groupby
from operator import itemgetter
from pathlib import Path

import psycopg
from psycopg import IsolationLevel, sql

project_root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(project_root))

from services.backfill_feature_factory import (  # noqa: E402
    DIVIDEND_COVERAGE_ORDER,
    DIVIDEND_LATE_FLAGGED_SOURCE,
    TARGET_TIMEFRAMES_KEY,
    build_feature_factory_config,
    get_target_timeframes,
    stored_first_row,
)
from services.batch_support.config import get_list_config  # noqa: E402
from services.batch_support.db import load_config_service_sync  # noqa: E402
from services.corpus_rerun_apr import MAX_NULL_FRACTION_KEY  # noqa: E402
from src.config.settings import get_settings  # noqa: E402
from src.intelligence.features.contract.registry import Alignment, default_registry  # noqa: E402
from src.intelligence.features.feature_vector_persistence import (  # noqa: E402
    feature_vectors_numeric_columns,
)
from src.intelligence.features.kernels.control import _CANARY_CONSTANT_VALUE  # noqa: E402
from src.intelligence.features.kernels.dividend import (  # noqa: E402
    CoverageSource,
    coverage_sources,
    reconciled_amounts,
)
from src.intelligence.features.kernels.macro import (  # noqa: E402
    MACRO_ROLES,
    RECORD_COLUMNS,
    MacroBasket,
)
from src.intelligence.features.macro_basket import read_macro_basket  # noqa: E402

DECLARED_CONSTANTS = {"canary_constant": _CANARY_CONSTANT_VALUE}
REPORT_DIR = project_root / "logs"
# per column: non-null count, finite count, first finite row number, finite min, finite max,
# exact-0.0 rows after warmup, finite rows after warmup
STATS_PER_COLUMN = 7
COLUMNS_PER_PASS = 230  # 7 x 230 + 3 stays under Postgres's 1,664-entry target-list cap
GATES = ("G1", "G2", "G3")
NULL_GATE = "G6"
WARMUP_GAP_KEY = "threshold.pilot_gate.warmup_gap_bars"
ZERO_SHARE_KEY = "threshold.pilot_gate.zero_share_max"
PILOT_NAMES_KEY = "infra.pilot_gate.names"
# Every APR key the screen reads (the corpus rerun pins their values, 186-31).
APR_KEYS: tuple[str, ...] = (
    WARMUP_GAP_KEY,
    ZERO_SHARE_KEY,
    PILOT_NAMES_KEY,
    MAX_NULL_FRACTION_KEY,
    TARGET_TIMEFRAMES_KEY,
)
EXAMPLES = 20  # names listed per failing column in the report; counts are always complete


def classify(non_null: int, finite: int, low: float | None, high: float | None) -> str | None:
    """Name why a column is dead on one name, or None when it carries information."""
    if non_null == 0:
        return "all_null"
    if finite == 0:
        return "no_finite"
    if low == high:
        return "constant"
    return None


def judge(column: str, non_null: int, finite: int, low, high) -> str | None:
    """classify(), except a declared constant must hold its value on every row: it is named
    when any row is NaN or infinite or differs."""
    why = classify(non_null, finite, low, high)
    if column not in DECLARED_CONSTANTS or why in ("all_null", "no_finite"):
        return why
    held = non_null == finite and low == high == DECLARED_CONSTANTS[column]
    return (
        None if held else f"not_declared_constant ({low}..{high}, {non_null - finite} non-finite)"
    )


def applicable_columns(registry, columns: tuple[str, ...], tf: str) -> frozenset[str]:
    """The columns the registry declares meaningful on `tf`. Until the registry carries the
    declaration every column is applicable, so every dead column fails G1."""
    # TODO(584 D1): `KernelRegistry.applicable_outputs(tf)` lands with design D1 (item 2).
    declared = getattr(registry, "applicable_outputs", None)
    return frozenset(columns) if declared is None else frozenset(declared(tf)) & frozenset(columns)


def zero_is_state(registry) -> frozenset[str]:
    """Outputs where 0.0 is a measured state (G3 skips them).

    Declared per kernel since todo 584 item 4c; pinned registry-wide by
    tests/unit/intelligence/test_kernel_no_object_contract.py.
    """
    return frozenset(o for k in registry.kernels for o in k.zero_is_state)


def fill_audit_exempt(registry) -> frozenset[str]:
    """Outputs G3 does not judge: those where a 0.0 cannot stand for a missing input or object.
    Keyed on the declared kernel properties, so a new column is covered by declaring it."""
    controls = (
        o for k in registry.kernels if getattr(k, "acausal_control", False) for o in k.outputs
    )
    return zero_is_state(registry) | frozenset(controls)


def declared_memory(registry, config, columns: tuple[str, ...], tfs) -> dict[str, dict[str, int]]:
    """Per tf, the first row the rebuild can store for each column (stored_first_row): the
    memory of a column the writer masks inside it, or a path-dependent column's definition
    warmup (the first row its value can exist), so G2 and G6 measure every column the same way.
    The warmup is in bars from the series start, but the rebuild stores rows only from bar
    `momentum_zscore_window` and the screen counts stored rows, so each warmup is returned in
    stored rows: stored row k is bar k + the window (todo 662, ledger 2026-11-24c). A column no
    kernel produces, or an applicable one without a declaration, raises: a registry and schema
    mismatch is loud."""
    out: dict[str, dict[str, int]] = {}
    for tf in tfs:
        applicable = applicable_columns(registry, columns, tf)
        per_tf: dict[str, int] = {}
        for column in columns:
            try:
                bars = stored_first_row(registry, column, config, tf)
                per_tf[column] = max(0, bars - config.momentum_zscore_window)
            except Exception:
                if column in applicable:
                    raise
                per_tf[column] = 0  # never judged on this tf: not applicable there
        out[tf] = per_tf
    return out


def object_dependent(registry) -> frozenset[str]:
    """Outputs the registry declares NaN wherever their object does not exist (G6 holds them only
    to not being entirely NULL)."""
    return frozenset(registry.object_dependent_outputs())


def _names(names: list[str]) -> dict:
    """The count of names and a few examples."""
    return {"n_names": len(names), "examples": sorted(names)[:EXAMPLES]}


def _failing(by_column: dict[str, list[str]]) -> dict[str, dict]:
    """Per failing column: the count of names and a few examples."""
    return {c: _names(v) for c, v in sorted(by_column.items())}


def _cells(by_column: Mapping[str, Mapping]) -> int:
    """The (column, name) cells of one gate's per-column report."""
    return sum(v["n_names"] for v in by_column.values())


def registry_declarations(registry) -> dict[str, bool]:
    """Whether the registry carries the D1 declarations G1 and G3 need."""
    return {
        "applicable_outputs": hasattr(registry, "applicable_outputs"),
        "zero_is_state": any(hasattr(k, "zero_is_state") for k in registry.kernels),
    }


def screen_rows(
    columns: tuple[str, ...],
    rows: list[tuple],
    *,
    memory: dict[str, dict[str, int]],
    applicable: dict[str, frozenset[str]],
    fill_exempt: frozenset[str],
    min_rows: int,
    min_name_rows: int,
    warmup_gap_max: int,
    zero_share_max: float,
    clock: Mapping[tuple[str, str], Mapping[str, int]] | None = None,
    object_columns: AbstractSet[str] = frozenset(),
    rulings: Mapping[str, Mapping[tuple[str, str, str], Ruling]] | None = None,
) -> tuple[dict[str, dict], dict[str, int]]:
    """Per-timeframe gate report from the per-(tf, symbol) rows (tf, symbol, row count, then
    STATS_PER_COLUMN per column), and the timeframes skipped below min_rows. Failing cells that
    `rulings` (main passes `RULED_DISCLOSED`) names are reported under `ruled`, not as
    failures."""
    rulings = rulings or {}
    by_tf: dict[str, list[tuple]] = defaultdict(list)
    for tf, symbol, n_rows, *stats in rows:
        by_tf[tf].append((symbol, n_rows, stats))
    report: dict[str, dict] = {}
    skipped: dict[str, int] = {}
    for tf, names in sorted(by_tf.items()):
        n_rows = sum(n for _, n, _ in names)
        if n_rows < min_rows:
            skipped[tf] = n_rows
            continue
        judged = [(symbol, n, stats) for symbol, n, stats in names if n >= min_name_rows]
        reasons: dict[str, Counter] = defaultdict(Counter)
        judged_for: Counter = Counter()  # names a column was judged on (history above its memory)
        fails: dict[str, dict[str, list[str]]] = {g: defaultdict(list) for g in GATES}
        constants: dict[str, list[str]] = defaultdict(list)  # G1 verdict waits on `dead`
        for symbol, n, stats in judged:
            per_column = batched(stats, STATS_PER_COLUMN, strict=True)
            for column, (non_null, finite, first_rn, low, high, zeros, finite_post) in zip(
                columns, per_column, strict=True
            ):
                mem = _effective_memory(memory, clock, tf, symbol, column)
                if n <= mem:
                    continue  # history shorter than the declared memory: empty is expected
                judged_for[column] += 1
                why = judge(column, non_null, finite, low, high)
                if why == "constant" and column == DIVIDEND_COLUMN and low == 0.0:
                    why = None  # covered and never paid: a known zero, not a dead column
                if why:
                    reasons[column][why] += 1
                    if why == "constant" or (column in object_columns and why == "all_null"):
                        # a name property (a one-name constant, an object the name never formed):
                        # G1 fails the column only where it is dead on every judged name
                        constants[column].append(symbol)
                    elif column in applicable[tf]:
                        fails["G1"][column].append(symbol)
                    continue
                if column not in object_columns and first_rn - 1 - mem > warmup_gap_max:
                    fails["G2"][column].append(symbol)
                if (
                    column not in fill_exempt
                    and finite_post
                    and zeros / finite_post > zero_share_max
                ):
                    fails["G3"][column].append(symbol)
        dead = {c: dict(r) for c, r in reasons.items() if r.total() == judged_for[c]}
        disclosed: dict[str, list[str]] = {}
        for column, constant_names in constants.items():
            if column not in applicable[tf]:
                continue
            if column in dead:
                fails["G1"][column].extend(constant_names)
            else:
                disclosed[column] = constant_names
        ruled, stale = apply_rulings(fails, rulings.get(tf, {}), {s for s, _, _ in judged})

        report[tf] = {
            "n_rows": n_rows,
            "n_names": len(names),
            "n_names_judged": len(judged),
            "unjudged_names": sorted(symbol for symbol, n, _ in names if n < min_name_rows),
            "dead": dict(sorted(dead.items())),
            "partial": {c: dict(r) for c, r in sorted(reasons.items()) if c not in dead},
            "constant_disclosed": _failing(disclosed),
            **{gate: _failing(fails[gate]) for gate in GATES},
            "ruled": ruled,
            "ruled_stale": stale,
        }
    return report, skipped


@dataclass(frozen=True)
class Ruling:
    """Why a failing screen cell is disclosed instead of failed, and the ledger entry that rules it."""

    reason: str
    ledger: str


ANY_NAME = "*"  # a ruling key's symbol that matches every name (G3 only)


def apply_rulings(
    fails: dict[str, dict[str, list[str]]],
    rulings: Mapping[tuple[str, str, str], Ruling],
    judged: AbstractSet[str],
) -> tuple[dict[str, dict], list[str]]:
    """Move the failing cells `rulings` names out of `fails` (in place). Returns, per gate and
    column, the ruled names with their reasons and ledger ids, and as `gate/column/symbol` the
    rulings that matched no failing cell though their name was judged (a name outside a
    --symbol or --pilot screen is not stale)."""
    used: set[tuple[str, str, str]] = set()
    ruled: dict[str, dict] = {}
    for gate, by_column in fails.items():
        for column in list(by_column):
            kept, names, hits = [], [], set()
            for symbol in by_column[column]:
                key = (gate, column, symbol)
                if key not in rulings:
                    key = (gate, column, ANY_NAME)
                if key in rulings:
                    names.append(symbol)
                    hits.add(key)
                else:
                    kept.append(symbol)
            if not names:
                continue
            used |= hits
            if kept:
                by_column[column] = kept
            else:
                del by_column[column]
            ruled.setdefault(gate, {})[column] = {
                **_names(names),
                "reasons": sorted({rulings[k].reason for k in hits}),
                "ledger": sorted({rulings[k].ledger for k in hits}),
            }
    stale = sorted(
        "/".join(key)
        for key in rulings
        if key not in used and (key[2] == ANY_NAME or key[2] in judged)
    )
    return dict(sorted(ruled.items())), stale


# Columns whose declared warmup legitimately exceeds every judged name's history, per tf, with the
# reason. G6 fails a column not judged for that reason that is absent here, so an inflated warmup or a
# short-history universe cannot move a column from failing to silently passing: a new member stops
# the screen until it is entered with a reason.
EXPECTED_NOT_JUDGED: dict[str, dict[str, str]] = {
    # hma_slope_z left (todo 44 group 3): a daily-record column, its first stored row is daily row 275, within any 1d history. The mapping stays so a new member enters with a reason.
    "1d": {},
}


_LEDGER_27C = "2026-11-27c"
_LEDGER_03G = "2026-12-03g"  # run dd6898ae: three measured-zero cells of names first screened there
_GK_PK = (
    "garman_klass_vol_z",
    "garman_klass_vol_velocity",
    "parkinson_vol_z",
    "parkinson_vol_velocity",
)
_CASH_LATE = "cash-like: the variance proxy spreads above the z-score floor late, NaN before"
_FLAT_ZERO = (
    "measured zero on a flat or thin name: an unchanged close, a zero range, a close at its level "
    "or a tied comparison, judged over few post-warmup rows; never a fill"
)


_VOLUME_FLOOR = "back-adjusted volume is 1 for years, so the volume z is NaN (volume basis, 588e)"

ROLE_PREFIX = "role:"


def _role(role: str) -> str:
    """A ruling's symbol that is a macro basket role, not a ticker: `resolve_roles` swaps in the
    role's member at run time (todo 475: membership is ITR data, never a list in code)."""
    if role not in MACRO_ROLES:
        raise ValueError(f"{role!r} is not a macro basket role {MACRO_ROLES}")
    return f"{ROLE_PREFIX}{role}"


def resolve_roles(
    rulings: Mapping[str, Mapping[tuple[str, str, str], Ruling]], basket: MacroBasket
) -> dict[str, dict[tuple[str, str, str], Ruling]]:
    """`rulings` with each role symbol replaced by the basket's member for that role."""
    members = basket._asdict()

    def symbol(name: str) -> str:
        return members[name.removeprefix(ROLE_PREFIX)] if name.startswith(ROLE_PREFIX) else name

    return {
        tf: {
            (gate, column, symbol(name)): ruling for (gate, column, name), ruling in by_key.items()
        }
        for tf, by_key in rulings.items()
    }


def _rule(
    gate: str,
    columns: tuple[str, ...],
    symbols: tuple[str, ...],
    reason: str,
    ledger: str = _LEDGER_27C,
) -> dict[tuple[str, str, str], Ruling]:
    return {(gate, c, s): Ruling(reason, ledger) for c in columns for s in symbols}


# Failing cells a ledger ruling discloses instead of failing (ledger 2026-11-27c, run dcb7caa4;
# 2026-12-03g, run dd6898ae):
# per tf, (gate, column, symbol) -> Ruling; ANY_NAME only for a G3 column whose 0.0 the ruling
# holds not to be a fill. Each entry is a stopgap for a declaration that lands at the next re-pin
# (G3: a kernel `zero_is_state`, or NaN where the object is absent; G1: the reference name's own
# factor declared undefined); once the registry covers an entry,
# tests/unit/test_ops_feature_column_screen.py fails until it is deleted. EXPECTED_NOT_JUDGED above
# is the G6 counterpart.
RULED_DISCLOSED: dict[str, dict[tuple[str, str, str], Ruling]] = {
    "1d": {
        **_rule(
            "G1",
            (
                "equity_beta_z",
                "idiosyncratic_volatility",
                "market_residual_lag1_acf",
                "market_residual_return",
                "market_residual_z",
                "residual_beta_stability",
            ),
            (_role("equity"),),
            "the market reference regressed on itself: NaN by construction (kernels/residual.py)",
        ),
        **_rule(
            "G1",
            ("rate_beta_z",),
            (_role("long_rate"),),
            "the rate reference regressed on itself: NaN by construction",
        ),
        **_rule(
            "G1",
            _GK_PK,
            ("SGOV",),
            "cash-like: the range variance proxy never spreads above the z-score floor, so NaN",
        ),
        **_rule("G2", _GK_PK, ("BILS",), _CASH_LATE),
        **_rule("G2", ("yang_zhang_vol_z", "yang_zhang_vol_velocity"), ("SGOV",), _CASH_LATE),
        **_rule(
            "G2",
            ("bar_close_pos", "body_ratio", "lower_wick_ratio", "upper_wick_ratio"),
            ("IDMO~02PL3Z37",),
            "thin early trading: high equals low on 17% of bars, the bar shape is NaN there",
        ),
        **_rule(
            "G2",
            ("up_vol_body_diff", "vol_body_product"),
            ("FSEC",),
            "thin early trading: high equals low on 26% of bars, the body terms are NaN there",
        ),
        # Back-adjusted volume is floored at 1 (migrations 588e, 682): a reverse-split name holds
        # volume 1 for years, the volume z has no variance and is NaN until it varies, so the
        # first finite row sits past the warmup gap. One disclosed property of 21 names (2026-12-15
        # screen of run 9e302e3b), per failing (column, name) pair.
        **_rule(
            "G2",
            (
                "breakout_volume_product",
                "efficiency_volume_product",
                "range_vol_product",
                "ret_vol_product_fast",
                "vol_body_product",
                "vol_skew_product",
            ),
            (
                "APVO~09RRZ8C2",
                "CETX",
                "CSCI",
                "DRYS",
                "EZGO",
                "GASL",
                "GNLN",
                "VMAR",
                "WHLR",
            ),
            _VOLUME_FLOOR,
        ),
        **_rule(
            "G2",
            ("price_vol_corr_fast",),
            (
                "DRYS",
                "GNLN",
                "TANH",
                "WHLR",
            ),
            _VOLUME_FLOOR,
        ),
        **_rule(
            "G2",
            ("price_vol_corr_slow",),
            (
                "DRYS",
                "GNLN",
                "WHLR",
            ),
            _VOLUME_FLOOR,
        ),
        **_rule(
            "G2",
            ("vol_percentile",),
            (
                "CRKN",
                "DRYS",
                "EJH",
                "GNLN",
                "TOPS",
                "WHLR",
            ),
            _VOLUME_FLOOR,
        ),
        **_rule(
            "G2",
            (
                "vol_persistence",
                "volume_z",
            ),
            (
                "ADTX",
                "APVO~09RRZ8C2",
                "CNSP",
                "CRKN",
                "CSCI",
                "DRYS",
                "EJH",
                "EMPD",
                "NSPR",
                "TANH",
                "TOPS",
                "VCIG",
                "WHLR",
            ),
            _VOLUME_FLOOR,
        ),
        **_rule(
            "G2",
            ("vol_std_z",),
            (
                "ADTX",
                "APVO~09RRZ8C2",
                "CNSP",
                "CRKN",
                "DRYS",
                "EJH",
                "EMPD",
                "GNLN",
                "NSPR",
                "TANH",
                "TOPS",
                "VCIG",
                "WHLR",
            ),
            _VOLUME_FLOOR,
        ),
        **_rule(
            "G2",
            ("volume_z_velocity",),
            (
                "ACON",
                "ADTX",
                "APVO~09RRZ8C2",
                "CDT~15879ML2",
                "CNSP",
                "CRKN",
                "CSCI",
                "DRYS",
                "EJH",
                "EMPD",
                "EZGO",
                "GASL",
                "HCTI",
                "NSPR",
                "TANH",
                "TOPS",
                "VCIG",
                "WHLR",
            ),
            _VOLUME_FLOOR,
        ),
        **_rule(
            "G2",
            (
                "vol_persistence",
                "volume_z",
                "volume_z_velocity",
            ),
            ("GNLN",),
            _VOLUME_FLOOR,
        ),
        **_rule("G3", ("breakout_volume_product",), ("AAC~1829432",), _FLAT_ZERO),
        **_rule(
            "G3",
            (
                "efficiency_ratio_fast",
                "efficiency_ratio_slow",
                "range_position",
                "stoch_k_fast",
            ),
            ("PVI",),
            _FLAT_ZERO,
        ),
        **_rule(
            "G3",
            ("efficiency_volume_product",),
            ("BSCK~1657201", "BSCL~1657201", "BSJK~1657201", "HMPT", "PVI"),
            _FLAT_ZERO,
        ),
        **_rule("G3", ("price_position", "swing_low_dist_atr"), ("ALTU~0YMVNVR9",), _FLAT_ZERO),
        **_rule(
            "G3",
            ("range_vol_product",),
            (
                "ALTU~0YMVNVR9",
                "BOAC",
                "CONX",
                "DBKO",
                "FHK",
                "KBND",
                "KRS",
                "NSTB",
                "PIAI",
                "SDK",
                "SJF",
                "SJH~1174610",
                "UVT",
            ),
            _FLAT_ZERO,
        ),
        **_rule(
            "G3",
            ("ret_vol_product_fast",),
            (
                "AKCA",
                "BIL",
                "BSCK~1657201",
                "BSCL~1657201",
                "BSJK~1657201",
                "BSJL~1657201",
                "HMPT",
                "PVI",
                "UNA",
                "VTTI",
            ),
            _FLAT_ZERO,
        ),
        **_rule(
            "G3",
            ("ret_vol_ratio_fast",),
            ("BSCL~1657201", "BSJL~1657201", "COVS", "MEP", "PVI", "TSVT"),
            _FLAT_ZERO,
        ),
        **_rule(
            "G3", ("swing_high_dist_atr",), ("BOAC", "BUFF", "GLG~1365790", "SHCR"), _FLAT_ZERO
        ),
        **_rule("G3", ("swing_velocity_bias",), ("AWA", "ITUS", "TIG~0VM3JWP2"), _FLAT_ZERO),
        **_rule("G3", ("price_position",), ("BBBI", "INHD"), _FLAT_ZERO, _LEDGER_03G),
        **_rule("G3", ("swing_low_dist_atr",), ("DCRE",), _FLAT_ZERO, _LEDGER_03G),
    },
}


def null_share_gate(
    columns: tuple[str, ...],
    rows: list[tuple],
    *,
    memory: dict[str, dict[str, int]],
    applicable: dict[str, frozenset[str]],
    object_columns: frozenset[str],
    max_null_fraction: float,
    min_name_rows: int,
    worst: int = EXAMPLES,
    clock: Mapping[tuple[str, str], Mapping[str, int]] | None = None,
    expected_not_judged: Mapping[str, Mapping[str, str]] = EXPECTED_NOT_JUDGED,
    declared_unknown: Mapping[tuple[str, str], Mapping[str, int]] | None = None,
) -> dict[str, dict]:
    """G6 per tf: the NULL or non-finite share of each applicable column over the rows past its
    declared warmup (`declared_memory`), pooled over the judged names. A column the registry
    declares object dependent fails only when entirely NULL there (its object may not exist).
    An applicable column with judged names but no row past its declared warmup is listed in
    `not_judged_warmup_exceeds_history` with that warmup; it fails unless `expected_not_judged`
    names it for that tf (a reason is on record), so the list is never silent.
    Returns, per tf, the failing columns with their reason and the worst shares, and for each
    object-dependent column the share of rows past its warmup that hold a finite value and the
    names with none (ledger 2026-11-24d: informational, never gated; an HMM column's finite rows
    are the rows a segment is written on).
    `declared_unknown` per (tf, symbol) and column: rows past the clock whose input is unknown
    by declaration (`dividend_window_state`), left out of the rows judged; a finite value on
    more rows than are left is a fill on an unknown input and fails.
    """
    measured: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0, 0])  # [rows, finite]
    # object-dependent columns: [names past warmup, names with no finite row there] (todo 661)
    names_seen: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0, 0])
    judged_tfs: set[str] = set()
    # names holding a finite value on more rows than their known rows, per (tf, column) with a
    # declared-unknown count (every row past the clock is known, judged, or unknown, left out):
    # judged per name, so one name's fill cannot hide another's NaN in the pooled share
    fills: dict[tuple[str, str], list[str]] = defaultdict(list)
    for tf, symbol, n, *stats in rows:
        if n < min_name_rows:
            continue
        judged_tfs.add(tf)
        for column, cell in zip(columns, batched(stats, STATS_PER_COLUMN, strict=True)):
            mem = _effective_memory(memory, clock, tf, symbol, column)
            if n > mem:
                entry = (declared_unknown or {}).get((tf, symbol), {})
                known = n - mem - entry.get(column, 0)
                if column in entry and cell[6] > known:
                    fills[(tf, column)].append(symbol)
                measured[(tf, column)][0] += known
                measured[(tf, column)][1] += cell[6]
                if column in object_columns:
                    names_seen[(tf, column)][0] += 1
                    names_seen[(tf, column)][1] += cell[6] == 0
    out: dict[str, dict] = {}
    for tf in sorted({tf for tf, *_ in rows}):
        shares: dict[str, float] = {}
        failing: dict[str, str] = {}
        not_judged: dict[str, int] = {}
        for column in columns:
            if column not in applicable[tf]:
                continue
            total, finite = measured.get((tf, column), (0, 0))
            if fills.get((tf, column)):
                names = fills[(tf, column)]
                failing[column] = (
                    f"a value where the input is declared unknown on {len(names)} names "
                    f"(more finite rows than known rows), e.g. {names[:worst]}"
                )
                continue
            if not total:
                if tf in judged_tfs:
                    # the declared warmup exceeds every judged name's history (hma_slope_z at 1d:
                    # 7,308 stored rows): not judged, listed with its warmup so it is never silent
                    not_judged[column] = memory[tf][column]
                    if column not in expected_not_judged.get(tf, {}):
                        failing[column] = (
                            f"not judged: declared warmup {memory[tf][column]} exceeds every "
                            "judged history and EXPECTED_NOT_JUDGED has no entry for it"
                        )
                continue
            share = 1 - finite / total
            shares[column] = round(share, 6)
            if column in object_columns:
                if finite == 0:
                    failing[column] = "entirely NULL where its object can exist (object dependent)"
            elif share > max_null_fraction:
                failing[column] = f"null share {share:.1%} > {max_null_fraction:.1%}"
        out[tf] = {
            "max_null_fraction": max_null_fraction,
            "failing": failing,
            "not_judged_warmup_exceeds_history": not_judged,
            "object_present": {
                column: {
                    "names": names_seen[(tf, column)][0],
                    "names_none_present": names_seen[(tf, column)][1],
                    "rows": measured[(tf, column)][0],
                    "present_share": round(
                        measured[(tf, column)][1] / measured[(tf, column)][0], 6
                    ),
                }
                for column in columns
                if column in object_columns
                and column in applicable[tf]
                and measured.get((tf, column), (0,))[0]
            },
            "worst": dict(sorted(shares.items(), key=lambda kv: -kv[1])[:worst]),
        }
    return out


def _effective_memory(memory, clock, tf: str, symbol: str, column: str) -> int:
    """The column's declared warmup, or the name's rows before the column's context clock when
    that is later."""
    declared = memory[tf][column]
    if not clock:
        return declared
    return max(declared, clock.get((tf, symbol), {}).get(column, 0))


DIVIDEND_COLUMN = "dividend_yield"


def uncovered_dividend_clock(
    rows: Iterable[tuple], covered: AbstractSet[str]
) -> dict[tuple[str, str], dict[str, int]]:
    """Per (tf, symbol) without a dividend coverage row, a clock past every row it has: the
    dividend input is unknown for the whole history, so the name is not judged on the column."""
    return {
        (tf, symbol): {DIVIDEND_COLUMN: n_rows}
        for tf, symbol, n_rows, *_ in rows
        if symbol not in covered
    }


def dividend_window_state(
    dates: Sequence[date],
    sources: Sequence[CoverageSource],
    window: int,
    floor: int = 0,
    pre_dates: Sequence[date] = (),
) -> tuple[int, int]:
    """(clock, declared-unknown rows past it) of `dividend_yield` on one name's daily rows, from
    the factory's own `reconciled_amounts` over the same coverage, gaps and late flags (ledger
    line in todo 692): the clock is the first row whose trailing `window` dates are all known
    (the first row a value can exist; G2), and every later row whose window holds an unknown
    date is NaN by declaration, not by failure (G6 leaves it out). `dates` are the stored rows;
    `pre_dates` are the bars just before the first stored row, which the factory reads but the
    table does not hold (the rebuild stores from bar `momentum_zscore_window`), so a stored row
    inside the first `window - 1` rows still sees its whole window. Without them the window is
    known from the stored rows only and the result holds from row `window - 1`. Rows and the
    result count stored rows. Unknown rows count from the larger of the clock and `floor` (the
    column's declared warmup, where G6 starts judging), so none is left out twice. No known
    window: the clock is past every row."""
    lead = len(pre_dates)
    unknown = [math.isnan(v) for v in reconciled_amounts([*pre_dates, *dates], sources).values()]
    clock, after, inside = len(dates), 0, 0
    for i, is_unknown in enumerate(unknown):
        inside += is_unknown
        if i >= window:
            inside -= unknown[i - window]
        row = i - lead
        if row < 0:
            continue
        known = i >= window - 1 and inside == 0
        if clock == len(dates) and known:
            clock = row
        elif clock < len(dates) and not known and row >= floor:
            after += 1
    return clock, after


def check_dividend_floor(floor: int, window: int, config) -> None:
    """Refuse a declaration under which the known-window clock would judge rows it cannot see.
    `floor` counts stored rows and stored row k is bar `momentum_zscore_window + k`, so the first
    stored row has `momentum_zscore_window + floor` bars behind it; the clock reads the
    `window` bars before it (`_bars_before`), which is the whole window when that is at least
    `window - 1`. The floor and the window are in different units: compare in bars."""
    first_bar = config.momentum_zscore_window + floor
    if first_bar < window - 1:
        raise SystemExit(
            f"{DIVIDEND_COLUMN} first stored bar {first_bar} < window - 1 ({window - 1}): the "
            "known-window clock would judge rows it cannot see; fix the declaration first"
        )


def _bars_before(conn, symbol: str, first_bar_ts, n: int) -> list[date]:
    """The dates of the `n` daily tradeable bars just before a name's first stored row, oldest
    first: the bars the factory's trailing window reads and `feature_vectors` does not hold."""
    found = conn.execute(
        "SELECT (timestamp AT TIME ZONE 'UTC')::date FROM market_data_ohlcv_tradeable "
        "WHERE symbol = %s AND timeframe = '1d' AND timestamp < %s "
        "ORDER BY timestamp DESC LIMIT %s",
        (symbol, first_bar_ts, n),
        prepare=True,
    ).fetchall()
    return [d for (d,) in reversed(found)]


def dividend_window_states(
    conn, symbols: Sequence[str] | None, window: int, floor: int
) -> dict[tuple[str, str], tuple[int, int]]:
    """`dividend_window_state` per covered daily name, its rows streamed in key order (no
    full-universe name array: those go superlinear). Read-only."""
    order = list(DIVIDEND_COVERAGE_ORDER)
    spans: dict[str, dict] = defaultdict(dict)
    for symbol, src, lo, hi in conn.execute(
        "SELECT symbol, source, covered_from, covered_to FROM dividend_event_coverage "
        "WHERE source = ANY(%s)",
        (order,),
    ):
        spans[symbol][src] = (lo, hi)
    gaps: dict[str, dict] = defaultdict(lambda: defaultdict(list))
    for symbol, src, lo, hi in conn.execute(
        "SELECT symbol, source, gap_from, gap_to FROM dividend_event_coverage_gap "
        "WHERE source = ANY(%s)",
        (order,),
    ):
        gaps[symbol][src].append((lo, hi))
    late: dict[str, list] = defaultdict(list)
    for symbol, ex_date in conn.execute(
        "SELECT symbol, ex_date FROM dividend_events WHERE source = %s AND declared_on > ex_date",
        (DIVIDEND_LATE_FLAGGED_SOURCE,),
    ):
        late[symbol].append(ex_date)
    query = sql.SQL(
        "SELECT symbol, bar_ts, (bar_ts AT TIME ZONE 'UTC')::date FROM feature_vectors "
        "WHERE tf = '1d'{names} ORDER BY symbol, bar_ts"
    ).format(names=sql.SQL(" AND symbol = ANY(%s)") if symbols else sql.SQL(""))
    out: dict[tuple[str, str], tuple[int, int]] = {}
    with conn.cursor(name="dividend_dates") as cur:
        cur.itersize = 100_000
        cur.execute(query, (list(symbols),) if symbols else ())
        for symbol, rows in groupby(cur, key=itemgetter(0)):
            if symbol not in spans:
                continue  # uncovered: uncovered_dividend_clock already clocks it past every row
            src = DIVIDEND_LATE_FLAGGED_SOURCE
            sources = coverage_sources(
                order,
                spans[symbol],
                gaps.get(symbol, {}),
                {src: dict.fromkeys(late.get(symbol, ()), 0.0)},  # only late dates move the mask
                {src: late.get(symbol, ())},
            )
            stored = list(rows)
            out[("1d", symbol)] = dividend_window_state(
                [d for _, _, d in stored],
                sources,
                window,
                floor,
                _bars_before(conn, symbol, stored[0][1], window),
            )
    return out


# A column computed from a context column cannot be finite before it does, so it starts on the
# source's clock (todo 652 R5: vix_reversion_product declares memory 5 though vix_z needs 19).
# This stays needed after todo 674: the screen clock is for stored feature_vectors rows, and 674
# changes neither vix_z nor vix_reversion_product; its research member refusal is separate.
# A hand entry because the registry declares inputs per kernel, not per output: derived from them,
# yield_slope_momentum_product and vix_reversion_product would each take both context clocks.
CLOCK_INHERITS: Mapping[str, str] = {"vix_reversion_product": "vix_z"}


def inherit_clocks(
    clock: dict[tuple[str, str], dict[str, int]],
    daily_inherits: Mapping[str, tuple[str, ...]] | None = None,
) -> None:
    """Give each derived column at least its source columns' clocks, per name: those of
    `CLOCK_INHERITS` on every tf, and those of `daily_inherits` (`daily_record_inherits`) on
    intraday keys only, where the daily record clock exists."""
    context = {derived: (source,) for derived, source in CLOCK_INHERITS.items()}
    for (tf, _), entry in clock.items():
        inherits = context if tf == "1d" else {**context, **(daily_inherits or {})}
        for derived, sources in inherits.items():
            found = [entry[s] for s in sources if s in entry]
            if found:
                entry[derived] = max(entry.get(derived, 0), *found)


def context_columns(columns: tuple[str, ...]) -> tuple[str, ...]:
    """The screened columns that are symbol-independent date functions (macro.RECORD_COLUMNS)."""
    return tuple(c for c in columns if c in RECORD_COLUMNS)


def _clock_query(context: tuple[str, ...], where: sql.Composable) -> sql.Composed:
    """Per (tf, symbol): the rows before the first date on which any screened name holds a finite
    value of each context column (none: a column finite nowhere keeps a zero clock, so it still
    fails G1 and G6). The filtered scan is referenced twice and not materialized."""
    finite = "{c} > '-Infinity' AND {c} < 'Infinity'"
    firsts = sql.SQL(", ").join(
        sql.SQL(f"min(bar_ts) FILTER (WHERE {finite}) AS {{a}}").format(
            c=sql.Identifier(c), a=sql.Identifier(f"first_{c}")
        )
        for c in context
    )
    counts = sql.SQL(", ").join(
        sql.SQL("count(*) FILTER (WHERE f.bar_ts < avail.{a})").format(
            a=sql.Identifier(f"first_{c}")
        )
        for c in context
    )
    return sql.SQL(
        "WITH f AS NOT MATERIALIZED (SELECT tf, symbol, bar_ts, {cols} FROM feature_vectors{where}), "
        "avail AS (SELECT tf, {firsts} FROM f GROUP BY tf) "
        "SELECT f.tf, f.symbol, {counts} FROM f JOIN avail ON avail.tf = f.tf "
        "GROUP BY f.tf, f.symbol"
    ).format(
        cols=sql.SQL(", ").join(sql.Identifier(c) for c in context),
        where=where,
        firsts=firsts,
        counts=counts,
    )


def daily_record_columns(registry, columns: tuple[str, ...]) -> tuple[str, ...]:
    """The screened columns a kernel reads from a daily record, minus the context columns (whose
    clock is the input's first finite date)."""
    daily = {e.name for e in registry.external_inputs if e.alignment is Alignment.DAILY_ASOF_CLOSE}
    context = set(context_columns(columns))
    return tuple(
        c for c in columns if c not in context and daily & set(registry.by_output(c).inputs)
    )


def daily_record_inherits(registry, columns: tuple[str, ...]) -> dict[str, tuple[str, ...]]:
    """Per screened column computed (directly or through other kernels) from daily record columns:
    those source columns. Read from the kernels' declared inputs, which are per kernel, so every
    output of a kernel takes every source its kernel reads."""
    daily = daily_record_columns(registry, columns)
    sources: dict[str, set[str]] = {c: {c} for c in daily}
    for kernel in registry.topological_order():
        read = {s for name in kernel.inputs for s in sources.get(name, ())}
        if read:
            for output in kernel.outputs:
                sources.setdefault(output, read)
    return {c: tuple(sorted(sources[c])) for c in columns if c in sources and c not in daily}


def _daily_record_clock_query(
    memory_1d: Mapping[str, int], gap: int, where: sql.Composable, by_symbol: bool
) -> sql.Composed:
    """Per intraday (tf, symbol): the rows through the session of the name's stored 1d row where
    each daily record column of `memory_1d` (column to 1d declared warmup) should exist: row
    number warmup + gap + 1, the last at which the 1d G2 passes a first value; 0 when the name
    has no such row. `dividend_yield` counts from its coverage clock when that is later.
    Parameters: the 1d symbol list when `by_symbol`, the dividend names and their coverage
    clocks (two parallel lists), then those of `where`."""

    def position(column: str) -> sql.Composable:
        warmup: sql.Composable = sql.Literal(memory_1d[column])
        if column == DIVIDEND_COLUMN:
            warmup = sql.SQL("GREATEST({}, k.first_known)").format(warmup)  # NULL is ignored
        return sql.SQL("{} + {}").format(warmup, sql.Literal(gap + 1))

    rows = sql.SQL(", ").join(
        sql.SQL("min(d.bar_ts) FILTER (WHERE d.rn = {p}) AS {a}").format(
            p=position(c), a=sql.Identifier(f"at_{c}")
        )
        for c in memory_1d
    )
    counts = sql.SQL(", ").join(
        sql.SQL("count(*) FILTER (WHERE f.bar_ts < avail.{a} + interval '1 day')").format(
            a=sql.Identifier(f"at_{c}")
        )
        for c in memory_1d
    )
    return sql.SQL(
        "WITH d AS (SELECT symbol, bar_ts, row_number() OVER (PARTITION BY symbol ORDER BY bar_ts)"
        " AS rn FROM feature_vectors WHERE tf = '1d'{names}), "
        "avail AS (SELECT d.symbol, {rows} FROM d LEFT JOIN unnest(%s::text[], %s::bigint[]) "
        "AS k(symbol, first_known) ON k.symbol = d.symbol GROUP BY d.symbol), "
        "f AS (SELECT tf, symbol, bar_ts FROM feature_vectors{where}) "
        "SELECT f.tf, f.symbol, {counts} FROM f JOIN avail ON avail.symbol = f.symbol "
        "WHERE f.tf <> '1d' GROUP BY f.tf, f.symbol"
    ).format(
        rows=rows,
        names=sql.SQL(" AND symbol = ANY(%s)") if by_symbol else sql.SQL(""),
        where=where,
        counts=counts,
    )


def raise_clock(
    clock: dict[tuple[str, str], dict[str, int]], key: tuple[str, str], entry: Mapping[str, int]
) -> None:
    """Keep the later of the clocks a (tf, symbol) column already has and `entry`'s."""
    held = clock.setdefault(key, {})
    for column, rows in entry.items():
        held[column] = max(rows, held.get(column, 0))


def judged_shortfall(report: dict[str, dict], minimum: int) -> dict[str, int]:
    """Per timeframe, the judged-name count of each one that judged fewer than `minimum` names."""
    return {tf: r["n_names_judged"] for tf, r in report.items() if r["n_names_judged"] < minimum}


def gate_failures(report: dict[str, dict]) -> dict[str, int]:
    """Failing (column, name) cells per gate over every timeframe."""
    return {gate: sum(_cells(r[gate]) for r in report.values()) for gate in GATES}


def apr_value(cfg, key: str):
    """An APR value; a missing key raises (no copy of the seed lives in this script)."""
    value = cfg.get_sync(key, None)
    if value is None:
        raise KeyError(f"APR key {key!r} is missing; migration 557 seeds it")
    return value


def _warmup_expr(memory: dict[str, dict[str, int]], column: str) -> sql.Composable:
    """The column's declared warmup in rows, per tf (a CASE over tf when the tfs differ)."""
    values = {tf: per_tf[column] for tf, per_tf in memory.items()}
    if len(set(values.values())) <= 1:
        return sql.Literal(next(iter(values.values()), 0))
    whens = sql.SQL(" ").join(
        sql.SQL("WHEN {} THEN {}").format(sql.Literal(tf), sql.Literal(m))
        for tf, m in sorted(values.items())
    )
    return sql.SQL("CASE tf {} ELSE 0 END").format(whens)


def _query(
    columns: tuple[str, ...], memory: dict[str, dict[str, int]], where: sql.Composable
) -> sql.Composed:
    def aggregates(c: str) -> sql.Composed:
        finite = "{c} > '-Infinity' AND {c} < 'Infinity'"  # NaN sorts above Infinity: excluded
        return sql.SQL(
            f"count({{c}}), count(*) FILTER (WHERE {finite}), min(rn) FILTER (WHERE {finite}), "
            f"min({{c}}) FILTER (WHERE {finite}), max({{c}}) FILTER (WHERE {finite}), "
            f"count(*) FILTER (WHERE {{c}} = 0 AND rn > {{m}}), "
            f"count(*) FILTER (WHERE {finite} AND rn > {{m}})"
        ).format(c=sql.Identifier(c), m=_warmup_expr(memory, c))

    return sql.SQL(
        "SELECT tf, symbol, count(*), {aggs} FROM ("
        "SELECT tf, symbol, row_number() OVER (PARTITION BY symbol, tf ORDER BY bar_ts) AS rn, {cols}"
        " FROM feature_vectors{where}) t GROUP BY tf, symbol ORDER BY tf, symbol"
    ).format(
        aggs=sql.SQL(", ").join(aggregates(c) for c in columns),
        cols=sql.SQL(", ").join(sql.Identifier(c) for c in columns),
        where=where,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--min-rows", type=int, default=1000, help="skip timeframes with fewer rows"
    )
    parser.add_argument(
        "--min-name-rows",
        type=int,
        default=252,
        help="do not judge a name with fewer rows on a timeframe",
    )
    parser.add_argument(
        "--min-judged-names",
        type=int,
        default=0,
        help="exit 2 (not screened) when a timeframe judges fewer names than this (the pilot's "
        "sample floor, ledger 2026-11-22d)",
    )
    parser.add_argument("--tf", action="append", help="restrict to these timeframes")
    parser.add_argument("--symbol", action="append", help="restrict to these symbols")
    parser.add_argument("--pilot", action="store_true", help="the APR pilot name list")
    parser.add_argument(
        "--null-gate",
        action="store_true",
        help=f"also gate G6, the post-warmup NULL share per (tf, column), at {MAX_NULL_FRACTION_KEY}",
    )
    args = parser.parse_args(argv)
    if args.pilot and args.symbol:
        parser.error("--pilot and --symbol both name the symbols; give one")

    columns = feature_vectors_numeric_columns()
    registry = default_registry()
    with psycopg.connect(get_settings().database_url) as conn:
        cfg = load_config_service_sync(conn)
        # the members of the self-regression rulings; any horizon and no history floor, since only
        # the names are read (a member swap needs the todo that reads membership by date)
        basket = read_macro_basket(conn, datetime.now(UTC), 0)
        warmup_gap_max = int(apr_value(cfg, WARMUP_GAP_KEY))
        zero_share_max = float(apr_value(cfg, ZERO_SHARE_KEY))
        max_null = float(apr_value(cfg, MAX_NULL_FRACTION_KEY)) if args.null_gate else None
        if args.pilot:
            args.symbol = get_list_config(cfg, PILOT_NAMES_KEY, [])
            if not args.symbol:
                parser.error("APR key infra.pilot_gate.names is empty")
        tfs = args.tf or get_target_timeframes(cfg)
        config = build_feature_factory_config(cfg)
        memory = declared_memory(registry, config, columns, tfs)
        filters, params = [], []
        for key, values in (("tf", args.tf), ("symbol", args.symbol)):
            if values:
                filters.append(sql.SQL("{} = ANY(%s)").format(sql.Identifier(key)))
                params.append(values)
        where = sql.SQL(" WHERE ") + sql.SQL(" AND ").join(filters) if filters else sql.SQL("")

        rows_by_key: dict[tuple[str, str], list] = {}
        conn.commit()  # the APR reads opened a transaction; the isolation level needs none
        conn.isolation_level = IsolationLevel.REPEATABLE_READ  # one snapshot for every pass
        conn.execute("SET max_parallel_workers_per_gather = 0")
        conn.execute("SET statement_timeout = 0")
        for part in batched(columns, COLUMNS_PER_PASS, strict=False):
            for tf, symbol, n_rows, *stats in conn.execute(_query(part, memory, where), params):
                rows_by_key.setdefault((tf, symbol), [tf, symbol, n_rows]).extend(stats)
        context = context_columns(columns)
        clock: dict[tuple[str, str], dict[str, int]] = {}
        if context:
            for tf, symbol, *pre in conn.execute(_clock_query(context, where), params):
                clock[(tf, symbol)] = dict(zip(context, pre, strict=True))
        # the sources the feature layer reads (backfill_feature_factory.DIVIDEND_COVERAGE_ORDER)
        covered = {
            r[0]
            for r in conn.execute(
                "SELECT DISTINCT symbol FROM dividend_event_coverage WHERE source = ANY(%s)",
                (list(DIVIDEND_COVERAGE_ORDER),),
            )
        }
        uncovered = uncovered_dividend_clock(rows_by_key.values(), covered)
        for key, entry in uncovered.items():
            clock.setdefault(key, {}).update(entry)
        declared_unknown: dict[tuple[str, str], dict[str, int]] = {}
        daily = daily_record_columns(registry, columns)
        intraday = bool(daily) and any(tf != "1d" for tf in tfs)
        if "1d" in tfs or intraday:
            # the intraday clock reads the 1d declarations and coverage clocks even without --tf 1d
            memory_1d = declared_memory(registry, config, columns, ("1d",))["1d"]
            window = config.dividend_yield_window
            floor = memory_1d[DIVIDEND_COLUMN]
            check_dividend_floor(floor, window, config)
            states = dividend_window_states(conn, args.symbol, window, floor)
        if "1d" in tfs:
            for key, (first, after) in states.items():
                clock.setdefault(key, {})[DIVIDEND_COLUMN] = first
                declared_unknown[key] = {DIVIDEND_COLUMN: after}
        if intraday:
            query = _daily_record_clock_query(
                {c: memory_1d[c] for c in daily}, warmup_gap_max, where, bool(args.symbol)
            )
            coverage = [
                [symbol for _, symbol in states],
                [first for first, _ in states.values()],
            ]
            names = [args.symbol] if args.symbol else []
            for tf, symbol, *through in conn.execute(query, names + coverage + params):
                raise_clock(clock, (tf, symbol), dict(zip(daily, through, strict=True)))
        inherit_clocks(clock, daily_record_inherits(registry, columns))
    timeframes = {tf for tf, _ in rows_by_key}
    report, skipped = screen_rows(
        columns,
        list(rows_by_key.values()),
        memory=memory,
        applicable={tf: applicable_columns(registry, columns, tf) for tf in timeframes},
        fill_exempt=fill_audit_exempt(registry),
        min_rows=args.min_rows,
        min_name_rows=args.min_name_rows,
        warmup_gap_max=warmup_gap_max,
        zero_share_max=zero_share_max,
        clock=clock,
        object_columns=object_dependent(registry),
        rulings=resolve_roles(RULED_DISCLOSED, basket),
    )

    for tf, n_rows in skipped.items():
        print(f"{tf}: {n_rows} rows, skipped (below --min-rows {args.min_rows})")
    for tf, entry in report.items():
        print(
            f"{tf}: {entry['n_rows']} rows, {entry['n_names_judged']} of {entry['n_names']} names "
            f"judged; dead on every name: {len(entry['dead'])}, on some: {len(entry['partial'])}; "
            f"failing columns G1 {len(entry['G1'])}, G2 {len(entry['G2'])}, G3 {len(entry['G3'])}; "
            f"ruled cells {sum(_cells(g) for g in entry['ruled'].values())}, "
            f"stale rulings {len(entry['ruled_stale'])}"
        )
    failures = gate_failures(report)
    nulls: dict[str, dict] = {}
    if max_null is not None:
        nulls = null_share_gate(
            columns,
            [r for r in rows_by_key.values() if r[0] in report],
            memory=memory,
            applicable={tf: applicable_columns(registry, columns, tf) for tf in report},
            object_columns=object_dependent(registry),
            max_null_fraction=max_null,
            min_name_rows=args.min_name_rows,
            clock=clock,
            declared_unknown=declared_unknown,
        )
        failures[NULL_GATE] = sum(len(entry["failing"]) for entry in nulls.values())
        for tf, entry in nulls.items():
            not_judged = entry["not_judged_warmup_exceeds_history"]
            print(
                f"{tf}: G6 failing columns {len(entry['failing'])}; not judged (warmup exceeds "
                f"history) {len(not_judged)}: {sorted(not_judged) or 'none'}; worst {entry['worst']}"
            )
    seen = {symbol for _, symbol in rows_by_key}
    missing_symbols = sorted(set(args.symbol or ()) - seen)
    missing_tf = sorted(set(args.tf or ()) - set(report))
    short = judged_shortfall(report, args.min_judged_names)
    declared = registry_declarations(registry)
    if not all(declared.values()):
        print(
            f"registry declarations missing {declared}: G1 and G3 are not calibrated until 584 D1"
        )

    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    REPORT_DIR.mkdir(exist_ok=True)
    path = REPORT_DIR / f"feature_column_screen_{stamp}.json"
    payload = {
        "generated": stamp,
        "tf": args.tf,
        "symbols": args.symbol,
        "pilot": args.pilot,
        "min_rows": args.min_rows,
        "min_name_rows": args.min_name_rows,
        "min_judged_names": args.min_judged_names,
        "judged_shortfall": short,
        "warmup_gap_bars": warmup_gap_max,
        "zero_share_max": zero_share_max,
        "n_columns": len(columns),
        "registry_declarations": declared,
        "skipped": skipped,
        "missing_tf": missing_tf,
        "missing_symbols": missing_symbols,
        "gate_failures": failures,
        "report": report,
        "context_clock": {f"{tf}/{symbol}": cols for (tf, symbol), cols in sorted(clock.items())},
        "dividend_uncovered_names": {
            tf: sorted(symbol for t, symbol in uncovered if t == tf) for tf in report
        },
        "null_gate": nulls,
    }
    path.write_text(json.dumps(payload, indent=1, sort_keys=True))
    print(f"gate failures {failures}; report: {path}")
    if short:
        print(f"too few judged names (need {args.min_judged_names}): {short}")
        return 2
    if not report or missing_tf or missing_symbols:
        print(f"not screened: {missing_tf + missing_symbols or 'everything'}")
        return 2
    return 1 if any(failures.values()) else 0


if __name__ == "__main__":
    raise SystemExit(main())
