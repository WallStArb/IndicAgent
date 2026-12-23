# Unified research-to-production design: one pipeline from data to a frozen book

**Author:** Claude (Opus 5.5), 2026-09-26, from a section-by-section brainstorm with Brandon
(todo 436). Every decision in section 2 was approved by the owner in that session.
**Informed by:** the owner's charter (design as a council of senior engineers and quants under
Jim Simons' mandate: rigor, radical simplicity, data integrity, no lookahead, modular reuse, a
strict DAG, async I/O).
**Status:** ADOPTED 2026-09-26 by the owner, with methodology-change-ledger E18 (section 7.4).
**Rewritten to current truth 2026-12-05 by owner ruling:** stale content removed, the build
order (section 16) replaced with the current sequence; section numbering, section subjects and
every decision code are unchanged so the ledger, the frozen pre-registrations and the tests that
cite this document by section or code still resolve. The previous text is in git at commit
`bd29d29ca`.
**Parents:** `docs/plans/2026-09-24-evidence-framework.md` (E15),
`docs/plans/archive/2026-09-25-alpha-research-architecture.md` (adopted),
`docs/plans/methodology-change-ledger.md` E16 and E17.
**Absorbs:** `docs/plans/2026-09-26-research-methods-portfolio.md` (working input, section 6
here). **Supersedes:** `docs/plans/archive/2026-09-24-edge-proof-program.md` (condensed to a
stub, todo 568; its verdicts stand).

## 1. Requirement and problem

**The requirement (Musk step 1):** find real edge, through several strategies, that survives
costs, by testing hypotheses fast and counting every look honestly (owner 2026-12-05). Capital
is a future state behind the order, portfolio and execution arms (OMS, PMS). Every stage below
exists to serve that sentence, or it is deleted.

**The problem this design solved.** At adoption the codebase carried two ensemble layers with
no stated relation: the old per-feature-gate chain and the new pre-registered-family research
layer. Both shared the Renaissance premise, many weak signals combined into one forecast, but
the old layer contradicted it in practice: a feature with IC 0.02 in a regime cell of a few
thousand effective observations cannot clear a per-feature gate, so the weak signals were
removed before the ensemble saw them. This design kept one layer, one pipeline, and carried the
old layer's good estimators into it (the IC-Sharpe combiner, the construction arms). The old
chain is deleted (section 14); the design's job now is to run the counted path on the rebuilt
corpus (section 16).

## 2. Decision register

Owner-approved 2026-09-26. Section numbers point to the detail.

| # | Decision | Section |
|---|---|---|
| UD-01 | One pipeline, one job per node; stages named, not numbered, above the research layer | 3 |
| UD-02 | Two distinct weightings: member weights (S7, signals -> book forecast) and position weights (construction rule, forecast -> holdings). A book freezes both | 4 |
| UD-03 | Combiners: equal weight, walk-forward ridge (lambda chosen in-fold), IC-Sharpe weighting; all behind the `Combiner` protocol | 4.2 |
| UD-04 | Construction rules R1, `vol_normalized`, `ic_proportional`, `mean_variance`, `fixed_sign` behind a `ConstructionRule` protocol; R1 fixed during discovery | 4.3 |
| UD-05 | Horizon rule: partial adjustment toward target, kappa derived from the cost model and the signal's own autocorrelation, pinned before the attempt | 4.4 |
| UD-06 | Nonlinearity enters as members first; one regime-conditioning variant; capped gradient-boosted combiner only after the `temporal_integrity` audit passes | 5 |
| UD-07 | Regimes: fixed per-regime disclosure plus regime-explained share on every book test, never gating; conditioning only through continuous state variables | 5.2 |
| UD-08 | Discovery methods named; `ic_proposal` split into in-fold selection (honest) and human reading of corpus IC (outcome-informed) | 6 |
| UD-09 | Iteration uncapped; every real-vintage series a person can see recorded; selection by a step-down multiple test (Romano-Wolf StepM) over everything tried on the vintage; promotion within that set by net expectation; one forward confirmation on a span that starts after the book's freeze where the span was already looked at; sealed shadow for every book in the set | 7 |
| UD-10 | Post-deployment: frozen recalibration rule; structural change as a challenger version with a capital ramp; decay alarms trigger review | 8 |
| UD-11 | Cost policy: discovery and every test statistic gross; promotion requires positive net expectation at a conservative quantile; capital sized on measured net | 9 |
| UD-12 | Cost model staged: first cut (commission, spread) now; impact, borrow constraint, capacity curve at the capital tier; implementation shortfall and cost distributions throughout; borrow snapshots start now; todo 393 folded in | 9 |
| UD-13 | UCR as the recipe book: typed domains, append-only versioned recipes, attempts with typed results, derived research stage, generated ledger | 10 |
| UD-14 | ic_engine shrinks to proposer, IC term structure and member monitoring; feature lifecycle moves from IC gates to data-quality gates | 11 |
| UD-15 | Eight named invariants, each with a check; five bias guards | 12 |
| UD-16 | Contribution accounting, full list, two-level attribution | 13 |
| UD-17 | Delete the old chain; summarize then drop its tables (amended 2026-09-26: raw data permanent, derived data is cache, conclusions are records); re-scope dependent phases and todos | 14 |
| UD-18 | Vocabulary: rename only misleading or colliding names; retired and new terms; todo 430 enforces | 15 |
| UD-19 | Build order: price-only daily families on the stage 2 universe and single-family books run first while the feature infrastructure is built; then delete, data path, research core, features into books, forward, capital | 16 |
| UD-20 | Forward span per book: feature and ctf-like books confirm only on data after their freeze (2026-08-08 at the earliest); price-only families 1 and 2 keep 2025-12-24, disclosed; later start for model-shaped books (ledger 2026-12-23b) | 7.3 |
| UD-21 | Review resolutions (Fable, 19 findings) | 20 |
| UD-22 | Preconception-free discovery: `generated_family`, a registered grammar that enumerates candidate predictors from primitives, selected and weighted only inside training folds | 6.1 |
| UD-23 | Accounting groups inside large families: by feature origin (primary) and by in-fold correlation cluster (beside it); for reading contributions only | 13 |
| UD-24 | Refactor map: refactor only surviving code the design touches, parity-checked; delete the rest (14.6) | 14.6 |

## 3. Target pipeline

### 3.1 Stages

| Stage | One job | Writes | Current state |
|---|---|---|---|
| ingest | Massive archive to the seam 2026-11-16, then Alpaca nightly into `ohlcv_raw`; 15m and 1h derived from 5m | raw bars, then `market_data_ohlcv` through the canonical selection (`bar_source_policy`) | Operating: the archive is loaded and verified, the Alpaca nightly capture runs at 04:40Z; the streaming path stays dormant while no live feed exists |
| feature | Compute features and regime columns | `feature_vectors`, `market_regimes` | The scope-all corpus run computes every stored feature on 5m, 15m, 60m and daily (todo 748 makes those clocks the default for features and families) |
| measure | Standalone IC for proposal, IC term structure, member monitoring | `feature_ic_scores` | Shrunk to this (phase 186, section 11) |
| research | S0 panel -> S1 target -> S2 families -> S3 guards -> S7 combiner -> construction -> S8 book test + contribution accounting | nothing except through S6 | Operating; UD-25's target kernel computes every target |
| ledger (S6) | Sole writer of attempts and recipe versions | `research_run`, `concept_recipe` | Operating (section 10) |
| book | Frozen book record | UCR `book` concept + recipe | Built when a candidate book freezes |
| forward | Runs frozen books forward with the research code | `book_position` | Future state (track E, section 16) |
| capital | Sizing from the cost model, risk limits, kill switch | `portfolio_state` | Future state, behind the OMS, PMS and execution arms (track F, section 16) |
| execution | Interface only until a book passes confirmation | none | Future state |

S0-S9 remain the research layer's internal step codes (already in code). The retired AlphaEngine
"Stage 0-4" numbering is not used.

**S0 universe membership (todo 491).** Every name carries its membership on the row:
`instruments.universe_entry_date` (the UTC onboarding day) and `universe_cohort` (the manifest
batch's selection-rule label), written by the onboarding SOP's single writer. The runner hashes
the S0 snapshot's symbol set (sha256 over the symbol list) onto the run record
(`research_run.universe_hash`), so a promotion or a changed universe changes the run's identity
and a size or momentum test can tell which names were selectable at t. Not a `vintage`: vintage
is the counted data span an attempt is counted on; this is membership.

### 3.2 DAG manifest

One checked-in YAML manifest declares every node, its input tables and its output table. The
orchestrator reads it for run order, `services/service_auditor.py` loads it as `_DAG_ORDER`, and
CI reads it to check that every table has exactly one writer and the graph has no cycle. No code
generation. Manifest: `production/dag_manifest.yaml`; systemd timers are validated against it.

Status note, 2026-12-12: the manifest declares every node and its layer only. The table inputs
and outputs are not in it; `docs/foundation/layer-map.md` owns table-to-writer and
`tests/unit/test_layer_map.py` checks it. The manifest also omits some timer-run units, and no CI
check validates timers against it. The original intent (table I/O and timer validation in the
manifest) is not built.

### 3.3 Idempotency

Every node is idempotent, keyed by its provenance batch record (section 12.1, `lineage`): writer,
per-kernel code key, APR snapshot, an input content digest per (symbol, tf, time range), and the
range covered. A rerun with the same key is a no-op; a resume is safe.

The key is a content digest, not a time watermark: a high-water mark does not change when old
bars are revised (vendor revisions, dividend reconciliation), so a watermark key would no-op
over stale inputs, a silent wrong answer. A revision counter bumped by the ingest writer per
(symbol, tf, range) is an acceptable cheaper equivalent. The code key is per kernel, not one
all-imports key, so a refactor elsewhere does not force a full recompute.

### 3.4 Async

"Async-first" applies to I/O: asyncpg fetches overlapped with compute, Kafka publishes. Numeric
kernels are synchronous, pure and vectorized, parallelized with process pools whose workers
return rows to one serial writer per table (the existing CLAUDE.md rule). Forcing async into
kernels adds complexity and buys nothing.

## 4. The book: forecast, construction, horizon

### 4.1 Definition

A book is four frozen parts plus a spec hash:

1. members: the registered families and their pinned members;
2. combiner (member weights), refit walk-forward by a frozen rule;
3. construction rule (position weights from the book forecast);
4. horizon rule.

S8 tests the construction that will trade. A change to any part is a new book version and a new
attempt (section 7). Refit schedules are anchored to calendar dates, not to the panel's first row
(`combiner.py` `refit_positions` anchors to row 0 today), so a forward run starting on a
different row refits on the same dates and position parity holds.

A book combines families that share one panel, horizon and factor spec
(`spec.py` `_check_book` enforces this). Families on different clocks, such as one on the 15m
grid and one on session legs, combine only at the P&L level as a **pod book**: its series is the
session-level sum of the member books' E17 D_s series, and it is its own book type with its own
attempt.

### 4.2 Combiners (member weights)

All produce `book_forecast[t, i] = sum over k of v_k * s_k[t, i]`; they differ in how `v` is
chosen, always from training folds only.

| Combiner | Weights | Notes |
|---|---|---|
| Equal weight | `1 / N`, sign from the family prior; for a family with no prior (`corpus_family`), sign of the expanding training-fold IC, which makes it an in-fold combiner | E17 default |
| Ridge | `(X'X + lambda I)^-1 X'y`, lambda chosen inside the training folds | Handles correlated members in the fit |
| IC-Sharpe | Mean IC over its time variation, peer shrinkage, Ledoit-Wolf cluster deflation | The old estimator rebuilt as a pure function on the same folds, clusters included (never `feature_ic_scores.cluster_id`, which is computed over the whole vintage); rewards consistency over time, which ridge does not. No admission cut |

As lambda grows, ridge tends to weights proportional to each member's covariance with the target,
so the three sit on one spectrum from no information (equal) to a joint fit (ridge). One
`Combiner` protocol (exists in `src/intelligence/research/combiner.py`), one implementation per
estimator, no second pipeline.

**Missing members.** `EqualWeight.combine` is complete-case across members today, so with many
members of uneven coverage most (row, name) cells go NaN and the cross-section shrinks silently.
Every combiner averages over the available standardized members, with a pinned minimum member
count below which the cell is NaN. This is a combining rule, not input filling, so `no_fill`
holds. Per-row member coverage is recorded in the evidence record.

### 4.3 Construction rules (position weights)

| Rule | Form | Use |
|---|---|---|
| R1 | Rank of forecast, inverse-vol scaled, market-neutral | Fixed during discovery (robust to outliers) |
| `vol_normalized` | Linear in forecast, inverse vol | Candidate; exact P&L attribution |
| `ic_proportional` | `mu = IC * sigma * z` | Candidate; with `vol_normalized` the project's one positive portfolio result (13-ETF diagnostic) |
| `mean_variance` | `w proportional to Sigma^-1 mu`, Ledoit-Wolf covariance | Capital tier; the cost-aware form is tested as its own attempt before promotion, so the promoted book is the traded book |
| `fixed_sign` | Pre-registered direction, inverse vol | Families with a stated direction (momentum) |

All sit behind a `ConstructionRule` protocol wrapping the existing functions in
`src/intelligence/research/portfolio.py`. During discovery only members or combiner vary (one
axis per attempt is recommended practice, not a rule); the construction changes once, at
capital readiness, as its own attempt.

### 4.4 Horizon rule

Each bar the book trades part of the way to its target:
`w_t = w_(t-1) + kappa * (w*_t - w_(t-1))` (Garleanu and Pedersen 2013). In that model partial
trading exists because of costs: with zero cost the optimal kappa is 1, and signal decay enters
the aim portfolio, not the trading rate. Kappa is therefore a cost device, derived from the
first-cut cost model (section 9) and the signal's own autocorrelation (which uses no returns),
pinned in the spec before the attempt, never tuned on outcomes. It is not derived from the IC
term structure: `feature_ic_scores` is computed over the whole vintage, so a kappa taken from it
would be a hyperparameter fitted on outcomes.

Discovery attempts may run gross with kappa = 1, stated in the spec. The candidate for promotion
runs with its costed kappa as its own attempt (section 7.3), so the confirmed book is the traded
book.

### 4.5 E17 memory for fitted books

E17's timing statistic compares weights against a cell mean lagged by the book's memory L. The
runner sets `memory_sessions = max(slot_histories)` for books (`runner.py` S8 call), which covers
members only. A ridge weight at s is fitted on targets inside its training window, which overlaps
the lagged mean's inputs; so do `in_fold_selection`, IC-Sharpe, the gradient-boosted combiner and
kappa below 1 (geometric, unbounded memory). That reintroduces the coupling E17 removed. Rule:
L = member memory + combiner training reach + horizon-rule reach (the lag where the kappa weight
falls below 1e-3). E17's H0 battery gains ridge and kappa cells before any attempt uses them.

## 5. Aggregation, nonlinearity, regimes

### 5.1 Nonlinearity

Every combiner that has fed a book so far is linear. The record on nonlinear aggregation:

- N1 (LightGBM over `feature_vectors`): the headline 1h uplift was 90.6% a cross-timeframe join
  leak (todos 243/245); the corrected residual test flipped significance between adjacent
  hyperparameter values and reproduced bit-identically. Inconclusive. No per-feature gain cap.
- Interaction terms (phase 151 tier 1) entered a linear combiner: 33% gate-clear against 60-67%
  for atomic families; pilot 22.2% at BH-FDR.
- Per-regime linear models (piecewise linear): 234 cells, nothing survived out-of-sample (T2).

Policy, in order:

1. Nonlinearity enters as members first (interaction terms, `s x z_t` state interactions); the
   aggregation stays linear and attributable.
2. One pre-registered regime-conditioning variant.
3. A gradient-boosted combiner with a per-feature gain cap, only after the `temporal_integrity`
   audit passes on every input table. A flexible model finds a leak before it finds a weak real
   signal; this project's first nonlinear "edge" was a leak.

Reasons: at IC 0.01 to 0.03 a nonlinear model needs far more observations per fitted degree of
freedom, and exact P&L attribution needs linearity (section 13).

### 5.2 Regimes

`market_regimes` holds four macro groups: equity (SPY realized-vol percentile x breadth, 9
labels, 2006-), rates (TLT-SHY curve x HYG-LQD credit, 6, 2017-), fx (UUP trend x HYG carry, 4,
2007-), commodity (trend x term structure, 12, 2005-). All are built from rolling z-scores and
causal expanding ranks, so they are causal by construction (unlike the per-symbol HMM, todo 248),
to be confirmed by the audit. Known defects, recorded 2026-09-26: equity breadth uses today's
tag set (`point_in_time` fixes it) and bucket thresholds are APR values chosen after seeing the
history; the stale-since-2026-08-10 defect is handled by todo 411's nightly refresh.

Rules:

1. **Disclosure on every book test,** a fixed pre-declared table for all four groups: per regime
   the share of P&L, mean, HAC t, IC, hit rate and effective observations; per member and family
   by regime; and the **regime-explained share** (the part of book return explained by regime
   dummies alone), which exposes a disguised static bet such as earning only in `low_bull`.
2. **Never gating.** A t of 3 in one of 31 cells is not a finding; no cell refuses a book.
3. **Conditioning only in one pre-registered S7 variant, through continuous state variables**
   (vol z, breadth, curve z, dollar z) as `s` and `s x z_t` members, never through the buckets,
   which discard information and carry post-hoc thresholds.
4. Per-symbol HMM columns stay out of every family until todo 248's walk-forward refit is
   deployed (435's rule).
5. **Segment disclosure (todo 747, owner 2026-12-05).** Every family and book test reports by
   liquidity, size and idiosyncratic-volatility segment.

## 6. Discovery methods

The fixed evidence path is section 7. Methods compete inside it:

| Method | Proposes | Status of the screen |
|---|---|---|
| `prior_family` | 3-8 variants of one published or reasoned mechanism (ledger families 1-10) | Seen-data looks disclosed per family |
| `corpus_family` | Every `feature_vectors` column that passes guards, no per-member prior | Corpus IC table disclosed as context |
| `interaction_family` | Theory-motivated pairwise terms (Interaction Factory v2) | Pilot's 22.2% disclosed |
| `in_fold_selection` | Members selected by IC computed inside each training fold, then combined | A combiner variant; the screen is not biased by it |
| `ic_proposal` | A human reads the corpus IC table and proposes a family | Outcome-informed: recorded with `informed_by`, disclosed |
| `learned_member` | ML-derived members (later) | Declared memory and guards like any member |
| `generated_family` | Candidates enumerated by a registered grammar over primitives, no idea behind any single one (6.1) | Selection and weighting inside training folds only; one attempt per grammar configuration |

The `alpha_score_residual_single_security_15m` idea reopened in the ledger used the old
chain's score as its signal. It is re-expressed as `corpus_family` with the IC-Sharpe combiner,
not read from the frozen table.

### 6.1 Discovery without preconceptions

Prior-driven families test ideas someone already had, and `corpus_family` only reaches the
features someone already designed. Renaissance's reported practice (Laufer's intraday
periodicities, Berlekamp-era pattern searches) included searching the data for non-random
structure with no story attached, then demanding the evidence hold. `generated_family` is that
process under this design's controls.

1. **Grammar, registered before any run.** The only preconception is the grammar, never an idea:
   - primitives: returns at each clock (5m, 15m, 60m, daily), volume, range, gaps (overnight,
     intraday legs), time-of-day and calendar position, cross-sectional and sector (SCH)
     aggregates;
   - operators, all causal by construction: lag, difference, time-series mean, z-score and rank
     over trailing windows, cross-sectional demean and rank, products of two terms;
   - windows from a fixed menu; a maximum expression depth (2 to start).
   The enumerated library holds thousands of candidates.
2. **No admission.** Every generated candidate is a member. Selection happens only inside each
   training fold (`in_fold_selection`, by in-fold IC), followed by ridge, so the out-of-fold
   series is honest however many candidates exist.
3. **Counting.** One grammar configuration plus its selector is one attempt in the selection
   universe (7.1). Changing the grammar after seeing results is a new, outcome-informed attempt.
4. **Guards.** Causality holds by grammar construction; the S3 causality probe still runs on a
   sample of generated members, and `temporal_integrity` covers their inputs. Generated members
   also pass the missing-member rule and the E17 memory rule (4.5); a generated expression's memory
   is derived from its windows.
5. **Compute.** Candidates are never materialized together: in-fold IC uses per-fold sufficient
   statistics (prefix moments, as `combiner.py` already does for ridge), computed one candidate
   block at a time, at the stage 2 universe's scale.
6. **Interpretation after the fact.** A selected generated member with lasting contribution earns a
   recipe card and, where one is found, a mechanism; lacking a mechanism never removes it.

**Standing rule (owner 2026-12-05):** the machine generates hypotheses and proposes members
inside families and new families (todo 440 holds the registered grammar; the scouting ladder is
todo 603). A proposal is a hypothesis, never evidence, and enters through a pre-registration
before its first real-data read.

## 7. Evidence: iterate, count, select, confirm

### 7.1 What is counted

Everything a person can see on the real vintage joins the selection universe: every book
attempt in any runner mode, member evidence runs (real-vintage single-signal books that inform
pruning; family 1's members carry t 13 to 19), and the diagnostic subset refits of section 13
(leave-one-family-out, Shapley). A step-down test prices correlated and weak series cheaply, so
including them costs little and closes the gap where a person inspects K variants and one is
counted. A run that computed a statistic and then ended `failed` still counts.

Not counted: synthetic runs, anything computed inside training folds that no person sees, and
runs refused or guard-failed before any statistic existed.

### 7.2 Iteration and exploration

Iteration is uncapped. The runner gains an `exploration` mode: cheap, recorded as an attempt, and
any return series it produces joins the selection universe. Exploration stays free to do and is
always counted. Every attempt stores its full return series in UCR (section 10), not only its
statistic.

### 7.3 Selection, promotion and confirmation

1. **No bar per attempt.** The ledger shows each attempt's raw statistic.
2. **Selection set.** Romano-Wolf StepM runs over the whole selection universe on the vintage at
   family-wise 0.05 (comparable to E15's 30 x 0.00167) and returns the set of books whose
   statistic beats zero given everything tried. It resamples all series jointly with one
   stationary-bootstrap index draw.
   - Series: each attempt's E17 D_s per session.
   - Calendar: one common session calendar; each series is studentized on its own sample, so
     differing warmup, spans (2006 vs 2010 starts), universes and floors do not bias it.
   - Mean block length exceeds the longest holding horizon in the universe.
   - Ten tweaks of one book cost about one trial; ten unrelated books about ten.
   - Known gap, disclosed: step-down tests assume a fixed model set, while `informed_by` chains are
     adaptive. The forward confirmation covers it.
3. **Promotion (capital decision, not a verdict).** Within the selection set, the book that
   spends a forward span is chosen by pre-declared net expectation from the cost model at a
   conservative quantile. A book whose net expectation is at or below zero is not promoted,
   however strong its gross statistic. The promoted construction (costed kappa, cost-aware
   construction where used) must itself be an attempt in the selection set, so the confirmed
   book is the traded book.
4. **Forward span per book.** The span that confirms a book must be data no one looked at while
   shaping it. `.planning/gate_look_log.jsonl` records 7 scored looks at data after
   `alpha.validation.oos_start` (2025-12-24): Phase 148's `alpha_score`, the gate166 candidates,
   and the `ctf_momentum` decile long-short (gates 1 and 2, twice), the last on 2026-08-07; and
   until 2026-07-02 every IC and ensemble computation included it. So:
   - books with `feature_vectors` members or `ctf_momentum`-like members confirm only on data after
     the book's freeze date, and never before 2026-08-08;
   - price-only families 1 and 2 keep the 2025-12-24 start, disclosed as adjacent to the
     `ctf_momentum` looks.
5. **One confirmation** of the promoted book, named before its span is read, on the
   pre-registered statistic (E16/E17 unchanged). A power-dated test date more than 3 years out
   refuses promotion: a book that needs longer cannot be confirmed in useful time.
6. **Sealed shadow.** Every book in the selection set runs forward in shadow automatically.
   `book_position` output is readable only for loss-limit monitoring until each book's power-dated
   test date, so later promotion choices cannot peek at confirmation data. Shadow books make no
   claims; after their dates they show whether selection picks winners.
7. **Capital** follows the confirmed book, starts small and scales on realized net results (E15).

The Bonferroni bar rises about as sqrt(2 ln M) (t 2.94 at 30 one-sided tries, 3.29 at 100, 3.59
at 300); step-down tests price correlated tries more cheaply still. Counting is cheap; an
uncounted look is what this section exists to prevent.

Amended by ledger 2026-12-23b (7.3.3 and 7.3.4): a model-shaped book's span starts after the training cutoff, and promotion uses a shrunk gross figure.

### 7.4 Methodology-change-ledger entry E18

Adoption records E18:

1. E15's hard M = 30 budget and per-screen Bonferroni bar are replaced by uncapped, recorded
   attempts and Romano-Wolf StepM at selection, over everything a person saw (7.1).
2. Promotion requires positive net expectation at a conservative quantile. Test statistics stay
   gross (the costs-not-gating directive holds for discovery and every statistic).
3. The forward span is per book, with the contamination record of 7.3.4.
4. Unchanged: the single use of each forward span, E16/E17's statistic. Frozen verdicts are not
   re-scored.

## 8. Refining after capital

The deployed book is never edited in place.

| Change | Example | Path |
|---|---|---|
| Recalibration | Scheduled walk-forward weight refit | Part of the frozen recipe; not a change |
| Structural | Add a family, swap combiner or construction | Version N+1: in the selection set on updated data, then a sealed forward shadow challenger beside N. Capital moves on a pre-declared ramp only after a pre-declared paired test (difference of D_s, HAC t) passes at a test date fixed at the challenger's freeze |
| Retirement | A member's contribution leaves its control band | Decay alarm triggers review; removal is a new version on the same path |

The kill switch and risk limits are independent of all three. When data after a forward span
extends the vintage, every prior attempt is re-evaluated on the extended vintage (recipes are
reproducible) and stays in the selection universe; the count does not reset, since the new
vintage is mostly the old data.

## 9. Costs

### 9.1 Policy

| Tier | Costs | Turnover |
|---|---|---|
| Members and families (discovery) | None, gross (standing directive) | Reported only |
| Book (frozen from its first attempt) | Not in the objective; statistic gross | Kappa = 1 in discovery; costed kappa (4.4) for the promotion candidate |
| Promotion (choosing the book that spends a span) | Net expectation at a conservative quantile must be positive | Costed construction tested as its own attempt |
| Capital (after confirmation) | Measured model decides size | Cost-aware `mean_variance` |

Costs never enter a test statistic and never decide whether an attempt passed. They decide which
book is worth a forward span, and how large it trades. A book that cannot be traded at a profit
is not promoted: on the old corpus a 15m slot family measured gross Sharpe 3.8 to 5.3 at about
26x gross turnover per session, where 1 bp per side costs about 65% a year against about 4.7%
gross. Netting happens at book level, so costs are never charged per signal: a weak member's
trades mostly net against others'.

### 9.2 Model

A pure function `cost(symbol, t, Q, side, clock)` behind one interface, used by kappa,
promotion, construction, sizing and the diagnostic band. It is staged: the **first cut**
(commission plus spread) is built for promotion and kappa; impact, the borrow constraint and the
capacity curve are added at the capital tier. `alpha.quant.cost_hurdle.*` are emission
thresholds, not costs, and went with the deleted chain (todo 393 folded in).

| Component | Estimator | Data |
|---|---|---|
| Commission | Alpaca: zero | Broker schedule (todo 437) |
| Fees | Sell-side regulatory fee | Broker schedule (todo 437) |
| Spread | Abdi-Ranaldo (2017) from high, low, close, validated against quotes wherever a quoted source exists | OHLC |
| Fill timing | Daily books: opening auction slippage. Intraday: cross the spread at the next bar open | Same |
| Impact | `k * sigma_daily * sqrt(Q / ADV)`; `k` from the literature, tagged `[conventional]` until fill calibration | Volume, volatility |
| Short borrow | Fee plus availability as a hard construction constraint | The daily borrow snapshot (todo 438) |

Also: implementation shortfall against the decision price is the one cost metric, recorded by
the forward runner from day one; every component carries an uncertainty band and sizing uses a
conservative quantile; each book at the capital tier reports a capacity curve (net return against
capital), which matters most for the small-cap segment.

### 9.3 Borrow is a feasibility bias

A market-neutral book that shorts unborrowable names is not the object that will trade. Borrow
history is not purchasable, so: a daily borrow snapshot for the full universe (todo 438) and a
disclosure on every book test of the share of short P&L from names outside a liquidity floor
(market cap, ADV).

## 10. UCR as the recipe book

### 10.1 Today (live, 2026-09-26)

Measured 2026-09-26 (adoption-time record; current counts live in the registry and the research
ledger): `concept_registry` 302 features, 11 construction rows, 5 `ensemble_strategy`;
`research_run` 5 rows; `concept_evaluation` 590 rows; `concept_parent` and `concept_annotation`
exist; the markdown ledger was the only record for most ideas and all 18 legacy verdicts.

### 10.2 Design

1. **Identity.** One `concept_registry` row per concept, typed domains: `feature`, `family`,
   `member`, `combiner`, `construction_rule`, `book`, `method`. An idea is a row with no recipe
   yet, written the day it is logged; nothing is ever deleted.
2. **Recipes.** New append-only `concept_recipe`, versioned per concept, UPDATE and DELETE refused
   by trigger (the SCH pattern, migrations 367/368): `recipe_hash`, code pointer
   (`module:function`) and commit, pinned params, APR keys with their values at pin time, inputs
   (feature columns; parents through `concept_parent`), universe selector (ITR/SCH predicate read
   point in time), CVR codes validated on insert, mechanism, sources, author, created date.
3. **Attempts.** `research_run` is the attempt table. It carries `recipe_hash`, `informed_by`
   (the attempt whose result prompted this one), and typed headline columns: decision statistic,
   gross Sharpe, mean return, turnover, effective N, span, and the section 13 headline numbers.
   Full series are stored for the selection test and the decay alarm.
   **Built clean, not migrated wholesale** (amendment 2026-09-26). The new schema carried over
   only live concepts and live attempts; every old verdict and dead process became a **summary
   card**: a `kind = 'legacy_verdict'` attempt with the idea, recipe pointer, result numbers,
   known defects, spans looked at, and why it is closed or reopened; flagged not reproducible
   from stored rows, never re-scored. Dropped, not migrated: the rows of the removed lifecycle.
4. **Two axes.** `status` keeps its meaning, the production lifecycle, changed only by
   `ConceptRegistryService`. The research stage (idea -> specified -> registered -> tested ->
   refused, frozen or confirmed) is derived by a view from recipes and attempts, never stored, so
   it cannot drift. "Have we tried this" is one query on that view.
5. **Writers.** `ConceptRegistryService` (identity, status, new ideas through a CLI); the S6
   ledger writer (recipe versions at spec registration, attempts); `feature_lifecycle`
   (feature-domain evaluations).
6. **Generated ledger.** `docs/research/construction-verdict-ledger.md` becomes a generated
   `research-ledger.md` with a do-not-edit header, rendered by the nightly job (unit CI has no
   database, and a pre-commit hook should not need one).
7. **Registry roles.** APR holds defaults and history; a spec pins values at freeze and S0 refuses
   a stored input computed with a different value. CVR validates codes at load. ITR tags are
   usable as members and S1 inputs, read point in time. SCH stays the S1 sector source.

## 11. ic_engine and feature lifecycle

ic_engine shrunk to three jobs, none of which needs the per-symbol x regime grid; the shrunk
engine is `ic_measure`, landed in phase 186 (UD-14):

1. proposer: pooled cross-sectional IC per feature x timeframe x horizon;
2. IC term structure: the same cells across horizons (disclosure and horizon choice for new
   families; not kappa, section 4.4);
3. monitoring: per-member IC over time for members of frozen books.

Regime-stratified IC is kept as disclosure for `regime_volatility` only. The per-symbol x regime
grid is deleted.

Amendment 2026-11-09 (adopted 2026-11-13 with E21): regime-stratified IC generalizes beyond
the `regime_volatility` disclosure to any regime group that exists, as a counted selection context
rather than disclosure only. Conditions: labels come from regime groups that exist and are
walk-forward rebuilt (per-symbol `regime` and `regime_volatility`; the `market_regimes` groups,
broadcast to the panel; designs such as quadrant or fragile divergence enter when built), read
through the refusal gate (`refuse_regime_columns`) so pre-rebuild labels are never stratified on;
missing labels drop rows (no fill); each state keeps a minimum-observation floor; every stratified
cell joins the E18 selection universe as a counted attempt under ledger entry E21; the pooled
`regime_volatility` disclosure output stays bit-identical behind the generic `stratified_ic`
kernel. Incremental IC against family members (level 3) is a runner evidence job per
pre-registered family, never `ic_measure`. The purge rule below (target windows end before
`alpha.validation.oos_start`) applies to every IC row, stratified or pooled.

Targets come from the research kernel (`panel.forward_returns`) on an S0 panel, never from a
stored table (UD-25, section 14.7). Horizons follow the multi-timeframe design's D1: an intraday
horizon stays inside one session, and decay beyond a session is measured on the daily clock. The
fixed `alpha.ic.lookahead.<tf>.<scale>` columns went with the `forward_returns` table.

IC rows whose target window ends at or after `alpha.validation.oos_start` are purged. The bound
is `bar_ts <= training_window_end` (set in the removed `ic_engine` service), so the forward returns of the
last bars reach past the vintage end by up to the horizon: a small leak into the forward span. The leak may still
apply: `ic_measure.refuse_reaching_oos` bounds `training_window_end` only, not the target window.

Feature `status` changes meaning: computed, valid, coverage above the floor, decided by
data-quality checks. Weak standalone IC is not a reason to stop computing a feature; under E15
that would drop data that could contain signal.

## 12. Invariants and bias guards

### 12.1 Invariants

| Name | Rule | Check |
|---|---|---|
| `temporal_integrity` | Every stored fact records or derives when it became knowable; every read for t sees only facts known by t | Stored-table audit: for sampled (symbol, t), recompute the writer's output on inputs truncated at t and compare with the stored row (about 1k points a night). Details below the table. CI on fixture panels; nightly after the refresh on the corpus, to an audit table, failing loud. Covers `feature_vectors`, regime columns, `market_regimes`, factor loadings, IC |
| `determinism` | Any output reproduces bit-exactly from (input snapshot hash, code key, recipe or spec hash) | `scripts/research/determinism/repro_frozen.py`, landing with the first frozen book |
| `single_writer` | One writer per table, one direction, no cycles | DAG manifest (3.2) plus a CI scan of SQL write statements; enforced by the database through per-writer roles and grants generated from the manifest (14.5) |
| `no_fill` | Missing is NaN; warmup masked by declared memory; no placeholder reaches compute | S0 warmup mask and coverage floor (435) now; writers emit NULL during warmup at the next planned recompute |
| `point_in_time` | Universe, classification, tags and parameters read as of t | APR values: the value pinned at the book's freeze, and every stored row records which values computed it (via `lineage`). "APR as of a 2012 bar" is not meaningful: `config_history` starts 2026-06-13 and 255 of 847 keys have no history row. ITR tags and universe flags as of t (current flags; 185 D8's forward capture was descoped 2026-09-26); equity breadth made point in time |
| `lineage` | Every output traces to its recipe and run | Research rows carry a run id; bulk tables get a provenance batch record (writer, per-kernel code key, APR snapshot, input content digest, symbol x tf x time range), no per-row column on compressed hypertables (the 768 GB disk-full class). The same record is the idempotency key (3.3) |
| `asset_agnostic` | Asset class is data, not a code branch | CI scan for asset-class branches in compute paths |
| `pure_compute` | Pure functions over arrays; state only at the edges | Enforced by `temporal_integrity`: its audit needs a pure `compute(inputs up to t)` entry point per writer, so an impure writer cannot be audited and fails |

**`temporal_integrity` audit details.**

- `feature_vectors` stores `real` (float32) columns, so the recompute is cast to float32 and
  compared exactly (or within 1 ulp). A float64 relative tolerance would fail every row.
- Truncation uses availability time (bar end plus any publication lag), not the stored timestamp.
  Higher-timeframe bars stamped at bar start are the N1 cross-timeframe join leak class, and a
  timestamp-truncated audit would pass them.
- Cross-sectional features (breadth, cross-timeframe broadcast) truncate every symbol's inputs,
  not only the sampled one.
- The audit records the input content digest, so a mismatch caused by a later input revision is
  told apart from lookahead.
- The pure entry point is `backfill_feature_factory`'s batch path, not a new implementation.

**Existing rows carry no provenance.** The 89 GB of `feature_vectors` had no record of the APR
values or code that computed it, so a stored input computed with a different APR value cannot be
told apart. That was one driver of the full feature recompute under provenance batches
(section 14.2 and 16).

**Expected first findings,** stated before the first run so it measures known debt: HMM regime
columns fail `temporal_integrity` until todo 248's refit is deployed; universe flags and equity
breadth fail `point_in_time`; features written with since-changed APR values fail the pin
check.

Order: `temporal_integrity`, `no_fill` and `point_in_time` precede any new combiner work (data
quality first); `single_writer` and `asset_agnostic` are cheap CI checks, landing any time;
`determinism` lands with the first frozen book.

### 12.2 Bias guards

| Guard | Rule |
|---|---|
| Uncounted backtests | Research reads of `feature_vectors` and of bar panels (targets are computed from them, UD-25) go through the runner (exploration mode included), which records every attempt. A CI boundary test (the `market_data_ohlcv` pattern) fences committed code that bypasses it; pre-existing scripts go on an allow-list with reasons. Ad hoc queries cannot be fenced; the forward span remains the the backstop |
| Forward-span leakage | `snapshot.py` already refuses `end_exclusive` past `alpha.validation.oos_start`. That key becomes write-once (DB trigger refusing updates), so one config write cannot silently reopen the span |
| Survivorship | The stage 2 universe is today's tradeable names plus history under the frozen stage 2 rule, and both research universes read current state (`snapshot.py` reads `valid_to IS NULL` tags and classification; `universe_symbols` reads current flags). Every attempt states its universe as of t and carries phase 185 D0's survivorship bound; daily cross-sectional books also report a delisting-return sensitivity (a fixed delisting return applied at a Shumway-style hazard), since reversal books are the most exposed; books on long-lived ETFs are disclosed separately. The forward runner books a held name that stops trading at a delisting return rather than dropping it |
| Parameter hindsight | A structured APR provenance column; values tuned on outcomes (`[rca_analysis]`, `ml_learned`, anything tuned on IC or returns) are disclosed for every book that uses them. `[conventional]` values are not hindsight |
| Second implementation | The forward runner executes the same S0-S7 code on new rows and reads nightly batch features only. Positions for overlapping rows are bit-identical between research and forward (parity test); 184 B2's kernel parity test covers features |
| Forward runner edge cases | Forward mode is the only sanctioned read past `oos_start`, keyed to a frozen book id. It fails loudly when a member's coverage falls below its in-sample band or a member stops being computed. Emitted `book_position` rows are append-only; a later recompute that differs raises a data-revision alarm instead of overwriting |

### 12.3 Protocols

Extension surface is three protocols: `PredictorSource` (today `SignalSource`), `Combiner`
(exists), `ConstructionRule` (new, wraps the existing arms). Families are data (spec YAML) plus
pure functions. The forward runner uses the same three.

## 13. Contribution accounting

A standard output of every book test. Two questions with different measures: who earned the
return (attribution, additive) and who is necessary (marginal, counterfactual).

1. **Attribution at two levels.**
   - Forecast level, exact for any construction:
     `cov(book_forecast, r) = sum over k of v_k * cov(s_k, r)`; each member's term is its share of
     the forecast's predictive content. The primary table.
   - P&L level: exact per-member split (walk-forward weight x member P&L, plus Euler risk shares)
     for linear constructions (`vol_normalized`, `mean_variance`). R1 ranks the forecast, so
     member terms do not add up to book P&L; under R1 the P&L split is by family Shapley values
     (item 3), which sum to the total by construction.
2. Leave-one-family-out: walk-forward refit without family k; change in the book statistic.
3. Shapley over families, when a book has 4 or more families (below that, leave-one-family-out
   plus weight-sign stability says the same): subset refits with the book's own combiner (ridge
   closed form, or equal-weight subsets under the default) on the book's own folds, exact up to
   about 12 families, sampled beyond. Catches what leave-one-out misses: two redundant families
   each look unnecessary when removed alone.
4. Uniqueness (each member residualized on the others) and effective breadth (eigenvalues of the
   signal correlation matrix).
5. Standalone vs in-book table: ic_measure IC beside in-book contribution; flags
   strong-but-redundant and weak-but-additive members; tests whether `ic_proposal` picks
   contributors.
6. Stability by sub-period, regime (the 5.2 disclosure table) and lag; weight-sign stability
   across folds (a cheap overfitting tell).
7. Turnover and cost share per member.
8. Forward monitoring: per-member realized contribution on a control chart against its in-sample
   expectation; leaving the band is the decay alarm (section 8).

**Accounting groups inside large families.** Items 1-3 need groups to split. A prior-driven
family is small enough to read member by member, but `corpus_family` and `generated_family`
(one family each, members in the hundreds to thousands) leave leave-one-family-out and Shapley
nothing to split. Inside them, contributions are read by:

- **feature origin (primary):** the feature phase or grammar branch that built each member (SMC,
  VP/SR, calendar, momentum, volatility, ...; for generated members, primitive and operator).
  Readable and fixed in advance.
- **in-fold correlation clusters (beside it):** clusters computed inside each training fold,
  never from full-vintage data.

Accounting groups exist only for reading contributions. They never decide admission or weights,
so they cannot bias the test.

Discipline: diagnostics, not tests; per-member t-stats are not significance claims. They never
edit the book they measure: a pruned book is a new version, outcome-informed, and a counted
attempt. Compute-only S8 extension; headline numbers are typed columns on the attempt; series
stored; `BookTracker` emits per-member series in forward shadow.

## 14. Deletions, fencing and re-scoping

Sections 14.1 to 14.6 were executed by phases 185 and 186. Records:
`.planning/phases/185-daily-data-foundation/`,
`.planning/phases/186-old-ensemble-chain-retirement-and-ic-engine-re-scope/`; git history is the
archive. What remains binding is stated here.

### 14.1 Delete (git history is the archive)

Executed in phase 186. The old chain (combiner, ensemble IC, event and frame writers,
counterfactual gate, publisher and its operating scripts) is deleted; `alpha_publisher` was
replaced by `BookTracker` and `BookPositionWriter`. Decisions that still bind: the IC-Sharpe
estimator survives as a `Combiner`; the construction arms survive as `ConstructionRule`
implementations; the cross-sectional spread tracker service went when R1 covered it.

### 14.2 Summarize, then drop (amended 2026-09-26)

The rule binds: **raw data is permanent, derived data is cache, conclusions are records.** Market
data (bars, dividends, raw vendor observations) is the only thing that cannot be regenerated and
is kept forever; it is what "never drop data that could contain signal" protects. Anything
computed by code can be rebuilt from git history plus raw data; once the process that made it is
dead, the cache has no reader. What was learned lives on as summary cards in UCR (10.2 item 3).

Executed: the deleted chain's tables were summarized then dropped;
`feature_ic_scores_history` was dropped (an archive of superseded IC rows, no decision reads it);
`forward_returns` and its writer went after kernel parity (UD-25, 14.7); `feature_vectors` was
rebuilt append-only under provenance batches (never-computed and duplicate columns removed,
drift report, swap, old table dropped), not refreshed in place; `.planning/gate_look_log.jsonl`
is kept (a conclusion, not a cache).

**Safeguards, still binding.**

1. Summary cards are written and checked before anything is dropped.
2. Every drop is a migration committed in the same breath as it is applied, after a repo-wide
   consumer grep.
3. Nothing is dropped while another session's run reads it.
4. Performance-investigation SOP for every operation on a compressed hypertable.

### 14.3 Re-scope

Executed at adoption. The re-scopes that still bind: phases 156-157 are `portfolio_state` and
sizing on top of construction and the forward runner; phases 158-159 are interface only, then
fill-calibrated costs, after a book passes confirmation; precedent predictors enter as family
members; phase 184 follows the multi-timeframe design revision 3 and UD-25; the edge-proof
program is superseded by this design (archived stub, todo 568).

### 14.4 Todo dispositions

Executed 2026-09-26 through phase 186: the moot gates and lifecycle todos closed, the
selection-side todos folded under `ic_proposal` and `in_fold_selection`, the deletion work folded
into phase 186, the rebuild inputs kept. Dispositions are in git.

### 14.5 Database hygiene (best-practices audit, 2026-09-26)

Read-only audit of the live database, 2026-09-26. The 2026-09-26 findings on row-at-a-time
inserts, duplicate indexes, tables without a primary key, connection timeouts and the
`postgres-exporter` collectors were executed in phases 185 and 186. Still open, owned by the
research-core phase (187): one role per writer with grants only on its own tables, read-only
roles for readers, generated from the DAG manifest (`single_writer` enforced by the database);
foreign-key indexes in the clean UCR schema; the auditor inventory (live with an owner and an
action, or archived); `shared_buffers` and `work_mem` tuning after measurement.

### 14.6 Refactor map

Executed in phase 186: the kernels moved to one kernel registry (declared inputs, memory and
dtype, pure `compute(inputs up to t)`, the entry point for the rebuild, the `temporal_integrity`
audit, the forward runner and 184's kernel table); ic_measure was written fresh beside the old
engine and run to parity, then the old engine was deleted (strangler); one bulk-load primitive
(`COPY` in chunk order, compress each chunk when complete, provenance batch record, content-digest
idempotency key); one batch feature path; regime walk-forward as the only mode; lifecycle shrunk
to data-quality checks; both the auditor and the corpus pipeline script read the DAG manifest;
about 34k lines of dead chain and analysis scripts went.

**Rules for every refactor, still binding.**

1. Parity before and after: a refactor commit changes no output (byte-identical float32 on a
   feature sample, identical IC on pooled cells); behavior changes are separate commits.
2. No edits to modules `ic_engine` imports while a corpus run is live or resumable.
3. APR migrate-as-you-go applies to touched code.
4. Refactor behind tests; add tests first where a module has none.

### 14.7 One bar grid, one target kernel (UD-25, amended 2026-09-26)

**The problem, measured 2026-09-26.** The forward return had two implementations with two
definitions. The `forward_return_writer` service (deleted in phase 186) wrote `forward_returns` with SQL `LEAD()` over
traded rows, four fixed horizons per timeframe from APR, no session gate for intraday.
`panel.forward_returns` in the research package computes the same formula on S0's fixed session
grid for any horizon and never lets an intraday target cross a session. Real data, 2023 to 2025,
kernel on S0's grid against the table:

| Timeframe | Horizon 1 | Longer horizons |
|---|---|---|
| 1d, 41 names | identical | 0.03 to 0.06% of rows differ, by up to 0.11 log return |
| 5m, 16 names | identical | 1.6 to 6.9% differ; 467k extended rows exist only in the table |
| 1h, 16 names | identical | 20 and 60 bar horizons exist only in the table |

The differing rows are gaps: where a name did not trade on a bar, the table's "N bars ahead" is
N traded bars, so its holding time stretches with illiquidity, a liquidity-dependent horizon in
the names where it matters most. The kernel holds the horizon fixed. The table's cross-session
intraday horizons are executable, but the multi-timeframe design's D1 retired them in favor of
daily-clock lags. The table is also stale by construction: 1,008 1d bars on 4 names (2024-01 to
2025-07) have no row because they were backfilled after it was written; it covers 233 of 932
names and ends 2025-12-23.

The grid had the same fault one layer down (todo 446). Stored 15m bars equal aggregated 5m
exactly. Stored 1h bars, where present, equal aggregated 5m exactly, but 39 of 231 names (SPY
included, every year 2006 to 2025) have no 09:30 to 10:00 bar, only a zero-volume 09:00
placeholder, while the other 192 have a partial 09:30 bar. 1h features for those names never
see the open, and a cross-sectional 1h row compares different intervals.

**Decision.**

1. **One grid.** The derivation writes 15m and 1h bars from 5m on session-anchored edges; stored
   vendor 15m and 1h bars are raw observations, not what readers see. Features, targets, S0 and
   the forward runner read one grid. The multi-timeframe design's B1 aggregation leaves S0.
2. **One target kernel.** `panel.forward_returns` is the only forward-return definition: the
   research runner, the shrunk ic_engine and the forward runner call it. Measured cost: all four
   5m horizons on 91M cells in about 5 s on one core, against 61 s to read the same returns from
   the table; the bar panel is loaded anyway and cached as a content-hashed snapshot. The
   proposer runs it in symbol chunks (columns are independent, so chunking is exact) to bound
   memory at the stage 2 universe's scale.
3. **Quality flags move to bars.** The writer's `suspect` flags, corroboration pass and
   `has_gap_before_entry` describe bars, not returns; they become D2a scrubbing flags on the bar,
   which every reader sees.
4. **Revision detection moves to bars.** ic_engine's `forward_returns.computed_at` watermark is
   replaced by the bar content digest (3.3).
5. **Deletion order.** The shrunk ic_engine was written on the kernel beside the old engine;
   parity on pooled cells, with the gap rows above as the only disclosed difference; then
   `forward_return_writer`, the `forward_returns` table, the fixed lookahead APR keys and the
   scripts that read the table went in one change. A stored cache comes back only if a profile of
   the new proposer shows recomputation dominates; it would be written by the same kernel, keyed
   by the bar content digest, with a parity test.
6. **Order against the rebuild.** The derived 15m and 1h grid landed before the `feature_vectors`
   rebuild, so the most expensive recompute in the plan ran once, on the right bars.

## 15. Vocabulary

Rule: rename only where a name misstates the role or collides; everything else keeps its name.
Todo 430 enforces (curated bans, full-tree ratchet, YAML/SQL/dashboard coverage); this section is
its input.

### 15.1 Collisions

| Collision | Resolution |
|---|---|
| Brief's invariants I1-I8 vs intelligence tiers "I1 price dynamics" ... "I4 regime state" | Invariants named by concept (12.1) |
| Methods D1-D5 vs phase 185 stages D0-D8 and phase 183 requirements D-01 | Methods named (section 6) |
| Research S0-S9 vs AlphaEngine "Stage 0-4" vs pipeline labels | Pipeline stages by name (3.1); S0-S9 research sub-steps only; AlphaEngine stages retired |
| "signal" (archived v2.x trade hypothesis) vs `research/signals.py`, `SignalSource` | `predictors.py`, `PredictorSource` (todo 430 step 4) |
| Two meanings of "weight" | `member weight` (S7) vs `position weight` (construction); S7's output is the `book forecast` |
| `book`, `book version`, `screen` glossary entries (ridge only; spends one of M) | Redefined per sections 4.1 and 7 |
| UCR `domain = 'construction'` holds families | Split into typed domains (10.2) |

### 15.2 Retired terms

Legacy entries kept with a pointer to the replacement, banned in new code and docs:
`AlphaEngine` as a system, `ensemble alpha`, `alpha score`, `alpha emitter`, `ensemble optimizer`,
`alpha scorer`, `weight_version`, `sleeve`, `IC discovery` as an admission step.

### 15.3 New terms

`construction rule`, `horizon rule`, `frozen book`, `forward runner`, `champion`/`challenger`
(reused, now for books), `recipe`, `recipe version`, `attempt`, `research stage`,
`selection test`, `decay alarm`, `contribution` (attribution vs marginal), `state variable`,
`regime disclosure`, `provenance batch`, `summary card`.

### 15.4 Names in code

`BookTracker` (compute) and `BookPositionWriter` (persistence), checked against
`docs/foundation/naming-system.md`'s suffix taxonomy at plan time ("Publisher" means DB -> Kafka,
which is no longer the job). Kept: `ic_engine`, `feature_lifecycle`, `ConceptRegistryService`,
`regime_writer`. New tables: `concept_recipe`, `write_provenance`, `book_position`.

Renames land with the implementation of each piece. Research-package renames wait for phase
183 plan 10 and family 2 to finish, together with todo 430 step 4.

## 16. Build order

The goal (owner 2026-12-05): find real edge through several strategies. Capital is a future
state behind the order, portfolio and execution arms (OMS, PMS); the forward-runner and capital
tracks (E and F) are future state and todo 745 is deferred (superseded in part 2026-12-23: the todo 745 minimum slice is built now; the capital phase stays deferred). Research attempts never queue behind
infrastructure.

| State | Work |
|---|---|
| Done | The Massive archive loaded raw (2003-09-10 to 2026-11-18, verified); canonical = Massive to the pinned seam 2026-11-16 (`config/bars/massive_archive_end.json`), then Alpaca SIP, no IBKR (ledger E22); 1m and 4h are not canonical; the Massive plan lapses about 2026-12-10 and is not renewed; the stage 2 universe preregistered (todo 609, `docs/plans/2026-11-13-stage2-universe-preregistration.md`, 12,857 securities, frozen with dated amendments); the step 7 canonical rebuild, re-pin and D5 timers done; the data gate at scope 1d passes; phases 183, 185 and 186 landed (research layer, daily data foundation, old-chain deletion and ic_measure) |
| In flight | Status 2026-12-12: the counted 1d run is the first target (ruling 2026-12-11: the 5m data program does not hold the first counted answer). The scope-all run (95952bd9) was abandoned on 2026-12-11 after its pin gate refused on 5m slot coverage; the intraday run follows later as its own run, after the 5m data program. For the 1d answer: the record (declared before its read), the IC measure, the StepM battery at block 126 (todo 698), then one `select_books --battery` read over the vintage_1 attempts; `docs/plans/2026-12-04-post-alltf-ic-sequence.md` owns the steps and `.planning/STATE.md` the run id and counts. The intraday records (1h 820, 15m 1,224, 5m 1,230 attempts, each declared before its record) belong to the later run |
| Next: research designs after the counted answer, in order | Books built from the selected cells; the combined-feature book (todo 442), one regularized book over every admitted daily feature, fitted walk-forward and judged as one counted attempt; the old families (families 1 and 2) refined and refreshed on the rebuilt corpus; the families of the queue (`docs/ideas/2026-12-04-post-sweep-hypothesis-queue.md`); the machine's generated families (todo 440) |
| Future state | Track E, the forward runner: `BookTracker` and sealed shadow for every book in the selection set, costed attempts (attempt 9); track F, capital: promotion by net expectation, one forward confirmation on the book's own span, capital ramp, phases 156-159 re-scoped |

Standing rules (any state):

- Counted looks restarted at zero on 2026-12-03 (ledger 2026-12-03b). The old frozen verdicts
  are void (owner 2026-12-05) and `repro_frozen` is unsatisfiable until todo 746 re-baselines it;
  the old families are refined and refreshed on the rebuilt corpus, not scored against the old
  verdicts.
- Every family and book test reports by liquidity, size and idiosyncratic-volatility segment
  (todo 747).
- Features and families include daily and intraday bars by default (5m, 15m, 60m, daily); a
  family found on an intraday clock is registered on that clock and at the daily horizon from
  the intraday source (todo 748).
- Every real-data read of a family or book goes through a pre-registration before its first
  read; a proposal from the machine's generated families is a hypothesis, never evidence
  (section 6.1).
- Costs are Alpaca's: commission zero, the sell-side fee plus a spread (todo 437); costs never
  enter a test statistic (section 9).
- Lane order: `.planning/todos/PRIORITIES.md`. Operative paths:
  `docs/plans/2026-11-03-path-to-first-counted-test.md`,
  `docs/plans/2026-12-04-post-alltf-ic-sequence.md`,
  `docs/plans/2026-12-05-path-to-first-frozen-book.md` (future state).

The counted path: Massive archive to the seam then Alpaca, the stage 2 universe, the
counted 1d run (the intraday run follows later, ruling 2026-12-11), the IC measure, the StepM
battery, the records, one StepM read over the vintage_1 attempts. Its verdict is the counted
answer at each timeframe the run covers; the research designs after it start the same day.

## 17. Acceptance checks (`docs/foundation/principles.md`)

| Principle | Answer in this design |
|---|---|
| Data quality over model complexity | Data path and three integrity audits precede any new combiner (16, 12.1) |
| Never drop data that could contain signal | No per-feature admission gate; feature status by data quality, not IC; raw market data kept forever; ideas never deleted, dead-process output kept as summary cards (11, 10, 14.2) |
| Earn capital through proof; resist overfitting | Everything a person saw on the vintage counted; StepM over all of it; promotion only with positive net expectation; one confirmation on a span no one looked at; contributions never edit a tested book (7, 13) |
| Segment by regime | Disclosure on every book, one conditioning variant through continuous states, never gating thin cells (5.2) |
| Shadow mode first | Every book in the selection set in sealed forward shadow before capital (7.3) |
| Instrument everything | Attempts, recipes, provenance batches, audits, contribution and decay series (10, 12, 13) |
| Automate manual tasks | DAG manifest replaces two hand-kept orders; generated ledger replaces a hand-edited one; nightly audits (3.2, 10.2, 12.1) |
| Empirical over theoretical | Combiners and constructions compete on the same test (4, 6) |
| Deterministic DAG, one writer, compute separate from persistence | Manifest-checked; `BookTracker` vs `BookPositionWriter`; kernels pure (3, 12) |
| No silent wrong answers | Dead tables dropped, not left queryable; write-once span boundary; audits fail loud; expected findings stated first (12, 14.2) |

## 18. Deferred ideas

Recorded as `idea` concepts in UCR once it exists, not lost:

- **Execution-measurement program:** trade the forward runner's shadow orders at a capped
  minimal notional before any book is confirmed, to measure real auction slippage, spread capture
  and fill rates a year before fill calibration. Owner: good concept, deferred 2026-09-26.
- **Execution routing** (low-latency, Nautilus Trader as the flagged candidate): interface only
  until a book passes confirmation.

## 19. Adoption actions

Adopted 2026-09-26 with ledger E18. The adoption-time actions (the independent review, the
glossary and naming-system updates, the ROADMAP phase wiring, the todo dispositions and the
STATE update) are recorded in git at the adoption commit; the review dispositions live in
section 20.

## 20. Review resolutions

Independent adversarial review by Fable 5.1, 2026-09-26, file paths only. Each finding was
checked against the code or database before disposition. Findings 1 and 2 reversed decisions
approved in the brainstorm and were accepted by the owner the same day; they are the per-book
forward span (7.3.4) and net-expectation promotion (7.3.3), still binding.

| # | Finding (severity) | Rule it produced |
|---|---|---|
| 1 | Forward span already looked at for feature books (blocker) | 7.3.4, E18 |
| 2 | Gross selection promotes an untradeable book; kappa is a cost device in Garleanu-Pedersen (blocker) | 7.3.3, 4.4, 9 |
| 3 | Attempt 1 refused by code: the two adoption-time families differ in horizon and panel (major) | 4.1, 6 |
| 4 | SPA underspecified; selects poorly (major) | 7.3.2 |
| 5 | Counting excluded looks that steer selection (major) | 7.1 |
| 6 | E17 memory ignores combiner and kappa reach (major) | 4.5 |
| 7 | `corpus_family` equal weight has no signs and collapses on NaN (major) | 4.2 |
| 8 | Kappa and IC-Sharpe clusters from full-vintage IC are outcome-informed; IC targets cross `oos_start` (major) | 4.2, 4.4, 11 |
| 9 | Shadow books and challenger ramps read the confirmation span (major) | 7.3.6, 8 |
| 10 | REVOKE does not bind a superuser (major) | 14.2 |
| 11 | Watermark idempotency key misses revisions; all-imports code key over-triggers (major) | 3.3 |
| 12 | Audit tolerance wrong for float32; truncate by availability time; cross-sectional truncation; revision vs lookahead (major) | 12.1 |
| 13 | APR as of bar time meaningless; existing rows unpinnable (major) | 12.1 |
| 14 | Attempt order not the shortest path to a tradeable verdict (major) | 6, 16 |
| 15 | Survivorship: both universes read current state (minor) | 12.2 |
| 16 | Forward runner edge cases (minor) | 4.1, 7.1, 12.2 |
| 17 | Vintage roll should not reset the count (minor) | 8 |
| 18 | Bonferroni wording; maximum test horizon (suggestion) | 7.3 |
| 19 | Over-engineering (suggestion) | Shapley only at 4+ families; ledger rendered nightly only; cost model staged; timers validated against the manifest; the `asset_agnostic` CI scan and the vocabulary rule kept |
