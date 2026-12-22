"""Synthetic power of the earnings announcement premium test; no database, no real return.

The test statistic of the preregistration draft (`docs/plans/2026-12-18-earnings-announcement-premium-prereg-draft.md`,
section 5) is the mean excess return of the announcement window over quarterly clusters, one-sided,
judged at the bar a Bonferroni correction over all counted looks sets: alpha = 0.05 / looks. This
script reports the smallest true mean (in basis points over the 3-session window) that the design
detects at 80 percent power, and the power at given true means, under stated assumptions:

- the cluster means are independent normal with a known per-cluster sd (the queue's assumption, 1.5
  percent = 150 bp, never measured);
- "z bar": the cluster-mean statistic is compared with the normal quantile of alpha (the sd is taken
  as known), or with the Student t quantile on clusters - 1 degrees of freedom (the sd is estimated
  from the 36 clusters, which a real test must do);
- Bonferroni is the upper bound on the bar: StepM prices correlated cells below it.

A seeded Monte Carlo at a relaxed alpha checks the analytic function. Run:

    .venv/bin/python -m scripts.research.earnings_premium_power
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence

import numpy as np
from scipy import optimize, stats

POWER = 0.8
SEED = 20261222


def bar(looks: int, family_alpha: float, clusters: int, *, estimated_sd: bool) -> float:
    """The one-sided critical value for alpha = family_alpha / looks."""
    alpha = family_alpha / looks
    if estimated_sd:
        return float(stats.t.isf(alpha, clusters - 1))
    return float(stats.norm.isf(alpha))


def power_at(
    mean_bp: float, sd_bp: float, clusters: int, critical: float, *, estimated_sd: bool
) -> float:
    """P(statistic > critical) when the true cluster mean is `mean_bp`."""
    shift = mean_bp * np.sqrt(clusters) / sd_bp
    if estimated_sd:
        return float(stats.nct.sf(critical, clusters - 1, shift))
    return float(stats.norm.sf(critical - shift))


def detectable_bp(
    sd_bp: float, clusters: int, critical: float, *, estimated_sd: bool, power: float = POWER
) -> float:
    """The smallest true mean with `power` at the critical value."""

    def gap(mean_bp: float) -> float:
        return power_at(mean_bp, sd_bp, clusters, critical, estimated_sd=estimated_sd) - power

    return float(optimize.brentq(gap, 0.0, 100.0 * sd_bp))


def simulated_power(
    mean_bp: float,
    sd_bp: float,
    clusters: int,
    critical: float,
    *,
    estimated_sd: bool,
    draws: int,
    seed: int = SEED,
) -> float:
    """Monte Carlo power with the same statistic, from a fixed seed (a check, not the answer)."""
    rng = np.random.default_rng(seed)
    sample = rng.normal(mean_bp, sd_bp, size=(draws, clusters))
    scale = sample.std(axis=1, ddof=1) if estimated_sd else sd_bp
    statistic = sample.mean(axis=1) * np.sqrt(clusters) / scale
    return float(np.mean(statistic > critical))


def report(
    prior_looks: int, added_series: int, clusters: int, sds_bp: Sequence[float], prior_bp: float
) -> dict:
    looks = prior_looks + added_series
    rows = []
    for estimated_sd in (False, True):
        critical = bar(looks, 0.05, clusters, estimated_sd=estimated_sd)
        for sd_bp in sds_bp:
            rows.append(
                {
                    "sd_known": not estimated_sd,
                    "critical_value": round(critical, 3),
                    "cluster_sd_bp": sd_bp,
                    "detectable_bp_at_80_percent": round(
                        detectable_bp(sd_bp, clusters, critical, estimated_sd=estimated_sd), 1
                    ),
                    f"power_at_{prior_bp:g}_bp": round(
                        power_at(prior_bp, sd_bp, clusters, critical, estimated_sd=estimated_sd), 6
                    ),
                }
            )
    return {
        "looks": looks,
        "clusters": clusters,
        "family_alpha": 0.05,
        "bonferroni_alpha": 0.05 / looks,
        "rows": rows,
    }


def effective_clusters(clusters: int, rho: float) -> int:
    """Independent-equivalent count of `clusters` whose means follow an AR(1) with lag-1
    correlation `rho`: n (1 - rho) / (1 + rho), the variance inflation of the mean. rho 0 keeps n.
    """
    if not 0.0 <= rho < 1.0:
        raise ValueError(f"rho must be in [0, 1), got {rho}")
    return max(3, round(clusters * (1.0 - rho) / (1.0 + rho)))


def date_cluster_report(
    prior_looks: int,
    added_series: int,
    dates: int,
    sds_bp: Sequence[float],
    rhos: Sequence[float],
    prior_bp: float,
) -> dict:
    """Power when the clusters are distinct announcement dates: for each lag-1 correlation of
    adjacent dates' means (market-wide moves and the overlap of 3-session windows persist across
    adjacent dates), the effective count and the detectable true mean at 80 percent power."""
    looks = prior_looks + added_series
    rows = []
    for rho in rhos:
        effective = effective_clusters(dates, rho)
        for estimated_sd in (False, True):
            critical = bar(looks, 0.05, effective, estimated_sd=estimated_sd)
            for sd_bp in sds_bp:
                rows.append(
                    {
                        "rho": rho,
                        "effective_clusters": effective,
                        "sd_known": not estimated_sd,
                        "critical_value": round(critical, 3),
                        "date_cluster_sd_bp": sd_bp,
                        "detectable_bp_at_80_percent": round(
                            detectable_bp(sd_bp, effective, critical, estimated_sd=estimated_sd), 1
                        ),
                        f"power_at_{prior_bp:g}_bp": round(
                            power_at(
                                prior_bp, sd_bp, effective, critical, estimated_sd=estimated_sd
                            ),
                            4,
                        ),
                    }
                )
    return {"looks": looks, "dates": dates, "rows": rows}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--prior-looks", type=int, default=1897)
    parser.add_argument("--added-series", type=int, default=2)
    parser.add_argument("--clusters", type=int, default=36)
    parser.add_argument("--sd-bp", type=float, nargs="+", default=[100.0, 150.0, 200.0])
    parser.add_argument("--prior-bp", type=float, default=70.0)
    parser.add_argument(
        "--date-clusters",
        type=int,
        default=0,
        help="instead, report power with this many announcement dates as clusters",
    )
    parser.add_argument("--rho", type=float, nargs="+", default=[0.0, 0.3, 0.5, 0.67])
    parser.add_argument(
        "--check-draws",
        type=int,
        default=0,
        help="also print analytic vs seeded-simulation power at alpha 0.05 / 20 (a self-check)",
    )
    args = parser.parse_args(argv)
    if args.check_draws:
        critical = bar(20, 0.05, args.clusters, estimated_sd=True)
        sd_bp = args.sd_bp[0]
        print(
            "check at alpha 0.0025, estimated sd:",
            round(power_at(args.prior_bp, sd_bp, args.clusters, critical, estimated_sd=True), 4),
            "analytic;",
            round(
                simulated_power(
                    args.prior_bp,
                    sd_bp,
                    args.clusters,
                    critical,
                    estimated_sd=True,
                    draws=args.check_draws,
                ),
                4,
            ),
            "simulated",
        )
    if args.date_clusters:
        result = date_cluster_report(
            args.prior_looks,
            args.added_series,
            args.date_clusters,
            args.sd_bp,
            args.rho,
            args.prior_bp,
        )
        print(json.dumps(result, indent=1))
        return 0
    print(
        json.dumps(
            report(args.prior_looks, args.added_series, args.clusters, args.sd_bp, args.prior_bp),
            indent=1,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
