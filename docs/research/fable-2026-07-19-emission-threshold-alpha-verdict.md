# Emission threshold sweep and the tradable-alpha question: verdict review (stub)

Date: 2026-07-19. Status: answered (INCONCLUSIVE as an economic verdict); the emission route was retired with the old ensemble chain in phase 186. The summary cards `legacy-em-cal-emission-threshold` and `legacy-ensemble-champion` cite sections Q2 to Q5 and hold the numbers. Full text: git history before this commit.

Q1: `mean_net_return` in the sweep was GROSS return. `_net_return_for_event` returned `direction_sign * forward_return - cost_hurdle` and every `alpha.quant.cost_hurdle.{tf}` was 0.0, so no cost was subtracted. Gross per-event edges: 5m pooled under 0.1 bp, 15m 0.2 bp (a 10x misread as 1-2 bp in the handoff), 5m/high_neutral at threshold 1.8 about 1.1 bp.

Q2: the flat return surface and the strong IC are the same small signal in different units: expected per-event return scales as IC x sigma, about 0.01 x 10 bp = 0.1 bp at the 1-bar horizon, the signal's weakest. The best cell (5m/high_neutral at 1.8) flips sign by year; 2021 alone (1,019 of 3,232 events) carries about 85% of its net edge. Events within a bar share a timestamp, so i.i.d. CIs are overstated; use timestamp-clustered standard errors.

Q3: no calibrated cost figure existed anywhere (`ops_cost_hurdle_calibration.py` never created). First principles: SPY-class round trips cost at least 0.5-1 bp, mid-liquidity names several bp, so a 0.2 bp edge is erased 5-25x. Whether 15m at 5 or 20 bars (IC 0.017-0.038) pays was unmeasured.

Q4: the 5m/low_bull standout (stratum mean 0.01052) was one corrupt 2007 UUP print (bar 2007-06-20 19:00, open 1000, return_fast 3.686, volume 200, so it passed the volume > 0 tradeable filter). Ex-UUP/XRT the mean is about 0.5 bp. Corpus-wide, 27 `forward_returns` rows across 13 (symbol, tf) pairs have |return_fast| > 0.5. The tradeable view guards against synthetic fills, not corrupt prices. Rank-based IC layers (Spearman throughout) are immune; any mean-return promotion gate inherits the fragility (todo 148 price-sanity guard).

Q5 verdict: no real, tradable, cost-surviving alpha at the swept horizon, but a small, real, coherent rank-IC signal (positive in 27 of 28 ensemble-IC cells; up to 21% of symbols clear corpus-wide BH-FDR in the best cells). What would flip it: a per-regime sweep at the hold horizon where IC lives (slow, 20 bars) against a spread-calibrated non-zero cost hurdle, with clustered SEs, a corrupt-print guard and year-by-year sign stability, then confirmed once through the OOS gate per `docs/plans/OOS-EVAL-PROTOCOL.md`. Order: price-sanity guard, per-tf lookahead grid (todo 146), cost calibration, then the experiment; no downstream infrastructure before it resolves ("prove edge before production infra").

Outcome: `docs/research/summary-cards/legacy-em-cal-emission-threshold.md`; the lookahead and grid findings are in `docs/research/fable-2026-07-19-lookahead-and-target-calibration-review.md`.
