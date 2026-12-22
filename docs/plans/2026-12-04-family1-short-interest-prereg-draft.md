# Pre-registration draft: family 1, short interest (days to cover and its change)

Status: DRAFT 2026-12-04, unapplied; in docs/plans since 2026-12-05 (lead indicagent-e2's ruling). Written by indicagent-61 for lead indicagent-e2 (queue item 2b). Nothing is filed or counted from this document. Every number below that is not a data fact is a design choice declared before any return is read. No short-interest figure has been joined to a return, and none will be until the counted all-timeframe answer lands and the lead files this.

Governing rules: E17 (decision statistic), E18 (every attempt counted, Romano-Wolf StepM selection, net-expectation promotion, one forward confirmation per book), E21 (every measured cell counted). Form: `docs/plans/2026-11-15-family9-52week-high-prereg-draft.md`. Queue entry: `docs/ideas/2026-12-04-post-sweep-hypothesis-queue.md`, family 1. Build state (2026-12-05): todo 736; on main as ab74af90b and 65104fc12 (former branch head 4482e0d1d). Migration 660 (renumbered from 654, lead ruling 2026-12-07) and the writer are rehearsed, not applied. The reader, the kernels and the two draft specs are built and reviewed. The panel fields move the proposer, regime_volatility and monitoring job keys and the recorded battery code keys, so the branch lands after the intraday compute with a methodology-change entry and the two battery pass re-records, as the todo's PRIORITIES row records.

## 1. Scope

Two members on one mechanism, short sellers are informed and short-sale constraints slow the correction. The registration leaves out short interest over shares outstanding (lead ruling 2026-12-04: its shares would come from restated statements), short volume (2024-02 onward is too short a span for the vintage), and any level or ratio built from float (not point in time).

## 2. Hypothesis and sign, stated before any run

Names with high days to cover, or a rising days to cover, earn less over the next month. Sign -1 for both members, horizon 21 sessions, cross-sectional rank (construction R1).

Published prior, not evidence: Hong, Li, Ni, Scheinkman and Yan (2016), days to cover predicts negative returns; Asquith, Pathak and Ritter (2005) and Boehmer, Huszar and Jordan (2010) on short interest levels. Against, stated now: published predictors decay (McLean and Pontiff 2016: 26 percent lower out of sample, 58 percent after publication); the stage 2 universe reaches small and costly-to-short names where the effect lives, but the net result must survive costs; and a positive result (high short interest earning more, a squeeze) is an opposite-sign finding, counted and never promoted or flipped into a registration.

## 3. Members

| Member | Statistic at decision date d | Sign |
|---|---|---|
| S1 `days_to_cover` | the latest figure available at d (a version whose `available_at` is at or before d's decision time), `short_interest / avg_daily_volume`, as Massive serves it (its own `days_to_cover` field, checked equal to the ratio in the no-look probe) | -1 |
| S2 `days_to_cover_change` | S1 at d minus S1 of the previous settlement date's version available at d, divided by the previous value (relative change); NaN when either is missing or the previous value is not positive | -1 |

- The decision time is the open of session d+1: the target is `panel.forward_returns` (market-on-open to market-on-open, `ln(open[T+N+1] / open[T+1])`), so a figure available by the end of d is the last one a row at d may read.
- Availability is the end of the FINRA publication date for the settlement date, midnight New York (`short_interest.available_at`); never the settlement date. An unconfirmed calendar entry (no FINRA capture after its publication date) waits one extra NYSE session (`feature.short_interest.unconfirmed_buffer_sessions`, APR). A revised value is available no earlier than the Massive capture that first served it. Before 2022 FINRA's column is the exchange receipt date; that the figure was public that day is an assumption, disclosed.
- No fill: a name with no version at d (Massive history starts 2017-12-29; delisted names are kept) is NaN; a stale figure is not carried past the next settlement date's publication, and a figure whose settlement date is more than 45 calendar days before the open of session d+1 (the decision time) is NaN (design choice, pinned, never swept; two missed bi-monthly reports).
- Dividend basis: `panel.total_return` is declared; outside `dividend_event_coverage` the target is NaN, never zero.
- The symbol is resolved through `short_interest_current` (Massive ticker spans at the settlement date); a row with no span has a NULL symbol and is not scored.

## 4. Spec, universe, target and span

- Machine form (built on the branch, not recorded): `research/specs/short_interest_h21.yaml` and `research/specs/short_interest_h21_core.yaml`, hashes 8d8aec0af1ad and e7eca4df0119 (first 12 characters, pinned at 4482e0d1d): `kind: family`, `family: short_interest`, horizon 21, `factor_spec: vintage_1`, `panel.fields` `short_interest_level` and `short_interest_change` captured by the snapshot from the point-in-time table, the two members as kernels in `src.intelligence.research.families.short_interest` (pure functions over arrays), each with sign -1 applied inside it, construction R1 `rank_vol_neutral`, the shared coverage floor and guards. A hash moves when the spec text moves; nothing is recorded, and both are re-pinned before the registration is filed.
- Universe and panels: `universe_membership` primary and `universe_membership_core`; the seen-name holdout of the daily residual family applies unchanged.
- Span: scored from 2018-03-01 (the first 21-session window with a published figure plus the 45-day staleness bound) to the vintage end, the same bound every vintage_1 cell uses; the forward span (`alpha.validation.oos_start` onward) is never read.
- Detection: a member's E17 statistic, one-sided negative (sign -1 already applied), is in the Romano-Wolf StepM rejection set at 0.05 over the vintage_1 selection universe. An opposite-sign result is recorded as counted, not promoted.

## 5. Looks and the cost on vintage_1

| Members | Horizons | Panels | Series added |
|---|---|---|---|
| 2 | 1 (h = 21) | 2 | 4 |

After the all-timeframe sweep the vintage_1 universe holds about 4,898 series; this adds 4, so about 4,902. The one-sided Bonferroni bound at FWER 0.05 stays about z 4.26 (it is 4.26 at 4,908), so the family pays no meaningful selection cost of its own. The price is the bar: a member must clear about z 4 over a span of about 8 years from 2018, which the prior alone does not do (the published t is about 3). That is the honest expected outcome and is why p is 0.25.

E21 column rule. The members are research-layer kernels over a point-in-time table, Level 3 candidates (candidate, family, timeframe, horizon), not `feature_vectors` columns, so they are not sweep cells and add nothing to the E21 sweep `n_looks` of any timeframe. If a short-interest quantity is ever added as a stored column, it is registered in `concept_registry` and joins the sweep under its own `n_looks` declaration before its first measurement; a cell measured and dropped after a result still counts. Declaring two members instead of the one that looks best is itself a counted design choice (the second member, the change, is the less likely to clear the bar; it is registered to keep the pair's multiplicity honest).

## 6. Data gate, in order

1. The scope-all data gate for 1d (A3, held identity-gap name-years, 651) passes for the universe.
2. Table: migration 660 applied and the writer run with its load proof (B3c), 312 current calendar dates, 0 rows available before the end of the publication day, the rerun `up_to_date`.
3. No-look probes (read no target): (a) coverage, at least 70 percent of universe name-months from 2018 have a figure at the month end; (b) the finite share of each member per year; (c) `days_to_cover` equals `short_interest / avg_daily_volume` within rounding; (d) the per-session rank correlation of S1 with the selected sweep cells (it reads no return), to report overlap with size and liquidity features.
4. Kernel tests: sign, the 45-day staleness edge, no look at a version before its `available_at` (a figure published on the last session of a month is invisible to that month's rows), split invariance (days to cover is split-free as a ratio of two shares-based figures, but the ratio must not change when `short_interest` and `avg_daily_volume` are both restated; checked on a known split name), and the causality probe.
5. A B2 H0 battery cell for each member (size at 0.05, 0.01 and 0.00167 over 1,000 simulations, the shared rule), and the shared runner work: todo 669 (the h5 route does not apply at h21 but the 1d feature route does), 586 (the failing battery cells) and 588 (admission holes).

## 7. Kill criteria

- No-look: coverage under 70 percent, or a finite share under 50 percent in any year from 2019, closes the family before any look.
- Counted: not in the StepM rejection set closes the family. There is no second horizon, sign or member added after seeing a result.
- Promotion: net expectation at or below zero after the measured spreads (todo 553) means no forward span. Short names are expensive to borrow and the borrow cost is not in the data; promotion discloses that it is unmodeled.
- Forward: the Massive plan ends 2027-01-09 (owner correction 2026-12-19), so a forward span after that needs FINRA's own files. That source is not built (`docs/reference/data-adjacency-register.md`, FINRA short interest with publication dates); a detection without it waits.

## 8. What the interim read forbids

Until the counted all-timeframe answer is read and this registration is filed with its ledger entry:

- No short-interest figure is joined to a return, a target, an IC or a rank correlation with a return, for any member, horizon, subset or name, including by the build (kernel tests use synthetic arrays and the known-split name for invariance only, never a return).
- No member, sign, horizon, staleness bound or panel is chosen or changed from anything read on this data; the only probes allowed are section 6 item 3, which read no target.
- The counted answer's selected cells are not used to tune this family; overlap is reported, not optimized.
- The table and writer may be applied (B3c) because they read files on disk and join nothing to returns.
- A look taken early is a counted attempt with its disclosure (`informed_by`), never a quiet one.

## 9. Ledger entry and adoption (drafts, not filed)

Draft ledger entry, written before any real-data result: "Registration of family 1, short interest, on the vintage_1 universe. Counted design choices: two members (days to cover and its relative change) at h = 21 on two panels, sign -1 declared, the 45-day staleness bound, the one-session buffer on unconfirmed FINRA calendar entries, and the exclusion of short interest over shares and of short volume. Adds 4 series to the vintage_1 selection universe. Availability is the end of FINRA's publication date; the figures are Massive's, captured four times 2026-11-10 to 2026-12-04 with no value changed on any shared key. Lookahead guard: no figure is read before its availability time. Looks: none taken."

Owner adoption line: adopt family 1 as registered above, after the counted all-timeframe answer lands. Lead recommendation: adopt; it is the cheapest build in the queue (the table is done), it adds 4 series, and the forward source (FINRA files) is free.

## 10. Not registered here

Short volume; short interest over shares outstanding; interactions with earnings events or fundamentals (families 2 and 4); a regime-conditioned read; any second horizon; borrow-fee data (Massive serves none).
