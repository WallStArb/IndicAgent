"""The instrument flags (is_active, compute_eligible_1d, compute_eligible) as a function of current
universe membership, bar currency and verdicts (todo 650). Pure; `services/instrument_flags_writer.py`
is the one writer.

Targets, for a name with a row in `instruments`:

- is_active: already active, or in the activation set (the 5m tier, or every member; APR). Never
  cleared: a dead name stays active and its bars stop (onboarding SOP, rule 6);
- compute_eligible_1d: active and a member at the latest built month-end;
- compute_eligible: active and in the 5m tier at that month-end.

Granting a flag needs current bars and passed, fresh verdicts: 1d for the first two, the whole
compute stack for the third. Both are needed: the promotion verdicts carry no freshness check (a
series that stopped a month ago passes them). A failing gate holds a grant and never takes a flag
away, or one missed audit night would empty the universe; leaving the membership or the tier does.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from enum import StrEnum

from src.intelligence.bars.capture_freshness import session_date_of
from src.intelligence.bars.sessions import nyse_sessions, session_complete_at
from src.intelligence.universe_membership import ledger_rule_problem, month_end_sessions

BARS_CURRENT = "bars_current"


class ActivationSet(StrEnum):
    TIER_5M = "tier_5m"
    MEMBERS = "members"


@dataclass(frozen=True)
class FlagState:
    is_active: bool
    compute_eligible: bool
    compute_eligible_1d: bool


@dataclass(frozen=True)
class FlagDecision:
    desired: dict[str, FlagState]
    held: dict[str, list[str]]  # a grant withheld, with the reasons
    kept_unready: dict[str, list[str]]  # a flag kept although its gate fails today


def in_activation_set(tier_5m: bool, activation_set: ActivationSet) -> bool:
    return tier_5m or activation_set is ActivationSet.MEMBERS


def target_flags(
    current: Mapping[str, FlagState], members: Mapping[str, bool], activation_set: ActivationSet
) -> dict[str, FlagState]:
    """The flags membership asks for, before any gate. `members` maps each member to its tier_5m."""
    if missing := sorted(set(members) - set(current)):
        raise ValueError(f"{len(missing)} members have no instruments row: {missing[:10]}")
    targets = {}
    for symbol, flags in current.items():
        member, tier = symbol in members, members.get(symbol, False)
        active = flags.is_active or (member and in_activation_set(tier, activation_set))
        targets[symbol] = FlagState(active, active and tier, active and member)
    return targets


def gate_flags(
    current: Mapping[str, FlagState],
    targets: Mapping[str, FlagState],
    not_ready_1d: Mapping[str, Sequence[str]],
    not_ready_compute: Mapping[str, Sequence[str]],
) -> FlagDecision:
    """`targets` with every grant (false to true) withheld from a name its gate does not pass."""
    gated = FlagDecision({}, {}, {})
    for symbol, target in targets.items():
        old = current[symbol]
        daily, compute = not_ready_1d.get(symbol, ()), not_ready_compute.get(symbol, ())
        active = target.is_active and (old.is_active or not daily)
        new = FlagState(
            is_active=active,
            compute_eligible=active
            and target.compute_eligible
            and (old.compute_eligible or not compute),
            compute_eligible_1d=active
            and target.compute_eligible_1d
            and (old.compute_eligible_1d or not daily),
        )
        gated.desired[symbol] = new
        daily_held = (new.is_active, new.compute_eligible_1d) != (
            target.is_active,
            target.compute_eligible_1d,
        )
        if new != target:
            gated.held[symbol] = list(daily if daily_held else compute)
        kept = [
            *(daily if new.compute_eligible_1d else ()),
            *(compute if new.compute_eligible else ()),
        ]
        if kept:
            gated.kept_unready[symbol] = list(dict.fromkeys(kept))
    return gated


def changed(
    current: Mapping[str, FlagState], desired: Mapping[str, FlagState]
) -> dict[str, tuple[FlagState, FlagState]]:
    """{symbol: (old, new)} of the rows whose flags move."""
    return {s: (current[s], new) for s, new in sorted(desired.items()) if new != current[s]}


def bar_session(timeframe: str, stamp: datetime) -> date:
    """The session of a canonical bar. A canonical 1d bar is stamped 00:00 UTC of its session date,
    which is the evening before in New York; an intraday bar lies inside its session."""
    return stamp.astimezone(UTC).date() if timeframe == "1d" else session_date_of(stamp)


def stale_reasons(
    last_bar: Mapping[tuple[str, str], datetime],
    symbols: Iterable[str],
    timeframes: Sequence[str],
    completed: Sequence[date],
    max_lag: int,
) -> dict[str, list[str]]:
    """Names whose newest canonical bar trails the last completed session by more than `max_lag`
    sessions on a timeframe, with a reason for each."""
    if not completed:
        raise ValueError("no completed session to judge the bars against")
    reasons: dict[str, list[str]] = {}
    for symbol in symbols:
        for tf in timeframes:
            stamp = last_bar.get((symbol, tf))
            if stamp is None:
                reasons.setdefault(symbol, []).append(f"{tf}:{BARS_CURRENT} no bar")
                continue
            last = bar_session(tf, stamp)
            if sum(day > last for day in completed) > max_lag:
                reasons.setdefault(symbol, []).append(f"{tf}:{BARS_CURRENT} last bar {last}")
    return reasons


def last_completed_month_end(now: datetime) -> date:
    """The latest NYSE month-end session that has closed at `now`."""
    month_end = (now.date().replace(day=1) + timedelta(days=32)).replace(day=1) - timedelta(days=1)
    sessions = nyse_sessions(month_end - timedelta(days=70), month_end)
    return [d for d in month_end_sessions(sessions) if session_complete_at(d, now, sessions)][-1]


def membership_problems(
    ledger: Sequence[tuple[date, str]],
    n_members: int,
    n_rows: int,
    expected: date,
    accept_month: date | None = None,
) -> list[str]:
    """Why the membership build (`ledger` ascending; `n_members` its last row's count, `n_rows` the
    member rows of that month) cannot be read as current, or an empty list. `accept_month` waives the
    staleness of that one month-end, only while it is the latest built, and nothing else."""
    if not ledger:
        return ["universe_membership has no built month-end"]
    as_of = ledger[-1][0]
    problems = []
    if accept_month not in (None, as_of):
        problems.append(f"accepted month {accept_month} is not the latest month-end built, {as_of}")
    if as_of not in (expected, accept_month):
        problems.append(
            f"stale membership build: the latest month-end is {as_of}, the last completed one is "
            f"{expected}"
        )
    if problem := ledger_rule_problem(ledger):
        problems.append(problem)
    if n_rows == 0 or n_rows != n_members:
        problems.append(
            f"membership at {as_of} is not whole: the ledger says {n_members}, {n_rows} rows"
        )
    return problems


def current_share_problems(
    targets: Mapping[str, Sequence[str]], stale: Mapping[str, Sequence[str]], min_share: float
) -> list[str]:
    """A timeframe on which fewer than `min_share` of its target names have current bars: the feed
    is behind, not the names, so the whole run refuses instead of holding them one by one."""
    problems = []
    for tf, names in targets.items():
        prefix = f"{tf}:{BARS_CURRENT} "
        n_current = sum(not any(r.startswith(prefix) for r in stale.get(s, ())) for s in names)
        if not names or n_current / len(names) < min_share:
            problems.append(
                f"stale {tf} bars: {n_current} of {len(names)} target names are current, below the "
                f"{min_share:g} floor"
            )
    return problems
