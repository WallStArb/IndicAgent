# Pre-registration draft: family 1, short interest (days to cover and its change)

Status: DRAFT 2026-12-04, unapplied; in docs/plans since 2026-12-05 (lead indicagent-e2's ruling). Written by indicagent-61 for lead indicagent-e2 (queue item 2b). Nothing is filed or counted from this document. Every number below that is not a data fact is a design choice declared before any return is read. No short-interest figure has been joined to a return, and none will be until the counted all-timeframe answer lands and the lead files this.

Governing rules: E17 (decision statistic), E18 (every attempt counted, Romano-Wolf StepM selection, net-expectation promotion, one forward confirmation per book), E21 (every measured cell counted). Form: `docs/plans/2026-11-15-family9-52week-high-prereg-draft.md`. Queue entry: `docs/ideas/2026-12-04-post-sweep-hypothesis-queue.md`, family 1. Build state (2026-12-22): todo 736. The reader, the kernels, the panel fields and the two draft specs are on main (ab74af90b, 65104fc12). Migration 660 is applied: the tables `short_interest` and `short_interest_publication` exist, and `short_interest` holds 0 rows, so no capture has been loaded yet; the writer's `--apply` (runbook block B3c) is the step that loads the six Massive captures on disk (2026-11-10 to 2026-12-19). What the panel fields change in the stored job keys and battery pass records is measured at the landing batch (todo 736).

## 1. Scope

Two members on one mechanism, short sellers are informed and short-sale constraints slow the correction. The registration leaves out short interest over shares outstanding (lead ruling 2026-12-04: its shares would come from restated statements), short volume (2024-02 onward is too short a span for the vintage), and any level or ratio built from float (not point in time).

## 2. Hypothesis and sign, stated before any run

Names with high days to cover, or a rising days to cover, earn less over the next month. Sign -1 for both members, horizon 21 sessions, cross-sectional rank (construction R1).

Published prior, not evidence: Hong, Li, Ni, Scheinkman and Yan (2016), days to cover predicts negative returns; Asquith, Pathak and Ritter (2005) and Boehmer, Huszar and Jordan (2010) on short interest levels. Against, stated now: published predictors decay (McLean and Pontiff 2016: 26 percent lower out of sample, 58 percent after publication); the stage 2 universe reaches small and costly-to-short names where the effect lives, but the net result must survive costs; and a positive result (high short interest earning more, a squeeze) is an opposite-sign finding, counted and never promoted or flipped into a registration.

## 3. Members

| Member | Statistic at decision date d | Sign |
|---|---|---|
| S1 `days_to_cover` | `short_interest / avg_daily_volume` from the stored columns of the latest figure available at d (a version whose `available_at` is at or before d's decision time), unfloored and uncapped; a missing or zero `avg_daily_volume` is missing, never a value (lead ruling 2026-12-23, below; Massive's served `days_to_cover` is not read by a member) | -1 |
| S2 `days_to_cover_change` | S1 at d minus S1 of the previous settlement date's version available at d, divided by the previous value (relative change); NaN when either is missing, the previous value is not positive, or the previous settlement date is more than 45 calendar days before the current one | -1 |

- Why the ratio and not the served field (found 2026-12-23 from input values only; no return, target or IC was read): Massive's `days_to_cover` is floored at 1.00, FINRA's convention, and capped at 999.99. Share of rows served as 1.00 while the ratio is under 0.995, on the 2026-12-19 capture, names ever in `universe_membership` from 2018-03 to 2025-12 matched by ticker, settlement dates 2018-01-01 to 2025-12-23, by settlement year:

| Year | Rows | Floored | Share | Capped | Zero volume |
|---|---|---|---|---|---|
| 2018 | 112,684 | 26,539 | 23.6% | 5 | 58 |
| 2019 | 116,595 | 26,902 | 23.1% | 3 | 61 |
| 2020 | 121,230 | 33,574 | 27.7% | 3 | 61 |
| 2021 | 132,259 | 35,388 | 26.8% | 0 | 42 |
| 2022 | 138,378 | 35,132 | 25.4% | 4 | 166 |
| 2023 | 139,316 | 36,059 | 25.9% | 4 | 84 |
| 2024 | 141,379 | 43,094 | 30.5% | 10 | 46 |
| 2025 | 139,855 | 45,065 | 32.2% | 6 | 26 |
| All | 1,041,696 | 281,753 | 27.0% | 35 | 544 |

  Every other row with volume is within 0.0051 of the ratio. The reader still selects the served field; the change is built in section 13 step 2 and lands in step 6, after the 442 counted read.
- The decision time is the open of session d+1: the target is `panel.forward_returns` (market-on-open to market-on-open, `ln(open[T+N+1] / open[T+1])`), so a figure available by the end of d is the last one a row at d may read.
- Availability is the end of the FINRA publication date for the settlement date, midnight New York (`short_interest.available_at`); never the settlement date. An unconfirmed calendar entry (no FINRA capture after its publication date) waits one extra NYSE session (`feature.short_interest.unconfirmed_buffer_sessions`, APR). A revised value is available no earlier than the Massive capture that first served it. Before 2022 FINRA's column is the exchange receipt date; that the figure was public that day is an assumption, disclosed. The first Massive capture on disk (2026-11-10) may already hold FINRA's revisions of earlier settlement dates; the six captures show 0 changed values on 2,258,967 shared keys between the 2026-11-10 and 2026-12-19 captures (39 days apart, probe `scripts/research/short_interest_restatement_probe.py`), which says nothing about revisions made before 2026-11-10. A restated figure and its original are indistinguishable here, so the figure is treated as the final one with its FINRA publication date: a small lookahead in the value, disclosed, not corrected.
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

Governing count (lead ruling 2026-12-22, the count-at-filing rule of the earnings premium draft): the ledger count at filing, 1,897 on 2026-12-22, plus the 4 series this family declares, 1,901. The one-sided Bonferroni bar at FWER 0.05 over 1,901 is z 4.04 with the sd known and z 4.24 (Student t, 93 months) with the sd estimated; `scripts/research/short_interest_power.py` prints both. Disclosed alternative, not the bar: if the all-timeframe sweep lands before the filing, the universe holds about 4,898 series. The one-sided Bonferroni bound at FWER 0.05 stays about z 4.26 (it is 4.26 at 4,908), so the family pays no meaningful selection cost of its own. The price is the bar: a member must clear about z 4 over a span of about 8 years from 2018, which the prior alone does not do (the published t is about 3). That is the honest expected outcome and is why p is 0.25.

E21 column rule. The members are research-layer kernels over a point-in-time table, Level 3 candidates (candidate, family, timeframe, horizon), not `feature_vectors` columns, so they are not sweep cells and add nothing to the E21 sweep `n_looks` of any timeframe. If a short-interest quantity is ever added as a stored column, it is registered in `concept_registry` and joins the sweep under its own `n_looks` declaration before its first measurement; a cell measured and dropped after a result still counts. Declaring two members instead of the one that looks best is itself a counted design choice (the second member, the change, is the less likely to clear the bar; it is registered to keep the pair's multiplicity honest).

Power (synthetic, no return read; `scripts/research/short_interest_power.py`, 93 months of 21 sessions from 2018-03-01 to the search data end 2025-12-23, assumptions in the script header). The smallest true annualised Sharpe ratio of a member's long-short series detected at 80 percent power at the 1,901-look bar: 1.75 with the sd known and all 93 months independent; 1.84 with the sd estimated; 2.10 and 2.24 when overlap and autocorrelation leave 70 percent of the months independent; 2.50 and 2.74 at 50 percent. The power at a true Sharpe of 0.5 is 0.4 percent or less in every row, and at 1.0 it is at most 10.4 percent. The efficiency factors are assumptions; the control-only measurement (section 6 item 6) replaces them. Read plainly: unless a member's true long-short Sharpe is near or above 1.75, this design will not detect it, and a published days-to-cover effect after decay and costs is unlikely to be that large. The family is registered for the information the power-limited answer still gives (a signed, counted estimate), not because a rejection is likely.

## 6. Data gate, in order

1. The scope-all data gate for 1d (A3, held identity-gap name-years, 651) passes for the universe.
2. Table: migration 660 applied and the writer run with its load proof (B3c), 312 current calendar dates, 0 rows available before the end of the publication day, the rerun `up_to_date`.
3. No-look probes (read no target; script `scripts/research/short_interest_nolook_probe.py` covers (a) to (c) and the tied-key count, tested on fixtures, runs after the writer's `--apply` and after E17 has launched; (d) is a separate script on `feature_vectors`, not written): (a) coverage, at least 70 percent of universe name-months from 2018 have a figure at the month end; (b) the finite share of each member per year; (c) the served `days_to_cover` equals the computed `short_interest / avg_daily_volume`, clipped to 1.00 and 999.99, within the ratio tolerance (section 13), a check that the stored columns are the ones the served figure was built from (zero short interest is served as 0); (c) passes only when no row with volume is outside the tolerance, and a miss stops the family until it is explained; (d) the per-session rank correlation of S1 with the selected sweep cells (it reads no return), to report overlap with size and liquidity features.
4. Kernel tests: sign, the 45-day staleness edge, no look at a version before its `available_at` (a figure published on the last session of a month is invisible to that month's rows), split invariance (days to cover is split-free as a ratio of two shares-based figures, but the ratio must not change when `short_interest` and `avg_daily_volume` are both restated; checked on a known split name), and the causality probe.
5. A B2 H0 battery cell for each member (size at 0.05, 0.01 and 0.00167 over 1,000 simulations, the shared rule). Not built (checked 2026-12-23): `families/short_interest.py` names no `NULL_BATTERY`, so `runner.static_gate` refuses both specs before the ledger. The persistent battery and its routes cover horizons 1 and 5, not 21, so this family needs its own battery module.
6. Control and size check (lead ruling 2026-12-22): (i) the control: each member's statistic permuted across names within each session, seeded, scored by the same runner and statistic on the real returns; the permuted statistic carries no information, so its result is the noise floor and the standard error of the statistic, from which the efficiency factors of the power script are replaced by measured numbers. The permutation uses a fixed seed declared at pinning and is a counted read only in the sense that it reads returns with a no-information signal; it is run once. (ii) the shared battery H0 cell of item 5 is the size check.

## 7. Kill criteria

- No-look: coverage under 70 percent, or a finite share under 50 percent in any year from 2019, closes the family before any look.
- Counted: not in the StepM rejection set closes the family. There is no second horizon, sign or member added after seeing a result.
- Promotion: net expectation at or below zero means no forward span; section 11 declares what that is judged on.
- Forward: the Massive plan ends 2027-01-09 (owner correction 2026-12-19), so a forward span after that needs FINRA's own files. That source is not built (`docs/reference/data-adjacency-register.md`, FINRA short interest with publication dates); a detection without it waits.

## 8. What the interim read forbids

Until the counted all-timeframe answer is read and this registration is filed with its ledger entry:

- No short-interest figure is joined to a return, a target, an IC or a rank correlation with a return, for any member, horizon, subset or name, including by the build (kernel tests use synthetic arrays and the known-split name for invariance only, never a return).
- No member, sign, horizon, staleness bound or panel is chosen or changed from anything read on this data; the only probes allowed are section 6 item 3, which read no target. One exception, declared: S1 was changed on 2026-12-23 from the served `days_to_cover` to the computed ratio (section 3) after reading input values only; no return, target, IC or rank correlation with a return was read.
- The counted answer's selected cells are not used to tune this family; overlap is reported, not optimized.
- The table and writer may be applied (B3c) because they read files on disk and join nothing to returns.
- A look taken early is a counted attempt with its disclosure (`informed_by`), never a quiet one.

## 9. Ledger entry and adoption (drafts, not filed)

Draft ledger entry, written before any real-data result: "Registration of family 1, short interest, on the vintage_1 universe. Counted design choices: two members (days to cover, computed as short interest over average daily volume rather than read from the served floored field, a change made after reading input values only and no return, and its relative change) at h = 21 on two panels, sign -1 declared, the 45-day staleness bound, the one-session buffer on unconfirmed FINRA calendar entries, and the exclusion of short interest over shares and of short volume. Adds 4 series to the selection universe (the search data before 2025-12-24; `vintage_1` in the older text), whose ledger count at filing is the one that governs the bar. Availability is the end of FINRA's publication date; the figures are Massive's, captured six times 2026-11-10 to 2026-12-19 with no value changed on any of the 2,258,967 keys shared by the first and last capture, 39 days apart. Lookahead guard: no figure is read before its availability time. Looks: none taken."

Owner adoption line: adopt family 1 as registered above, after the counted all-timeframe answer lands. Lead recommendation: adopt; it is the cheapest build in the queue (the table, reader and kernels are built; the table holds no rows yet), it adds 4 series, and the forward source (FINRA files) is free.

## 10. Not registered here

Short volume; short interest over shares outstanding; interactions with earnings events or fundamentals (families 2 and 4); a regime-conditioned read; any second horizon; borrow-fee data (Massive serves none).

## 11. Promotion, declared before any result

Costs never enter a test statistic (CLAUDE.md evidence rules); they gate promotion only. Declared now:

- Form of the book. Sign -1 on days to cover reads as short the high names and long the low names. Whether the book is long-short or long-only is a construction choice (R1 `rank_vol_neutral` is cross-sectional and long-short). A long-short book needs borrow; Massive serves no borrow fee, so the short leg's borrow cost is unmeasured. A long-only variant (long the lowest days to cover against the universe) is a different series and is not registered here; adding it later is a new counted attempt.
- Cost reference. The measured spreads of todo 553 are the cost input for both legs; the borrow cost of the short leg is added by an assumption stated at promotion (it is not in the data) and the result is reported with and without it.
- Gate. Promotion needs positive net expectation after the spread cost and the stated borrow assumption on the book's own forward span; a detection that is positive only before the borrow assumption is recorded as counted and not promoted.
- No owner question: this section is the declaration; the forward source after 2027-01-09 is the open item of section 7.

## 12. Open list, who decides

| Item | Decided by | Status |
|---|---|---|
| Apply the writer (`--apply`) so the table holds the captures; runbook block B3c | lead (a shared write) | table has 0 rows |
| Design and build of the h21 H0 battery (section 6 item 5, section 13 steps 1 and 2) | lead | not built |
| Order short_interest_source reads by ticker too (todo 736 item b; two tickers on one symbol tie) | a builder, claimable todo | filed with this draft |
| The efficiency factors of the power script | the control-only measurement (item 6) | assumed 1.0, 0.7, 0.5 |
| The ratio tolerance of probe (c), "within rounding" | lead, before the probe runs | 0.0051 absolute (ruled 2026-12-23, section 13) |
| The permutation seed of the control | lead, at pinning | 736 (ruled 2026-12-23, section 13) |
| Registering the family at the stated power | owner, with the other families (adoption line, section 9) | A design that cannot detect a Sharpe below about 1.75 will probably not reject, so the family stays a low-value use of looks (lead 2026-12-22). |
| Forward source after 2027-01-09 (FINRA files) | owner, cost and build | not built |

## 13. Readiness checklist (measured 2026-12-23 about 03:05Z at a5eacc0a9; nothing charged, no return read)

State: the runner refuses both specs (item 5 of section 6); spec hashes unchanged (8d8aec0af1ad, e7eca4df0119); migration 660 is applied, its four APR rows are present and `short_interest` holds 0 rows; six captures are on disk (2026-11-10 to 2026-12-19) and every file body matches its manifest sha256; the FINRA schedule directory holds 97 pages (one captured 2026-12-23) and its manifest. The short interest, probe and power tests pass.

Order of work. A duration is given only where one was measured.

| # | Step | Needs | Can start |
|---|---|---|---|
| 1 | Design the h21 battery: a slow predictor that changes twice a month, independent of future returns, both members, R1, L = memory + h. Independent design review | lead ruling on the design; lead ruling 2026-12-23: a new file outside the pinned closures, reviewed, not wired, not run heavy | now |
| 2 | Build on a wip branch, with tests and an independent review: the battery module; the `NULL_BATTERY` line in `families/short_interest.py`; and the reader change, `short_interest_source.py` taking `short_interest / avg_daily_volume` in place of `days_to_cover`, NaN where volume is missing or zero (the same query todo 824 edits) | step 1 | now; does not land until step 6 |
| 3 | Writer rehearsal (`python -m services.short_interest_writer`, inserts then rolls back), then `--apply`, then the rerun that must print `up_to_date`. The runbook B3c expected counts come from four captures: take the new counts from the rehearsal and check them against the latest capture's record count before applying | lead ruling 2026-12-23: allowed once the writer passes independent review at its current head (changed since the 12-04 review), the rehearsal's counts on all six captures are recorded here, and the applied counts match. Review passed 2026-12-23 (safe to apply); its replay of the six captures expects 2,300,505 `short_interest` rows with 0 revised and 2,641 calendar rows, taken before the 2026-12-23 FINRA capture, so the rehearsal re-records them. That capture ran and settlement 2026-11-30 resolves confirmed (published 2026-12-09) | lead ruling: the first heavy slot that does not delay E17, Part C, the 442 book run or its read; no other heavy job |
| 4 | No-look probe (a) to (c): `scripts/research/short_interest_nolook_probe.py --first 2018-03-01 --oos-start 2025-12-24 --tolerance 0.0051`; tied-key count must be 0 or todo 824 lands first. The script exits 0 whatever it finds: compare `within_tolerance` with `rows_with_volume`, each share with its floor and `tied_keys` with 0 | step 3 | after step 3 |
| 5 | Probe (d): per-session rank correlation of S1 with the selected sweep cells (script not written; reads no return) | step 3, a heavy read; the selected cells | after step 3 |
| 6 | Land the wiring and the reader change with 457 and 824: it moves the runner, StepM and ic_measure code keys, so a gate rerun at the landing head and a methodology-change entry | the 442 counted read done | after 442 |
| 7 | Run the battery on the landed head and bind the pass record (`scripts/research/bind_battery_pass.py`). Run time unmeasured | step 6, the heavy slot | after 6 |
| 8 | Re-pin both spec hashes; file the ledger entry with the count at filing | lead; owner adoption (section 9) | after 4 and 7 |
| 9 | Control (section 6 item 6). It reads real returns with a permuted signal | owner hold lifted (lead ruling 2026-12-23: it does not run under the hold) | after 8 |
| 10 | Counted run, core and primary panels | owner hold lifted; step 9 | last |

Fixed before the probe or the control runs (lead ruling 2026-12-23):

- Ratio tolerance for probe (c): 0.0051 absolute. The served figure carries two decimals, so rounding accounts for at most 0.005; 0.0001 covers float error. I had already compared served and computed values on the capture files when proposing it (next paragraph), so it is not blind to the data, though it follows from the format alone.
- Control permutation seed: 736, the todo number. Any fixed value chosen before the run serves; this one is distinct from the guard and bootstrap seed 183.

Still with the owner:

- The adoption line (section 9).
- A forward source after 2027-01-09 (FINRA's own files, not built), needed only if a member is detected.

 Todo 651 (the 1d data gate of section 6 item 1) is closed; the scope it passed was not re-checked for this checklist.
