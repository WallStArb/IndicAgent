# Biotech net cash and runway as an option

Status: owner idea (2026-12-05), draft note only. Nothing is counted, no fundamentals figure has been joined to a return, and no feature list or preregistration is filed. It is the first concrete thesis of `docs/ideas/2026-12-05-fundamentals-lane-charter.md` and follows that charter's statistical regime.

## The thesis

Clinical-stage biotechs have simple balance sheets: cash and investments, little debt, no earnings. The owner's claims:

- Net cash today is last reported net cash minus the burn since the last quarterly report.
- Net cash per share against price per share (equivalently net cash over market cap) says how much of the price is cash. A price close to or under net cash means the market pays little for the pipeline.
- Runway, net cash over average burn, is the time the company can operate without raising money. A long runway is an option: the company can wait for catalysts. The catalysts that fall inside the runway window are what the option is worth.

## 1. Definitions and a proposed burn rule

- Net cash at report q: `cash_and_equivalents` + `short_term_investments` - `debt_current` - `long_term_debt_and_capital_lease_obligations` (balance sheet). Leases are inside the long-term line as served; the lease share is not separable, so it is disclosed, not adjusted.
- Burn per quarter at report q: minus the mean of `net_cash_from_operating_activities` over the latest four quarterly reports, floored at zero (a company with positive operating cash flow has no burn and an infinite runway, bucketed as "no burn", never divided).
- Runway in quarters: net cash / burn, NaN when net cash is not positive (a negative-net-cash name is not on the runway axis).
- Net cash today: net cash at the last report minus burn times the fraction of a quarter elapsed since that report's period end. This is a model, not a figure; it needs only dates and the two lines above.
- Proposed burn rule: trailing four-quarter mean of operating cash flow, pinned in the preregistration. Alternatives, each a counted design choice if tested: the latest quarter alone (noisy, lumpy milestone payments), the trailing eight quarters (slower, stale after a restructuring), operating cash flow minus capex (biotech capex is small), and the trailing four-quarter mean excluding quarters with a financing-linked collaboration receipt (needs a filter the data does not carry). The first is the default because it uses the fewest observations that average out lumpy receipts.
- The quarterly cash-flow values must be per-quarter, not year to date. Probe before any look: the sum of four consecutive quarterly values against the annual key's value, on names with both.

## 2. Data map

| Need | Source held | Stability across the four captures | Verdict |
|---|---|---|---|
| cash and investments, debt | balance sheet lines | 99.8 to 99.9 percent identical | usable with disclosure |
| operating cash flow | `net_cash_from_operating_activities` | 99.0 percent | usable with disclosure |
| shares outstanding | statements `basic` and `diluted` shares | 72 percent | out |
| market cap or price per share history | none honest: Massive market cap and ratios are current snapshots, shares from statements are the 72 percent field, the overview shares are current | n/a | open |
| classification | SCH, scheme `indicagent_v1` | 1,551 symbols classified, 58 of them biotechnology | too thin |
| classification, SIC | Massive overview `sic_code` (2834, 2836, 8731), held for dead names too | static, current | usable as the population rule |

Two corrections to the premise that matter:

- Net cash over market cap is not free of shares: a historical market cap is price times shares at the date. The only held share counts are the 72-percent-stable statement fields, so the ratio is restricted to keys whose shares are also identical in all four captures, or its numerator is ranked within a quarter, which shields it from a level error but not from a missing or misdated share count. Net cash relative to the market cap is therefore the weaker leg, runway (cash lines only) the stronger.
- Biotech selection must go through the SCH, never a symbol list. SCH holds only 1,551 symbols today (58 biotechnology), so the population needs the SCH to be filled for the whole universe first. Massive's SIC covers 36,497 of 37,000 overview files, and 61 percent of the dead-name files carry one. Mapping SIC 2834, 2836 and 8731 to `EQ.HC.PHARMA.BIOTECH` and `EQ.HC.PHARMA.PHARMA` is a classification-writer job (point in time, append only, one writer), outside this note. Until it exists the counts below use SIC as a stand-in and say so.

## 3. The catalyst question

- Held: 8-K item text from 2000 (`filings_8k_text`, `filing_date` a date, not an acceptance time, form type and item text), 10-K sections and risk factors (2013 or earlier onward), and news. News depth was not probed for this note.
- Not held: a PDUFA or trial-readout calendar, and any regulatory database.
- Realized events can be dated: a topline result, an FDA decision, a financing or a partnership shows up as an 8-K (item 7.01, 8.01, 1.01, 3.02) on the filing date, known at the end of that date. A realized-event study, return paths around them by runway bucket, is testable now.
- Scheduled events are a different claim: "a catalyst falls inside the window" needs the date known before the window. Companies often state a PDUFA target date or a readout quarter in an 8-K or 10-K; extracting it is a text build whose dates are known only from that filing. A scheduled-event feature is therefore known from the announcing filing, never from the event date, and the share of names for which a date is stated is unknown. The realized-event study comes first; a scheduled-event feature waits on a measured extraction rate.

## 4. Survivorship

The thesis fails or succeeds on the dead names: a long runway is worth most where the pipeline fails and the company still holds cash, and many biotechs dilute, merge, reverse split or delist. The universe keeps every name with `listing_end` recorded (law 528, and the listing_end rule in memory). Held evidence: of 1,232 common-stock and ADR names with a biotech SIC, 654 (53 percent) are dead names with a statement file, and 61 percent of dead-name overviews carry a SIC. A name with no statement file, or a key excluded as restated (2010 to 2017: 7 to 15 percent of keys), drops out, which removes restated, often distressed, companies. That bias cannot be signed and is disclosed on every result.

## 5. Test design by outcome

An option payoff is not a mean. For runway buckets (for example under 4, 4 to 8, 8 to 16, over 16 quarters, and "no burn"; the cut points are declared in the preregistration), the outcomes read on forward windows are:

- skewness of the forward return distribution, and the frequency of a jump (the share of name-windows with a forward return above a declared threshold) against a drawdown frequency;
- forward realized volatility and maximum drawdown;
- the cross-sectional IC of runway and of net cash over market cap against each, pooled by quarter.

These use daily outcomes over hundreds of names and are better powered than the mean return, which is volatile and driven by a few names. Return claims (a low price to net cash earns more) are exploratory: a stated prior, the historical read labelled "possible restatement lookahead, unquantified", and confirmation only forward, as quarters land. Targets follow the kernel's executable-return conventions (`panel.forward_returns`).

## 6. Sizes and the minimum detectable effect

Counted 2026-12-05 from the captures (SIC stand-in; stable keys in the balance sheet and cash flow; period end 2010 onward):

| Set | Names | With a usable quarter | Quarters per name, p10 / p25 / median / p75 / p90 | Under 20 quarters |
|---|---|---|---|---|
| biotech SIC, in the 1d universe | 897 | 585 | 8 / 18 / 25 / 41 / 59 | 31.3 percent |
| biotech SIC, tier names | 309 | 201 | 18 / 24 / 36 / 54 / 63 | 12.9 percent |

Names per quarter with a usable observation, median by year:

| Year | 2010 | 2012 | 2014 | 2016 | 2018 | 2020 | 2022 | 2024 | 2026 |
|---|---|---|---|---|---|---|---|---|---|
| 1d universe | 18 | 84 | 132 | 190 | 247 | 322 | 449 | 492 | 326 |
| tier names | 16 | 50 | 70 | 94 | 117 | 147 | 182 | 187 | 145 |

Of the active biotech names, 166 listed before 2010, 112 in 2010 to 2014, 179 in 2015 to 2019, 222 in 2020 to 2022 and 93 since: the sample leans to the post-2019 listings, in a period of cheap capital for biotech.

Minimum detectable effect at the vintage_1 bar (z 4.26), 66 effective quarterly cross-sections (the signal changes once a quarter), per-period IC standard deviation at the cross-sectional sampling floor 1/sqrt(N):

- 1d-universe biotech, N about 400 in recent years: 4.26 x 0.05 / sqrt(66) = 0.026.
- Tier biotech, N about 187: 4.26 x 0.073 / sqrt(66) = 0.038.
- The 2010 to 2013 quarters have under 110 names, so the mean over all 66 is optimistic; early periods carry little weight.
- Jump frequency, top against bottom runway quintile, about 2,500 name-quarters per bucket in the 1d universe at a 5 percent base rate: a difference of 0.026 (5.0 against 7.6 percent) at z 4.26, assuming independence inside a quarter. Biotech jumps cluster in time (sector cycles), so the effective n is smaller and the true minimum is larger; the preregistration declares the clustering.

Plainly: a mean-return effect is far below detectability, and a large effect on skewness or jump frequency is within reach on the past span. Forward confirmation grows by one cross-section a quarter (`docs/ideas/2026-12-05-fundamentals-lane-charter.md`, forward archive).

## Not in scope here

A scheduled-catalyst extraction, a share-count source, the SCH population from SIC, and any look at returns. Each is its own item and none starts before the held-data families and the owner's EDGAR decision.
