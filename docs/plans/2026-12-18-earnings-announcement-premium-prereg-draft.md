# Pre-registration draft: earnings announcement premium (queue family 2) on the S1 residual

Status: DRAFT 2026-12-18 (desk pass 2026-12-22), unapplied; nothing counted, nothing filed, no spec on disk, no event date joined to a return. Every number is sourced from a repo file or marked TO FILL. Form: `docs/plans/2026-12-04-family1-short-interest-prereg-draft.md`. It is the full draft behind `docs/plans/archive/2026-12-05-families-2-5-6-7-prereg-skeletons.md` section "Family 2" and todo 742 (deferred).

Governing rules: E17, E18, E21, `.claude/rules/research.md` (executable returns only, controls never members, costs never enter a test statistic), CLAUDE.md "Research invariants".

## 1. Hypothesis and rationale

Stocks earn a premium in the days after their earnings announcement, because limited attention and announcement-time risk compensation raise expected return in announcement windows. Prior, not evidence: Frazzini and Lamont (2007) on the announcement premium; Bernard and Thomas (1989) on drift, which is out of scope here (it needs an EPS surprise, whose only held source is restated statements; queue doc, dating table). Against: Martineau (2022) reports the effect largely gone in large caps after 2006, which is why the queue carried p 0.15; the skeleton (2026-12-05, family 2 item 5) lowered it to 0.10 because the minimum detectable effect on the held years exceeds the prior. A negative sign is an opposite-sign finding: counted, never promoted or flipped.

## 2. Data source and what exists on main

- Point-in-time basis: Massive statements, float and ratios are not point in time (silently restated; restatement probe in `docs/reference/data-adjacency-register.md` and `docs/ideas/2026-12-04-post-sweep-hypothesis-queue.md`, "Which held Massive data can be dated honestly"). They are not used here. Only event dates are used, never a value.
- EDGAR is closed as a source (todo 735, owner 2026-12-05; `docs/ideas/2026-12-05-fundamentals-lane-charter.md`). The brief's "EDGAR as-filed 8-K" therefore reads as: the held Massive 8-K filings text, `reference/filings_*` on disk (`filings_8k_text`, 7,526 files, monthly from 2000-01, fields `filing_date` and `items_text`; data-adjacency register, status captured-not-used). `filing_date` is a date, not an acceptance time.
- Loader on main: the pure parser only (`src/intelligence/earnings_event.py`, landed d22e3cc48: item 2.02 heading rule, event selection, `window_sessions`). The event table, its single writer and the window kernel are not built; their design is `docs/plans/archive/2026-12-19-earnings-events-table-and-audit-protocol-draft.md`. Todo 742 (deferred) names the three pieces.
- Depth, measured 2026-12-22 on the files of capture 20261219 (read-only, `scripts/research/earnings_event_files_by_quarter.py`, no database): 7,561 monthly page files, 2000-01 to 2026-12. Item 2.02 events (one per accession and cik) by year: 2010 18,453; 2011 18,176; 2012 17,942; 2020 17,558; 2021 18,329; 2022 18,838; 2023 18,302; 2024 17,587; 2025 16,986; 2026 16,495; distinct ciks with an event 3,811 to 4,178 in every held quarter checked. 2000 to 2004 hold 4 to 71 8-K records a year and no event; 2005 to 2009 and 2013 to 2019 hold none. The tested span is the held years before 2025-12-24: 2010 to 2012 and 2020 to 2025, 36 quarterly clusters. The rest of 2026 is the forward span and is never read.
- Rule: the event is knowable from the end of `filing_date`; a feature may use it from the next session's decision time (filing_date plus one session). The open-to-open targets already enter at T+1. The coverage mask comes from `earnings_event_coverage` (design doc section 2): a name-quarter in a gap year is masked, never a zero.

## 3. Members (new atomic features, none stored today)

| Member | Definition | Sign |
|---|---|---|
| E1 `announcement_window` | indicator: the session is within the 3-session window that starts at the first open after the filing date of an item 2.02 event known by the decision time (todo 742: "3-session window kernel") | +1 |

Registered: one member (queue family 2 and skeleton item 1). Candidate extra features (`days_since_announcement`, event-time position in the quarter) are not registered; each would add its own series and waits for a separate entry. Event times are predicted from nothing: a future announcement is never inferred (the shortlist doc, section on earnings: projected dates are not point in time). Kernel: new (the window kernel); registry entry required, which moves code keys and so waits for the key freeze to end (todo 742 note).

## 4. Panel, horizon, target, spec fields

- Panels: `universe_membership` and `universe_membership_core` (queue "Looks" line: 2 panels). Timeframe 1d.
- Horizon: 1 session, construction R1 (cross-sectional rank of the window indicator), pinned from the skeleton (2026-12-05, family 2 items 2 and 3); the window is 3 sessions from the first open after `filing_date`, a design choice, never swept.
- Target: `panel.forward_returns` residualized by S1 vintage 1, total return with the dividend rule; a name with no event in the last 63 sessions carries 0 (skeleton item 3), so the indicator column is not constant.
- Spec: `kind: family`, `factor_spec: vintage_1`, member E1, construction R1, horizon 1 session; `declared_memory_rows` TO FILL; `config_projection_hash` TO FILL at pinning. New optional spec fields go in `_OPTIONAL_*_FIELDS`. Spec hash cannot be computed before the parser, table and kernel exist (todo 742).

## 5. Clustering and seasonality

Announcements cluster by calendar: most names report in the same few weeks after quarter end, so pooled events are not independent. The test unit is the quarterly cluster (queue: "36 quarterly clusters on the held years"), not the name-event; the statistic is a cluster-level mean with a block bootstrap over quarters, and the window indicator is demeaned by calendar quarter-of-year so a fixed seasonal rhythm does not read as premium. `docs/ideas/signal-quarterly-seasonality-opex-risk-off.md` documents the quarterly and opex seasonality in this panel: it is a named control. Control arm (a control, never a member, adds no series and no look): the placebo window E1p is the same 3-session window placed 63 sessions after each event's first open, so it reads only past events and lands in the next quarter's expected report weeks; a seasonal rhythm that lifts E1 lifts E1p equally. Reported beside E1 with the same statistic. If E1p alone reaches the E1 rejection bar the finding is read as seasonality, not announcement, and E1 is not promoted. Effective sample is about 36 clusters, which sets the power: queue estimates 1.06 percent excess detectable at z 4.26 with an assumed 1.5 percent cluster-mean sd; the 0.7 percent prior is below that, so the test is power-limited and says so in the filing.

## 6. Guards

S1 probe and S3 causality probes; no-look data kill: item 2.02 events found for at least 80 percent of universe name-quarters in the held years (queue); parser precision and recall audited on a hand-labelled sample of 200 filings before any look (todo 742); the data gate by materiality (CLAUDE.md), scope 1d. Controls never members: `reversal_21` and the equal-weight book.

## 7. Looks and the family it joins

| Members | Horizons | Panels | Series added |
|---|---|---|---|
| 1 | 1 | 2 | 2 |

Looks declared: 2 series (skeleton file, last section: "family 2 two series"; queue: "1 member x 2 panels = 2 series, on vintage_1"). They join the vintage_1 StepM universe and each enters the n_looks count and the rejection-set bar; a dropped or refused cell still counts. Count at filing: the ledger's latest 1d n_looks on the search data before 2025-12-24 plus 2 (1,896 at ledger line 2287; the 442 book is attempt 1,897, `logs/lead/family-queue-1222.md`); the filing entry states the figure it read and the sum. Ledger entry: appended before any run, the next free methodology-change entry, written before any real-data result, declaring 2 added series, the item 2.02 rule, the window definition and the pinned hash; it moves no gate.

## 8. Additivity

Not in the 199 members: no event or earnings-timing column exists in the registry (`src/intelligence/features/contract/registry.py`; the 199 is a count, `MEMBERS=199` in `null_battery_combined_features.py`, and no named list file exists). Not in the 184-13/14 economic half: those add `kind: economic` members (macro series on decision time), none issuer filings (idea-lane working notes, "economic half additivity", item 7: grep of the 184 plans and prebuilt branch finds no 2.02 or earnings hit). Overlap is conceptual only: price-based windows partly proxy announcement volatility; disclose the sweep seen IC for the volume and range columns. The read (database, not before 05:00Z on 2026-12-22): from the S6 ledger, the 1d `research_run` rows of the sweep for the columns whose concept name contains `volume`, `range` or `turnover`, their seen IC and horizon, listed in the filing entry; the table of values is a disclosure, not a test, and no member is chosen from it.

## 9. Pass rule and what a fail records

Detection: E1's statistic (sign +1) is in the Romano-Wolf StepM rejection set at 0.05 over the vintage_1 universe. Fail: a counted null closing the family; no window, sign or horizon is added after a result. Promotion needs a book registration, positive net expectation after measured spreads and one forward confirmation. Forward source: none held after the Massive plan ends (2027-01-09) and EDGAR is closed, so a detection waits for an owner decision on a source.

## 10. Compute cost

Not measured. The kernel reads about 17,000 events a year from a table and a 3-session indicator, so the cost sits in the S1 residual build the panel already pays; this is a guess, replaced by the smoke's measured seconds before the run.

## 11. Must exist first and heavy-order position

1. Parser, `earnings_events` table, window kernel, registry entry (todo 742); key freeze ended; family 1 landing batch (todo 736) done.
2. Determinism proof for the kernel and any research-layer edit: `repro_frozen`, vacuous until todo 746 is ruled; `tools/gate.py` fails loudly until then.
3. Synthetic power (`scripts/research/earnings_premium_power.py`, no database, no return; tested against a seeded simulation). At 1,899 counted looks (1,897 prior plus the 2 added series) the Bonferroni bar is alpha 2.6e-5 one-sided: critical value 4.04 with a known cluster sd, 4.60 with the sd estimated from the 36 clusters (a real test must estimate it). With the queue's assumed cluster-mean sd of 150 bp over the 3-session window, the true mean detected at 80 percent power is 122 bp (known sd) or 138 bp (estimated sd). At sd 100 bp it is 81 or 92 bp; at 200 bp, 163 or 184 bp. The published prior of about 70 bp is detected with power 0.11 at sd 150 bp (0.06 estimated), 0.56 at sd 100 bp (0.37). The sd is an assumption never measured on these events; Bonferroni is the upper bound on the bar, and StepM prices correlated cells below it. The family is therefore power-limited: it can only confirm a premium about twice the published one. Below power 0.5 at the prior the family is not run unless the owner rules otherwise (open item 1).
   Date clusters (`--date-clusters`, same script; lead request 2026-12-22): announcements cluster by filing date, and the held files give 2,228 distinct announcement dates in the scored years (162,164 events, mean 73 and median 33 per date, up to 594 in a peak week). With dates as the clusters the count is about 2,200, but a date-level test is valid only if the date means are close to independent after S1. Cross-sectional correlation within a date is absorbed by averaging the names of one date, but market-wide and sector moves persist across adjacent dates and the 3-session windows of adjacent dates share two sessions, so the effective count is about n (1 - rho) / (1 + rho) for a lag-1 correlation rho of adjacent date means; the S1 residual removes the market, not what persists in sector and style residuals. Detectable true mean at 80 percent power at the same bar (1,899 looks, sd estimated), by assumed date-cluster sd and rho (effective count in brackets): rho 0 (2,228): 10 bp at sd 100 bp, 21 at 200, 31 at 300; rho 0.5 (743): 18, 36, 54; rho 0.67 (440): 24, 47, 71; rho 0.8 (248): 32, 63, 95; rho 0.9 (117): 47, 94, 140; rho 0.95 (57): 70, 140, 209; rho near 1 returns the 36-quarter answer. The date-cluster sd is an assumption in the range 100 to 300 bp (the quarter-level 150 bp plus per-date sampling noise, which a 33-event date adds at roughly 90 bp if a name's 3-session residual sd is 5 percent); it is not measured. Reading: at 70 bp the date-level design detects the published premium when rho is 0.8 or lower at sd 200 bp or less, and fails to when rho is 0.9 or higher at sd 150 bp or more. So the design clears the prior only if the adjacent-date correlation is moderate; rho and the date sd are not known. They can be measured without reading E1: the lag-1 correlation and sd of date means of the placebo window E1p and of windows at random non-announcement dates, through the research runner, before any look. Until then the date-level claim is conditional.

claimable: false until the heavy slot frees; behind the 442 chain, todo 746 and the counted 1d read. Queue rank: 2 in the post-sweep queue.

## 12. Open questions for the lead

Open after the 2026-12-22 desk pass (who decides):

0. Decision rule (lead ruling 2026-12-22, declared before any measurement): register at announcement-date clusters only if the detectable true mean at 80 percent power, computed from the sd of a date's mean residual return and the adjacent-date correlation measured on control windows by `scripts/research/earnings_premium_cluster_measure.py` (placebo window E1p and random matched-count names; never E1; read-only; seed 20261222, 20 draws), is at most 50 bp (about 0.7 of the published 70 bp, leaving room for a smaller true effect); otherwise the family parks until a wider source exists. The rule reads the larger of the two controls' detectable means. The script is written and tested on synthetic arrays, not run. Run slot (lead ruling 2026-12-22): the measurement is not run fresh. It is a long database read plus several GB, a heavy job, and the heavy slot has no clean window before the 442 counted read (day timers from 05:20Z and 05:45Z to about 09:30Z, the E17 battery from about 09:40Z, Part C after it). It runs in the first heavy slot after Part C (about 2026-12-25 evening), or earlier if a reusable `daily_residual_h5` panel snapshot appears (the script's `--snapshot`). Its runtime and memory have not been measured: nothing is known beyond the estimate above.
1. Source, depth gap and cluster unit: the held 8-K text is the only source (EDGAR closed, owner 2026-12-05); 2013 to 2019 is empty. At 36 quarterly clusters the design is underpowered (lead ruling 2026-12-22: not registered as designed, no look spent). Owner decision: register at announcement-date clusters (about 2,200; detectable 10 to 140 bp depending on the adjacent-date correlation and date sd, section 11 item 3) or park the family. Section 11 item 3 gives the number: 122 to 138 bp detectable at 80 percent power against a prior of about 70 bp; power at the prior is 0.06 to 0.11 at the assumed sd.
2. Second member `days_since_announcement`: never, declared before any result (lead ruling 2026-12-22); not added.
3. The no-look coverage rule (events for at least 80 percent of universe name-quarters): the file side is measured (section 2). The read is written and tested on a fixture, not run: `scripts/research/earnings_event_coverage_read.py` (two read-only SELECTs, `universe_membership` and `ticker_event_current`; an event is joined to a symbol by its ticker string and filing date through the Massive ticker spans, as `short_interest_current` does; unresolved events are counted, not guessed). The lead schedules it after 05:00Z on 2026-12-22.
4. Parser audit labels (design doc section 6): parked as a labeller lane in todo 742, 200 labels unless the power note says otherwise (lead ruling 2026-12-22).
5. Pinning items that cannot be filled before the build: `declared_memory_rows` and `config_projection_hash` (need the kernel and registry entry, after the key freeze ends); the ledger entry number and the n_looks figure at filing.
6. Forward span: none held after the Massive plan ends 2027-01-09; a detection waits on an owner decision on a source.


- A data task is blocking: confirm the held 8-K text is the source (EDGAR closed) and file the parser as claimable once todo 742 un-defers.
- Is the gap (2013 to 2019 absent from the held text) acceptable for a premium test with 36 clusters, or does the family wait for a wider source?
- Add `days_since_announcement` as a second member (2 more series) or never?
