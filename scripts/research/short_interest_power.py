"""Synthetic power of the short interest family (todo 736); no database, no real return.

A member's decision statistic is judged at the bar a Bonferroni correction over all counted looks
sets (alpha = 0.05 / looks, one-sided). StepM prices correlated cells below Bonferroni, so the
bar here is an upper bound. The script reports the smallest true annualised Sharpe ratio of a
member's long-short series that the design detects at 80 percent power, and the power at given
true Sharpe ratios, under stated assumptions:

- the series is scored over `--years` (default: 2018-03-01 to 2025-12-23, the search data before
  2025-12-24; the span of the preregistration draft, section 4), in months of 21 sessions;
- the statistic is a t statistic on the monthly means; the sd is estimated, so the bar is the
  Student t quantile on n_eff - 1 degrees of freedom (the sd known is shown beside it);
- `n_eff` is the number of independent monthly observations: months times an efficiency factor.
  Overlapping 21-session windows and the autocorrelation a HAC statistic corrects for lower it.
  The factors 1.0, 0.7 and 0.5 are assumptions, never measured; the control-only measurement
  (the draft, section 6) replaces them;
- the true Sharpe grid is a grid, not a source: no published figure is converted here.

Run:

    .venv/bin/python -m scripts.research.short_interest_power
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from datetime import date

import numpy as np

from scripts.research.earnings_premium_power import bar, detectable_bp, power_at

MONTHS_PER_YEAR = 12
DAYS_PER_MONTH = 365.25 / MONTHS_PER_YEAR
SPAN_START = date(2018, 3, 1)
SPAN_END = date(2025, 12, 23)


def months_in_span(start: date, end: date) -> int:
    """Whole 21-session months, taken as calendar months, from `start` to `end` inclusive."""
    if end < start:
        raise ValueError(f"end {end} is before start {start}")
    return int(((end - start).days + 1) / DAYS_PER_MONTH)


def report(
    looks_cases: dict[str, int],
    months: int,
    efficiencies: Sequence[float],
    sharpes: Sequence[float],
) -> dict:
    """Detectable annual Sharpe at 80 percent power, and power at each grid Sharpe."""
    rows = []
    for label, looks in looks_cases.items():
        for efficiency in efficiencies:
            n_eff = max(3, int(months * efficiency))
            for estimated_sd in (False, True):
                critical = bar(looks, 0.05, n_eff, estimated_sd=estimated_sd)
                # unit monthly sd: a true monthly mean of d is a monthly Sharpe of d
                detectable = detectable_bp(1.0, n_eff, critical, estimated_sd=estimated_sd)
                rows.append(
                    {
                        "looks_case": label,
                        "looks": looks,
                        "efficiency": efficiency,
                        "n_eff_months": n_eff,
                        "sd_known": not estimated_sd,
                        "critical_value": round(critical, 3),
                        "detectable_annual_sharpe_at_80_percent": round(
                            detectable * np.sqrt(MONTHS_PER_YEAR), 2
                        ),
                        "power_at_grid_sharpe": {
                            f"{s:g}": round(
                                power_at(
                                    s / np.sqrt(MONTHS_PER_YEAR),
                                    1.0,
                                    n_eff,
                                    critical,
                                    estimated_sd=estimated_sd,
                                ),
                                4,
                            )
                            for s in sharpes
                        },
                    }
                )
    return {"months": months, "family_alpha": 0.05, "rows": rows}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--prior-looks", type=int, default=1897, help="ledger count at filing")
    parser.add_argument("--added-series", type=int, default=4)
    parser.add_argument(
        "--alternative-looks",
        type=int,
        default=4898,
        help="the all-timeframe universe the draft quoted (disclosed alternative)",
    )
    parser.add_argument("--start", type=date.fromisoformat, default=SPAN_START)
    parser.add_argument("--end", type=date.fromisoformat, default=SPAN_END)
    parser.add_argument("--efficiency", type=float, nargs="+", default=[1.0, 0.7, 0.5])
    parser.add_argument("--sharpe", type=float, nargs="+", default=[0.3, 0.5, 0.8, 1.0])
    args = parser.parse_args(argv)
    cases = {
        "ledger_count_at_filing": args.prior_looks + args.added_series,
        "all_timeframe_alternative": args.alternative_looks + args.added_series,
    }
    result = report(cases, months_in_span(args.start, args.end), args.efficiency, args.sharpe)
    print(json.dumps(result, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
