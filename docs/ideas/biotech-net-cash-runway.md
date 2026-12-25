# Special situations lane charter: biotech net cash and runway

Status: owner idea (2026-12-05), charter draft. Nothing is counted: no fundamentals figure or price has been joined to a return, no setup has been evaluated against an outcome. The counts below read only statements, classification and bar availability. It is the first concrete thesis of `docs/ideas/2026-12-05-fundamentals-lane-charter.md`.

## The thesis and why it is a different lane

Clinical-stage biotechs have simple balance sheets: cash and investments, little debt, no earnings. The owner's claims: net cash today is the last reported net cash minus burn since the report; a price close to or under net cash means the market pays little for the pipeline; runway (net cash over burn) is time the company can wait, and the runway is an option on catalysts that fall inside it.

This is a special situations play in wider, less liquid names than the market-data universe. The unit of analysis is the setup (a name entering a state: net cash and runway conditions hold), not a cross-sectional rank, and the test is an event study over the option window against matched controls. It is separate from the daily IC machine and from the generic fundamentals charter, and it pays its own multiplicity.

## 1. Definitions and the burn rule

- Net cash at report q: `cash_and_equivalents` + `short_term_investments` - `debt_current` - `long_term_debt_and_capital_lease_obligations`. Leases sit inside the long-term line as served, so they are disclosed, not adjusted.
- Burn per quarter: minus the mean of `net_cash_from_operating_activities` over the latest four quarterly reports; positive operating cash flow means no burn (bucket "no burn", never divided). Alternatives, each a counted variant if tested: latest quarter alone (lumpy milestone receipts), trailing eight quarters (stale after a restructuring), operating cash flow less capex.
- Runway in quarters: net cash / burn, defined only when net cash and burn are positive. Net cash today = net cash at the last report minus burn times the fraction of a quarter elapsed since its period end (a model, not a figure).
- Probe before any look: the quarterly cash-flow values must be per-quarter, not year to date (four consecutive quarterly values against the annual key, on names with both).

## 2. Setup, entry rule and counted variants

- A setup starts at the first session after the availability time (filing date plus one session, forward-only rule for new keys) of a report at which runway is at least R quarters and, where a market cap is available, net cash to market cap is at least M. It ends at the earlier of a window of W sessions, the next report at which the condition fails, or the name's last trade. One episode is one setup; a name re-enters only after the condition has failed.
- Fixed before any look, with at most three variants counted in `n_looks`: R = 8 quarters (alternatives 4, 12), W = 126 sessions (alternatives 63, 252), M = 0.5 (alternatives none, 1.0). The market-cap leg needs a share count whose only held source is the 72-percent-stable statement shares, so the primary variant is runway only; M is a variant that restricts to names whose shares are stable.
- No-look setup counts, from stable statement keys of the 1,177 biotech-SIC common stock and ADR names, period end 2010 onward, entry on runway only:

| Runway at least | Name-quarters | Setups (episode starts) | Names | Setups outside our liquidity universe |
|---|---|---|---|---|
| 4 quarters | 8,638 | 1,314 | 589 | 217 |
| 8 quarters | 5,244 | 1,177 | 500 | 145 |
| 12 quarters | 3,132 | 915 | 416 | 109 |

At R = 8 the setups by 5-year block are 117 (2010 to 2014), 296 (2015 to 2019), 603 (2020 to 2024) and 161 (2025 on): half arrive in the 2020 to 2024 boom, which is the clustering below.

## 3. Universe

- Its own preregistered rule: biotech and pharma by classification (SCH `EQ.HC.PHARMA.*`, never a symbol list), any price, a minimal activity floor only, no dollar-volume floor, no screen on returns, dead and delisted names kept with `listing_end` recorded. The SCH holds 1,551 symbols (58 biotechnology), so until it is populated from the vendor's SIC (2834 pharmaceutical preparations, 2836 biological products, 8731 commercial research) the population is the SIC set as a stand-in: 1,177 common stock and ADR names, of which 897 are in the liquidity universe at some date and 280 never are. Populating the SCH is a classification-writer job outside this note.
- Activity floor, proposed: at least 60 of the trailing 126 sessions with volume above zero in `market_data_ohlcv_tradeable` (so the name trades most weeks), evaluated point in time at the setup start; the floor is declared once and not swept. Daily bars only; raw 1d is held for every ticker (1,161 of the 1,177 have bars) and the tradeable view excludes zero-volume placeholder days. Measured on the trailing 252 sessions at 2026-10-30: 549 of the 1,161 names have at least 60 volume sessions, 525 are still trading, and 262 of the names with bars never entered the liquidity universe, of which 45 are alive and clear the floor today.
- Overlap with the other lanes: 745 of the 1,177 have stable three-statement quarters (585 inside the liquidity universe, 160 outside). Of the 546 active names missing fundamentals, 9 are in the biotech set and none outside the liquidity universe, so statement coverage is not what limits the thin names; the usable outside-universe names per quarter run 12 (2012) to 94 (2024).
- A name with no usable statements has no setup. Restated keys drop out, which removes restated and often distressed companies; that bias cannot be signed and is disclosed with every result.

## 4. Test design: an event study against matched controls

- Controls, preregistered: for each setup, up to three names matched on the setup date by size bucket (market cap tercile where known, else the log of trailing median dollar volume), sector (the same SIC group), and trailing price action (trailing 126-session return tercile), without replacement within a date, excluding any name in a setup that date. The matching rule is a counted design choice; its tolerance and the tie order are fixed in the registration.
- Outcome measured on the same window for setup and control: the payoff shape first, mean return second.
  1. Share of windows with a forward return of at least J (J declared, for example +50 percent), the jump frequency.
  2. Tail size: the mean of the top decile of window returns, and the 95th percentile.
  3. Loss when no catalyst fires: the median and the 25th percentile of window returns among windows with no realized catalyst (section 6).
  4. Maximum drawdown inside the window and the share ending below -50 percent.
  5. Excess mean return over the matched controls, secondary.
- Returns use the kernel's executable-return conventions (`panel.forward_returns`, open to open); a setup that dies in the window takes the terminal return in section 7.
- The IC machine's cross-sectional bar does not apply. The correction is the lane's own: variants times outcomes, with the lane's `n_looks` declared before the first look. Whether the lane adds series to the vintage selection universe is a ledger question for the lead.

## 5. Sample size and minimum detectable effect

- Setups at R = 8: 1,177 (500 names). Three matched controls each give about 3,500 control windows. Setups cluster in time (half in 2020 to 2024) and overlap within a name; the effective number of independent setup-periods is about 40 to 66 quarters at best, so the design effect against independent windows is at least 2.
- Jump frequency, base rate 5 percent (assumed, not measured; no returns were read): a setup against control difference of 0.031 (5.0 against 8.1 percent) at z 4.26 for independent windows; 0.044 (5.0 against 9.4 percent) with a design effect of 2.
- Excess return over a 126-session window, window return standard deviation 35 percent (assumed): a minimum detectable difference of 5.0 percent independent, 7.1 percent with the design effect. A mean-return edge below that cannot be called; tail frequency is the better-powered outcome. Both numbers are re-estimated from the matched design before the registration.
- Forward confirmation: one cross-section of new setups per quarter (`docs/ideas/2026-12-05-fundamentals-lane-charter.md`, forward archive); the past span is exploratory on restatement lookahead, unquantified.

## 6. Catalyst dating

- Held: `filings_8k_text` (from 2000, `filing_date` is a date, not an acceptance time; form type and item text), 10-K sections and risk factors, and news from 2016-06. Not held: any PDUFA or trial-readout calendar.
- Realized events can be dated from the filing date, known at the end of that date: an 8-K reporting a topline or trial result, an FDA decision (approval, complete response letter), a partnership or licence, a financing (items 1.01, 3.02, 7.01, 8.01 and the text under them), or a news item with a publication time mapped to the next open. A scheduled catalyst (an announced PDUFA date or readout quarter) is dated only from the filing that announced it, never from the event date, and the share of names stating one is unknown.
- The extraction rule is itself preregistered before any look: the item list, a fixed keyword and phrase list per event class, the class definitions, and a hand-labelled audit sample (for example 200 filings, counted for precision and recall) whose result is recorded before the event study runs. A catalyst classifier tuned on returns is forbidden; changes after a look are counted.
- "No catalyst fired" in the window means no realized event of the registered classes; it is a defined subset, not a judgement.

## 6a. Catalyst extraction, first pass on 30 names (2026-12-05)

A feasibility read, not the registered audit. It reads filing text and counts; no price or return was joined. Sample: 30 names drawn at random (seed 61) from the biotech-SIC names that ever had runway of at least 8 quarters; 29 have 8-Ks in the held text.

What the held text covers: `filings_8k_text` holds real text for 2000 to 2004 (thin), 2010 to 2012 and 2020 to 2026. The months of 2005 to 2009 and 2013 to 2019 are vendor answers of status OK with no rows (about 1 KB a year), not missing files. The gap is real, not a request shape on our side: re-queried 2026-12-05, 2007-05, 2015-05 and 2018-05 return 0 rows under the capture's own shape, a wider one-year window, no sort or order, and a CIK or ticker filter for 5 of the 29 names, while 2011-05 and 2021-05 return a full page; the 10-K sections run continuously from 2003 and the risk factors are dense only from 2020 (thin 2015 to 2019, empty before). An event study on 8-K dates therefore reaches only setups with a period end in 2010 to 2012 or 2020 on: 808 of the 1,177 setups; the 369 setups of 2013 to 2019 cannot be dated from held text. News starts 2016-06 and is dense from mid-2021, which does not close the gap.

First-pass rules (keyword classes over `items_text`, no item conditioning yet): 2,114 filings for 29 names, 2020 to 2026. 622 filings (29.4 percent) hit at least one class, and 870 (41 percent) carry only routine items (5.02, 5.03, 5.07, 9.01, 2.02). Hits by class, with the names affected, and a by-hand reading of 6 random hits per class:

| Class | Filings | Names (of 29) | Hits read as a real event |
|---|---|---|---|
| financing (offering, purchase agreement, placement) | 199 | 26 | 6 of 6 |
| scheduled (a stated PDUFA date or readout window) | 13 | 6 | 6 of 6 |
| restructuring (delisting notice, reverse split, wind-down) | 246 | 25 | 5 of 6 |
| partnership (licence, collaboration, upfront payment) | 106 | 26 | 4 of 6 |
| result (topline, primary endpoint, interim data) | 125 | 22 | 4 of 6 |
| regulatory (FDA decision, designation, PDUFA) | 84 | 22 | 1 of 6 |

What it shows:

- Dating works: every hit has a `filing_date`, known at the end of that date. Magnitudes do not: the result and the terms sit in the press-release exhibit (99.1), which is not held, so a class says what happened, not how big.
- The false positives are the cautionary forward-looking-statement paragraph (a list of risks that names FDA approval, orphan designations and endpoints in every filing), stock-option agreements read as licences, and trial-design text read as a result. The registered rule must be conditioned on item (8.01, 7.01, 1.01, 3.01, 3.02) and must strip the forward-looking-statement section before matching; the first pass did neither.
- Scheduled events are rare in the text: only 6 of 29 names state a PDUFA date or readout window in an 8-K, so a scheduled-catalyst feature covers a minority of names and is a stated-intent variant, not the main design.
- With 6 hits read per class the precision figures carry wide error; the registered audit (about 200 filings, precision and recall counted before the event study runs) replaces them. Recall is unmeasured.

## 6b. Audit of the item-conditioned rule, version 1 (2026-12-05)

Rule v1: only the sections of items 1.01, 3.01, 3.02, 7.01 and 8.01; each section cut at its first forward-looking-statement, cautionary or safe-harbor phrase; then the same six keyword classes as the first pass (frozen, not tuned on this sample). Population: every 8-K of the 994 biotech-SIC names with a CIK in the held years (2010 to 2012, 2020 to 2026): 72,904 filings, 37,565 with a conditioned section, 13,510 hit by at least one class. Sample: 25 filings per class drawn at random from that class's hits (seed 61) and 50 from the conditioned filings with no hit, labelled by hand as "this filing reports a real event of the class".

| Class | Hits in the population | Precision in the sample | 95 percent half-width |
|---|---|---|---|
| financing | 4,730 | 25 of 25 = 1.00 | 0.00 |
| scheduled | 263 | 23 of 25 = 0.92 | 0.11 |
| restructuring | 4,453 | 18 of 25 = 0.72 | 0.18 |
| result | 2,254 | 17 of 25 = 0.68 | 0.18 |
| partnership | 2,342 | 16 of 25 = 0.64 | 0.19 |
| regulatory | 1,756 | 14 of 25 = 0.56 | 0.19 |

Recall: 7 of the 50 unhit conditioned filings carry a real event of an admitted class (an underwriting agreement, an at-the-market sales agreement, a note purchase agreement, a facility agreement, a sale to an investor, a reorganization plan, an FDA label approval), so about 14 percent (7 to 26 percent at 95 percent) of the 24,055 unhit filings are misses. With about 11,000 event filings among the hits, recall is about 0.75 (0.64 to 0.87).

What it shows against the 0.8 precision gate of the registration draft (`docs/plans/archive/2026-12-05-special-situations-biotech-prereg-draft.md`, section 5): only financing and scheduled pass at version 1. Result, regulatory, partnership and restructuring fail and cannot enter the decision statistics until a revised rule is audited on a fresh sample; their false positives are the filing mentioning an FDA approval or milestone in a description or exhibit list (regulatory 11), expected rather than reported data (result 8), merger, spin-off and loan-amendment text read as a licence (partnership 9), and SPAC trust and charter text read as a wind-down (restructuring 7). The two passing classes are the least informative about catalysts (a financing is a consequence of a runway, not a catalyst), so the "no catalyst fired" subset of outcome 3 is not defined by what version 1 admits.

Limits: one labeller, who also wrote the rule, with the labels not blind and no agreement figure; 25 per class gives half-widths of 0.11 to 0.19; a merger-driven delisting counts as a restructuring event; a labelled "real event" is judged from the surrounding text of the match, not the full filing. The registered audit replaces this with a second labeller and a held-out sample. The rule as run and the 200 labels are in `docs/plans/archive/2026-12-05-catalyst-rule-v1-audit.md`.

## 7. Execution and delisting

- Thin names mean wide spreads, small capacity and noisy open-to-open returns. The test comes first (costs gate promotion, not the search). A promotion would need a measured spread for each name and a capacity cap per name. The spread data we hold are the Alpaca-era measurements (todo 553); there is no spread history for thin biotechs before it, so an old setup carries no cost estimate and the past span cannot support a net result.
- Delisting and bankruptcy: dead names stay in the population with `listing_end`. The terminal return of a setup whose name stops trading in the window is the return to the last traded price in the daily bars, which is a disclosed bias on the favourable side (a name can trade after bankruptcy on an unlisted venue at near-zero); the sensitivity run replaces it with -100 percent for names whose last bar precedes a delisting and a distress 8-K. Of 1,232 biotech-SIC common stock and ADR names in the overview, 654 (53 percent) are dead names with a statement file.
- Sub-$1 prices: returns are split-adjusted through the corporate-action record (reverse splits are the common biotech event); the setup start requires a close of at least $0.50 so one tick is at most 2 percent of the price, a declared price floor, not a returns screen; a reverse split inside a window must not read as a return, and the split-continuity gate applies.

## 8. Data map

| Need | Source held | Stability across the four captures | Verdict |
|---|---|---|---|
| cash and investments, debt | balance sheet lines | 99.8 to 99.9 percent | usable with disclosure |
| operating cash flow | `net_cash_from_operating_activities` | 99.0 percent | usable with disclosure |
| shares, market cap history | statement shares only | 72 percent; snapshots of market cap | open; variant M only |
| classification | SCH 1,551 symbols; Massive SIC for 36,497 names, dead names included | static, current | SIC stand-in, SCH to populate |
| catalysts | 8-K text, news, 10-K sections | filing date as a date | realized events only |
| daily bars | `market_data_ohlcv_tradeable`, 1d | n/a | held |

## Not in scope here

A scheduled-catalyst extraction, a share-count source, the SCH population from SIC, a spread history, and any look at returns. Each is its own item; none starts before the held-data families and the owner's EDGAR decision.
