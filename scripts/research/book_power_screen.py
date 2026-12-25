"""Analytic power screen for a fitted daily book; no database, no real return (todo 847).

Asks whether a member list can plausibly reach the selection bar before anything is built. With k
members of equal annual Sharpe s and equal pairwise correlation rho, ideal weights give the book
s * sqrt(k / (1 + (k - 1) rho)), capped at s / sqrt(rho) however many members are added. The
`estimated` column applies the plug-in loss for unshrunk mean-variance weights fitted on
`train_years`, theta^2 / sqrt(theta^2 + k / train_years) (the Kan and Zhou 2007 form, known
covariance); a shrunk ridge sits between the two columns. The bar is Bonferroni over all counted
looks, the upper bound on what StepM asks.

A screen, not the power record: it assumes independent sessions and normal returns, and ignores the
statistic's subtraction of each name's own mean. A fail here is strong evidence; a pass still needs
`src/intelligence/research/power.py`. Run:

    .venv/bin/python -m scripts.research.book_power_screen
"""

from __future__ import annotations

import argparse
import math
from collections.abc import Sequence

from scripts.research.earnings_premium_power import bar, power_at


def book_sharpe(member_sharpe: float, members: int, rho: float) -> float:
    """Annual Sharpe of `members` equal members at pairwise correlation `rho`, ideal weights."""
    return member_sharpe * math.sqrt(members / (1.0 + (members - 1) * rho))


def estimated_sharpe(ideal: float, members: int, train_years: float) -> float:
    """Out-of-sample Sharpe when unshrunk weights come from `train_years` of returns."""
    return ideal**2 / math.sqrt(ideal**2 + members / train_years)


def power(sharpe: float, years: float, critical: float) -> float:
    """P(t > critical) for a book of annual Sharpe `sharpe` tested over `years`."""
    return power_at(sharpe, 1.0, years, critical, estimated_sd=False)


def members_needed(member_sharpe: float, rho: float, years: float, critical: float) -> int | None:
    """Fewest members with power 0.5 under ideal weights; None if no number of members reaches it."""
    target_sq = critical**2 / years
    room = member_sharpe**2 - target_sq * rho
    if room <= 0.0:
        return None
    return max(1, math.ceil(target_sq * (1.0 - rho) / room - 1e-9))


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--looks", type=int, default=1898, help="counted looks including this book")
    parser.add_argument("--years", type=float, default=15.5, help="tested years")
    parser.add_argument("--train-years", type=float, default=1.0, help="weight fitting window")
    args = parser.parse_args(argv)

    selection = bar(args.looks, 0.05, 0, estimated_sd=False)
    rhos = (0.0, 0.05, 0.1, 0.2)
    sharpes = (0.3, 0.4, 0.6)
    for critical in (selection, 3.5):
        print(f"\nbar z {critical:.2f}, {args.years} tested years")
        print("  s   rho  | power ideal/estimated at k = 2, 3, 5, 7, 10 | members for 0.5")
        for s in sharpes:
            for rho in rhos:
                cells = []
                for k in (2, 3, 5, 7, 10):
                    ideal = book_sharpe(s, k, rho)
                    fitted = estimated_sharpe(ideal, k, args.train_years)
                    cells.append(
                        f"{power(ideal, args.years, critical):.2f}/"
                        f"{power(fitted, args.years, critical):.2f}"
                    )
                needed = members_needed(s, rho, args.years, critical)
                print(f" {s:.1f}  {rho:.2f}  | {'  '.join(cells)} | {needed or 'never'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
