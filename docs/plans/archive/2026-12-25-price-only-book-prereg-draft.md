# A second daily book from price and volume only (todo 847)

Status: DRAFT 2026-12-25. Not to be filed: it fails the power bar (at most 0.04, needs 0.5) and, on its declared universe
and members, the cost test, on synthetic inputs. Nothing is counted or built. No real result was read for this draft; the lane's earlier reads are in ledger
2026-12-25e. Written before the 442 read, so the choices below are not fitted to it.

## Claim

A small fitted book of published price and volume members that 442 may not already carry earns a positive five-session
timing return.

## Proposed

Not fixed: before any filing, pin the combiner's penalty, training window and refit cadence, the construction rule and
its one-way turnover (ledger 2026-12-19a, declaration 5).

| Member | Definition | Sign | Other side |
|---|---|---|---|
| Residual momentum | M1 of the [daily residual registration](../2026-10-27-daily-residual-momentum-reversal-prereg.md): sum of residual daily returns over d-251 to d-21 | + | Holders slow to react to company news |
| Same-month seasonality | Mean return over the previous five years in the calendar month of session d+1, less the other-month mean (`families/seasonality.py`) | + | Recurring calendar flows |
| 52-week high | Close over its 52-week high | + | Sellers anchored on the high |
| High-volume premium | V1: rank of the last session's volume in its trailing 50 sessions, residualized on the same return and its size (`families/volume_shock.py`) | + | Buyers drawn to names that get noticed |
| Low risk | Largest daily return over 21 sessions | - | Buyers who overpay for lottery-like names |

- Horizon 5 sessions, open to open, five overlapping cohorts.
- Universe: point-in-time `book_eligible`, dead names included.
- Combiner: ridge that shrinks toward equal weights with the declared signs. Equal weight alone is a diagnostic arm.
- One variant. No member is added, dropped or re-signed after the 442 read.

## Power and cost

`scripts/research/price_book_screen.py` (deleted 2027-01-01; last version at commit 6c3407280): assumed strengths at half the published effect (recalled or judged, none
computed from a paper), assumed persistence, pairwise correlation 0.05 to 0.2 (0.6 between the two past-year members),
6% book volatility, z 4.04 at 1,898 looks. The rule was fixed before the run: power at least 0.5 and positive net at the
p75 open half-spread. Design 7.3.3 asks for a conservative quantile; p75 is our choice of it, and the p75 open figures in
the calibration are assumed bands. Tested years are estimates: seasonality's 1,403-session history and the combiner's
training reach push the first scored year to about 2017.

| Set | Tested years | Sharpe | Power | Traded per session | Gross, % a year | Cost at p50 / p75 |
|---|---|---|---|---|---|---|
| All five | about 9 | 0.50 to 0.67 | 0.01 to 0.02 | 0.18 to 0.24 | 3.0 to 4.0 | 8.1 to 10.4 / 15.2 to 19.6 |
| Without seasonality | about 17 | 0.43 to 0.56 | 0.01 to 0.04 | 0.21 to 0.25 | 2.6 to 3.4 | 9.0 to 11.1 / 16.9 to 20.8 |

Weights fitted without shrinkage on one year of returns have power near zero in every row. These are upper bounds: the
screen ignores the statistic's subtraction of each name's own mean, which would hurt the low-risk member most.
Persistence is probably optimistic for the volume member, and seasonality resets monthly; both would raise cost.

**Cost on a narrower universe.** Above $250M a day only (p75 13.6 bp, correlation 0.1, ideal weights), cost is 6.8% a
year against 3.8% gross, and 4.6% against 3.6% without the volume member. Still negative, but close enough that a
narrower, slower book is not ruled out on cost; its breadth and volatility would differ.

**What would pass:**

- Power needs a book Sharpe of 0.98 over 17 years, or 1.35 over 9: for example four members at 0.6 with correlation 0.1
  on the longer span. We have no price member believed that strong that also has a tradeable price.
- Net fails on this universe even at a passing Sharpe: about 6% gross against a p75 charge of 15% to 21%. The published
  opening-auction impact of [todo 522, from 855](../../../.planning/todos/deferred/522-alpaca-execution-mechanics-shadow.md), not in
  force, is about 12.5 bp for an equal venue mix at best, about 6 to 8% a year at this turnover, against at most about 6% gross.

## Looks

One series on vintage_1, one counted attempt, joining the 1,896 counted 1d attempts and 442's. `informed_by`: those
attempts (several members resemble stored feature columns), 442 and its read, ledger 2026-12-25e, and the voided
results on residual momentum, short-term reversal, seasonality and volume members recorded before ledger 2026-12-03b.
Overlap with 442's 199 members is unmeasured. The book counts as model-shaped, so its forward span starts after the
model's training cutoff (ledger 2026-12-23b).

## What must be built before it could be counted

1. A daily panel on the tradeable universe (`spec.py` refuses a tier universe on a daily panel).
2. The shrink-to-sign ridge; no such arm is in `combiner_multi.py`.
3. Wiring the existing kernels (`daily_residual`, `seasonality`, `high_anchor`, `volume_shock`, stored
   `max_daily_return`) into one book, and a certificate for this route and universe.
4. A power check through `src/intelligence/research/power.py`, then a rehearsal.
5. The costed construction as its own attempt before promotion, which may be a second look.

## Not checked

Member strengths, correlations and persistence; rank overlap with the stored features; book volatility.
