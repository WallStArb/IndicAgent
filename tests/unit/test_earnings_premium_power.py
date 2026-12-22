"""The synthetic power of the earnings premium test: the analytic power agrees with a seeded draw."""

from __future__ import annotations

import pytest

from scripts.research.earnings_premium_power import (
    bar,
    date_cluster_report,
    detectable_bp,
    effective_clusters,
    power_at,
    report,
    simulated_power,
)


def test_bar_is_bonferroni_over_looks() -> None:
    assert bar(1899, 0.05, 36, estimated_sd=False) == pytest.approx(4.043, abs=1e-3)
    # an estimated sd needs a larger bar at 36 clusters
    assert bar(1899, 0.05, 36, estimated_sd=True) > bar(1899, 0.05, 36, estimated_sd=False)


@pytest.mark.parametrize("estimated_sd", [False, True])
def test_detectable_effect_has_the_stated_power(estimated_sd: bool) -> None:
    critical = bar(1899, 0.05, 36, estimated_sd=estimated_sd)
    mean = detectable_bp(150.0, 36, critical, estimated_sd=estimated_sd)
    assert power_at(mean, 150.0, 36, critical, estimated_sd=estimated_sd) == pytest.approx(0.8)
    # the queue's 50 percent figure: z x sd / sqrt(n)
    half = power_at(4.043 * 150 / 6, 150.0, 36, 4.043, estimated_sd=False)
    assert half == pytest.approx(0.5, abs=1e-3)


@pytest.mark.parametrize("estimated_sd", [False, True])
def test_analytic_power_matches_a_seeded_simulation(estimated_sd: bool) -> None:
    critical = bar(20, 0.05, 36, estimated_sd=estimated_sd)  # a relaxed bar the draws can resolve
    analytic = power_at(60.0, 150.0, 36, critical, estimated_sd=estimated_sd)
    drawn = simulated_power(60.0, 150.0, 36, critical, estimated_sd=estimated_sd, draws=200_000)
    assert drawn == pytest.approx(analytic, abs=0.01)


def test_report_counts_the_added_series() -> None:
    result = report(1897, 2, 36, [150.0], 70.0)
    assert result["looks"] == 1899
    assert len(result["rows"]) == 2
    assert result["rows"][0]["detectable_bp_at_80_percent"] == pytest.approx(122.1, abs=0.1)


def test_effective_clusters_shrink_with_adjacent_correlation() -> None:
    assert effective_clusters(2228, 0.0) == 2228
    assert effective_clusters(2228, 0.5) == round(2228 / 3)
    with pytest.raises(ValueError):
        effective_clusters(100, 1.0)


def test_date_clusters_detect_less_when_dates_are_correlated() -> None:
    result = date_cluster_report(1897, 2, 2228, [100.0], [0.0, 0.5], 70.0)
    known = [r for r in result["rows"] if r["sd_known"]]
    assert known[0]["detectable_bp_at_80_percent"] < known[1]["detectable_bp_at_80_percent"]
    # independent dates at sd 100 bp: (4.043 + 0.842) x 100 / sqrt(2228)
    assert known[0]["detectable_bp_at_80_percent"] == pytest.approx(10.3, abs=0.2)
