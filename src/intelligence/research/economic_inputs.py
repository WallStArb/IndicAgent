"""Economic series as research inputs: decision-time join and knowledge cutoff (184-13, B8a).

An economic value is usable only from when it was published. `economic_series_observation`
holds one row per (series, observation date, availability time): a first release and every later
revision, each stamped with the time it became knowable. This module turns those rows into the
value a reader holding the knowledge cutoff K would have seen at each availability time, then
puts that on a book clock through the one align implementation. Pure apart from the SQL text;
the S0 capture that runs the SQL lives in snapshot.py.

Headline rule: at an availability time the series value is the latest vintage of the latest
observation date published so far. A revision of an old observation never replaces a newer
observation as the headline, so the join cannot serve a stale level as fresh.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from datetime import UTC, date, datetime
from typing import Any

import numpy as np

from src.intelligence.bars.sessions import nyse_sessions
from src.intelligence.research.align import align_index, gather

# Schema identifiers (check constraint of economic_series_observation), not tunables.
# release_record: ALFRED release date; first_vintage: the series' first vintage date (errs
# late); fetch: a revision stamped with its fetch time; declared_rule: the NY Fed publication
# rule. Each is at or after the true publication, so none leaks the future. assumed_lag is the
# pre-482 early-biased rule and is refused.
ALLOWED_BASES = ("release_record", "first_vintage", "fetch", "declared_rule")

# $1 series ids, $2 knowledge cutoff K, $3 earliest observation date to read. Never the
# `_current` view: it keeps only the latest vintage and so reads the future.
ECONOMIC_SQL = (
    "SELECT series_id, observation_date, value, available_at, availability_basis "
    "FROM economic_series_observation "
    "WHERE series_id = ANY($1) AND available_at <= $2 AND observation_date >= $3 "
    "ORDER BY series_id, available_at, observation_date"
)

Row = tuple[str, date, float, datetime, str]


def check_bases(rows: Iterable[Sequence[Any]]) -> None:
    """Refuse a row whose availability basis is not in ALLOWED_BASES (B8a)."""
    bad: dict[str, set[str]] = {}
    for row in rows:
        if row[4] not in ALLOWED_BASES:
            bad.setdefault(str(row[0]), set()).add(str(row[4]))
    if bad:
        detail = "; ".join(f"{s}: {sorted(b)}" for s, b in sorted(bad.items()))
        raise ValueError(
            f"B8a: availability basis outside {ALLOWED_BASES} ({detail}); an assumed lag is "
            "up to weeks early and leaks the future"
        )


def economic_arrays(
    rows: Iterable[Sequence[Any]], series: Sequence[str]
) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    """Per series: (values float64 [ns], available_at datetime64[ns] [ns], non-decreasing).

    One entry per distinct availability time, holding the headline value as of then (module
    docstring). Raises ValueError (B8a) for a requested series with no rows or an assumed basis.
    """
    rows = list(rows)
    check_bases(rows)
    by_series: dict[str, list[Sequence[Any]]] = {s: [] for s in series}
    for row in rows:
        if row[0] in by_series:
            by_series[row[0]].append(row)
    out: dict[str, tuple[np.ndarray, np.ndarray]] = {}
    for sid in series:
        events = sorted(by_series[sid], key=lambda r: (r[3], r[1]))
        if not events:
            raise ValueError(f"B8a: series {sid!r} has no rows available at or before the cutoff")
        latest: dict[date, float] = {}
        head: date | None = None
        last: tuple[date, float] | None = None
        times: list[Any] = []
        values: list[float] = []
        for _, obs_date, value, avail, _basis in events:
            latest[obs_date] = float(value)
            head = obs_date if head is None or obs_date > head else head
            stamp = np.datetime64(_naive_utc(avail), "ns")
            state = latest[head]
            if times and times[-1] == stamp:
                values[-1] = state
                last = (head, state)
            elif last != (head, state):
                # A revision of an older observation leaves the headline alone: no event, so
                # it never resets the age of a series that has stopped advancing.
                times.append(stamp)
                values.append(state)
                last = (head, state)
        out[sid] = (np.asarray(values, dtype=np.float64), np.asarray(times, dtype="datetime64[ns]"))
    return out


def economic_on_clock(
    values: np.ndarray,
    available_at: np.ndarray,
    dst_closes_at: np.ndarray,
    dst_session_days: np.ndarray,
    max_age_sessions: int,
    *,
    n_symbols: int = 1,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(value, age, idx), each [nd, n_symbols], on the book clock.

    idx is align's index (int32, -1 where nothing is readable) with cells older than
    `max_age_sessions` masked to -1 as well, so a check on the returned idx sees what the value
    read. value is NaN where idx is -1. age is int32 NYSE sessions between the release's own
    session (the first calendar session closing at or after it) and the destination row's
    session (0 on that session), -1 where idx is -1. `dst_session_days` is datetime64[D] [nd], the session each row belongs to (the
    row's own date on 1d). Never calendar-day arithmetic.
    """
    if max_age_sessions < 0:
        raise ValueError(f"economic_on_clock: max_age_sessions {max_age_sessions} is negative")
    values = np.asarray(values, dtype=np.float64)
    dst_closes_at = np.asarray(dst_closes_at, dtype="datetime64[ns]")
    days = np.asarray(dst_session_days).astype("datetime64[D]")
    if days.shape != dst_closes_at.shape:
        raise ValueError(
            f"economic_on_clock: session days {days.shape} do not match closes {dst_closes_at.shape}"
        )
    idx = align_index(
        np.isfinite(values)[:, None],
        available_at,
        dst_closes_at,
        len(values),  # row age is unbounded here; the session age below is the bound
        n_symbols=n_symbols,
    )
    live = np.flatnonzero(~np.isnat(dst_closes_at))
    if np.any(np.diff(dst_closes_at[live].astype(np.int64)) < 0):
        raise ValueError("economic_on_clock: destination closes are not non-decreasing")
    age = np.full(idx.shape, -1, dtype=np.int32)
    hit = idx >= 0
    if hit.any():
        avail = np.asarray(available_at, dtype="datetime64[ns]")
        used = np.unique(idx[hit])
        cal_days, cal_closes = _session_calendar(
            min(avail[used].min().astype("datetime64[D]"), days[live].min()), days[live].max()
        )
        # The release's own NYSE session: the first calendar session closing at or after it,
        # independent of which book rows exist (a short book, a gap or a NaT row cannot reset
        # the age). Book rows count in the same calendar ordinals.
        release_ord = np.searchsorted(cal_closes, avail, side="left")
        row_ord = np.full(len(days), -1, dtype=np.int64)
        row_ord[live] = _ordinals(cal_days, days[live])
        rows_t = np.broadcast_to(np.arange(len(days))[:, None], idx.shape)
        age = np.where(hit, row_ord[rows_t] - release_ord[np.where(hit, idx, 0)], -1)
        age = age.astype(np.int32)
        if (hit & (age < 0)).any():
            raise ValueError(
                "economic_on_clock: a value is read before its release session; "
                "dst_session_days do not match dst_closes_at"
            )
        stale = hit & (age > max_age_sessions)
        idx = np.where(stale, np.int32(-1), idx).astype(np.int32, copy=False)
        age = np.where(stale, np.int32(-1), age).astype(np.int32, copy=False)
    return gather(values[:, None], idx), age, idx


def shift_one_session(
    available_at: np.ndarray, dst_closes_at: np.ndarray, dst_session_days: np.ndarray
) -> np.ndarray:
    """available_at with every release moved one NYSE session later (184-REVIEWS row 7).

    Each release goes to the calendar close of the NYSE session after the session of its first
    eligible book row (the first row whose close is at or after the release). A release no book
    row can read moves from its own calendar session. The result is non-decreasing (checked), so
    it feeds economic_on_clock directly. The shift test reruns the book on
    it and records the change beside the verdict.
    """
    avail = np.asarray(available_at, dtype="datetime64[ns]")
    closes = np.asarray(dst_closes_at, dtype="datetime64[ns]")
    days = np.asarray(dst_session_days).astype("datetime64[D]")
    if days.shape != closes.shape:
        raise ValueError(
            f"shift_one_session: session days {days.shape} do not match closes {closes.shape}"
        )
    live = np.flatnonzero(~np.isnat(closes))
    if np.any(np.diff(closes[live].astype(np.int64)) < 0):
        raise ValueError("shift_one_session: destination closes are not non-decreasing")
    if len(live) == 0 or len(avail) == 0:
        return avail.copy()
    book_first, book_last = days[live].min(), days[live].max()
    cal_days, cal_closes = _session_calendar(
        min(book_first, avail.min().astype("datetime64[D]")),
        max(book_last, avail.max().astype("datetime64[D]")) + np.timedelta64(14, "D"),
    )
    first = np.searchsorted(closes[live], avail, side="left")
    readable = first < len(live)
    # A release some book row reads shifts from that row's session; one no row can read shifts
    # from its own calendar session (the first closing at or after it). Both land on the next
    # session, and the second kind is always past the book, so the output stays ordered.
    own = np.searchsorted(cal_closes, avail, side="left")
    session_pos = own.copy()
    session_pos[readable] = np.searchsorted(cal_days, days[live][first[readable]])
    out = cal_closes[session_pos + 1]
    if np.any(np.diff(out.astype(np.int64)) < 0):
        raise ValueError("shift_one_session: shifted availability is not non-decreasing")
    if readable.any() and np.any(out[readable] <= closes[live][first[readable]]):
        raise ValueError(
            "shift_one_session: a release did not move later; dst_session_days do not match "
            "dst_closes_at"
        )
    return out


def _session_calendar(first: np.datetime64, last: np.datetime64) -> tuple[np.ndarray, np.ndarray]:
    """NYSE session dates (datetime64[D]) and their closes (datetime64[ns] naive UTC) over
    [first, last]."""
    sessions = nyse_sessions(_as_date(first), _as_date(last))
    keys = sorted(sessions)
    days = np.array(keys, dtype="datetime64[D]")
    closes = np.array(
        [np.datetime64(_naive_utc(sessions[d][1]), "ns") for d in keys], dtype="datetime64[ns]"
    )
    return days, closes


def _ordinals(cal_days: np.ndarray, days: np.ndarray) -> np.ndarray:
    """Position of each date in the session calendar; refuses a date that is not a session."""
    pos = np.searchsorted(cal_days, days)
    ok = pos < len(cal_days)
    ok[ok] = cal_days[pos[ok]] == days[ok]
    if not ok.all():
        raise ValueError("economic_on_clock: a destination row is not an NYSE session")
    return pos.astype(np.int64)


def _as_date(day: np.datetime64) -> date:
    return date.fromisoformat(str(day.astype("datetime64[D]")))


def _naive_utc(stamp: datetime) -> datetime:
    """UTC wall time without tzinfo; refuses a naive input (it would be a guess)."""
    if stamp.tzinfo is None:
        raise ValueError(f"economic_inputs: available_at {stamp} has no time zone")
    return stamp.astimezone(UTC).replace(tzinfo=None)
