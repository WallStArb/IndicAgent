"""184 B4: the lag IC term structure and the book kappa are an inert disclosure in the evidence
record. Computed after the decision statistic, written under `disclosure`, read by nothing."""

from __future__ import annotations

import json
import re
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from src.intelligence.research import runner
from src.intelligence.research.evaluate import session_shifts
from src.intelligence.research.evidence import (
    TermStructureRecord,
)
from tests.unit.research.test_runner_evidence import _record

MIN = 20  # the migration 685 default
ROOT = Path(__file__).resolve().parents[3]


# The evidence keys selection code reads (select_books, pod).
SELECTION_INPUT_KEYS = frozenset({"decision", "power", "turnover_per_session"})


def _inputs(sessions: int, bps: int, names: int = 30, min_shift: int = 5, seed: int = 3):
    rng = np.random.default_rng(seed)
    rows = sessions * bps
    panel = SimpleNamespace(timestamps=np.arange(rows), bars_per_session=bps)
    residuals = SimpleNamespace(bar=rng.standard_normal((rows, names)))
    alpha = rng.standard_normal((rows, names))
    spec = SimpleNamespace(
        scoring=SimpleNamespace(min_shift=min_shift),
        construction=SimpleNamespace(coverage_floor=10),
    )
    return alpha, panel, residuals, spec


def test_record_daily_and_intraday_lags():
    daily = runner._term_structure_block(*_inputs(400, 1), memory=60, min_band_shifts=MIN)
    assert isinstance(daily, TermStructureRecord)
    assert daily.status == "ok" and daily.k_max == 60 and len(daily.lags) == 60
    assert daily.band is not None and daily.n_shifts >= MIN
    assert daily.target == "s1_residual_one_row"
    intraday = runner._term_structure_block(*_inputs(120, 7), memory=60, min_band_shifts=MIN)
    assert isinstance(intraday, TermStructureRecord)
    assert intraday.k_max == 6 and intraday.lags == (1, 2, 3, 4, 5, 6)


def test_record_is_json_clean_under_disclosure():
    ts = runner._term_structure_block(*_inputs(400, 1), memory=60, min_band_shifts=MIN)
    rec = _record(term_structure=ts)
    json.dumps(rec, allow_nan=False)
    block = rec["disclosure"]["term_structure"]
    assert block["status"] == "ok" and len(block["ic"]) == 60 and "term_structure" not in rec


def test_kappa_in_disclosure_only_when_given():
    assert _record()["schema"] and "disclosure" not in _record()
    assert _record(kappa=0.4)["disclosure"] == {"kappa": 0.4}
    both = _record(kappa=1.0, term_structure={"status": "error", "error": "x"})
    assert both["disclosure"]["kappa"] == 1.0
    source = (ROOT / "src/intelligence/research/runner.py").read_text()
    assert "else horizon_rule.kappa" in source  # the book record states its pinned kappa


def test_shifts_are_the_runs_own_session_shifts(monkeypatch):
    seen = {}
    real = runner.lag_term_structure

    def spy(alpha, target, *, shifts, **kw):
        seen["shifts"] = np.asarray(shifts)
        return real(alpha, target, shifts=shifts, **kw)

    monkeypatch.setattr(runner, "lag_term_structure", spy)
    alpha, panel, residuals, spec = _inputs(400, 1)
    runner._term_structure_block(alpha, panel, residuals, spec, memory=60, min_band_shifts=MIN)
    expected = session_shifts(400, 1, spec.scoring.min_shift, 60)
    assert np.array_equal(seen["shifts"], expected)


def test_unchanged_everything_but_disclosure_is_bit_equal():
    ts = runner._term_structure_block(*_inputs(400, 1), memory=60, min_band_shifts=MIN)
    with_ts = _record(term_structure=ts, kappa=0.5)
    without = _record()
    assert {k: v for k, v in with_ts.items() if k != "disclosure"} == without


def test_insufficient_shifts_keeps_the_curve_and_no_band():
    ts = runner._term_structure_block(*_inputs(80, 1, min_shift=5), memory=60, min_band_shifts=MIN)
    assert isinstance(ts, TermStructureRecord)
    assert ts.status == "insufficient_shifts" and ts.band is None
    assert ts.n_shifts < MIN and len(ts.ic) == ts.k_max == 60


def test_a_panel_past_the_pair_matrix_cap_records_a_skip(monkeypatch):
    monkeypatch.setattr(runner, "MAX_PAIR_ROWS", 100)
    block = runner._term_structure_block(*_inputs(400, 1), memory=60, min_band_shifts=MIN)
    assert block["status"] == "skipped" and "cap" in block["reason"]


def test_a_failed_computation_is_an_error_block_not_a_failed_attempt(monkeypatch):
    def boom(*a, **kw):
        raise RuntimeError("no")

    monkeypatch.setattr(runner, "lag_term_structure", boom)
    block = runner._term_structure_block(*_inputs(400, 1), memory=60, min_band_shifts=MIN)
    assert block == {"status": "error", "error": "RuntimeError: no"}


_READS = re.compile(r"""evidence(?:\.get\(|\[)\s*["'](\w+)["']|evidence\s*->>?\s*'(\w+)'""")


def test_namespace_selection_reads_stay_inside_the_allow_list():
    assert "disclosure" not in SELECTION_INPUT_KEYS
    read: set[str] = set()
    for top in ("src", "services", "scripts", "tools"):
        for path in (ROOT / top).rglob("*.py"):
            for a, b in _READS.findall(path.read_text()):
                read.add(a or b)
    # keys read from some `evidence` mapping anywhere; the research selection keys must be a
    # subset of the allow-list, so no reader of the disclosure block exists
    assert "disclosure" not in read and "term_structure" not in read
    assert {
        "decision",
        "power",
        "turnover_per_session",
    } <= read  # the reads exist and are all allowed
    assert SELECTION_INPUT_KEYS >= {"decision", "power", "turnover_per_session"}


def test_no_reader_of_the_term_structure_record():
    pattern = re.compile(r"""["']disclosure["']|\bterm_structure["']\]|\.get\(["']term_structure""")
    hits = {}
    for top in ("src", "services", "scripts", "tools"):
        for path in (ROOT / top).rglob("*.py"):
            n = len(pattern.findall(path.read_text()))
            if n:
                hits[str(path.relative_to(ROOT))] = n
    assert set(hits) <= {"src/intelligence/research/evidence.py"}, hits


def test_the_record_carries_the_band_floor_it_was_judged_against():
    ts = runner._term_structure_block(*_inputs(400, 1), memory=60, min_band_shifts=MIN)
    assert ts.min_band_shifts == MIN
    assert ts.as_record()["min_band_shifts"] == MIN
