# Combined-feature book, plan 2: the counted run (todo 442)

Status: PLAN 2026-12-07, revised the same day after an independent review (verdict BUILD WITH CHANGES) and three lead rulings (R1 to R3, section 1). Not started. Builders branch from `wip/442-plan2`, which starts from `origin/wip/442-battery-fixes` at dc55797dc. Plan 2 lands as its own reviewed batch after the 723 window has landed and its new columns are stored; it does not land inside the window. The `ridge_multi` certificate battery runs on the landed plan 2 head. Spec: `docs/plans/2026-12-06-combined-feature-book-prereg-draft.md`. Certificate plan (plan 1): `docs/plans/2026-12-06-combined-feature-book-plan.md`. Launcher and ledger drafts: `docs/plans/2026-12-06-442-task5-drafts.md`. No return, target, IC or sweep value was read to write this plan. The sources were the code at dc55797dc, the three documents above, todo 442 and its 2026-12-07 review, todo 723, the 723 window landing plan and the owner rulings of 2026-12-05 and 2026-12-06.

Goal: once the battery passes, the registered book runs once on real data through the runner, with the code the battery certified, inside the host's memory, bit for bit reproducible, and with exactly one series counted.

Labels: **measured** means someone timed, counted or computed it from the code, and the source is named. **derived** means arithmetic from measured or declared numbers. **unverified** means read from a document and not checked against the code or the host.

## 1. The rulings that shape the plan

The battery certifies two fingerprints (section 4). Any edit to a fingerprinted file or segment after the battery voids the certificate and its 208 core-hours (measured, task 5 drafts item 6). Most of plan 2 edits those files: the streaming core is in `combiner_multi.py`, and the member set, the static gate, `inputs_mismatch` and the tau classes are in `null_battery_combined_features.py`. So the only order that runs the battery once is all of plan 2 first, then the battery on the landed head, then the real run on a bind commit whose certified code is the battery's. A fix found after the battery may touch only the files section 4.3 lists as free.

Lead rulings, 2026-12-07:

- **R1.** The inner cross-validation of `walk_forward_ridge_multi` gets a purge against the target overlap (h = 5). It is task T4b. Rationale: without it a training row next to a held-out block shares part of its forward return with that block's rows, so the held-out error understates the fit's real error at small lambda and the selection biases lambda low; an under-shrunk ridge costs power on the real run; and T4 is the last change to `combiner_multi.py` before certification, so the fix goes in now or waits for a new battery.
- **R2.** Plan 2 lands as its own reviewed batch after the 723 window and after the window's new columns are stored, never inside the window. Measured on dc55797dc: no `ic_measure` job closure reaches a plan 2 file (section 4.5). The battery runs on that landed head. The `e17-battery` launcher refuses unless the measured `battery_code_key` is unchanged since the battery head (T13). The lanes that edit modules in that closure are ordered before the battery: todo 44 group 3 follow-ups, the 12-column follow-ups, and plan 3's reach standard (section 4.4 and 4.5).
- **R3.** The 723 window's step 7 merges `origin/wip/442-battery-fixes` at dc55797dc, not `wip/442-ridge-book` at 59c74639e (section 7). The 723 landing plan carries the same note.

### Lead rulings 2026-12-07

Given to the build lane (`wip/442-plan2-build`, archived 2026-12-16), recorded here:

- **R4.** Presence-only availability masks (T17) are not a look and may be taken before the ledger entry, pending the owner's confirmation of the ledger line.
- **R20 (lead ruling, the pre-ledger column count).** Shape-only output is not a look; owner confirmation pending for the ledger. T10's estimator may apply the runner's own `total_return` segment rule to the dividend facts, amounts included, and use only the resulting column count m: no amount, yield or per-name segment count is logged, printed, returned or written, and a test asserts the estimator's output and log carry none.
- **R5.** The tau map's unmapped 328 to 504 band maps to tau 200 (T2). It is a prereg amendment and goes into the registration (G14, T15).
- **R6.** Migration 661 leaves no gap: 660 is reserved for `short_interest`. The renumbering note in section 7 does not apply.
- **R7.** The 723 branch's three pre-existing doc-test reds are fixed by the window worker, not by this lane.
- **R8 (prereg amendment).** The tau classes, the member set and L use one memory definition: the member memory, the column's reach (`feature_memory_bars`) plus `max_age_rows`, the convention behind L = 1,164. On the 199 names (`tests/unit/research/fixtures/member_memory_199.json`, captured under the stored 1d batches' provenance projection 23159d7e, R18) the classes are ((5, 20), (20, 55), (60, 44), (200, 80)), replacing T2's ((1, 17), (5, 32), (20, 53), (60, 23), (200, 74)), which came from the kernels' effective memory alone. The legacy set (no member-set file) keeps the old classes. It goes into the registration (G14, T15). Disclosure for the registration (measured on the R18 fixture, 2026-12-07): the prereg's tau bands now apply to the reach plus 1 (`max_age_rows` 1), not to the reach, so tau 1 (memory 0) cannot occur for a stored 1d member, whose member memory is at least 1. Against the bands applied to the reach, 18 of the 199 columns move, every one to a longer time constant (the conservative direction for size): the 10 columns of reach 20 move from tau 5 to tau 20, the 6 of reach 0 from tau 1 to tau 5, the one of reach 63 from tau 20 to tau 60 and the one of reach 327 from tau 60 to tau 200. The first statement of this rule (classes ((5, 22), (20, 70), (60, 32), (200, 75)), 24 moves) was measured on a capture under the code defaults; R18 replaced it: under the provenance config 29 of the 199 member memories differ and 21 columns change tau class, the longest member stays 1,164 and L stays 1,427. The fixture names both maps (`reach_bars` and `member_memory_sessions`), and the resolver reads only the second (review nit b).
- **Thread pinning.** The battery and the counted run (its power replicates included, and T18's study) run with BLAS pinned to one thread (`OPENBLAS_NUM_THREADS`, `OMP_NUM_THREADS` and `MKL_NUM_THREADS` at 1), as the T4 and T4b goldens were captured. The `e17-battery` mode already exports them; T13's `book-run` mode and the T18 launch must export the same three, set by the launcher and never left to the caller.
- **R9.** T4b's purge width comes from the outer embargo's own source (`combiner_multi.overlap_rows(embargo)` = embargo - 1, which also sets the outer gap): no training row's target window shares an open with a held-out row's, and no other row is dropped. At h = 5 that is 5 rows a side, not the 6 of T4b's text.
- **R10 (lead ruling, null target).** T11's null target carries the battery's cross-name structure instead of being iid across names. Each session's innovation is a `synthetic.breadth_noise` cross-section, covariance I + s l l' demeaned per row, with s the square of the battery's own common-factor sd (`null_battery_combined_features.FACTOR_SD`, 0.5, the `cfr_factor` and hostile cells' setting, read from that one constant) and loadings on `null_panels`' range, drawn once per seed. The battery itself never calls `breadth_noise`: its cross-name structure is the daily battery's `factor_term`, and `breadth_noise` with q the loadings and scale `FACTOR_SD**2` is that term's covariance. The 4-session time overlap (the h = 5 sum) is unchanged. Tests: the target's cross-sectional covariance and correlation match the demeaned I + s l l' within sampling error, and its lag-k autocorrelation is (h - k) / h.

- **R11 (lead ruling, T11's power path).** The frozen `synthetic_members.py` reopens for one commit, before the battery: (a) the plant exposes its per-name one-session shocks (`null_shocks`, the R10 stream through `synthetic.breadth_noise` at `nb.FACTOR_SD` that builds the null target), and the power path computes R1's trailing vol from them (`shock_vol`) at the book's vol window and finite fraction, through `portfolio.trailing_vol`, the function the construction rule uses; no real return enters the power path (`runner.py`, the `_power_problem` docstring); (b) `calibrate` returns a `Calibration` (plant coefficient, achieved IC, its standard error, iterations), which the power record reads. Every existing draw is unchanged: a test pins the outputs captured before the edit.

- **R12 (lead ruling, S0 grid).** Tradeable 1d bar presence is not a look: it carries no feature value, return or rank, the same reasoning as R4. The S0 grid producer calls `snapshot.build_grid`'s rules (the session grid, the tradeable-view presence and the membership mask) and never reimplements them, so the grid the power study, the generator and the real run read is one function of the snapshot.
- **R13 (lead ruling 2026-12-07).** The unpinned counted spec fields (`ScoringSpec` `session_scoring`, `trading_start`, `sub_periods`, `min_shift`, `bootstrap_mean_block`, `bootstrap_reps` and `seed`, and the five fields R1 does not read: `calibration_refit_sessions`, `coverage_fraction`, `ridge_epsilon_fraction`, `mv_condition_max`, `ic_shrinkage_k`; `GuardSpec`; `CostSpec`; `PowerSpec` beyond `planted_rank_ic`, `signal_share` included; `MemberInputSpec.coverage_floor`) are pinned before registration by a proposal the lead rules; carried out as R15. The field list is section 10's table; `timing_statistic` and `warmup_sessions` were already pinned by T12's text and member `declared_memory_rows` by R14.
- **R14 (lead ruling, G12).** The generator writes each member's `declared_memory_rows` from the member-set file's `memory_sessions` (R8's single memory definition: the reach plus `max_age_rows`), verbatim, with no added term. It never reads the provenance config for memory, and it refuses a column absent from `memory_sessions`. This replaces G12's "from the provenance config"; the tau classes, the member set, L and the specs then agree by construction. Under R18 the memories themselves come from the provenance config (the capture's), and the members' `config_projection_hash` is the one the member-set file carries from the capture header, so the generator takes no typed pin. Each member's `slot_history_sessions` is 0 (the centred rank adds no history over its aligned input, the capture's route); the earlier 1 made the runner's memory one session longer than the declared rows on every member.
- **R15 (lead ruling, section 10).** The section 10 proposal is accepted. `scoring.trading_start` is the first ridge refit session (grid row 252 counted from the anchor 2004-01-02) and `scoring.sub_periods` is three year-boundary thirds of the tested span; both are pinned as rules, and T12 evaluates them on the S0 grid (R12) and records the resulting dates in the spec. `power.n_common_factors` 10 and `power.plant_lags_sessions` 40 are kept from `book_v1.yaml`; T12 asserts which `power` fields the member plant reads and the registration discloses every unread field, never retuned. `power.calibration_seed` is 6,443,000, and the member plant reads it: `runner._member_power_problem` passes it to `synthetic_members.calibrate`, so calibration replicate i draws seed 6,443,000 + 2^32 + i (i below `calibration_panels`), while `power.seed` gives the power replicates (seed + r) and the plant's loadings. Member `input.coverage_floor` is 0.5, fixed before the presence masks are read; a member below it is a member-set amendment that goes to the lead, never a lower floor.
- **R16 (lead ruling, the member plant's signal share).** `PowerSpec` carries `signal_share`, the member plant's summed signal share (`synthetic_members.MemberPlant.draw`), as an optional field (`spec._OPTIONAL_POWER_FIELDS`), so every book written before it keeps its recorded hash and a set share is in the hash (counted). `combined_features.validate_plant` refuses a book without it, and `runner.check_family_plant` turns that into a refusal before the ledger. Its counted value is fixed by T18's power study before the freeze; until then T12 writes a declared smoke-only value (`SIGNAL_SHARE_SMOKE`, 0.5 until the 2026-12-15 ruling moved it to 0.123, since T18 settles on 0.5) with a `SMOKE ONLY (R16)` marker on the spec line and in the header, and T13's `book-run` refuses a book whose `power.signal_share` is not the value T18's committed power record names. Nit, for the next reopening of the frozen files: `combined_features.validate_plant`'s docstring still says the PowerSpec does not carry the share; editing it now would move the combined battery key, so it waits.
- **R17 (lead ruling, amends R15's `trading_start`).** `scoring.trading_start` is the anchor 2004-01-02, the panel start. L = max(M, 60) + 5 + 258 = 1,427 at the 199-member set already carries the ridge's training reach (window 252 plus embargo 6), so fbar_L never pools a session inside a tested session's ridge training span; R15's extra 252 rows dropped tested sessions without adding validity. The generator's first tested session is also corrected to the one `timing.timing_series` tests from, trading_start + max(warmup 252, L + `MIN_HISTORY_SESSIONS` 60), where it had trading_start + L (60 sessions early). Measured on the NYSE calendar (grid 2003-01-02 to 2025-12-23, L 1,427): first tested 2009-11-27 and 4,043 tested sessions, against 2010-11-29 and 3,791 under R15. `scoring.sub_periods`: [2009-11-27, 2014-12-31] (1,282 tested sessions), [2015-01-01, 2020-12-31] (1,511), [2021-01-01, 2025-12-23] (1,250). R17 holds subject to the Group B opus review confirming that the certified size does not depend on T (the battery trades from row 252 of its own panel; T moves only where the scored pool starts).
- **R18 (lead ruling, one memory config).** Member memories are captured under the config the runner reads, the stored 1d `feature_vectors` batches' provenance projection, never the code defaults; one source. `capture_member_memory.py` takes the members' pin (`--config-projection-hash`), reads the completed 1d batches with the runner's `feature_inputs.PROVENANCE_SQL`, judges them with `feature_inputs.provenance_pin` over every returned batch (union of their symbols, span from the latest batch start) and builds the config with `feature_inputs.feature_config`, the runner's own builder; it refuses when the stored projection's hash is not the pin. The capture header records the projection and its hash, the resolver refuses a capture without the hash and copies it into the member-set file, and the generator pins every member to it. Defect it closes: the defaults capture differed from the provenance config on 29 of 199 member memories (for example `dollar_vol_z` 21 against 253, `price_vol_corr_fast` 32 against 506), and the resolver and generator copy the capture verbatim (R14), so the counted run would have refused in `runner._check_member_memory` before reading a bar. Measured on the recaptured fixture (projection 23159d7e, the one `apr_hash` of all 515 completed 1d batches): tau classes ((5, 20), (20, 55), (60, 44), (200, 80)), 21 columns change class against the defaults capture, 18 move from reach to member memory (R8), longest member 1,164, L 1,427. `tests/unit/research/test_capture_member_memory.py` fails if the capture's config and the runner's (`snapshot._tf_configs`) diverge, and checks the runner accepts the fixture's memories under its projection and refuses them under the defaults. Re-capture after the 723 window if it rebuilds the 1d features under a new projection.

## 2. Gap list

| # | Piece | Exists today | Gap |
|---|---|---|---|
| G1 | Member set with names | `research/certificates/e17_member_set_ridge_multi.json` (absent until resolved) carries only the count and the longest memory. `scripts/research/resolve_combined_member_set.py` writes it from a memory JSON, with controls taken from `concept_registry.is_control`. | Nothing names the members, so the spec generator and the certificate can disagree on which columns are in. The prereg's member rule (4.1, "the 203 columns the 1d sweep recorded on 0380ad27") does not admit the roughly 40 columns the 723 window adds (about 240 after the window, from the brief: unverified). |
| G2 | Null world at the real member mix | `MEMBER_TAU_CLASSES = ((1,17),(5,32),(20,53),(60,23),(200,74))` is hard-coded for the 199 mix. | At about 240 members the cells misstate the new members' persistence. The class histogram must come from the member-set file, through the prereg's memory-to-tau map (prereg section 6). |
| G3 | Static gate for the book | `null_battery_combined_features.static_gate()` returns `StaticGate(__name__, 1, (0.0,), (0.0,))` (`null_battery_combined_features.py:407-412`). No cell carries a market mean: `CombinedScenario` has no such field and `_daily` (`:296-309`) passes none, so every cell runs at 0. | `static_sizes.exceedances` (`static_sizes.py:164-170`) refuses any measured size above the gate, so a zero gate refuses every real panel with a nonzero static size or a nonzero net market mean. On the book path that refusal comes after the ledger opens (`static_precondition` at `runner.py:2116`, after `start_runs` at `:2076`), so it is charged. The daily residual battery gates at `GATE_MARKET_MEAN = 0.04` (`null_battery_daily_residual.py:52`, applied in `scenarios()` at `:205`, gated by `abs(c.market_mean)` at `:258`); this battery must carry the same stress. |
| G4 | Family binding | `inputs_mismatch(spec)` returns `str or None` (`:376-404`). It reads book-level fields (`window_rows`, `lambda_grid`, `vol_window_sessions`, ...) from whatever it is given. `battery_pass.make_record` passes a FamilySpec and expects a list of strings, like the other batteries. | With today's code every binding fails. The family-level check (names, count, horizon, route, memory, warmup) belongs in `inputs_mismatch`. The book-level settings belong to the certificate (`ridge_multi_config`). |
| G5 | Streaming S7 core | `walk_forward_ridge_multi(stack, ...)` takes the whole `[n, m, K]` stack in memory. `_row_moments_multi` (`combiner_multi.py:87-90`) has the kernel return per-row moment arrays of shape `[n + 1, K(K + 1)/2]` and then takes their `cumsum`, so the per-row arrays and the prefix arrays are both live. The inner cross-validation casts each held-out block to float64 and standardizes it (`:259-260`). | The real stack does not fit: 199 x 5,530 x 12,857 in float32 is 57 GB (prereg 7). It is about 68 GB at 240 (derived). The walker has to read row blocks from a source. Even streamed, the moments and the inner-CV temporaries set a floor of about 15 GB per process at 240 (risk 2). |
| G6 | Family module and power plant (partial) | Partly present. The plant protocol exists: `validate_plant` and `make_plant` in `families/overnight_intraday.py` and `families/intraday_periodicity.py`, checked by `runner.check_family_plant` (`runner.py:1847`). The effect measure exists: `synthetic.combo_rank_ic`, the cross-fitted (odd and even sessions) rank IC of the best linear combination of standardized members, and `synthetic.calibrate_plant` bisects on it. `families/features.py` defines `centred` and `NULL_BATTERY = null_battery_persistent`, with no plant. | Missing: a plant for stored-feature members, which are not functions of returns, so the plant must generate members directly on their real availability. `combo_rank_ic` needs the whole stack and keeps complete cases only (`isfinite(stack).all(axis=2)`), which at 240 members on real availability leaves few rows. The effect has to be computed member by member without the stack. |
| G7 | Combiner spec | `CombinerSpec.kind` is `ridge` or `equal_weight`. There are no fields for `lambda_grid`, `inner_blocks` or `min_obs_fraction`. | New optional fields go in `_OPTIONAL_COMBINER_FIELDS`, or every recorded book hash moves. |
| G8 | Runner admission | `_COMBINER_KINDS` has no `ridge_multi`. `_ridge_settings` is passed only for `ridge`. `_combiner_features` (`runner.py:1959-1965`) returns `min_members_100` and `refit_anchor`, so `required_cells` (`certificate.py:207-214`) asks for `ridge_multi_min_members_100` and `ridge_multi_refit_anchor`, two cells that do not exist. `_check_supported_subset` refuses any combiner but equal weight. Per-member `_admit` checks each member against the 1d feature route bound of 252 source bars, so every member with longer memory is refused: 74 of the 199 declare more than 504 (prereg 4.1). `admit_book` refuses a composition no cell covers. `ridge_multi_config` (`certificate.py:174-188`) binds neither the refit anchor nor the warmup. | For `ridge_multi`, the ridge_multi certificate becomes the only admission. Its settings dict (the `ridge_multi_config` shape, now including the anchor and the warmup) is built before the ledger from the preflight member memories. This changes an admission rule, so it needs a ledger line (T15). |
| G9 | Book statistic | `run_book` scores with plain `book_timing`. `_check_spec_tree` and `_check_supported_subset` refuse `e17_persistent` on a book. The book's `AttemptSeries` carries no influence series and no lags. | The certified gating arm is `persistent_book_timing(overlap_sessions=h - 1)`. `select_books` tests the stored influence series with `stepm_persistent` at the recorded lags (family path, `runner.py:1749-1792`). The book path must record the same fields, and a test must show the re-test reproduces the record's t. |
| G10 | Streamed S2 and S3 | `compute_family_members` returns every member as float64 at once (about 113 GB at 199, derived). `member_index` caches one `MemberIndex` per member in `sources.cache` (values plus an int32 gather index, about 284 MB each, derived). `real_guards` takes the dict of all members. | Members are computed one at a time, written to disk and evicted. `compute_members`, `_member_fn` and `member_input` are in `battery_pass.RUNNER_STATISTIC_FUNCTIONS`, so editing them stales every other family's pass. The streaming goes in a new module that calls them unchanged. |
| G11 | Contribution accounting | `ctx.contribution` runs subset refits, and `ledger.start_subset_refits` writes one `research_run` row per subset. | These are recorded attempts on real data. Until the registration says whether they are taken, a `ridge_multi` real run refuses a non-None `ctx.contribution` (T8). Prereg 8's origin contribution is computed in process from the fold moments instead (T19), writing no `research_run` row. |
| G12 | Spec generation | None. | A generator writes the family spec (one member per column: `input` kind feature, tf 1d, `max_age_rows` 1, the pinned `config_projection_hash`, `declared_memory_rows` from the member-set file's `memory_sessions`, R14) and the book spec, from the member-set file and the power study's frozen effect. |
| G13 | Smoke and launcher | `e17-battery` mode exists in `scripts/ops/ic_sweep_launch.sh` (wip). There is no mode for a book run. | A small-shape synthetic smoke (lead ruling 2026-12-07; T10's estimator covers full shape), a battery-head check in `e17-battery`, then a guarded `book-run` mode at the bind commit. |
| G14 | Registration | Ledger line drafted in prereg 12. | Amendments: the member rule (G1), the tau map's 328 to 504 band (T2), the admission rule (G8), the binding (G4), contribution (G11), the power plant and its effect definition (T11, T18), the inner-CV purge (R1). Then the lead files the entry after the owner confirms. |
| G15 | Power study before the freeze | Prereg 9 requires a synthetic study at planted IC 0.005, 0.01 and 0.02 on the real availability masks, the spec freezing the smallest with power at least 0.8. | No mask source exists before the ledger: T9 writes availability during the real run's S2. The study needs a presence-only extractor (T17) and its own run (T18), both before the battery commit. |
| G16 | Prereg 8 diagnostics | `walk_forward_ridge_multi` already offers `fold_lambdas_out` and `fold_weights_out` (`combiner_multi.py:210-217`); nothing records them. | The record must carry the lambda at every refit, weight-sign stability across folds, coverage per cell, turnover and the origin contribution. The hook for the last lives in certified code, so it is designed before the freeze (T4, T19). |

## 3. Tasks

Every task is built test first in a detached worktree off the current `wip/442-plan2` tip, on a `wip/442-plan2-tN` branch that the lead merges. Every task runs `/simplify`, ruff, black and the glossary check, plus the tests named. Research edits cannot pass `tools/gate.py` until todo 746 is ruled (the old frozen verdicts are void), so for the research tasks the stand-in is the lead's word on the landing plus each task's own golden test. Each task records its key impact with plan 1's Task 4 keys script, extended with one row, `battery_code_key("src.intelligence.research.null_battery_combined_features", "src.intelligence.research.families.combined_features")` (with `families.features` in its place until T5 lands), printed and not yet compared, because no pass exists. Before and after must be equal for the rebuild key, the three ic_measure job keys, `stepm_sha256` and every stored pass (`matches_stored_binding` true). The expected impact below is a prediction, and the script's output is the record.

Group A is every task that edits a file the battery fingerprints (section 4.1) or a module inside the battery's code-key closure (section 4.2), or `certificate.py`. Group B edits neither. Both groups land in the one batch before the battery.

### Group A: certified files (final before the battery)

**T1. Member-set file carries names, memory and origin.**
Files: `scripts/research/resolve_combined_member_set.py`, `null_battery_combined_features.py` (`MemberSet`, `active_member_set`, `member_set_from_registry`), `tests/unit/research/test_null_battery_combined_features.py`, and a test for the resolver.
The file gains `columns` (sorted names), `memory_sessions` (column to declared sessions) and `origin` (column to its feature-origin group, the nine groups of prereg 8, read from the registry). `members` and `max_member_memory` stay as derived fields, and a test checks they agree with `columns`. Input candidates: every stored 1d column that the sweep recorder's admission rules admit, minus `is_control`. That is prereg 4.1's rule with "recorded on 0380ad27" replaced by "admitted on the landed registry", an amendment the lead rules on in the registration.
Tests: controls are dropped by flag and never by name. Names and count agree. Inconsistent derived fields are refused. A column with no stored 1d rows is refused. `LEGACY_MEMBER_SET` is still used when the file is absent.
Acceptance: the resolver, run on a fixture registry, writes a file whose count, maximum, names and origins match.
Keys: the certificate fingerprint moves (whole module). Nothing else should.

**T2. The tau classes come from the member set.**
Files: `null_battery_combined_features.py`, a new fixture `research/fixtures/member_memory_199.json` under `tests/unit/` (planned).
`MEMBER_TAU_CLASSES` becomes `tau_classes(member_set)`, using the prereg map: memory 0 gives tau 1, 1 to 20 gives 5, 21 to 63 gives 20, 64 to 327 gives 60, and 328 or more gives 200. The prereg leaves 328 to 504 undefined (no member of the 199 falls there), but under plan 3's reach standard the longest member is 396 sessions (prereg 4.1), so the band must be mapped. Assigning it tau 200 is the conservative choice, since longer persistence is the harder case for size; it is an amendment (G14). `_taus` (`:219-225`) already thins or repeats each profile to any member count, so no change there.
The fixture is the 199 real declared memories (the prereg 4.1 table's source, `feature_memory_bars` under the default APR windows), captured from the registry with no return read. The capture is pinned to the code at dc55797dc (the pre-window registry) and the default APR; the tuple below holds only there, because the 44 group 2 and 3 rolling-window rewrites change declared memories. The capture script and its commit are named in the fixture's header.
Tests: the prereg map on the fixture gives exactly `((1, 17), (5, 32), (20, 53), (60, 23), (200, 74))`; a 240-member fixture histogram; member stacks bit-identical to today's at that 199 set.
Keys: certificate fingerprint only.

**T3. Static gate with a market-mean stress, the family-level `inputs_mismatch`, and the certificate's bound settings.**
Files: `null_battery_combined_features.py`, `certificate.py` (`ridge_multi_config`), `tests/unit/research/test_null_battery_combined_features.py`, `tests/unit/research/test_certificate.py`, `tests/unit/research/test_battery_pass*.py` (extend).
- `CombinedScenario` gains `market_mean: float = 0.0`. `_daily` passes it to `DailyScenario`. `scenarios()` puts `market_mean=GATE_MARKET_MEAN` (imported from `null_battery_daily_residual`) in its `base` dict, so every cell carries it. No cell is added, removed or reordered, so seeding by position is unchanged.
- `static_gate()` becomes `static_sizes.gate_from_cells(__name__, 1, scenarios(), DIAGNOSTIC_CELLS, static=lambda c: (c.static_cell_sd,), time_of_day=lambda c: (abs(c.market_mean),))`, in the form of `null_battery_daily_residual.static_gate`. The gate is then (2 x `MEASURED_STATIC_CELL_SD`, 0.04).
- `inputs_mismatch(spec: FamilySpec) -> list[str]` compares against the member-set file: the member names, horizon 5, every member `families.combined_features.centred` with tf 1d, `max_age_rows` 1 and no smoothing, each member's declared memory, coverage floor, vol window and warmup (`_WARMUP_SESSIONS`). The book-level settings leave this function.
- `ridge_multi_config` (`certificate.py:174-188`) gains `"refit_anchor": battery_module._REFIT_ANCHOR.isoformat()` and `"warmup_sessions": battery_module._WARMUP_SESSIONS`. All values are JSON-native (lists, ISO strings, ints, floats), because `fitted_book_refusal` compares the book's dict with `!=` against the certificate's JSON round trip.
Tests: `battery_pass.make_record` accepts a matching family and names each difference for a family that does not match. The gate equals the maximum static level and the maximum absolute market mean over the passing gating cells. A cell's null panel carries the market mean (the cross-sectional mean of its residual returns is 0.04 in expectation). `ridge_multi_config` equals its own `json.loads(json.dumps(...))`.
Keys: certificate fingerprint only (`certificate.py` is outside both fingerprints but freezes with the battery, section 4.1).

**T4. The streaming core in `combiner_multi.py` (bit-identical).**
Files: `combiner_multi.py`, `tests/unit/research/test_combiner_multi.py`, a new golden fixture under `tests/unit/research/fixtures/`.
Step 0, before any edit: capture goldens. These are the forecasts, the per-refit lambdas and the per-refit weights of today's `walk_forward_ridge_multi` on six seeded panels covering complete data, missingness, a constant member, an empty inner block, the anchor, and `min_members` at its edge. Save them as `.npy` files. This is the determinism proof for this edit while `repro_frozen` is vacuous.
Design:
- A `RowSource` protocol: `shape`, `rows(lo, hi) -> float32 [hi - lo, m, K]`, read in increasing order and restartable. A plain ndarray is the one-block source.
- Pass 1 accumulates the per-row moments block by block. Each block's prefix runs `np.cumsum` over the block's rows with the carry prepended as row 0. Never compute `carry + cumsum(block)`, because that sums in a different order and is not bit-identical.
- Pass 2 walks the refits with a rolling row buffer of `window_rows + embargo + refit_rows` rows (279 at the registered settings, derived), so each row is read once per pass.
- `fold_lambdas_out` and `fold_weights_out` keep their meaning under streaming. A third optional sink, `fold_moments_out`, receives per refit the window's standardized Gram matrix, its covariance with the target, the present mask and the chosen lambda. None of the three changes the returned forecast. T19 reads them.
- The in-memory call is the same code with one block. The kernel's per-row arithmetic does not change.
Tests:
- The goldens (forecasts, lambdas, weights) are bit-identical.
- Block sizes 1, 7, 64 and n are bit-identical to each other.
- A source that records its reads shows each row read once per pass.
- Passing or omitting each sink leaves the forecast bit-identical.
- Peak traced memory at K = 199 and n = 4,000 is below the in-memory path's (tracemalloc).
Acceptance: every existing `test_combiner_multi.py` case passes unchanged.
Keys: certificate fingerprint only.

**T4b. The inner-CV purge (R1).**
Files: `combiner_multi.py`, `tests/unit/research/test_combiner_multi.py`, new goldens.
Depends on T4. In the inner cross-validation each held-out block `[b0, b1)` is fitted on the window's other rows minus a purge of `spec.embargo` rows on each side: the training range becomes `[lo, b0 - embargo)` and `[b1 + embargo, hi)`, clipped to the window. The width is `spec.embargo`, which is `fwd_span(h)` = 6 rows at h = 5. It reuses an existing field, so `ridge_multi_config`, `CombinerSpec` and the generator bind no new parameter. Before b0 the purge removes training rows whose forward-return span overlaps the held-out rows'; after b1 it removes rows whose features can see returns inside the held-out span. The rationale is R1's (section 1); the registration records it (G14).
Tests: purge width 0 reproduces T4's goldens bit for bit (a test-only override). A seeded panel with a planted overlap leak chooses a larger lambda with the purge than without. New goldens are captured after the edit and pinned. Block-size invariance from T4 still holds.
Keys: certificate fingerprint only.

**T5. The family module `families/combined_features.py`.**
Files: new `research/families/combined_features.py` (planned) and its test.
The module has `centred = features.centred` (the same object, so `_check_member_signal`'s identity check still holds), `NULL_BATTERY = "src.intelligence.research.null_battery_combined_features"`, and `validate_plant` and `make_plant`, which delegate to T11's member plant. This module, not `features.py`, is the family module, so `battery_code_key(battery, family_module)` hashes it and `features.py` stays untouched.
Tests: `family_module` resolves it, `check_family_plant` accepts it, the identity check passes, and the measured closure with this module as the family entry is section 4.2's list plus this module and T11's (printed into the test log and compared with 4.2).
Keys: fixed into the new pass's battery code key once the pass is bound.

**T11. The member power plant.** (Group A: its module enters the battery closure through T5.)
Files: new `research/synthetic_members.py` (Group A); `power.py` (dispatch on plant type) and `runner._power_problem` (dispatch) are Group B parts of the same task; tests.
`code_identity._imported_modules` walks every runtime node of a module body (`src/core/code_identity.py:159-180`, `_runtime_nodes` at `:113-122`), so an import inside `make_plant` is still in the closure (measured by reading the walker). The plant module is therefore frozen with the battery. It must not edit `synthetic.py`, which is already in the closure (section 4.2).
Plant, declared here for the registration:
- A latent signal f per name, AR(1) with tau 20, sd 1.
- Member k is `rho_k f + noise`. The noise is AR(1) at the member's tau class from T2, with a name-level common factor at 0.3 of variance, as in the battery.
- `rho_k` is drawn once from a seeded normal, scaled so the members' summed signal share is fixed. Members are written on their real availability (T17's masks).
- The target is `plant_coef * f + the null target`, on the real target mask. The null target carries the battery's common factor (R10).
The effect is prereg 9's: the planted rank IC of the combined forecast at horizon 5. The combined forecast is the oracle combination: weights from the plant's own `rho` and the members' known covariance (signal plus AR noise plus the common factor), so no fit and no in-sample bias. It is accumulated member by member into one `[n, m]` array as members are generated, with an absent member entering at its standardized mean (zero), which is the combiner's missing-member rule (prereg 10, question 2). Its rank IC against the h = 5 target, averaged over rows with at least the coverage floor, is the effect. This replaces `combo_rank_ic` for this plant, because that function needs the stack and keeps complete cases only. Calibration bisects `plant_coef` on this effect with common random numbers, as `calibrate_plant` does.
Draws are keyed by (replicate seed, member, session row) through a counter-based generator (`np.random.Philox` keyed per member, advanced per row), so neither block size nor worker count moves a draw.
Seed rule (pre-registered, `synthetic_members.SEED_RANGE` = 2^32): a run seeded s gives power replicate r the seed s + r and calibration replicate i the seed s + 2^32 + i, both counts below 2^32, so calibration and the power replicates never share a draw. In the member plant's run the two bases differ: `run_book` passes `power.seed` to `estimate_power` (replicates) and `runner._member_power_problem` passes `power.calibration_seed` to `calibrate` (calibration), so s is `power.seed` for the replicates and `power.calibration_seed` for calibration. `replicate_seeds` and `calibration_seeds` form every seed and refuse a count outside the range; `power.estimate_power` and `calibrate` call them.
The replicate runs T4's walker over a generating `RowSource` and scores with `persistent_book_timing`, the same statistic as the test. `PowerProblem` carries memmap paths, not arrays, so `pool.submit` pickles only paths.
Tests:
- Draws are bit-identical across block sizes.
- Members are independent of the target at `plant_coef` 0, with |corr| below 0.02 as in plan 1.
- The streamed oracle effect equals a direct in-memory computation on a small panel.
- Calibration converges on a fixture.
- A replicate at planted IC 0 rejects at about nominal over 200 seeds. This is a sanity check, not a certificate.
Keys: the battery code key moves once (new module in the closure, before any pass exists). Nothing else.

### Group B: outside both fingerprints (still before the battery: one head)

**T6. `CombinerSpec` gains `ridge_multi`.**
Files: `spec.py`, `tests/unit/research/test_spec*.py`.
Add `ridge_multi` to the `kind` Literal. Add `lambda_grid: tuple[float, ...] | None`, `inner_blocks: int | None` and `min_obs_fraction: float | None`, all three appended to `_OPTIONAL_COMBINER_FIELDS`. The validator says a `ridge_multi` takes `window_sessions`, `refit_sessions`, `lambda_grid`, `inner_blocks`, `min_obs_fraction`, `min_members` and `refit_anchor`, and no `penalty`, `min_obs` or signs.
Tests: every committed spec under `research/specs/` keeps its recorded hash, enumerated by a glob and not a list. The validator refuses each missing or foreign field.
Keys: none expected (`spec.py` is opaque to `battery_code_key` except `resolve_member`, `_check_member_path` and `MEMBER_PREFIX`, which T6 does not touch).

**T7. Runner admission for `ridge_multi`.**
Files: `runner.py` (`_COMBINER_KINDS`, `_combiner_features`, a new `_ridge_multi_settings`, `_combiner`, `_check_input_members`, `_check_supported_subset`, `_check_spec_tree`, `run_book`'s admission order, `static_gate`), and `tests/unit/research/test_runner*.py`. Do not touch `compute_residuals`, `_s1_input`, `FACTOR_SPECS` (certified), any name in `RUNNER_STATISTIC_FUNCTIONS`, or `member_memory.py` (in the closure).
Rules:
- `_combiner_features` returns `()` for `ridge_multi`. `min_members` and `refit_anchor` are part of the certified configuration (T3), not optional cells.
- The refit anchor stays a requirement. A `ridge_multi` book with no `refit_anchor`, or one other than the certified date, is refused before the ledger by the settings comparison below. The review asked to restore a `refit_anchor` cell; this plan binds the value instead (section 8, disagreements).
- `_combiner` builds `MultiInputRidgeSpec(window_rows, refit_rows, embargo=fwd_span(h), lambda_grid, inner_blocks, min_obs_fraction, min_members, refit_anchor)`.
- For a `ridge_multi` book, `_check_input_members` keeps the column, pin, control and signal checks. It replaces `_admit` and `admit_book` with one check against the certificate: the member names equal the member-set file, every member route is tf 1d, `max_age_rows` 1 and unsmoothed, and every member's memory is at most the certified maximum.
- `run_book` runs `preflight_member_memory` before admission for this kind. It then builds `_ridge_multi_settings` from those memories in exactly the `ridge_multi_config` shape: `members`, `max_member_memory` and `memory_sessions` (from `book_memory`), plus the ten settings (window, refit, lambda grid as a list, inner blocks, min_obs_fraction, min_members, vol window, coverage floor, refit anchor as an ISO date, warmup). Admission compares it to the certificate. After S0 the memories from the manifest are recomputed and must equal the preflight ones, or the run fails loudly.
- `static_gate` for this family goes through `battery_pass.require` and the T3 gate.
- `e17_persistent` is allowed on a book only when `kind == "ridge_multi"`.
Tests: one refusal per rule, including a missing anchor and a different anchor; a matching synthetic book is admitted against a fixture certificate written through a JSON round trip; plain `ridge` and `equal_weight` books keep their refusals.
Keys: none expected. A run of the keys script proves it, since `run_book` is not in the hashed list.

**T8. S8 on the certified statistic, and the select_books reproduction.**
Files: `runner.py` (`run_book`), tests.
A `ridge_multi` book scores with `persistent_book_timing(..., overlap_sessions=h - 1, row_session_dates=...)`. Its `AttemptSeries.from_timing` carries the influence series and `(h - 1, persistence_lags)`. The record's `decision` gains `statistic`, `overlap_lags` and `persistence_lags`, as the family path writes them (`runner.py:1784-1791`). `ctx.contribution` must be None, or the run is refused before the ledger (G11). The shift diagnostic stays on `booked.combined`.
Tests: on a synthetic book, the runner's t and p equal the battery's `book_ridge` arm called directly on the same arrays. The series carries its lags. New: `select_books`' path re-testing the stored book series (the influence series at the recorded lags through `stepm_persistent`'s studentization, single-hypothesis) reproduces the record's t to floating tolerance, so the counted read tests the same statistic the record reports.
Keys: none expected.

**T9. Streamed S2 and S3: the member store.**
Files: new `research/member_store.py` (planned), `runner.py` (`run_book` calls it for `ridge_multi`), tests.
For each member in spec order:
- Call `compute_members` on a one-member `spec.model_copy` (the certified path, unchanged), then apply the membership mask as today.
- Run that member's S3 guards (`guards.integrity` and `_guard_input_member`). `guards.py` is in the closure and is not edited.
- Write the member as a float32 plane, then evict its entry from the runner's `sources.cache` dict (a runner-side pop; `runner.py` is hashed by name only and `member_index` is not a hashed name).
Then transpose the planes into row slabs `[rows, m, K]` (one memmap) and write a bit-packed availability file (1.8 GB at 199, derived) for the record's coverage. Then delete the planes. The `RowSource` over the slabs feeds T4. Present counts per cell (`member_coverage`) accumulate during the transpose. S1 and the panel stay as today.
Disk: about 57 GB of planes plus 57 GB of slabs at 199, peak about 114 GB, derived. At 240 it is about 136 GB. Free space on the host is unverified, so check it before the smoke.
Tests: on a small panel, the slab-backed stack equals `np.stack(columns).astype(float32)` bit for bit. The guards see the same arrays. Cache size stays bounded.
Keys: none expected.

**T10. `run_book` on the store.**
Files: `runner.py`, tests.
S7 and S8 read the `RowSource`, never an ndarray stack. `stack_present` comes from T9's counts. The memory budget is asserted at start: the estimated peak (risk 2's terms: per-row and prefix moments, the rolling buffer, the inner-CV temporaries and the `[n, m]` float64 arrays) is checked against `MemAvailable`. The run refuses loudly before the ledger if the estimate exceeds the APR floor. A new key, `infra.run_guarded.mem_floor_gib.book_run`, is seeded in the next free migration at landing.
Tests: a synthetic `run_book` gives bit-identical results with the in-memory and the store source. The estimate is within 20 percent of tracemalloc's peak on a mid-size synthetic shape (as built: each phase's estimate is at least its traced peak and at most 1.5 times it, measured ratios 1.03 to 1.17; the 1.5 margin keeps the test stable across hosts).
As built after review B3, B4 and B7 (2026-12-07): `member_store.book_run_estimate` is the resident arrays plus the largest phase (S2, the power calibration, the power replicates, S8, the diagnostics, the shift diagnostic's covariance plan), with S0 counted alone. The walker term counts the prefix moments, the combined plane, the ring, a block read and the inner cross-validation's four float64 copies of its held-out block; the power phase is one replicate in process at one worker and, past one, each worker's replicate plus its process baseline (the parent's RSS). `tests/unit/research/test_book_run_memory.py` holds each phase within [1.0, 1.5] of its tracemalloc peak at a reduced shape (measured: walker 1.03, timing 1.05, excess 1.17, replicate 1.04, calibration 1.06); S2 and the shift plan are code reads. The pre-ledger shape is an upper bound: n at most S0's sessions with the members' warmup prefix (the NYSE calendar from the fetch start; S0's grid starts at the first data day), m the columns `total_return` makes on that grid under R20 (`runner._dividend_columns`, scalar only), S0 sized on the universe it reads. After S0 a real run checks that the panel is within that bound (a broken bound fails loudly) instead of reading memory again; a real ridge_multi run refuses a given snapshot before the ledger, whose shape the bound does not cover. The runner restates `total_return`'s segment rule (`_total_return_columns`, pinned to `total_return`'s count by test) because `dividends.py` is in the ic_measure job closures; folding it back into `dividends.py` is a follow-up for the next ic_measure key move. S0 counted; refuses at full shape until T9b streams S0 (lead ruling 2026-12-07). At full shape (n at most 6,694, m 16,543, K 240; measured inputs, derived estimate) the T10 phases other than the shift plan come to 24.0 GiB at one worker and 41.5 GiB at two, so the book run has its own worker key `infra.research_runner.workers.book_run` (1) and the floor 28 GiB (migration 662). Two terms refuse the run before the ledger: S0 (about 780 GiB at the one-row-per-cell bound over 12,857 names) until T9b, and the shift diagnostic's plan (`evaluate` builds `portfolio.plan_covariance` whatever the construction, keeping one inverse covariance per refit position: 307 positions, about 637 GiB at the bound of every name kept), until the shift diagnostic stops building a plan R1 never reads (an `evaluate` change in the battery closure, so before the battery head) or the plan is sized on its kept names.

**T12. The spec generator.**
Files: new `scripts/research/` generator, `generate_combined_feature_spec.py` (planned), and its test. Outputs `research/specs/combined_features_h5.yaml` (family) and `research/specs/combined_features_book_h5.yaml` (book).
It reads the member-set file, the provenance config projection hash and T18's frozen effect, and writes members in sorted column order (the stack's column order, so the order is deterministic). The book carries the prereg settings: combiner `ridge_multi` (252, 21, grid 0.1 to 100, 5 blocks, 0.08, 100, anchor 2004-01-02), R1, coverage 20, vol 60 at 0.5 finite, warmup 252, `scoring.timing_statistic` `e17_persistent`, power at T18's frozen planted IC.
Tests: a second run produces identical bytes. Every member passes `_check_input_column`. `inputs_mismatch` returns `[]` against the file. The book's settings dict equals `ridge_multi_config` through a JSON round trip.
T12's power inputs (B1 fix, 2026-12-08): `power.signal_share` and `power.planted_rank_ic` are read from T18's committed power record (`POWER_RECORD`, parsed by `PowerRecord.from_json`, the one parser the launch check also uses), never typed, and the counted spec carries no marker. The generator refuses a record that names another book, lacks a field, holds a share equal to `SIGNAL_SHARE_SMOKE` or outside (0, 1], or a planted IC off the prereg 9 grid. Without a record it writes only a smoke-only spec (`--smoke-only <planted IC>`; both power lines and the header carry the `SMOKE ONLY (R16)` marker), and it refuses `--smoke-only` when the record exists.

**T13. Smoke and launcher.**
Files: `scripts/ops/ic_sweep_launch.sh` (the `e17-battery` head check and a new mode `book-run`), `tests/unit/test_guarded_run_launch_paths.py`, `tests/unit/test_ic_sweep_launch.py`.
The smoke is synthetic and small, never full shape (lead ruling 2026-12-07): `run_book(mode="synthetic")` through the `book-smoke` mode on the panel `scripts/research/write_book_smoke_panel.py` writes from the generated book spec: one stored-feature array per member (K from the member-set file, which the spec's members must equal), the spec's own session span (5,530 sessions, 2004-01-02 to 2025-12-23, so the anchor, trading start and sub-periods hold unchanged) and 300 synthetic names by default (member arrays about 1.3 GB on disk at K 199 and 1.6 GB at 240, derived), every draw seeded by the smoke bases 6,462,000 and 6,463,000 together; T11's replicates at `--power-replicates 2`. It proves the path end to end and reports peak RSS and wall time at that shape. Nothing real is read, so no look is taken. It runs with the member-set file present (section 4.4). Full-shape memory is T10's estimator (`member_store.book_run_estimate`, the run's refusal before the ledger); the counted run's own peak, logged by the launcher, then sets the `book_run` floor.
`e17-battery` refuses unless: the battery head (`--battery-head <sha>`) has the code tasks (T1 to T13, T4b, T17, T19) as ancestors, the member-set file, both specs and T18's committed power record (the one the book spec cites) are at it, HEAD's `battery_code_key` equals the key computed at the battery head under `battery_pass.sources_at`, and the `CERTIFIED_CODE_MULTI` fingerprint at HEAD equals the one at the battery head. This is R2's check: a closure-editing lane that lands between the head and the launch stops the battery.
`book-run` runs from a frozen worktree at the bind commit (T14), with BLAS pinned to one thread (the three variables exported by the launcher, as `e17-battery` does; section 1, thread pinning), `setsid -f`, a waiter armed in the launching step, workers from an APR key, and the T10 floor. It refuses unless: the bind commit's parent is the certificate's `commit`, or the one approved fix chain on it (ledger 2026-12-24a); `git diff --name-only <certificate commit> HEAD` names only the certificate file, its record copy under `research/certificates/records/` and the pass record under `research/battery_passes/`; the working fingerprint equals the certificate's `code`; `battery_pass.require` passes for the family; and the book's `power.signal_share` equals the value T18's committed power record names (R16: the generator's smoke-only share never reaches a counted run). No new hashing code: every at-commit key goes through `battery_pass.sources_at`.
The launch for the T17 heavy jobs is T13 scope: the `member_masks` stage (`extract_member_masks.py`) and the `s0_grid` stage (`scripts/ops/build_s0_grid.py`) start through a mode of the existing guarded launcher, `host_gate` and then `run_guarded` with `GUARDED_STAGE` set to the stage label each script checks, as `member_set_launch.sh` does for the resolver. It is a mode of the launcher that exists, not a new tool (lead ruling 2026-12-07). Each stage reads its own MemAvailable floor, `infra.run_guarded.mem_floor_gib.member_masks` (8, the extractor streams) and `infra.run_guarded.mem_floor_gib.s0_grid` (16), seeded in migration 662 as [initial_estimate] from a code read of the peak (lead ruling 2026-12-07) and reset from each job's measured peak RSS plus 10 percent.
Acceptance: the smoke completes on the small panel; section 6's full-shape peaks come from T10's estimator before the real run is armed and from the run's logged peak after it.
T13 as built, plan-vs-code findings accepted (lead ruling 2026-12-07; `scripts/ops/book_launch_check.py`):
1. `book-run` also refuses unless the certificate's `commit` is on `origin/main` (`provenance.require_published`).
2. T17's two scripts live in `scripts/ops/` (`extract_member_masks.py`, `build_s0_grid.py`), not `scripts/research/`.
3. "The code tasks are ancestors of the battery head" is checked by file presence: each task's deliverable (`CODE_TASK_FILES`) is committed at the head, and the head is an ancestor of HEAD.
4. T18's committed power record is `research/power_studies/combined_features_book_h5.json`, a JSON object naming the `book` it fixes, the counted `signal_share` and the frozen `planted_rank_ic` (B1 fix, 2026-12-08: the third field added so the planted IC is checked, not typed); T12 and T13 read only those three fields, through `generate_combined_feature_spec.PowerRecord.from_json`. Both `battery-head` (on the book spec and record at the pinned head) and `book-run` (at HEAD) refuse a smoke marker or smoke share, a record that does not parse or names another book, and a share or planted IC other than the record's (`book_launch_check.power_refusals`).
5. `book-run` refuses a share equal to `SIGNAL_SHARE_SMOKE` or a spec line marked `SMOKE ONLY (R16)`, so once T18's record exists the generator (T12) writes its share and planted IC from it without the marker.
6. T18 settles on exactly 0.5 (lead ruling R16, 2026-12-15), so the smoke value (`SIGNAL_SHARE_SMOKE`) changed to 0.123, not the check.
7. `battery_pass.require` is carried out as the runner's own gate, `runner.static_gate(family, require_pass=True)`, beside `certificate.fitted_book_refusal` on the working fingerprint; the bind diff admits any pass record under `research/battery_passes/`.

**T17. Presence-only availability masks, before the ledger.**
Files: `scripts/ops/extract_member_masks.py`, its test.
For each member column of the member-set file, read the stored 1d values for the run's universe and session span and write only a bit-packed finite/not-finite mask `[n, m]`. The target mask comes from tradeable-bar presence (`market_data_ohlcv_tradeable`) and the coverage rule, from bar existence only, with no price arithmetic. The script computes no return, target value, IC or correlation; it imports nothing from `panel.forward_returns` or the statistics package, and a test asserts that. Output: one mask file per column plus the target mask, under the scratch store volume, with a manifest of hashes that T18's record cites. Both this extractor and the S0 grid producer (`scripts/ops/build_s0_grid.py`) are heavy jobs on `scripts/ops/heavy_jobs.txt`; each refuses its database read unless `run_guarded` started it, after `host_gate`, with its stage label (`member_masks`, `s0_grid`). The launcher mode that does so is T13 scope (a mode of the existing guarded launcher, not a new tool; owed before the mask run). The member read decides finiteness in SQL and returns (symbol, bar_ts) only; a row off the grid refuses; the target mask is an upper bound (open finiteness and S0's label_inputs and quarantine exclusions are not applied), as its manifest says.
S0's availability, not stored presence (group B review finding B2, measured on 2012-06-01: 3,666 names with a stored row, 3,171 members, 2,914 both). Each member mask is, bit for bit, S0's availability of that column: finite stored value AND past S0's warmup (`feature_inputs.warmup_mask` over `column_memory_bars`, counted from each name's first stored row, a NULL value included) AND a point-in-time member (`membership.member_mask`); the target mask is membership-gated too, as `compute_residuals` gates the target. The grid producer computes the membership mask (`snapshot.membership_inputs`, the call `runner._universe` makes; arguments `--universe`, `--universe-exclusion`) and each column's memory (`snapshot.source_configs` over S0's fetch span, under the member-set file's `config_projection_hash`; argument `--member-set`) and writes them into the grid with the membership vintage, which the extractor's manifest copies (`s0`). S0's warmup prefix is derived, not typed: `warmup_prefix_sessions` over the member-set file's memories (the values `runner._warmup_prefix` takes the largest of, R14 and R18); it sets the fetch start and so which stored rows the warmup counts. The `s0` block records the universe, start, end_exclusive and prefix the grid was built on; the generated family spec's panel must match them (the spec is generated from the grid, so the producer cannot read it). A test pins the equality against `snapshot._feature_rows_to_grid` on a synthetic fixture. Not applied, because they act after S0: S2's one-row `max_age_rows` carry (`align.align_index`, which only adds availability) and the centred rank's row coverage floor.
TODO (window rebase, R19): the masks and the grid must be rebuilt on R19's code. R19 changes S0's warmup to a per-symbol floor on main; this branch's extractor calls this branch's `warmup_mask`, so a mask set built before the rebase is S0's availability only for the pre-R19 rule. Rebuild the grid and the masks after the rebase, rerun the equality test, and cite the rebuilt manifest in T18's record.
Recommended ruling on looks (the lead rules; no owner decision is needed under the evidence framework): reading availability masks is not a look. A look is a read that joins stored feature values to a return, target, IC or rank correlation (prereg 11, bullet 1, which already names masks as the only real arrays the power study reads). The masks carry presence only, and what they decide (the frozen planted IC) is chosen by synthetic power at a fixed grid, not by any value on this data. The registration discloses the read, the manifest and the extractor's commit.

**T18. The prereg 9 power study (a run, no code).**
Runs T11's plant with T4b's walker on T17's masks at planted IC 0.005, 0.01 and 0.02, with the replicate count prereg 9 sets. Seeds follow T11's seed rule: the calibration replicates sit in the range disjoint from the power replicates'. The spec freezes the smallest with power at least 0.8; T12 writes it into the book spec. If none reaches 0.8, the study's numbers go to the lead before anything else, because the book design changes (members, horizon or the effect grid) and a battery run on the old design would be void.
It runs before the battery commit. The planted IC lives in the book spec, and `battery_input_hash` covers only the family spec (`battery_pass.py:113-142`), so a different outcome would not stale a pass. The order is set by the failure outcome, not by hashing: that outcome changes the book.
Sizing: 20 to 60 core-hours (prereg 7), but at about 15 GB a process (risk 2) only three workers fit, so about 7 to 20 h wall (derived). It is a heavy job: one at a time, detached, with its waiter, and BLAS pinned to one thread (section 1, thread pinning).
Seeds of the study spec: `power.seed` 6,452,000 (replicates 6,452,000 + r and the plant's loadings) and `power.calibration_seed` 6,453,000 (calibration replicate i draws 6,453,000 + 2^32 + i), disjoint from the counted run's 6,442,000 and 6,443,000 bases and from both power replicate ranges. Lead ruling 2026-12-07: the study drawing different loadings (base 6,452,000) from the counted run (6,442,000) is accepted. Power is a property of the design (member count, availability, horizon, effect size, combiner), not of one loadings draw, so the study does not reuse the counted run's draw.

**T19. Prereg 8 diagnostics plumbing.**
Files: `runner.py` (`run_book`), a new `research/book_diagnostics.py` (planned), tests.
From T4's sinks, the record's diagnostics block carries: the lambda chosen at every refit; the per-refit weight vectors' sign agreement across consecutive folds per member, and the share of members whose sign never flips; member coverage per cell from T9's counts; turnover. The contribution by feature origin is computed in process from `fold_moments_out`: for each origin group, refit each fold on the moments with that group's rows and columns removed at the fold's chosen lambda, predict through the `RowSource` once more, and record the resulting `D_s` mean difference. Each group's forecast is built row block by row block and reduced to its `D_s` contribution as it goes; no `[n, m]` forecast plane is kept per group (nine float64 planes would add about 5 GB to risk 2's 15 GB, derived). As built: `book_diagnostics.py`, and `run_book` calls it after S8 on S8's own walk (the sinks ride a copy of the stored combiner, so the power replicates' folds never enter); every group's forecast comes from one pass over the store, and the record carries `diagnostics` with `s8_mean`, S8's own mean D_s, beside the rebuilt `full_mean` (they agree to rounding, a live check on the excess plane; the smoke test asserts it). T10's estimator counts this stage as its own phase (`diagnostics`): it runs after the power replicates are freed and holds the booked planes, `timing_excess`'s transient peak of about 5.1 `[n, m]` float64 planes (measured with tracemalloc at two shapes; about 3.4 GiB at n 6,694 and m 12,857, not the 0.57 GB of one output plane this text first gave; review N7) and a row block per group. The smoke exercises it. These are diagnostics, never tests, and they write no `research_run` row (G11).
Tests: on a synthetic book the lambdas and weights equal the walker's sinks; leave-one-origin-out with a single group equals the full forecast with that group's members absent; no ledger call is made.
Keys: none expected.

**Group B sizing notes (stack review, 2026-12-07; derived, not measured).** These bind the Group B parts of T11 (`power.py`, `runner._power_problem`), T10 and T18 at full size (n 5,530, m 12,857, K 240):
- The member availability mask `[n, m, K]` that `MemberRows` reads is 5,530 x 12,857 x 240 bytes, about 17.1 GB as bool. It is never an in-memory array: the power path opens it as a read-only memmap built from T17's bit-packed files, and `PowerProblem` passes its path (T11).
- `synthetic_members.calibrate` keeps every calibration replicate in memory for common random numbers: per replicate three float64 `[n, m]` planes (combined forecast, signal, null target) plus the bool `valid` plane, about 1.8 GB. `n_panels` replicates cost about 1.8 GB each on top of the mask's resident pages, so T10's memory estimate counts them and T18's worker count follows from it.
- `row_normals` derived its Philox key with one SHA-256 per call, that is per row and per stream. The key is cached per (seed, stream) instead (`synthetic_members._key`, landed with R10's commit, before the battery); the draws do not change, since the key is a pure function of (seed, stream).

### Group C: after the battery (no code)

**T14. Bind, on a branch off the battery commit.**
Create `wip/442-bind` from the battery commit (the certificate's `commit`), never from main's tip, which will have moved. On it: `certify_fitted_books.py <record> --kind ridge_multi`, then `battery_pass.make_record` for the family `combined_features` with the record, in one commit holding only the certificate, the record copy and the pass record. An independent review, then CI on that branch. The branch merges into main after T16.

**T15. Registration.**
The lead files the ledger entry (prereg 12) with these amendments:
- The member rule (T1).
- The tau map's 328 to 504 band (T2).
- The admission rule: the certificate replaces per-member routes (T7).
- One record binds both the certificate and the pass (T3, T14).
- The inner-CV purge (R1, T4b).
- No contribution subset refits; origin contribution from fold moments (T8, T19).
- The power plant, its effect definition and the frozen planted IC (T11, T18), with the mask read disclosed (T17).
- The member count and L as resolved.
The owner confirms it in the lead's session. Nothing real is read before this entry beyond T17's masks (ledger 2026-12-04b).

**T16. The real run.**
One launch through `book-run` at the bind commit. Read once. The series joins vintage_1. Not selected is recorded as such.

**T16b. The member-only segment table (ledger 2026-12-25f and 25h, lead ruling 2026-12-25).**
No bar, dividend or feature write may happen from the counted run's S0 until the replay has exited; a write in that window ends the replay in a refusal, which is final. Before the counted run, stop these timers and keep them stopped until the launcher logs `ic_sweep segment-replay exit=` (the replay's own output is silent, so its S0 cannot be seen): `indicagent-alpaca-nightly`, `indicagent-bar-derivation-daily`, `indicagent-bar-derivation-grid`, `indicagent-massive-nightly`, `indicagent-dividend-event-writer-yahoo`, `indicagent-bar-reconciliation-audit`. Check that none of their services is still running, and start no write by hand. All are persistent: a missed run starts when its timer is started again. The launcher refuses to start a job from 01:00 to 05:00 UTC, so launch the replay before 01:00 UTC or wait until 05:00.
Right after the read, one replay from a worktree at the bind commit, which holds `scripts/research/replay_segment_table.py` and `scripts/research/segment_member_only.py` as on origin/main (so neither file changes on main between the bind and the replay). If the bind commit lacks one, the worktree is one commit on it that adds only what is missing:
`setsid -f bash scripts/ops/ic_sweep_launch.sh segment-replay <replay_worktree> - <book_spec> <work_dir> --run-id <research_run id>`
The launcher's output file holds only the table or the refusal. A crash before the comparison records nothing and may be run again. A refusal is final only if `logs/research/segment_replay_<research_run id>.txt` exists in the main checkout.

Count: 20 tasks. 16 are code (T1 to T13, T4b, T17, T19), one is a synthetic run (T18), three are after the battery (T14 to T16).

## 4. The certified-segment boundary

### 4.1 Fingerprint one: `certificate.CERTIFIED_CODE_MULTI`

Measured on dc55797dc by importing `certificate.CERTIFIED_CODE_MULTI` and grouping its entries: 57 entries, 10 whole files (one of them optional) and named segments in 14 files.

Whole files:

- `combiner_multi.py`
- `null_battery_combined_features.py`
- `null_battery_persistent.py`
- `null_battery_daily_residual.py`
- `null_panels.py`
- `static_sizes.py`
- `factors.py`
- `transforms.py`
- `null_battery.py`
- the member-set file (optional: fingerprinted as `absent` until the resolver writes it)

Named segments, 14 files:

- **combiner.py:** `EqualWeight`, `RidgeSpec`, `refit_positions`, `_EXCHANGE`, `exchange_sessions`, `anchored_refit_positions`, `SignFold`, `_refit_grid`, `_row_correlation`, `in_fold_signs`, `_prefix_moments`, `_row_moments_kernel`, `walk_forward_ridge`, `_subset_forecast`
- **horizon.py:** `REACH_CUTOFF`, `_read_only`, `HorizonRule`
- **timing.py:** `MIN_HISTORY_SESSIONS`, `e17_memory`, `timing_series`, `timing_test`, `timing_influence`
- **timing_persistence.py:** `persistent_book_timing`, `persistent_timing_test`
- **book.py:** `BookMemory`, `book_memory`, `book_memory_rows`
- **panel.py:** `fwd_span`, `forward_returns`, `bar_returns`
- **portfolio.py:** `_check_r1_args`, `_rank_vol_neutral_rows`, `rank_vol_neutral_weights`, `average_ranks`, `trailing_vol`
- **construction.py:** `RankVolNeutral`
- **families/features.py:** `centred`
- **families/common.py:** `centred_rank`
- **runner.py:** `compute_residuals`, `_s1_input`, `FACTOR_SPECS`
- **statistics/hac.py:** `newey_west_lag`, `hac_mean_test`, `hac_total_test`
- **statistics/hac_persistence.py:** `weight_persistence_lags`, `persistent_total_test`
- **statistics/correlation.py:** `pairwise_corr`

The tuple itself and `ridge_multi_config` live in `certificate.py`. Changing either changes what the certificate compares, so `certificate.py` freezes with the battery too.

### 4.2 Fingerprint two: the family pass (measured closure)

`battery_pass.battery_code_key(battery, family_module)` (`battery_pass.py:174-187`) hashes the import closure of the battery module, the family module and `EXTRA_ENTRIES` (`transforms`, `factors`, `membership`, `align`, `smoothing`), with `runner`, `snapshot`, `spec` and `battery_pass` opaque (included by name, not walked). It adds `function_key` segments: runner `compute_residuals`, `_s1_input`, `compute_members`, `_member_fn`, `member_input`, `_vol` and the assignment `FACTOR_SPECS`; snapshot `session_dates`; spec `resolve_member`, `_check_member_path` and the assignment `MEMBER_PREFIX`.

How it was measured, on dc55797dc with the repo's venv:

```
code_identity.import_closure(
    ["src.intelligence.research.null_battery_combined_features",
     "src.intelligence.research.families.features", *battery_pass.EXTRA_ENTRIES],
    io_boundary=battery_pass.OPAQUE)
```

`families.features` stands in for T5's module, which does not exist yet; T5 imports it, so the real closure is this list plus `families.combined_features` and T11's `synthetic_members` (T5's test re-measures it). The walker follows imports anywhere in a module body, function bodies included (`code_identity.py:159-180`).

Result: 72 entries. 14 are package `__init__` files (`src`, `src.core`, `src.intelligence`, and the `bars`, `ensemble`, `features`, `features.contract`, `features.kernels`, `features.research_kernels`, `portfolio`, `research`, `research.families`, `statistics`, `utils` packages). 2 are opaque by name (`research.runner`, `research.spec`). 56 are hashed modules:

- core: `bar_normalizer`, `market_calendar`
- intelligence: `bars.sessions`, `bars.sources`, `bars.vendor_kind`, `ensemble.covariance`, `ensemble.shrinkage`, `ensemble.weights`, `features.contract.derived_inputs`, `features.contract.registry`, `features.kernels._primitives`, `features.kernels._windowed`, `features.research_kernels.rolling`, `portfolio.weighting`, `utils.core`
- research: `align`, `book`, `clock`, `combiner`, `combiner_multi`, `construction`, `evaluate`, `factors`, `families.common`, `families.daily_residual`, `families.features`, `families.intraday_periodicity`, `guards`, `horizon`, `kernel_source`, `legs`, `member_memory`, `membership`, `null_battery`, `null_battery_combined_features`, `null_battery_daily_residual`, `null_battery_persistent`, `null_battery_persistent_adjusted`, `null_battery_persistent_h5`, `null_panels`, `panel`, `portfolio`, `signals`, `smoothing`, `static_sizes`, `store`, `synthetic`, `timing`, `timing_persistence`, `transforms`
- statistics: `bootstrap`, `correlation`, `hac`, `hac_persistence`, `ic_math`, `panel_null`

Consequences for the tasks:

- T11 must not edit `synthetic.py`, and its own module is frozen (it enters through T5).
- T9 must not edit `guards.py` or `bars/sources.py`.
- T7 must not edit `member_memory.py`. `preflight_member_memory` itself lives in `runner.py` (`:243`) and is not a hashed name.
- An edit to any runner function above, or to an extra entry, stales every other family's stored pass as well. Plan 2 does not edit them.
- The feature contract and kernels (`registry.py`, `_primitives.py`, `_windowed.py`, `rolling.py`) are in the closure. Feature-builder lanes that edit them move the key (4.5).

### 4.3 What plan 2 may touch after the battery

Only these, and only for a defect:

- `runner.py` outside the certified and hashed names above: admission, `run_book` plumbing, power dispatch, diagnostics plumbing.
- `spec.py` outside `resolve_member`, `_check_member_path` and `MEMBER_PREFIX`.
- `power.py`.
- The member store, the diagnostics module, the mask extractor, the generator script.
- The launcher.
- Tests.

Everything in 4.1 and 4.2, including the family module and the member plant, is frozen from the battery's commit until a new battery runs.

### 4.4 Order that runs the battery once

1. The 723 window lands its batch (section 7). The about 40 new columns are stored and registered, not merely landed.
2. The closure-editing lanes land: todo 44 group 3 follow-ups, the 12-column follow-ups, and plan 3's reach standard if the lead registers the book under it (prereg 10, question 1). The reach standard touches `horizon.REACH_CUTOFF` (certified), `kernels/_primitives.WILDER_MEMORY_E_FOLDS` and `registry.feature_memory_bars` (both in the closure), and it changes every member memory, hence the member set and the tau classes. So it is on the critical path before step 3.
3. In the plan 2 batch worktree, on that head, in this order:
   1. The resolver writes the member-set file (T1), committed into the batch. Its stored-row probe scans the feature table once per column, so it runs in the heavy slot through `scripts/ops/member_set_launch.sh <batch_worktree> <capture.json>` (host_gate, then run_guarded; `heavy_jobs.txt` lists it), and the resolver refuses its database reads outside that launcher. The capture file is `capture_member_memory.py`'s output on the landed registry, taken with `--config-projection-hash` set to the stored 1d batches' projection (R18; its one database read is the provenance SELECT, run after the 723 window stores its columns).
   2. An independent review of the code stack (T1 to T13, T4b, T17, T19), with fixes iterated until it finds nothing material.
   3. The T13 smoke with the file present, at the small synthetic shape (lead ruling 2026-12-07).
   4. T17 extracts the masks.
   5. T18 runs the power study at the worker count T10's estimator gives at full shape, and its record is committed.
   6. The generator writes both specs (T12) with T18's frozen effect, committed.
   7. The full suite at `-n 4` by exit code on the final batch head.
4. The batch lands. The landed head is the battery head.

The resolver comes first because `active_member_set()` changes behaviour once the file exists (cells, `certified_inputs`, `inputs_mismatch`), so the review, the suite and the smoke must all run with it. The review and the smoke come before T18 because a review finding in T4b, T11 or T17 would void a 7 to 20 h study, and the study's worker count comes from T10's estimator at full shape (the smoke runs small; lead ruling 2026-12-07).
5. Todo 669 Parts A, B and C, and the counted all-timeframe answer, as plan 1 already requires.
6. The battery through `e17-battery --battery-head <sha>`: smoke 1 and smoke 3 from the task 5 drafts on their own seed bases, then the declared run.
7. T14 (bind branch off the battery commit), T15, T16.

### 4.5 Closure overlaps, measured

`ic_measure` job closures (R2). Measured on dc55797dc with `services.ic_measure.job_code_modules` over all three jobs: 78 modules. The research and statistics modules among them are `align`, `clock`, `data_quality`, `dividends`, `evaluate`, `feature_inputs`, `guards`, `kernel_source`, `membership`, `panel`, `portfolio`, `signals`, `snapshot`, `store`, `statistics.bootstrap`, `feature_coverage`, `ic_bootstrap_jit`, `ic_math`, `panel_null`. No plan 2 file is among them (`runner.py`, `spec.py`, `combiner_multi.py`, `null_battery_combined_features.py`, `certificate.py`, `power.py` and the new modules). Re-measure on the post-window head before the batch lands.

Lanes that edit the battery closure. Measured by intersecting each branch's diff from its merge base with origin/main against 4.1 and 4.2:

| Branch | Files changed | In the closure or certified |
|---|---|---|
| `wip/44-group3` | 54 | `registry.py`, `_primitives.py`, `_windowed.py`, `research_kernels/rolling.py` |
| `wip/44-group2` | 34 | the same four |
| `wip/12col-bc-fixes` | 22 | `registry.py`, `_primitives.py` |
| `wip/12col-builder-passthrough` | 7 | `registry.py` |
| plan 3 reach standard | no branch yet | `horizon.py` (`REACH_CUTOFF`), `_primitives.py`, `registry.py` (from prereg 10, unverified until a branch exists) |

These all land in or after the 723 window, so the battery key will move during the window; that is why the battery head is set after them. Any follow-up commit to these files is ordered before the battery head, and T13's head check refuses a launch if one slips in after.

## 5. Risks, ranked

1. **The battery runs on a head plan 2 or a closure lane later edits.** This is the costliest failure: 208 core-hours or more. Mitigation: section 4.4's order, the 4.3 list, and T13's head check (the code tasks ancestors of the head, member-set file, specs and T18's record committed, `battery_code_key` and the certified fingerprint unchanged since the head).
2. **Memory, which scales with K squared.** Per process at n = 5,530, m = 12,857, after T4 (derived from the code at dc55797dc, unmeasured):
   - Moments: the kernel's per-row arrays and their `cumsum` copies are both live (`combiner_multi.py:89-90`). The two pair arrays are `(n + 1) x K(K + 1)/2 x 8` bytes each: 0.88 GB at 199 and 1.28 GB at 240. Kernel output plus prefix is 3.5 GB at 199 and 5.1 GB at 240.
   - The rolling buffer is 279 x 12,857 x K x 4 bytes: 2.9 GB at 199 and 3.4 GB at 240.
   - The inner CV holds three float64 copies of a held-out block of about 50 rows (`x`, the standardizing temporary and `z`, `:259-260`): 3.1 GB at 199 and 3.7 GB at 240.
   - About six `[n, m]` float64 arrays (target, vol, combined forecast, weights and masks): 3.4 GB.
   - Total: about 13 GB a process at 199 and about 15 GB at 240. Three workers come to about 45 GB and four to about 60 GB on a 64 GB host with the DIMM watchdog, so the power study and the real run's replicates run at three. Prereg 7's 3 GB a worker is about five times low, which moves T18's wall time onto the critical path (7 to 20 h).
   - The battery's 5.0 GB a worker was measured at 199 on the pre-T4 code with 600-name cells. The battery's own cost scales too: roughly 208 x (240/199)^2, about 300 core-hours, if the moments kernel dominates (derived, unmeasured).
   - Mitigation: T10's estimator and budget refusal at full shape before anything is armed, worker counts set from it, and the counted run's logged peak; the T13 smoke runs small (lead ruling 2026-12-07).
3. **Determinism under streaming.** Summation order across blocks is the trap: `carry + cumsum(block)` is not `cumsum` of the whole. Others are worker-dependent draws and the order of members and names.
   - T4's carry-prepended prefix, with tests across block sizes 1 to n.
   - T4b's goldens and its width-0 equality with T4.
   - T11's counter-based draws keyed by row.
   - T12's sorted member order.
   - One BLAS thread in the solves.
   - `repro_frozen` is vacuous until 746, so the T4 goldens captured before the edit are the proof.
4. **Look counting and charged refusals.**
   - Anything on real data past S1 before the ledger entry is a look. The T13 smoke is synthetic by construction, and its test asserts that `mode == "synthetic"` reads no snapshot. T17 reads presence only, under the lead's ruling.
   - Contribution subset refits write `research_run` rows, so they are off (T8).
   - Not every refusal can precede the ledger. The static precondition needs the analysis panel, so it runs after `start_runs` on both paths (`runner.py:1684` after `:1639` for a family, `:2116` after `:2076` for a book) and is charged. That is why T3's gate must carry the market-mean stress: without it the counted run is a charged refusal. Every refusal T7 adds runs before `start_runs`.
5. **Admission semantics change (T7).** Dropping per-member route certificates for this kind rests on the ridge_multi cells standing for the composition. The cells model members with tau 200 or less and L from the longest memory. Stored members with longer true persistence are covered only through L. This goes into the ledger amendment and an opus review. It is not a silent edit.
6. **The member rule drifts with the 723 window or the reach standard.** If the new columns are not stored, or the memories change after the resolver runs, the battery binds a set the run cannot meet and the whole battery reruns. Mitigation: 4.4 steps 1 and 2, plus the resolver refusing a column with no stored 1d rows (a T1 test).
7. **Disk.** Planes plus slabs come to about 136 GB at 240, plus T17's masks (derived). Free space on the host is unverified. Mitigation: check before T13. Planes can be written and deleted per member group if space is short.
8. **S0 load time.** The 1d IC measure took 5 h 9 min (prereg 7, measured). The run's S0 over about 240 columns is unmeasured. It does not block anything, but it sets the heavy-slot window.

## 6. Measurements owed (filled before the real run is armed)

| Quantity | Value | Source |
|---|---|---|
| K resolved | | T1 |
| Frozen planted IC and its power | | T18 |
| Peak RSS, S7 at full shape | | T10 estimate; the run's logged peak |
| Peak RSS, one power replicate | | T10 estimate |
| Wall time, S7 | | T13 smoke at its small shape (scaled by names, derived) |
| Wall time, one replicate | | T13 smoke at its small shape (scaled by names, derived) |
| Free disk on the store volume | | T9 |

## 7. Recommendation on sequencing

Build T1 to T13, T4b, T17 and T19 now on `wip/442-plan2-*` branches, Group A first. T4 and T4b are the long pole and the riskiest; T1 to T3 are small. Do not land any of them inside the 723 window (R2).

The 723 window's step 7 merges `origin/wip/442-battery-fixes` at dc55797dc, not `origin/wip/442-ridge-book` at 59c74639e (R3). dc55797dc descends from 59c74639e, so it carries everything step 7 expected plus the battery fixes (the `e17-battery` launcher mode, migration 661, the registry member set, the certificate binding member count and L, the per-cell battery driver). Measured with `git merge-tree` on 2026-12-07: against `origin/wip/723-sim3` and against origin/main, the only conflict is in `.planning/todos/deferred/442-attempt1-single-family-and-pod-books-e17-memory-rule.md`; keep both sides. It adds migration 661, and no branch adds a 660, so landing it after the window's 659 leaves a gap the live-catalog gate refuses: renumber it to the next free number at the landing. Its expected keys at step 7 are unchanged from the step before (predicted, not measured: the branch touches no module in the rebuild or ic_measure closures).

After the window lands and its columns are stored, and after the closure lanes of 4.4 step 2, work through 4.4 step 3 in the batch worktree (resolve, review, smoke, masks, power study, specs, suite) and land the batch as one. That head is the battery head. Do not run the battery before the scope-all stage's compute and the counted all-timeframe answer: it is a 200 to 300 core-hour heavy job and would contend for the slot (derived). Do not start it on the plan 1 head "to save time": every Group A task voids it, and G3 and G4 show today's head cannot be bound to any real book.

Critical path: the 723 window (columns stored) -> closure lanes and plan 3's reach standard -> T1 -> T2 and T3 -> T4 -> T4b -> T5 and T11 -> resolve -> stack review -> T13 smoke -> T17 masks -> T18 power study (7 to 20 h at three workers, derived) -> generate specs -> full suite -> land (battery head) -> 669 Parts A to C and the counted answer -> battery (about 25 h at 8 workers at 199; more at 240) -> T14 bind branch -> T15 -> T16. T6 to T10, T12, T13, T17 and T19 build in parallel with T4 and are off the critical path until the batch review.

## 8. Review findings and disagreements

Findings of the 2026-12-07 review, as closed here:

1. Market-mean stress in the gating cells: T3. Verified at `null_battery_daily_residual.py:52, 205, 258` and `static_sizes.py:164-170`; also verified that the combined battery's cells carry no market mean (`null_battery_combined_features.py:122-137, 296-309`).
2. Measured closure: section 4.2 (72 entries, measured), with 4.5's overlaps.
3. `refit_anchor` and `warmup_sessions` bound in `ridge_multi_config`: T3, checked in T7. Disagreement on form: the review asks to restore the `refit_anchor` cell. No such cell exists among the twelve (`null_battery_combined_features.py:164-180`), every cell already runs anchored (`spec_for`, `:188-199`), and listing `refit_anchor` in `_combiner_features` makes `required_cells` (`certificate.py:207-214`) demand `ridge_multi_refit_anchor`, which would refuse every book. Adding a dedicated cell would cost battery hours to certify what every cell already certifies. The anchor is therefore certified by binding its value, and T7 refuses a missing or different anchor before the ledger.
4. Bind on a branch off the battery commit: T14, checked by T13's `book-run`.
5. Power study before the freeze (T17, T18), the mask ruling (T17, lead-ruled), T11 calibrated on the combined-forecast effect, prereg 8 diagnostics plumbing (T4 sinks, T19).
6. The select_books reproduction test (T8); T2's test on the 199 real memories; section 4.4's order swapped (steps 3 and 4, with the reason).
8. The review's text was not available to this revision, so "defect 5" and "defect 6" are read as gap rows G5 and G6 (an interpretation, not a quote). G5 reworded to name what is resident (moments twice, inner-CV temporaries); G6 marked partial (the plant protocol and the cross-fitted effect measure exist; the earlier text called `calibrate_plant` in-sample, which is wrong: `combo_rank_ic` cross-fits on odd and even sessions, `synthetic.py:121-128`); 14 named-segment files (4.1); about 15 GB a process with its terms (risk 2).

## 9. Not verified

- The about 240 member count after the 723 window (from the brief).
- Free disk on the host.
- The S0 load time at 240 columns.
- The real panel's row count once the warmup prefix is included.
- Whether the real panel's net market mean and static size sit under the T3 gate; the static precondition reports it at the run.
- Plan 3's reach-standard file list (no branch yet).
- The memory estimate in risk 2 (derived from the code; T10's estimator states it at full shape and the counted run's logged peak confirms it; the smoke runs small).

## 10. Pinned spec values (accepted, R15)

Accepted as proposed by lead ruling R15 (section 1), 2026-12-07: the four rows for the lead below are ruled as recommended. Proposal for T12, 2026-12-07; the lead rules on the rows marked "ruling", then the registration (G14, T15) freezes them. Every field below is in the spec hash (counted). "DoF" means a value chosen after seeing data would be a researcher degree of freedom, so it is fixed here and never tuned. Precedent first: the recorded specs on main (`research/specs/book_v1.yaml`, `daily_residual_h5_core.yaml`, `family10_volume_shock_h5_core.yaml`, `seasonality_h5.yaml`, which agree on every shared value below), then the prereg draft (`2026-12-06-combined-feature-book-prereg-draft.md`), then the evidence framework.

| Field | Value | Source | DoF |
|---|---|---|---|
| `scoring.session_scoring` | true | all recorded specs, `scoring:` block | yes |
| `scoring.timing_statistic` | `e17_persistent` | T12 text; prereg 4.6 (669's statistic) | yes |
| `scoring.trading_start` | the anchor 2004-01-02 (R17, amending R15's grid row 252: L carries the ridge reach), read from the S0 grid (R12), not typed | prereg 4.4 (anchor, window); `daily_residual_h5_core.yaml` amendment precedent (start at the first row the rule can produce) | yes; ruling |
| `scoring.sub_periods` | three periods splitting [first tested session (`trading_start` + L + 60, `timing_series`'s first, R17), 2025-12-23] at the calendar-year boundaries nearest the thirds; T12 computes and records them, a period without tested sessions refuses | `seasonality_h5.yaml:42` (each period must hold tested sessions); prereg 4.6 (first tested about 2014-08 at today's memory). Reported, never voted on | yes; ruling |
| `scoring.min_shift` | 63 | `book_v1.yaml:33`, every family spec | yes |
| `scoring.bootstrap_mean_block` | 21 | all recorded specs | yes |
| `scoring.bootstrap_reps` | 2000 | all recorded specs | yes |
| `scoring.seed` | 183 | all recorded specs; below every declared base (lowest 260,000) | yes |
| `scoring.warmup_sessions` | 252 | all recorded specs; T12 text | yes |
| `scoring.calibration_refit_sessions` | 21 | all recorded specs (feeds only `evaluate()`'s covariance plan, which R1 ignores) | no effect on R1 |
| `scoring.coverage_fraction` | 0.95 | same | no effect on R1 |
| `scoring.ridge_epsilon_fraction` | 0.10 | same | no effect on R1 |
| `scoring.mv_condition_max` | 1000.0 | same | no effect on R1 |
| `scoring.ic_shrinkage_k` | 100.0 | same | no effect on R1 |
| `guards.seed` | 183 | all recorded specs | yes |
| `guards.n_random` | 4 | all recorded specs | yes |
| `guards.max_rows` | 12 | all recorded specs | yes |
| `guards.s1_probe_sessions` | 330 | all recorded specs (D-25: bounds the S3 cost on the full panel) | yes |
| `costs.bps_low` | 1.0 | `book_v1.yaml` costs block | diagnostic only (prereg: the attempt is gross) |
| `costs.bps_high` | 5.0 | same | diagnostic only |
| `power.planted_rank_ic` | T18's frozen value (smallest of 0.005, 0.01, 0.02 with power at least 0.8) | prereg 9 | fixed by rule |
| `power.participation_ratio` | 60.0 | `book_v1.yaml:58` (D-20, measured 51 to 66 on the universe, a cross-section property) | yes |
| `power.n_common_factors` | 10 | `book_v1.yaml:59` | yes; ruling (below) |
| `power.plant_lags_sessions` | 40 | `book_v1.yaml:60` | yes; ruling (below) |
| `power.replicates` | 100 | `book_v1.yaml:61` (Monte Carlo se 0.05 at power 0.5); prereg 7 cost table | yes |
| `power.seed` | 6,442,000 | new; power replicates 6,442,000 to 6,442,099 (seed + r, `run_book`'s `estimate_power` call) and the member plant's loadings (`MemberPlant.draw` in `combined_features.make_plant`); calibration does not draw from this base (it reads `power.calibration_seed`); no overlap with 4,420,000 to 4,541,000, 9,442,000, 9,472,000 or any base in the task 5 drafts' list (nearest 4,000,000 and 7,000,000) | yes |
| `power.calibration_panels` | 4 | `book_v1.yaml:63` | yes |
| `power.calibration_seed` | 6,443,000 | new; the member plant reads it: `runner._member_power_problem` passes it to `synthetic_members.calibrate`, so calibration replicate i draws 6,443,000 + 2^32 + i (4,301,410,296 to 4,301,410,299 at 4 panels), disjoint from the power range | yes; ruling (below) |
| `power.calibration_tolerance` | 0.0001 | `book_v1.yaml:65` | yes |
| `power.signal_share` | T18's value (0.5, ruled 2026-12-15); the smoke sentinel 0.123 until then, marked in the spec | R16; T11's plant (`MemberPlant.draw`) | fixed by T18 |
| member `input.coverage_floor` | 0.5 | no precedent (feature inputs exist only in tests, at 0.8) | yes; ruling (below) |
| member `declared_memory_rows` | `memory_sessions[column]` | R14, R8 | fixed by rule |

T18's study uses its own `power.seed` base, 6,452,000, for its replicates and loadings. The member plant calibrates from `power.calibration_seed`, not from `power.seed`, so T18's study spec sets its own `calibration_seed`, 6,453,000 (distinct from 6,443,000 and from every replicate range), and its record names it; otherwise its calibration would reuse the counted run's calibration draws.

Rows for the lead:

1. `trading_start` and `sub_periods`: pinned as rules that T12 evaluates on the S0 grid and the member-set L, not as typed dates, because L moves with the member set (R8) and the window's columns. Recommendation: accept; the generator writes the resulting dates into the spec, and the registration cites them. Neither reads a return.
2. `n_common_factors` and `plant_lags_sessions`: carried from `book_v1.yaml`, where they parametrize the daily-residual plant. T11's member plant takes its cross-name structure from R10 (`FACTOR_SD`) and may not read them. Recommendation: pin the `book_v1` values and have T12 assert, from the plant's signature, which fields the member plant reads; an unread field is disclosed as such in the registration, never retuned.
3. `calibration_seed`: the member plant's calibration draws from this field (`runner._member_power_problem` passes `p.calibration_seed` to `synthetic_members.calibrate`, which forms `calibration_seeds`), not from `power.seed`. Recommendation: pin 6,443,000; T12's AST scan lists it among the fields the plant reads.
4. Member `coverage_floor` (the B1h symbol-coverage refusal in `feature_inputs.coverage_from_counts`): no precedent. Recommendation: 0.5, fixed before the presence masks are read. T17's masks (presence, not a look, R4 and R12) check every member against it before the freeze; a member below it is a member-set amendment that goes to the lead, never a lower floor.
