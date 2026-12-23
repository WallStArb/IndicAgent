# H-B low-risk members: registration draft on stored 1d columns, horizon 5

**2026-12-23:** replaced by `docs/plans/2026-12-18-low-risk-family-prereg-draft.md`.

Status: draft for the lead (indicagent-9b), 2026-11-27, written by indicagent-b9. Not a preregistration and not a spec on disk: `research/specs/` is untouched, no look is charged, no number is computed. It amends the H-B section of `docs/plans/2026-11-15-published-prior-top3-prereg-drafts.md` for the stored-feature route and states what must hold before the spec is written. Prerequisites: the second-look entry (`docs/research/draft-ledger-2026-11-27b-persistent-battery-second-look.md`) passed, an E21 ruling for feature-vector families, and the corpus rerun complete (`feature_complete`).

## Hypothesis and members (unchanged from the 2026-11-15 draft)

High recent maximum daily return, high idiosyncratic volatility and high market beta earn lower subsequent residual returns (Bali, Cakici and Whitelaw 2011; Ang, Hodrick, Xing and Zhang 2006; Frazzini and Pedersen 2014). The case is cheapness and slowness, not a strong prior (Hou, Xue and Zhang 2020: 96 percent of the frictions category fails).

| Member | Stored column | Sign | Builder window |
|---|---|---|---|
| H-B1 `max_daily_return` | `max_daily_return` | -1 | 21 (APR `feature.max_daily_return.window`) |
| H-B2 `idiosyncratic_volatility` | `idiosyncratic_volatility` | -1 | 21 |
| H-B3 `equity_beta_z` | `equity_beta_z` | -1 | beta 60 over z 252 |

Windows are read from the APR snapshot pinned in the spec's `config_projection_hash` at registration, never retyped. Declared memory is the true reach (`feature_inputs.column_memory_bars`, after todo 674: `max(memory, definition_warmup)`), so it is 21, 21 and about 312; the registration records the three numbers and the battery's memory bound (312, `null_battery_persistent_h5.MEMORY_BOUND_BARS`) must be at least their maximum or the route refuses.

## What changes against the 2026-11-15 draft

1. Route: stored 1d feature members through the runner's input path (`kind: feature`, tf 1d), not research kernels (design D5), at horizon 5, scored with `timing_statistic: e17_persistent`. The signal is `families.features.centred`, the one function the battery certifies. Admission is the certificate `feature / 1d / 1d / h5 / equal_weight / e17_persistent`; until it is in `_REPORT_PASSING` the spec is refused at `_check_spec`.
2. Target and panels as the 2026-11-15 section 2: `panel.forward_returns` at h = 5 residualized by S1 vintage 1, total return with `suspect_yield: 0.10`, membership panel and core panel, the 231-name seen-set holdout, span 2005-01-03 to 2025-12-24 exclusive, trading start 2007-03-01, sub-periods reported and not voted.
3. Memory and the first tested session: L is the member memory plus h; with the beta member the first tested session is later than the other two. The registration reports each member's first finite row per name and the per-panel tested-session counts, and a name or year with the column NaN is masked, never filled.
4. E21 clean-data lift: the 2026-11-22 lift covers price-derived 1d families only. This family reads stored feature columns of the rebuilt corpus, so it needs its own ruling before the spec is registered (a data gate by materiality, CLAUDE.md 2026-11-20: the data gate for scope 1d passed with 0 failing name-years and 11 names without a proven start, disclosed).
5. Look count: 3 members x 1 horizon x 2 panels = 6 series, two runs (rows) in the ledger. Vintage 1 goes from 24 charged rows and 16 StepM series to 26 and 22; `alpha.research.budget_m` stays 30 (it only divides the book test's power bar). A dropped or refused cell still counts.

## Registration draft (the spec's differences from `family10_volume_shock_h5.yaml`)

```yaml
kind: family
family: hb_low_risk
prior_source: docs/plans/2026-11-27-hb-low-risk-prereg-draft.md
horizon: 5
factor_spec: vintage_1
panel: {universe: universe_membership, universe_exclusion: seen_names, tf: "1d", bars_per_session: 1,
        start: "2005-01-03", end_exclusive: "2025-12-24", total_return: {suspect_yield: 0.10}}
members:
  - name: max_daily_return
    signal: src.intelligence.research.families.features.centred
    params: {sign: -1}
    slot_history_sessions: 1
    declared_memory_rows: FILL  # feature_member_memory_rows(...) at the pinned config, plus S1 and h
    input: {kind: feature, column: max_daily_return, tf: "1d", max_age_rows: 1,
            config_projection_hash: FILL, coverage_floor: 0.8}
  # idiosyncratic_volatility and equity_beta_z likewise (sign -1)
construction: {name: rank_vol_neutral, direction: 1, coverage_floor: 20, vol_window_sessions: 60,
               vol_min_finite_fraction: 0.5}
scoring: {timing_statistic: e17_persistent, session_scoring: true, trading_start: "2007-03-01",
          sub_periods: [["2007-03-01","2011-12-31"],["2012-01-01","2018-12-31"],["2019-01-01","2025-12-23"]],
          min_shift: 63, bootstrap_mean_block: 21, bootstrap_reps: 2000, seed: 183,
          warmup_sessions: 252, calibration_refit_sessions: 21, coverage_fraction: 0.95,
          ridge_epsilon_fraction: 0.10, mv_condition_max: 1000.0, ic_shrinkage_k: 100.0}
guards: {seed: 183, n_random: 4, max_rows: 12, s1_probe_sessions: 330}
costs: {bps_low: 1.0, bps_high: 5.0}
```

The core panel is a second file that differs only in `universe: universe_membership_core`. `FILL` values are computed by the registration step and pinned in the spec; the pinned spec-hash test gains both files in the same commit. Whether `members.params.sign` and the book-level `direction` interact as in the other counted families is checked against `families/features.py` when the spec is written, not assumed here.

## Checks before the first run (none reads a target)

- The battery route is certified (second-look entry, Parts A and B) and `stepm_persistent` is attested (Part C); `runner.static_gate` admits both specs; `repro_frozen` bit-identical.
- Todo 564 check: none of the three columns is constant or all-null; finite share per year; signal-to-signal rank correlation between the three members and with `reversal_21` (the 21-session overlap named in the family-order note).
- Synthetic power at the published effect on the real tested-session count under the persistence-widened bar: below 0.5 the family is not run and no row is opened (the family-order stopping rule). The price of the statistic at tau near 100 to 200 is about 9 points at IC 0.005 (the 2026-11-17 power result).
- S3 causality probes pass; the PC loading disclosure of the 2026-11-15 draft is reported.

## Pass, fail and what is not claimed

Detection: the member is in the StepM rejection set at 0.05 over the whole vintage-1 universe, with each persistent member studentized on its stored influence series at its recorded overlap and persistence lags (`stepm_persistent`, second-look entry item 10) and every other attempt as the plain StepM. `select_books` reads that series from `research_run_series.influence` (migration 624) and accepts only the persistent attestation (Part C); without both it refuses the universe and no selection is read. A persistent attempt the ledger refuses (completed without its influence series) is written failed with no series: a charged gap that still counts as a look, and `select_books` then refuses the whole vintage universe until the gap is resolved. A positive significant result is an opposite-sign finding, counted and not promoted. A detection on beta alone is flagged against the estimator caveat. No promotion from this registration: a book registration, positive net expectation and one forward confirmation after freeze are required. Forward power is checked synthetically first: a slow, low-IC member may never confirm inside three years (E18), and a power-dated test beyond that refuses promotion.

## Rebinds and hashes this registration moves

None of the recorded family specs, the daily residual, seasonality, family 9 and family 10 pass records, or the certificate fingerprints. It adds two spec files (two new hashes), one entry in the pinned spec-hash test, one `research_run` pair at registration, and, if the route passes, one certificate in `null_battery_persistent._REPORT_PASSING` with its report.
