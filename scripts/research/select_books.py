"""The E18 selection set: Romano-Wolf StepM over every counted attempt of a vintage.

Unified design 7.3.2 (phase 187 plan 06). A read, never a verdict: the set is computed on demand
from the stored D_s series (research_run_series) and printed; nothing is written. The universe is
every attempt a person could have seen (7.1): evidence runs, book tests and pod books in real or
exploration mode, in every status the ledger charges (refused and guard_failed computed no
statistic).

A selection set is a result only when every gate holds; otherwise the command refuses, and
--diagnostic prints the set marked `"result": false` with the reasons (exit 3). The gates:
- the universe is the one the ledger declares: the charged attempts, plus the looks the ledger
  charged outside the runner (`--unstored-looks`, no row and no series), number exactly
  `--declared-n-looks`, and every attempt's stored series ends on exactly the session
  `--last-sessions` names for its holding horizon (every horizon present is named, and every
  named horizon is present). Both values come from the ledger; a read without them is no result.
  One attempt whose series ends elsewhere than its horizon's (a book beside sweep cells) may be
  declared on its own with `--last-session-attempt <spec_hash>=YYYY-MM-DD`: exactly one attempt
  carries that spec_hash and its series ends on exactly that session; every other attempt is still
  held to its horizon's;
- every charged run has a series. A gap (a pre-515 run the backfill could not replay, a run that
  failed, an interrupted run left `started`) would leave its max-t out of the null and make the
  selection anti-conservative;
- no charged run sits on another vintage: E18 re-evaluates prior attempts on an extended vintage
  and the count does not reset, which is not built, so a second vintage refuses;
- a look without a series cannot enter the bootstrap, so it takes its equal share of the error
  rate instead: with u of N looks unstored, StepM selects at fwer x (N - u) / N. By Bonferroni
  the family-wise error over all N stays at or below fwer, whatever the dependence;
- `--battery` names a complete StepM null-battery record (plan 05) with no failing gating cell,
  run on this StepM module (content hash) at the APR's fwer and block mean and at the real panel
  length (4,000 sessions, owner decision 2026-10-27), and no longer than the attempts' own union
  calendar (ledger 2026-12-03f: size excess shrinks as a panel lengthens, so a pass at 4,000 bounds
  a longer record, while an attestation longer than its record would be anti-conservative);
- every attempt's holding horizon is one the record simulated (its `horizons`, lead ruling
  2026-11-28: a plain or a persistent universe alike).

Controls (lead ruling 2026-12-06): an attempt whose concept the registry flags `is_control` (the
canaries; the positive control leaks by design) stays in the StepM universe, where it makes the
correction conservative for the real candidates, is reported apart under `controls` with its
counts, and never enters the selection set. Every attempt must carry the flag: one without it
refuses the read.

Each attempt's holding horizon comes from its recorded spec (a book's: the longest of its
families' at its code commit), and the bootstrap's mean block must exceed the longest in the
universe. Parameters are APR keys
alpha.selection.stepm.{fwer, block_mean_sessions, reps, seed}.

    .venv/bin/python scripts/research/select_books.py --battery <record.json>
        --declared-n-looks <N> --last-sessions 1=YYYY-MM-DD,5=...,21=...,63=... [--vintage <id>]
        [--last-session-attempt <spec_hash>=YYYY-MM-DD] [--unstored-looks <u>] [--diagnostic]
"""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import functools
import json
import math
import re
import subprocess
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.research.stepm_null_battery import (  # noqa: E402
    OVERLAP_STUDENTIZE,
    REAL_SESSIONS,
    stepm_source_sha256,
)
from src.config.config_service import ConfigService  # noqa: E402
from src.config.settings import Settings  # noqa: E402
from src.core.database_manager import connect_with_codecs  # noqa: E402
from src.intelligence.research.ledger import (  # noqa: E402
    PERSISTENT_STATISTIC,  # noqa: E402
    SWEEP_SPEC_PATH_PREFIX,
    UNCHARGED_STATUSES,
)
from src.intelligence.research.provenance import repo_root  # noqa: E402
from src.intelligence.research.spec import BookSpec, PodBookSpec, parse_spec_text  # noqa: E402
from src.intelligence.statistics.stepm import stepm  # noqa: E402
from src.intelligence.statistics.stepm_persistent import (  # noqa: E402
    overlap_studentization,
    stepm_persistent,
)
from tools import check_apr_guard  # noqa: E402

APR_KEYS = (
    "alpha.selection.stepm.fwer",
    "alpha.selection.stepm.block_mean_sessions",
    "alpha.selection.stepm.reps",
    "alpha.selection.stepm.seed",
    "alpha.research.vintage_id",
)

_COUNTED_SQL = """
SELECT r.run_id::text AS run_id, c.name AS concept, c.is_control, c.control_expectation,
       r.kind, r.status, r.spec_path, r.spec_blob,
       r.code_commit,
       r.mode, r.concept_id::text AS concept_id, r.spec_hash, r.snapshot_hash, r.decision_t,
       r.decision_p, r.gross_sharpe, r.span_start, s.sessions, s.d_s,
       s.influence_sessions, s.influence, s.influence_overlap_lags, s.influence_persistence_lags,
       r.evidence->'decision'->>'statistic' AS statistic
FROM research_run r
JOIN concept_registry c USING (concept_id)
LEFT JOIN research_run_series s USING (run_id)
WHERE r.vintage = $1 AND NOT (r.status = ANY($2::text[]))
  AND r.kind IN ('evidence', 'book_test', 'pod_book', 'subset_refit')
ORDER BY r.started_at, c.name
"""


_OTHER_VINTAGES_SQL = """
SELECT DISTINCT vintage FROM research_run
WHERE vintage <> $1 AND NOT (status = ANY($2::text[]))
  AND kind IN ('evidence', 'book_test', 'pod_book', 'subset_refit')
ORDER BY vintage
"""


def battery_refusals(
    record: dict | None,
    apr: dict,
    stepm_sha256: str,
    persistent: bool = False,
    studentize_mode: str = "draw",
) -> list[str]:
    """Why a StepM null-battery record does not attest this selection (empty: it does). A
    universe that holds a persistent attempt needs the persistent attestation."""
    if persistent and studentize_mode not in PERSISTENT_RECORD_STUDENTIZE:
        return [f"no battery attests {studentize_mode!r} with persistent attempts"]
    battery, studentize = (
        (PERSISTENT_BATTERY, PERSISTENT_RECORD_STUDENTIZE[studentize_mode])
        if persistent
        else (ATTESTED_BATTERY, studentize_mode)
    )
    if record is None:
        return ["no StepM null-battery record (--battery)"]
    out = []
    if record.get("battery") != battery:
        out.append(f"battery {record.get('battery')!r} is not the attested {battery}")
    if record.get("schema") != "stepm_null_battery_v1":
        out.append(f"battery schema {record.get('schema')!r} is not stepm_null_battery_v1")
    if record.get("complete") is not True:
        out.append("battery record covers only some cells")
    # type-strict: a float 4000.0 equals 4000 but would skip record_length_refusals
    if type(record.get("sessions")) is not int or record["sessions"] != REAL_SESSIONS:
        out.append(
            f"battery ran at {record.get('sessions')} sessions, not the real panel length "
            f"{REAL_SESSIONS} (owner decision 2026-10-27)"
        )
    if record.get("failures") != []:
        out.append(f"battery fails in gating cells {record.get('failures')}")
    if record.get("stepm_sha256") != stepm_sha256:
        out.append("battery ran on different StepM code")
    if record.get("studentize") != studentize:
        out.append(f"battery studentize {record.get('studentize')!r} is not {studentize!r}")
    for field, key in (("fwer", "fwer"), ("block_mean", "block_mean_sessions")):
        if record.get(field) != float(apr[f"alpha.selection.stepm.{key}"]):
            out.append(f"battery {field} {record.get(field)} is not the APR's")
    return out


_RESULT_FIELDS = ("snapshot_hash", "decision_t", "decision_p", "gross_sharpe", "span_start")


def split_missing_series(rows: list[dict]) -> tuple[list[dict], list[dict]]:
    """(rows without a series that are a gap, rows without one that are exempt).

    A row without a series leaves its max-t out of the StepM null, so it is a gap, with one
    exception (ledger 2026-11-22g): a real row killed before it recorded any outcome, which is the
    `research_run_real_spec_once` index's own predicate (status failed and every result field
    NULL). When a completed real row of the same spec hash and concept has a series, determinism
    makes the killed row's series equal to it, so the universe's maxima are unchanged. Such a row
    is exempt from the series gate and stays charged to the look count.
    """
    covered = {
        (r["spec_hash"], r["concept_id"])
        for r in rows
        if r["sessions"] is not None and r["mode"] == "real"
    }
    gaps, exempt = [], []
    for r in rows:
        if r["sessions"] is not None:
            continue
        killed = (
            r["mode"] == "real"
            and r["status"] == "failed"
            and all(r[f] is None for f in _RESULT_FIELDS)
        )
        if killed and (r["spec_hash"], r["concept_id"]) in covered:
            exempt.append(r)
        else:
            gaps.append(r)
    return gaps, exempt


# The battery whose complete record attests the plain StepM: the 20 cells of the 2026-11-23 run plus
# the plain daily family at every 1d horizon of the vintage (todo 669, ledger draft 2026-11-28c).
ATTESTED_BATTERY = "src.intelligence.research.null_battery_stepm"
# The battery whose complete record attests `stepm_persistent` over a universe with a persistent
# attempt (todo 669, ledger draft 2026-11-27b Part C).
PERSISTENT_BATTERY = "src.intelligence.research.null_battery_persistent_h5_stepm"
# The studentize mode a persistent universe is read with, to the mode its attesting record carries.
PERSISTENT_RECORD_STUDENTIZE = {
    "draw": "persistent",
    "draw_overlap_kappa": "persistent_overlap_kappa",
}


def is_persistent(row: dict) -> bool:
    """Scored on the persistent statistic, or carrying an influence series: a failed attempt's
    evidence may lack the statistic's name while its stored series (with its lags, migration 624)
    is still persistent and testable."""
    return row.get("statistic") == PERSISTENT_STATISTIC or row.get("influence") is not None


def attested_range_refusals(record: dict, rows: list[dict]) -> list[str]:
    """A persistent attestation covers the universes its cells simulated: no more persistent
    attempts, the overlap lags and no larger persistence lag than the record states."""
    rows = [r for r in rows if is_persistent(r)]
    out = []
    count = record.get("persistent_attempts")
    if count is None or len(rows) > count:
        out.append(f"{len(rows)} persistent attempts, the attestation simulated {count}")
    overlaps = set(record.get("overlap_lags") or [])
    if any(r.get("influence_overlap_lags") not in overlaps for r in rows):
        out.append(f"a persistent attempt's overlap lag is outside the attested {sorted(overlaps)}")
    ceiling = record.get("max_persistence_lag")
    if ceiling is None or any((r.get("influence_persistence_lags") or 0) > ceiling for r in rows):
        out.append(f"a persistent attempt's persistence lag exceeds the attested {ceiling}")
    return out


def attested_horizon_refusals(record: dict, horizons: list[int]) -> list[str]:
    """An attestation, plain or persistent, covers only the holding horizons its cells simulated
    (the record's `horizons`: the plain cell's one session and the plain daily family's, the
    vintage's 1d IC horizons when the battery ran, plus the persistent route's); an attempt at any
    other horizon is refused, and a record without `horizons` attests none (lead ruling 2026-11-28).
    """
    attested = set(record.get("horizons") or [])
    outside = sorted(set(horizons) - attested)
    if not outside:
        return []
    return [
        f"attempts at horizons {outside} sessions, the attestation simulated {sorted(attested)}"
    ]


def record_length_refusals(record: dict, calendar_sessions: int) -> list[str]:
    """An attestation covers only a record at least as long as the battery's panel (ledger
    2026-12-03f): `calendar_sessions` is the length of the union calendar StepM tests, built after
    the attempts are filtered. A battery whose `sessions` is not a whole number is refused by
    `battery_refusals`, so it adds nothing here."""
    attested = record.get("sessions")
    if not isinstance(attested, int) or isinstance(attested, bool):
        return []
    if calendar_sessions >= attested:
        return []
    return [
        f"the record spans {calendar_sessions} sessions, shorter than the battery's {attested}: "
        "an attestation longer than its record is anti-conservative (ledger 2026-12-03f)"
    ]


def persistent_refusal(rows: list[dict]) -> list[str]:
    """A persistent attempt is selected only on its stored influence series at its recorded lags;
    one without them is refused (the ledger refuses to write such a row, so this is a guard)."""
    broken = [
        r["run_id"]
        for r in rows
        if is_persistent(r)
        and (
            r.get("influence") is None
            or r.get("influence_overlap_lags") is None
            or r.get("influence_persistence_lags") is None
        )
    ]
    if not broken:
        return []
    return [f"{len(broken)} {PERSISTENT_STATISTIC} attempts lack their influence series or lags"]


def unflagged_refusal(rows: list[dict]) -> list[str]:
    """Every attempt must carry the registry's control flag (concept_registry.is_control):
    without it no attempt can be known to be a candidate, so the read refuses instead of
    assuming one (lead ruling 2026-12-06)."""
    unflagged = [r for r in rows if "is_control" not in r]
    if not unflagged:
        return []
    return [f"{len(unflagged)} charged attempts carry no is_control flag (concept_registry)"]


def selection_refusals(
    missing: list[dict], other_vintages: list[str], battery: list[str], rows: list[dict] = ()
) -> list[str]:
    """Every reason the selection set is not a result (empty: it is)."""
    out = [f"{len(missing)} charged runs have no series"] if missing else []
    out += unflagged_refusal(list(rows))
    out += persistent_refusal(list(rows))
    if other_vintages:
        out.append(
            f"charged runs on other vintages {other_vintages}: re-evaluation onto the extended "
            "vintage (E18) is not built"
        )
    return out + battery


def declaration_refusals(
    declared_n_looks: int | None,
    last_sessions: dict[int, dt.date] | None,
    counted: int,
    unstored: int = 0,
) -> list[str]:
    """Why the charged attempts are not the universe the ledger declares, as far as can be told
    before any series is read. `counted` is every charged row, exempt killed rows included: what
    the ledger's n_looks counts, less the `unstored` looks it charged outside the runner."""
    out = []
    if declared_n_looks is None:
        out.append("no declared look count (--declared-n-looks, from the ledger)")
    elif counted + unstored != declared_n_looks:
        beside = f" and {unstored} unstored looks" if unstored else ""
        out.append(f"{counted} counted attempts{beside}, the ledger declares {declared_n_looks}")
    if not last_sessions:
        out.append("no declared last sessions (--last-sessions, from the ledger)")
    return out


def last_session_refusals(
    rows: list[dict],
    horizons: list[int],
    last_sessions: dict[int, dt.date],
    named: tuple[str, dt.date] | None = None,
) -> list[str]:
    """Why the stored series are not the declared span: the series StepM tests for each attempt
    (`_column`) must end on the session declared for its holding horizon (checked per attempt,
    so one short or long series refuses), and the horizons present and declared must be the same set.
    `named` is the ledger's (spec_hash, last session) for one attempt, which is then checked against
    that session instead of its horizon's; unless exactly one attempt carries the spec_hash it
    exempts none.
    """
    out = []
    exempt = None
    if named:
        spec_hash, session = named
        matched = [k for k, r in enumerate(rows) if r.get("spec_hash") == spec_hash]
        if len(matched) != 1:
            out.append(
                f"{len(matched)} attempts with a series carry spec_hash {spec_hash}, "
                "the declaration names exactly one"
            )
        else:
            exempt = matched[0]
            last = _column(rows[exempt])[0].max().item()
            if last != session:
                out.append(f"the named attempt ends {last}, its declared last session is {session}")
    ends: dict[int, list[dt.date]] = {}
    for k, (row, horizon) in enumerate(zip(rows, horizons, strict=True)):
        found = ends.setdefault(horizon, [])  # the named attempt's horizon is still present
        if k != exempt:
            found.append(_column(row)[0].max().item())
    for horizon in sorted(ends.keys() | last_sessions.keys()):
        declared, found = last_sessions.get(horizon), ends.get(horizon)
        if declared is None:
            out.append(f"attempts at horizon {horizon} have no declared last session")
        elif found is None:
            out.append(f"no attempt at horizon {horizon}, which has a declared last session")
        elif wrong := [d for d in found if d != declared]:
            out.append(
                f"{len(wrong)} of {len(found)} series at horizon {horizon} do not end on the "
                f"declared {declared}: they end {min(wrong)} to {max(wrong)}"
            )
    return out


def parse_last_sessions(text: str) -> dict[int, dt.date]:
    """`1=YYYY-MM-DD,5=...` as {horizon in sessions: last stored session}."""
    out: dict[int, dt.date] = {}
    for pair in text.split(","):
        match = re.fullmatch(r"([1-9][0-9]*)=([0-9]{4}-[0-9]{2}-[0-9]{2})", pair)
        if not match:
            raise argparse.ArgumentTypeError(f"{pair!r} is not <horizon>=YYYY-MM-DD")
        horizon = int(match[1])
        if horizon in out:
            raise argparse.ArgumentTypeError(f"horizon {horizon} is named twice")
        try:
            out[horizon] = dt.date.fromisoformat(match[2])
        except ValueError as e:
            raise argparse.ArgumentTypeError(f"{pair!r}: {e}") from e
    return out


def parse_last_session_attempt(text: str) -> tuple[str, dt.date]:
    """`<spec_hash>=YYYY-MM-DD`: the full 64-hex spec_hash of one attempt and its last session."""
    match = re.fullmatch(r"([0-9a-f]{64})=([0-9]{4}-[0-9]{2}-[0-9]{2})", text)
    if not match:
        raise argparse.ArgumentTypeError(f"{text!r} is not <spec_hash>=YYYY-MM-DD")
    try:
        return match[1], dt.date.fromisoformat(match[2])
    except ValueError as e:
        raise argparse.ArgumentTypeError(f"{text!r}: {e}") from e


class _Once(argparse.Action):
    """Refuses a repeated flag: argparse would silently keep the last declaration."""

    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest) is not None:
            parser.error(f"{option_string} is given twice; it names exactly one attempt")
        setattr(namespace, self.dest, values)


def universe_matrix(rows: list[dict]) -> tuple[np.ndarray, np.ndarray]:
    """(calendar [S] datetime64[D], matrix [S, K]) over the union of the attempts' sessions;
    a session an attempt did not test is NaN, never filled."""
    columns = [_column(r) for r in rows]
    calendar = np.unique(np.concatenate([dates for dates, _ in columns]))
    matrix = np.full((len(calendar), len(rows)), np.nan)
    for k, (dates, values) in enumerate(columns):
        matrix[np.searchsorted(calendar, dates), k] = values
    return calendar, matrix


def _column(row: dict) -> tuple[np.ndarray, np.ndarray]:
    """(sessions, values) StepM tests for one attempt: a persistent attempt's influence series over
    its scored sessions (the series its statistic used, todo 669), any other attempt's D_s."""
    if is_persistent(row):
        return (
            np.asarray(row["influence_sessions"], dtype="datetime64[D]"),
            np.asarray(row["influence"], dtype=np.float64),
        )
    return np.asarray(row["sessions"], dtype="datetime64[D]"), np.asarray(
        row["d_s"], dtype=np.float64
    )


def run_stepm(
    rows: list[dict],
    matrix: np.ndarray,
    *,
    persistent: bool,
    studentize: str = "draw",
    horizons: list[int] | None = None,
    **common,
):
    """StepM over the universe `matrix` (universe_matrix of `rows`): `stepm_persistent` when the
    universe holds a persistent attempt, each tested at its stored lags, else the plain
    `stepm`. The one call build_report makes, so a test re-testing a stored series goes through
    the selection's own path."""
    if studentize != "draw":
        if horizons is None:
            raise ValueError(f"{studentize} needs each attempt's holding horizon")
        # a stored influence series keeps its recorded lags; a plain D_s overlaps by h - 1
        stored = [
            (
                (r["influence_overlap_lags"], r["influence_persistence_lags"])
                if is_persistent(r)
                else None
            )
            for r in rows
        ]
        return stepm_persistent(
            matrix,
            **overlap_studentization(horizons, stored),
            bias_correct=studentize == "draw_overlap_kappa",
            **common,
        )
    if not persistent:
        return stepm(matrix, **common)
    flags = np.array([is_persistent(r) for r in rows])
    return stepm_persistent(
        matrix,
        persistent=flags,
        overlap_lags=np.array(
            [r["influence_overlap_lags"] if f else 0 for r, f in zip(rows, flags)]
        ),
        persistence_lags=np.array(
            [r["influence_persistence_lags"] if f else 0 for r, f in zip(rows, flags)]
        ),
        **common,
    )


def horizon_sessions(spec_text: str, family_text_at) -> int:
    """The spec's holding horizon in sessions (a book's: the longest of its families'; a pod's:
    the longest of its member books'). `family_text_at(path)` reads any spec by path."""
    model = parse_spec_text(spec_text)
    if isinstance(model, PodBookSpec):
        return max(horizon_sessions(family_text_at(b.book), family_text_at) for b in model.books)
    if isinstance(model, BookSpec):
        return max(
            horizon_sessions(family_text_at(path), family_text_at) for path in model.families
        )
    return math.ceil(model.horizon / model.panel.analysis_bars_per_session)


def _git(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(root), *args], check=True, capture_output=True, text=True
    ).stdout


async def _load(dsn: str, vintage: str | None) -> tuple[list[dict], list[str], dict, str]:
    cfg = ConfigService(dsn)
    await cfg.initialize()
    try:
        apr = {k: await cfg.get(k) for k in APR_KEYS}
    finally:
        await cfg.close()
    missing = [k for k, v in apr.items() if v is None]
    if missing:
        raise SystemExit(f"APR keys missing: {missing}")
    vintage = vintage or str(apr["alpha.research.vintage_id"])
    conn = await connect_with_codecs(dsn)
    try:
        uncharged = list(UNCHARGED_STATUSES)
        rows = [dict(r) for r in await conn.fetch(_COUNTED_SQL, vintage, uncharged)]
        others = [r["vintage"] for r in await conn.fetch(_OTHER_VINTAGES_SQL, vintage, uncharged)]
    finally:
        await conn.close()
    return rows, others, apr, vintage


def _is_sweep_spec(spec_path: str) -> bool:
    """An IC sweep attempt (E21, services/ic_sweep_recorder.py) stores its canonical JSON spec in
    `spec_blob` under `SWEEP_SPEC_PATH_PREFIX`; every other attempt stores a git blob sha of a
    committed YAML spec."""
    return spec_path.startswith(f"{SWEEP_SPEC_PATH_PREFIX}/")


# the in-session clocks a sweep cell can run on: its `horizon` counts bars and its target stays
# in the session, so the cell holds for one session (lead ruling (a), intraday ledger draft)
_INTRADAY_SWEEP_TFS = frozenset({"5m", "15m", "1h"})


def _sweep_horizon(spec_blob: str) -> int:
    """The holding horizon in sessions of a sweep cell. On the 1d clock it is the spec's `horizon`;
    on an intraday clock `horizon` counts bars inside one session, so it is 1 session and the cell
    is attested by the battery's h1 cell. Any other or missing tf raises: a horizon read on the
    wrong clock would attest a cell against the wrong battery cell."""
    spec = json.loads(spec_blob)
    tf = spec.get("tf")
    if tf == "1d":
        return int(spec["horizon"])
    if tf in _INTRADAY_SWEEP_TFS:
        return 1
    raise ValueError(f"sweep cell tf {tf!r} has no session clock in select_books")


def attempt_universe(
    with_series: list[dict], root: Path
) -> tuple[list[int], np.ndarray, np.ndarray]:
    """(holding horizon in sessions of each attempt, calendar, [sessions, attempts] matrix) of
    the counted attempts that have a series: StepM's input as `build_report` reads it."""
    git = functools.cache(functools.partial(_git, root))
    horizons = [
        (
            _sweep_horizon(r["spec_blob"])
            if _is_sweep_spec(r["spec_path"])
            else horizon_sessions(
                git("cat-file", "-p", r["spec_blob"]),
                lambda path, c=r["code_commit"]: git("show", f"{c}:{path}"),
            )
        )
        for r in with_series
    ]
    calendar, matrix = universe_matrix(with_series)
    return horizons, calendar, matrix


async def build_report(
    dsn: str,
    vintage: str | None,
    battery: str | None,
    *,
    diagnostic: bool,
    declared_n_looks: int | None = None,
    last_sessions: dict[int, dt.date] | None = None,
    studentize: str = "draw",
    last_session_attempt: tuple[str, dt.date] | None = None,
    unstored_looks: int = 0,
) -> dict:
    """The selection report. Under a failed gate and not `diagnostic` it is the refusal alone
    ({"result": False, "refusals": [...]}); StepM is not computed for a selection that is not a
    result; so is a vintage with no counted attempt that has a series."""
    root = repo_root(Path.cwd())
    rows, others, apr, vintage = await _load(dsn, vintage)
    with_series = [r for r in rows if r["sessions"] is not None]
    missing, exempt = split_missing_series(rows)
    record = json.loads(Path(battery).read_text()) if battery else None
    persistent = any(is_persistent(r) for r in with_series)
    refusals = declaration_refusals(declared_n_looks, last_sessions, len(rows), unstored_looks)
    refusals += selection_refusals(
        missing,
        others,
        battery_refusals(
            record,
            apr,
            stepm_source_sha256(persistent, studentize),
            persistent,
            studentize,
        )
        + (attested_range_refusals(record, with_series) if persistent and record else []),
        rows,
    )
    if refusals and not diagnostic:
        return {"result": False, "refusals": refusals, "vintage": vintage}
    # a diagnostic read leaves out a persistent attempt it cannot test (refused above)
    with_series = [r for r in with_series if not persistent_refusal([r])]
    if not with_series:
        return {
            "result": False,
            "refusals": ["no counted attempt has a series"],
            "vintage": vintage,
        }
    horizons, calendar, matrix = attempt_universe(with_series, root)
    outside = []
    if last_sessions:
        outside = last_session_refusals(with_series, horizons, last_sessions, last_session_attempt)
    if record:
        outside += attested_horizon_refusals(record, horizons)
        outside += record_length_refusals(record, len(calendar))
    refusals += outside
    if outside and not diagnostic:
        return {"result": False, "refusals": refusals, "vintage": vintage}
    common = dict(
        block_mean=float(apr["alpha.selection.stepm.block_mean_sessions"]),
        max_horizon_sessions=max(horizons),
        reps=int(apr["alpha.selection.stepm.reps"]),
        # the unstored looks' equal share of the error rate is not StepM's to spend
        fwer=float(apr["alpha.selection.stepm.fwer"])
        * (1 - unstored_looks / (len(rows) + unstored_looks)),
        seed=int(apr["alpha.selection.stepm.seed"]),
    )
    out = run_stepm(
        with_series,
        matrix,
        persistent=persistent,
        studentize=studentize,
        horizons=horizons,
        **common,
    )
    # The correction ran over every attempt, controls included. Only a candidate can be
    # selected; a control is reported apart (lead ruling 2026-12-06).
    selected = [bool(s) for s in out.selected]
    controls = [k for k, r in enumerate(with_series) if r["is_control"]]
    candidates = [k for k, r in enumerate(with_series) if not r["is_control"]]
    by_expectation: dict[str, dict[str, int]] = {}
    for k in controls:
        counts = by_expectation.setdefault(
            with_series[k]["control_expectation"] or "unspecified", {"attempts": 0, "selected": 0}
        )
        counts["attempts"] += 1
        counts["selected"] += int(selected[k])
    report = {
        "result": not refusals,
        "refusals": refusals,
        "vintage": vintage,
        "declared_n_looks": declared_n_looks,
        "unstored_looks": unstored_looks,
        "studentize": studentize,
        "last_sessions": {h: str(d) for h, d in sorted((last_sessions or {}).items())},
        "last_session_attempt": (
            {last_session_attempt[0]: str(last_session_attempt[1])} if last_session_attempt else {}
        ),
        "attempts": len(with_series),
        "candidates": len(candidates),
        # Diagnostic subset refits are counted attempts too (design 7.1): they price the
        # correlation of a subset with its parent book, so StepM sees them.
        "subset_refits": sum(r["kind"] == "subset_refit" for r in with_series),
        "sessions": [str(calendar[0]), str(calendar[-1]), len(calendar)],
        # the record's length beside the battery's (ledger 2026-12-03f)
        "battery_sessions": record.get("sessions") if record else None,
        "fwer": out.fwer,
        "block_mean": out.block_mean,
        "reps": out.reps,
        "max_horizon_sessions": max(horizons),
        # Under a failed gate the set is not a selection: its key says so, so a reader that
        # skips "result" cannot take it for one.
        ("selection_set" if not refusals else "unattested_set"): [
            {
                "run_id": r["run_id"],
                "concept": r["concept"],
                "kind": r["kind"],
                "t": float(out.t[k]),
                "adjusted_p": float(out.adjusted_p[k]),
            }
            for k, r in enumerate(with_series)
            if selected[k] and not r["is_control"]
        ],
        "not_selected": len(candidates) - sum(selected[k] for k in candidates),
        # Controls never enter the set. They stay in the StepM universe (retained_in_universe):
        # the controls were tried, and a deliberately leaking series makes the family-wise
        # correction conservative for the real candidates.
        "controls": {
            "attempts": len(controls),
            "retained_in_universe": len(controls),
            "selected": sum(selected[k] for k in controls),
            "by_expectation": by_expectation,
            "concepts": [
                {
                    "run_id": with_series[k]["run_id"],
                    "concept": with_series[k]["concept"],
                    "kind": with_series[k]["kind"],
                    "control_expectation": with_series[k]["control_expectation"],
                    "t": float(out.t[k]),
                    "adjusted_p": float(out.adjusted_p[k]),
                }
                for k in controls
            ],
        },
        "exempt_killed_rows": [r["run_id"] for r in exempt],
        "missing_series": [
            {
                "run_id": r["run_id"],
                "concept": r["concept"],
                "kind": r["kind"],
                "status": r["status"],
            }
            for r in missing
        ],
    }
    return report


async def main(args: argparse.Namespace) -> int:
    if not args.diagnostic and (args.declared_n_looks is None or args.last_sessions is None):
        raise SystemExit(
            "selection is not a result: a counted read needs --declared-n-looks and "
            "--last-sessions, both from the ledger"
        )
    dsn = args.dsn or Settings().database_url.replace("postgresql+asyncpg://", "postgresql://")
    if not args.diagnostic:  # a counted read starts on a clean APR guard audit (todo 818 item 1b)
        check_apr_guard.require_clean_guard(dsn)
    report = await build_report(
        dsn,
        args.vintage,
        args.battery,
        diagnostic=args.diagnostic,
        declared_n_looks=args.declared_n_looks,
        last_sessions=args.last_sessions,
        studentize=args.studentize,
        last_session_attempt=args.last_session_attempt,
        unstored_looks=args.unstored_looks,
    )
    if not report["result"] and not args.diagnostic:
        raise SystemExit("selection is not a result: " + "; ".join(report["refusals"]))
    print(json.dumps(report, indent=2))
    return 0 if report["result"] else 3


def _count(text: str) -> int:
    value = int(text)
    if value < 0:
        raise argparse.ArgumentTypeError(f"{value} is negative")
    return value


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--vintage", default=None, help="default: APR alpha.research.vintage_id")
    parser.add_argument("--dsn", default=None)
    parser.add_argument(
        "--studentize",
        choices=("draw", *OVERLAP_STUDENTIZE),
        default="draw",
        help="must equal the battery record's (ledger draft 2026-12-14f)",
    )
    parser.add_argument("--battery", default=None, help="a complete StepM null-battery record")
    parser.add_argument(
        "--declared-n-looks",
        type=int,
        default=None,
        help="the ledger's total counted attempts; required for a counted read",
    )
    parser.add_argument(
        "--unstored-looks",
        type=_count,
        default=0,
        help="looks the ledger charged that have no stored series; part of --declared-n-looks",
    )
    parser.add_argument(
        "--last-sessions",
        type=parse_last_sessions,
        default=None,
        help="1=YYYY-MM-DD,5=...: the ledger's last stored session of each horizon; required "
        "for a counted read",
    )
    parser.add_argument(
        "--last-session-attempt",
        type=parse_last_session_attempt,
        action=_Once,
        default=None,
        help="<spec_hash>=YYYY-MM-DD: the ledger's own last stored session of one named attempt",
    )
    parser.add_argument(
        "--diagnostic",
        action="store_true",
        help="print the set even when a gate fails, marked result false (exit 3)",
    )
    return parser


if __name__ == "__main__":
    sys.exit(asyncio.run(main(_parser().parse_args())))
