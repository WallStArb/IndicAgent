#!/usr/bin/env python3
"""The one writer of `is_active`, `compute_eligible` and `compute_eligible_1d` on existing
`instruments` rows (todo 650); onboarding inserts a row with its first values.

Derives the flags from the latest `universe_membership` month-end, canonical bar currency and the
`bar_integrity` verdicts; the rule is `src/intelligence/instrument_flags.py`. Dry run by default, in a
read-only transaction: prints what membership asks for, what the gates let through and every
refusal. `--apply` writes only when nothing refuses, in one transaction that records the prior
values in `instrument_flag_change`. One refusal can be
waived: `--accept-month` names the latest built month-end when it is not the last completed one, and
is recorded with the change. Names on APR `alpha.universe.flags_excluded_names` are granted nothing.

A run refuses on a membership build that is not the last completed month-end or not whole, on a
target set whose bars are behind or holed since the month-end or whose verdicts are missing or
stale, on an unset APR key, and without a fresh `ops_massive_split_gap` file: `split_continuity` judges recorded splits only, so an unrecorded one
would pass the verdicts, and the names the file lists are held.

    python -m services.instrument_flags_writer [--split-gap CSV] [--activation-set tier_5m|members]
    python -m services.instrument_flags_writer --split-gap CSV [--accept-month YYYY-MM-DD] --apply
    python -m services.instrument_flags_writer --rollback RUN_ID [--apply]

Exit 0: done, or a dry run that could be applied; 1: refused or failed. A rollback restores
is_active too, the one case that clears it. Run by hand; no timer.
"""

from __future__ import annotations

import argparse
import csv
import sys
import uuid
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import astuple, dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import psycopg
import structlog

from scripts.ops.bars.ops_massive_split_gap import read_gap
from services.bar_hold import REASON_IDENTITY_DOUBT
from src.config.apr_read import read_apr
from src.config.instrument_onboarding import COMPUTE_TIMEFRAMES_APR_KEY, parse_compute_timeframes
from src.config.settings import Settings
from src.core.service_utils import setup_service_logging
from src.intelligence.bars.archive_end import read_archive_end_pin
from src.intelligence.bars.capture_freshness import completed_sessions
from src.intelligence.bars.sessions import nyse_sessions
from src.intelligence.bars.verdict_gate import REPORT_MAX_AGE_APR_KEY, fetch_verdict_scan
from src.intelligence.instrument_flags import (
    ActivationSet,
    FlagDecision,
    FlagState,
    changed,
    current_share_problems,
    gate_flags,
    in_activation_set,
    last_completed_month_end,
    membership_problems,
    missing_session_reasons,
    sessions_since,
    stale_reasons,
    target_flags,
    verdict_share_problems,
)
from src.intelligence.security_type import TYPE_RULE_ID
from src.intelligence.universe_membership import LEDGER_ROWS_SQL, RULE
from src.observability.metrics import JOB_COMPLETED_TOTAL, flush_and_shutdown_metrics

_JOB = "instrument-flags-writer"
_LOCK_KEY = 6500001  # advisory lock: one run at a time (the flags' one writer)
_logger = structlog.get_logger(__name__)

ACTIVATION_SET_KEY = "alpha.universe.flags_activation_set"
MIN_CURRENT_SHARE_KEY = "threshold.universe_flags.min_current_share"
EXCLUDED_NAMES_KEY = "alpha.universe.flags_excluded_names"
MAX_CLEARED_KEY = "threshold.universe_flags.max_cleared_names"
MAX_LAG_KEY = "threshold.bar_integrity.freshness_max_lag_sessions_1d"
_DEFAULTS: dict[str, Any] = {
    ACTIVATION_SET_KEY: ActivationSet.TIER_5M,
    MIN_CURRENT_SHARE_KEY: 0.95,
    MAX_CLEARED_KEY: 75,
}
_REQUIRED_KEYS = (MAX_LAG_KEY, REPORT_MAX_AGE_APR_KEY, COMPUTE_TIMEFRAMES_APR_KEY)

_CURRENT_SQL = """
SELECT symbol, coalesce(is_active, false), compute_eligible, compute_eligible_1d FROM instruments
"""
_MEMBERS_SQL = "SELECT symbol, tier_5m FROM universe_membership WHERE as_of = %s"
_N_MEMBERS_SQL = "SELECT n_members FROM universe_membership_build WHERE as_of = %s"
# names a build cannot judge: no security type (never eligible), a held 1d series, or an identity
# span too young for the history rule while canonical holds earlier bars (a restarted span: the build
# counts only in-span bars). The parameters are the type rule and the first in-span session that
# still gives a name enough history at the month-end.
_UNJUDGED_SQL = """
SELECT symbol FROM instruments i
WHERE NOT EXISTS (SELECT 1 FROM security_type t WHERE t.symbol = i.symbol AND t.rule_id = %s)
UNION
SELECT symbol FROM bar_hold_current WHERE timeframe = '1d'
UNION
SELECT s.symbol FROM (
    SELECT symbol, min(valid_from) AS first_day FROM ticker_event
    WHERE retired_at IS NULL GROUP BY symbol
) s
WHERE s.first_day > %s AND EXISTS (
    SELECT 1 FROM market_data_ohlcv_tradeable b
    WHERE b.symbol = s.symbol AND b.timeframe = '1d'
      AND b.timestamp < s.first_day::timestamp AT TIME ZONE 'UTC'
)
"""
# a name in identity doubt is granted nothing on any timeframe until the hold is released (R7)
_DOUBTED_SQL = "SELECT DISTINCT symbol FROM bar_hold_current WHERE reason = %s"
_LAST_BARS_SQL = """
SELECT s.symbol, t.tf, last.timestamp
FROM unnest(%s::text[]) AS s(symbol)
CROSS JOIN unnest(%s::text[]) AS t(tf)
CROSS JOIN LATERAL (
    SELECT b.timestamp FROM market_data_ohlcv_tradeable b
    WHERE b.symbol = s.symbol AND b.timeframe = t.tf
    ORDER BY b.timestamp DESC LIMIT 1
) last
"""
# (symbol, tf, session) of each asked session the name holds a bar in: one index probe each. A 1d bar
# is stamped 00:00 UTC of its session date, an intraday bar lies inside its New York day
# (`bar_session`). The last two bounds are constants so the planner excludes chunks; without them
# this ran for minutes.
_HELD_SESSIONS_SQL = """
SELECT s.symbol, t.tf, d.day
FROM unnest(%s::text[]) AS s(symbol)
CROSS JOIN unnest(%s::text[]) AS t(tf)
CROSS JOIN unnest(%s::date[]) AS d(day)
CROSS JOIN LATERAL (
    SELECT CASE t.tf WHEN '1d' THEN 'UTC' ELSE 'America/New_York' END AS zone
) z
WHERE EXISTS (
    SELECT 1 FROM market_data_ohlcv_tradeable b
    WHERE b.symbol = s.symbol AND b.timeframe = t.tf
      AND b.timestamp >= d.day::timestamp AT TIME ZONE z.zone
      AND b.timestamp < (d.day + 1)::timestamp AT TIME ZONE z.zone
      AND b.timestamp >= %s AND b.timestamp < %s
)
"""
_RECORD_SQL = """
INSERT INTO instrument_flag_change (
    run_id, symbol, membership_as_of, accepted_month, reason,
    old_is_active, old_compute_eligible, old_compute_eligible_1d,
    new_is_active, new_compute_eligible, new_compute_eligible_1d
) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
"""
_UPDATE_SQL = """
UPDATE instruments i
SET is_active = n.active, compute_eligible = n.compute, compute_eligible_1d = n.compute_1d,
    updated_at = now()
FROM unnest(%s::text[], %s::boolean[], %s::boolean[], %s::boolean[])
     AS n(symbol, active, compute, compute_1d)
WHERE i.symbol = n.symbol
"""
_RECORDED_SQL = """
SELECT symbol, old_is_active, old_compute_eligible, old_compute_eligible_1d,
       new_is_active, new_compute_eligible, new_compute_eligible_1d, membership_as_of, reason
FROM instrument_flag_change WHERE run_id = %s
"""

_ROLLBACK_PREFIX = "rollback of "

Changes = dict[str, tuple[FlagState, FlagState]]


@dataclass(frozen=True)
class Plan:
    as_of: date
    activation_set: ActivationSet
    asked: Changes  # what membership asks for, before the gates
    gated: FlagDecision
    changes: Changes  # what the gates let through
    refusals: list[str]
    unmapped_splits: int  # splits on tickers no span covers: no name can be held for them
    unjudged_kept: list[str]  # non-members whose flags stay because the build could not judge them


def load_current(conn: psycopg.Connection) -> dict[str, FlagState]:
    return {row[0]: FlagState(*row[1:]) for row in conn.execute(_CURRENT_SQL)}


def _load_params(conn: psycopg.Connection) -> tuple[dict[str, Any], list[str]]:
    with conn.cursor() as cur:
        apr = read_apr(cur, [*_DEFAULTS, EXCLUDED_NAMES_KEY, *_REQUIRED_KEYS])
    if missing := [key for key in _REQUIRED_KEYS if key not in apr]:
        raise RuntimeError(f"APR keys not set: {missing}")
    unset = [
        f"APR key {key} is not set (migrations 699 and 705)"
        for key in (*_DEFAULTS, EXCLUDED_NAMES_KEY)
        if key not in apr
    ]
    return _DEFAULTS | apr, unset


def _load_split_gap(
    path: Path | None, now: datetime, max_age: timedelta
) -> tuple[dict[str, list[str]], list[str], int]:
    """({symbol: hold reasons}, refusals, splits on tickers no span covers) from a gap file."""
    if path is None:
        return (
            {},
            ["no split gap file: run scripts.ops.bars.ops_massive_split_gap, then --split-gap"],
            0,
        )
    since, generated_at, unmapped, rows = read_gap(path)
    refusals = []
    if now - generated_at > max_age:
        refusals.append(f"split gap file {path} is stale: made {generated_at:%Y-%m-%d %H:%M}Z")
    if generated_at > now:
        refusals.append(f"split gap file {path} is from the future: {generated_at.isoformat()}")
    if since > (archive_end := read_archive_end_pin().archive_end):
        refusals.append(
            f"split gap file {path} starts {since}, after the archive end {archive_end}: "
            "splits between are not listed"
        )
    holds: dict[str, list[str]] = {}
    for row in rows:
        holds.setdefault(row["symbol"], []).append(f"1d:{row['status']} {row['execution_date']}")
    return holds, refusals, unmapped


def _exclusion_holds(
    names: list[str] | None, current: Mapping[str, FlagState]
) -> dict[str, list[str]]:
    """The hold of each excluded name. With the list unset every active name without the daily flag is
    held, so a missing key grants nothing the list would have refused."""
    if names is None:
        names = [s for s, f in current.items() if f.is_active and not f.compute_eligible_1d]
    if unknown := sorted(set(names) - set(current)):
        raise ValueError(f"{EXCLUDED_NAMES_KEY} names no instruments row: {unknown}")
    return {symbol: ["1d:excluded until the owner rules"] for symbol in names}


def _merged(symbols: Sequence[str], *sources: Mapping[str, Sequence[str]]) -> dict[str, list[str]]:
    merged = {s: [reason for source in sources for reason in source.get(s, ())] for s in symbols}
    return {s: reasons for s, reasons in merged.items() if reasons}


def build_plan(
    conn: psycopg.Connection,
    now: datetime,
    split_gap: Path | None,
    activation_set: ActivationSet | None = None,
    accept_month: date | None = None,
) -> Plan:
    """Read everything and derive the flags; writes nothing. `activation_set` None reads APR."""
    apr, refusals = _load_params(conn)
    chosen = activation_set or ActivationSet(apr[ACTIVATION_SET_KEY])
    timeframes = parse_compute_timeframes(apr[COMPUTE_TIMEFRAMES_APR_KEY])
    max_age_hours = float(apr[REPORT_MAX_AGE_APR_KEY])

    ledger = conn.execute(LEDGER_ROWS_SQL).fetchall()
    if not ledger:
        raise RuntimeError("universe_membership has no built month-end")
    as_of = ledger[-1][0]
    members = dict(conn.execute(_MEMBERS_SQL, (as_of,)).fetchall())
    n_members = conn.execute(_N_MEMBERS_SQL, (as_of,)).fetchall()[0][0]
    refusals += membership_problems(
        ledger, n_members, len(members), last_completed_month_end(now), accept_month
    )

    current = load_current(conn)
    history = RULE.min_history_sessions
    enough_from = list(nyse_sessions(as_of - timedelta(days=history * 2), as_of))[-history]
    unjudged = {row[0] for row in conn.execute(_UNJUDGED_SQL, (TYPE_RULE_ID, enough_from))}
    targets = target_flags(current, members, chosen, unjudged)
    unjudged_kept = sorted(
        s for s in unjudged - set(members) if s in current and any(astuple(current[s]))
    )
    daily = sorted(s for s in members if targets[s].is_active)
    compute = sorted(s for s in members if targets[s].compute_eligible)

    # each (names, timeframes) read once: compute names are daily names too, so 1d is theirs already
    feeds = ((daily, ["1d"]), (compute, [tf for tf in timeframes if tf != "1d"]))
    last_bar = {}
    for names, tfs in feeds:
        for symbol, tf, stamp in conn.execute(_LAST_BARS_SQL, (names, tfs)):
            last_bar[symbol, tf] = stamp
    sessions, max_lag = completed_sessions(now), int(apr[MAX_LAG_KEY])
    since_month_end = sessions_since(as_of, now)
    held_sessions: dict[tuple[str, str], list[date]] = {}
    if since_month_end:
        first = datetime.combine(since_month_end[0], datetime.min.time(), UTC)
        beyond = datetime.combine(since_month_end[-1] + timedelta(days=2), datetime.min.time(), UTC)
        for names, tfs in feeds:
            for symbol, tf, day in conn.execute(
                _HELD_SESSIONS_SQL, (names, tfs, since_month_end, first, beyond)
            ):
                held_sessions.setdefault((symbol, tf), []).append(day)
    stale_1d, stale_compute = (
        _merged(
            names,
            stale_reasons(last_bar, names, tfs, sessions, max_lag),
            missing_session_reasons(held_sessions, names, tfs, since_month_end),
        )
        for names, tfs in ((daily, ["1d"]), (compute, timeframes))
    )
    # The feed is judged on the names membership activates; a name already active outside that set
    # is judged by its own gate.
    activated = [s for s in daily if in_activation_set(members[s], chosen)]
    share_targets = {"1d": activated} | {tf: compute for tf in timeframes if tf != "1d"}
    min_share = float(apr[MIN_CURRENT_SHARE_KEY])
    refusals += current_share_problems(
        share_targets, _merged(daily, stale_1d, stale_compute), min_share
    )

    splits, problems, unmapped = _load_split_gap(split_gap, now, timedelta(hours=max_age_hours))
    refusals += problems
    excluded = _exclusion_holds(apr.get(EXCLUDED_NAMES_KEY), current)
    verdicts_1d = fetch_verdict_scan(conn, daily, ["1d"], max_age_hours, now=now).failures
    verdicts = fetch_verdict_scan(conn, compute, timeframes, max_age_hours, now=now).failures
    refusals += verdict_share_problems(
        share_targets, _merged(daily, verdicts_1d, verdicts), min_share
    )
    doubted = {
        row[0]: [REASON_IDENTITY_DOUBT]
        for row in conn.execute(_DOUBTED_SQL, (REASON_IDENTITY_DOUBT,))
    }
    gated = gate_flags(
        current,
        targets,
        _merged(daily, excluded, doubted, stale_1d, splits, verdicts_1d),
        _merged(compute, excluded, doubted, stale_compute, splits, verdicts),
    )
    changes = changed(current, gated.desired)
    cleared = [s for s, change in changes.items() if any(m.startswith("-") for m in _moves(change))]
    if len(cleared) > (limit := int(apr[MAX_CLEARED_KEY])):
        refusals.append(
            f"{len(cleared)} names would lose a flag, more than {limit} ({MAX_CLEARED_KEY}): "
            "check the membership build before raising it"
        )
    return Plan(
        as_of,
        chosen,
        changed(current, targets),
        gated,
        changes,
        refusals,
        unmapped,
        unjudged_kept,
    )


def write_changes(
    conn: psycopg.Connection,
    changes: Changes,
    as_of: date,
    reason: str,
    accepted_month: date | None = None,
) -> uuid.UUID:
    """Record the prior values and move the flags, in the caller's transaction."""
    run_id = uuid.uuid4()
    rows = [
        (s, f.is_active, f.compute_eligible, f.compute_eligible_1d) for s, (_, f) in changes.items()
    ]
    with conn.cursor() as cur:
        cur.executemany(
            _RECORD_SQL,
            [
                (
                    run_id,
                    new[0],
                    as_of,
                    accepted_month,
                    str(reason),
                    old.is_active,
                    old.compute_eligible,
                )
                + (old.compute_eligible_1d, *new[1:])
                for new, (old, _) in zip(rows, changes.values(), strict=True)
            ],
        )
        cur.execute(_UPDATE_SQL, [list(column) for column in zip(*rows, strict=True)] or [[]] * 4)
        if cur.rowcount != len(changes):
            raise RuntimeError(f"updated {cur.rowcount} instruments rows, expected {len(changes)}")
    stored = load_current(conn)
    if wrong := [s for s, (_, new) in changes.items() if stored[s] != new]:
        raise RuntimeError(f"stored flags differ from the plan for {wrong[:10]}")
    return run_id


def recorded_as_of(conn: psycopg.Connection, run_id: uuid.UUID) -> date:
    row = conn.execute(_RECORDED_SQL + " LIMIT 1", (run_id,)).fetchone()
    if row is None:
        raise RuntimeError(f"no recorded change for run {run_id}")
    return row[7]


def rollback_reason(run_id: uuid.UUID) -> str:
    return f"{_ROLLBACK_PREFIX}{run_id}"


def rollback_changes(conn: psycopg.Connection, run_id: uuid.UUID) -> Changes:
    """The changes that undo a run. Raises when a flag it set has moved since, and on a rollback
    run: undoing one would grant again with no gate."""
    recorded = conn.execute(_RECORDED_SQL, (run_id,)).fetchall()
    if not recorded:
        raise RuntimeError(f"no recorded change for run {run_id}")
    if recorded[0][8].startswith(_ROLLBACK_PREFIX):
        raise RuntimeError(f"run {run_id} is itself a rollback: apply a new run instead")
    current = load_current(conn)
    undo = {}
    for row in recorded:
        old, new = FlagState(*row[1:4]), FlagState(*row[4:7])
        undo[row[0]] = (new, old)
    if moved := sorted(s for s, (now_set, _) in undo.items() if current[s] != now_set):
        raise RuntimeError(f"{len(moved)} names changed after run {run_id}: {moved[:10]}")
    return undo


def _moves(change: tuple[FlagState, FlagState]) -> list[str]:
    """`+flag` for each flag a change sets, `-flag` for each it clears."""
    old, new = change
    return [
        ("+" if getattr(new, name) else "-") + name
        for name in FlagState.__dataclass_fields__
        if getattr(old, name) != getattr(new, name)
    ]


def diff_counts(changes: Changes) -> dict[str, int]:
    """Names per flag set or cleared."""
    return dict(sorted(Counter(m for change in changes.values() for m in _moves(change)).items()))


def write_names(plan: Plan, path: Path) -> None:
    """Every name that membership asks to move or whose gate fails, with the reasons, as CSV."""
    gated = plan.gated
    with path.open("w", newline="") as handle:
        out = csv.writer(handle)
        out.writerow(("symbol", "asked", "granted", "held", "kept_unready"))
        for symbol in sorted(plan.asked.keys() | gated.held.keys() | gated.kept_unready.keys()):
            moves = (
                " ".join(_moves(changes[symbol])) if symbol in changes else ""
                for changes in (plan.asked, plan.changes)
            )
            reasons = ("; ".join(r.get(symbol, ())) for r in (gated.held, gated.kept_unready))
            out.writerow((symbol, *moves, *reasons))


def _reason_counts(reasons: Mapping[str, Sequence[str]]) -> dict[str, int]:
    """Names per failing check (`tf:check`), each name once per check."""
    return dict(
        sorted(Counter(k for r in reasons.values() for k in {x.split(" ")[0] for x in r}).items())
    )


def _report(plan: Plan) -> None:
    print(f"membership {plan.as_of}, activation set {plan.activation_set}")
    print(f"membership asks: {len(plan.asked)} rows {diff_counts(plan.asked)}")
    print(f"gates let through: {len(plan.changes)} rows {diff_counts(plan.changes)}")
    for flag in ("-compute_eligible", "-compute_eligible_1d"):
        print(f"{flag}: {[s for s, change in plan.changes.items() if flag in _moves(change)]}")
    print(f"held: {len(plan.gated.held)} names {_reason_counts(plan.gated.held)}")
    print(
        f"kept although a gate fails: {len(plan.gated.kept_unready)} names "
        f"{_reason_counts(plan.gated.kept_unready)}"
    )
    print(f"splits on tickers no span covers: {plan.unmapped_splits}")
    print(
        f"non-members keeping their flags, unjudged by the build: {len(plan.unjudged_kept)} "
        f"{plan.unjudged_kept}"
    )
    for refusal in plan.refusals:
        print(f"REFUSED: {refusal}")


def _run(conn: psycopg.Connection, args: argparse.Namespace) -> int:
    if (
        args.apply
        and not conn.execute("SELECT pg_try_advisory_xact_lock(%s)", (_LOCK_KEY,)).fetchall()[0][0]
    ):
        raise RuntimeError("another instrument flags run holds the lock")
    if args.rollback:
        as_of = recorded_as_of(conn, args.rollback)
        changes, reason = rollback_changes(conn, args.rollback), rollback_reason(args.rollback)
        print(f"{reason}: {len(changes)} rows {diff_counts(changes)}")
    else:
        plan = build_plan(
            conn, datetime.now(UTC), args.split_gap, args.activation_set, args.accept_month
        )
        _report(plan)
        if args.names_out:
            write_names(plan, args.names_out)
        if plan.refusals:
            return 1
        as_of, changes, reason = plan.as_of, plan.changes, str(plan.activation_set)
    if not args.apply:
        print("dry run: nothing written")
    elif not changes:
        print("nothing to change")
    else:
        run_id = write_changes(conn, changes, as_of, reason, args.accept_month)
        conn.commit()
        print(f"applied run {run_id}: {len(changes)} rows")
        _logger.info(
            "instrument_flags_writer.applied",
            run_id=str(run_id),
            reason=reason,
            accepted_month=str(args.accept_month),
            membership_as_of=str(as_of),
            counts=diff_counts(changes),
        )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--apply", action="store_true", help="write (default: read-only dry run)")
    parser.add_argument("--split-gap", type=Path, help="a fresh ops_massive_split_gap CSV")
    parser.add_argument("--names-out", type=Path, help="write every moved or held name as CSV")
    parser.add_argument(
        "--activation-set", type=ActivationSet, choices=list(ActivationSet), help="dry run only"
    )
    parser.add_argument(
        "--accept-month",
        type=date.fromisoformat,
        metavar="YYYY-MM-DD",
        help="waive only the staleness of this month-end, the latest built; recorded",
    )
    parser.add_argument("--rollback", type=uuid.UUID, metavar="RUN_ID")
    args = parser.parse_args(argv)
    if args.apply and args.activation_set:
        parser.error(
            f"--activation-set is a dry-run comparison; --apply reads {ACTIVATION_SET_KEY}"
        )

    if args.rollback and args.accept_month:
        parser.error("--accept-month does not apply to a rollback, which reads no membership")

    status = "failure"
    try:
        with psycopg.connect(Settings().database_url) as conn:
            conn.isolation_level = psycopg.IsolationLevel.REPEATABLE_READ
            conn.read_only = not args.apply
            code = _run(conn, args)
        status = "refused" if code else "success"
        return code
    except Exception as error:
        _logger.error("instrument_flags_writer.failed", error=str(error))
        print(f"FAILED: {error}", file=sys.stderr)
        return 1
    finally:
        JOB_COMPLETED_TOTAL.add(1, {"job": _JOB, "status": status})
        flush_and_shutdown_metrics()


if __name__ == "__main__":
    from src.observability.otel import OTelInitError, init_otel_providers

    setup_service_logging("logs/instrument_flags_writer.log")
    try:
        init_otel_providers(_JOB)
    except OTelInitError as error:
        print(f"[warn] OTel init failed, metrics disabled: {error}")
    sys.exit(main())
