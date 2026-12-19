"""D-32 rebuild preconditions, checked before the feature_vectors rebuild is launched.

Consumed by the corpus rerun's pin gate (186-31; first by 186-26's first task): it calls `fetch_coverage_inputs` (empty-history spans),
`fetch_landed_markers`, `fetch_d2_inputs` (1d verdicts), `fetch_bar_verdict_inputs` (intraday
verdicts) and `fetch_final_landed_markers`, passes the measured inputs (plus the pilot disk
figures and the owner's margin) to `run_all`, and refuses to launch the rebuild on
`RebuildPreconditionFailure`. Since plan 185-41 `check_d2_landed` and `check_bar_coverage` read
the computed `bar_integrity` verdicts through `src/intelligence/bars/verdict_gate.py`, the same
gate promotion uses; a failing, missing or stale verdict fails and is named. Every check records a `CheckResult` even when an earlier one
fails, and the raised failure names EVERY violated gate, so one run reports the whole gap
instead of the first blocker.

The D-32 owner rule (2026-09-26), quoted: "Complete" means what todo 449's backfill can
fetch; phase 185 D3's venue-move recovery is not a precondition (recovered history enters
afterwards through content-digest keys and recomputes only affected ranges).

Every check is pure over its measured inputs; the only I/O lives in the thin fetch
helpers at the bottom, each tested against fakes. The module writes nothing. Since 186-31 the
corpus rerun's pin gate (services/corpus_rerun.py) is the caller: `check_disk_guard` takes the
next span's projected peak (services/corpus_rerun_budget.py), max_wal_size and the APR reserve
(infra.corpus_rerun.disk_reserve_bytes); the module seeds no APR keys.
"""

from __future__ import annotations

import dataclasses
import os
import subprocess
from collections.abc import Mapping, Sequence
from datetime import date, datetime
from pathlib import Path
from typing import Any

from src.config.apr_read import read_apr_value
from src.intelligence.bars.verdict_gate import (
    REPORT_MAX_AGE_APR_KEY,
    VerdictScan,
    all_check_names,
    fetch_verdict_scan,
    load_report_max_age_hours,
)

_PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Where each landed marker comes from, so a moved artifact fails loudly here rather than
# silently passing in 186-26.
REGIME_KERNEL_RELATIVE_PATH = Path("src/intelligence/features/kernels/regime.py")
WRITER_MODULE_NAME = "services.backfill_feature_factory"

# The phase 185 and 189 cleanup and data plans that must have landed before the single rebuild:
# 185-42/185-45 (cleanup, so the writer's code_content_key is taken on final code), 185-43
# (census exit proof), 185-47/185-48 (the 1d primary swap to IBKR applied and the retired 1d
# loader removed) and 189-11 (5m backfill complete, vendor rows out). Presence of the SUMMARY file is
# the landing marker, as for the other dependency markers.
BACKFILL_COMPLETE_SUMMARY = "189-11-SUMMARY.md"
REQUIRED_FINAL_LANDED_SUMMARIES: frozenset[str] = frozenset(
    {
        "185-42-SUMMARY.md",
        "185-43-SUMMARY.md",
        "185-45-SUMMARY.md",
        "185-47-SUMMARY.md",
        "185-48-SUMMARY.md",
        BACKFILL_COMPLETE_SUMMARY,
    }
)

# Behavioral list (migration 609, ledger 2026-11-21e): 1d verdicts d2_landed holds instead of
# failing, a JSON list of {symbol, check, evidence}. Only a verdict that is judged and failing can
# be held; a missing or stale one still fails.
HELD_VERDICTS_APR_KEY = "infra.corpus_rerun.d2_landed.held_verdicts"

# Every APR key the checks read (the verdict freshness window and the held list); the corpus rerun
# pins them.
APR_KEYS: tuple[str, ...] = (REPORT_MAX_AGE_APR_KEY, HELD_VERDICTS_APR_KEY)

# Intraday timeframes the bar coverage verdicts judge. Stray vendor rows (15m, 1h) and
# freshness_1d (1d, 185-46) gate the rebuild only, never promotion.
INTRADAY_VERDICT_TFS: tuple[str, ...] = ("5m", "15m", "1h")
REBUILD_EXTRA_CHECKS: frozenset[str] = frozenset({"stray_vendor_rows", "freshness_1d"})

# The relations 186-22 and 186-23 drop; the rebuild refuses while any of them exists
# (the old chain's writers are gone, so a surviving table is stale state, not live data).
DROPS_DUE_BEFORE_REBUILD: frozenset[str] = frozenset(
    {
        "ensemble_weights",
        "ensemble_alpha",
        "alpha_ensemble_ic",
        "alpha_events",
        "alpha_frames",
        "alpha_strategy_scores",
        "context_features",
        "feature_ic_scores_history",
        "construction_spreads",
        "ctx_events",
        "ctx_snapshots",
        "forward_returns",
    }
)

# Marker names check_dependencies_landed requires; fetch_landed_markers produces exactly
# these keys (plus the two input-sourcing markers it gathers alongside).
REQUIRED_DEPENDENCY_MARKERS: frozenset[str] = frozenset(
    {
        "bulk_load_import",
        "registry_regime_origin",
        "kernels_regime_module",
        "feature_vectors_relation",
        "writer_module_import",
    }
)

# Modules whose running python process (`invoked_module`) means another writer is live against the tables this rebuild
# writes, or that hold the modules a live-or-resumable run forbids editing (D-32a).
# ic_engine was deleted in 186-23; ic_measure (its successor) and the corpus rerun runner are the
# live writers now (186-31).
LIVE_RUN_PROCESS_PATTERN = (
    "ic_measure",
    "corpus_rerun",
    "backfill_feature_factory",
    "feature_vector_rebuild",
)


@dataclasses.dataclass(frozen=True)
class CheckResult:
    """One precondition's outcome: recorded whether it passed or not."""

    name: str
    ok: bool
    detail: str


@dataclasses.dataclass(frozen=True)
class CoverageRow:
    """One (symbol, tf) cell of the tradeable-coverage fetch."""

    count: int
    first: datetime
    last: datetime


class RebuildPreconditionFailure(RuntimeError):
    """The rebuild refuses to launch; the message names every violated gate."""

    def __init__(self, results: Sequence[CheckResult]):
        failed = [r for r in results if not r.ok]
        lines = [f"{r.name}: {r.detail}" for r in failed]
        passed = [r.name for r in results if r.ok]
        super().__init__(
            "rebuild preconditions failed (refusing to launch; "
            f"{len(failed)} of {len(results)} checks failed):\n  - "
            + "\n  - ".join(lines)
            + ("\npassed: " + ", ".join(passed) if passed else "")
        )
        self.results = list(results)


# ---------------------------------------------------------------------------
# The eight checks (pure)
# ---------------------------------------------------------------------------


def _verdict_detail(scan: VerdictScan, limit: int = 10) -> str:
    """Failing symbols with their (tf, check, reason) lines, truncated to `limit` symbols."""
    names = sorted(scan.failures)
    shown = [f"{name} [{'; '.join(scan.failures[name][:3])}]" for name in names[:limit]]
    more = f", ... (+{len(names) - limit} more)" if len(names) > limit else ""
    return f"{len(names)} of {scan.n_symbols} symbols fail: {', '.join(shown)}{more}"


def _verdict_result(name: str, scan: VerdictScan, what: str) -> CheckResult:
    if scan.n_symbols == 0:
        return CheckResult(name, False, "no symbols were judged (an empty gate proves nothing)")
    if scan.failures:
        return CheckResult(name, False, _verdict_detail(scan))
    first, last = scan.first_evaluated_at, scan.last_evaluated_at
    window = f"{first:%Y-%m-%d %H:%M}Z..{last:%Y-%m-%d %H:%M}Z" if first and last else "no rows"
    held = f"; {len(scan.held)} held: {'; '.join(scan.held)}" if scan.held else ""
    return CheckResult(
        name,
        True,
        f"all {scan.n_symbols} symbols pass {what}; verdicts evaluated {window}{held}",
    )


def check_bar_coverage(
    scan: VerdictScan, empty_history_spans: Sequence[tuple[str, str, str]]
) -> CheckResult:
    """D-32 bar completeness: every rebuild symbol passes the intraday verdicts (5m slot_coverage,
    digest_fresh and coverage_cache; 15m and 1h digest_fresh and grid_recompute) plus
    stray_vendor_rows, fresh. Reads the same rows promotion reads (plan 185-41).

    `ohlcv_empty_history` spans are listed verbatim in the detail, never assumed away: a
    provider-empty span means the backfill cannot fetch the bars, which under the owner rule
    still counts as complete, and the record of it is what makes that auditable.
    """
    result = _verdict_result("bar_coverage", scan, "every intraday verdict and stray_vendor_rows")
    if empty_history_spans:
        listed = "; ".join(f"{s}|{tf}: {text}" for s, tf, text in empty_history_spans)
        return CheckResult(
            result.name, result.ok, f"{result.detail}. ohlcv_empty_history spans: {listed}"
        )
    return result


def check_derived_grid_landed(marker_present: bool, marker_detail: str) -> CheckResult:
    """The derived 15m/1h grid must have landed: on the latest 5m session no symbol with 5m bars
    lacks 15m or 1h bars (`fetch_derived_grid_state`, a measured check, so no prose edit can
    break it)."""
    return CheckResult(
        "derived_grid_landed",
        bool(marker_present),
        marker_detail or "the derived 15m and 1h grid was not measured",
    )


def derived_grid_state(
    session: date | None, symbols_5m: int, missing_15m: int, missing_1h: int
) -> tuple[bool, str]:
    """Pure verdict of the grid measurement: the latest 5m session exists and no symbol with 5m
    bars on it lacks 15m or 1h bars (a set difference, not a count comparison)."""
    detail = (
        f"latest 5m session {session}: {symbols_5m} symbols with 5m bars, "
        f"{missing_15m} without 15m, {missing_1h} without 1h"
    )
    return (session is not None and symbols_5m > 0 and missing_15m == 0 and missing_1h == 0), detail


def fetch_derived_grid_state(conn: Any) -> tuple[bool, str]:
    """Measure the derived grid through the passed connection (read only, the tradeable view,
    the last 14 days): the latest 5m session, then the 5m symbols missing from 15m or 1h on it.
    The statement timeout is reset after the read: the connection is the rerun's long-lived one.

    This is a consistency check on one session, not a completeness proof: it does not compare
    the latest session with the universe or the previous session, so a partial nightly 5m load
    passes. `run_all`'s bar_coverage check covers the 15m and 1h derivation against 5m
    (`grid_recompute`), but nothing in `run_all` checks intraday freshness (`freshness_1d` is 1d
    only) and slot_coverage scores the worst year's share, so one missed nightly session is
    caught by no gate. Do not read a pass here as "the grid is complete"."""
    try:
        with conn.cursor() as cur:
            cur.execute("SET statement_timeout = 60000")
            cur.execute(
                "SELECT max(timestamp)::date FROM market_data_ohlcv_tradeable "
                "WHERE timeframe = '5m' AND timestamp > now() - interval '14 days'"
            )
            row = cur.fetchone()
            session = row[0] if row else None
            counts = (0, 0, 0)
            if session is not None:
                cur.execute(
                    "SELECT count(*) FILTER (WHERE has_5m), "
                    "count(*) FILTER (WHERE has_5m AND NOT has_15m), "
                    "count(*) FILTER (WHERE has_5m AND NOT has_1h) FROM ("
                    "SELECT symbol, bool_or(timeframe = '5m') AS has_5m, "
                    "bool_or(timeframe = '15m') AS has_15m, bool_or(timeframe = '1h') AS has_1h "
                    "FROM market_data_ohlcv_tradeable "
                    "WHERE timeframe IN ('5m', '15m', '1h') AND timestamp >= %s::date "
                    "AND timestamp < %s::date + 1 GROUP BY symbol) t",
                    (session, session),
                )
                counts = tuple(int(n) for n in cur.fetchone())  # type: ignore[assignment]
    finally:
        # A failed read inside an open transaction aborts it and the RESET then raises too; the
        # read's own error must not be masked (autocommit, the rerun's mode, never hits this).
        try:
            with conn.cursor() as cur:
                cur.execute("RESET statement_timeout")
        except Exception:  # noqa: BLE001
            pass
    return derived_grid_state(session, *counts)


def check_split_records(unrecorded: Sequence[str]) -> CheckResult:
    """No vendor split on a member name shows a level step in canonical 1d without a
    disposition, recorded or not (todo 781)."""
    if not unrecorded:
        return CheckResult("split_records", True, "no vendor split shows a step in canonical 1d")
    return CheckResult(
        "split_records",
        False,
        f"{len(unrecorded)} visible vendor split(s) still step in canonical 1d, first {list(unrecorded[:5])}; "
        "list: scripts/ops/bars/ops_split_record_gap.py --check",
    )


def fetch_unrecorded_splits(conn: Any) -> list[str]:
    """The input of check_split_records, from the one finder. SELECT only."""
    from scripts.ops.bars import ops_split_record_gap as finder

    return [
        f"{g.match.symbol} {g.match.vendor.execution_date}"
        for g in finder.unresolved(finder.scan(conn))
        if g.match.vendor is not None
    ]


def check_d2_landed(scan: VerdictScan) -> CheckResult:
    """Phase 185's 1d layer must have landed and be proven: every 1d rebuild symbol passes every
    required 1d verdict (session coverage, policy conformance, lineage, canonical recompute,
    digest, seams, vendor basis, and the rebuild-only freshness_1d), fresh. A rebuild launched on bars that fail or lack a fresh
    verdict keeps them until someone re-runs it (todo 489)."""
    return _verdict_result("d2_landed", scan, "every 1d verdict")


def check_data_layer_final_landed(markers: Mapping[str, bool]) -> CheckResult:
    """185-42, 185-43, 185-45, 185-47, 185-48 and 189-11 must have landed: the 186-26 rebuild runs
    once, on final code (the writer's code_content_key covers this module) and final bars. An early
    launch would also block 185-42's edit of the rebuild writer."""
    missing = sorted(name for name in REQUIRED_FINAL_LANDED_SUMMARIES if not markers.get(name))
    if missing:
        return CheckResult(
            "data_layer_final_landed", False, f"missing SUMMARY files: {', '.join(missing)}"
        )
    return CheckResult(
        "data_layer_final_landed", True, "185-42, 185-43, 185-45, 185-47, 185-48 and 189-11 landed"
    )


def check_todo445_decision(
    decision: Mapping[str, Any] | None, configured_tfs: Sequence[str]
) -> CheckResult:
    """The recorded todo 445 decision (keep_5m and its rebuild timeframe set, from
    completed/445-*.md via 186-07's result JSON) must exist and agree with the writer's
    configured tf set."""
    if not decision:
        return CheckResult(
            "todo445_decision", False, "no recorded todo 445 decision (expected keep_5m + tfs)"
        )
    recorded = str(decision.get("decision", ""))
    recorded_tfs = sorted(decision.get("rebuild_timeframes", []))
    configured = sorted(configured_tfs)
    if recorded != "keep_5m":
        return CheckResult("todo445_decision", False, f"decision is {recorded!r}, expected keep_5m")
    if recorded_tfs != configured:
        return CheckResult(
            "todo445_decision",
            False,
            f"decision rebuild_timeframes {recorded_tfs} != writer's configured {configured}",
        )
    return CheckResult("todo445_decision", True, f"keep_5m; rebuild timeframes {configured} agree")


def check_dependencies_landed(markers: Mapping[str, bool]) -> CheckResult:
    """186-06/186-15/186-18/186-24 and this plan's writer must all be in place."""
    missing = sorted(name for name in REQUIRED_DEPENDENCY_MARKERS if not markers.get(name))
    if missing:
        return CheckResult(
            "dependencies_landed", False, f"missing or false markers: {', '.join(missing)}"
        )
    return CheckResult("dependencies_landed", True, "all dependency markers present")


def check_drops_landed(present_relations: frozenset[str] | set[str]) -> CheckResult:
    """186-22/186-23's table drops must have landed: no old-chain relation may survive."""
    surviving = sorted(DROPS_DUE_BEFORE_REBUILD & set(present_relations))
    if surviving:
        return CheckResult(
            "drops_landed", False, f"tables due for drop still present: {', '.join(surviving)}"
        )
    return CheckResult("drops_landed", True, "no old-chain relation present")


def check_disk_guard(
    projected_compressed_bytes: int,
    span_peak_bytes: int,
    wal_bytes: int,
    free_bytes: int,
    reserve_bytes: int,
) -> CheckResult:
    """R-09: free minus reserve must cover the projected compressed size of what is still to be
    written, the next span's projected peak less its compressed part (services/
    corpus_rerun_budget.py, 186-31) and max_wal_size. The reserve is the caller's
    (infra.corpus_rerun.disk_reserve_bytes), never a literal here."""
    required = projected_compressed_bytes + span_peak_bytes + wal_bytes
    available = free_bytes - reserve_bytes
    gb = lambda b: f"{b / 1e9:.0f} GB"  # noqa: E731
    if available < required:
        return CheckResult(
            "disk_guard",
            False,
            f"free {gb(free_bytes)} minus reserve {gb(reserve_bytes)} = {gb(available)} does not "
            f"cover projected compressed {gb(projected_compressed_bytes)} + span peak "
            f"{gb(span_peak_bytes)} + wal {gb(wal_bytes)} = {gb(required)}",
        )
    return CheckResult(
        "disk_guard",
        True,
        f"{gb(available)} available covers the {gb(required)} requirement "
        f"(projected {gb(projected_compressed_bytes)}, span peak {gb(span_peak_bytes)}, "
        f"wal {gb(wal_bytes)})",
    )


# CPython's command-line options (python --help, 3.14). Single-letter options that take a value
# (attached, `-Ximporttime`, or the next token, `-X importtime`), the long options that take a
# value (`--check-hash-based-pycs always`), and the long options that take none. A long option is
# matched exactly: `--check-hash-based-pycs` is not `-c`.
PYTHON_SHORT_OPTIONS_WITH_VALUE = frozenset("XWQ")
PYTHON_LONG_OPTIONS_WITH_VALUE = frozenset({"--check-hash-based-pycs"})
PYTHON_LONG_OPTIONS = frozenset(
    {"--help", "--help-env", "--help-xoptions", "--help-all", "--version"}
)
UNPARSED = "<unparsed python argv>"


def invoked_module(process_line: str) -> str | None:
    """The module a python process runs, by its last dotted or file-stem name, parsed as CPython
    parses its argv: interpreter options first (bundled single letters like `-um`, `-u -O -B`,
    the value options in PYTHON_SHORT_OPTIONS_WITH_VALUE with their value attached or separate,
    long options matched exactly against the tables), then `-m module`, `-c` (no module) or the
    script path. None for anything else: a shell that only mentions a writer (a `tail -f` of its
    log, a grep) is not that writer. An unknown long option returns UNPARSED: what runs is not
    guessed."""
    tokens = process_line.split()
    start = next((i for i, t in enumerate(tokens) if Path(t).name.startswith("python")), None)
    if start is None:
        return None
    argv = tokens[start + 1 :]
    i = 0
    while i < len(argv) and argv[i].startswith("-") and argv[i] != "-":
        token = argv[i]
        if token == "--":
            i += 1
            break
        if token.startswith("--"):
            name = token.split("=", 1)[0]
            if name in PYTHON_LONG_OPTIONS_WITH_VALUE:
                i += 1 if "=" in token else 2
                continue
            if name in PYTHON_LONG_OPTIONS:
                return None  # prints and exits: runs nothing
            return UNPARSED  # not a CPython option: the caller decides loudly
        letters = token[1:]
        for j, letter in enumerate(letters):
            if letter == "m":
                rest = letters[j + 1 :] or (argv[i + 1] if i + 1 < len(argv) else "")
                return rest.rsplit(".", 1)[-1] or None
            if letter == "c":
                return None
            if letter in PYTHON_SHORT_OPTIONS_WITH_VALUE:
                if j + 1 == len(letters):
                    i += 1  # the value is the next token
                break
        i += 1
    if i < len(argv) and argv[i].endswith(".py"):
        return Path(argv[i]).stem
    return None


def check_no_live_run(process_lines: Sequence[str], resumable_log_evidence: str) -> CheckResult:
    """D-32a/D-01: no ic_measure, corpus_rerun, backfill_feature_factory or rebuild process
    may be live, and no resumable run may be indicated (a resumable rebuild forbids edits to
    its import closure and would double-write the units it retakes)."""

    def live(line: str) -> bool:
        module = invoked_module(line)
        if module == UNPARSED:  # loud: a python argv we cannot parse that names a writer
            return any(pattern in line for pattern in LIVE_RUN_PROCESS_PATTERN)
        return module in LIVE_RUN_PROCESS_PATTERN

    hits = sorted(line for line in process_lines if live(line))
    if hits:
        return CheckResult("no_live_run", False, f"live writer process(es): {' | '.join(hits[:5])}")
    if resumable_log_evidence:
        return CheckResult(
            "no_live_run",
            False,
            f"resumable run indicated: {resumable_log_evidence}",
        )
    return CheckResult("no_live_run", True, "no live or resumable writer process")


# ---------------------------------------------------------------------------
# Aggregation
# ---------------------------------------------------------------------------


def run_all(
    *,
    bar_scan: VerdictScan | None,
    empty_history_spans: Sequence[tuple[str, str, str]],
    grid_marker_present: bool,
    grid_marker_detail: str,
    d2_scan: VerdictScan,
    final_landed_markers: Mapping[str, bool],
    todo445_decision: Mapping[str, Any] | None,
    configured_tfs: Sequence[str],
    dependency_markers: Mapping[str, bool],
    present_relations: frozenset[str] | set[str],
    disk: Mapping[str, int],
    process_lines: Sequence[str],
    resumable_log_evidence: str,
    unrecorded_splits: Sequence[str],
    includes_intraday: bool = True,
) -> list[CheckResult]:
    """Run every D-32 check, return all results, and raise `RebuildPreconditionFailure`
    naming EVERY failure when any check fails.

    `includes_intraday=False` is a 1d-only stage: the daily series reads neither the derived 15m/1h
    grid nor the 5m backfill, so the three checks about those (`bar_coverage`, `derived_grid_landed`,
    and the 189-11 part of `data_layer_final_landed`) are reported as not applicable instead of
    required, and `bar_scan` may be None (an intraday stage without it raises ValueError). The
    caller passes `d2_scan` for the 1d verdicts of exactly the symbols it rebuilds. A later intraday stage runs with the default and every gate.
    """
    if includes_intraday:
        if bar_scan is None:
            raise ValueError("an intraday stage needs the intraday bar verdict scan (bar_scan)")
        bar_result = check_bar_coverage(bar_scan, empty_history_spans)
        grid_result = check_derived_grid_landed(grid_marker_present, grid_marker_detail)
        final_result = check_data_layer_final_landed(final_landed_markers)
    else:
        bar_result = CheckResult(
            "bar_coverage",
            True,
            "not applicable: the intraday verdicts judge 5m, 15m and 1h; a 1d-only stage is "
            "judged by d2_landed",
        )
        grid_result = CheckResult(
            "derived_grid_landed", True, "not applicable: a 1d-only stage reads no derived grid"
        )
        landed = check_data_layer_final_landed(
            {**final_landed_markers, BACKFILL_COMPLETE_SUMMARY: True}
        )
        final_result = CheckResult(
            landed.name,
            landed.ok,
            f"{landed.detail}; {BACKFILL_COMPLETE_SUMMARY} not applicable to a 1d-only stage",
        )
    results = [
        bar_result,
        grid_result,
        check_d2_landed(d2_scan),
        final_result,
        check_todo445_decision(todo445_decision, configured_tfs),
        check_dependencies_landed(dependency_markers),
        check_drops_landed(present_relations),
        check_disk_guard(
            projected_compressed_bytes=disk["projected_compressed_bytes"],
            span_peak_bytes=disk["span_peak_bytes"],
            wal_bytes=disk["wal_bytes"],
            free_bytes=disk["free_bytes"],
            reserve_bytes=disk["reserve_bytes"],
        ),
        check_no_live_run(process_lines, resumable_log_evidence),
        check_split_records(unrecorded_splits),
    ]
    if any(not r.ok for r in results):
        raise RebuildPreconditionFailure(results)
    return results


# ---------------------------------------------------------------------------
# The thin fetch helpers (the only I/O; tested against fakes)
# ---------------------------------------------------------------------------

_COVERAGE_SQL = """
SELECT symbol, timeframe, count(*), min(timestamp), max(timestamp)
FROM market_data_ohlcv_tradeable
WHERE timeframe = ANY(%s) AND symbol = ANY(%s)
GROUP BY symbol, timeframe
"""

_EMPTY_SPANS_SQL = """
SELECT symbol, timeframe, empty_from::date::text, empty_through::date::text
FROM ohlcv_empty_history
WHERE timeframe = ANY(%s)
"""


def fetch_empty_history_spans(conn: Any, tfs: Sequence[str]) -> list[tuple[str, str, str]]:
    """The `ohlcv_empty_history` spans of the rebuild's tfs, as check_bar_coverage lists them."""
    with conn.cursor() as cur:
        cur.execute(_EMPTY_SPANS_SQL, (list(tfs),))
        return [(symbol, tf, f"{first}..{last}") for symbol, tf, first, last in cur.fetchall()]


def fetch_coverage_inputs(
    conn: Any, tfs: Sequence[str], symbols: Sequence[str]
) -> tuple[dict[tuple[str, str], CoverageRow], list[tuple[str, str, str]]]:
    """The measured inputs of check_bar_coverage: grouped min/max/count per (symbol, tf) from
    `market_data_ohlcv_tradeable` only, plus the `ohlcv_empty_history` spans for the rebuild's
    tfs. Read-only; the statement timeout keeps a cold hypertable scan from holding a lock
    longer than the check needs."""
    rows: dict[tuple[str, str], CoverageRow] = {}
    with conn.cursor() as cur:
        cur.execute("SET statement_timeout = '10min'")
        cur.execute(_COVERAGE_SQL, (list(tfs), list(symbols)))
        for symbol, tf, count, first, last in cur.fetchall():
            rows[(symbol, tf)] = CoverageRow(count=int(count), first=first, last=last)
        spans = fetch_empty_history_spans(conn, tfs)
        # Session-level setting: restore it so a caller reusing the connection for longer
        # work does not inherit the cap.
        cur.execute("RESET statement_timeout")
    return rows, spans


@dataclasses.dataclass(frozen=True)
class HeldVerdict:
    """One named exception of d2_landed: a failing 1d verdict that does not gate, reported with
    its evidence (docs/plans/methodology-change-ledger.md, 2026-11-21e)."""

    symbol: str
    check: str
    evidence: str


def load_held_verdicts(raw: Any) -> tuple[HeldVerdict, ...]:
    """Check the held list (the decoded json value). An entry without a symbol, a check and an
    evidence string, or naming a check no gate requires, is a loud error."""
    entries = raw
    if not isinstance(entries, list):
        raise ValueError(
            f"{HELD_VERDICTS_APR_KEY} must be a JSON list, got {type(entries).__name__}"
        )
    known = all_check_names()
    held = []
    for entry in entries:
        if not (
            isinstance(entry, dict)
            and isinstance(entry.get("symbol"), str)
            and entry.get("check") in known
            and isinstance(entry.get("evidence"), str)
            and entry["evidence"]
        ):
            raise ValueError(
                f"{HELD_VERDICTS_APR_KEY}: bad entry {entry!r} (symbol, check, evidence)"
            )
        held.append(HeldVerdict(entry["symbol"], entry["check"], entry["evidence"]))
    return tuple(held)


def fetch_held_verdicts(conn: Any) -> tuple[HeldVerdict, ...]:
    """The held list from APR; unseeded it is empty, the strict side (nothing is excused)."""
    with conn.cursor() as cur:
        return load_held_verdicts(read_apr_value(cur, HELD_VERDICTS_APR_KEY, []))


def excuse_held_verdicts(scan: VerdictScan, held: Sequence[HeldVerdict]) -> VerdictScan:
    """The scan with each held `tf:check failed` reason moved out of the failures and into
    `scan.held` with its evidence. A reason that is missing or stale, or has no entry, stays a
    failure, and a symbol with no failing reason left no longer fails."""
    by_key = {(h.symbol, h.check): h.evidence for h in held}
    failures: dict[str, list[str]] = {}
    excused: list[str] = []
    for symbol, reasons in scan.failures.items():
        kept = []
        for reason in reasons:
            subject, _, status = reason.partition(" ")
            tf, _, check = subject.partition(":")
            evidence = by_key.get((symbol, check)) if status == "failed" else None
            if evidence is None:
                kept.append(reason)
            else:
                excused.append(f"{symbol} {tf}:{check} ({evidence})")
        if kept:
            failures[symbol] = kept
    return scan._replace(failures=failures, held=tuple(sorted(excused)))


def fetch_d2_inputs(
    conn: Any,
    symbols: Sequence[str],
    *,
    now: datetime | None = None,
    held: Sequence[HeldVerdict] = (),
) -> VerdictScan:
    """The measured input of check_d2_landed: the 1d verdict gate over `symbols` (the latest
    verdicts and the latest changing 1d load per symbol, the freshness window from APR).
    Read-only. Since 185-41 it returns a VerdictScan, not (missing_lineage, missing_digest), and
    the `rule_version` argument is gone (lineage is a view and the rule is d2-v2 everywhere).
    The rebuild-only freshness_1d (185-46) is required too, so a stale series fails and is named."""
    scan = fetch_verdict_scan(
        conn,
        symbols,
        ("1d",),
        load_report_max_age_hours(conn),
        extra_checks=REBUILD_EXTRA_CHECKS,
        now=now,
    )
    return excuse_held_verdicts(scan, held)


def fetch_bar_verdict_inputs(
    conn: Any, symbols: Sequence[str], tfs: Sequence[str], *, now: datetime | None = None
) -> VerdictScan:
    """The measured input of check_bar_coverage: the intraday verdict gate over `symbols` for the
    rebuild's intraday timeframes (`tfs` minus 1d), plus stray_vendor_rows. Read-only."""
    intraday = [tf for tf in INTRADAY_VERDICT_TFS if tf in tfs]
    return fetch_verdict_scan(
        conn,
        symbols,
        intraday,
        load_report_max_age_hours(conn),
        extra_checks=REBUILD_EXTRA_CHECKS,
        now=now,
    )


def fetch_final_landed_markers(project_root: Path | None = None) -> dict[str, bool]:
    """The measured input of check_data_layer_final_landed: for each required SUMMARY file name,
    whether it exists in its phase directory (a PLAN is not a landing)."""
    phases = (project_root or _PROJECT_ROOT) / ".planning" / "phases"
    return {
        name: any(phases.glob(f"{name.split('-', 1)[0]}-*/{name}"))
        for name in sorted(REQUIRED_FINAL_LANDED_SUMMARIES)
    }


def fetch_process_lines() -> list[str]:
    """The measured input of check_no_live_run: `ps -eo pid,ppid,args` lines (as `pid args`)
    minus this process and its ancestors. The caller (the corpus rerun runner, or a launcher
    importing the writer module) and the shell or `timeout` that started it would otherwise
    match LIVE_RUN_PROCESS_PATTERN against their own command lines and refuse every launch."""
    completed = subprocess.run(
        ["ps", "-eo", "pid,ppid,args"], capture_output=True, text=True, check=True
    )
    rows = [line.split(None, 2) for line in completed.stdout.splitlines() if line.split()]
    parent = {r[0]: r[1] for r in rows if len(r) >= 2}
    own: set[str] = set()
    pid: str | None = str(os.getpid())
    while pid and pid not in own and pid != "0":
        own.add(pid)
        pid = parent.get(pid)
    return [f"{r[0]} {r[2] if len(r) > 2 else ''}".rstrip() for r in rows if r[0] not in own]


def fetch_landed_markers(conn: Any) -> dict[str, bool]:
    """The measured inputs of check_dependencies_landed and check_drops_landed's companion:
    import checks, the registry's regime origin, the regime kernel module, the v2 relation
    (through the passed connection, never a psql subprocess), the writer module's import, and
    the feature_vectors relation. Returns exactly REQUIRED_DEPENDENCY_MARKERS (the derived grid
    is `fetch_derived_grid_state`, read by run_all's caller)."""
    from src.intelligence.features.contract.registry import default_registry

    markers: dict[str, bool] = {}
    try:
        from services import backfill_feature_factory as writer  # noqa: F401

        markers["writer_module_import"] = hasattr(writer, "run_rebuild_stage")
    except Exception:
        markers["writer_module_import"] = False
    try:
        from services.batch_support.bulk_load import BulkLoadSpec, bulk_load  # noqa: F401

        markers["bulk_load_import"] = True
    except Exception:
        markers["bulk_load_import"] = False
    try:
        markers["registry_regime_origin"] = any(
            kernel.origin == "regime" for kernel in default_registry().kernels
        )
    except Exception:
        markers["registry_regime_origin"] = False
    markers["kernels_regime_module"] = (_PROJECT_ROOT / REGIME_KERNEL_RELATIVE_PATH).is_file()

    with conn.cursor() as cur:
        # The kernel table, not merely a relation of that name: the v1 table it replaced at
        # migration 570 carried per-row pipeline_version, which the kernel table never has.
        cur.execute(
            "SELECT to_regclass('feature_vectors') IS NOT NULL AND NOT EXISTS ("
            "SELECT 1 FROM information_schema.columns WHERE table_schema = 'public' "
            "AND table_name = 'feature_vectors' AND column_name = 'pipeline_version')",
        )
        markers["feature_vectors_relation"] = bool(cur.fetchone()[0])

    return markers
