# APR Calibration Backlog

**Version:** 2.0
**Status:** current; condensed 2026-12-12 to keys that exist in `config_state` (full text at commit `ebcbf9f7a`)
**Last Updated:** 2026-12-12

## What this is

Every APR key's `config_schema.description` carries a provenance tag (`[initial_estimate]`,
`[conventional]`, `[rca_analysis]`, `[user_preference]` — see
`docs/foundation/adaptive-parameter-registry.md`'s description-field convention). Until this
doc existed, finding out which gate-shaped thresholds are still unvalidated guesses meant
grepping all ~670 `config_schema` rows and reading each migration by hand. This is that list,
built once (2026-07-27, prompted by a user rigor check after tracing
`alpha.validation.regime_gate_min_clusters=20` back to an explicit "no empirical calibration
performed yet" admission) and meant to be updated whenever a key gets a real
`[rca_analysis]`/`ml_learned` `config_history` entry — not re-derived from scratch each time.

**Scope note:** this covers keys that function as a **statistical pass/fail gate or ceiling** —
code somewhere compares a measured value against the threshold to decide pass/fail,
include/exclude, or crash/continue. It does not cover APR-exempt categories (service identity,
schema names, statistical concept definitions, DAG topology) — see the parent doc's exempt list.

## Section 1 — Genuinely guessed, gate-shaped, needs real calibration

Ordered by consequence: service path first, analysis-script-only last.
**None of these should be casually changed** — several are frozen under a "no post-hoc gate
renegotiation" discipline (same discipline as the retired `alpha.scoring.bootstrap_random_state`, WR-01) precisely
because they gate already-recorded verdicts. Recalibrating any of them requires a dedicated
empirical study committed *before* looking at whether it changes a pending decision, not a
quick guess-swap.

| Key | Value | Gates | Why it's a guess |
|---|---|---|---|
| `alpha.construction.attribution_max_static_r2` | 0.50 | Phase 167 Validation Gate 2 (`cross_sectional_spread_tracker.py`) — Phase 167's headline `gate2_passes_overall=true` rests on this number | `[initial_estimate]`, migration 260's own text: "No prior empirical basis exists in this codebase for this specific ceiling; treat as a starting point pending live measurement, not a settled statistical result." |
| `alpha.ic.hac_max_lag` | 3 | Newey-West HAC correction on IC Sharpe (`ic_measure.py`) | `[initial_estimate]`: "revise upward if IC series autocorrelation extends beyond lag 3" — this corpus's actual autocorrelation has never been checked. |
| `alpha.ensemble.mv_condition_max` / `alpha.ic.partial_control_condition_max` | 1000 (both) | Ill-conditioning guard on mean-variance/partial-IC solves | Both `[initial_estimate]`; the second migration admits it copied the first ("matching the E2 mean-variance path's precedent") — a guess citing a guess. |
| `alpha.tag_calibrator.*` (`min_sample_n`=60, `half_life_min/max`=30/365d, `expiry_consecutive_fails`=3, `discovery_oos_days`=63) | — | `services/tag_calibrator.py` — governs when an empirical instrument tag is trusted/expired | All `[initial_estimate]`, no measurement cited in any of the seeding migrations. |
| `alpha.tag_calibrator.materiality.min_partial_loading` | 0.35 | `decide_materiality()`'s `passes_materiality` statistical decision in `tag_calibrator.py` — the primary admission threshold on the orthogonalized loading | `[initial_estimate]`, Codex's D-05-proposed conservative default; not derived from this corpus's actual partial-loading distribution. Plan 04's live GATE ATTRIBUTION output (2026-09-23) is the first real evidence: this is the dominant binding constraint (1960/2170 measured rows fail it, 84 sole-failure). |
| `alpha.tag_calibrator.materiality.min_partial_loading_ci_low` | 0.20 | `decide_materiality()`'s `passes_materiality` — R-05's lower-CI gate on `partial_loading_ci_low` | `[initial_estimate]`, Codex's proposal; not derived from this corpus. Plan 04: 1786/2170 fail, 0 sole-failure — every `ci_low` failure co-occurs with another gate's failure, so this gate is currently non-binding on its own. |
| `alpha.tag_calibrator.materiality.min_incremental_r2` | 0.05 | `decide_materiality()`'s `passes_materiality` — the explanatory-power-beyond-controls gate on `incremental_r2` | `[initial_estimate]`, Codex's proposal; not derived from this corpus. Plan 04: 1899/2170 fail, 27 sole-failure — the second-most-binding constraint after `min_partial_loading`. |
| `alpha.tag_calibrator.materiality.min_sample_n` | 756 | `measure_partial_loadings()` — the observation-count floor below which a pair is not measured at all (also the denominator basis for the sign-stability discrete step, see below) | `[initial_estimate]`, Codex's proposal; set to exactly three `sign_stability_window_days` (252) windows, not independently derived from this corpus's sample-size distribution. |
| `alpha.tag_calibrator.materiality.sign_stability_window_days` | 252 | Length of each rolling window `sign_stable_window_count()` evaluates | `[initial_estimate]`, Codex's proposal; standard trading-year convention, not corpus-derived. |
| `alpha.tag_calibrator.materiality.sign_stability_window_count` | 4 | Number of rolling windows evaluated (`sign_stable_windows_total`'s ceiling) | `[initial_estimate]`, Codex's proposal; not corpus-derived. |
| `alpha.tag_calibrator.materiality.min_sign_stable_windows` | 3 | `decide_materiality()`'s `passes_materiality` — the sign-agreement-count gate; see the note below on this gate's discrete-step semantics | `[initial_estimate]`, Codex's proposal; not corpus-derived. Plan 04: 565/2170 fail, only 1 sole-failure — near-miss mass concentrates at `(2,4)` (365 rows), not close to the pass bar. |
| `alpha.tag_calibrator.materiality.null_arm_alpha` | 0.05 | `decide_materiality()`'s `passes_materiality` — BH-FDR alpha on the D-06 circular-shift null-arm p-vector | `[initial_estimate]`, mirrors the project's standing `alpha.tag_calibrator.fdr_alpha`=0.05 convention, not independently derived. Plan 04: 584/2170 fail, 0 sole-failure. |
| `alpha.tag_calibrator.materiality.null_arm_draws` | 1000 | Monte-Carlo draw count for the D-06 null arm — a cost/resolution knob, not itself a pass/fail threshold, but gate-adjacent (the floor of 100 sets the smallest resolvable p-value at 1/101) | `[initial_estimate]`, Codex's proposal; not corpus-derived. |
| `alpha.tag_calibrator.materiality.control_factor_series` | `["SPY","TLT","HYG-IEF","UUP"]` | `select_control_factor_series()`/`build_control_return_matrix()` — the R-03 orthogonalization control set every `partial_loading`/`incremental_r2` measurement is computed against | `[initial_estimate]`, Codex's proposal (four legs, no DBC commodity leg); not corpus-derived. An APR JSON behavioral list — adding a DBC leg is a config edit, not a migration. |
| `alpha.concept_registry.ensemble_strategy_min_observations` / `ensemble_strategy_min_promotion_consecutive` | 1000 / 2 | Concept promotion gate | `[initial_estimate]` — the *shape* of the reasoning is documented (non-overlapping CIs are strict), the specific number isn't. |

Change note: `alpha.ic.cluster_max_corr` (former row above) retired by migration 431 (186-23); its only reader was the old `ic_engine.py`, deleted in phase 186.

The eleventh `alpha.tag_calibrator.materiality.*` key (the base seed for the D-06 null-arm RNG,
value 42) is deliberately NOT listed above: it is `[conventional]` (this project's standing
default RNG seed, not an uncalibrated statistical estimate) and is not a gate-shaped threshold —
see `docs/foundation/instrument-tag-registry.md`'s APR namespace section.

**Sign-stability sliding-bar resolution (recorded here so a future recalibration starts from
this reasoning, not re-derives it):** the `min_sign_stable_windows`/`sign_stability_window_count`
pair's semantics were explicitly resolved during Phase 175's D-07 cross-AI review, not left
ambiguous. `min_sample_n` (756) is exactly three `sign_stability_window_days` (252) windows, so a
symbol at the sample floor has only three evaluable windows and must show 3-of-3 sign agreement
(100%) to pass, while a symbol with a full four evaluable windows needs only 3-of-4 (75%) — a
hard jump at n=1008, not a gradual slide, and the bar gets STRICTER for shorter-history symbols,
not looser. This was deliberately left unchanged during Phase 175 because nothing downstream is
gated yet (shadow mode, D-02/D-03) — see `175-03-PLAN.md` § R-07 for the original resolution and
`175-04-SUMMARY.md` § NEAR MISS for the live evidence (the sign-stable-windows histogram of
failing candidates plus each gate's `sole_failure` count) that any future
loosen/tighten/leave-alone decision should start from.

**Retired since the last pass:** `alpha.feature_registry.min_ic_sharpe_default` (seeded in
migration 169, the old `feature_registry` system) no longer exists in `config_schema` —
Phase 170 (migration 311) dropped `feature_registry`/`feature_transition_log` and deleted
`FeatureRegistryService`; `concept_registry` is the sole feature-lifecycle system now. Removed
from this table rather than left as a dangling reference to a deleted key.

## Section 2 — Tagged conservatively but actually has real empirical backing

Don't recalibrate these — the number is fine, only the tag undersells it.

- **`feature.hmm.n_components`** (3 in `config_state` on 2026-12-12; the 2026-07-27 study chose 5): **fixed 2026-07-27, migration 265.** Migration 172 ran a
  real BIC study (SPY/TLT/GLD/EWT 5m, 467k+ obs each, K=5 minimizes BIC unanimously across all
  4 symbols) but `config_schema.description` still described the pre-study K=3 model and
  `[conventional]` tag for months afterward — pure documentation drift, now corrected to
  `[rca_analysis]` with the real citation. Worth checking for other keys with this same
  "migration fixed the value, description never caught up" pattern.

**Checked and confirmed NOT a gap despite superficially matching the pattern:**
`alpha.equity_regime.vix_low_pct`/`vix_high_pct` (0.33/0.67) — an initial audit pass flagged
this as "same bug shape as todo 092's `breadth_frac` fix" (a raw-value cut never
rank-transformed). Verified directly against `src/intelligence/regime_signals/breadth_vol.py`:
`_compute_vix_pct_rank()` already calls `_causal_expanding_rank(vix_z)` before the 0.33/0.67
cut — it's rank-transformed exactly like `breadth_pct` now is post-todo-092, not a raw cut.
No bug here. Kept as a record of a false lead that got caught by verification, not silently
dropped.

## How to use this doc

`alpha.validation.regime_gate_min_clusters` (the key named in the introduction) was retired by
migration 412 (186-16): its only reader was a deleted `scripts/analysis/` script.

When picking up calibration work: prioritize Section 1 top-to-bottom (service impact
first). When a key gets a real empirical study, move it to Section 2 with a one-line citation,
same as `feature.hmm.n_components` above. Don't let this doc silently go stale — if you
recalibrate something here, update this file in the same change, not later.

Change note: the rows for the old chain keys (`alpha.scoring.*`, `alpha.ensemble.*` except `mv_condition_max`, `alpha.ensemble_ic.*`, `alpha.decay.*`) were removed; retired by migration 424 (186-21); readers were deleted with the old chain.

## Section 3: gate-shaped keys with no provenance tag

These predate the tagging convention (migration 103, Phase 109 era) and were never backfilled. Verified present in `config_state` on 2026-12-12 (read-only query).

- `regime.dur_min` (1) and `regime.prob_min` (0.30): their only consumer, the `signal_processor` module of the archived v2.x I1-I7 pipeline, is deleted; the only remaining reference is the fallback table in `src/config/runtime_defaults.py` (lines 41-44), with no reader. Low priority.
- `roll.threshold_default` (1.2): the only reference is the same fallback table in `src/config/runtime_defaults.py`, with no reader; likely dead.
- The 7 `alert.lag.*` consumer-lag ceilings (`bar-aggregator` 500, `bar-auditor` 200, `compression-auditor` 1000, `cross-asset` 200, `macro-compute` 500, `provider-merger` 500, plus one dead-letter queue key at 500): infra alerting thresholds read by `services/service_auditor.py`, not statistical gates; lower priority for this backlog.

Removed 2026-12-12 as dead or renamed: the `threshold.signal_audit.*` row (keys gone), the futures and fx zone-width entries (keys are now `feature.zone_engine.min_zone_width_atr.equity_etf` and `.forex`), and the Section 3 entries `swarm.min_confidence` and `ui.signals.min_confidence` (absent from `config_state`).
