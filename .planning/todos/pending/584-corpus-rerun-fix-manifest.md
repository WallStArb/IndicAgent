---
status: pending
objective: O1
priority: P2
filed: 2026-11-01
source: lead orchestrator (indicagent-4f), owner sequence 2026-11-01: data -> all fixes -> corpus rerun -> ensemble research
---

# Intraday corpus rerun: what must hold before launch

## What

The one todo for the intraday rerun (lead ruling 2026-11-29; it was the list of fixes before the feature recompute).
The 1d half is done. The owner put a daily book before intraday (2026-12-24), so this is P2. It closes when the
intraday rerun at the scope-all pin is launched and writes into `feature_vectors`.

Done already: items 1 to 12 of the fix batch, the 1d rerun and counted 1d read, migration 678 (ledger 2026-12-23a),
slot_coverage refresh (ledger 2026-12-23c: 5,170 pass, 170 fail), and most of the Class A 5m fill. The history, the
fix table and the old pin table: `git show 940b5d2fa:.planning/todos/pending/584-corpus-rerun-fix-manifest.md`.

## Preconditions of the launch

- [ ] Intraday dry S0 build (row loss, chunk grid, feature timestamp matching on live data); `184-12` runs clean before
      any counted test with an input member (was todo 588 part C). The static-gate question moved to
      [669](669-shared-horizon-5-1d-feature-route-in-the-runner.md).
- [ ] Freshness gate: the latest 5m session is the latest NYSE session expected by now (804).
      `git show 204020db2:.planning/todos/pending/804-intraday-freshness-gate-latest-5m-session-is-the-expected-nyse-session.md`
- [ ] 32-name Massive 5m load (0 of 32 had raw bars in 2012-03).
- [ ] 20 Class A names excluded for splits, after the raw-kind cutover.
- [ ] Derivation's `partial_constituents` flag reads only IBKR SMART request windows as answered
      (`services/bar_derivation.py`, the two answered-window reads), so a no-trade 5m slot under Massive or Alpaca canonical
      flags its 15m and 1h bar partial; read the same evidence as the audit (`answered_windows_5m`) before the rerun reads
      the flag (was todo 567; how many bars carry it is not counted).
- [ ] AAOX split recorded ([650](650-forward-feed-covers-a-quarter-of-the-stage-2-members.md)).
- [ ] C6: recount n_looks per timeframe with `tools/sweep_nlooks.py` on the launch head and append an increment ledger
      entry before any intraday record.
- [ ] C7: `ic_sweep_recheck.py --tf {1h,15m,5m}` PASS per timeframe after the records and before 4r.
- [ ] 15m memory (667 RSS and 1h chunk identity).
- [ ] Column screen on the intraday units (652).
- [ ] `bar_scrub` of the loaded and filled rows (597).
- [ ] Every intraday preregistration states that the stored 15m open is not the auction print (pooled 90th percentile gap
      18.26 bp, median 0.0, 2026 sample; step 1 of deferred 801, `logs/lead/auction-hold-followon-1222.md`).
- [ ] Storage plan decided ([844](844-post-442-feature-layer-batch.md)).
- [ ] Launch passes `--horizon` of the run that built the 1d units (`scripts/ops/corpus_pilot.sh --scope all`;
      `docs/operations/guarded-run-runbook.md`).
- [ ] Quiesce the blocking timers (`--quiesce`; `--release` after the run) and a last `--check` before the new run id.

Not re-verified from todo 770: 461 gap_z re-measure (a counted cell, never an ad hoc query), 471 transient, 631 held 678 names and its two held-rule follow-ups
(identity from vendor ticker data; successor copies TPR, CB, SPGI, BRSL). Full text:
`git show 204020db2:.planning/todos/pending/770-intraday-pin-gate-5m-slot-coverage-and-data-holes.md`.

## Open, not preconditions

- [ ] (713) follow-up, after the freeze on the corpus_rerun closure: the since-the-pin-gate hold check inside
      `CorpusRerun.pin_checks` for the non-compute steps, so `--through ic_measure` run by hand is covered.
- [ ] (758) The intraday target axis from the calendar with the `dropped_off_grid_bars` refusal
      B1d sweep until then. Take the axis from the calendar with an EXISTS probe at each end: the scan cost 31 to 36%
      of a panel build, about 13 of 40 min at 5m (2026-12-03). Refuse any dropped off-grid bar, break modal-close ties to
      the latest close, add a local day, not 24 h (review 515fc0153; c3c163c84 is the commit not on main; branch removed 2026-12-30, commit in ~/backups bundles).
- [ ] (759) One IC pass per sweep (an IDEAS line would also do).
- [ ] Compute levers measured 2026-11-24, each moves the rebuild key or stored values, so each needs its own pin and a ledger
      line: SMC order-block scan (up to about 15% of compute, must be bit-exact), one shared pivot input (about 7%), HMM warm
      starts (up to about 25%, breaks the expanding-prefix design), price percentile (2.5%).
- [ ] (186-31) `ic_measure` writes `.planning/corpus_manifests/ic_measure.json`, which nothing reads: delete the write or
      give it a reader. `ops_pilot_compute_gate.py` reads bars to `default_data_horizon()`; let it take the run's `--horizon`.

(776) Pilot only when the code key or factory config changes. Its signal check date of 2026-12-26 cannot be met; restate
it with the landing.

- [ ] `corpus_pilot.sh` adoption path: same code key and factory config cites the source run; anything else pilots
- [ ] Today the pilot refuses adopted units, so a same-key run must supersede and recompute; remove that need
- [ ] A test for both branches
- [ ] Update `docs/foundation/corpus-run-lifecycle.md`, which says no flag skips a step
- [ ] Ledger line recording the ruling

## Kept from the pin history

- Lead ruling 2026-11-20: no prefix-sum port (`volume.py`, `price.py`) before a pin; the pilot's G4 `--drift` decides.
- 1d coverage of the pilot gates G1 to G5 is met by the 1d run; the 15m units and the G1-G3 screen on the pilot names
  were never run.

## Done when

1. The preconditions above are met.
2. The pilot passes gates G1 to G5 on every intraday timeframe.
3. The intraday rerun is launched at the new pin and writes into `feature_vectors`.
