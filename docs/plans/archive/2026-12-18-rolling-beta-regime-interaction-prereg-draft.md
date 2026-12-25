# Pre-registration draft: rolling beta crossed with the volatility HMM state, on the S1 residual

Status: DRAFT 2026-12-18, unapplied; nothing counted, nothing filed, no spec on disk, no return read. Every number is sourced from a repo file or marked TO FILL. Form: `docs/plans/2026-12-04-family1-short-interest-prereg-draft.md`. Source idea: `docs/ideas/signal-sensitivity-regime-interaction-primitives.md` (Fable rigor pass 2026-09-18; the idea is not run).

Governing rules: E17, E18, E21, `.claude/rules/research.md` (executable returns only, controls never members, costs never enter a test statistic), CLAUDE.md "Research invariants".

## 1. Hypothesis and rationale

A name's exposure to the market (`equity_beta_z`) or to rates (`rate_beta_z`) is rewarded or punished differently depending on the market's volatility state: in a turbulent state, high-beta names are hit by deleveraging and the beta sort should earn a different residual return than in a calm state. The idea doc's headline finding is that a per-instrument sensitivity and a market regime are both measured and never multiplied. No published prior is cited here; this is an in-house hypothesis, so the prior is weak and the test must carry its own evidence. A positive or negative result of either sign is counted; the sign is declared before the run (section 4) and an opposite sign is never promoted or flipped.

## 2. Exact inputs and how the state is joined

- Members (stored per-symbol columns, nullable, None for SPY and TLT themselves): `feature_vectors.equity_beta_z` (rolling OLS beta versus SPY, z-scored) and `feature_vectors.rate_beta_z` (versus TLT). Source: `src/intelligence/features/feature_vector.py` (about lines 334 to 339), `kernels/macro.py` (`MACRO_COLUMNS`), migration 289 (idea doc). Not the `ext_equity_beta_z` / `ext_rate_beta_z` variants (`external_inputs.py` lines 129 to 136, broadcast cache values with NaN for the basket's own member): they are a different column, and the one-beta rule applies (one estimator). TO FILL: rule which name the registry carries before pinning (open question 1).
- State: the volatility HMM, K = 2, `STATES = ("calm", "turbulent")` in `src/intelligence/research/segments.py`, read from the stored `feature_vectors.hmm_vol_prob_turbulent` and `hmm_vol_prob_calm` (turbulent where the probability exceeds 0.5). The stored `regime_volatility` label is not this rule and is not used (`segments.py` `STATE_NOTE` and `state_codes`, todo 747 label check 2026-12-14). The trend HMM is not an axis (same note). K is a definition, not a tunable.
- Point in time: the walk-forward HMM fit is expanding-window, so no parameter labelling a bar uses later data (glossary, "Idiosyncratic regime"). The state used at decision time t is the stored state of the last completed bar at or before t, never the bar being predicted. Check by the S3 shift test.
- Not used: the idea doc's per-instrument ITR `sensitivity` loadings (periodic, not point in time as stored) and `market_regimes` group states.

## 3. Kernel and registration without a grid change

- New kernel: none expected. Both members and both state probabilities are stored; the crossing is a segmentation of stored members by the state axis, which `segments.py` already defines (`STATE_AXIS = "volatility_state"`). `segments.py` states that no runner path passes the states yet and a test pinning the two column names is owed with the S0 wiring: that wiring is the one build item, TO FILL from `docs/plans/archive/2026-12-05-families-2-5-6-7-prereg-skeletons.md` or the S0 plan for its todo number.
- Registration: a family spec with two members (`kind: feature`, tf 1d, columns above) and a `segments` field naming the `volatility_state` axis, so the state-conditional statistic comes from the segment table, not from a new member column in the registry grid. Any new optional spec field goes in `spec.py`'s `_OPTIONAL_*_FIELDS` or every recorded spec hash moves. The S7 regime slot is not used (the lane file records it as blocked on todo 548).

## 4. Panel, horizon, target, spec fields

- Panels: `universe_membership` and `universe_membership_core`. Timeframe 1d. Horizon: h = 5 matches the persistent battery route (`null_battery_persistent_h5`); TO FILL: confirm against the daily residual spec, no other horizon registered.
- Target: `panel.forward_returns` residualized by S1 vintage 1, total return with `suspect_yield: 0.10`; a name-session with a NaN beta or an unstored state is masked, never filled.
- Sign: declared per cell before the run. TO FILL (owner or lead ruling, before the ledger entry): proposed `equity_beta_z` -1 in the turbulent state (low-beta preference, as the low-risk family) and no sign claim in the calm state, so the claim is the contrast, not either cell. `rate_beta_z` has no published prior; its sign is TO FILL or it is registered two-sided (twice the looks).
- Span and `declared_memory_rows` (the beta z-window of 252 reaches back further than a simple beta; TO FILL from the registry entry), `config_projection_hash`: TO FILL at pinning.

## 5. Guards

- Sign-stability gate (idea doc, shrinkage section, correction by Fable): the beta loading must keep its sign across rolling windows with a null-arm control; confounding by a common factor is the named disease, and `passes_fdr` was shown not to separate real sensitivity from common-beta noise (the 144-collision todo 379 finding). Gate pass rule: TO FILL from todo 380 / Phase 175 materiality filter (the idea doc names it as the candidate; threshold not stated there).
- Beta must add over its own base: the interaction is tested incrementally over the unconditional beta cell and over `reversal_21` and momentum controls, so beta information leaking through a second door is not read as new signal (idea doc, open question on base-signal partial IC).
- S1 probe and S3 causality probes, todo 564 checks (no constant column, finite share per year, rank correlation of `equity_beta_z` with the low-risk draft's L3 `docs/plans/archive/2026-12-18-low-risk-family-prereg-draft.md`), data gate for scope 1d by materiality. Controls never members.
- Unit check: `equity_beta_z` and `rate_beta_z` are z-scores; the idea doc flags a units inconsistency to resolve before crossing; resolved in the filing, TO FILL.

## 6. Looks and the family it joins

| Members | State cells | Horizons | Panels | Series added |
|---|---|---|---|---|
| 2 | 2 (calm, turbulent) | 1 | 2 | 8 |

Eight series declared, counted as state-conditional cells; the contrast (turbulent minus calm) is derived from the same cells and adds no series, but a ruling is needed that it is not itself a ninth and tenth look (open question 2). They join the vintage_1 StepM universe and each enters the n_looks count and the rejection-set bar; a dropped or refused cell still counts. Current count: TO FILL from the latest ledger n_looks entry on the day of filing (1d was 1896 on 2026-12-15d in `docs/plans/methodology-change-ledger.md`). Ledger entry: appended before any run, declaring 8 added series, the two columns, the state rule (0.5 on `hmm_vol_prob_turbulent`) and the pinned hash; it moves no gate. The unconditional cells of both columns are already inside the 199 members and the 1d IC sweep, so their seen IC is disclosed, not used to pick a sign.

## 7. What it adds

Beyond the 199 members: the two betas are stored members whose IC cells are already counted; the new object is the state-conditional statistic, which the sweep does not produce. Beyond 184-13/14: those add `kind: economic` macro level series on decision time and no state crossing; the idea-lane working notes ("economic half additivity", item 5) found no beta crossed with a regime state and no categorical HMM state in the existing interaction columns (those use hv_ratio, adx, hurst, vix_z, yield_slope_z). Verdict there: additive; overlap conceptual only (both test macro sensitivity). The economic branch could later supply a rate series for the crossing; no dependency now.

## 8. Pass rule and what a fail records

Detection: the declared-sign cell statistic is in the Romano-Wolf StepM rejection set at 0.05 over the vintage_1 universe, and the contrast keeps its sign across the stability windows. Fail: a counted null; no window, state definition, horizon or sign is added after a result. Promotion needs a book registration, positive net expectation after measured spreads and one forward confirmation. The turbulent state is a minority of sessions, so synthetic power at the real turbulent-session count comes first; below 0.5 the family is not run.

## 9. Compute cost, must-exist-first, heavy-order position

Compute: unknown, measure on the smoke. Must exist first: the S0 wiring that passes the state to the segment path (section 3); the persistent battery route certified for the member kind (UNVERIFIED on today's main); determinism proof for any research-layer edit (`repro_frozen`, vacuous until todo 746 is ruled, so `tools/gate.py` fails loudly). claimable: false until the heavy slot frees; behind the 442 chain, todo 746 and the counted 1d read. Queue rank: TO FILL from `docs/ideas/2026-12-04-post-sweep-hypothesis-queue.md` (rank 4 per the lane file).

## 10. Interim read forbids

No joint read of either beta with the state before filing; the stored columns' seen IC may be disclosed, not used for sign or state choice. A look taken early is counted with `informed_by` disclosure.

## 11. Open questions for the lead

1. Which column name does the registry carry for L3-style beta, `equity_beta_z` or `ext_equity_beta_z`; the draft uses the first.
2. Charge the contrast as extra looks or as derived from the 8 cells?
3. Register `rate_beta_z` two-sided or with a declared sign, given no prior?
4. Is the S0 state wiring a separate todo that must land first (it is the only build item)?
