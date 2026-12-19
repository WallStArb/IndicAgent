"""Landing steps of the Alpaca sip_raw kind (todo 770; design logs/lead/770-alpaca-raw-kind-design-1217.md).

Two writers, each one transaction per name, dry run by default (the transaction rolls back after the
re-selection result is printed; --apply commits). Witnesses and evidence are arguments, never fetched.

split: records ex_date on a market split row and keeps the sip_rth route of its event from dividing
the series a second time. In order: the NULL served_at guard (split_rescale.refuse_unserved_rows),
a superseding market row carrying ex_date (corporate_action is append-only; the row keeps the old
row's recorded_at, as the todo 646 corrections do, so a horizon between the two sees one row), then
the 5m re-selection of the name and, after the commit, the 1d re-derive of the name (a subprocess of
services.bar_derivation --stage daily, with --apply only when this call has it). The alpaca/sip_rth
route row of the event stays live for the 1d reader; the 5m readers leave it out once an ex_dated row
covers the event (split_rescale.split_inputs_5m). A row whose effective_date is not the session before its ex_date is refused unless the
same call corrects it (design D, --corrected-effective-date).

cutover: appends a bar_kind_cutover row (design A, I) and re-selects the series. Refused unless every
NYSE session from from_session on holds sip_raw rows covering every slot sip_rth holds, so no session is
partly in each kind and none loses a slot (there is no fallback between the kinds). `--revert` appends
the superseding row with no from_session; it is refused unless sip_rth covers every regular-hours slot of
every sip_raw session since the cutover, and it should not run during the nightly capture window
(04:40Z), which can add a sip_raw session between the check and the commit.

Usage:
    ops_sip_raw_landing.py split --symbol S --effective-date D --ex-date X --witness TEXT
        [--corrected-effective-date D2] [--apply]
    ops_sip_raw_landing.py cutover --symbol S --timeframe 5m (--from-session D | --revert)
        --evidence-json '{...}' [--apply]

Watch at the first 1d cutover (lead ruling 2026-12-17): derive_daily's sip_raw basis-change raise reuses
the fallback basis tolerance (APR threshold.bar_integrity.fallback_basis_tolerance_bp), so a vendor re-serve that
moves one session's close past it stops that name's 1d derivation loudly. Check the first cut-over names'
derivation after each nightly before widening the cutover.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import Any

import psycopg

_PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from services.bar_selection import (  # noqa: E402
    DIRECT_TIMEFRAMES,
    SelectionResult,
    lock_selections,
    select_and_write,
)
from services.ohlcv_ingress_contract import read_raw_params  # noqa: E402
from src.config.apr_read import read_apr_value  # noqa: E402
from src.config.settings import Settings  # noqa: E402
from src.intelligence.bars.selection import SESSION_TZ, Candidate, CutoverRow  # noqa: E402
from src.intelligence.bars.sessions import nyse_sessions  # noqa: E402
from src.intelligence.bars.split_rescale import (  # noqa: E402
    SplitRow,
    refuse_unserved_rows,
    split_row,
)
from src.intelligence.bars.vendor_kind import (  # noqa: E402
    KIND_ALPACA_RAW,
    KIND_ALPACA_RTH,
    VENDOR_ALPACA,
)

_WRITER_ROLE = "bar_derivation_writer"
_ROUTE_WINDOW_KEY = "infra.bars.split_event_route_window_sessions"
_SPLIT_TIMEFRAME = "5m"  # the ex_date rule is 5m selection only (design K)
# No upper bound of a re-selection; a calendar bound, not a threshold.
_OPEN_END = datetime(2100, 1, 1, tzinfo=UTC)
_SESSION_LOOKBACK = timedelta(days=14)  # enough calendar days to span the session before a date

_SPLIT_ROWS_SQL = (
    "SELECT action_id::text, action_type, effective_date, factor, inferred_by, "
    "detail ? 'rows_file', detail -> 'unadjusted_routes', ex_date, recorded_at, "
    "evidence_request_ids, detail FROM corporate_action_current "
    "WHERE symbol = %s AND action_type IN ('split', 'reverse_split')"
)
_UNSERVED_SQL = (
    'SELECT "timestamp", symbol, timeframe, vendor, kind, open, high, low, close, volume, '
    "served_at FROM ohlcv_raw WHERE symbol = %s AND timeframe = %s AND vendor = %s "
    'AND kind = %s AND served_at IS NULL AND "timestamp" < %s'
)
_INSERT_ACTION_SQL = (
    "INSERT INTO corporate_action (symbol, action_type, effective_date, factor, inferred_by, "
    "evidence_request_ids, detail, recorded_at, supersedes, ex_date) "
    "VALUES (%s, %s, %s, %s, %s, %s::uuid[], %s::jsonb, %s, %s::uuid, %s)"
)
_FIRST_RAW_SQL = (
    'SELECT min("timestamp") FROM ohlcv_raw WHERE symbol = %s AND timeframe = %s '
    "AND vendor = %s AND kind IN (%s, %s)"
)
_CUTOVER_ROWS_SQL = (
    "SELECT cutover_id::text, symbol, timeframe, from_session, recorded_at, supersedes::text "
    "FROM bar_kind_cutover WHERE symbol = %s AND timeframe = %s"
)
_COVERAGE_SQL = (
    "SELECT (\"timestamp\" AT TIME ZONE 'America/New_York')::date, kind, "
    'array_agg(DISTINCT "timestamp") FROM ohlcv_raw WHERE symbol = %s AND timeframe = %s '
    'AND vendor = %s AND kind IN (%s, %s) AND "timestamp" >= %s '
    "AND NOT EXISTS (SELECT 1 FROM ohlcv_request q WHERE q.request_id = ohlcv_raw.request_id "
    "AND q.caller LIKE 'test-%%') GROUP BY 1, 2"
)
_INSERT_CUTOVER_SQL = (
    "INSERT INTO bar_kind_cutover (symbol, timeframe, from_session, supersedes, evidence) "
    "VALUES (%s, %s, %s, %s::uuid, %s::jsonb)"
)

_SERVE_DATED = (VENDOR_ALPACA, KIND_ALPACA_RTH)


@dataclass(frozen=True)
class _ActionRow:
    action_id: str
    action_type: str
    split: SplitRow
    recorded_at: datetime
    evidence_request_ids: list[Any]
    detail: dict[str, Any]
    inferred_by: str
    factor: float


@dataclass(frozen=True)
class Landing:
    """What a landing step did, or in a dry run would do."""

    symbol: str
    applied: bool
    inserted: tuple[str, ...]  # one line per row appended
    selection: SelectionResult | None
    daily_exit: int = 0  # the 1d re-derive's exit code (split landings)

    def describe(self) -> str:
        mode = "applied" if self.applied else "dry run, rolled back"
        return f"{self.symbol}: {mode}; {len(self.inserted)} row(s); {self.selection}; 1d exit {self.daily_exit}"


def _midnight_after(day: date) -> datetime:
    return datetime.combine(day + timedelta(days=1), time.min, SESSION_TZ)


_DAILY_TIMEFRAME = "1d"


def session_before(ex_date: date) -> date:
    """The NYSE session before `ex_date`, itself required to be a session."""
    days = sorted(nyse_sessions(ex_date - _SESSION_LOOKBACK, ex_date))
    if len(days) < 2 or days[-1] != ex_date:
        raise ValueError(f"ex_date {ex_date} is not an NYSE session")
    return days[-2]


def rederive_daily_command(symbol: str, *, apply: bool) -> list[str]:
    """The 1d re-derive of one name: the daily stage, written only when the landing is."""
    command = [
        sys.executable,
        "-m",
        "services.bar_derivation",
        "--stage",
        "daily",
        "--symbols",
        symbol,
    ]
    return [*command, "--apply"] if apply else command


def _read_actions(cur: Any, symbol: str) -> list[_ActionRow]:
    cur.execute(_SPLIT_ROWS_SQL, (symbol,))
    out = []
    for aid, kind, eff, factor, by, rows_file, routes, ex, rec, ev, detail in cur.fetchall():
        out.append(
            _ActionRow(
                aid,
                kind,
                split_row(eff, factor, rec, by, rows_file, routes, ex),
                rec,
                list(ev or []),
                dict(detail or {}),
                by,
                factor,
            )
        )
    return out


def _insert_action(
    cur: Any, symbol: str, row: _ActionRow, *, action_type: str, effective_date: date,
    inferred_by: str, detail: Mapping[str, Any], recorded_at: datetime | None,
    ex_date: date | None,
) -> None:  # fmt: skip
    cur.execute(
        _INSERT_ACTION_SQL,
        (
            symbol,
            action_type,
            effective_date,
            row.factor,
            inferred_by,
            row.evidence_request_ids,
            json.dumps(dict(detail), sort_keys=True, default=str),
            recorded_at or datetime.now(UTC),
            row.action_id,
            ex_date,
        ),
    )


def _reselect(conn: Any, cur: Any, symbol: str, timeframe: str, start: datetime) -> SelectionResult:
    cur.execute("RESET ROLE")
    params = read_raw_params(cur)
    result = select_and_write(
        conn,
        symbols=[symbol],
        timeframe=timeframe,
        start=start,
        end=_OPEN_END,
        policy_rows=None,
        kind_order=params.kind_order,
        batch_rows=params.write.batch_rows,
    )
    print(f"{symbol} {timeframe} re-selection: {result}", flush=True)
    return result


def _first_raw(cur: Any, symbol: str, timeframe: str) -> datetime:
    cur.execute(
        _FIRST_RAW_SQL, (symbol, timeframe, VENDOR_ALPACA, KIND_ALPACA_RTH, KIND_ALPACA_RAW)
    )
    found = cur.fetchone()
    if not found or found[0] is None:
        raise ValueError(f"{symbol} {timeframe}: no alpaca rows to re-select")
    return found[0]


def land_split_ex_date(
    conn: Any,
    *,
    symbol: str,
    effective_date: date,
    ex_date: date,
    witness: str,
    corrected_effective_date: date | None = None,
    apply: bool = False,
) -> Landing:
    """Record `ex_date` (witnessed by `witness`) on `symbol`'s market split row effective
    `effective_date`, in one transaction (module docstring). Rolled back unless `apply`."""
    if not witness.strip():
        raise ValueError("an ex_date needs its witness")
    inserted: list[str] = []
    with conn.transaction(force_rollback=not apply):
        cur = conn.cursor()
        lock_selections(cur, [symbol], _SPLIT_TIMEFRAME)
        actions = _read_actions(cur, symbol)
        targets = [
            a for a in actions if a.split.market_fact and a.split.effective_date == effective_date
        ]
        if len(targets) != 1:
            raise ValueError(
                f"{symbol}: {len(targets)} market split rows effective {effective_date}, not 1"
            )
        target = targets[0]
        if target.split.ex_date is not None:
            raise ValueError(
                f"{symbol} {effective_date}: ex_date {target.split.ex_date} is already recorded"
            )
        # design D: the row's date is the session before the ex-date, or this call corrects it
        expected = session_before(ex_date)
        new_effective = effective_date
        if effective_date != expected:
            if corrected_effective_date != expected:
                raise ValueError(
                    f"{symbol}: effective {effective_date} is not the session before ex_date "
                    f"{ex_date} ({expected}); correct it in this call with "
                    "--corrected-effective-date"
                )
            new_effective = expected
        elif corrected_effective_date is not None:
            raise ValueError(f"{symbol}: effective {effective_date} is already {expected}")
        if new_effective != effective_date and any(
            a.split.market_fact and a.split.effective_date == new_effective for a in actions
        ):
            raise ValueError(f"{symbol}: a market split row is already effective {new_effective}")
        # the NULL served_at guard, over every sip_rth 5m row the split would cover
        guard_end = _midnight_after(max(effective_date, new_effective))
        cur.execute(_UNSERVED_SQL, (symbol, _SPLIT_TIMEFRAME, *_SERVE_DATED, guard_end))
        refuse_unserved_rows([Candidate(*r) for r in cur.fetchall()], new_effective, ex_date)
        # the 5m readers need the route window to tell the event's route row apart; absent is an error
        try:
            read_apr_value(cur, _ROUTE_WINDOW_KEY)
        except KeyError:
            raise ValueError(
                f"APR key {_ROUTE_WINDOW_KEY} is not set; an ex_date cannot land"
            ) from None
        cur.execute(f"SET LOCAL ROLE {_WRITER_ROLE}")
        provenance = {"todo": 770, "ex_date": str(ex_date), "ex_date_witness": witness}
        detail = {**target.detail, **provenance}
        if new_effective != effective_date:
            detail["corrects"] = {
                "action_id": target.action_id,
                "effective_date": str(effective_date),
            }
        _insert_action(
            cur, symbol, target, action_type=target.action_type, effective_date=new_effective,
            inferred_by=target.inferred_by, detail=detail, recorded_at=target.recorded_at,
            ex_date=ex_date,
        )  # fmt: skip
        inserted.append(
            f"split {symbol} effective {new_effective} ex_date {ex_date} supersedes {target.action_id}"
        )
        result = _reselect(
            conn, cur, symbol, _SPLIT_TIMEFRAME, _first_raw(cur, symbol, _SPLIT_TIMEFRAME)
        )
    for line in inserted:
        print(("applied: " if apply else "dry run, rolled back: ") + line, flush=True)
    command = rederive_daily_command(symbol, apply=apply)
    daily_exit = subprocess.run(command, cwd=_PROJECT_ROOT, check=False).returncode
    print(f"1d re-derive {' '.join(command[2:])}: exit {daily_exit}", flush=True)
    return Landing(symbol, apply, tuple(inserted), result, daily_exit)


def _per_session(rows: Iterable[Any]) -> dict[date, dict[str, set[datetime]]]:
    """{session: {kind: slot timestamps}} from `_COVERAGE_SQL` rows."""
    per_session: dict[date, dict[str, set[datetime]]] = defaultdict(dict)
    for day, kind, slots in rows:
        per_session[day][kind] = set(slots)
    return per_session


def check_revert_coverage(
    per_session: Mapping[date, Mapping[str, set[datetime]]],
    from_session: date,
    symbol: str,
    timeframe: str,
) -> None:
    """Refuse a revert that would leave a session empty or short of a slot. After a revert selection reads sip_rth
    alone, with no fallback between the kinds, so every session from the cutover's `from_session`
    that holds sip_raw must hold sip_rth for every regular-hours slot sip_raw holds (a session
    with 1d: any sip_rth row). The nightly writes only sip_raw for a cut-over name, so a revert
    after some nights would otherwise drop those sessions from canonical without an error.
    Sessions with no sip_raw are not judged."""
    raw_days = sorted(
        day
        for day, kinds in per_session.items()
        if day >= from_session and kinds.get(KIND_ALPACA_RAW)
    )
    if not raw_days:
        return
    if timeframe == _DAILY_TIMEFRAME:
        short = [day for day in raw_days if not per_session[day].get(KIND_ALPACA_RTH)]
    else:
        bounds = nyse_sessions(from_session, raw_days[-1])
        short = []
        for day in raw_days:
            if day not in bounds:
                continue
            opens, closes = bounds[day]
            raw = {t for t in per_session[day][KIND_ALPACA_RAW] if opens <= t < closes}
            rth = {t for t in per_session[day].get(KIND_ALPACA_RTH, ()) if opens <= t < closes}
            if not raw <= rth:
                short.append(day)
    if short:
        raise ValueError(
            f"{symbol} {timeframe}: a revert would leave sessions short of sip_rth "
            f"{[str(d) for d in short]}; selection reads sip_rth alone after it, so backfill "
            "them as split first"
        )


def check_coverage(
    per_session: Mapping[date, Mapping[str, set[datetime]]],
    from_session: date,
    symbol: str,
    timeframe: str,
) -> None:
    """Refuse a from_session that leaves a session partly in each kind or short of a slot. Per NYSE
    session from `from_session` to the last session holding either kind, the sip_raw slots inside the
    session bounds must be present and cover every sip_rth slot (a subset test, not a count: extended-
    hours raw bars never stand in for a missing regular-hours slot). `per_session` is
    {session: {kind: slot timestamps}}."""
    if not any(slots.get(KIND_ALPACA_RAW) for slots in per_session.values()):
        raise ValueError(f"{symbol} {timeframe}: no sip_raw rows from {from_session} on")
    bounds = nyse_sessions(from_session, max(per_session))
    if from_session not in bounds:
        raise ValueError(f"{symbol}: from_session {from_session} is not an NYSE session")
    missing, short = [], []
    for day in sorted(bounds):
        opens, closes = bounds[day]
        kinds = per_session.get(day, {})
        raw = {t for t in kinds.get(KIND_ALPACA_RAW, ()) if opens <= t < closes}
        if not raw:
            missing.append(day)
        elif not {t for t in kinds.get(KIND_ALPACA_RTH, ()) if opens <= t < closes} <= raw:
            short.append(day)
    if missing or short:
        raise ValueError(
            f"{symbol} {timeframe}: from_session {from_session} would leave sessions without "
            f"regular-hours sip_raw {[str(d) for d in missing]} or short of sip_rth's slots "
            f"{[str(d) for d in short]}; a session is whole in one kind"
        )


def audit_split_effective_dates(
    actions: Iterable[_ActionRow], series_start: date, symbol: str
) -> None:
    """Design D: before a cutover, every market split row inside the series must carry an ex_date
    and an effective_date that is the session before it (Alpaca's re-serve flip is not that date).
    Refuses and tells the operator to run the split landing first."""
    bad = []
    for action in actions:
        row = action.split
        if not row.market_fact or row.effective_date < series_start:
            continue
        if row.ex_date is None or row.effective_date != session_before(row.ex_date):
            bad.append(f"{row.effective_date} (ex_date {row.ex_date})")
    if bad:
        raise ValueError(
            f"{symbol}: market split row(s) {', '.join(bad)} lack an ex_date or an effective_date "
            "equal to the session before it; run the split landing (land_split_ex_date) first"
        )


def check_coverage_1d(
    per_session: Mapping[date, Mapping[str, set[datetime]]], from_session: date, symbol: str
) -> None:
    """The 1d coverage check: every sip_rth 1d session from `from_session` on has a sip_raw row (a
    session is whole in one kind), and at least one sip_raw row exists."""
    if not any(slots.get(KIND_ALPACA_RAW) for slots in per_session.values()):
        raise ValueError(f"{symbol} 1d: no sip_raw rows from {from_session} on")
    missing = sorted(
        d
        for d, kinds in per_session.items()
        if d >= from_session and kinds.get(KIND_ALPACA_RTH) and not kinds.get(KIND_ALPACA_RAW)
    )
    if missing:
        raise ValueError(
            f"{symbol} 1d: from_session {from_session} would leave sip_rth sessions without a "
            f"sip_raw row {[str(d) for d in missing]}; a session is whole in one kind"
        )


def land_cutover(
    conn: Any,
    *,
    symbol: str,
    timeframe: str,
    from_session: date | None,
    evidence: Mapping[str, Any],
    apply: bool = False,
) -> Landing:
    """Append the bar_kind_cutover row of the series (`from_session` None: revert the live one) and
    re-select it, in one transaction. Rolled back unless `apply`."""
    if timeframe not in DIRECT_TIMEFRAMES and timeframe != _DAILY_TIMEFRAME:
        raise ValueError(f"{timeframe!r}: only direct timeframes and 1d are cut over here")
    if not evidence:
        raise ValueError("a cutover needs its evidence")
    if timeframe == _DAILY_TIMEFRAME and not apply:
        # the 1d re-derive reads the committed cutover; a rolled-back dry run would report zero changes
        raise ValueError(
            "a 1d cutover cannot be dry-run: the re-derive reads the committed record; use --apply"
        )
    with conn.transaction(force_rollback=not apply):
        cur = conn.cursor()
        lock_selections(cur, [symbol], timeframe)
        if from_session is not None:
            audit_split_effective_dates(
                _read_actions(cur, symbol), _first_raw(cur, symbol, timeframe).date(), symbol
            )
        cur.execute(_CUTOVER_ROWS_SQL, (symbol, timeframe))
        rows = [CutoverRow(*r) for r in cur.fetchall()]
        superseded = {r.supersedes for r in rows if r.supersedes}
        live = [r for r in rows if r.cutover_id not in superseded and r.from_session is not None]
        if len(live) > 1:
            raise ValueError(f"{symbol} {timeframe}: {len(live)} cutover rows in force")
        current = live[0] if live else None
        if from_session is None:
            if current is None:
                raise ValueError(f"{symbol} {timeframe}: no cutover to revert")
            reselect_from = current.from_session
            cur.execute(
                _COVERAGE_SQL,
                (symbol, timeframe, VENDOR_ALPACA, KIND_ALPACA_RTH, KIND_ALPACA_RAW,
                 datetime.combine(current.from_session, time.min, SESSION_TZ)),
            )  # fmt: skip
            check_revert_coverage(
                _per_session(cur.fetchall()), current.from_session, symbol, timeframe
            )
        else:
            if current is not None and current.from_session == from_session:
                raise ValueError(
                    f"{symbol} {timeframe}: cutover from {from_session} is already in force"
                )
            cur.execute(
                _COVERAGE_SQL,
                (symbol, timeframe, VENDOR_ALPACA, KIND_ALPACA_RTH, KIND_ALPACA_RAW,
                 datetime.combine(from_session, time.min, SESSION_TZ)),
            )  # fmt: skip
            per_session = _per_session(cur.fetchall())
            if timeframe == _DAILY_TIMEFRAME:
                check_coverage_1d(per_session, from_session, symbol)
            else:
                check_coverage(per_session, from_session, symbol, timeframe)
            reselect_from = (
                min(from_session, current.from_session)
                if current and current.from_session
                else from_session
            )
        cur.execute(f"SET LOCAL ROLE {_WRITER_ROLE}")
        cur.execute(
            _INSERT_CUTOVER_SQL,
            (symbol, timeframe, from_session, current.cutover_id if current else None,
             json.dumps(dict(evidence), sort_keys=True, default=str)),
        )  # fmt: skip
        line = f"cutover {symbol} {timeframe} from {from_session} supersedes {current.cutover_id if current else None}"
        assert reselect_from is not None
        result = (
            None
            if timeframe == _DAILY_TIMEFRAME  # the daily rule re-derives after the commit
            else _reselect(
                conn, cur, symbol, timeframe, datetime.combine(reselect_from, time.min, SESSION_TZ)
            )
        )
    print(("applied: " if apply else "dry run, rolled back: ") + line, flush=True)
    daily_exit = 0
    if timeframe == _DAILY_TIMEFRAME and apply:
        command = rederive_daily_command(symbol, apply=apply)
        daily_exit = subprocess.run(command, cwd=_PROJECT_ROOT, check=False).returncode
        print(f"1d re-derive {' '.join(command[2:])}: exit {daily_exit}", flush=True)
    return Landing(symbol, apply, (line,), result, daily_exit)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="step", required=True)
    split = sub.add_parser("split")
    split.add_argument("--symbol", required=True)
    split.add_argument("--effective-date", type=date.fromisoformat, required=True)
    split.add_argument("--ex-date", type=date.fromisoformat, required=True)
    split.add_argument("--witness", required=True)
    split.add_argument("--corrected-effective-date", type=date.fromisoformat, default=None)
    cut = sub.add_parser("cutover")
    cut.add_argument("--symbol", required=True)
    cut.add_argument("--timeframe", required=True)
    group = cut.add_mutually_exclusive_group(required=True)
    group.add_argument("--from-session", type=date.fromisoformat)
    group.add_argument("--revert", action="store_true")
    cut.add_argument("--evidence-json", required=True)
    for p in (split, cut):
        p.add_argument("--apply", action="store_true", help="commit; the default is a dry run")
    args = parser.parse_args(argv)
    dsn = Settings().database_url.replace("postgresql+asyncpg://", "postgresql://")
    with psycopg.connect(dsn) as conn:
        if args.step == "split":
            landing = land_split_ex_date(
                conn, symbol=args.symbol, effective_date=args.effective_date,
                ex_date=args.ex_date, witness=args.witness,
                corrected_effective_date=args.corrected_effective_date, apply=args.apply,
            )  # fmt: skip
        else:
            landing = land_cutover(
                conn, symbol=args.symbol, timeframe=args.timeframe, from_session=args.from_session,
                evidence=json.loads(args.evidence_json), apply=args.apply,
            )  # fmt: skip
    print(landing.describe())
    return landing.daily_exit


if __name__ == "__main__":
    sys.exit(main())
