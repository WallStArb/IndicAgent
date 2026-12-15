"""Record the vendor splits canonical 1d still carries, and check none is left (todo 781).

Attribution (ticker_event span, never label) and matching are ops_massive_split_audit's; the
row writer is ops_split_calendar_audit --apply-massive. This script only chooses the rows: a
member name's Massive split with no corporate_action row near it, whose level step canonical
shows at the execution date. A recorded split whose step canonical still shows (not yet
re-derived, or recorded wrongly) fails the check too and is never proposed. A confirmed step at a
recognised ratio is proposed; an odd ratio or a near miss only when split_gap_witnessed.csv names it
(the Yahoo split calendar; a step alone cannot tell a split from a distribution). A named split
also counts as visible when a large split-day move hides it, so long as the step sits nearer the
factor than no change, and a witnessed split
inside a hole in the name's own history is judged whatever the bar gap. Distributions go to the spin-off list, the rest to
split_gap_dispositions.csv with a class in `reason`. A reverse split within
reverse_residual_ratio of its factor needs neither: tape and vendor witness it. Splits executing on or after alpha.validation.oos_start are counted
and never read.

Default: dry run, SELECT only (the writer's row checks and existing-row guard), printing every
row it would insert and writing them to --out. --commit hands that file to the writer. --check
exits 1 when a visible step is left unrecorded and undispositioned.

Usage:
    ops_split_record_gap.py [--out FILE] [--all-member-names] [--commit]
    ops_split_record_gap.py --check [--timeframe 5m]
    --apr KEY=VALUE  preview only, before migration 680 is applied
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import tempfile
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import psycopg

_PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from scripts.ops.bars import ops_massive_split_audit as audit  # noqa: E402
from scripts.ops.bars import ops_split_calendar_audit as writer  # noqa: E402
from src.config.apr_read import read_apr  # noqa: E402
from src.config.settings import Settings  # noqa: E402
from src.intelligence.bars import split_record_gap as gap  # noqa: E402
from src.intelligence.bars.corporate_actions import (  # noqa: E402
    is_market_split,
    recognised_split_ratio,
)
from src.intelligence.bars.sessions import nyse_sessions  # noqa: E402
from src.intelligence.bars.split_reconciliation import (  # noqa: E402
    IdentityIndex,
    ReconciledSplit,
    ReconcileParams,
    RecordedSplit,
    collapse_vendor_duplicates,
    reconcile,
    ticker_key,
)
from src.intelligence.bars.ticker_entity_map import MASSIVE_ARCHIVE_START  # noqa: E402

# Splits judged by hand or a second witness and not to be recorded: symbol,date,reason,evidence
# (date is the execution date).
DISPOSITIONS = Path(__file__).with_name("split_gap_dispositions.csv")
_OOS_KEY = "alpha.validation.oos_start"
_AS_OF_SQL = "SELECT symbol, as_of FROM universe_membership"
_STEP_TEMPLATE = """
(SELECT ({day})::date, close::float8 FROM market_data_ohlcv_tradeable
 WHERE symbol = %(s)s AND timeframe = '{tf}' AND "timestamp" < {edge_x}
 ORDER BY "timestamp" DESC LIMIT 1)
UNION ALL
(SELECT ({day})::date, close::float8 FROM market_data_ohlcv_tradeable
 WHERE symbol = %(s)s AND timeframe = '{tf}' AND "timestamp" >= {edge_x}
   AND "timestamp" < {edge_end}
 ORDER BY "timestamp" LIMIT 1)
"""


# Every close of one session, in time order; an intraday session's last is its close.
_SESSION_TEMPLATE = """
SELECT ({day})::date, close::float8 FROM market_data_ohlcv_tradeable
WHERE symbol = %(s)s AND timeframe = '{tf}' AND "timestamp" >= {edge_x}
  AND "timestamp" < {edge_end}
ORDER BY "timestamp"
"""


def _step_sql(template: str, timeframe: str, zone: str | None) -> str:
    """Fill a close query. A 1d stamp is its session's UTC midnight; a 5m stamp after hours runs
    into the next UTC day, so its session date is New York's."""
    if zone is None:
        day, edge = "\"timestamp\" AT TIME ZONE 'UTC'", "%({})s::date"
    else:
        day = f"\"timestamp\" AT TIME ZONE '{zone}'"
        edge = "(%({})s::date::timestamp AT TIME ZONE '" + zone + "')"
    return template.format(
        day=day, tf=timeframe, edge_x=edge.format("x"), edge_end=edge.format("end")
    )


# Canonical 5m is rescaled by selection, not by the daily stage, so it is checked on its own.
_STEP_SQL = {
    "1d": _step_sql(_STEP_TEMPLATE, "1d", None),
    "5m": _step_sql(_STEP_TEMPLATE, "5m", "America/New_York"),
}
# Where a session has many bars, _STEP_SQL's after side only finds the session.
_SESSION_SQL = {"5m": _step_sql(_SESSION_TEMPLATE, "5m", "America/New_York")}


@dataclass(frozen=True)
class Gap:
    match: ReconciledSplit
    verdict: gap.StepClass
    step: float | None  # log(close_after / close_before)
    touches_member_session: bool
    disposition: str | None
    # A split row sits beside the date (any row within the writer's same-event window, or one no
    # vendor event claims further off) and the step is still there: gated, never proposed (a
    # second row could adjust twice).
    blocked_by_row: bool = False
    recorded: bool = False  # paired with a current row, and canonical still shows the step


@dataclass(frozen=True)
class Scan:
    gaps: list[Gap]
    counts: dict[str, int]
    reference: audit.Reference
    params: gap.GapParams


def _witnessed_outside(
    outside: list[Any], identities: dict[str, Any], witnessed: dict[tuple[str, date], float]
) -> list[tuple[Any, str, str]]:
    """Witnessed splits no span holds on the execution date, read two more ways. ``restated``: filed
    under the ticker the instrument takes later (SPGM while it traded as ACIM). ``identity_hole``:
    the instrument's own spans of the ticker end before the date and resume after it."""
    out = []
    for split in outside:
        day = split.execution_date
        for label in (split.bulk_ticker, split.v3_ticker):
            if (label, day) not in witnessed or label not in identities:
                continue
            spans = identities[label].spans
            own = [s for s in spans if s.string == label]
            if any(s.valid_from <= day and (s.valid_to is None or day < s.valid_to) for s in spans):
                out.append((split, label, "restated"))
            elif any(s.valid_to is not None and s.valid_to <= day for s in own) and any(
                s.valid_from > day for s in own
            ):
                out.append((split, label, "identity_hole"))
            else:
                continue
            break
    return out


def scan(conn: Any, apr_override: dict[str, str] | None = None, timeframe: str = "1d") -> Scan:
    """Every unrecorded Massive split of a member name before the forward span, and every
    recorded one a member session reads with its step still visible, on `timeframe` closes.
    SELECT only."""
    with conn.cursor() as cur:
        apr = read_apr(cur, patterns=[gap.APR_PREFIX + "%", _OOS_KEY])
    apr.update(apr_override or {})
    params = gap.params_from_apr(apr)
    forward = datetime.fromisoformat(str(apr[_OOS_KEY]).strip('"')).date()
    ref = audit.load_reference(conn)
    as_ofs: dict[str, list[date]] = defaultdict(list)
    for symbol, as_of in conn.execute(_AS_OF_SQL):
        as_ofs[symbol].append(as_of)

    identities = {
        s: audit.build_identity(s, ref.chains.get(s), ref.list_dates.get(s)) for s in ref.active
    }
    for symbol, spans in ref.member_spans.items():
        identities[symbol] = audit.Identity(spans, "ticker_event")
    list_dates = {s: ref.list_dates.get(s) for s in ref.active} | {
        s: spans[0].valid_from for s, spans in ref.member_spans.items()
    }
    index = IdentityIndex.build(
        (span for i in identities.values() for span in i.spans),
        list_dates,
        label_symbols=ref.active,
    )
    member_keys = {ticker_key(x.string) for spans in ref.member_spans.values() for x in spans}
    # The forward span is cut before attribution or any close is read.
    past = [s for s in ref.splits if s.execution_date < forward]
    own, excluded, outside = audit.attribute_all(past, index, member_keys)
    witnessed = writer.witnessed_splits(writer.WITNESSED_SPLITS)
    extra = _witnessed_outside(outside, identities, witnessed)
    own += extra
    attributed = {split.event_id for split, _symbol, _how in extra}
    outside = [s for s in outside if s.event_id not in attributed]
    holes = {
        (symbol, split.execution_date) for split, symbol, how in extra if how == "identity_hole"
    }
    own, duplicates = collapse_vendor_duplicates(own, writer.SAME_EVENT_DAYS)
    recorded = [
        RecordedSplit(a, s, e, float(f), by, not is_market_split(by, operator_rows_file=rows_file))
        for a, s, kind, e, f, by, rows_file, current in ref.actions
        if current and kind != "void" and s in ref.scope
    ]
    # Any market split row, superseded or void too: a second row beside it could adjust twice.
    record_days: dict[str, list[date]] = defaultdict(list)
    for _a, s, _k, e, _f, by, rows_file, _c in ref.actions:
        if is_market_split(by, operator_rows_file=rows_file):
            record_days[s].append(e)
    served_on = {i: t.astimezone(audit.SESSION_ZONE).date() for i, t in ref.served_at.items()}
    matches = reconcile(
        own,
        recorded,
        ReconcileParams(
            ratio_rel_tol=float(ref.apr[audit.REL_TOL_KEY]),
            same_event_days=writer.SAME_EVENT_DAYS,
            served_on=served_on,
            archive_start=MASSIVE_ARCHIVE_START,
            sessions=sorted(nyse_sessions(date(1970, 1, 2), forward)),
        ),
    )
    # A row no vendor event claims may be this split under a wrong date; a paired one is another's.
    unclaimed: dict[str, list[date]] = defaultdict(list)
    for m in matches:
        if m.outcome == "ours_only" and m.ours is not None:
            unclaimed[m.symbol].append(m.ours.effective_date)
    spin_offs = writer.operator_list(writer.SPIN_OFF_EXCLUSIONS)
    dispositions = writer.operator_list(DISPOSITIONS)
    both = sorted(set(dispositions) & set(witnessed))
    if both:
        raise ValueError(f"both witnessed and disposed: {both}")
    counts = Counter(
        forward_span_excluded=len(ref.splits) - len(past),
        outside_span=len(outside),
        attribution_excluded=len(excluded),
        vendor_duplicate_groups=len(duplicates),
    )
    gaps = []

    def close_either_side(symbol: str, day: date) -> tuple[Any, Any]:
        bars = conn.execute(
            _STEP_SQL[timeframe], {"s": symbol, "x": day, "end": forward}
        ).fetchall()
        before = next((b for b in bars if b[0] < day), None)
        after = next((b for b in bars if b[0] >= day), None)
        if after is not None and timeframe in _SESSION_SQL:
            # An opening gap is not the split step, and can hide it: judge the session's close.
            session = after[0]
            span = {"s": symbol, "x": session, "end": session + timedelta(days=1)}
            rows = conn.execute(_SESSION_SQL[timeframe], span).fetchall()
            after = [b for b in rows if b[0] == session][-1]
        return before, after

    def found_gap(m: ReconciledSplit, verdict: gap.StepClass, before: Any, after: Any, **kw: Any):
        assert m.vendor is not None
        step = math.log(after[1] / before[1]) if before and after else None
        return Gap(
            m,
            verdict,
            step,
            disposition=dispositions.get((m.symbol, m.vendor.execution_date)),
            **kw,
        )

    def classify(m: ReconciledSplit, before: Any, after: Any) -> gap.StepClass:
        assert m.vendor is not None
        key = (m.symbol, m.vendor.execution_date)
        return gap.classify_step(
            m.vendor.factor,
            before,
            after,
            params,
            witnessed=key in witnessed,
            across_hole=key in holes,
        )

    for m in matches:
        if m.vendor is None or m.symbol not in as_ofs:
            continue
        day = m.vendor.execution_date
        if m.ours is not None:
            if not gap.touches_membership(as_ofs[m.symbol], day, params):
                continue
            before, after = close_either_side(m.symbol, day)
            verdict = classify(m, before, after)
            if verdict in gap.VISIBLE:
                counts["recorded_step_visible"] += 1
                gaps.append(
                    found_gap(m, verdict, before, after, touches_member_session=True, recorded=True)
                )
            continue
        if m.outcome != "massive_only":
            continue
        recorded_days = record_days.get(m.symbol, [])
        # A row beside the split (current, superseded or void) stops the writer, not the check.
        beside = any(abs((d - day).days) <= writer.SAME_EVENT_DAYS for d in recorded_days)
        member = gap.touches_membership(as_ofs[m.symbol], day, params)
        if writer.listed_spin_off(m.symbol, day, spin_offs):
            counts["listed_spin_off"] += 1
            counts["listed_spin_off_member_session"] += member
            continue
        before, after = close_either_side(m.symbol, day)
        verdict = classify(m, before, after)
        # A row further off explains the split only when canonical shows no step here.
        misdated = gap.has_record(unclaimed.get(m.symbol, []), day, params)
        if (beside or misdated) and verdict not in gap.VISIBLE:
            continue
        counts["row_beside_visible_step"] += beside
        counts["misdated_record"] += misdated and not beside
        counts[verdict] += 1
        reason = dispositions.get((m.symbol, day))
        if reason is not None and verdict in gap.VISIBLE and member:
            counts[f"disposition_{reason}"] += 1
        gaps.append(
            found_gap(
                m,
                verdict,
                before,
                after,
                touches_member_session=member,
                blocked_by_row=beside or misdated,
            )
        )
    counts["visible_no_member_session"] = sum(
        g.verdict in gap.VISIBLE and not g.touches_member_session for g in gaps
    )
    return Scan(gaps, dict(counts), ref, params)


def unresolved(found: Scan) -> list[Gap]:
    """The gaps the pin check fails on: visible, undispositioned and touching a member session.
    The rest are disclosed in the counts (lead ruling on todo 781)."""
    return [
        g
        for g in found.gaps
        if g.verdict in gap.VISIBLE and g.disposition is None and g.touches_member_session
    ]


def proposed_rows(found: Scan, *, all_member_names: bool) -> list[dict[str, Any]]:
    """The confirmed gaps with a recognised ratio and the witnessed visible ones, as lines of the
    writer's proposed file."""
    rule = audit.split_rule_from_apr(found.reference.apr)
    witnessed = writer.witnessed_splits(writer.WITNESSED_SPLITS)
    lines = []
    for g in found.gaps:
        if g.verdict not in gap.VISIBLE or g.disposition is not None:
            continue
        if g.blocked_by_row or g.recorded:
            continue
        if not (all_member_names or g.touches_member_session):
            continue
        assert g.match.vendor is not None
        ratio = recognised_split_ratio(g.match.vendor.factor, rule)
        if g.verdict == "confirmed" and ratio is not None:
            tape = "level_step"
        elif (g.match.symbol, g.match.vendor.execution_date) in witnessed:
            tape, ratio = "yahoo_witness", g.match.vendor.factor
        elif (
            g.match.vendor.factor < 1
            and g.step is not None
            and gap.within_residual(
                g.step + math.log(g.match.vendor.factor), found.params.reverse_residual_ratio
            )
        ):
            tape, ratio = "tape_vendor", g.match.vendor.factor
        else:
            continue
        row = {"tape": tape, "tape_level_step": g.step}
        line = audit.proposed_line(g.match, found.reference.served_at, row)
        lines.append(line | {"factor": ratio, "status": "proposed", "guard_skip": ""})
    return sorted(lines, key=lambda r: (r["symbol"], r["effective_date"]))


def preview(
    conn: Any, path: Path, rule: Any, reverse_residual_ratio: float
) -> list[dict[str, Any]]:
    """What --apply-massive would insert from `path`: its own row checks and existing-row guard,
    with SELECTs only."""
    lines = writer.massive_rows(path, rule, reverse_residual_ratio=reverse_residual_ratio)
    rows = writer._references_served(conn, lines)
    out = []
    with conn.cursor() as cur:
        for row in rows:
            day, window = row["effective_date"], writer.SAME_EVENT_DAYS
            cur.execute(writer._EXISTING_SQL, (row["symbol"], day, window, day, window))
            blocking = [e for e in cur.fetchall() if writer._decides(e, (), False, True)]
            if blocking:
                print(f"skipped {row['symbol']} {day}: decided by {blocking}")
            else:
                out.append(row)
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--all-member-names", action="store_true")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--commit", action="store_true")
    mode.add_argument("--check", action="store_true")
    parser.add_argument("--timeframe", choices=sorted(_STEP_SQL), default="1d")
    parser.add_argument("--apr", action="append", default=[], metavar="KEY=VALUE")
    args = parser.parse_args(argv)
    if args.timeframe != "1d" and not args.check:
        parser.error("rows are proposed from 1d closes; --timeframe 5m is for --check")
    if args.commit and args.apr:
        parser.error("--apr is for preview; --commit reads APR only")
    if args.commit and args.out is None:
        parser.error("--commit needs --out: the written rows cite that file")
    settings = Settings()
    out = args.out or Path(tempfile.mkdtemp()) / "split_gap_rows.csv"
    with psycopg.connect(
        settings.database_url, options="-c default_transaction_read_only=on"
    ) as conn:
        found = scan(conn, dict(a.split("=", 1) for a in args.apr), args.timeframe)
        print(json.dumps(found.counts, sort_keys=True))
        if args.check:
            left = unresolved(found)
            for g in left:
                assert g.match.vendor is not None
                print(
                    f"UNRECORDED {g.match.symbol} {g.match.vendor.execution_date} "
                    f"x{g.match.vendor.factor:g} {g.verdict}{' recorded' if g.recorded else ''}"
                )
            by_class = dict(Counter(g.verdict for g in left))
            print(
                f"{args.timeframe}: {len(left)} visible unrecorded split(s) "
                f"in member sessions {by_class}"
            )
            return 1 if left else 0
        lines = proposed_rows(found, all_member_names=args.all_member_names)
        audit.write_csv(out, lines, audit.PROPOSED_COLUMNS)
        rule = audit.split_rule_from_apr(found.reference.apr)
        rows = preview(conn, out, rule, found.params.reverse_residual_ratio)
    for row in rows:
        print(
            f"insert {row['symbol']} {row['action_type']} effective={row['effective_date']} "
            f"factor={row['factor']:g} recorded_at={row['recorded_at'].isoformat()} "
            f"detail={json.dumps(row['detail'], sort_keys=True)}"
        )
    print(f"{len(rows)} of {len(lines)} rows would be inserted; file {out}")
    return writer.apply_massive(settings, out, commit=True) if args.commit else 0


if __name__ == "__main__":
    sys.exit(main())
