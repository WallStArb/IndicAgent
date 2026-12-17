"""The evidence record (evidence framework section 5, D-09, methodology-change-ledger E16, E17).

The decision block is the E17 statistic: the one-sided HAC t of the timing P&L (weights against
returns net of the memory-lagged cell mean), the memory L and history floor it used, its mean, HAC standard error, p, lag and session count, and
its annualized Sharpe. The shift-null readout (excess Sharpe over the null median, bootstrap
interval, permutation p, per-period estimates, shape) is kept as a diagnostic block. Also:
power (None for an evidence run, D-21), coverage, turnover and a cost band, the resolution
time the decision Sharpe implies, the hashes and the guard summary. No token: an evidence run
gates nothing. A book test adds its screen outcome (decision p against alpha / M), and a scored
record may carry its segment disclosure table (todo 747, from v5; `segments_of` reads it).

Turnover and the cost band are diagnostics only, never a gate (standing directive; family 1
prereg section 4). Every value goes through ledger.jsonable, so NaN becomes null and numpy
types become plain Python.
"""

from __future__ import annotations

import dataclasses
import math
from collections.abc import Mapping
from typing import Any

import numpy as np
from scipy.stats import norm

from src.intelligence.research.evaluate import SESSIONS_PER_YEAR, EvaluationResult
from src.intelligence.research.guards import IntegrityReport
from src.intelligence.research.ledger import jsonable
from src.intelligence.research.spec import CostSpec
from src.intelligence.research.timing import TimingResult
from src.intelligence.statistics.hac import HacTestResult

# v6: optional `disclosure` block (184 B4: lag term structure and book kappa; record only, nothing
# reads it); v5: optional segment disclosure (todo 747); v4: E17 static-size precondition; v3: E17 statistic;
# v2: E16
SCHEMA = "research_evidence_v6"
_SEGMENTS_SINCE = 5  # the first schema version that can carry a `segments` key
_BPS = 1e-4  # one basis point
TERM_STRUCTURE_MIN_BAND_SHIFTS_KEY = (
    "alpha.research.term_structure.min_band_shifts"  # migration 685
)
# Selection code (select_books, pod) never reads the `disclosure` block: a reader of it would turn a
# disclosure into an uncounted look (design section 9 row 1; test_term_structure_record.py).
# The same holds for the optional top-level `shift_test` (184 B8b): written only when a run uses an
# economic member, absent otherwise, so a record without one is bit-identical and the schema
# version does not move; nothing reads it.
SHIFT_ONE_SESSION = "one_session"


@dataclasses.dataclass(frozen=True)
class TermStructureRecord:
    """A member's lag IC term structure on the one-row S1 residual target, with its joint band over
    the run's own session shifts. `status` is "ok" or "insufficient_shifts" (fewer than
    the APR band floor of usable shifts: the curve is kept, the band is null); a failed computation is
    `{"status": "error", ...}` built by the runner, never a failed attempt."""

    status: str
    lags: tuple[int, ...]
    ic: tuple[float | None, ...]
    band: float | None
    band_level: float
    n_shifts: int
    k_max: int
    target: str = "s1_residual_one_row"

    def as_record(self) -> dict:
        return dataclasses.asdict(self)


def resolution_years(estimate: float | None) -> float | None:
    """Years of data for 80% power at one-sided 0.05 on an annualized excess Sharpe
    (evidence framework section 2): ((z_0.95 + z_0.80) / e)^2. None unless e is finite and > 0."""
    if estimate is None or not math.isfinite(estimate) or estimate <= 0:
        return None
    return float(((norm.ppf(0.95) + norm.ppf(0.80)) / estimate) ** 2)


def turnover_per_session(
    weights: np.ndarray, has_position: np.ndarray, trade: np.ndarray, bars_per_session: int
) -> float:
    """Mean traded notional per scored session. Each row's book is opened and closed within
    its horizon, so a row with a position trades 2 * sum_i |w[t, i]|; rows are summed per
    session and averaged over the sessions that have any scored row."""
    per_row = np.where(has_position & trade, 2.0 * np.abs(weights).sum(axis=1), 0.0)
    per_session = per_row.reshape(-1, bars_per_session).sum(axis=1)
    scored = trade.reshape(-1, bars_per_session).any(axis=1)
    return float(per_session[scored].mean()) if scored.any() else float("nan")


def coverage_summary(report: IntegrityReport, alpha: np.ndarray, trade: np.ndarray) -> dict:
    """Coverage over scored rows where any alpha is finite."""
    rows = trade & np.isfinite(alpha).any(axis=1)
    cov = report.coverage[rows]
    cov = cov[np.isfinite(cov)]
    return {
        "mean": float(cov.mean()) if cov.size else None,
        "p05": float(np.percentile(cov, 5)) if cov.size else None,
        "min": float(cov.min()) if cov.size else None,
        "rows_with_position": int(rows.sum()),
        "mean_finite_names": (
            float(np.isfinite(alpha[rows]).sum(axis=1).mean()) if rows.any() else None
        ),
    }


def _shift_null(res: EvaluationResult | None, n_shifts: int, sub_periods) -> dict | None:
    """The shift-null readout, a diagnostic since E16 (None when no shift was admissible)."""
    if res is None:
        return None
    return {
        "estimate": float(res.excess[0]),
        "bootstrap_se": None if res.excess_se is None else float(res.excess_se[0]),
        "bootstrap_ci": res.excess_ci[0],
        "permutation_p": float(res.adjusted_p[0]),
        "sharpe_observed": float(res.sharpe_obs[0]),
        "null_median_sharpe": float(np.median(res.sharpe_null[:, 0])),
        "per_period": [
            {"start": a, "end": b, "mean_session_excess": res.sub_period_excess[0, j]}
            for j, (a, b) in enumerate(sub_periods)
        ],
        "shape": res.diagnostics,
        "n_shifts": n_shifts,
    }


def shift_test_record(base: HacTestResult, shifted: HacTestResult) -> dict:
    """The one-session shift test (184 B8b): the E17 statistic of the same book with every economic
    release moved one NYSE session later, and its change from the unshifted run's. A diagnostic
    beside the verdict; the decision block and every other field are the unshifted run's."""
    return {
        "shift": SHIFT_ONE_SESSION,
        "t": shifted.t,
        "p": shifted.p,
        "mean": shifted.mean,
        "delta_t": shifted.t - base.t,
        "delta_mean": shifted.mean - base.mean,
    }


def evidence_record(
    timing: TimingResult,
    shift_null: EvaluationResult | None,
    *,
    kind: str,
    subject: str,
    n_shifts: int,
    power: dict | None,
    static_sizes: dict,
    coverage: dict,
    turnover: float,
    costs: CostSpec,
    hashes: dict,
    guards: dict,
    sub_periods,
    screen: dict | None = None,
    data_quality: dict | None = None,
    segments: dict | None = None,
    term_structure: TermStructureRecord | dict | None = None,
    kappa: float | None = None,
    shift_test: dict | None = None,
) -> dict:
    """The E17 record: the decision statistic is the HAC timing t; the shift null is kept as
    a diagnostic block. `segments` is the disclosure table (segments.segments_record), written
    only when given: None leaves the key absent, never a null or an empty table. `term_structure`
    and `kappa` are written under `disclosure` (184 B4), only when given; nothing reads them.
    `shift_test` (`shift_test_record`) is written at the top level only when given."""
    h = timing.hac
    record = {
        "schema": SCHEMA,
        "kind": kind,
        "subject": subject,
        "decision": {
            "statistic": "hac_timing_t_e17",
            "memory_sessions": timing.memory_sessions,
            "min_history_sessions": timing.min_history_sessions,
            "mean_session_pnl": h.mean,
            "se": h.se,
            "t": h.t,
            "p": h.p,
            "lag": h.lag,
            "n_sessions": h.n,
            "warmup_sessions": timing.warmup_sessions,
            "annualized_sharpe": timing.annualized_sharpe,
        },
        "shift_null": _shift_null(shift_null, n_shifts, sub_periods),
        "power": power,
        "static_sizes": static_sizes,
        "coverage": coverage,
        "turnover_per_session": turnover,
        "cost_band": {
            "bps_low": costs.bps_low,
            "bps_high": costs.bps_high,
            "annual_drag_low": turnover * costs.bps_low * _BPS * SESSIONS_PER_YEAR,
            "annual_drag_high": turnover * costs.bps_high * _BPS * SESSIONS_PER_YEAR,
            "diagnostic_only": True,
        },
        "resolution_years_80pct_power": resolution_years(timing.annualized_sharpe),
        "hashes": hashes,
        "guards": guards,
    }
    if screen is not None:
        record["screen"] = screen
    if data_quality is not None:  # D0 labels (D-04); absent for a snapshot captured before todo 501
        record["data_quality"] = data_quality
    if segments is not None:  # disclosure only; nothing in the decision block reads it
        record["segments"] = segments
    disclosure: dict[str, Any] = {}
    if term_structure is not None:
        disclosure["term_structure"] = (
            term_structure.as_record()
            if isinstance(term_structure, TermStructureRecord)
            else term_structure
        )
    if kappa is not None:
        disclosure["kappa"] = float(kappa)
    if disclosure:
        record["disclosure"] = disclosure
    if shift_test is not None:
        record["shift_test"] = shift_test
    return jsonable(record)


def segments_of(record: Mapping[str, Any]) -> dict | None:
    """The record's segment disclosure table, or None when it has none. A record from before v5
    (or a v5 record scored without the table) has no `segments` key and reads as absent, never as
    a table of zero segments. A block the runner could not build is `{"error": ...}` (a failed
    table never fails the attempt), returned as stored. A pre-v5 record carrying the key is
    malformed and refuses."""
    if "segments" not in record:
        return None
    schema = str(record.get("schema", ""))
    prefix = "research_evidence_v"
    version = schema[len(prefix) :]
    if not (schema.startswith(prefix) and version.isdigit() and int(version) >= _SEGMENTS_SINCE):
        raise ValueError(f"a {schema!r} record cannot carry segments (they start at v5)")
    segments = record["segments"]
    if not isinstance(segments, dict):
        raise ValueError(f"a record's segments block must be an object, got {type(segments)}")
    return segments
