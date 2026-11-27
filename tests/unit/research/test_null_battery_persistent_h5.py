"""The horizon-5 persistent route's cells and certificate (todo 669): what the module defines, that it
does not move the recorded cells, that the candidate is not admitted, and that its cells are scored
with the persistence-widened statistic."""

from __future__ import annotations

import dataclasses

import numpy as np
import pytest

from src.intelligence.research import null_battery_persistent as base
from src.intelligence.research import null_battery_persistent_adjusted as adjusted
from src.intelligence.research import null_battery_persistent_h5 as h5
from src.intelligence.research.null_battery import MEASURED_STATIC_CELL_SD


def test_seven_cells_five_persistence_one_static_one_hostile_diagnostic() -> None:
    cells = h5.scenarios()
    assert [c.name for c in cells] == [
        "f1d_h5_tau1",
        "f1d_h5_tau5",
        "f1d_h5_tau20",
        "f1d_h5_tau60",
        "f1d_h5_tau200",
        "f1d_h5_static_tau200",
        "hostile_h5_tau200",
    ]
    assert {c.name for c in cells if c.name in h5.DIAGNOSTIC_CELLS} == {"hostile_h5_tau200"}
    assert len({c.certificate for c in cells}) == 1


def test_the_candidate_certificate_names_the_route_the_note_describes() -> None:
    cert = h5.candidate_certificate()
    assert (cert.identity, cert.source_tf, cert.book_tf, cert.horizon) == ("feature", "1d", "1d", 5)
    assert (cert.combiner, cert.smoothing_half_life, cert.max_gap_rows) == (
        "equal_weight",
        None,
        None,
    )
    assert cert.statistic == "e17_persistent"
    assert cert.source_memory_bars_max == h5.MEMORY_BOUND_BARS >= 312


def test_the_candidate_is_not_admitted_until_a_block_pair_is_bound() -> None:
    cert = h5.candidate_certificate()
    assert cert not in base.PASSING_CERTIFICATES
    request = base.CertificateRequest(
        **{
            f.name: getattr(cert, f.name)
            for f in dataclasses.fields(base.CertificateRequest)
            if f.name != "source_memory_bars"
        },
        source_memory_bars=21,
    )
    with pytest.raises(base.NotCertified):
        base.admit(request)


def test_a_statistic_mismatch_refuses_an_otherwise_passing_route() -> None:
    passing = base.PASSING_CERTIFICATES[0]
    fields = {
        f.name: getattr(passing, f.name)
        for f in dataclasses.fields(base.CertificateRequest)
        if f.name not in ("source_memory_bars", "statistic")
    }
    base.admit(base.CertificateRequest(**fields, source_memory_bars=10))  # the e17 request passes
    with pytest.raises(base.NotCertified):
        base.admit(
            base.CertificateRequest(**fields, source_memory_bars=10, statistic="e17_persistent")
        )


def test_every_recorded_cell_keeps_its_horizon_one_panel_and_position() -> None:
    cells = base.scenarios()
    assert len(cells) == 39
    assert all(c.certificate.horizon == 1 and c.certificate.statistic == "e17" for c in cells)
    assert all(base._daily_scenario(c).horizon == 1 for c in cells if c.book_bars_per_session == 1)
    assert all(base._daily_scenario(c).horizon == 5 for c in h5.scenarios())


def test_the_static_gate_reads_the_h5_cells_and_is_zero_until_a_stress_cell_has_passed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cert = h5.candidate_certificate()
    assert base.static_gate([cert]).static_sd == (0.0,)
    monkeypatch.setattr(h5, "PASSED_STRESS_CELLS", frozenset({"f1d_h5_static_tau200"}))
    assert base.static_gate([cert]).static_sd == (2 * MEASURED_STATIC_CELL_SD,)
    # a route with no cells in either module still gates at 0, and the recorded gate does not move
    assert base.static_gate().static_sd == base.static_gate(base.PASSING_CERTIFICATES).static_sd


def test_the_hostile_diagnostic_never_lifts_the_gate(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(h5, "PASSED_STRESS_CELLS", frozenset({"hostile_h5_tau200"}))
    assert base.static_gate([h5.candidate_certificate()]).static_sd == (0.0,)


def test_an_h5_cell_is_scored_with_the_persistence_widened_statistic() -> None:
    cell = dataclasses.replace(h5.scenarios()[4], sessions=1600, names=20)  # f1d_h5_tau200, small
    via_base = base.simulate_detail(cell, 7)
    assert via_base == adjusted.simulate_detail(cell, 7)
    assert set(via_base) == {"member", "book_equal"}
    assert all(n > 100 for _, _, n in via_base.values())


def test_a_horizon_one_cell_still_takes_the_certified_statistic() -> None:
    cell = dataclasses.replace(base.scenarios()[1], sessions=1600, names=20)
    assert base.simulate_detail(cell, 7) != adjusted.simulate_detail(cell, 7)


def test_the_stepm_level_cell_yields_six_series_with_the_route_s_lags() -> None:
    from src.intelligence.research import null_battery_persistent_h5_stepm as cell
    from src.intelligence.statistics.stepm_persistent import stepm_persistent

    sc = dataclasses.replace(cell.scenarios()[0], sessions=1600, names=40)
    series, lags = cell.simulate_series_lags(sc, 5)
    assert sorted(series) == [f"{p}_tau{t}" for p in ("core", "primary") for t in (20, 200, 60)]
    assert all(q == 4 and persistence >= 0 for q, persistence in lags.values())
    arms = sorted(series)
    out = stepm_persistent(
        np.column_stack([series[a] for a in arms]),
        overlap_lags=[lags[a][0] for a in arms],
        persistence_lags=[lags[a][1] for a in arms],
        block_mean=20.0,
        max_horizon_sessions=cell.MAX_HORIZON_SESSIONS,
        reps=20,
        fwer=0.05,
        seed=1,
    )
    assert out.t.shape == (6,)


def test_the_driver_runs_the_persistent_stepm_cell_end_to_end() -> None:
    from scripts.research.stepm_null_battery import simulate_stepm, summarize
    from src.intelligence.research import null_battery_persistent_h5_stepm as cell

    sc = dataclasses.replace(cell.scenarios()[0], sessions=1600, names=40)
    name, hit, p = simulate_stepm((cell.__name__, sc, 3, 20, 20.0, 0.05, "persistent"))
    assert name == "stepm_h5_hb6" and isinstance(hit, bool) and 0.0 <= p <= 1.0
    row = summarize("stepm_h5_hb6", [True] * 67 + [False] * 933, 0.05, frozenset(), 1 - 0.01 / 1)
    assert row["bound"] == 67 and row["holds"]


def test_a_persistent_result_is_a_timing_result_that_carries_its_persistence_lag() -> None:
    from src.intelligence.research import null_battery_persistent_h5_stepm as cell
    from src.intelligence.research.timing import TimingResult
    from src.intelligence.research.timing_persistence import PersistentTimingResult

    sc = dataclasses.replace(cell.scenarios()[0], sessions=1600, names=40)
    _, lags = cell.simulate_series_lags(sc, 5)
    assert issubclass(PersistentTimingResult, TimingResult)
    assert max(p for _, p in lags.values()) > 0, "tau 200 weights must show persistence"


def test_the_persistent_attestation_hashes_every_module_the_procedure_runs(monkeypatch) -> None:
    from scripts.research import stepm_null_battery as driver

    before = driver.stepm_source_sha256(persistent=True)
    assert before != driver.stepm_source_sha256()
    assert "src.intelligence.statistics.hac_persistence" in driver._PERSISTENT_STEPM_MODULES
    assert "src.intelligence.statistics.bootstrap" in driver._PERSISTENT_STEPM_MODULES
