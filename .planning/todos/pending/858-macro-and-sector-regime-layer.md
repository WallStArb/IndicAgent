---
objective: O1
status: pending
priority: P2
filed: 2026-12-26
source: owner 2026-12-26, relayed by the chief, "we will need to refactor/refine/iterate/improve macro and sectorvregime lable vector/layer with opus and head quant before we rebuild"
claimable: false
---

# A trend regime for every sector, industry and group, before the next feature rebuild

[Design](../../../docs/plans/2026-12-26-macro-sector-regime-layer-design.md), revised 2026-12-26. First deliverable: for each
sector, industry and other major group, three numbers a day (the weighted share of its members trending up, one member one vote;
the member count; the share's 21-session change), from the monthly universe with dead names and vendor industry codes (joined by ticker and listing dates;
a name with no start date needs unbroken bars or one identity span, else it is uncoded). Funds stand in only where we hold no members.
Volatility, correlation, dispersion and macro states come second. Computed on read, no table. The stored market labels
and their code go; the per-name volatility HMM stays.

Its column list, with todo 844, gates the next `feature_vectors` rebuild and, through it, todo 584; the layer itself gates neither.
It does not hold 650 or 442 (lead ruling 2026-12-28).
It settles deferred [481](../deferred/481-rates-regime-curve-label-measures-rate-direction-not-slope.md) (rates from
yields) and [135](../deferred/135-cross-sectional-regime-grid-shape-never-validated.md) (the label grid goes); close both
when the old code is deleted.

## Trend HMM columns: do they earn their place (measured 2026-12-26)

Owner, relayed 18:30 EST (`STATE.md`): keep them only if they earn their compute and storage. **The owner's condition
for removal is met.** No sound recorded result shows value, no book or model reads them, and the research runner
refuses them. This does not show
that a stock's trend, or these columns, predict nothing; that is not decidable without a counted test.

- **What:** `feature_vectors.regime` and `hmm_prob_trending_up`, `hmm_prob_ranging`, `hmm_prob_trending_down`,
  `hmm_regime_prob`, `hmm_entropy`, `hmm_duration`, `hmm_churn`. Code: the `FAMILY_TREND` spec and trend observation
  builder in `kernels/_hmm.py` (the walk-forward code is shared with the volatility family and stays), `kernels/regime.py`,
  the column lists in `feature_vector_persistence.py`, APR keys used only by the trend family, their concept rows
  (retired through the lifecycle path, [750](../deferred/750-retire-the-trend-hmm-and-drop-redundant-volatility-hmm-columns.md)),
  `hmm_regime_weight` and `hmm_trending_weight` in `gradient_utils.py` (no callers).
- **Storage (ANALYZE statistics):** about 30 bytes per row (7 reals 22, label 8) over 23.74M 1d rows, about 0.72 GB or
  2.4% of the 28 GB heap; no index on them. No chunk is compressed, so compressed size is not measured.
- **Compute (estimate, not a logged figure):** single-thread timing of the two families on synthetic daily bars at the
  live APR values, weighted by the stored bars per name before `oos_start`: trend about 5.3 core-hours per 1d rebuild
  (39 minutes at 8 workers), volatility 0.9. The last `stage_1d` took 3.0 h in all, at 8 workers. Real bars may converge
  differently and the saved wall time is not measured. The 10.2 h trend step of August 2026 was another writer, K=5,
  with intraday ([186 research](../../phases/186-old-ensemble-chain-retirement-and-ic-engine-re-scope/186-RESEARCH.md)).
- **Recorded results:**
  - `feature_ic_scores` (`ic_measure`, run 9e302e3b, window to 2025-12-23): 84 rows, 28 reliable (horizons 1 and 5),
    none passes FDR (only 7 have an adjusted p), walk-forward not evaluated. Two 1-session cells of `hmm_prob_ranging`
    have a CI excluding zero: turbulent IC -0.162, raw p 0.006, never FDR-adjusted; all states IC -0.070, p 0.062,
    adjusted 0.46. Power is low (standard error roughly 0.04 to 0.06 at 1 session, about 0.08 at 5), so a small IC would
    not show.
  - Null arm, the direct test of the labels: trend margin over scrambled data -0.02, "not validated"; the verdict was to
    retire the `regime` column (Phase 171 final verdict, 2026-08-08,
    `git show 'afaa5e792^:.planning/phases/171-hmm-walk-forward-regime-labeling-parameter-lookahead-fix/171-FINAL-VERDICT.md'`).
  - One old favorable reading, superseded: on 2026-07-02 SPY's up and down labels differed in IC by +0.024 (TLT -0.003)
    ([stratification](../../../docs/research/stratification-dimension-unification.md), todo 026). It used a full-history
    fit, K=5 and no null arm. The [look-ahead pilot](../../../docs/analysis/hmm-parameter-lookahead-pilot-spy-1h.md)
    then found 24.9% label agreement with a walk-forward fit (chance 21.7%).
  - Older per-HMM-state IC rows existed
    ([card](../../../docs/research/summary-cards/cache-feature-ic-scores-v1.md)) on labels with known look-ahead
    ([card](../../../docs/research/summary-cards/cache-feature-vectors-v1.md)). Ledger E1 moved IC off these states
    (cells too thin); E20 moved K from 5 to 3.
  - `research_run`, `concept_evaluation`: no row for any of the columns. The IC sweep excludes them (ledger 2026-11-25c).
  - They do not measure direction: the return-free figures are in
    [750](../deferred/750-retire-the-trend-hmm-and-drop-redundant-volatility-hmm-columns.md).
  - Other per-name trend states (Hurst, autocorrelation) failed too
    ([303](../completed/303-per-symbol-trend-regime-null-arm-tested-candidate.md)); that did not test these columns.
- **Users today:**
  - 442's 199 members: none is an HMM or regime column. Its disclosure reads the volatility HMM only.
  - `regime_coverage_auditor` (timer) reads `regime` and `FAMILY_TREND` as a health check: move it to
    `regime_volatility` before the drop. `corpus_rerun` imports the column list.
  - No dashboard or API route reads them (the pipeline's `regime` stage is `market_regimes`); no kernel takes the seven
    as input.
  - One queued, unstarted idea wants the 5-bar change of `hmm_regime_prob` and `hmm_entropy`
    ([queue](../../../docs/ideas/2026-12-04-post-sweep-hypothesis-queue.md)). Bars and git history can rebuild them.
- **What a counted test would cost:** ledger 2026-11-25c expected S0 to admit regime columns after a batch check, but
  S0's path-dependence check refuses all eight (B1g). A test needs a rolling-window refit first, a ledger entry, a preregistration with simulated power, and a lifted look hold.
  In the sweep's form the seven numbers are 56 looks (7 columns, 4 horizons, both signs).
- **Not measured:** compressed size, real-bar compute time, intraday cost (only 1d is stored), value in a combiner or as
  a conditioning state.

Drop them in the next rebuild, after the 442 read (`_hmm.py` and the column lists are in pinned closures).

## Gate for the rebuild

- [x] Independent opus review of the first revision (37c13b00a): fix first, fixed 2026-12-26.
- [x] Second review, of the member-based design (5dd05ee6f): two text fixes, made 2026-12-26; no further round.
- [ ] Ledger entry as listed in the design, amending unified design 5.2, filed when the first conditioning test is declared
      (nothing is filed for 442; lead ruling 2026-12-28).
- [ ] SIC to sector and industry map, and the trend reading with fixture tests, outside the 442 closure (check
      `code_identity.import_closure`). A state's window and cuts are declared in the spec that uses it; the registry keeps display
cuts only. The industry-code input is one committed file or one small parsed table, built by the data lane.
- [ ] The seven checks run, each result recorded here.
- [ ] Column list handed to [844](844-post-442-feature-layer-batch.md): nine market-wide columns leave; the trend HMM
      columns leave too (owner 2026-12-26); the list alone gates the rebuild ([750](../deferred/750-retire-the-trend-hmm-and-drop-redundant-volatility-hmm-columns.md)).

## Owner

- [ ] Delete the old regime rows and `macro_features` after export (yes or no).
- [ ] Drop the seven trend HMM columns and the `regime` label in the next rebuild (yes or no).

## Waits, not part of the gate

- [ ] After the 442 read: delete the old writer, signal modules, APR keys and readers; update the glossary's `regime` and
      `regime_group`; make 442's disclosure table from its recorded daily returns.
- [ ] Second-stage measures (volatility, correlation, dispersion, change scan, macro states), regions and themes; the economic
      series timer; XLF's 2016-09-19 distribution as a declared override wherever that fund is read.
- [ ] With the second stage: the "nothing like this seen" monitor and the dates-only lookup of similar states
      ([precedent design](../../../docs/research/intel-precedent-engine.md)). They read no outcome.
- [ ] Live daily reading (needs 650) and a dashboard route.
- [ ] Tests, each a counted look after a base book and a simulated power figure of 0.5: sector correlation as a book state
      ([548](../deferred/548-style-spread-regime-slot-and-time-series-construction.md)), the 10-year change, each
      stock's group trend (after the S1 survival check).
- [ ] Sectors by rate regime: long-history check first, then a certified shape for a small sector panel
      ([859](859-test-cadence-certified-shapes.md)).

Done when the seven checks pass, the column list is with 844 and the old code is gone.

## Follow-up round (owner 2026-12-26, relayed by the chief)

Words as typed: "i saw signals working conditionally or differently based on macro trends or regimes example risk off regime our buy
for a morning ooen up gap mught eork in a risk on regime better than bearishbregime signals". The main use is conditioning a
signal on a state (option B), not a view-only map or a book tilt. So risk on/off matters beside group trend, and a state used
at the open must be known before it: the prior session's close, never that day's data. The gap example is intraday, so it
waits for the intraday gate; a daily-bar form can be declared first.

Owner ruled yes to deleting the old rows; done 2026-12-26 (STATE, "Owner rulings 2026-12-26"). The export is on both hosts.
The table drop goes with the code deletion after the 442 read.
