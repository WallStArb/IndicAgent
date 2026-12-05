# Fundamentals lane: charter

Status: charter only, 2026-12-05 (indicagent-61 for the lead). Not a plan and not a preregistration. No feature list is drafted, nothing is counted, no fundamentals figure has been joined to a return. The lane is slow and pooled by nature and starts after the held-data families in `docs/ideas/2026-12-04-post-sweep-hypothesis-queue.md`.

First concrete thesis (owner idea, never retire): `docs/ideas/biotech-net-cash-runway.md`, net cash and runway as an option in clinical-stage biotech, tested first on daily outcomes (skewness, jump frequency, drawdown) because those are better powered than mean returns. Read that note before the generic text below.

## Why a separate lane

Statements give about 66 quarterly observations per security from 2010, against millions of 5m bars. The tests the research runner counts are per-session cross-sectional ICs on a daily or faster clock. A fundamentals signal changes once a quarter, so the statistical regime is different: pooled cross-sections, horizons of 63 sessions and up, a few preregistered hypotheses, and the minimum detectable effect stated before any look.

## Data requirement

- The need is as-filed dating: a figure is known from its filing date plus one session, with the value as first filed. Massive's statements are restated history (136,721 of 424,592 income rows changed between captures; 8,173 value changes with filing_date unchanged), so the as-filed value is not held.
- Stopgap, the stable-key rule: a key (cik, period_end, timeframe, fiscal year and quarter) whose raw lines and filing_date are identical in all four captures 20261110 to 20261204 is usable from filing_date plus one session. Share of keys that qualify: income 92.0 percent (shares and EPS excluded), balance sheet 93.7, cash flow 91.2. Shares, EPS, float and ratios are out for the history.
- The stopgap proves stability over 24 days, not equality with the first-filed number. A stable key may already have been restated before 2026-11-10, so every historical read is labelled "possible restatement lookahead, unquantified". The excluded keys are the restated ones (2010 to 2017: 7 to 15 percent of keys; 2018 to 2024: 2 to 4 percent), which tilts the survivors toward firms that never restated; that bias cannot be signed.
- EDGAR financial statement data sets are the proper as-filed source. The owner closed todo 735 on 2026-12-05; reinstating it is the owner's call when the lane comes up.

## Sample size, measured 2026-12-05

Usable observation: a quarterly key that is stable in all three statements (income raw lines, balance sheet, cash flow), period_end 2010 onward. Names are common stock and ADRs; "tier" is any name ever `tier_5m` in `universe_membership` (4,235 names; the 3,810 the lead cited did not reproduce, so the count here is the ever-tier count).

| Set | Names | With any usable quarter | Quarters per name, p10 / p25 / median / p75 / p90 / max | Under 20 quarters | Under 40 |
|---|---|---|---|---|---|
| tier names | 4,235 | 2,250 (53 percent) | 12 / 23 / 46 / 63 / 66 / 94 | 18.2 percent | 42.6 percent |
| 1d universe, ever | 9,564 | 4,210 (44 percent) | 7 / 18 / 35 / 60 / 64 / 94 | 28.2 percent | 55.1 percent |

- Half of the tier names have no statement file at all (Massive serves none for them), so coverage, not stability, is the first limit. A maximum above 66 is a name whose fiscal calendar changed.
- Names per quarter with a usable observation, tier names, median by year: 2010 627, 2011 963, 2013 1,084, 2015 1,257, 2017 1,328, 2019 1,570, 2021 1,784, 2023 1,939, 2024 1,960, 2025 1,685, 2026 1,600. The 1d universe is about 1.75 times larger (2024: 3,436). 68 quarters from 2010Q1 to 2026Q2 have a cross-section; the thinnest holds 47 names (2010Q1).
- Effective independent cross-sections: about 66 (one per quarter). A 21-session target overlaps no neighbour at a quarterly rebalance, but the signal is constant for a quarter, so the daily IC series is autocorrelated over about 63 sessions. The stationary-bootstrap block mean in StepM widens the standard error for that dependence; it cannot create independence, and about 4,100 sessions over 63 gives about 65 effective points, the same number. A 63-session horizon changes nothing.
- Minimum detectable mean IC at the vintage_1 bar (z 4.26), pooled quarterly, n = 66: 4.26 x sd / sqrt(66) = 0.026 for a per-period IC standard deviation of 0.05 (declared assumption; the sampling floor 1/sqrt(1,500) is 0.026, which would give 0.014). Published fundamentals ICs are about 0.01 to 0.04, so a quarterly IC thesis can reach the bar only at the top of that range.

## What can and cannot be tested

1. The test is a pooled cross-section per rebalance date (rank sort or Fama-MacBeth), then a t statistic across periods. Per-security time series are not used; with 66 points per name they have no power.
2. The effective n is the number of independent rebalance periods: about 16 for a December-to-June rule, about 32 for twice yearly, 66 for quarterly. Value-type factors have regime-long losing stretches, so periods are dependent and the effective n is smaller still. Minimum detectable spread at z 4.26 is 4.26 x sigma / sqrt(n): 10.7 percent per period for annual (n = 16, sigma 10 percent), 5.3 percent for twice yearly (n = 32, sigma 7 percent; sigma is a plausible per-period long-short spread volatility, not measured here). Published value and quality spreads are 3 to 6 percent a year. Return theses cannot reach the bar on the past span.
3. Risk theses (net cash to price against forward realized volatility, drawdown or downside beta) have daily outcomes on thousands of names and a persistent target. With about 190 non-overlapping monthly cross-sections, the minimum detectable IC is 4.26 x 0.05 / sqrt(190) = 0.016. They are far better powered and go first. Return-based targets use the kernel's executable-return conventions (`panel.forward_returns`); volatility targets use the same open-to-open convention.
4. A calendar rule ("buy low P/E in December, hold to end of June") is a timing choice, not a separate test: one year is one observation, and every calendar variant multiplies `n_looks`. The cross-sectional signal is tested; the calendar is declared once.
5. Return theses are exploratory: a stated prior, the historical read labelled "possible restatement lookahead, unquantified", and confirmation only forward, as quarters land.

## Forward archive

- The only span with an honest as-known guarantee starts at the first capture, 2026-11-10. Dating rule: a key first seen in capture C is known from C; the lag from filing to first capture is the delay the rule pays. Measured on the 4,308 quarterly keys that first appeared after 2026-11-10: median 21 days, p25 14, and 61 percent within 30 days of filing; the other 38 percent are old filings the vendor added late (lags over a year), which are history, not forward observations. For 2026Q3 filings the median is 16 days and p90 26.
- Forward cross-sections today: one, 2026Q3 (period end September and October 2026): 2,466 names first seen after 2026-11-10, plus about 2,667 filed before the first capture. Its 63-session returns complete about mid-February 2027. The 2026Q4 cross-section files in February and March 2027, so by the end of 2027 there are about four forward cross-sections with realized 63-session returns.
- Four cross-sections cannot confirm anything at z 4.26; the forward archive is a record that grows, not a test for years. The statement captures in the 2026-12-08 and 12-09 passes continue it; each capture is a dated observation of every key.

## Next steps (none started)

- Sort the held-data families first. Reopen this lane when the owner decides on EDGAR or when the forward archive holds at least 8 cross-sections.
- Before any fundamentals look: a preregistration with the hypotheses (a few, risk theses first), the E21 column rule (members as Level 3 kernels reading a point-in-time statements table, adding no sweep `n_looks`), the table's availability rule and the lag above, and this document's minimum detectable effects.
