# Fundamentals lane: charter

Status: charter only, 2026-12-05 (indicagent-61 for the lead). Not a plan and not a preregistration. No feature list is drafted, nothing is counted, no fundamentals figure has been joined to a return. The lane is slow and pooled by nature and starts after the held-data families in `docs/ideas/2026-12-04-post-sweep-hypothesis-queue.md`.

First concrete thesis (owner idea, never retire): `docs/ideas/biotech-net-cash-runway.md`, a special situations lane charter: net cash and runway as an option in clinical-stage biotech, tested as an event study of setups against matched controls on payoff-shape outcomes (jump frequency, tail size, loss when no catalyst fires, drawdown). It has its own universe rule (thinly traded names the liquidity filter drops) and its own multiplicity. Read that note before the generic text below.

## Why a separate lane

Statements give about 66 quarterly observations per security from 2010, against millions of 5m bars. The tests the research runner counts are per-session cross-sectional ICs on a daily or faster clock. A fundamentals signal changes once a quarter, so the statistical regime is different: pooled cross-sections, horizons of 63 sessions and up, a few preregistered hypotheses, and the minimum detectable effect stated before any look.

## Data requirement

- The need is as-filed dating: a figure is known from its filing date plus one session, with the value as first filed. Massive's statements are restated history (136,721 of 424,592 income rows changed between captures; 8,173 value changes with filing_date unchanged), so the as-filed value is not held.
- Stopgap, the stable-key rule: a key (cik, period_end, timeframe, fiscal year and quarter) whose raw lines and filing_date are identical in all four captures 20261110 to 20261204 is usable from filing_date plus one session. Share of keys that qualify, recounted 2026-12-05 on the draft statement tables (usable lines only, a 1e-9 relative tolerance, seen in every capture since the first and in at least two, vendor trailing-twelve-month rows excluded): income 97.0 percent of 248,134 keys, balance sheet 97.1 of 249,052, cash flow 97.1 of 245,905. The earlier 92.0, 93.7 and 91.2 do not reproduce (a different denominator and an exact compare). With shares and EPS counted, income falls to about 66 percent. Shares, EPS, float and ratios are out for the history.
- The stopgap proves stability over 24 days, not equality with the first-filed number. A stable key may already have been restated before 2026-11-10, so every historical read is labelled "possible restatement lookahead, unquantified". The excluded keys are the restated ones (2010 to 2017: 7 to 15 percent of keys; 2018 to 2024: 2 to 4 percent), which tilts the survivors toward firms that never restated; that bias cannot be signed.
- EDGAR financial statement data sets are the proper as-filed source. The owner closed todo 735 on 2026-12-05; the owner approved the SEC as a source on 2026-12-24 (todo 845).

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

## Do we hold fundamentals for our names (measured 2026-12-05)

A name is covered when it has at least one quarterly income key, period end 2010 onward, stable in all four captures (income only; the three-statement rule above gives 2,250 tier names, this one 2,633). Names are common stock and ADRs; "active" is a row in `universe_membership` at 2026-10-30.

| Set | Names | Covered | Missing | Not served by the vendor | Annual or trailing-twelve-month rows only | Quarterly keys unstable or new | Non-operating | Mapping on our side |
|---|---|---|---|---|---|---|---|---|
| active, tier | 2,054 | 1,814 (88.3 percent) | 240 | 98 | 141 | 0 | 0 | 1 |
| active, all | 3,654 | 3,108 (85.1 percent) | 546 | 246 | 261 | 31 | 2 | 6 |
| retired, tier | 2,181 | 819 | 1,362 | 1,027 | 110 | 1 | 22 | 14 |
| retired, all | 5,910 | 1,944 | 3,966 | 2,728 | 371 | 2 | 199 | 57 |

(The retired rows include 188 tier and 609 all names that left before the statements begin in 2009, counted in "not served" there.) The active missing names, ordered vendor-side first and mapping last, are in `logs/lead/fundamentals-missing-active-names.csv` (symbol, tickers, cik, type, cause, detail, alternate tickers).

- Of the 246 active names the vendor does not serve, 74 are ADRs and 62 are recent registrants with no 10-K or 10-Q yet; 110 are other (the 20 sampled, below, were mostly foreign filers). The 261 with annual or trailing-twelve-month rows only are mostly foreign issuers filing annual reports.
- A request by ticker and a request by CIK for 20 sampled not-served names returned status 200 and no rows in all 20, so a targeted re-pass adds nothing and none is requested. Of the 20, 12 are recognizable foreign private issuers (AEG, GGAL, BCH, LYG, SAP, VALE, UMC, NOAH, PBR.A, ITUB, WF, VIV).
- Mapping on our side: 6 active names (SUPN, BBUC, MF, PLGO, QTEX, SVRN) have statements under the predecessor ticker of the same CIK (INDV, BBU, UBXG, FIHL, IINN, OP), already held. A CIK-keyed statements table with the symbol resolved on read through the ticker spans, as `short_interest_current` does, fixes it with no vendor request. Retired names: 57 more.
- Retired names missing, 3,966, by first date in the universe: up to 2009 1,901, 2010 to 2014 681, 2015 to 2019 689, 2020 on 1,241 (all missing names, active and retired). Types: CS 4,188 and ADRC 324 of the 4,512 missing.
- Material share: all 1,602 missing tier names, of which 240 are active; 35.5 percent of the 4,512 missing names are in the liquidity tier.

## What we hold

Latest capture of each set (20261204, the filing sets 20261126); sizes are the apparent bytes of the captured gzip files.

| Set | Timeframes in the key, rows | Earliest to latest period end | Size |
|---|---|---|---|
| income statements | quarterly 251,221; trailing twelve months 238,444; annual 67,314 | 2009-04 to 2026-11 (TTM and annual from 2010-01) | 58.1 MB |
| balance sheets | quarterly 252,449; annual 67,483 (no TTM: a balance is a point in time) | same | 40.1 MB |
| cash flow | quarterly 248,911; trailing twelve months 236,015; annual 67,220 | same | 51.1 MB |
| float | one row per name, 6,090 names | effective date 2025-05 to 2026-11 | 3.8 MB |
| ratios | one row per name, 5,060 names, current only | 2026-11-05 to 2026-12-03 | 4.6 MB |
| overview | 37,000 files, current profile (SIC, list date, CIK) | none | 17.5 MB |
| events | 36,971 files, ticker changes | none | 5.9 MB |
| 8-K text | 7,526 files, monthly from 2000-01 (filing_date, items text) | 2000-01 to 2026-11 | 632.8 MB |
| 10-K sections | 4,150 files, monthly from 2000-01 | 2000-01 to 2026-11 | 6.30 GB |
| risk factors | 664 files, monthly from 2000-01 | 2000-01 to 2026-11 | 41.8 MB |
| news | 940 files, monthly from 2016-06 | 2016-06 to 2026-12 | 240.1 MB |

Usable raw lines (stable in at least 97.8 percent of keys; shares and EPS excluded):

- income: revenue, cost_of_revenue, gross_profit, selling_general_administrative, research_development, total_operating_expenses, operating_income, interest_expense, interest_income, income_before_income_taxes, income_taxes, consolidated_net_income_loss, net_income_loss_attributable_common_shareholders, ebitda, depreciation_depletion_amortization;
- balance sheet: every line, notably cash_and_equivalents, short_term_investments, receivables, inventories, total_current_assets, property_plant_equipment_net, goodwill, total_assets, accounts_payable, debt_current, total_current_liabilities, long_term_debt_and_capital_lease_obligations, total_liabilities, total_equity_attributable_to_parent, retained_earnings_deficit;
- cash flow: net_cash_from_operating_activities, net_cash_from_investing_activities, net_cash_from_financing_activities, purchase_of_property_plant_and_equipment, depreciation_depletion_and_amortization, net_income, dividends, change_in_cash_and_equivalents.

## Ratios: compute our own

Massive's ratios are one current snapshot per name (5,060 names, no history). Its fields derive from the same statements and a current price: earnings per share and price to earnings (TTM net income over shares), price to book, price to sales, price to cash flow and free cash flow, return on assets and equity, debt to equity, current and quick ratios, cash ratio, enterprise value and its multiples. The plan is to compute them from the stable statement lines and our own prices, dated at filing date plus one session:

| Ratio | Stable inputs | Needs shares |
|---|---|---|
| earnings yield | TTM net income attributable | yes (market cap) |
| book to price | total_equity_attributable_to_parent | yes |
| net cash to market cap | cash_and_equivalents, short_term_investments, debt_current, long_term_debt_and_capital_lease_obligations | yes |
| FCF yield | net_cash_from_operating_activities, purchase_of_property_plant_and_equipment (TTM) | yes |
| current ratio | total_current_assets, total_current_liabilities | no |
| debt to equity | debt_current, long_term_debt_and_capital_lease_obligations, total_equity | no |
| ROE | TTM net income attributable, total_equity_attributable_to_parent | no |
| ROA | TTM net income, total_assets | no |

The four statement-only ratios need no share count and go first. The four yield ratios need a market cap whose only held share source is the 72-percent-stable statement shares, so they wait for a share-count rule (rank within quarter, restricted to keys whose shares are also stable, or an outside source).

## Structured table (design only)

Today the statements live in two places: the permanent files under `data/massive/reference/` (four captures, 20261110 to 20261204) and `reference_raw` (plain Postgres, a jsonb `body` per request, 1.6 GB). `reference_raw` holds only the first capture: every statement, float, ratio, overview, events and short interest endpoint has 36,869 rows, one per request key, all served 2026-11-10 (file path `.../20261110/...`). The three later captures, which the stability rule needs, are files only. There is no typed fundamentals table and no hypertable for them.

Proposal: a typed plain-Postgres family, not a hypertable (about 1.5 million rows, no time-bucketed scans), modelled on the short interest tables (todo 736):

- `statement_fact`, one row per key (cik, period_end, timeframe, fiscal_year, fiscal_quarter, statement kind) and capture version: the usable raw lines as columns per statement kind (income, balance sheet, cash flow in three tables or one wide table per kind), `filing_date`, `capture_id`, `file_key`, `fetched_at`. Insert only, never updated, so a restatement is a new version row, as with `short_interest`.
- `statement_key_status`, one row per key: `first_seen_capture`, `last_seen_capture`, `stable` (raw lines and filing_date identical in every capture the key appears in, with the number of captures it spans), written by the same load, so the stability rule is data, not a script.
- `statement_pit` view: only keys with `first_seen_capture` set, `stable` true over at least two captures, and `available_at` = end of `filing_date` plus one session for keys whose filing_date is at least the median lag before their first capture, otherwise the first capture date (the lag rule above); no key is visible before its availability. Shares, EPS, float and ratios are not columns.
- Symbol resolved on read through the Massive ticker spans, as in `short_interest_current`, with the CIK as the join key, which also fixes the 6 active and 57 retired predecessor-ticker names.
- Single writer: one `BaseBatch` subclass, one advisory lock, one transaction, rehearsed (rolled back) unless `--apply`, insert-only triggers, and a load proof per file key (row counts and the file sha256 against the manifest, as the short interest writer does). Registered in `tests/unit/test_single_writer_registry.py` and `docs/foundation/layer-map.md`.

The load reads the files, not `reference_raw`: the files are the permanent source (law 528), they hold all four captures, and `reference_raw` is a partial copy of the first. A later capture adds files and is loaded by rerunning the writer, which is idempotent.

Decision for the owner and lead: keep files only (no table) or files plus this table. Recommendation: build the table when the fundamentals lane starts, not before. A research read of a point-in-time panel needs an indexed, typed, key-dated source and the as-known rule enforced in one view; reading 148,000 gzip files per run is slow and repeats the stability logic. No migration number is claimed before B3 lands.

## How many tickers are active, and what we cover

Four counts answer different questions. The vendor's active list is every US stock-market ticker Massive serves today, in all types. Our point-in-time universe (`universe_membership`) is that list filtered by the stage 2 liquidity rule, as of 2026-10-30; the 5m tier is the further subset we measure intraday. `instruments.is_active` is not a market count: 1,529 rows carry it, the number of IBKR-era contract records (`contract_details`), so it is a legacy flag, not reconciled to either universe and not used for coverage.

| Set (2026-12-04 unless noted) | Tickers | With stable quarterly statements | Share |
|---|---|---|---|
| vendor active, all types (13,281: ETF 5,629, CS 5,291, preferred 425, warrants 412, ADR 379, funds 329, units 299, other) | 13,281 | n/a (only operating companies have statements) | n/a |
| vendor active, common stock and ADR | 5,670 | 4,188 | 73.9 percent |
| of which common stock | 5,291 | 4,147 | 78.4 percent |
| of which ADR | 379 | 41 | 10.8 percent |
| vendor active CS and ADR by exchange: Nasdaq 3,521, NYSE 1,899, NYSE American 238 | | 2,502, 1,518, 158 | 71.1, 79.9, 66.4 percent |
| our universe, active CS and ADR (2026-10-30; 6,013 incl. 2,359 ETFs) | 3,654 | 3,108 | 85.1 percent |
| our 5m tier, active | 2,054 | 1,814 | 88.3 percent |
| `instruments.is_active` | 1,529 | not used | the IBKR-era contract flag, not a universe |

The vendor's list holds 13,281 tickers on the five exchange venues (Nasdaq 5,597, NYSE 2,870, NYSE Arca 2,789, Cboe BZX 1,690, NYSE American 308); it carries no OTC names, so the owner's figure of about 15,000 is close once OTC is excluded. The coverage gap is mostly foreign issuers (ADRs 10.8 percent covered; the vendor serves statements built from 10-K and 10-Q filings, not 20-F) and recent registrants; our liquidity filter removes most of the uncovered small names, which is why the share is higher for our universe than for the vendor's whole set.
