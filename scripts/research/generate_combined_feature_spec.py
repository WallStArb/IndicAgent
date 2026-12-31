"""Write the combined-feature book's family and book specs (todo 442, plan 2 T12).

Inputs: the resolved member-set file (`research/certificates/e17_member_set_ridge_multi.json`)
and the provenance `config_projection_hash` it carries (the projection the capture took the
member memories under, R18; the pin is read from the file, never typed), the S0 grid `.npz` (`scripts/ops/build_s0_grid.py`,
R12: bar presence only) and T18's committed power record (`POWER_RECORD`: the `book` it fixes, the
counted `signal_share` and the frozen `planted_rank_ic`). No return, target, IC or feature value is
read. The values are plan 2 section 10 (accepted by lead ruling R15):

- Members in the member set's sorted column order, one per column: the certified centred rank on
  the stored 1d column, `max_age_rows` 1, `coverage_floor` 0.5, `slot_history_sessions` 0 (the
  centred rank adds no history over its aligned input; the capture's route), and
  `declared_memory_rows` the member set's `memory_sessions[column]` verbatim (R14; the provenance
  config is never read for memory, and a column absent from `memory_sessions` is refused). The
  capture computed those memories under the same provenance projection as the pin (R18).
- `scoring.trading_start` is the refit anchor's grid session (R17, amending R15): L already
  carries the ridge's training reach, so fbar_L never touches a training span and a later start
  would only drop tested sessions.
- `scoring.sub_periods` is a rule: [first tested, last grid session] split at the calendar
  year boundaries nearest its session thirds. The first tested session is the one
  `timing.timing_series` first tests: trading_start + max(warmup, L + MIN_HISTORY_SESSIONS),
  L the battery's certified E17 memory for the member set (`nb.certified_inputs`). A period
  with no tested session refuses.
- `power.signal_share` (R16) and `power.planted_rank_ic` come from T18's power record, which must
  name this book; the counted spec carries no marker. Without a record the generator writes only a
  spec marked smoke-only (`--smoke-only`, the share at `SIGNAL_SHARE_SMOKE` and a typed planted IC,
  both lines marked), which `book_launch_check` refuses at the battery head and at the bind commit.
- The power fields are pinned; `power_field_reads` names the fields the member plant's code
  reads (an AST scan, not a list), and every other field is written into the header as unread.

- Owner ruling 2026-12-24 (todo 846, option A, this book only): `total_return` takes the price
  return where no dividend is on record (`unknown_dividends: price`), and `BLANKED_MEMBERS` are
  written `blanked`: they keep their places in the certified member set and read nothing, so the
  book runs on fewer informative members than the certificate counts.

The output is a pure function of the inputs: same inputs, same bytes, same spec hash.
"""

from __future__ import annotations

import argparse
import ast
import datetime
import hashlib
import inspect
import json
import textwrap
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from src.intelligence.research import null_battery_combined_features as nb
from src.intelligence.research.spec import BookSpec, FamilySpec, PowerSpec
from src.intelligence.research.timing import MIN_HISTORY_SESSIONS

FAMILY = "combined_features"
FAMILY_PATH = "research/specs/combined_features_h5.yaml"
BOOK_PATH = "research/specs/combined_features_book_h5.yaml"
BOOK = "combined_features_book_h5"
PRIOR_SOURCE = "docs/plans/2026-12-06-combined-feature-book-prereg-draft.md"
PLAN = "docs/plans/2026-12-07-442-plan2-counted-run.md"
PANEL_START = nb._REFIT_ANCHOR  # prereg 4.2: start 2004-01-02, the refit anchor
END_EXCLUSIVE = datetime.date(2025, 12, 24)  # alpha.validation.oos_start
MEMBER_COVERAGE_FLOOR = 0.5  # R15: fixed before the presence masks are read
PLANTED_IC_GRID = (0.005, 0.01, 0.02)  # prereg 9; T18 freezes the smallest with power >= 0.8
SUB_PERIODS = 3
POWER = {  # section 10; seeds R15
    "participation_ratio": 60.0,
    "n_common_factors": 10,
    "plant_lags_sessions": 40,
    "replicates": 100,
    "seed": 6442000,
    "calibration_panels": 4,
    "calibration_seed": 6443000,
    "calibration_tolerance": 0.0001,
}
# R16: the member plant's summed signal share. Smoke only: T18's power study fixes the counted
# value before the freeze, and T13's `book_launch_check` refuses a book whose share or planted IC is
# not the one T18's committed power record names. A smoke-only spec's power lines carry
# SMOKE_ONLY_MARKER so the state is visible.
# A sentinel, never a candidate share: T18's counted share is 0.5 (lead ruling R16, 2026-12-15), so the smoke
# value sits where no study or record would put it.
SIGNAL_SHARE_SMOKE = 0.123
SMOKE_ONLY_MARKER = "SMOKE ONLY (R16): T18 fixes the counted value before the freeze"
# T18's committed power record (plan 2 T18, T13 finding 4): a JSON object naming the `book` it
# fixes, the counted `signal_share` and the frozen `planted_rank_ic`.
POWER_RECORD = "research/power_studies/combined_features_book_h5.json"


def _record_number(raw: Mapping, name: str) -> float:
    value = raw.get(name)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"T18's power record {name} {value!r} is not a number")
    return float(value)


@dataclass(frozen=True)
class PowerRecord:
    """The three fields of T18's power record the book spec carries. `from_json` is the one parser:
    the generator and `book_launch_check` both read the record through it."""

    book: str
    signal_share: float
    planted_rank_ic: float
    # What the study simulated (`power_scope`); None in a record written before it was carried,
    # which the launch check refuses. Not identity: the spec takes the three fields above.
    scope: Mapping[str, object] | None = field(default=None, compare=False)
    power_code_key: str | None = field(default=None, compare=False)
    memory_sessions: int | None = field(default=None, compare=False)

    @classmethod
    def from_json(cls, raw: object) -> PowerRecord:
        if not isinstance(raw, Mapping):
            raise ValueError(f"T18's power record {POWER_RECORD} is not a JSON object")
        book = raw.get("book")
        if not isinstance(book, str) or not book:
            raise ValueError(f"T18's power record names no book: {book!r}")
        share = _record_number(raw, "signal_share")
        ic = _record_number(raw, "planted_rank_ic")
        if not 0.0 < share <= 1.0:
            raise ValueError(f"T18's power record signal_share {share!r} is not in (0, 1]")
        if share == SIGNAL_SHARE_SMOKE:
            raise ValueError(
                f"T18's power record signal_share {share!r} is the smoke-only value: change "
                "SIGNAL_SHARE_SMOKE (plan 2 T13 finding 6), not the record"
            )
        if ic not in PLANTED_IC_GRID:
            raise ValueError(
                f"T18's power record planted_rank_ic {ic!r} is not on the prereg 9 grid"
            )
        return cls(
            book,
            share,
            ic,
            raw.get("scope"),
            raw.get("power_code_key"),
            raw.get("memory_sessions"),
        )


def power_scope(book: BookSpec, families: Sequence[FamilySpec]) -> dict[str, object]:
    """The universe, mask and target a power study simulates: each family's panel, horizon and
    factor spec, and the book's construction. JSON values, so a record compares equal."""
    return {
        "panel": _each([f.panel.model_dump(mode="json", exclude_none=True) for f in families]),
        "horizon": _each([f.horizon for f in families]),
        "factor_spec": _each([f.factor_spec for f in families]),
        "construction": book.construction.model_dump(mode="json", exclude_none=True),
    }


def _each(values: list) -> object:
    return values[0] if len(values) == 1 else values


def read_power_record(path: Path) -> PowerRecord | None:
    """T18's record at `path` for this book; None when the file does not exist. A record that names
    another book refuses."""
    if not path.exists():
        return None
    record = PowerRecord.from_json(json.loads(path.read_text()))
    if record.book != BOOK:
        raise ValueError(f"T18's power record {path} names book {record.book!r}, not {BOOK}")
    return record


@dataclass(frozen=True)
class Rules:
    """The dates the two scoring rules give on one grid, and their inputs."""

    anchor: datetime.date
    trading_start: datetime.date
    memory_sessions: int
    first_tested: datetime.date
    last_session: datetime.date
    sub_periods: tuple[tuple[datetime.date, datetime.date], ...]


def grid_sessions(path: Path) -> list[datetime.date]:
    """The S0 grid's session dates (the `.npz` build_s0_grid writes), ascending and unique."""
    with np.load(path, allow_pickle=False) as data:
        stamps = np.asarray(data["sessions"]).astype("datetime64[D]")
    days = [d.item() for d in stamps]
    if not days or days != sorted(set(days)):
        raise ValueError(f"{path}: grid sessions must be non-empty, ascending and unique")
    return days


def scoring_rules(sessions: Sequence[datetime.date], memory_sessions: int) -> Rules:
    """`trading_start` and `sub_periods` from the grid (R17). The anchor row is the first grid
    session on or after the refit anchor; the grid ends before `END_EXCLUSIVE`. The tested set
    is `timing.timing_series`'s: a session needs `warmup_sessions` traded sessions before it and
    MIN_HISTORY_SESSIONS of them at or below s - L - 1."""
    if sessions[-1] >= END_EXCLUSIVE:
        raise ValueError(f"grid reaches {sessions[-1]}, past end_exclusive {END_EXCLUSIVE}")
    anchor_row = next((i for i, d in enumerate(sessions) if d >= nb._REFIT_ANCHOR), None)
    if anchor_row is None or sessions[anchor_row] != nb._REFIT_ANCHOR:
        raise ValueError(f"the refit anchor {nb._REFIT_ANCHOR} is not a grid session")
    start_row = anchor_row
    first_row = start_row + max(nb._WARMUP_SESSIONS, memory_sessions + MIN_HISTORY_SESSIONS)
    if first_row >= len(sessions):
        raise ValueError(f"no tested session: first tested row {first_row} of {len(sessions)}")
    tested = sessions[first_row:]
    bounds = []
    for k in range(1, SUB_PERIODS):
        third = tested[(k * len(tested)) // SUB_PERIODS]
        years = (third.year, third.year + 1)  # the Jan 1 boundaries around the third
        nearest = min(years, key=lambda y: (abs((datetime.date(y, 1, 1) - third).days), y))
        bounds.append(nearest)
    if len(set(bounds)) != len(bounds):
        raise ValueError(f"sub-period boundaries collide: {bounds}")
    edges = [tested[0], *(datetime.date(y, 1, 1) for y in bounds)]
    periods = []
    for i, lo in enumerate(edges):
        hi = datetime.date(bounds[i] - 1, 12, 31) if i < len(bounds) else tested[-1]
        if not any(lo <= d <= hi for d in tested):
            raise ValueError(f"sub-period [{lo}, {hi}] holds no tested session")
        periods.append((lo, hi))
    return Rules(
        sessions[anchor_row],
        sessions[start_row],
        memory_sessions,
        tested[0],
        tested[-1],
        tuple(periods),
    )


def _attributes(fn: Callable, param: str | None = None) -> set[str]:
    """Attribute names `fn`'s source reads off the PowerSpec (`param.x`, or any `.x` when the
    spec is reached through another name), restricted to PowerSpec's fields."""
    tree = ast.parse(textwrap.dedent(inspect.getsource(fn)))
    fields = set(PowerSpec.model_fields)
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and node.attr in fields:
            if param is None or (isinstance(node.value, ast.Name) and node.value.id == param):
                out.add(node.attr)
    return out


def _estimate_power_reads() -> set[str]:
    """The PowerSpec fields `run_book` passes into `power.estimate_power` (every plant's
    replicates); the record fields it only writes are not reads."""
    from src.intelligence.research import runner

    tree = ast.parse(textwrap.dedent(inspect.getsource(runner.run_book)))
    fields = set(PowerSpec.model_fields)
    out = set()
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "estimate_power"
        ):
            for kw in node.keywords:
                out |= {n.attr for n in ast.walk(kw.value) if isinstance(n, ast.Attribute)} & fields
    return out


def power_field_reads() -> dict[str, tuple[str, ...]]:
    """PowerSpec field -> the member-plant functions whose code reads it (R15). The plant is
    built by `combined_features.validate_plant` and `make_plant`, calibrated and posed by
    `runner._member_power_problem`, and run by `run_book`'s `estimate_power` call."""
    from src.intelligence.research import runner
    from src.intelligence.research.families import combined_features

    sources = {
        "combined_features.validate_plant": _attributes(combined_features.validate_plant, "power"),
        "combined_features.make_plant": _attributes(combined_features.make_plant, "power"),
        "runner._member_power_problem": _attributes(runner._member_power_problem, "p"),
        "runner.run_book(estimate_power)": _estimate_power_reads(),
    }
    reads: dict[str, list[str]] = {}
    for where, fields in sources.items():
        for f in fields:
            reads.setdefault(f, []).append(where)
    return {f: tuple(reads[f]) for f in sorted(reads)}


def _q(day: datetime.date) -> str:
    return f'"{day.isoformat()}"'


def _scoring(rules: Rules) -> str:
    periods = "".join(f"    - [{_q(lo)}, {_q(hi)}]\n" for lo, hi in rules.sub_periods)
    return (
        "scoring:\n"
        "  timing_statistic: e17_persistent  # prereg 4.6 (669's statistic)\n"
        "  session_scoring: true\n"
        f"  trading_start: {_q(rules.trading_start)}  # R17 rule: the refit anchor\n"
        f"  sub_periods:  # R17 rule: [{rules.first_tested} (trading_start + L "
        f"{rules.memory_sessions} + {MIN_HISTORY_SESSIONS}), {rules.last_session}] at the year "
        "boundaries nearest the thirds; reported, not voted on\n"
        f"{periods}"
        "  min_shift: 63\n"
        "  bootstrap_mean_block: 21\n"
        "  bootstrap_reps: 2000\n"
        "  seed: 183\n"
        f"  warmup_sessions: {nb._WARMUP_SESSIONS}\n"
        "  calibration_refit_sessions: 21\n"
        "  coverage_fraction: 0.95\n"
        "  ridge_epsilon_fraction: 0.10\n"
        "  mv_condition_max: 1000.0\n"
        "  ic_shrinkage_k: 100.0\n"
        "guards: {seed: 183, n_random: 4, max_rows: 12, s1_probe_sessions: 330}\n"
        "costs: {bps_low: 1.0, bps_high: 5.0}  # diagnostics only (the attempt is gross)\n"
    )


_CONSTRUCTION = (
    "construction:  # prereg 4.5, R1; the battery's cells (nb.inputs_mismatch)\n"
    f"  name: {nb.CONSTRUCTION}\n"
    "  direction: 1\n"
    f"  coverage_floor: {nb.COVERAGE_FLOOR}\n"
    f"  vol_window_sessions: {nb.VOL_WINDOW_SESSIONS}\n"
    "  vol_min_finite_fraction: 0.5\n"
)


# Ledger 2026-12-26b's per-name limit, part of the book's hashed recipe.
_POSITION_LIMIT = (
    "position_limit:  # ledger 2026-12-26b: the net-expectation series only\n"
    "  book_gross_usd: 1000000.0\n"
    "  max_position_adv_fraction: 0.01  # of median daily dollar volume, excess clipped\n"
    "  execution_window: mid_session  # 10:00 to 15:30, where the target fills\n"
    "# the universe's security_type is each name's current one, not point in time\n"
)


# The book's own position scope (442 universe proposal page 1), the cells' values; a family
# spec refuses both.
_BOOK_SCOPE = "  scored_names_only: true\n" f"  vol_floor_quantile: {nb.VOL_FLOOR_QUANTILE}\n"


_ELIGIBILITY = (
    "{types: [ADRC, CS], dollar_volume_enter: 1000000, dollar_volume_exit: 500000, min_close: 1}"
)
_TARGET_WINDOW = (
    f"{{rule: {nb.TARGET_WINDOW['rule']}, min_bar_share: {nb.TARGET_WINDOW['min_bar_share']}, "
    f"exit_wait_sessions: {nb.TARGET_WINDOW['exit_wait_sessions']}, max_late_exit_share: 0.005, "
    "max_unpriced_share: 0.02}"
)


BLANKED_MEMBERS = ("dividend_yield",)  # todo 846 option A


def _header(lines: Sequence[str]) -> str:
    return "".join(f"# {line}\n" if line else "#\n" for line in lines)


def family_text(member_set: nb.MemberSet, projection_hash: str, rules: Rules) -> str:
    """The family spec: one member per member-set column, in its sorted order (R14)."""
    if not member_set.columns:
        raise ValueError("the member set is unresolved: no columns to write")
    memory = dict(member_set.memory_sessions)
    missing = [c for c in member_set.columns if c not in memory]
    if missing:
        raise ValueError(f"columns absent from memory_sessions: {missing[:10]}")
    members = "".join(
        f"  - name: {column}\n"
        f"    signal: {nb.MEMBER_SIGNAL}\n"
        "    params: {}\n"
        "    slot_history_sessions: 0\n"
        f"    declared_memory_rows: {memory[column]}\n"
        + ("    blanked: true  # todo 846 option A\n" if column in BLANKED_MEMBERS else "")
        + f"    input: {{kind: feature, column: {column}, tf: 1d, max_age_rows: 1, "
        f"config_projection_hash: {projection_hash}, coverage_floor: {MEMBER_COVERAGE_FLOOR}}}\n"
        for column in member_set.columns
    )
    return (
        _header(
            [
                "Combined-feature book, family spec (todo 442). Written by "
                "scripts/research/generate_combined_feature_spec.py; never edit by hand.",
                f"Pre-registration: {PRIOR_SOURCE}; pinned values: {PLAN} section 10 (R15).",
                f"Members: {member_set.members}, the member set's sorted columns; "
                f"declared_memory_rows from its memory_sessions (R14); longest "
                f"{member_set.max_member_memory}. Blanked, so not informative (todo 846): "
                f"{', '.join(c for c in member_set.columns if c in BLANKED_MEMBERS) or 'none'}.",
            ]
        )
        + "kind: family\n"
        f"family: {FAMILY}\n"
        f"prior_source: {PRIOR_SOURCE}\n"
        f"horizon: {nb.HORIZON}\n"
        "factor_spec: vintage_1\n"
        "panel:\n"
        "  universe: universe_membership\n"
        "  # common stock and ADR, the table's own floors (442 universe proposal page 1)\n"
        f"  eligibility: {_ELIGIBILITY}\n"
        '  tf: "1d"\n'
        "  bars_per_session: 1\n"
        "  fields: [closes_at]  # member inputs align on the session close\n"
        f"  start: {_q(PANEL_START)}\n"
        f"  end_exclusive: {_q(END_EXCLUSIVE)}\n"
        "  total_return: {suspect_yield: 0.10, unknown_dividends: price}\n"
        "  # the target is the session window price (todo 442); both ceilings are fixed before any\n"
        "  # panel is read (lead 2026-12-31)\n"
        f"  target_window: {_TARGET_WINDOW}\n"
        "members:\n" + members + _CONSTRUCTION + _scoring(rules)
    )


def book_text(
    rules: Rules,
    record: PowerRecord | None,
    reads: Mapping[str, Sequence[str]],
    smoke_planted_rank_ic: float | None = None,
) -> str:
    """The book spec: the certified ridge_multi combiner, the family's construction and
    scoring, and the pinned power block at T18's record (its share and frozen planted IC). With
    no record the spec is smoke-only: the share at SIGNAL_SHARE_SMOKE and the typed
    `smoke_planted_rank_ic`, both lines and the header marked."""
    if (record is None) == (smoke_planted_rank_ic is None):
        raise ValueError("a book spec takes T18's power record or a smoke planted IC, exactly one")
    if record is not None:
        if record.book != BOOK:
            raise ValueError(f"T18's power record names book {record.book!r}, not {BOOK}")
        ic, share, mark = record.planted_rank_ic, record.signal_share, ""
        source = f"power.signal_share and power.planted_rank_ic: T18's power record {POWER_RECORD}."
    else:
        ic, share, mark = smoke_planted_rank_ic, SIGNAL_SHARE_SMOKE, f"  # {SMOKE_ONLY_MARKER}"
        source = f"power.signal_share {share!r} and power.planted_rank_ic {ic!r} are {SMOKE_ONLY_MARKER}."
    if ic not in PLANTED_IC_GRID:
        raise ValueError(f"planted IC {ic} is not on the prereg 9 grid")
    unread = [f for f in PowerSpec.model_fields if f not in reads]
    grid = ", ".join(repr(float(g)) for g in nb.LAMBDA_GRID)
    disclosure = [
        "Power fields the member plant reads (AST scan of its code, R15):",
        *(f"  {f}: {', '.join(reads[f])}" for f in sorted(reads)),
        f"Unread by the member plant (pinned, disclosed, never retuned): {', '.join(unread)}.",
        source,
    ]
    return (
        _header(
            [
                "Combined-feature book (todo 442). Written by "
                "scripts/research/generate_combined_feature_spec.py; never edit by hand.",
                f"Pre-registration: {PRIOR_SOURCE}; pinned values: {PLAN} section 10 (R15).",
                *disclosure,
            ]
        )
        + "kind: book\n"
        f"book: {BOOK}\n"
        f"prior_source: {PRIOR_SOURCE}\n"
        f"families: [{FAMILY_PATH}]\n"
        "combiner:  # prereg 4.4, the battery's certified ridge_multi\n"
        "  kind: ridge_multi\n"
        f"  window_sessions: {nb.RIDGE_WINDOW_SESSIONS}\n"
        f"  refit_sessions: {nb.RIDGE_REFIT_SESSIONS}\n"
        f"  lambda_grid: [{grid}]\n"
        f"  inner_blocks: {nb.INNER_BLOCKS}\n"
        f"  min_obs_fraction: {nb.MIN_OBS_FRACTION}\n"
        f"  min_members: {nb.MIN_MEMBERS}\n"
        f"  refit_anchor: {_q(nb._REFIT_ANCHOR)}\n"
        + _CONSTRUCTION
        + _BOOK_SCOPE
        + _scoring(rules)
        + _POSITION_LIMIT
        + "power:\n"
        + f"  planted_rank_ic: {ic!r}{mark}\n"
        + "".join(f"  {k}: {v!r}\n" for k, v in POWER.items())
        + f"  signal_share: {share!r}{mark}\n"
    )


def generate(
    member_set: nb.MemberSet,
    projection_hash: str,
    sessions: Sequence[datetime.date],
    record: PowerRecord | None,
    smoke_planted_rank_ic: float | None = None,
) -> tuple[str, str, Rules]:
    """(family text, book text, the rules' dates). L is the battery's certified E17 memory for
    this member set, the value the certificate binds. The book's power comes from T18's `record`,
    or, with none, is smoke-only at `smoke_planted_rank_ic` (`book_text`)."""
    memory = nb.cell_memory_sessions(
        nb.CombinedScenario(
            "generated", members=member_set.members, max_member_memory=member_set.max_member_memory
        )
    )
    rules = scoring_rules(sessions, memory)
    family = family_text(member_set, projection_hash, rules)
    book = book_text(rules, record, power_field_reads(), smoke_planted_rank_ic)
    return family, book, rules


def member_set_pin(raw: Mapping) -> str:
    """The provenance projection hash the member set's memories were captured under (the
    resolver copies it from the capture header): the members' pin, so the runner verifies the
    same config the memories came from (R18). A file without it refuses."""
    pin = raw.get("config_projection_hash")
    if not isinstance(pin, str) or not pin:
        raise ValueError(
            "the member-set file names no config_projection_hash: rerun the resolver on a capture "
            "taken under the stored batches' provenance config (R18)"
        )
    return pin


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--member-set", default=nb.MEMBER_SET_PATH)
    parser.add_argument("--grid", required=True, help="the S0 grid .npz (build_s0_grid.py)")
    parser.add_argument("--root", default=".", help="repository root the specs are written under")
    parser.add_argument(
        "--smoke-only",
        type=float,
        default=None,
        metavar="PLANTED_RANK_IC",
        help="no T18 record yet: write a spec marked smoke-only at this planted IC (refused when "
        f"{POWER_RECORD} exists; the launch checks refuse the spec)",
    )
    args = parser.parse_args(argv)
    root = Path(args.root)
    record = read_power_record(root / POWER_RECORD)
    if record is not None and args.smoke_only is not None:
        parser.error(f"--smoke-only: T18's power record {POWER_RECORD} exists; the book is counted")
    if record is None and args.smoke_only is None:
        parser.error(f"no T18 power record {POWER_RECORD}: pass --smoke-only <planted IC>")
    raw = json.loads(Path(args.member_set).read_text())
    member_set = nb.MemberSet.from_json(raw)
    family, book, rules = generate(
        member_set,
        member_set_pin(raw),
        grid_sessions(Path(args.grid)),
        record,
        args.smoke_only,
    )
    for rel, text in ((FAMILY_PATH, family), (BOOK_PATH, book)):
        (root / rel).write_text(text)
    print(
        json.dumps(
            {
                "family": FAMILY_PATH,
                "book": BOOK_PATH,
                "smoke_only": record is None,
                "trading_start": rules.trading_start.isoformat(),
                "first_tested": rules.first_tested.isoformat(),
                "memory_sessions": rules.memory_sessions,
                "sub_periods": [[lo.isoformat(), hi.isoformat()] for lo, hi in rules.sub_periods],
                "family_sha256": hashlib.sha256(family.encode()).hexdigest(),
                "book_sha256": hashlib.sha256(book.encode()).hexdigest(),
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
