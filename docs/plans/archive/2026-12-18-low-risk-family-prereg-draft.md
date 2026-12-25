# Pre-registration draft: low-risk family (MAX, residual volatility, beta) on the S1 residual

Status: DRAFT 2026-12-18, unapplied; nothing counted, nothing filed, no spec on disk, no return read. Every number is sourced from a repo file or marked TO FILL. A claim not verified in the repo is marked UNVERIFIED. Form: `docs/plans/2026-12-04-family1-short-interest-prereg-draft.md`. This is the queued H-B registration (ledger 2026-11-28a), not an idea-lane finding; it replaces the 2026-11-27 draft, whose spec block, checks and numbers are folded into section 13 ("the 2026-11-27 draft" below means that text; stub: `docs/plans/archive/2026-11-27-hb-low-risk-prereg-draft.md`). Registration conditions are in section 0. Prior text: the published-prior shortlist section 2 (now the low-risk prior in `docs/ideas/2026-12-04-post-sweep-hypothesis-queue.md`).

Governing rules: E17, E18, E21, `.claude/rules/research.md` (executable returns only, controls never members, costs never enter a test statistic).

## 0. Binding conditions (ledger 2026-11-28a item 4)

- The H-B attested count is 6 and there is no exploration look of H-B.
- A second persistent family reruns Part C before it is registered: Part C is rerun before this draft registers.
- Todo 547 (E17 HAC lag for overlapping targets; file at git `91a8e5d3a^`, `.planning/todos/pending/547-e17-hac-lag-for-overlapping-targets.md`) decided option (b) on 2026-10-31: hold the whole daily family. H-B is a daily family, so it stays held until the owner lifts that hold; this draft registers nothing before then.

## 1. Hypothesis and rationale

Names with a high recent maximum daily return, high idiosyncratic volatility or high market beta earn lower subsequent residual returns. One mechanism: lottery demand and leverage constraints. Published prior, not evidence: Bali, Cakici and Whitelaw (2011) on MAX; Ang, Hodrick, Xing and Zhang (2006) on idiosyncratic volatility; Frazzini and Pedersen (2014) on low beta, with part of the evidence tied to a non-standard beta estimator (Novy-Marx and Velikov 2022). Against: Hou, Xue and Zhang (2020), 96 percent of the trading-frictions category fails under value weights; the universe is liquid names, so expect a small effect; low-risk is a crowded product. The case is cheapness and low turnover, not a strong prior. A positive result (high risk earning more) is an opposite-sign finding, counted and never promoted or flipped.

## 2. Members

| Member | Stored column | Sign | Window |
|---|---|---|---|
| L1 `max_daily_return` | `feature_vectors.max_daily_return` | -1 | APR `feature.max_daily_return.window` (21 per the 2026-11-27 draft) |
| L2 `idiosyncratic_volatility` | `feature_vectors.idiosyncratic_volatility` | -1 | APR `feature.idiosyncratic_volatility.window` (default 21, `feature_factory_config.py:481`) |
| L3 `equity_beta_z` | `feature_vectors.equity_beta_z` | -1 | beta 60 over z 252 (2026-11-27 draft), APR `feature.factor_beta.window` |

- All three already exist as stored columns: the registry lists `max_daily_return` and `idiosyncratic_volatility` (`src/intelligence/features/contract/registry.py` lines 724 and 728, "todo 584 item 8 (D2): add-list, migration 559"); `equity_beta_z` is a stored per-symbol column (`src/intelligence/features/feature_vector.py` line 334; no entry in `registry.py`). The `ext_equity_beta_z` name in `src/intelligence/features/external_inputs.py` lines 129 to 136 is the external-input variant, not the stored column; L3 uses `equity_beta_z`. No new atomic feature and no new kernel is needed.
- Route: stored 1d feature members through the runner input path (`kind: feature`, tf 1d), signal `families.features.centred`, as the 2026-11-27 draft section "What changes". Windows are read from the pinned APR snapshot (`config_projection_hash`), never retyped.
- L2's residual is against the market series, not S1's market-plus-PC factors; an S1-residual variant would be a separate counted member and is not registered here. L3 follows the one-beta rule (one rolling OLS estimator, no second definition).
- Industry-neutral forms are not registered (they would add their own series).

## 3. What it adds beyond the current set

Checked by reading the published-prior shortlist section 2 (since merged into the hypothesis queue), the 2026-11-27 draft and `docs/plans/methodology-change-ledger.md` entries 2026-11-28a and 2026-12-15d. The three columns are inside the 199-member set and inside the 1d IC sweep (237 columns x 2 directions x 4 horizons = 1896 cells, ledger 2026-12-15d), so their IC cells are already counted E21 looks at h1, h5, h21 and h63. What this adds is the family test: a signed, rank-neutral, persistence-aware E17 test against the S1 residual at h = 5 with a declared sign, which the sweep does not give; the three share one mechanism and the sweep treats them as independent columns. The sweep IC of these columns has been seen (1,896-cell 1d sweep, ledger 2026-12-15d). The 6 series are charged as re-looks of already-counted columns (same data, a different statistic) with an `informed_by` disclosure naming the sweep cells, and the sign is fixed by the published prior, not by the sweep. Not additive as information: the registration must disclose the sweep's seen IC for these columns and the corpus `downside_deviation` and volatility columns' seen IC (prior doc, Overlap). The economic half (184-13/14, `.planning/ROADMAP.md` lines 152 to 155) reads economic series blocks; it does not touch these columns (UNVERIFIED beyond the ROADMAP lines; the 184-13 plan file was not opened).

## 4. Panel, universe, timeframe, horizon, target, spec fields

- Panels: `universe_membership` primary and `universe_membership_core`; the 231-name seen-set holdout applies (2026-11-27 draft). Timeframe 1d, horizon h = 5. h = 21 waits for todo 547 and would be a new counted attempt.
- Target: `panel.forward_returns` at h = 5 residualized by S1 vintage 1, total return with `suspect_yield: 0.10`; a name or year with the column NaN is masked, never filled.
- Span 2005-01-03 to 2025-12-24 exclusive, trading start 2007-03-01 (2026-11-27 draft; TO FILL: re-read against the recorded daily residual spec at pinning). The forward span is never read.
- Spec: `kind: family`, `family: low_risk` (the 2026-11-27 draft used `hb_low_risk`; TO FILL: rule one name), `factor_spec: vintage_1`, three members as in section 2, construction `rank_vol_neutral`, `scoring.timing_statistic: e17_persistent`, guards and costs as the 2026-11-27 block. FILL fields: `declared_memory_rows` per member (the true reach 21, 21 and about 312 per that draft; the battery memory bound 312, `null_battery_persistent_h5.MEMORY_BOUND_BARS`, must be at least their maximum or the route refuses) and `config_projection_hash`. Two spec files, hashes TO FILL; new optional spec fields go in `_OPTIONAL_*_FIELDS`.

## 5. Guards

S1 probe and S3 causality probes (the 2026-11-27 checks), todo 564 checks (no constant or all-null column, finite share per year, signal-to-signal rank correlation among the three and with `reversal_21`), the data gate for scope 1d (a data gate by materiality; on 2026-11-27 it had passed with 0 failing name-years and 11 names without a proven start, disclosed). Controls are never members: `reversal_21` and the equal-weight book stay controls.

## 6. Looks and the family it joins

| Members | Horizons | Panels | Series added |
|---|---|---|---|
| 3 | 1 (h = 5) | 2 | 6 |

Six series, matching the prior doc ("3 series at h = 5", doubled for two panels, and the 2026-11-27 draft section 5: 3 x 1 x 2 = 6, two ledger rows). They join the vintage_1 StepM selection universe; each series enters the universe count and the rejection-set bar. The 2026-11-27 universe figures (24 rows and 16 series going to 26 and 22) predate the 2026-12-03 reset and are void; the current count is TO FILL from the latest ledger n_looks entry on the day of filing (1d was 1896 on 2026-12-15d). A dropped or refused cell still counts. Persistent members are studentized on their stored influence series (`stepm_persistent`; 2026-11-27 draft); a completed run without its influence series is a charged gap that makes `select_books` refuse the universe until resolved.

n_looks ledger entry: appended before any run, in the form of 2026-12-15d, declaring 6 added series, the three windows and the pinned `config_projection_hash`. It moves no gate; E21 clean-data lift for feature-vector families needs its own ruling first (2026-11-27 draft item 4; ledger 2026-11-28a item (2) extends the E21 clean-data lift to feature-vector families).

## 7. Pass rule and what a fail records

Detection: each member's E17 statistic (sign -1 applied) is in the Romano-Wolf StepM rejection set at 0.05 over the vintage_1 universe. Fail: a counted null, closing the family; no member, window, horizon or sign is added after a result. A detection on beta alone is flagged against the estimator caveat. Promotion needs a book registration, positive net expectation after measured spreads (todo 553) and one forward confirmation; costs never enter the statistic. Forward power is checked synthetically first: a slow, low-IC member may never confirm in three years (E18).

## 8. Compute cost

Unknown, measure on the smoke. No repo doc used here gives a cost for this family; the 2026-11-27 draft gives a power price (about 9 points at IC 0.005, tau near 100 to 200) which is a power statement, not a compute figure.

## 9. Must exist first

1. The persistent battery route certified for `feature / 1d / 1d / h5 / equal_weight / e17_persistent` (certificate in `_REPORT_PASSING`; the 2026-11-27 draft says the spec is refused at `_check_spec` until then); `stepm_persistent` attested; second-look entry parts A, B, C. Status of these on today's main: UNVERIFIED, TO FILL from `docs/research/draft-ledger-2026-11-27b-persistent-battery-second-look.md` and the ledger.
2. Determinism proof under `src/intelligence/research`: `repro_frozen`; vacuous until todo 746 is ruled, so `tools/gate.py` fails loudly on such edits. Blocked until then if any research-layer edit is needed (for the new family module it is).
3. Kernel: none for the features (stored columns); a new family module under `src/intelligence/research/` is needed (item 2). Migration: none.
4. Synthetic power at the published effect on the real tested-session count: below 0.5 the family is not run and no row is opened.

## 10. Heavy-order position

claimable: false until the heavy slot frees; behind the 442 chain, todo 746 and the counted 1d read. Queue rank: TO FILL from `docs/ideas/2026-12-04-post-sweep-hypothesis-queue.md` (the queue holds no H-B row in the review pass of 2026-12-18; the prior doc ranks it second).

## 11. Interim read forbids

The sweep's seen IC for the three columns may be disclosed, not used to choose sign, window or panel. No new join of these columns to the S1 residual before filing. A look taken early is counted with `informed_by` disclosure.

## 12. Open questions for the lead

- Resolved in section 3: the 6 series are charged as re-looks with `informed_by`; the ledger entry states it.
- Family name: `low_risk` or `hb_low_risk`?
- Add the S1-residual idiosyncratic volatility variant now, as a fourth counted member (2 more series), or never?

## 13. Carried from the 2026-11-27 draft

The draft amended the H-B section of `docs/plans/2026-11-15-published-prior-top3-prereg-drafts.md` for the stored-feature route (design D5: stored 1d members through the runner's input path, not research kernels). Its vintage_1 universe counts are void and are not carried.

Spec, as the differences from `family10_volume_shock_h5.yaml`. `FILL` values are computed by the registration step and pinned in the spec. The core panel is a second file that differs only in `universe: universe_membership_core`. The family name is still open (section 12).

```yaml
kind: family
family: hb_low_risk
prior_source: docs/plans/archive/2026-12-18-low-risk-family-prereg-draft.md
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

Reporting and checks not stated above:

- The registration records each member's declared memory as the true reach (`feature_inputs.column_memory_bars`, `max(memory, definition_warmup)`), each member's first finite row per name and the per-panel tested-session counts. With the beta member the first tested session is later than for the other two.
- Sub-periods are reported and not voted.
- The registration reports the book's PC loadings on each member as a disclosure (with the S3 causality probes), because the principal components may partly span a low-risk factor (full text: `git show e2e6dbac2:docs/plans/2026-11-15-published-prior-top3-prereg-drafts.md`).
- How `members.params.sign` interacts with the book-level `direction` is checked against `families/features.py` when the spec is written, not assumed.
- A completed persistent attempt without its influence series is written failed, still counts as a look, and `select_books` refuses the vintage universe until it is resolved.

Hashes the registration moves: two new spec hashes, their entries in the pinned spec-hash test, one `research_run` pair and, if the route passes, one certificate in `null_battery_persistent._REPORT_PASSING` with its report. No recorded family spec, pass record or certificate fingerprint moves.
