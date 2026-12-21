# Pre-registration draft: the combined-feature book (todo 442)

Status: DRAFT 2026-12-06, unapplied; the owner's veto window is open. Written by indicagent-3b for lead indicagent-45 (lane 442). Nothing is filed or counted from this document. No return, target, IC value or sweep result was read to write it. The reads behind it are code, the methodology ledger, the feature registry, the run table's row counts and column names, and timing runs on synthetic arrays.

Governing rules: E17 (the timing statistic and its memory rule for fitted books), E18 (every attempt counted, Romano-Wolf StepM selection, promotion by net expectation), E21 (every measured cell counted), ledger 2026-12-04b (what the interim read forbids), unified design sections 4.1 to 4.5, 5.2, 7.3 and 13, and the family rules in `docs/plans/2026-11-24-family-order-after-1d-corpus.md`. Form: `docs/plans/2026-12-04-family1-short-interest-prereg-draft.md`. Build order: `docs/plans/2026-12-06-combined-feature-book-plan.md` (the certificate's plan; the run and the memory standard are two plans after it).

## 1. Intent

One daily book over every admissible daily stored feature, with member weights fitted inside training folds, judged as one counted attempt (owner ruling 2026-12-05, d4f194a28 and 8f507ab1d; todo 442).

Why: a combined forecast gains significance with the square root of its breadth, and single-cell selection keeps only the strongest cells. Fixed weights assert that every member matters alike, which is false by construction and breaks outright when hundreds of members have uneven coverage. So the weights are estimated, per fold, and every estimated quantity is estimated where no out-of-fold return can reach it.

What exists today (read on 2026-12-06):

- Variable weighting exists (`combiner.walk_forward_ridge`) and has never run on real data. The ledger records no book with a real-data test under E16 or E17 (book_v1 was refused and uncharged).
- That ridge takes a fixed penalty, trains and predicts on complete cases only, and its one certificate (187-08) covers four members, 60 names and the 15m clock.
- The runner refuses every combiner but equal weight for a book whose members are stored feature columns (`runner._check_supported_subset`).
- No stored daily feature route holds size in the book arm. The 184-05 battery measured 6.9 to 7.5 percent rejections at 0.05 for single predictors with 60 to 200 sessions of persistence.
- A family of stored features has no power plant (`families.features` defines neither `validate_plant` nor `make_plant`), so no stored-feature book passes the runner's power stage.
- The runner writes no regime or segment disclosure on a book test.

The book therefore needs five builds before it can run: the combiner, the statistic route, the certificate cells, the power plant and a streaming member path (section 7).

## 2. Goals, non-goals, anti-goals

Goals: honest size with 199 inputs; lambda and every weight fixed inside folds; one preregistration, one real run; reproducible bit for bit.

Non-goals: promotion and costs (the attempt is gross); the costed variant with its kappa (its own attempt later); intraday clocks (todo 748); nonlinear combiners; the IC-Sharpe combiner; regime conditioning (one registered S7 variant later).

Anti-goals, each a failure even if the run completes:

- A hyperparameter chosen outside a training fold.
- A member set, window, grid, floor or statistic changed after a real result.
- A statistic picked after the real result rather than by the null battery.
- A canary or any other control column inside the book.
- A missing member filled with an invented value.

## 3. Approaches considered

| Approach | Verdict | Reason |
|---|---|---|
| A. The ridge as shipped: fixed penalty 1.0, complete cases | Rejected | Complete-case training is empty at 199 members with uneven coverage, and a fixed penalty is not UD-03 (lambda chosen in-fold) |
| B. Ridge with lambda chosen inside each training window, and a declared missing-member rule | Chosen | Every degree of freedom is fixed in-fold; it prices correlated members without a preprocessing step |
| C. Equal weight with in-fold signs | Comparison arm only | Weights are arbitrary by assumption; kept in the battery to show size, never as the book |
| D. IC-Sharpe weighting (UD-03's third combiner) | Not now | Not implemented; its clusters from whole-vintage IC are outcome-informed (review finding 8). A later, separately counted book |
| E. Two books by memory class, or a pod of them | Not now | More attempts; the slow members already sit inside the one book |

My call, under the owner's one-attempt ruling: B.

## 4. The book, part by part

A book is four frozen parts plus its spec hash (design 4.1). The test statistic is named here too because it is what the certificate certifies.

### 4.1 Members: the pinned rule

The member set is the columns the counted 1d sweep recorded on run 0380ad27 (ledger 2026-12-03i), minus every control-origin column.

1. Start from the 203 columns the sweep recorded: stored, registered with a `feature` concept row, admitted by the recorder's own refusals (not path dependent, not a pass-through of a path-dependent builder, not regime origin), applicable at 1d, not timestamp-only, with at least one tested session (ledger 2026-11-27a, 2026-11-28a, 2026-11-25c, 2026-12-04a).
2. Remove the four canaries (`canary_acausal_placebo`, `canary_near_constant`, `canary_noise_gaussian`, `canary_noise_uniform`). They are pipeline controls: the placebo holds at bar i the close-to-close return from i+1 to i+2 by design (`kernels/control.py`, `acausal_control`). The registry flags all four `is_control`.

That leaves 199 members. The rule is registry-derived and was declared before any result existed; no IC value, rank or selected cell enters it (2026-12-04b). Regime buckets stay out by the 2026-11-25c ruling and by design 5.2 rule 3.

| Origin | Members | Origin | Members |
|---|---|---|---|
| price | 88 | residual | 5 |
| volume | 35 | distribution | 4 |
| smc | 31 | macro | 2 |
| vp_sr | 31 | liquidity | 2 |
| | | dividend | 1 |

Member function: `families.features.centred`, the certified input member (cross-sectional rank per row). No sign is declared: the fold's coefficient carries it (the ruling's "in-fold signs"). Source tf 1d, `max_age_rows` 1, the provenance config projection hash pinned per the run's commit. The spec lists all 199 by name; that file is the pinned list.

Declared memory of the 199, from the registry under the default APR windows (recomputed under the pinned provenance config at registration):

| Memory (sessions) | 0 | 1 to 20 | 21 to 63 | 64 to 126 | 127 to 327 | above 504 |
|---|---|---|---|---|---|---|
| Members | 17 | 32 | 53 | 5 | 18 | 74 |

The longest is `rsi_velocity_slow` at 1,163; `rsi_slow` declares 1,148; the supply and demand zone columns 858. The cause is one constant: `WILDER_MEMORY_E_FOLDS = 40` in `kernels/_primitives.py` declares a Wilder recursion's memory at float64 precision, so a period-28 RSI declares 1,120 sessions. The design's own standard for reach is a thousandth of the weight (`horizon.REACH_CUTOFF`, design 4.5), about 7 e-folds. Measured in memory with that constant, nothing written: the longest member is then 396 sessions, the 75th percentile about 220, and none exceeds two years.

This matters because E17 gives a book the memory of its longest member. Section 4.6 states the two cases.

### 4.2 Universe, clock, target and span

- Universe: `universe_membership`, the stage 2 point-in-time membership, the sweep's own universe. No exclusion list. The 5m tier is an intraday universe and does not apply.
- Clock and panel: tf 1d, one bar a session, start 2004-01-02, `end_exclusive` 2025-12-24 (`alpha.validation.oos_start`). `panel.total_return` is declared with `suspect_yield` 0.10: the book holds across session boundaries. The primary is labelled survivor-conditioned, as A5 labels the daily residual family (dividend coverage is 59.7 percent of member cells, ledger 2026-11-21d).
- Target: the S1 residual forward return at horizon 5, `ln(open[T+6] / open[T+1])` from `panel.forward_returns`, `factor_spec` vintage_1. Horizon 5 is the standing convention since E23 and the horizon the stored-feature route is being certified at (todo 669). It is not chosen from the sweep's term structure.
- Member count, stated twice so it is not ambiguous: 199 member signals into the combiner; about 2,000 to 3,900 names a session over 2004 to 2016 (stage 2 preregistration), more later.

### 4.3 Combiner: member weights

A new combiner kind, `ridge_multi`, in a new module beside the certified `RidgeSpec`, whose definitions do not move. At each refit row p:

- Training rows `[max(0, hi - 252), hi)` with `hi = p - 6 + 1`. The 6-row embargo is `fwd_span(5)`, so no target the fit reads overlaps the first predicted row.
- Standardization: per member, the mean and population standard deviation over the training cells that enter the fit, a finite target and the member finite. One population sets the moments and the standardization. A member with zero training spread is absent for the block.
- Missing members: a cell where a member is NaN enters the fold's moments at that member's standardized mean and contributes no term to the forecast. A cell with fewer than `min_members` present members has no forecast. Nothing is estimated for an absent member; it is left out, as design 4.2's combining rule leaves it out of an average. This touches the letter of `no_fill` ("no placeholders reach compute") and is owner question 2.
- `min_members` 100: a cell needs 100 present members to be forecast. A name in its first year of listing still has about 106 present (the members whose memory is at most 63 sessions), so the floor excludes a cell that is structurally thin, most of its members undefined for that name, not one that is merely young.
- Fit: `b(lambda) = solve(R + lambda I, c)`, with R the members' correlation and c their covariance with the target, both over the training cells.
- Lambda, inside each training window: the 252 sessions split into five contiguous blocks; for each block the fit uses the other four and predicts it; lambda is the grid value with the smallest summed squared error over the five blocks, ties to the larger lambda. Grid, pre-registered in the spec: 0.1, 0.3, 1, 3, 10, 30, 100.
- A fold is fitted when at least 8 percent of the window's cells carry a finite target (`min_obs_fraction`; the 187-08 pins are 10,000 of 121,000). A fraction, not a count, so the battery at 60 names and the run at thousands certify one constant.
- Refits: every 21 exchange sessions on the calendar grid anchored at 2004-01-02, so a forward run refits on the same dates (todo 442 item 3). The first refit needs a full window.
- Forecast: the sum over present members of `z_k b_k`.
- Correlated members: no whitening, clustering or dropping before the fit. Ridge prices correlation in the fit (UD-03). In-fold clusters are for reading contributions only (design 13).
- Determinism: closed form, no randomness, one BLAS thread per worker in the solve. Two runs at the same inputs are bit-identical, and a test says so.

### 4.4 Construction: position weights

R1 (`rank_vol_neutral`), the only rule in discovery (design 4.3). Direction +1: the forecast's sign is the direction. Coverage floor 20 names a row. Volatility window 60 sessions, at least half finite, the daily family's convention. The certificate pins the volatility window and the coverage floor beside the combiner's settings, so a run cannot execute a rule the cells never exercised.

### 4.5 Horizon rule

None. Kappa 1, a gross discovery attempt (design 4.4). The costed kappa belongs to the promotion candidate, its own attempt.

### 4.6 The test statistic and its memory

The tested series is E17's `D_s` per session. The memory L is `book_memory` (design 4.5): member memory with the daily target's reach, plus the combiner's training reach (252 + 6 = 258 sessions), plus zero for the horizon rule. In sessions: the longest member's declared memory plus the one-row alignment age (1,164), plus the target's reach 5, plus 258. The 60-session volatility window is below the member memory and does not reach L.

| Memory standard | Longest member | L | First tested session | Tested sessions |
|---|---|---|---|---|
| Today's declared memory (40 e-folds) | 1,163 | 1,427 | about 2014-08 | about 2,870 |
| The design's reach standard (7 e-folds) | 396 | 660 | about 2008-07 | about 4,410 |

Dates are approximations from the rules (252 sessions a year, trading start after the warmup prefix, 60 scored sessions below `s - L`); the runner's own count at registration is the record. Under today's standard a name contributes about 5.9 years after its first scored session, under the reach standard about 2.9.

The standard error is todo 669's fixed statistic: the influence series, with the bandwidth widened by the tested weights' persistence and by the target overlap (h - 1 = 4). The 184-05 evidence is why: the member arm, scored in that form, held to tau 200 where the book arm failed. The plain pre-669 form is reported in the diagnostic cell and never gates.

Selection: the book's `D_s` series joins vintage_1 and StepM tests it at block mean 126 through `stepm_persistent` at the recorded overlap and persistence lags. One series is added.

### 4.7 Where each degree of freedom is decided

| Quantity | Decided by | Reads any out-of-fold return |
|---|---|---|
| Member set | The registry and the sweep's recorded columns, before the run | No |
| Signs | The fold's coefficients | No |
| Standardization | The fold's training cells | No |
| Lambda | Five blocks inside the training window | No |
| Weights | The 252-session training window | No |
| Statistic's bandwidth | The tested weights' own persistence (no returns) | No |
| Regime and segment tables | Reporting only | Reporting |

## 5. One attempt, judged once

- Counting: one series, the book's `D_s`. Fitting inside training folds is not counted (family rules). The vintage_1 universe gains one attempt.
- The real run happens once. No rerun follows with a changed member set, window, grid, floor, horizon or statistic. A variant is a new preregistration and a new attempt with `informed_by`.
- Outcome: the book is selected if its series is in the StepM rejection set of the final read. Not selected is recorded as such. Nothing promotes from this attempt: costs are not in it, and a forward span accrues only to a frozen book, never before 2026-08-08 for a book with `feature_vectors` members (7.3.4).
- Refusals before any real statistic, none charged: no certificate, a failed certificate cell, the static-size precondition, power below 0.5 at the planted IC, an S3 guard, the data gate.

## 6. The certificate at the real member count

Three things admit the run, and all three come from one battery block:

1. The route: a stored 1d feature member in a book with a fitted combiner at horizon 5 on the 669 statistic. Today no such route is certified and `_check_supported_subset` refuses the combiner. The run's plan opens it; the certificate alone does not.
2. The fitted-book certificate for `ridge_multi`: its configuration and its cells, in the form `certificate.fitted_book_refusal` reads.
3. The family's battery pass, bound to the spec's inputs and the battery's code key (`battery_pass.require`).

The 187-08 certificate cannot serve: its ridge cells ran four members, and the last ledger entry records that no battery has simulated a universe of hundreds. The new module's cells do.

The null world. Each member of each name is an AR(1) whose time constant follows its real counterpart's declared memory: 0 gives 1 session, 1 to 20 gives 5, 21 to 63 gives 20, 64 to 327 gives 60, above 504 gives 200. Members of one name share a common factor (0.3 of variance), as stored features do. Members are built from noise independent of every return. Returns follow the daily null of `null_battery_daily_residual` (overnight and intraday split), through S1 in the hostile cells. Members are routed as the runner routes them, the book is built with R1 and scored through the book-level timing path.

| Cell | Members | Names | Stress | What it guards |
|---|---|---|---|---|
| `cfr_mix` | 199, tau by memory class | 60 | none | The null size of the fitted book |
| `cfr_fast` | 199, tau at most 20 | 60 | none | A book of short-memory members |
| `cfr_slow` | 199, tau 200 | 60 | none | The persistence limit |
| `cfr_path` | 199, kernels on the null's own price path | 60 | none | Members that do read past returns, at the L in force |
| `cfr_t4` | mix | 60 | Student t4 noise | Fat tails |
| `cfr_factor` | mix | 60 | Common factor, loadings 0.5 to 1.5, sd 0.5 | Cross-sectional dependence |
| `cfr_static` | mix | 60 | Static per-name means at twice the measured size | The static tilt |
| `cfr_late` | mix | 60 | 40 percent late listings, one late name, 20 percent of names missing a block of members | The missing-member rule |
| `cfr_hostile` | mix | 60 | t4, factor, volatility clustering, late, static, S1 | All together |
| `cfr_hostile_n600` | mix | 600 | As `cfr_hostile` | The name count: fit noise falls with names |
| `cfr_static_n600` | mix | 600 | Static at twice the measured size | The name count |
| `cfr_static_vol_stress` | mix | 60 | Static 0.3 with volatility clustering | Diagnostic only: the known E17 limit |

Arms: every gating cell reports one arm, `book_ridge`, on the 669 statistic. The diagnostic cell reports it beside `report_ridge_e17` (the plain form) and `report_equal_infold` (equal weight with in-fold signs over the same members). The battery driver judges every arm of a gating cell, so a comparison arm can live only where nothing gates.

The rule, fixed before the run: 1,000 simulations a cell, 4,000 sessions, seed bases declared in the ledger before launch, one run. A gating cell holds when its `book_ridge` arm rejects at most the 99 percent binomial bound at 0.05 (67) and at 0.01 (18); 0.00167 is reported. The certificate writer is the judge: it records each cell's `holds` at the two gated levels. The battery driver's own exit code also counts 0.00167 (bound 5), so an exit 1 caused by that level alone is disclosed with the record and refuses nothing. A failed cell is recorded and never tuned away. If a gating cell fails, the finding goes to the lead with its per-cell rates and no book runs.
Amended 2026-12-21, ledger entry <B letter>: the certificate's per-check bound is the binomial quantile 1 - 0.01/33 at each level (75, 22, 8 at 1,000 simulations); declared before any E17 result.

Order: after todo 669's Parts A, B and C, which certify the same statistic, and after the counted answer. One heavy job.

What the certificate does not cover, disclosed: the real cross-section (2,000 to 3,900 names against cells at 600), the real cross-correlation of stored features, and real missingness. The name-scale cells bound the first; the other two are covered only in kind.

## 7. Compute sizing

Measured on 2026-12-06, one thread, synthetic arrays, numpy 2.4.6:

| Component | Measured |
|---|---|
| Fold-moments kernel, 203 members | 16.3 microseconds a name-row (1,000 rows, 60 names); 9.6 to 10.6 at larger shapes |
| Fold-moments kernel, 129 members | 7.2 microseconds a name-row |
| Cross-sectional rank | 0.147 microseconds an element (a double argsort; a single one is about half) |
| 203 by 203 eigendecomposition | 3.1 milliseconds |
| Standard normal draws | 0.215 s per 12.2 million |

Derived, by linear scaling:

| Job | Estimate | At 8 workers | At 4 workers |
|---|---|---|---|
| Battery, 10 cells at 60 names (about 17 s a simulation) | 47 core-hours | 5.9 h | 11.8 h |
| Battery, 2 cells at 600 names (95 to 125 s a simulation) | 53 to 69 core-hours | 6.6 to 8.6 h | 13 to 17 h |
| Battery, total | 100 to 116 core-hours | 12.5 to 14.5 h | 25 to 29 h |
| Power study before the freeze | 20 to 60 core-hours | 2.5 to 7.5 h | 5 to 15 h |
| Real run: S7 pass | about 15 min, one thread | | |
| Real run: 100 power replicates | about 22 core-hours | 2.7 h | 5.5 h |
| Real run: S0 load of 199 columns | Hours; the 1d IC measure took 5 h 9 min | | |

The battery is the size of the StepM battery (about 65 core-hours). It is feasible.

Two constraints the numbers expose:

- The member stack cannot be materialized. 199 members over 5,530 sessions and 12,857 names is 57 GB in float32. S2 to S7, the power replicates and the 600-name cells stream in session blocks: moments accumulate block by block (exact, deterministic), prediction runs per block. Peak memory per worker is about 3 GB (the prefix moments are 1.3 GB at 199 members), about 26 GB at 8 workers.
- `min_obs` as a count cannot certify both the battery and the run, which is why section 4.3 declares a fraction.

## 8. Reporting the attempt carries

None of these gates the run; all are in the attempt's record.

- Regime disclosure, the fixed table of design 5.2 rule 1, with the regime-explained share.
- Segment disclosure by liquidity, size and idiosyncratic volatility (todo 747). The pooled statistic stays the test; a segment becomes a member only if registered before the read that would choose it.
- Contribution by feature origin (nine groups), leave-one-origin-out, computed from the same fold moments. Diagnostics, never tests.
- Member coverage per cell, the lambda chosen at every refit, weight-sign stability across folds, turnover.

The runner builds none of these tables today; todo 747 builds the one mechanism (a label column splitting `D_s`) and the regime groups are columns on it.

## 9. Power

The runner refuses a book whose synthetic power at the pre-declared effect is below 0.5 at the bar (0.05 over `budget_m`), before any real statistic. The pre-declared effect is the planted rank IC of the combined forecast at horizon 5.

A synthetic study runs before the freeze, on synthetic members over the real availability masks: power at 0.005, 0.01 and 0.02. The spec freezes the smallest of the three with power at least 0.8. E17's 2026-09-26 finding (a fitted ridge cost about half the t at IC 0.002) was measured on four members and does not transfer; the study measures the cost at 199.

## 10. Open questions for the owner

Each changes what gets built. Each carries a recommendation.

1. The memory standard. Today's declared memory puts the first tested session near 2014 and admits no name before its sixth year. The design's reach standard (a thousandth of the weight, the rule `horizon.py` already uses) puts it near 2008 with every member kept and no stored value changed. Recommendation: declare two quantities per column, exact memory for the recompute audit, statistical reach for warmup masking, E17's L and the certificates, adopt it by ledger entry with battery evidence in the re-pin window, and register this book under it. Without it the same 199 members register under today's rule and the tested span is the 2014 one.
2. Missing members. A member absent on a cell enters the fold at its standardized mean and adds no term to the forecast. The alternative keeps complete cases only, which leaves the fold nothing to fit. Recommendation: accept, and record per-cell coverage.
3. The books from the selection set (path to the first frozen book, step 2) are specified as equal weight with in-fold signs. You said today that equal weights are arbitrary. Recommendation: once `ridge_multi` is certified, those books use it over the selected cells, and the equal-weight form stays a reported comparison.

## 11. What the interim read forbids

Until the counted all-timeframe answer is read and this registration is filed with its ledger entry:

- No stored feature is joined to a return, a target, an IC or a rank correlation with a return for this book, by the build included. The battery and the power study use synthetic members; the only real arrays they read are availability masks.
- No member, window, grid, floor, horizon, statistic or memory standard is chosen or changed from anything read on this data.
- The sweep's per-cell values and the interim read's set inform nothing here. The member rule was fixed from the registry and the ledger.
- A look taken early is a counted attempt with its disclosure, never a quiet one.

## 12. Ledger entry and adoption (drafts, not filed)

Draft ledger entry: "Registration of the combined-feature book (todo 442) on the vintage_1 universe. Members: the 199 columns the 1d sweep recorded on run 0380ad27, the four canary controls removed. Horizon 5, total-return panel labelled survivor-conditioned, S1 residual target. Combiner `ridge_multi`: 252-session training window, refit every 21 sessions anchored at 2004-01-02, lambda from the grid 0.1 to 100 chosen inside each window by five-block cross-validation, `min_members` 100, `min_obs_fraction` 0.08. Construction R1, kappa 1. Statistic: E17 `D_s` with the 669 standard error at L from the memory standard in force. Adds one series. Informed by: the owner's design ruling and the voided-era feature IC looks, which are disclosed and selected nothing. Battery: the cells of section 6 at the declared seed bases. Looks: none taken."

Owner adoption line: adopt the combined-feature book as registered above, after its certificate passes and the counted all-timeframe answer lands. Lead recommendation: adopt; it is the owner's stated point of the system and the first book whose weights are estimated rather than assumed.

## 13. Not registered here

The 71 refused columns and what each needs: two a memory declaration on their builder (`ctf_momentum`, `ctf_vwap_align`, no recompute), five a calendar-anchored cadence (`adx`, `garch_ratio`, `hma_slope_z`, `hurst`, `shannon`, recompute), about 47 a rolling-window definition in place of an anchored or expanding one (recompute and audit), and the 15 regime columns a rolling-window HMM fit and the conditioning design. They are the book's second version, counted, after the first attempt is recorded.

The 30 date-only and time-of-day columns: they cannot rank names within a day and belong to calendar-conditioned variants. A second horizon. A price-only twin of the spec. The costed kappa. Intraday clocks (todo 748).
