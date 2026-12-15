# Todo Priorities

**Scope:** `pending/` only: small, single-session todos. Phases (ROADMAP.md) are a separate track; phase-scoped or hard-gated work lives in `deferred/` with a status line. This file is the single source for todo prioritization; ranking is the owner's judgment, not automated. A "Gate:" line rots: re-check a deferred gate against live state before citing it.

**Tiers:** P0 = fix soon, real gap or bug. P1 = high value, quick, unblocked. P2 = real value, not urgent. P3 = hygiene, docs, process. Principles and the Musk step order: `CLAUDE.md`; phase status, runs and the path: `.planning/STATE.md`; history lives in git and each todo's closure note. Process rules: `docs/research/roadmap-and-priorities-decisions-archive.md`.

## Critical path

The critical path, the lane order and the current run live in `.planning/STATE.md` (Queue and critical path, Handoff). Rank by the path to a counted test; the P0 and P1 tables below hold each open todo with its blocker. A closed todo is deleted with its row; git holds it (PLANNING-SYSTEM.md, "Removal rule").

## P0: Gates the data gate or the next counted test

| Todo | Why now |
|---|---|
| [439](pending/439-forward-span-integrity-write-once-oos-start-and-ic-purge.md) | Possible forward-span leak: the 2025-12-24 1d session reads in-sample under the 05:15Z `oos_start`. Next: lead ruling, then a session-date bound. |
| [781](pending/781-unadjusted-splits-in-canonical-1d.md) | New 2026-12-14. 346 vendor-listed splits unrecorded in canonical 1d, 193 in member scope. Next: lead ruling before the 1d read. |
| [584](pending/584-corpus-rerun-fix-manifest.md) | Intraday rerun manifest (lead ruling 2026-11-29: stays P0). The 1d half is done. Launch after the 770 pin gate passes. |
| [588](pending/588-184-admission-holes-from-wave-review.md) | Gates the first counted test with an input member. Parts A, B landed. Next: part C dry S0 build after the intraday run. |

## P1: On the path to the next counted test

Ordered by the path in `.planning/STATE.md`; none lands in an armed chain.

**The live 1d run, record to `select_books`, and time to the next answer**

| Todo | Why now |
|---|---|
| [786](pending/786-canonical-5m-not-rescaled-for-781-splits.md) | Precondition of the intraday pin: canonical 5m still steps at 61 of todo 781's splits (53 names). |
| [698](pending/698-guarded-stepm-battery-launch.md) | Live chain runs the block-126 null battery after the record. Close when `stepm_null_battery_s4000_block126.json` is complete. |

**After the 1d record, then slot K**

| Todo | Why now |
|---|---|
| [571](pending/571-reset-the-concept-layer-after-the-186-26-rebuild.md) | Owner-approved. Run `feature_lifecycle` at both windows: demote `active` features, clear old evaluations, back up first. |
| [747](pending/747-segment-disclosure-liquidity-size-idiosyncratic-volatility.md) | Owner decision. Runner wiring from `wip/747-build` after the 1d record; carries the per-state IC disclosure. |
| [614](pending/614-refactor-audit-2026-11-14.md) | Slot K: `measure.chunked` is outside the `ic_measure` job keys, so an edit would not move them. Hash it and guard `src` imports. |
| [746](pending/746-determinism-proof-for-research-edits-after-the-frozen-verdict-void.md) | Determinism proof is vacuous. Rule from `logs/lead/746-ruling-draft.md` (`wip/0f-746-tooling-r1210`). |
| [442](pending/442-attempt1-single-family-and-pod-books-e17-memory-rule.md) | Combined-feature ridge book. Land `wip/442-plan2-build` in slot K, then certificate battery, registration, run. |

**Intraday answer**

| Todo | Why now |
|---|---|
| [770](pending/770-intraday-pin-gate-5m-slot-coverage-and-data-holes.md) | Review and land `wip/770-lane2`: November 5m fill, `listing_end` rows, thin-trading rule, 32-name load. Holds the intraday checklist. |
| [748](pending/748-15m-and-5m-book-certificates.md) | Owner decision. 15m and 5m book certificates (`wip/748-clock-certificates`); certify after slot K, before an intraday book is specified. |

**Nightly integrity**

| Todo | Why now |
|---|---|
| [649](pending/649-splits-after-the-massive-seam-need-a-detector.md) | Splits after the Massive seam fail the nightly. Count clean finishes from the journal; close from 2026-12-25; the reselect CLI is in 762. |
| [782](pending/782-temporary-d-suffix-sessions-missing-from-bars.md) | New 2026-12-14, P2. About 20-session 1d holes after reverse splits (ASML 2007, GPRE 2008); load with 781. |
| [783](pending/783-kdp-special-dividend-degenerates-the-regime-kernel.md) | New 2026-12-14, P2. A large special dividend leaves KDP's trend regime degenerate; the 754 auditor stays red on it. After the scope-all pin. |
| [784](pending/784-s0-read-for-disclosure-only-conditioners.md) | New 2026-12-14, P2. 747's state axis needs an S0 read that B1g refuses today. After 747 lands. |
| [785](pending/785-november-1d-hole-for-inactive-tier-names.md) | New 2026-12-14, P2. About 1,467 inactive tier names have no 1d after 2026-11-13; after oos_start. After stage_1d. |

## P2: Real value, not urgent

**Time to a counted answer**

| Todo | Why now |
|---|---|
| [776](pending/776-pilot-only-on-a-code-key-or-factory-config-change.md) | Rank 4, P2. Cite the earlier pilot at an unchanged key; about 1 h per run. Needs a ledger line, owner veto. |
| [777](pending/777-vintage-scoped-data-gates-and-inputs.md) | Rank 5, P2. Gate only the bars the counted read sees. Needs a proof first, then a ledger entry, owner veto. |
| [787](pending/787-gate-show-added-research-lines-run.md) | New 2026-12-15, P2. The 779 gate lists added research lines and does not show they run. |

**Runner, measure and research**

| Todo | Why now |
|---|---|
| [669](pending/669-shared-horizon-5-1d-feature-route-in-the-runner.md) | Run the persistent battery blocks (seed bases 21M to 26M) after the counted 1d read and bind; holds the 547 lag part and 586 cells. |
| [670](pending/670-synthetic-stepm-check-with-sweep-scale-null-cells.md) | Kept open (lead ruling). Left: ledger settings line, one run at the recorded universe, disclosure line. |
| [730](pending/730-battery-code-key-pins-runner-overlap-sessions.md) | Land the call-site pin and runner test (`wip/730fix-1211`) in slot K with battery rebinds; carries the repeated-flag bug. |
| [583](pending/583-hmm-regime-null-on-whole-names-in-the-1d-rebuild.md) | Before any regime-segmented 1d spec: measure the K=3 refusal share over the full universe and declare regime-unknown names. |
| [751](pending/751-volatility-state-percentile-arm-against-the-hmm.md) | Return-free measurement, null arm first: volatility HMM against a causal percentile state; 747 Task 6 reads the winner. |
| [756](pending/756-s0-warmup-mask-double-counts-the-factory-skip.md) | S0 warmup mask double counts the factory skip and shortens history; fix in the key-move window after 442 plan 2. |
| [736](pending/736-short-interest-pit-table.md) | Slot K: migration 660, writer `--apply`, reader, two battery re-records, ledger entry. |
| [441](pending/441-price-only-daily-families-931-names-prereg.md) | Daily residual family: fresh seed-base preregistration, rerun battery on rebuilt S1, B3 power. |
| [440](pending/440-generated-family-grammar-daily-ohlcv-931-names.md) | Owner decision. Grammar spec and lazy enumerator on a `wip/` branch; lands after slot K. |
| [603](pending/603-base-feature-scouting-and-data-adjacency-register.md) | Land `wip/603-ladder-design` (steps 2 to 4) and the add-list concept-row check. |

**Data, costs and the capital phase**

| Todo | Why now |
|---|---|
| [650](pending/650-forward-feed-covers-a-quarter-of-the-stage-2-members.md) | Kept open (lead ruling). Next: owner ruling G0 (action sheet 11) for the Alpaca batched-ask probe. |
| [762](pending/762-alpaca-5m-route-rescale-for-route-naming-split-rows.md) | SITM split still shows in 5m, 15m, 1h: build the reselect CLI, then the 5m rescale, before the intraday pin. |
| [727](pending/727-macro-basket-reader-history-coverage-and-membership-by-date.md) | Quick close. Macro basket reader applies one as-of read to all history: refuse a second or expired tag row, with a test; next re-pin. |
| [516](pending/516-spin-off-action-type-as-a-research-layer-distribution.md) | CTVA is held. Count spin-offs among members (they read as losses), then decide the `spin_off` action type. |
| [437](pending/437-first-cut-cost-model-commission-and-spread.md) | Fee plus spread cost model, as distributions, before the first promotion decision. |
| [644](pending/644-closed-list-disclosure-at-book-freeze-and-confirmation.md) | Kept open (lead ruling). Needed at the first book freeze: closed-list member counts and newcomer disclosure. |
| [536](pending/536-forward-span-read-guard-for-ad-hoc-queries.md) | Owner installs the forward-span guard hook (action sheet 10) before the first forward-span read. |

## P3: Hygiene, docs, process

**Quick close** (small; do not expand the scope)

| Todo | Why now |
|---|---|
| [713](pending/713-held-window-steps-judge-the-hold-not-freshness.md) | Quick close. Add the `hold_breaks` check to the `pin_checks` else branch once the live chain stops importing `corpus_rerun`. |
| [719](pending/719-ic-sweep-recorder-memory-floor.md) | Quick close. Record the measured peaks (recorder 33.4 GiB, StepM 2.0 GiB) and close. |
| [681](pending/681-per-run-memory-peak-from-the-run-cgroup-and-a-host-memory-budget.md) | Quick close. Fill the memory budget table from the textfiles, drop `MemoryMax`, close. |
| [685](pending/685-harness-signals-logger-and-the-lead-retro.md) | Quick close. Run `harness_signals.py --summary 14`, record the `1850fb596` judgment, drop the orient line. |
| [693](pending/693-service-and-feature-parity-auditors-read-deleted-surfaces.md) | Quick close. Owner sudo steps: remove the parity unit and timer, enable the service auditor. |
| [665](pending/665-ic-measure-feature-list-reads-the-dormant-featurevector-dataclass.md) | Quick close. `ic_measure` takes columns from `feature_vectors_numeric_columns()` and refuses missing ones; moves job keys, so slot K. |
| [672](pending/672-ohlcv-revision-load-fk-cascade-to-restrict.md) | Quick close. After the hold releases: `ohlcv_revision.load_id` FK to RESTRICT (NOT VALID, VALIDATE, drop cascade). |
| [487](pending/487-run-spec-synthetic-defaults-cannot-express-spec-gates.md) | Quick close. `run_spec --mode synthetic`: exit 2 naming the minimal flags; print each refusal reason on RESULT. |
| [397](pending/397-universe-dimension-views-and-instruments-boundary-test.md) | Quick close. CI boundary test on raw `FROM instruments` reads with a shrink-only allow-list; no views. |
| [331](pending/331-vocabulary-drift-auditor-windowed-query-blind-spot.md) | Quick close. One known-limitation sentence in the CVR doc: the 30-day window misses sparse codes. |
| [531](pending/531-schema-names-without-glossary-entries-rename-or-gloss.md) | Quick close. After the hold: drop `parity_certification_state` by migration; gloss four names. |

**Timers, pipeline and performance**

| Todo | Why now |
|---|---|
| [753](pending/753-grid-derivation-runs-out-of-its-six-hour-budget.md) | Land `wip/753-grid-budget` inside the hold; it does not cover the 12-08 statement timeout. |
| [754](pending/754-regime-coverage-auditor-exception-list.md) | Code landed 2026-12-14. Apply migration 681 after the scope-all pin; KDP (783), SW and SSB stay red. |
| [758](pending/758-intraday-target-axis-from-the-calendar-and-off-grid-refusal.md) | Rebase `wip/709-calendar-axis` and land before the intraday `--new-run`. |
| [759](pending/759-one-ic-pass-per-sweep.md) | Design note for one IC pass per sweep before the intraday `--new-run`. |
| [757](pending/757-panel-store-fixed-temp-directory-collides-between-concurrent-builds.md) | Panel store uses one fixed temp directory; `mkdtemp` plus a two-build test, rides slot K. |
| [702](pending/702-refactor-bar-reconciliation-audit-verdict-core.md) | Run the intraday D7 replay before the intraday pin gate, or the lead waives it. |
| [733](pending/733-ohlcv-load-lineage-file-manifest.md) | Run `ops_load_lineage_compact.py`, then reclaim space in a quiet window. |
| [694](pending/694-compute-tables-compressed-by-default.md) | Convert or record reasons for the plain ingest tables; `feature_vectors` stays uncompressed by ruling. |
| [589](pending/589-bulk-load-unit-scoped-recompress-for-renamed-units.md) | Intraday run plan checks planned units against compressed chunks before launch; build only if hit. |

**Code, docs and data residue**

| Todo | Why now |
|---|---|
| [474](pending/474-kernels-fill-neutral-values-for-undefined-instead-of-nan.md) | Remaining neutral fills (first HTF bar, `ext_ctf_*`, cold prefixes, `vol_ratio`); kernel edits for a post-rerun window. |
| [481](pending/481-rates-regime-curve-label-measures-rate-direction-not-slope.md) | Rates curve label has the slope sign inverted and `inverted_threshold` 0.33 sits outside bounds [-5, 0]; fix with the regime rebuild. |
| [601](pending/601-slop-audit-measure-then-delete.md) | Land `wip/601-batch6` and delete `ProcessManifest` in a quiet window; holds the registry and screen leftovers. |
| [656](pending/656-integration-test-harness-redesign.md) | Task 4: integration baseline is still 2026-11-05 (`_LIVE_BUILD_ONLY`). |
| [624](pending/624-reused-ticker-history-in-canonical-sn.md) | Measure the reused-ticker class read-only; pit-map span selection has no owner. |
| [512](pending/512-exclude-or-replace-names-whose-data-defect-is-not-worth-fixing.md) | Move the exclusion rule to a canonical doc, repoint the CLAUDE.md link, recheck the 14 candidates, close. |
| [780](pending/780-retire-the-frozen-unread-apr-keys-and-tables.md) | Retire or justify the frozen unread APR keys and tables (owner approved 2026-12-13); between heavy runs. |
| [788](pending/788-gate-cannot-cap-pytest-workers.md) | New 2026-12-15, P3. The gate runs the suite at 12 workers beside a heavy job; `PYTEST_ADDOPTS=--maxprocesses=4` caps it until fixed. |
| [568](pending/568-docs-cleanup-outdated-thresholds-gates-and-v2x-content.md) | Kept open (lead ruling). Next: owner confirms the 2026-12-05 void, then void lines for ledger sections 2, 4 and cards. |

**Not in this list:** `deferred/` (each file names its gate). `completed/` is history from before the removal rule.
