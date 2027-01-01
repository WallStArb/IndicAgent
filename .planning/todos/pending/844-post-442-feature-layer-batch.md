---
objective: O1
status: pending
priority: P2
filed: 2026-12-24
source: opus review of the feature layer, logs/lead/feature-layer-review-opus-1224.md (unverified except the duplicate columns), filed on the lead's order
claimable: false
---

# Feature-layer batch for the one data rebuild

Absorbs 474, 263, 756, 589, 694. Also carries the feature items of [827](827-project-housekeeping.md).

What it gets us: adding a feature no longer voids certificates it does not touch, undefined values are stored as missing,
dead feature code is gone, and intraday features have a storage plan that fits the disk.

Order and gates:

- Nothing here touches 442's code, corpus or member set. Anything that changes canonical data or what the 442 panel reads
  lands only after the 442 read and its segment replay (the landing window rule in `PRIORITIES.md`).
- The code here lands before the one feature rebuild, with [614](614-refactor-audit-2026-11-14.md) and
  [858](858-macro-and-sector-regime-layer.md). 858 gates the rebuild and hands it a column list.
- Column list (858): nine market-wide columns leave. The trend HMM columns and the `regime` label leave too: `STATE.md`
  2026-12-26 records the lead's reading that the owner's condition for removal is met, with `regime_coverage_auditor`
  moved to `regime_volatility` first.

Done when: the batch's features are in the rebuild and nothing stored is unused.

## Open work

- [ ] Widen 820 (closed, ledger 2026-12-25b) to the draw-overlap StepM and E17 hashes first. Their closures include
      `features/contract/registry.py`, which a new column or window edits, so one column can cost about 100 h of battery
      reruns. `feature_factory_config.py` left the E17 key and Part C with 820; new columns still move all three batteries
      until `registry.py` is split, so add that split to this box.
- [ ] In the same key-moving batch, before its one rebuild: take date-only and market-wide columns out of storage
      (compute on read), and delete `KERNEL_ONLY_COLUMNS` (`features/contract/registry.py`) and the legacy
      `FeatureVector` contract (`features/feature_vector.py`).
- [ ] A candidate lane: compute a new feature, count it through the same ledger, and store it only if a book or family
      reads it. It lives outside the stored registry and the certificate closures.
- [ ] Decide what is stored intraday before the intraday pin. The review puts the scope-all plan's peak (712 GB at an
      assumed compression of 6.0) above the run limit; measure compression on one unit first.
- [ ] A frozen book's nightly feature rows get their own store, computed from its frozen worktree, so a table-wide key
      move does not stop its forward span.
- [ ] A corrected `realized_var_ratio` is a new column name with its own looks (the current fast and slow are identical,
      and both are 442 members).
- [ ] Design only until after the 442 read: extract `run_spec`'s context assembly and split data loading out of the
      statistics code identity, so a loading fix does not void a 35 h battery
      (`docs/plans/2026-12-24-rehearse-before-certify-design.md`, part 7).
- [ ] Held dead code, part two (`refs/keep/fbc5eca2c`), lands in this rebuild batch. Re-check every item against main
      first: part of it is already gone there. Trap: it deletes `open_batch_sync` and `close_batch_sync`, which the split
      re-select branch of [650](650-forward-feed-covers-a-quarter-of-the-stage-2-members.md) imports, so keep them.

## From 474: kernels write a neutral value where the quantity is undefined

The `no_fill` rule (missing is NaN) holds at the input edge but not inside several kernels, and each neutral value is
stored as a real reading. Some fills are a meaningful zero ("no sweep" is a state), some are not. The volume profile,
S/R, sweep and pool fallbacks are now None (`vp_sr.py`, `smc.py`), `zero_is_state` exists in the registry, the
no-volume `ctf_vwap_align` case is NaN, and `FeatureVector` fields are nullable (the old todo 463 blocker is gone).
`ext_ctf_*` is NaN before the first higher-timeframe close on the batch path; only the live cache defaults
(`_cache_state.py`) are still 0.0.

- [ ] "1. List every fill with its state (real zero or undefined) in a table in the todo."
- [ ] "2. Add `neutral_reason` to the `Kernel` output contract and the registry check." `zero_is_state` may be the built
      form of this; confirm before adding a second mechanism.
- [ ] "3. Switch the undefined ones to NaN behind a failing test per column."
- [ ] "4. Regenerate the goldens in a separate commit; run the IC impact check on the changed columns."
- [ ] "Open: `cross_tf.py:118,294-300`, `price.py:315,334`." and "Left: the first HTF bar's zero return, `ext_ctf_*` 0.0
      before the first HTF close, and the masked cold prefixes in price and volume." The line numbers have moved; the
      first return is in `_ctf_window_arrays` (`cross_tf.py`).
- [ ] "`_ret_skew_z_series_full` and `_ret_acf1_z_series_full` (`kernels/price.py`) prepend zeros for the cold window,
      and `_vol_trend_ratio_series_full` (`kernels/volume.py`) returns 1.0 before `vol_trend_slow` bars." "Fix: NaN for
      the cold prefix, the 4b-1 cold doctrine." The stored values are masked by declared memory, so no stored value is
      wrong; the hazard is a consumer that reads `compute_kernels` output without the warmup mask.
- [ ] "(680) `vol_ratio` in `kernels/price.py` writes 1.0 on a zero-variance window where CCI writes NaN; undefined is
      NaN."
- [ ] "(680) The Shannon entropy bin count (`kernels/_cache_state.py`, `n_bins=10`) is a tunable with no APR key."

The recommended rule was: undefined is NaN by default, and a kernel may fill a neutral value only by declaring a reason
that a test lists. The change moves stored values, so the golden fixtures regenerate in their own commit with the reason
in the message, after a per-column review, inside the one rebuild.

Old text: `git show fe1ec86f3:.planning/todos/deferred/474-kernels-fill-neutral-values-for-undefined-instead-of-nan.md`.

## From 263: dead cross-asset code in the feature cache

`FeatureCache.update_cross_asset()` and `CrossAssetState` (`src/intelligence/features/kernels/_cache_state.py`) have no
production caller; batch and live use `build_cross_asset_series()` (`kernels/macro.py`). The module is in the rebuild
closure, so it is edited only in this window.

- [ ] Delete the dead code and its tests: `tests/unit/test_feature_factory.py` (including the parity test of the two
      update methods, which records the old design contract) and
      `tests/unit/intelligence/test_cross_asset_truncation.py`, which also calls the dead method. Repointing the parity
      test at `build_cross_asset_series()` as a golden master is the alternative if its intent is still wanted.

Old text:
`git show fe1ec86f3:.planning/todos/deferred/263-feature-cache-update-cross-asset-dead-code-post-151-09.md`.

## From 756: S0 masks warmup a second time

The factory never writes a series' first 252 rows, then S0 masks each column's declared memory again, counted from the
first stored row. A name whose series starts inside the S0 fetch span loses min(memory, 252) valid stored rows per
column; a name whose series pre-dates the span loses none. It is neither lookahead nor fill. Lead ruling 2026-12-20:
parked as a disclosed cost. About 9,000 of 12,000 names first enter `universe_membership` after 2009.

- [ ] Reopen only if a counted read shows a power problem the lost warmup rows would explain. Then: measure rows lost per
      column (from code and the stored first-row dates, no corpus scan), decide the single rule (S0 counts memory from the
      series' first bar, with a test that a column's first unmasked row equals first bar plus declared memory), and land it
      with the `ic_measure` job-key move, disclosed, with review and `tools/gate.py`. Trap: it changes every S0 snapshot
      hash, `warmup_keep` in `scripts/ops/extract_member_masks.py` (which mirrors S0) and `build_s0_grid`, so it would
      unbuild the 442 member masks.

Old text: `git show fe1ec86f3:.planning/todos/deferred/756-s0-warmup-mask-double-counts-the-factory-skip.md`.

## From 589: rewrite a renamed unit inside a compressed chunk

A completed unit can be renamed after its `feature_vectors` chunk compressed (restated bar, APR change, onboarding a
name). `bulk_load` then refuses it ("compressed chunk(s) ... overlap the unit range", `_bulk_load_precheck` in
`services/batch_support/bulk_load.py`), which is loud, never a silent write, but the only recovery is a manual
decompress. The refusal also stops any writer coexisting with a scheduled compression policy.

- [ ] When a restated or renamed unit hits a compressed chunk: add a unit-scoped path that decompresses only the chunks
      overlapping the unit range, under `check_decompress_headroom` and `compressed_hypertable_write_session`, loads the
      unit and recompresses them in the same call. Refuse when the headroom guard fails. Test the restated-bar case end to
      end, and update the `compression_bound` docstring and the 584 item 4 note that call the refusal the recovery path.

Old text: `git show fe1ec86f3:.planning/todos/deferred/589-bulk-load-unit-scoped-recompress-for-renamed-units.md`.

## From 694: compute tables are compressed by default

Owner 2026-11-28: "all the compute tables need to be TimescaleDB compressed, we will have too much data". Done:
`market_regimes` is a compressed hypertable (migration 628), and `services/compression_auditor.py` reports uncovered
tables (migration 627, gauge `compression_auditor_uncompressed_bytes`, alert `CompressionCoverageGap`; exemptions need a
reason in `infra.compression_auditor.exempt_tables`).

Later note that pulls the other way (827, 2026-12-25): a pilot shrank two `feature_vectors` chunks by only about 17%
(about 5 GB over the table), so it stays uncompressed, since a compressed chunk makes `bulk_load` refuse the later
rebuild. The owner directive stands; option (a) sets when (lead ruling proposed 2026-12-31).

- [ ] `feature_vectors`: decide between (a) keeping the factory's all-timeframe `compression_bound` (uncompressed until
      the intraday stages complete) and (b) bounding by the run's own scope and letting a later intraday stage write into
      compressed chunks. (a) was ruled for batch 723. (b) needs a scratch-hypertable load-time measurement first, edits
      `services/backfill_feature_factory.py` (fingerprinted) and lands only inside a batch that already moves
      `rebuild_code_key`, never on its own (lead 2026-11-28).
- [ ] `feature_ic_scores`: compressed after each IC measure write session closes.
- [ ] Audit the large plain ingest tables (`ohlcv_load`, `ohlcv_revision`, `bar_quality_flag`, also `reference_raw` and
      `bar_content_digest`): hypertable plus compression, or a recorded reason each stays plain.

Traps: never compress a chunk a resumable run or a supersede step will rewrite; DML on compressed chunks is slower and
takes chunk locks. `bar_ts = ANY(array)` reads need the BETWEEN guard (`docs/reference/gotchas.md`); time the IC measure
and panel reads before and after. Measure segment-by and order-by on one chunk before a full pass. A column type change
on a compressed table ends with a bare `VACUUM`.

Done when: no compute hypertable holds a closed uncompressed chunk outside an active write, the coverage check fails
loudly on drift, ratios are recorded, and each large plain table is converted or has a written reason.

Old text: `git show fe1ec86f3:.planning/todos/deferred/694-compute-tables-compressed-by-default.md`.

## From 827: feature items

- [ ] (558) Measure `ret_acf1_z` against `ret_autocorr_1` and fill `redundancy_group` from measured correlations (1d rows
      before 2025-12-24; a finding drops nothing on its own). The pre-rebuild candidate list stays the owner's to change.
- [ ] (652) `structure_integrity` is 1.0 on nearly every row (no information): retire or redefine it.
- [ ] (652) `feature.bars_since_extreme_move.sigma_threshold` (2.0) applies to the std of absolute returns, about 1.2
      sigma of returns, so the event fires on 22 to 30 percent of bars: rule the definition.
- [ ] (652) The column screen's context clock should come from the reference input series, not the screened rows.

Old text: `git show fe1ec86f3:.planning/todos/pending/827-project-housekeeping.md`.
