---
objective: O1
status: pending
priority: P1
filed: 2026-12-26
source: owner 2026-12-26, relayed by the chief, "we will need to refactor/refine/iterate/improve macro and sectorvregime lable vector/layer with opus and head quant before we rebuild"
claimable: false
---

# A trend regime for every sector, industry and group, before the next feature rebuild

Absorbs 026, 108, 135, 380, 420, 480, 481, 583, 750, 768, 808.

## What it gets us

For each sector, industry and other major group, a dated reading of whether it is rising or falling, on how many members,
and whether that is spreading or fading. Books can then report their results by regime, and a later test can ask
whether a signal works better in one state than another.

[Design](../../../docs/plans/2026-12-26-macro-sector-regime-layer-design.md), third revision 2026-12-28. Stage one is three
numbers per group and day: the share of its coded members trending up, one vote each; the member count; the share's
21-session change. Members come from the monthly universe with dead names and vendor industry codes, joined by ticker and
listing dates. A name whose record has no start date is coded only if one identity record spans the listing; unbroken bars
may describe, labelled, and no reading a test reads may use them (lead 2026-12-28). Funds stand in only where we hold no
members. It is computed on read, with no table, writer or timer. The stored market labels and their code go; the per-name
volatility HMM stays.

Owner's words, 2026-12-26, relayed: "a trend regime for major sectors and major cross sectikns like industry etc"; "i saw
signals working conditionally or differently based on macro trends or regimes example risk off regime our buy for a morning
ooen up gap mught eork in a risk on regime better than bearishbregime signals".

So the main use is conditioning a signal on a state, not a view-only map or a book tilt. Risk on and off matter beside group
trend. A state used at the open must be known before it: the prior session's close, never that day's data. The gap example
is intraday and waits for the intraday gate; a daily-bar form can be declared first.

## Order and gates

- Runs as one piece of work with [865](865-ucr-recipe-for-every-feature-signal-and-regime.md), before
  the one feature rebuild, the second stage of [846](846-dividend-data-fix.md) (lead 2026-12-31).
- Its column list, with [844](844-post-442-feature-layer-batch.md), is what the rebuild and, through it,
  [584](584-corpus-rerun-fix-manifest.md) technically need. It does not hold 650 or 442 (lead 2026-12-28).
- `_hmm.py`, the persistence column lists and the rebuild closure move the rebuild key and the `ic_measure` job keys. Edit
  them only in the batch before the rebuild. Check `code_identity.import_closure` before any edit or delete.
- The 442 read no longer holds this up (442 is parked). Owner 2027-01-01, lead window: "have we checked daily vs regimes? using regimes to
  see when a specific regme pattern holds is some family/signals predictive?" Not properly tested to date. First a simulation of what a
  known state is worth, and at most three states named beforehand, in the head quant's page for [847](847-next-tradeable-daily-book.md).
- Regimes are disclosure and continuous state variables, never gating (unified design 5.2).
- No HMM column enters the IC sweep (ledger 2026-11-25c). A regime family is tested once, through S0, with its own spec and
  look count.
- Any label set or fitted state must beat the scrambled-data null arm before use. Choosing a count of regimes by returns
  makes every count tried a look.

## First stage: the reading, before the rebuild

- [ ] Industry-code input: one committed file or one small parsed table, built by the data lane, pinned by capture date and
      hash. Recount every coverage figure in the design with it.
- [ ] SIC to sector and industry map, and the trend reading with fixture tests, as one research module that nothing imports
      until a spec names it. A state's window and cuts are declared in the spec that uses it; the registry keeps display
      cuts only.
- [ ] The seven checks run, each result recorded here.
- [ ] Column list handed to [844](844-post-442-feature-layer-batch.md): nine market-wide columns leave (named in the design),
      and the seven trend HMM columns with the `regime` label. `hmm_vol_prob_calm` stays while `segments.py` reads it.
- [ ] Tell the owner the default on a vote's return, which they may veto: total return where a dividend is on record,
      price-only where none is (design, "Owner decisions").

## Delete the old labels and the trend HMM columns

Settled by the owner 2026-12-26 (`STATE.md`, "Owner rulings 2026-12-26"):

- [x] Delete the old regime rows and `macro_features` after export: yes. Rows deleted 2026-12-26; the export is on both hosts.
- [x] Drop the seven trend HMM columns and the `regime` label: "if the compute and storage costvdontvearn its place wevcan
      remove=dekete it  - it needs to earn its value". The condition is met (lead). No sound recorded result shows value, no
      book or model reads them, and the runner refuses them. This does not show that a stock's trend predicts nothing.

After the 442 read, with the first batch that moves code keys:

- [ ] Move `regime_coverage_auditor` from `regime` and `FAMILY_TREND` to `regime_volatility`, before the column drop.
- [ ] Drop `feature_vectors.regime`, `hmm_prob_trending_up`, `hmm_prob_ranging`, `hmm_prob_trending_down`,
      `hmm_regime_prob`, `hmm_entropy`, `hmm_duration` and `hmm_churn` at the rebuild. Code: the `FAMILY_TREND` spec and trend
      observation builder in `kernels/_hmm.py` (the walk-forward code is shared with the volatility family and stays),
      `kernels/regime.py`, the column lists in `feature_vector_persistence.py` (`corpus_rerun` imports them), the APR keys
      only the trend family uses, and `hmm_regime_weight` and `hmm_trending_weight` in `gradient_utils.py` (no callers).
- [ ] Delete `cross_sectional_regime_model.py`, `regime_signals/`, their APR keys and readers (`vocabulary_drift.py`, the
      freshness route in `src/api/routes/pipeline.py`, the count in
      `scripts/ops/bars/ops_canonical_summary_card.py`), and the empty `market_regimes` and `macro_features` tables.
      `statistics/factor_math.py` imports `_compute_vix_pct_rank` from `breadth_vol`: move that function beside
      `tag_calibrator` first. Grep all three names again before the delete, tests and alert-rule fixtures included.
- [ ] Update the pages that describe what runs: the glossary's `regime` and `regime_group`, `CLAUDE.md`'s pipeline line, ITR,
      layer map, system overview, canonical truth registry.
- [ ] Make 442's disclosure table by state from its recorded daily returns.

Two facts to keep. A queued idea wants the 5-bar change of `hmm_regime_prob` and `hmm_entropy`
([queue](../../../docs/ideas/2026-12-04-post-sweep-hypothesis-queue.md)); bars and git history can rebuild them. A counted
test of the seven columns would first need a rolling-window refit, because S0's path-dependence check (B1g) refuses all eight,
and would cost 56 looks in the sweep's form.

## Second stage

- [ ] Measures: volatility, correlation, dispersion, change scan and macro states; regions and themes; XLF's 2016-09-19
      distribution as a declared override wherever that fund is read. Checks 1, 2, 5 and 7 repeat for each.
- [ ] The "nothing like this seen" monitor and the dates-only lookup of similar states
      ([precedent design](../../../docs/research/intel-precedent-engine.md)). They read no outcome.
- [ ] Live daily reading (needs [650](650-forward-feed-covers-a-quarter-of-the-stage-2-members.md)) and a dashboard route that
      refuses when its inputs are stale.
- [ ] Tests, each a counted look after a base book and a simulated power of at least 0.5: each stock's group trend first (after
      the S1 survival check, a planted effect at half the published size run through the real S1). Sector correlation as a book
      state ([idea notes, section 9](../../../docs/ideas/idea-notes.md#9-regime-conditioned-selection)) and the 10-year change are
      disclosure only until a test has power.
- [ ] Ledger entry as listed in the design, amending unified design 5.2, filed when the first conditioning test is declared.
      Nothing is filed for 442 (lead 2026-12-28).
      It does not gate the rebuild.
- [ ] Sectors by rate regime: long-history check first, then a certified shape for a small sector panel
      ([859](859-test-cadence-certified-shapes.md)).

### Economic inputs in S0 (roadmap plans 184-13 and 184-14)

The code is written and unlanded at a3562b395 (`refs/keep/a3562b395`; the branch `wip/184-batch-prebuilt` is gone). Plan
184-14's shift-test tests had not been run at that commit.

- [ ] [184-13](../../phases/184-multi-timeframe-research-inputs/184-13-PLAN.md): the economic block in S0, joined on decision
      time, with an age, a maximum age in sessions and a knowledge cutoff the spec pins, never the build time and never later
      than `oos_start`. The ALFRED reload it waited on is done (2026-12-16). Never read
      `economic_series_observation_current`: it keeps only the latest vintage and so reads the future.
- [ ] Do not run the plan's Task 1 gate as written. It asks that the whole table hold only `release_record` and
      `declared_rule`, which cannot hold: `fetch`, `first_vintage` and `assumed_lag` rows exist by design. The written code
      refuses per requested series instead, allows `release_record`, `first_vintage`, `fetch` and `declared_rule`, and refuses
      `assumed_lag`. So FRED `SP500`, and the NY Fed and Yahoo rows from a first fetch, are refused; the NY Fed `declared_rule`
      time is not built.
- [ ] Work through the branch's list before landing:
      `git show a3562b395:.planning/phases/184-multi-timeframe-research-inputs/184-13-OWED-EDITS.md`. It holds four corrections
      to the plan: the gate above; a revision of an old observation never replaces the newer one as the headline; the age counts
      NYSE sessions on intraday books too; and the first-date bound of the read allows for the maximum age plus the release lag.
      Pinned spec hashes stay unchanged, with the determinism proof and an independent review.
- [ ] [184-14](../../phases/184-multi-timeframe-research-inputs/184-14-PLAN.md): economic members on the book clock, S3 over
      every scored row, and the one-session shift test recorded with the attempt. The shift test never changes the decision
      statistic or verdict. It needs 184-13, and lists 184-11 (whose module `runner.py` already imports).
- [ ] The battery cell for economic members: a step-function daily series, monthly and weekly releases, aligned to the book
      clock, NaN beyond the maximum age. Until it exists, real and exploration books refuse economic members. The plan files
      this as a new todo; keep it here or with [859](859-test-cadence-certified-shapes.md) instead.

## Done when

The seven checks pass, the column list is with 844, the old writer and its keys are gone, and the first conditioning test is
declared.

Old text: `git show fe1ec86f3:.planning/todos/pending/858-macro-and-sector-regime-layer.md` (the full measurement of the trend
HMM columns, with its recorded results, is there).

## From 808: classification coverage of the universe

The SIC map above needs this. Of 12,857 universe symbols, 1,509 had a classification row on 2026-12-19. At the 2026-10-30
month-end that was 24.9 percent of names and 78.6 percent of dollar volume; in the 5m tier, 46.6 percent of names. The classified
names are exactly the active instruments. The 11,348 without a row split into names that left before 2026-09-25 (6,733) and
inactive names still in the membership (4,615). Onboarding enforces classification only for `is_active` names.

- [ ] The lead rules whether onboarding must classify every universe name or only active ones; if only active, the research
      rules state the coverage they assume.
- [ ] Confirm migration 678 (`listing_end`) is applied before relying on the split of names that left.

Traps: point-in-time classification is empty before 2026-09-25 for every name. `sector_pit` fails loudly on an uncovered traded
session, while `us_session_equity` silently shrinks to the classified names ([837](837-5m-tier-floors-to-10m-and-5m-with-a-25m-book-floor.md)).

Old text: `git show fe1ec86f3:.planning/todos/deferred/808-universe-classification-coverage.md`.

## From 135: the label grid was never validated

- [ ] Close with the deletion of `cross_sectional_regime_model.py`: the 9-cell equity grid and 6-cell rates grid go, they are
      not validated.
- [ ] Any discrete state added later follows the design's rule, "How many regimes?": candidate counts from one to five, fixed
      before a run, no returns, the smallest that passes. Solve the count once for every state, not per dimension. Thin state by
      timeframe cells are the phase 148 failure.

Old text: `git show fe1ec86f3:.planning/todos/deferred/135-cross-sectional-regime-grid-shape-never-validated.md`.

## From 481: the curve label measures rate direction with the sign reversed

`curve_credit.py` calls the high end of the TLT less SHY return spread "steep". When long bonds win, the long yield fell more
and the curve flattened, so the label has the opposite sign. The design settles this: slope and rate direction are separate
measures taken from Treasury yields.

- [ ] Rate direction (`DGS10` and `DGS2` changes) and slope (`DGS10` less `DGS2`, checked against `T10Y2Y`) built as separate
      measures in the second stage; `curve_credit.py` deleted. The design's form replaces the four joint labels of 2026-11-03.
- [ ] keep the credit tier's HYG-LQD return spread until credit spreads are compared the same way (HY OAS is only 3 years deep;
      `BAA10Y` is long). (The design now uses HYG less IEF for credit; compare that one.)
- [ ] Any new label set is a regime candidate and must clear the scrambled-data null-arm control before IC stratification uses
      it (ledger: regime-conditioned use is a poor prior).
- [ ] `alpha.rates_regime.inverted_threshold` holds 0.33 while its `config_schema` bounds are [-5, 0], and the code default in
      `src/intelligence/regime_signals/curve_credit.py` is also 0.33. This todo's sign convention decides whether the value or
      the bounds are wrong; fix the loser by migration. (Deleting the key with its module settles it.)

Old text: `git show fe1ec86f3:.planning/todos/deferred/481-rates-regime-curve-label-measures-rate-direction-not-slope.md`.

## From 420: peer groups too small for a statistic

The orphan rows are gone with the table's contents, so the clean-up run is void.

- [ ] (272) Flag `instrument_tags` peer groups below a floor at the refit (convertible and fx_usd N=1, fi_preferred and
      fx_commodity N=2); a cross-sectional statistic over N=1 is undefined.
- [ ] `market_regimes_override`, and the APR keys `alpha.regime.cross_sectional.max_orphan_delete_fraction` and
      `alpha.regime.cross_sectional.max_changed_fraction`, go with the writer.

Old text: `git show fe1ec86f3:.planning/todos/deferred/420-market-regimes-orphan-rows-from-pre-tradeable-writer.md`.

## From 380: measured tags as group members

`cross_sectional_regime_model.py` reads human tags only, and it is to be deleted, so the measured (`empirical`) tags have no
consumer. `is_materiality_eligible` in `services/tag_calibrator.py` is built and has no outside reader. Act on these only if a
regime reading names tags as its members:

- [ ] Decide whether peer readers admit measured tags. Three designs were proposed, all on the loading left after a control set
      (broad equity, rates, credit, dollar, commodity), never the raw loading or `passes_fdr` alone: at least 756 observations,
      false-discovery control on the partial coefficient, absolute partial beta at least 0.35 with a lower bound above 0.20,
      partial R2 at least 0.05, sign stable in 3 of 4 rolling 252-day windows; or beta at least 0.30 with R2 gain at least 0.05,
      inside the tag's own asset class; and a check that the loading sits inside the range of the names carrying the human tag.
      One filter for all readers, with a threshold per reader. It clears the scrambled-data null arm first.
- [ ] `instrument_tags` has no history: every column is as of the last `TagCalibrator` run. A flag is never read as if it held
      in the past, which would be lookahead in peer membership. Tags give members only forward from `assigned_at`. Candidate
      fix: [ITR extensions](../../../docs/ideas/itr-extension-opportunities.md) item 1.
- [ ] `eq_low_vol`, `eq_momentum` and `eq_quality` share the `eq_` prefix with equity-identity tags on purpose. No rename. If a
      person ever puts one on a non-equity name, readers also require `measurement_type='definitional'`.
- [ ] `services/tag_calibrator.py` (line 848) cites the deleted `scripts/analysis/itr_materiality_shadow_diagnostic.py`: fix the
      comment when the file is next edited.

Old text: `git show fe1ec86f3:.planning/todos/deferred/380-itr-materiality-filtered-empirical-tags-and-eq-prefix-naming-collision.md`.

## From 750: the redundant volatility HMM columns

The trend half is settled above. At two states `hmm_vol_prob_calm`, `hmm_vol_regime_prob` and `hmm_vol_entropy` are exact
functions of `hmm_vol_prob_turbulent`, and `hmm_vol_churn` is near zero. Keep `hmm_vol_prob_turbulent` (or the
`regime_volatility` label) and `hmm_vol_duration`.

- [ ] A ruling on dropping those four volatility columns. The 2026-12-26 ruling covers the trend columns only.
      `hmm_vol_prob_calm` cannot drop while `segments.py` reads it.
- [ ] All drops, trend columns included, go through `ConceptRegistryService` as lifecycle candidates, never an ad hoc delete, in
      one batch with the rebuild. The segment table's state axis still reads the volatility state unchanged.

The refinement the owner asked for ("can we refine it? theres definitely a concept of market trend", 2026-12-24) is the group
trend reading. The per-timeframe component-count keys are void: one global value was adopted (ledger E20, migration 566).

Old text: `git show fe1ec86f3:.planning/todos/deferred/750-retire-the-trend-hmm-and-drop-redundant-volatility-hmm-columns.md`.

## From 583: empty regime values on whole names

A refused fit leaves the column NULL, which is correct output. Two causes were found: volume missing on fallback names, fixed by
migration 543 and a rebuild; and genuine refusals, where a state is almost never occupied. The 0.05 occupation floor stays;
changing it or the component count is the owner's call. The volatility HMM stays at K=2: a per-timeframe vol change is a future
preregistered decision that cites these tables. The boxes below were written for the trend label. Once that label is
dropped they apply to `regime_volatility`.

- [ ] The refusal reason per (name, segment) is measured across the full 1d universe (how many names have no regime at all, and
      why).
- [ ] The cause is fixed, or the refusal is shown correct and the names are declared regime-unknown, before any spec segments by
      regime on 1d (principle: segment by regime).
- [ ] `equity_beta_z` is NULL on SPY only (beta of the market proxy to itself, by construction) and populated on about 2,700 of
      about 5,470 rows on the other names; confirm the window start is declared, not a gap.

Merged from 751, the volatility HMM against a simpler state: a per-name, causal, expanding percentile of log 60-day realized
volatility, cut at the HMM's turbulent share and held for a minimum number of bars. If the HMM does not beat it on return-free
criteria, the simpler state replaces it as the state axis of the segment table. Expanding means unlimited memory, so S0 would
refuse it as a member.

- [ ] Acceptance criteria, fixed before any read, return-free: median dwell at least twice the longest forward horizon; at least
      20 percent occupancy per state per name; a stable state meaning across refits; the Phase 171 null-arm block-reliability
      check on scrambled data (standing HMM rule: null arm first).
- [ ] Fit the volatility HMM on log realized vol rather than its level, as a second arm.
- [ ] Read-only; no feature-versus-return test (that is a counted look).
- [ ] A record states which state definition meets the criteria, and 747's Task 6 reads that one. (747 is merged into
      [847](847-next-tradeable-daily-book.md).)

Merged from 783, a large special dividend (KDP 2018-07-10, 103.75 on a 123.66 prior close) that the kernel reads as a price fall:

- [ ] The kernel's return across an ex-date is a total return, or a written ruling says why price returns stay.
- [ ] KDP labels, or holds an exception with its reason, and the auditor passes on it. Its exception expires 2027-01-31
      (migration 686), as do SSB's and SW's ([851](851-identity-holes-before-a-names-first-span.md)). After that the nightly
      auditor fails unless they are fixed or renewed; the `rebuild_pending` ones expire by 2027-10-31.
- [ ] The change carries the determinism proof if it edits research code.
- [ ] `features_regime_kernel_coverage_sweep.py` needs the proven-start floor.

### Refusal share on the full 1d universe: queries to run after the rebuild

Not run yet. One connection and one timeframe at a time, with no heavy job running. Facts the queries rely on:

- `feature_vectors` is keyed `(symbol, tf, bar_ts)`. The trend HMM's `regime` and the volatility HMM's `regime_volatility` are
  non-null only where the walk-forward segment was written (segment status 1, `src/intelligence/features/kernels/_hmm.py`, the
  `STATUS_*` constants). Refused segments (status 2 degenerate occupation, 3 not converged, 4 any other gate) leave the column
  NULL. The status is not stored.
- Warmup rows are NULL by design, so judge a name only from its first written row.
- If the kernel's segment schedule changes, rerun the stored-vs-computed check (`--summarize` prints the pairs) before trusting
  a `--stored` count.

Per-name coverage on 1d. After the trend columns are dropped, put `regime_volatility` where the queries say `regime`:

```sql
WITH started AS (
  SELECT symbol, bar_ts, regime,
         min(bar_ts) FILTER (WHERE regime IS NOT NULL) OVER (PARTITION BY symbol) AS first_written
  FROM feature_vectors
  WHERE tf = '1d'
), per_name AS (  -- warmup rows, before the first written one, are not counted
  SELECT symbol, count(*) AS rows_total, count(regime) AS rows_written
  FROM started
  WHERE first_written IS NULL OR bar_ts >= first_written
  GROUP BY symbol
)
SELECT
  count(*)                                                   AS names,
  count(*) FILTER (WHERE rows_written = 0)                   AS names_no_regime,
  count(*) FILTER (WHERE rows_written > 0
                   AND rows_written < rows_total)            AS names_partial,
  round(100.0 * count(*) FILTER (WHERE rows_written = 0) / count(*), 2) AS pct_no_regime,
  percentile_cont(0.5) WITHIN GROUP (ORDER BY rows_written::float / rows_total)
                                                             AS median_written_share
FROM per_name;
```

Names with no regime, for the declaration list (write to a file, do not load into a table):

```sql
SELECT symbol, count(*) AS rows_total
FROM feature_vectors
WHERE tf = '1d'
GROUP BY symbol
HAVING count(regime) = 0
ORDER BY symbol;
```

The refusal reason needs a recompute. Use the existing tool, 25 to 100 names at a time, outside any heavy job. For the
volatility HMM add `--family volatility` and use `--n-components 2`:

```bash
.venv/bin/python scripts/ops/ops_hmm_refusal_screen.py --tf 1d --n-components 3 \
  --symbols-file <names_no_regime.txt> --out <scratch>/583_k3_refusal.jsonl
.venv/bin/python scripts/ops/ops_hmm_refusal_screen.py --summarize <scratch>/583_k3_refusal.jsonl
```

- [ ] Compare the summary against the K sweep table (in the old text; 1d refusal set at K=3 refused 29.9 percent of segments, 2.2
      percent of names with zero output, median written share 76.1 percent). A stored share far from that means the rebuild and
      the screen disagree: stop and report before declaring anything. (Trend HMM only; the volatility HMM needs its own baseline
      from the same tool.)
- [ ] Decision rule: names with zero output and a refusal reason of `degenerate_occupation` on every segment are declared
      regime-unknown in the research panel (a spec that segments by regime drops them and says so); any other reason is a defect
      to fix, not a declaration. Record the counts and the declaration here.

Old text: `git show fe1ec86f3:.planning/todos/deferred/583-hmm-regime-null-on-whole-names-in-the-1d-rebuild.md` (the K sweep
tables and how to read the shards in `data/scratch/583-k-sweep/` and `583-k-sweep-2/`; the second study's table is in ledger E20).

## From 026: the HMM audit, for the volatility model only

- [ ] When a counted family reads the volatility HMM state, re-audit it against `_hmm.py` first. Every edit there moves
      `rebuild_code_key`.

Trap: never pool unlike names (an equity fund with a bond fund) when comparing labels; the average hides opposite answers.

Old text: `git show fe1ec86f3:.planning/todos/deferred/026-hmm-regime-audit-optimization.md`; the original audit is
`git show 438872b97^:.planning/todos/deferred/026-hmm-regime-audit-optimization.md`.

## From 108: several random starts, keep the best

Each walk-forward segment is fitted from one seed, with one same-seed retry at double the iterations (`_walk_forward_hmm_full`).
A read-only measure on 1d (2026-12-01, 26 names, trend HMM) found the labels depend on the seed. The volatility HMM was not
reported separately, and intraday is unmeasured.

- [ ] When the first regime-conditioned family is registered: fit several seeds derived from the fixed one
      (`alpha.hmm.random_state + i`) per segment and keep the highest converged likelihood. Five starts at 1d, a measured number
      at 1h and 15m, 5m only after a timed fit. It replaces the single retry and does not add to it.
- [ ] It lands in the same refit as any other `_hmm.py` change, with a methodology-change entry and a regime-column recompute. It
      needs a new APR key: migration 410 deleted `alpha.hmm.n_restarts`.
- [ ] Before the rollout, measure log-likelihood and label agreement before and after on a few names, with the occupation gate
      applied to the compared fits. A higher likelihood is not proof of a better regime.

Old text: `git show fe1ec86f3:.planning/todos/deferred/108-hmm-multi-seed-restart-best-likelihood.md`.

## From 480: credit spread and Treasury yield series

Built: FRED and NY Fed providers, `services/economic_series_writer.py`, `economic_series_observation` with release-record dates.
This layer is the named consumer. The timer unit is installed and disabled.

- [ ] Enable `indicagent-economic-series-writer.timer` (an operator step). FRED serves the ICE spreads for a trailing three years
      only, so a long gap loses history; everything since 2023-10 was stored on 2026-10-01.
- [ ] Add the glossary row for "option-adjusted spread" before any code names it, and register the series as concepts.
- [ ] Further series only with a named consumer, recorded with provider, frequency and revision behavior. Candidates: `NFCI`,
      `STLFSI4`, `T10YIE`, `T5YIFR`, `WALCL`, `RRPONTSYD`, `DFF`, `SOFR`, `DTB3`, `ICSA`, `USEPUINDXD`, `USREC` (label only);
      NY Fed Primary Dealer positions and SOMA securities lending (weekly and daily, a different shape). VIX, the dollar and oil
      stay out: the bars hold them. A series FRED revises is keyed by its release, so a read as of a date sees only what was
      known then.
- [ ] Per-symbol sources worth a separate look, not inputs to this layer: FINRA daily short-sale volume, SEC fails-to-deliver,
      NYSE and Nasdaq trading halts. Each gets its own table, like `dividend_events`.
- [ ] A spec that uses the Nasdaq 100 level in 2003 to 2005 names its source: Yahoo and FRED disagree there, cause unknown.
- [ ] TLT started 2016-02 and IEF 2017-08 on 2026-10-01, while HYG started 2007-04. The design now lists both as held for the
      full span (SPY less TLT from 2003, credit from 2007): confirm the start dates when the credit measure is built.
- [ ] One preregistered look, committed before the result exists: credit spread level percentile (trailing 10 years) at S&P 500
      highs against the forward 6-month maximum drawdown, block bootstrap over episodes. A second arm, only if declared with it:
      the 10-year real yield's change over 63 days. State the power first; about five independent episodes in the ETF era.
      High-yield spreads start 2023-10, so a 10-year percentile needs `BAA10Y`.

Disclose with that look: two descriptive looks on 2026-10-01 (yield and spread levels; what followed weak 63-day TLT moves near
index highs) and an ETF-ratio check before the 2007, 2018 and 2020 falls. Their values are in the old text.

Old text: `git show fe1ec86f3:.planning/todos/deferred/480-fred-credit-spread-reference-data-oas.md`.

## From 768: one preregistered test of the volatility state

Test the per-name volatility HMM state once, through S0, after the state definition is settled (751's boxes above). Members are
`hmm_vol_prob_turbulent` (or the label) and `hmm_vol_duration` only.

- [ ] The preregistration and ledger declaration land before the first real-data read.
- [ ] Controls are never members; selection is StepM through the counted path.
- [ ] S0 refuses the column today as path dependent (B1g). The preregistration says how that is met, for example a rolling-window
      refit with a declared memory.

Old text: `git show fe1ec86f3:.planning/todos/deferred/768-regime-state-family-one-preregistered-test.md`.

## From 747: IC by volatility state

The rest of 747 is in [847](847-next-tradeable-daily-book.md), including the S0 read for conditioners that only label a table.

- [ ] (767) Per-volatility-state IC beside the pooled IC for counted attempts only (`segments.state_labels`; regime columns only
      through S0). Declare attempts x states in a ledger entry before the first read (lead ruling owed); a state chosen from
      results is a new look; additivity test; no runner statistic changes.

Old text: `git show fe1ec86f3:.planning/todos/pending/747-segment-disclosure-liquidity-size-idiosyncratic-volatility.md`.
