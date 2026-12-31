"""Candidate specs: the machine-readable pre-registration (architecture section 3.4, D-01).

A family spec is one committed YAML file under research/specs/ listing its members, each
naming a signal function by dotted path into src/intelligence/research/families/, plus the
direction, declared memory, panel, horizon, construction, scoring, guard and cost constants
the run depends on. The spec is the one reviewed place for those constants; the runner reads
nothing numeric from anywhere else except APR's budget keys.

Hash rule. A family's canonical form is the sorted-key, compact JSON of its validated model,
so whitespace, key order and comments never move the hash and any value change always does.
A book's canonical form wraps its own model and, in listed order, the canonical form of every
family it names, so editing a family changes the hash of every book built on it.

Real-data runs parse the HEAD blob (`git show HEAD:<path>`), never the working file: what is
hashed and recorded is exactly what is committed. Synthetic runs read files directly.

Dotted paths are restricted to MEMBER_PREFIX before anything is imported, so a spec can name
only research signal functions, never arbitrary code.

The scoring block still pins evaluate()'s calibrated-arm knobs (warmup, calibration refit,
coverage fraction, ridge epsilon, condition bound, IC shrinkage): evaluate() always builds a
covariance plan, even for a pinned construction that ignores it, so those values reach the
computation and belong in the hashed record.

PyYAML (YAML 1.1) reads `1e-4` as a string and an unquoted date as a date object; the models
are strict, so both fail validation instead of being coerced. Write floats with a dot
(`1.0e-4`) and quote dates. Booleans follow YAML 1.2 (true/false only): the loader is
SafeLoader (never yaml.load's full loader) with the yes/no/on/off resolver removed.
"""

from __future__ import annotations

import dataclasses
import hashlib
import importlib
import json
import re
import subprocess
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Annotated, Any, Literal

import numpy as np
import yaml
from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from src.core.canonical_json import canonical_json
from src.intelligence import universe_membership

MEMBER_PREFIX = "src.intelligence.research.families."

_STRICT = ConfigDict(extra="forbid", strict=True, frozen=True)
IsoDate = Annotated[str, StringConstraints(pattern=r"^\d{4}-\d{2}-\d{2}$")]
Identifier = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]*$")]
# A research kernel's output name (features/research_kernels/rolling.py): <family>_w<window>.
_KERNEL_COLUMN = re.compile(r"(?P<family>[a-z][a-z0-9_]*)_w(?P<window>\d+)")


class TotalReturnSpec(BaseModel):
    """Total-return prices (todo 428, dividends.total_return). suspect_yield: an event above
    this yield that only one source reports is not applied; the symbol splits there instead.
    unknown_dividends "price" (owner 2026-12-24, todo 846, 442 only): a session with no dividend
    on record takes the price return. Unset: it is unknown, and the panel drops it."""

    model_config = _STRICT
    suspect_yield: float = Field(gt=0, lt=1)
    unknown_dividends: Literal["price"] | None = None


class TargetWindow(BaseModel):
    """The book's target on the session window price (todo 442; lead rulings 2026-12-30,
    research/window_target.py). min_bar_share: a name-day with fewer of the window's 5m bars has
    no price. exit_wait_sessions: how far a missing exit price waits; it adds to the target's
    span (FamilySpec.span_horizon). The two ceilings are availability limits per year
    (window_target.over_ceiling); a counted run needs max_unpriced_share declared."""

    model_config = _STRICT
    rule: Literal["session_window"]
    min_bar_share: float = Field(gt=0, le=1)
    exit_wait_sessions: int = Field(ge=0)
    max_late_exit_share: float = Field(gt=0, le=1)
    max_unpriced_share: float | None = Field(default=None, gt=0, le=1)

    def target(self) -> dict:
        """The fields that define the target, which a book shares with its certificate."""
        return self.model_dump(include={"rule", "min_bar_share", "exit_wait_sessions"})


class Eligibility(BaseModel):
    """Which members a spec trades, from the facts stored at each month-end (per-strategy
    universe design, approach A). All four values are preregistered; a floor below what the
    table was built with is refused, since a missing row would read as "not eligible"."""

    model_config = _STRICT
    types: Annotated[
        list[Literal["ADRC", "CS", "ETF"]], AfterValidator(lambda v: sorted(set(v)))
    ] = Field(min_length=1)
    dollar_volume_enter: float = Field(ge=universe_membership.RULE.entry_floor)
    dollar_volume_exit: float = Field(ge=universe_membership.RULE.exit_floor)
    min_close: float = Field(ge=universe_membership.RULE.min_close)

    @model_validator(mode="after")
    def _ordered(self) -> Eligibility:
        if self.dollar_volume_exit > self.dollar_volume_enter:
            raise ValueError("dollar_volume_exit is above dollar_volume_enter")
        return self


class PanelSpec(BaseModel):
    model_config = _STRICT
    # universe_membership and universe_membership_core (todo 609 I1): the stage 2 point-in-time
    # membership and its core (members at 90 percent or more of the built month-ends). A new
    # allowed value moves no recorded spec hash.
    universe: Literal[
        "compute_eligible",
        "compute_eligible_1d",
        "live_tradeable",
        "universe_membership",
        "universe_membership_core",
        "universe_membership_5m",
        "universe_membership_5m_core",
    ]
    tf: str
    bars_per_session: int = Field(ge=1)  # the S0 source panel's
    start: IsoDate
    end_exclusive: IsoDate
    # Family 2 (B1, B3). Optional and absent from family 1's spec, so its hash is unchanged.
    # transform: the analysis panel derived from the S0 panel (legs.py).
    # members_universe: a pinned rule narrowing the S0 symbols (snapshot.us_session_equity_symbols,
    # snapshot.daily_unseen_symbols), applied before S1.
    transform: Literal["session_legs"] | None = None
    members_universe: Literal["us_session_equity", "daily_unseen"] | None = None
    # todo 428. Optional, absent from every earlier spec, so their hashes are unchanged.
    total_return: TotalReturnSpec | None = None
    # todo 609 I1 (B-U): a pinned name list (snapshot.EXCLUSIONS) dropped from a membership
    # universe before S0 and recorded in the manifest with its hash. Optional, absent from every
    # earlier spec, so their hashes are unchanged.
    universe_exclusion: Literal["seen_names"] | None = None
    # Narrows the daily membership universes before S0, so S1 and the members see the same
    # names. Optional, absent from every earlier spec, so their hashes are unchanged.
    eligibility: Eligibility | None = None
    # todo 442: the target is built from session_window_price, not the daily open. Optional,
    # absent from every earlier spec, so their hashes are unchanged.
    target_window: TargetWindow | None = None
    # Plan 187-15: optional S0 arrays (high and low bars, each name's point-in-time SCH sector);
    # absent from every earlier spec, so their hashes are unchanged.
    # Plan 184-06: closes_at, each row's availability time (clock.closes_at), for aligned inputs.
    fields: (
        list[
            Literal[
                "high",
                "low",
                "sector_pit",
                "closes_at",
                "short_interest_level",
                "short_interest_change",
            ]
        ]
        | None
    ) = None

    @field_validator("fields")
    @classmethod
    def _fields_unique(cls, value: list[str] | None) -> list[str] | None:
        if value is not None and (not value or len(set(value)) != len(value)):
            raise ValueError(f"panel fields must be non-empty and unique: {value}")
        # One canonical order, so the same request never hashes two ways.
        return None if value is None else sorted(value)

    @model_validator(mode="after")
    def _exclusion_needs_membership(self) -> PanelSpec:
        if self.universe_exclusion is not None and not self.universe.startswith(
            "universe_membership"
        ):
            raise ValueError(
                f"universe_exclusion {self.universe_exclusion!r} applies to the membership "
                f"universes, not {self.universe!r}"
            )
        return self

    @model_validator(mode="after")
    def _membership_matches_the_clock(self) -> PanelSpec:
        """The membership universes are daily; the 5m tier universes are intraday (amendment
        2026-11-15): a spec on the wrong clock would run the wrong name set. An eligibility
        predicate reads the daily membership facts."""
        daily = ("universe_membership", "universe_membership_core")
        if self.eligibility is not None and self.universe not in daily:
            raise ValueError(f"eligibility applies to {daily}, not {self.universe!r}")
        if not self.universe.startswith("universe_membership"):
            return self
        tier = "_5m" in self.universe
        if tier != (self.bars_per_session > 1):
            raise ValueError(
                f"{self.universe!r} needs a {'5m tier panel with bars_per_session above 1' if tier else '1d panel'}, "
                f"got bars_per_session {self.bars_per_session}"
            )
        return self

    @model_validator(mode="after")
    def _transform_needs_intraday(self) -> PanelSpec:
        if self.transform is not None and self.bars_per_session < 2:
            raise ValueError(f"transform {self.transform!r} needs an intraday source panel")
        if self.transform is not None and {"high", "low"} & set(self.fields or ()):
            # session_legs re-rows the panel from open and close; a leg's high and low are not
            # defined from bar highs and lows without new code.
            raise ValueError(f"transform {self.transform!r} does not carry high or low")
        return self

    @model_validator(mode="after")
    def _target_window_is_daily(self) -> PanelSpec:
        if self.target_window is not None and (
            self.tf != "1d" or self.bars_per_session != 1 or self.transform is not None
        ):
            raise ValueError("target_window applies to an untransformed 1d panel")
        return self

    @property
    def analysis_bars_per_session(self) -> int:
        """Rows per session of the panel members and S1 see (after any transform)."""
        if self.transform == "session_legs":
            from src.intelligence.research.legs import LEGS  # noqa: PLC0415

            return LEGS
        return self.bars_per_session


class MemberInputSpec(BaseModel):
    """Where a member reads its input when it is not the S1 residual bar returns (plan 184-06).

    The source tf lives here, not on the panel: `_check_book` requires a book's families to
    share one panel (the book clock). `column` is an identifier only; S0 and kernel_source check
    it against the registry before any SQL.
    """

    model_config = _STRICT
    kind: Literal["feature", "kernel"]
    column: Identifier
    tf: Literal["5m", "15m", "1h", "1d"]
    max_age_rows: int = Field(ge=0)  # source rows an aligned value may age (align.align)
    # feature_inputs.config_projection_hash of the FeatureFactoryConfig projection that computed
    # the source. Not provenance_batch.apr_hash (the hash of the full APR snapshot), which it is
    # never compared with. The kernel config is the source tf's provenance config (184-02).
    config_projection_hash: str = Field(pattern="^[0-9a-f]{64}$")
    coverage_floor: float | None = Field(default=None, gt=0, le=1)  # populated-symbol fraction
    windows: dict[str, int] | None = None  # kernel: research family -> pinned window
    max_gap_rows: int | None = Field(default=None, ge=0)  # kernel gap rule

    @model_validator(mode="after")
    def _kind_fields(self) -> MemberInputSpec:
        if self.kind == "feature":
            if self.coverage_floor is None:
                raise ValueError("a feature input needs coverage_floor")
            if self.windows is not None or self.max_gap_rows is not None:
                raise ValueError("a feature input takes no windows or max_gap_rows")
            return self
        if not self.windows or self.max_gap_rows is None:
            raise ValueError("a kernel input needs windows and max_gap_rows")
        match = _KERNEL_COLUMN.fullmatch(self.column)
        if match is None or self.windows != {match["family"]: int(match["window"])}:
            raise ValueError(
                f"kernel column {self.column!r} must be <family>_w<window> matching windows "
                f"{self.windows}"
            )
        return self


class OrthogonalizeSpec(BaseModel):
    """The explicit stage after the members (member_sources.orthogonalize_members): each row's
    member values are replaced by their cross-sectional OLS residual on the S1 residual return
    summed over `sum_sessions` sessions ending at the row, and its absolute value, fitted over
    the member names (after the membership mask) with finite values, and NaN where fewer than
    `min_names` are finite (ledger 2026-11-22h)."""

    model_config = _STRICT
    sum_sessions: int = Field(ge=1)
    min_names: int = Field(ge=4)


SHORT_INTEREST_SOURCES = ("short_interest_level", "short_interest_change")


class MemberSpec(BaseModel):
    model_config = _STRICT
    name: Identifier
    signal: str
    params: dict[str, int | float]
    slot_history_sessions: int = Field(ge=0)
    declared_memory_rows: int = Field(ge=1)
    # Plan 184-06. Optional, dropped from the canonical form while unset. `input` absent means
    # the S1 residual bar returns (every earlier spec). smoothing_half_life is the fixed menu
    # smoothing.SMOOTHING_HALF_LIVES (design D3), for input members only (B5).
    input: MemberInputSpec | None = None
    smoothing_half_life: Literal[5, 21, 63] | None = None
    # Todo 653: a member that reads a field of the book's own panel (the total-return close or the
    # share volume, same clock, no alignment) instead of the S1 residual bar returns, and an
    # optional orthogonalization stage to the S1 residual (families 9 and 10). Both left out of the
    # canonical form while unset, so every recorded spec hash holds. `input` and `panel_source`
    # are exclusive: a stored feature or kernel source is another route.
    panel_source: (
        Literal["close", "volume", "short_interest_level", "short_interest_change"] | None
    ) = None
    orthogonalize: OrthogonalizeSpec | None = None
    # Todo 846 option A: the member keeps its place in a certified member set and reads nothing.
    # Every cell is missing, so it has no weight and never counts toward min_members. ridge_multi
    # only (runner._check_input_members).
    blanked: Literal[True] | None = None

    @model_validator(mode="after")
    def _slot_history_needs_residual_member(self) -> MemberSpec:
        # An input member adds no history over its aligned input (the certified condition,
        # todo 588 item 8); a residual-return member's slot history is at least one session.
        if self.input is None and self.slot_history_sessions < 1:
            raise ValueError(f"member {self.name}: slot_history_sessions must be at least 1")
        return self

    @model_validator(mode="after")
    def _panel_source_rules(self) -> MemberSpec:
        if self.blanked and (self.input is None or self.input.kind != "feature"):
            raise ValueError(f"member {self.name}: only a stored feature member can be blanked")
        if self.panel_source is not None and (
            self.input is not None or self.smoothing_half_life is not None
        ):
            raise ValueError(
                f"member {self.name}: panel_source excludes input and smoothing_half_life"
            )
        if self.orthogonalize is not None and self.panel_source is None:
            raise ValueError(f"member {self.name}: orthogonalize needs a panel_source member")
        if (
            self.orthogonalize is not None
            and self.orthogonalize.sum_sessions > self.slot_history_sessions
        ):
            # The stage reads e back sum_sessions - 1 rows; the member's declared memory
            # (slot history plus S1's reach) must cover it.
            raise ValueError(
                f"member {self.name}: orthogonalize.sum_sessions {self.orthogonalize.sum_sessions} "
                f"exceeds slot_history_sessions {self.slot_history_sessions}"
            )
        return self

    @model_validator(mode="after")
    def _smoothing_needs_input(self) -> MemberSpec:
        if self.smoothing_half_life is not None and self.input is None:
            raise ValueError(
                f"member {self.name}: smoothing_half_life applies to input members only (B5)"
            )
        return self

    @field_validator("signal")
    @classmethod
    def _in_families(cls, value: str) -> str:
        _check_member_path(value)
        return value


class ConstructionSpec(BaseModel):
    model_config = _STRICT
    # R1 is the only rule during discovery (design 4.3); the other four are the construction
    # attempt at capital readiness. The calibrated arms read their calibration from scoring.
    # The vol fields size R1 and the runner's trailing vol under every rule.
    name: Literal[
        "rank_vol_neutral", "vol_normalized", "ic_proportional", "mean_variance", "fixed_sign"
    ]
    direction: int
    coverage_floor: int = Field(ge=2)
    vol_window_sessions: int = Field(ge=2)
    vol_min_finite_fraction: float = Field(gt=0, le=1)
    # Book only (442 universe proposal page 1); absent from every earlier spec, so their hashes
    # are unchanged. scored_names_only: a name the timing statistic does not yet score gets no
    # weight. vol_floor_quantile: ranked names' vol is at least this quantile of theirs.
    scored_names_only: Literal[True] | None = None
    vol_floor_quantile: float | None = Field(default=None, gt=0, lt=1)

    @field_validator("direction")
    @classmethod
    def _unit(cls, value: int) -> int:
        if value not in (-1, 1):
            raise ValueError(f"direction must be -1 or 1, got {value}")
        return value


@dataclasses.dataclass(frozen=True)
class ResearchEvaluationConfig:
    """evaluate.EvaluationConfig (and PortfolioConfig) built from a spec's scoring block."""

    trading_start: str
    sub_periods: tuple[tuple[str, str], ...]
    min_shift: int
    bootstrap_mean_block: int
    bootstrap_reps: int
    seed: int
    warmup_sessions: int
    calibration_refit_sessions: int
    coverage_fraction: float
    ridge_epsilon_fraction: float


class ScoringSpec(BaseModel):
    model_config = _STRICT
    session_scoring: bool
    trading_start: IsoDate
    sub_periods: list[tuple[IsoDate, IsoDate]] = Field(min_length=1)
    min_shift: int = Field(ge=1)
    bootstrap_mean_block: int = Field(ge=1)
    bootstrap_reps: int = Field(ge=1)
    seed: int
    warmup_sessions: int = Field(ge=1)
    calibration_refit_sessions: int = Field(ge=1)
    coverage_fraction: float = Field(gt=0, le=1)
    ridge_epsilon_fraction: float = Field(gt=0)
    mv_condition_max: float = Field(gt=0)
    ic_shrinkage_k: float = Field(ge=0)
    # The decision statistic (methodology-change-ledger E17). Unset on specs written before
    # E17, which keep their recorded hashes and never run for real (runner._check_spec_tree).
    timing_statistic: Literal["e17", "e17_persistent"] | None = None

    @field_validator("sub_periods", mode="before")
    @classmethod
    def _pairs(cls, value: Any) -> Any:
        """YAML has no tuple: accept each [start, end] list, still strict on its contents."""
        if isinstance(value, list):
            return [tuple(p) if isinstance(p, list) and len(p) == 2 else p for p in value]
        return value

    @field_validator("sub_periods")
    @classmethod
    def _ordered(cls, value: list[tuple[str, str]]) -> list[tuple[str, str]]:
        for start, end in value:
            if start > end:
                raise ValueError(f"sub-period starts after it ends: {start} > {end}")
        for (_, prev_end), (start, _) in zip(value, value[1:]):
            if start <= prev_end:
                raise ValueError("sub-periods must be ordered and non-overlapping")
        return value

    def evaluation_config(self) -> ResearchEvaluationConfig:
        return ResearchEvaluationConfig(
            trading_start=self.trading_start,
            sub_periods=tuple(tuple(p) for p in self.sub_periods),
            min_shift=self.min_shift,
            bootstrap_mean_block=self.bootstrap_mean_block,
            bootstrap_reps=self.bootstrap_reps,
            seed=self.seed,
            warmup_sessions=self.warmup_sessions,
            calibration_refit_sessions=self.calibration_refit_sessions,
            coverage_fraction=self.coverage_fraction,
            ridge_epsilon_fraction=self.ridge_epsilon_fraction,
        )


class GuardSpec(BaseModel):
    model_config = _STRICT
    seed: int
    n_random: int = Field(ge=0)
    max_rows: int = Field(ge=1)
    s1_probe_sessions: int = Field(ge=1)


class CostSpec(BaseModel):
    """Cost band in basis points: a diagnostic readout, never a gate (standing directive)."""

    model_config = _STRICT
    bps_low: float = Field(ge=0)
    bps_high: float = Field(ge=0)

    @field_validator("bps_high")
    @classmethod
    def _band(cls, value: float, info: Any) -> float:
        if value < info.data.get("bps_low", value):
            raise ValueError("bps_low must not exceed bps_high")
        return value


def _without_book_scope(c: ConstructionSpec) -> ConstructionSpec:
    if c.scored_names_only or c.vol_floor_quantile is not None:
        raise ValueError("scored_names_only and vol_floor_quantile apply to a book's construction")
    return c


class FamilySpec(BaseModel):
    model_config = _STRICT
    kind: Literal["family"]
    family: Identifier
    prior_source: str
    horizon: int = Field(ge=1)
    factor_spec: Literal["vintage_1"]
    panel: PanelSpec
    members: list[MemberSpec] = Field(min_length=1)
    construction: Annotated[ConstructionSpec, AfterValidator(_without_book_scope)]
    scoring: ScoringSpec
    guards: GuardSpec
    costs: CostSpec

    @property
    def span_horizon(self) -> int:
        """The horizon the memory, purge, embargo and probe arithmetic uses: the holding horizon
        plus the target's exit wait, so fwd_span of it is the rows a target can read past t. The
        hold, the targets' scaling and the overlap lag use `horizon`."""
        window = self.panel.target_window
        return self.horizon + (0 if window is None else window.exit_wait_sessions)

    @field_validator("members")
    @classmethod
    def _unique(cls, value: list[MemberSpec]) -> list[MemberSpec]:
        names = [m.name for m in value]
        if len(set(names)) != len(names):
            raise ValueError(f"duplicate member names: {names}")
        return value

    @model_validator(mode="after")
    def _inputs_need_the_clock(self) -> FamilySpec:
        if any(m.input is not None for m in self.members) and "closes_at" not in (
            self.panel.fields or ()
        ):
            raise ValueError("a member input needs closes_at in panel.fields")
        if self.panel.tf != "1d" and any(m.smoothing_half_life for m in self.members):
            raise ValueError("smoothing_half_life needs a 1d book clock (RESEARCH A5)")
        return self

    @model_validator(mode="after")
    def _panel_sources_are_declared(self) -> FamilySpec:
        if self.panel.tf != "1d" and any(m.orthogonalize for m in self.members):
            raise ValueError("orthogonalize needs a 1d book clock (its sums run over sessions)")
        for m in self.members:
            if m.panel_source == "close" and self.panel.total_return is None:
                # Bars are price-only: a close read across a session boundary is the total-return
                # close or it is wrong at every ex-date (dividends are unknown outside coverage).
                raise ValueError(f"member {m.name}: a close panel_source needs panel.total_return")
            if m.panel_source in SHORT_INTEREST_SOURCES:
                # One row per session, so it is a 1d book's source; and it is captured only when
                # the spec asks.
                if self.panel.tf != "1d":
                    raise ValueError(f"member {m.name}: {m.panel_source} needs a 1d book clock")
                if m.panel_source not in (self.panel.fields or ()):
                    raise ValueError(f"member {m.name}: {m.panel_source} needs it in panel.fields")
        return self


class CombinerSpec(BaseModel):
    """kind unset is the walk-forward ridge as book_v1 pinned it (its hash unchanged);
    "equal_weight" is the fixed pre-registration-signed mean (the default for new books, E17's
    owner decision), with one sign per member keyed "<family>.<member>" and no ridge fields;
    "ridge_multi" is the combined-feature book's multi-input ridge (todo 442, plan 2 T6;
    combiner_multi.MultiInputRidgeSpec): window, refit, the lambda grid, the inner blocks, the
    minimum observed fraction, the member floor and the refit anchor, and no penalty, min_obs or
    signs."""

    model_config = _STRICT
    kind: Literal["ridge", "equal_weight", "ridge_multi"] | None = None
    window_sessions: int | None = Field(default=None, ge=1)
    refit_sessions: int | None = Field(default=None, ge=1)
    penalty: float | None = Field(default=None, gt=0)
    min_obs: int | None = Field(default=None, ge=1)
    # "in_fold" (plan 187-09, R-187-17): the sign of the member's trailing fold IC, for a family
    # with no stated prior; needs sign_window_sessions and sign_refit_sessions.
    signs: dict[str, Literal[1, -1, "in_fold"]] | None = None
    # Plan 187-09 (design 4.1): a cell needs this many members present; unset is complete-case.
    min_members: int | None = Field(default=None, ge=1)
    # Plan 187-09 (R-187-18): refits on the exchange-session grid through this date (every
    # refit_sessions-th session counted from it); unset anchors refits to the panel's row 0.
    refit_anchor: IsoDate | None = None
    # Plan 187-09 (R-187-17): the in-fold sign's trailing window and refit cadence, sessions.
    sign_window_sessions: int | None = Field(default=None, ge=1)
    sign_refit_sessions: int | None = Field(default=None, ge=1)
    # Plan 2 T6 (ridge_multi only): the inner cross-validation's lambda grid, its block count, and
    # the share of a window's cells a member must be observed on to enter a refit.
    lambda_grid: list[Annotated[float, Field(gt=0, allow_inf_nan=False)]] | None = Field(
        default=None, min_length=1
    )
    inner_blocks: int | None = Field(default=None, ge=1)
    min_obs_fraction: float | None = Field(default=None, gt=0, le=1)

    @model_validator(mode="after")
    def _fields_match_kind(self) -> CombinerSpec:
        ridge = (self.window_sessions, self.refit_sessions, self.penalty, self.min_obs)
        fold = (self.sign_window_sessions, self.sign_refit_sessions)
        multi = (self.lambda_grid, self.inner_blocks, self.min_obs_fraction)
        if self.kind == "ridge_multi":
            needed = {
                "window_sessions": self.window_sessions,
                "refit_sessions": self.refit_sessions,
                "lambda_grid": self.lambda_grid,
                "inner_blocks": self.inner_blocks,
                "min_obs_fraction": self.min_obs_fraction,
                "min_members": self.min_members,
                "refit_anchor": self.refit_anchor,
            }
            foreign = {
                "penalty": self.penalty,
                "min_obs": self.min_obs,
                "signs": self.signs,
                "sign_window_sessions": self.sign_window_sessions,
                "sign_refit_sessions": self.sign_refit_sessions,
            }
            missing = [k for k, v in needed.items() if v is None]
            extra = [k for k, v in foreign.items() if v is not None]
            if missing or extra:
                raise ValueError(
                    f"a ridge_multi combiner takes {list(needed)} and none of {list(foreign)} "
                    f"(missing {missing}, foreign {extra})"
                )
            if (
                self.refit_anchor is not None
            ):  # set (checked above); a real date, not only the pattern
                date.fromisoformat(self.refit_anchor)
            return self
        if any(v is not None for v in multi):
            raise ValueError(
                "lambda_grid, inner_blocks and min_obs_fraction belong to a ridge_multi combiner"
            )
        if self.kind == "equal_weight":
            if any(v is not None for v in ridge) or not self.signs:
                raise ValueError("an equal_weight combiner takes signs and no ridge fields")
            in_fold = "in_fold" in self.signs.values()
            if any((v is None) == in_fold for v in fold):
                raise ValueError(
                    "sign_window_sessions and sign_refit_sessions are set exactly when some "
                    "sign is in_fold"
                )
            if self.refit_anchor is not None and not in_fold:
                raise ValueError("refit_anchor needs refits; fixed equal_weight signs have none")
        elif any(v is None for v in ridge) or self.signs is not None:
            raise ValueError("a ridge combiner takes all four ridge fields and no signs")
        elif any(v is not None for v in fold):
            raise ValueError("a ridge combiner takes no in-fold sign fields")
        if self.refit_anchor is not None:
            date.fromisoformat(self.refit_anchor)  # a real date, not only the pattern
        return self


class PowerSpec(BaseModel):
    model_config = _STRICT
    planted_rank_ic: float = Field(gt=0)
    participation_ratio: float = Field(gt=0)
    n_common_factors: int = Field(ge=0)
    plant_lags_sessions: int = Field(ge=1)
    replicates: int = Field(ge=1)
    seed: int
    calibration_panels: int = Field(ge=1)
    calibration_seed: int
    calibration_tolerance: float = Field(gt=0)
    # Plan 2 R16: the member plant's summed signal share (synthetic_members.MemberPlant.draw).
    # Optional and absent from every earlier book, so their hashes are unchanged; a ridge_multi
    # book without it is refused by the plant's static check before the ledger.
    signal_share: float | None = Field(default=None, gt=0)


class HorizonRuleSpec(BaseModel):
    """Design 4.4: partial adjustment w_t = w_(t-1) + kappa (w*_t - w_(t-1)); kappa pinned
    before the attempt, never tuned on outcomes. The identity (kappa 1) is written by leaving
    the rule unset, never as kappa 1.0, so one book has one canonical form and one hash."""

    model_config = _STRICT
    kappa: float = Field(gt=0, lt=1)


class PositionLimitSpec(BaseModel):
    """Ledger 2026-12-26b's per-name limit, for the net-expectation series only: a position on
    `book_gross_usd` is at most `max_position_adv_fraction` of the name's median daily dollar
    volume, the excess clipped, and filled in `execution_window`. The statistic never reads it."""

    model_config = _STRICT
    book_gross_usd: float = Field(gt=0)
    max_position_adv_fraction: float = Field(gt=0, le=1)
    execution_window: Literal["open", "close"]


class BookSpec(BaseModel):
    model_config = _STRICT
    kind: Literal["book"]
    book: Identifier
    prior_source: str
    families: list[str] = Field(min_length=1)
    combiner: CombinerSpec
    construction: ConstructionSpec
    scoring: ScoringSpec
    guards: GuardSpec
    costs: CostSpec
    power: PowerSpec
    # Plan 187-08. Optional and absent from book_v1, so its hash is unchanged.
    horizon_rule: HorizonRuleSpec | None = None
    # 442 page 1; a real book over an eligibility predicate refuses without it.
    position_limit: PositionLimitSpec | None = None

    @field_validator("families")
    @classmethod
    def _paths(cls, value: list[str]) -> list[str]:
        if len(set(value)) != len(value):
            raise ValueError(f"duplicate family specs: {value}")
        for path in value:
            if not path.startswith("research/specs/"):
                raise ValueError(f"family spec outside research/specs/: {path}")
        return value


Sha256 = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
RunId = Annotated[
    str,
    StringConstraints(pattern=r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"),
]


class PodMemberSpec(BaseModel):
    """One member book of a pod, pinned to the completed attempt whose D_s series the pod sums:
    its run_id and the series content hash (pod.series_sha256), so a later rerun of the book can
    never change the pod's inputs (plan 187-10 review amendment)."""

    model_config = _STRICT
    book: str
    run_id: RunId
    series_sha256: Sha256

    @field_validator("book")
    @classmethod
    def _path(cls, value: str) -> str:
        if not value.startswith("research/specs/"):
            raise ValueError(f"book spec outside research/specs/: {value}")
        return value


class PodBookSpec(BaseModel):
    """A pod book (design 4.1, plan 187-10): families on different clocks combine only at the
    P&L level, so a pod's series is the session-level sum of its member books' recorded E17
    D_s series. Its own book type and counted attempt."""

    model_config = _STRICT
    kind: Literal["pod_book"]
    pod: Identifier
    prior_source: str
    books: list[PodMemberSpec] = Field(min_length=2)

    @field_validator("books")
    @classmethod
    def _unique(cls, value: list[PodMemberSpec]) -> list[PodMemberSpec]:
        paths = [b.book for b in value]
        if len(set(paths)) != len(paths):
            raise ValueError(f"duplicate member books: {paths}")
        return value


@dataclasses.dataclass(frozen=True)
class LoadedSpec:
    path: str
    model: FamilySpec | BookSpec | PodBookSpec
    canonical: str
    spec_hash: str
    blob_sha: str | None
    families: tuple[LoadedSpec, ...] = ()  # a book's family specs
    books: tuple[LoadedSpec, ...] = ()  # a pod's member book specs


class _SpecLoader(yaml.SafeLoader):
    """SafeLoader with YAML 1.2 booleans: only true/false. YAML 1.1 also reads yes/no/on/off
    as booleans, which would let `no` pass silently as False."""


_SpecLoader.yaml_implicit_resolvers = {
    first: [(tag, rx) for tag, rx in resolvers if tag != "tag:yaml.org,2002:bool"]
    for first, resolvers in yaml.SafeLoader.yaml_implicit_resolvers.items()
}
_SpecLoader.add_implicit_resolver(
    "tag:yaml.org,2002:bool", re.compile(r"^(?:true|True|TRUE|false|False|FALSE)$"), list("tTfF")
)


def parse_spec_text(text: str) -> FamilySpec | BookSpec | PodBookSpec:
    loader = _SpecLoader(text)
    try:
        data = loader.get_single_data()
    finally:
        loader.dispose()
    if not isinstance(data, dict):
        raise ValueError("a spec must be a YAML mapping")
    kind = data.get("kind")
    if kind == "family":
        return FamilySpec.model_validate(data)
    if kind == "book":
        return BookSpec.model_validate(data)
    if kind == "pod_book":
        return PodBookSpec.model_validate(data)
    raise ValueError(f"unknown spec kind: {kind!r}")


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


# PanelSpec fields added after specs were run: left out of the canonical form while unset, so
# every spec written before them keeps its recorded hash (family 1, book_v1).
_OPTIONAL_PANEL_FIELDS = (
    "transform",
    "members_universe",
    "total_return",
    "fields",
    "universe_exclusion",
    "eligibility",
    "target_window",
)
# The same for scoring and the combiner: specs run under E16 keep their hashes.
_OPTIONAL_SCORING_FIELDS = ("timing_statistic",)
# Plan 184-06: per-member fields, left out of each member's canonical form while unset.
_OPTIONAL_MEMBER_FIELDS = (
    "input",
    "smoothing_half_life",
    "panel_source",
    "orthogonalize",
    "blanked",
)
_OPTIONAL_COMBINER_FIELDS = (
    "kind",
    "window_sessions",
    "refit_sessions",
    "penalty",
    "min_obs",
    "signs",
    "min_members",
    "refit_anchor",
    "sign_window_sessions",
    "sign_refit_sessions",
    "lambda_grid",
    "inner_blocks",
    "min_obs_fraction",
)
TIMING_STATISTIC = "e17"
# The statistics a spec may name: "e17_persistent" widens the standard error by the tested weights'
# persistence (todo 586 and 669); a family run only, and only on a route whose certificate carries it.
TIMING_STATISTIC_PERSISTENT = "e17_persistent"
TIMING_STATISTICS = (TIMING_STATISTIC, TIMING_STATISTIC_PERSISTENT)


_OPTIONAL_BOOK_FIELDS = ("horizon_rule", "position_limit")
_OPTIONAL_CONSTRUCTION_FIELDS = ("scored_names_only", "vol_floor_quantile")
_OPTIONAL_POWER_FIELDS = ("signal_share",)  # plan 2 R16


def _drop_unset(data: dict, section: str | None, keys: tuple[str, ...]) -> None:
    """Drop each unset optional key from `section` of the canonical form (the root when None)."""
    target = data if section is None else data[section]
    for key in keys:
        if target[key] is None:
            del target[key]


def _family_dump(model: FamilySpec) -> dict:
    data = model.model_dump(mode="json")
    _drop_unset(data, "panel", _OPTIONAL_PANEL_FIELDS)
    total_return = data["panel"].get("total_return")
    if total_return is not None and total_return["unknown_dividends"] is None:
        del total_return["unknown_dividends"]
    _drop_unset(data, "scoring", _OPTIONAL_SCORING_FIELDS)
    _drop_unset(data, "construction", _OPTIONAL_CONSTRUCTION_FIELDS)
    for member in data["members"]:
        for key in _OPTIONAL_MEMBER_FIELDS:
            if member[key] is None:
                del member[key]
    return data


def family_spec_hash(model: FamilySpec) -> str:
    """The spec hash of a family spec model, as `LoadedSpec.spec_hash` computes it."""
    return _sha(canonical_json(_family_dump(model)))


def _book_dump(model: BookSpec) -> dict:
    data = model.model_dump(mode="json")
    _drop_unset(data, "scoring", _OPTIONAL_SCORING_FIELDS)
    _drop_unset(data, "combiner", _OPTIONAL_COMBINER_FIELDS)
    _drop_unset(data, None, _OPTIONAL_BOOK_FIELDS)
    _drop_unset(data, "power", _OPTIONAL_POWER_FIELDS)
    _drop_unset(data, "construction", _OPTIONAL_CONSTRUCTION_FIELDS)
    return data


def _build(
    path: str,
    model: FamilySpec | BookSpec | PodBookSpec,
    blob_sha: str | None,
    families: tuple[LoadedSpec, ...] = (),
    books: tuple[LoadedSpec, ...] = (),
) -> LoadedSpec:
    if isinstance(model, FamilySpec):
        canonical = canonical_json(_family_dump(model))
    elif isinstance(model, PodBookSpec):
        if any(not isinstance(b.model, BookSpec) for b in books):
            raise ValueError(f"pod {model.pod}: members must be book specs")
        canonical = canonical_json(
            {
                "pod": model.model_dump(mode="json"),
                "books": [json.loads(b.canonical) for b in books],
            }
        )
        return LoadedSpec(path, model, canonical, _sha(canonical), blob_sha, (), books)
    else:
        _check_book(model, families)
        canonical = canonical_json(
            {
                "book": _book_dump(model),
                "families": [json.loads(f.canonical) for f in families],
            }
        )
    return LoadedSpec(path, model, canonical, _sha(canonical), blob_sha, families)


def _check_book(book: BookSpec, families: tuple[LoadedSpec, ...]) -> None:
    models = [f.model for f in families]
    for f in models:
        if not isinstance(f, FamilySpec):
            raise ValueError("a book may only name family specs")
    first = models[0]
    for f in models[1:]:
        for field in ("panel", "horizon", "factor_spec"):
            if getattr(f, field) != getattr(first, field):
                raise ValueError(f"book {book.book}: families disagree on {field}")
    n_members = sum(len(f.members) for f in models)
    if book.combiner.min_members is not None and book.combiner.min_members > n_members:
        raise ValueError(
            f"book {book.book}: combiner min_members {book.combiner.min_members} exceeds its "
            f"{n_members} members"
        )
    if book.combiner.signs is not None:
        members = {f"{f.family}.{m.name}" for f in models for m in f.members}
        if set(book.combiner.signs) != members:
            raise ValueError(
                f"book {book.book}: combiner signs must name every member exactly: "
                f"missing {sorted(members - set(book.combiner.signs))}, "
                f"unknown {sorted(set(book.combiner.signs) - members)}"
            )


def _git(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(root), *args], check=True, capture_output=True, text=True
    ).stdout


def load_spec_from_head(root: Path, rel: str) -> LoadedSpec:
    """Parse the committed HEAD blob of `rel` (and, for a book, of each family it names)."""
    model = parse_spec_text(_git(root, "show", f"HEAD:{rel}"))
    blob = _git(root, "rev-parse", f"HEAD:{rel}").strip()
    families: tuple[LoadedSpec, ...] = ()
    if isinstance(model, BookSpec):
        families = tuple(load_spec_from_head(root, f) for f in model.families)
    books: tuple[LoadedSpec, ...] = ()
    if isinstance(model, PodBookSpec):
        books = tuple(load_spec_from_head(root, b.book) for b in model.books)
    return _build(rel, model, blob, families, books)


def load_spec_from_blob(root: Path, rel: str, blob: str) -> LoadedSpec:
    """Parse a family spec from a recorded git blob (a research_run's spec_blob), so a recorded
    attempt replays with exactly the spec it ran. Books name families by path, not blob, so only
    family specs replay this way."""
    model = parse_spec_text(_git(root, "cat-file", "-p", blob))
    if not isinstance(model, FamilySpec):
        raise ValueError("load_spec_from_blob replays family specs only")
    return _build(rel, model, blob, ())


def load_spec_from_file(path: Path, root: Path | None = None) -> LoadedSpec:
    """Synthetic mode: parse the working file; a book's families resolve against `root`
    (default: the current directory). No blob is recorded."""
    root = Path.cwd() if root is None else Path(root)
    path = Path(path)
    model = parse_spec_text(path.read_text())
    families: tuple[LoadedSpec, ...] = ()
    if isinstance(model, BookSpec):
        families = tuple(load_spec_from_file(root / f, root) for f in model.families)
    books: tuple[LoadedSpec, ...] = ()
    if isinstance(model, PodBookSpec):
        books = tuple(load_spec_from_file(root / b.book, root) for b in model.books)
    rel = (
        str(path.relative_to(root))
        if path.is_absolute() and path.is_relative_to(root)
        else str(path)
    )
    return _build(rel, model, None, families, books)


def _check_member_path(dotted: str) -> None:
    if not dotted.startswith(MEMBER_PREFIX) or dotted.count(".") <= MEMBER_PREFIX.count("."):
        raise ValueError(f"member signal must be a function under {MEMBER_PREFIX}: {dotted}")


def resolve_member(dotted: str) -> Callable[..., np.ndarray]:
    """Import a member's signal function; refuses any path outside the families package
    before importing anything."""
    _check_member_path(dotted)
    module, _, attr = dotted.rpartition(".")
    fn = getattr(importlib.import_module(module), attr)
    if not callable(fn):
        raise ValueError(f"member signal is not callable: {dotted}")
    return fn
