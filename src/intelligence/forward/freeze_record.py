"""The freeze record of a book: what is fixed on the day it is frozen (plan 188-01).

A missing or malformed fact refuses. A fact that only bars promotion (an unknown training cutoff,
a test date too far out, no cost yet) never refuses: every selected book is shadowed and forward
time cannot be recovered (design 7.3.6), so it is recorded and listed by `promotion_blocks`.

A freeze is a `FreezeRequestRecord` checked once and turned into the stored `FreezeRecord` by
`freeze()`. The forward start, the loss horizon, z and the loss limit are derived in that one step,
never typed in, and stored: readers load the `FreezeRecord` and use its values, so a later change
of the exchange calendar moves none of them.

Not checked here: that the freeze is not backdated (the writer refuses a freeze session before the
latest session at the time of the insert, or before the attempt finished); that the last scored
signal ends a 21-session block or a declared partial one (188-04); the power study behind the test
date.
"""

from __future__ import annotations

import calendar
import math
from datetime import date, timedelta
from itertools import pairwise
from statistics import NormalDist
from typing import Annotated, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    PositiveInt,
    StringConstraints,
    model_validator,
)

from src.intelligence.bars.sessions import nyse_sessions
from src.intelligence.research.spec import Identifier, RunId, Sha256

# Design 7.3.4: no book with feature members confirms on data before this day (the last recorded
# look at the span was 2026-08-07). The kind frozen here always has feature members.
_EARLIEST_START = date(2026, 8, 8)
# Ruling 5 of 188-CONTEXT: the last signal's five-session hold ends at the exit open, session six.
_SESSIONS_AFTER_LAST_SIGNAL = 6
# Design 7.3.5: a book that needs longer to confirm is not promoted.
_MAX_YEARS_TO_TEST = 3

Commit = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{40}$")]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


def _in_order[T: (str, date)](keys: list[T]) -> bool:
    return all(a < b for a, b in pairwise(keys))


def _loss_z(breach_rate: float) -> float:
    """A quarter of the breach rate in the upper tail; 2.81 at 1 percent (ruling 1)."""
    return NormalDist().inv_cdf(1 - breach_rate / 4)


def _loss_limit(z: float, sigma_lr: float, horizon: int) -> float:
    return z * sigma_lr * math.sqrt(horizon)


class _Frozen(BaseModel):
    model_config = ConfigDict(
        extra="forbid", strict=True, frozen=True, allow_inf_nan=False, hide_input_in_errors=True
    )


class FrozenAttemptRecord(_Frozen):
    """The counted test that earned the freeze, as `research_run` holds it."""

    run_id: RunId
    kind: Literal["book_test"]
    mode: Literal["real"]
    status: Literal["completed"]
    spec_hash: Sha256
    snapshot_hash: Sha256
    universe_hash: Sha256
    code_commit: Commit
    code_key: Sha256


class SelectionReadRecord(_Frozen):
    """The selection that put the book in the set."""

    source: Text
    selected_run_ids: tuple[RunId, ...]


class ForwardCodeRecord(_Frozen):
    commit: Commit
    code_key: Sha256


class FrozenMemberRecord(_Frozen):
    name: Text
    code_key: Sha256
    apr_hash: Sha256


class ShapingModelRecord(_Frozen):
    """A model that proposed, chose or changed any part of the book (ledger 2026-12-23b)."""

    model: Text
    training_cutoff: date | None
    # A cutoff published as a month means its last day (ledger 2026-12-23b, item 3).
    cutoff_precision: Literal["day", "month"]
    source: Text | None

    @model_validator(mode="after")
    def _sourced(self) -> Self:
        if self.training_cutoff is not None and self.source is None:
            raise ValueError(f"model {self.model}: a training cutoff needs its source")
        day = self.training_cutoff
        if day is not None and self.cutoff_precision == "month":
            if day.day != calendar.monthrange(day.year, day.month)[1]:
                raise ValueError(f"model {self.model}: a month cutoff is its last day, got {day}")
        return self


class DeclaredStartRecord(_Frozen):
    """A start another document already gives the book, such as its preregistration."""

    reason: Text
    first_date: date


class LossRuleRecord(_Frozen):
    """`sigma_lr` is the long-run daily sigma of the held P&L; `breach_rate` the share of zero-edge
    books that would breach by the test date."""

    sigma_lr: float = Field(gt=0)
    breach_rate: float = Field(gt=0, lt=1)


class _FreezeFacts(_Frozen):
    """The facts of one frozen book version. Only the `ridge_multi` book kind is supported."""

    book: Identifier
    recipe_version: int = Field(ge=1)
    recipe_hash: Sha256
    combiner: Literal["ridge_multi"]
    construction: Literal["rank_vol_neutral"]
    entry_timing: Literal["next_session_open"]
    # The held book is five tranches (ruling 2 of 188-CONTEXT); another holding period refuses.
    holding_sessions: Literal[5]
    attempt: FrozenAttemptRecord
    selection: SelectionReadRecord
    freeze_session: date
    other_starts: tuple[DeclaredStartRecord, ...]
    forward_code: ForwardCodeRecord
    lock_file_hash: Sha256
    blas_build: Text
    apr_values: tuple[tuple[Text, str], ...] = Field(min_length=1)
    members: tuple[FrozenMemberRecord, ...] = Field(min_length=1)
    member_counts: tuple[tuple[date, PositiveInt], ...] = Field(min_length=1)
    # Empty means no model is named. That alone never shows the book was not model-shaped.
    shaping_models: tuple[ShapingModelRecord, ...]
    confirmation_statistic: Text
    last_scored_session: date
    test_date: date
    loss: LossRuleRecord
    delisting_return: float = Field(ge=-1, le=0)
    delisting_source: Text
    assumed_cost_bp: float | None = Field(ge=0)
    assumed_capacity_usd: float | None = Field(gt=0)
    retirement_conditions: tuple[Text, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.attempt.run_id not in self.selection.selected_run_ids:
            raise ValueError(f"attempt {self.attempt.run_id} is not in the named selection")
        names = [member.name for member in self.members]
        if len(set(names)) != len(names):
            raise ValueError("a member is listed twice")
        if not _in_order([key for key, _ in self.apr_values]):
            raise ValueError("APR values are not in order or repeat a key")
        if not _in_order([as_of for as_of, _ in self.member_counts]):
            raise ValueError("member counts are not in order or repeat a month-end")
        return self


class FreezeRecord(_FreezeFacts):
    """A frozen book as stored. Made by `FreezeRequestRecord.freeze`, then only loaded."""

    forward_start: date
    loss_horizon_sessions: PositiveInt
    loss_z: float = Field(gt=0)
    # The drawdown from peak that latches the breach flag (ruling 1 of 188-CONTEXT).
    loss_limit: float = Field(gt=0)

    @model_validator(mode="after")
    def _derived(self) -> Self:
        """The stored values agree with each other; no calendar is read."""
        if self.forward_start <= self.freeze_session:
            raise ValueError("the forward start is not after the freeze")
        limit = _loss_limit(self.loss_z, self.loss.sigma_lr, self.loss_horizon_sessions)
        if not (
            math.isclose(self.loss_z, _loss_z(self.loss.breach_rate), rel_tol=1e-9)
            and math.isclose(self.loss_limit, limit, rel_tol=1e-9)
        ):
            raise ValueError("the stored loss limit does not follow from its own facts")
        return self

    def promotion_blocks(self) -> tuple[str, ...]:
        """What in this record bars promotion. Empty is not permission: net expectation on the
        shrunk gross figure (ledger 2026-12-23b) and the loss-limit flag are judged elsewhere."""
        blocks = [
            f"unknown training cutoff of model {m.model}"
            for m in self.shaping_models
            if m.training_cutoff is None
        ]
        if not self.shaping_models:
            blocks.append("no shaping model is named, and a book counts as model-shaped")
        if self.assumed_cost_bp is None:
            blocks.append("no assumed cost")
        if self.assumed_capacity_usd is None:
            blocks.append("no assumed capacity")
        start = self.forward_start
        leap_day = (start.month, start.day) == (2, 29)
        limit = date(start.year + _MAX_YEARS_TO_TEST, start.month, 28 if leap_day else start.day)
        if self.test_date > limit:
            blocks.append(f"test date {self.test_date} is more than three years after {start}")
        return tuple(blocks)


class FreezeRequestRecord(_FreezeFacts):
    """What the freeze writer is given, checked against the exchange calendar of the day."""

    @model_validator(mode="after")
    def _dated(self) -> Self:
        for label, day in (
            ("freeze", self.freeze_session),
            ("last scored", self.last_scored_session),
            ("test", self.test_date),
        ):
            if not nyse_sessions(day, day):
                raise ValueError(f"{label} date {day} is not a session")
        start = self._forward_start()
        if self.last_scored_session < start:
            raise ValueError(
                f"last scored signal {self.last_scored_session} is before the forward start {start}"
            )
        gap = len(nyse_sessions(self.last_scored_session, self.test_date)) - 1
        if gap < _SESSIONS_AFTER_LAST_SIGNAL:
            raise ValueError(
                f"test date {self.test_date} is {gap} sessions after the last scored signal; it "
                "needs at least six sessions"
            )
        return self

    def _forward_start(self) -> date:
        """The first session that may confirm the book: after the freeze, after every known
        training cutoff, and no earlier than any other declared start."""
        after = [self.freeze_session, *(m.training_cutoff for m in self.shaping_models)]
        first = max(
            _EARLIEST_START,
            *(day + timedelta(days=1) for day in after if day is not None),
            *(start.first_date for start in self.other_starts),
        )
        return min(nyse_sessions(first, first + timedelta(days=14)))

    def freeze(self) -> FreezeRecord:
        start = self._forward_start()
        # The forward start session itself holds no position yet.
        horizon = len(nyse_sessions(start, self.test_date)) - 1
        z = _loss_z(self.loss.breach_rate)
        return FreezeRecord(
            **{name: getattr(self, name) for name in type(self).model_fields},
            forward_start=start,
            loss_horizon_sessions=horizon,
            loss_z=z,
            loss_limit=_loss_limit(z, self.loss.sigma_lr, horizon),
        )
