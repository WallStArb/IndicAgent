# Combined-feature book, plan 2: the counted run (todo 442)

Status: PLAN 2026-12-07, not started. It builds on `wip/442-plan2` (from `origin/wip/442-battery-fixes` at dc55797dc) and lands in the 723 re-pin window, before the `ridge_multi` certificate battery runs. Spec: `docs/plans/2026-12-06-combined-feature-book-prereg-draft.md`. Certificate plan (plan 1): `docs/plans/2026-12-06-combined-feature-book-plan.md`. Launcher and ledger drafts: `docs/plans/2026-12-06-442-task5-drafts.md`. No return, target, IC or sweep value was read to write this plan. The sources were the code at dc55797dc, the three documents above, todo 442 and its 2026-12-07 review, todo 723 and the owner rulings of 2026-12-05 and 2026-12-06.

Goal: once the battery passes, the registered book runs once on real data through the runner, with the code the battery certified, inside the host's memory, bit for bit reproducible, and with exactly one series counted.

Labels: **measured** means someone timed or counted it, and the source is named. **derived** means arithmetic from measured or declared numbers. **unverified** means read from a document and not checked against the code or the host.

## 1. The ruling that shapes the plan

Plan 2 lands with the battery's code, before the battery runs. The battery certifies a list of fingerprints (section 4). Any edit to a fingerprinted segment after the battery voids the certificate and the 208 core-hours (measured, task 5 drafts item 6). Most of plan 2 needs edits to those files: the streaming core is in `combiner_multi.py`, and the member set, the static gate, `inputs_mismatch` and the tau classes are in `null_battery_combined_features.py`. So the only order that lets the battery run once is all of plan 2 first, then the battery on the landed head, then the real run on that same head. A fix found after the battery may touch only the files section 4.3 lists as free.

## 2. Gap list

| # | Piece | Exists today | Gap |
|---|---|---|---|
| G1 | Member set with names | `research/certificates/e17_member_set_ridge_multi.json` (absent until resolved) carries only the count and the longest memory. `scripts/research/resolve_combined_member_set.py` writes it from a memory JSON, with controls taken from `concept_registry.is_control`. | Nothing names the members, so the spec generator and the certificate can disagree on which columns are in. The prereg's member rule (4.1, "the 203 columns the 1d sweep recorded on 0380ad27") does not admit the roughly 40 columns the 723 window adds (about 240 after the window, from the brief: unverified). |
| G2 | Null world at the real member mix | `MEMBER_TAU_CLASSES = ((1,17),(5,32),(20,53),(60,23),(200,74))` is hard-coded for the 199 mix. | At about 240 members the cells misstate the new members' persistence. The class histogram must come from the member-set file, through the prereg's memory-to-tau map (section 6). |
| G3 | Static gate for the book | `null_battery_combined_features.static_gate()` returns `StaticGate(__name__, 1, (0.0,), (0.0,))`. | Any real panel with a nonzero static size fails the precondition and is refused. `null_battery_daily_residual.static_gate` uses `static_sizes.gate_from_cells` over the passing cells; this module must do the same. |
| G4 | Family binding | `inputs_mismatch(spec)` returns `str or None`. It reads book-level fields (`window_rows`, `lambda_grid`, `vol_window_sessions`, ...) from whatever it is given. `battery_pass.make_record` passes a FamilySpec and expects a list of strings, like the other batteries. | With today's code every binding fails. The family-level check (names, count, horizon, route, memory) belongs in `inputs_mismatch`. The book-level settings already belong to the certificate (`ridge_multi_config`). |
| G5 | Streaming S7 core | `walk_forward_ridge_multi(stack, ...)` holds the whole `[n, m, K]` stack and builds full prefix arrays. | The real stack does not fit: 199 x 5,530 x 12,857 in float32 is 57 GB (prereg 7). It is about 68 GB at 240 (derived). The walker has to read row blocks from a source. |
| G6 | Family module and power plant | `families/features.py` defines `centred` and `NULL_BATTERY = null_battery_persistent`, with no `validate_plant` and no `make_plant`. `power.run_replicate` builds members from synthetic residual returns (`_member_stack`), and `synthetic.calibrate_plant` runs an in-sample lstsq over the full stack (`combo_rank_ic`). | `check_family_plant` refuses the book before the ledger. Stored-feature members are not functions of returns, so the plant must generate members directly on their real availability. It must be calibrated without materializing the stack. |
| G7 | Combiner spec | `CombinerSpec.kind` is `ridge` or `equal_weight`. There are no fields for `lambda_grid`, `inner_blocks` or `min_obs_fraction`. | New optional fields go in `_OPTIONAL_COMBINER_FIELDS`, or every recorded book hash moves. |
| G8 | Runner admission | `_COMBINER_KINDS` has no `ridge_multi`. `_ridge_settings` is passed only for `ridge`. `_combiner_features` returns `min_members_100` and `refit_anchor`, so `required_cells` asks for `ridge_multi_min_members_100` and `ridge_multi_refit_anchor`, two cells that do not exist. `_check_supported_subset` refuses any combiner but equal weight. Per-member `_admit` checks each member against the 1d feature route bound of 252 source bars (`_FEATURE_MEMORY_BOUND["1d"]`), so every member with longer memory is refused: 74 of the 199 declare more than 504 (prereg 4.1). `admit_book` refuses a composition no cell covers. | For `ridge_multi`, the ridge_multi certificate becomes the only admission. Its settings dict (the `ridge_multi_config` shape, including members, longest memory and L) is built before the ledger from the preflight member memories. This changes an admission rule, so it needs a ledger line (T7). |
| G9 | Book statistic | `run_book` scores with plain `book_timing`. `_check_spec_tree` and `_check_supported_subset` refuse `e17_persistent` on a book. The book's `AttemptSeries` carries no influence series and no lags. | The certified gating arm is `persistent_book_timing(overlap_sessions=h - 1)`. `select_books` tests the stored influence series with `stepm_persistent` at the recorded lags (family path, runner lines 1747 to 1793). The book path must record the same fields. |
| G10 | Streamed S2 and S3 | `compute_family_members` returns every member as float64 at once (about 113 GB at 199, derived). `member_index` caches one `MemberIndex` per member in `sources.cache` (values plus an int32 gather index, about 284 MB each, derived). `real_guards` takes the dict of all members. | Members are computed one at a time, written to disk and evicted. `compute_members`, `_member_fn` and `member_input` are in `battery_pass.RUNNER_STATISTIC_FUNCTIONS`, so editing them stales every other family's pass. The streaming goes in a new module that calls them unchanged. |
| G11 | Contribution accounting | `ctx.contribution` runs subset refits, and `ledger.start_subset_refits` writes one `research_run` row per subset. | These are recorded attempts on real data. The registration must say whether they are taken. Until it does, a `ridge_multi` real run refuses a non-None `ctx.contribution` (T8). |
| G12 | Spec generation | None. | A generator writes the family spec (one member per column: `input` kind feature, tf 1d, `max_age_rows` 1, the pinned `config_projection_hash`, `declared_memory_rows` from the provenance config) and the book spec, from the member-set file. |
| G13 | Smoke and launcher | `e17-battery` mode exists in `scripts/ops/ic_sweep_launch.sh` (wip). There is no mode for a book run. | A full-shape synthetic smoke that reports peak RSS and time, then a guarded `book-run` mode. |
| G14 | Registration | Ledger line drafted in prereg 12. | Amendments: the member rule (G1), the admission rule (G8), the binding (G4), contribution (G11), the power plant definition (T11). Then the lead files the entry after the owner confirms. |

## 3. Tasks

Every task is built test first in a detached worktree off the current `wip/442-plan2` tip, on a `wip/442-plan2-tN` branch that the lead merges. Every task runs `/simplify`, ruff, black and the glossary check, plus the tests named. Research edits cannot pass `tools/gate.py` until todo 746 is ruled (the old frozen verdicts are void), so for T1 to T11 the stand-in is the lead's word on the landing plus each task's own golden test. Each task records its key impact with plan 1's Task 4 keys script, extended with one row: `battery_code_key("src.intelligence.research.null_battery_combined_features", "src.intelligence.research.families.combined_features")`, printed and not yet compared, because no pass exists. Before and after must be equal for the rebuild key, the three ic_measure job keys, `stepm_sha256` and every stored pass (`matches_stored_binding` true). The expected impact below is a prediction, and the script's output is the record.

Group A edits files the battery fingerprints. Group B edits files it does not. Both groups land before the battery.

### Group A: certified files (must be final before the battery)

**T1. Member-set file carries names and memory.**
Files: `scripts/research/resolve_combined_member_set.py`, `null_battery_combined_features.py` (`MemberSet`, `active_member_set`, `member_set_from_registry`), `tests/unit/research/test_null_battery_combined_features.py`, and a test for the resolver.
The file gains `columns`, the sorted column names, and `memory_sessions`, column to declared sessions. `members` and `max_member_memory` stay as derived fields, and a test checks they are consistent with `columns`. Input candidates: every stored 1d column that the sweep recorder's admission rules admit, minus `is_control`. That is the rule prereg 4.1 states, with "recorded on 0380ad27" replaced by "admitted on the landed registry". This is an amendment, and the lead rules on it in the registration.
Tests: controls are dropped by flag and never by name. Names and count agree. The derived fields are refused if they are inconsistent. `LEGACY_MEMBER_SET` is still used when the file is absent.
Acceptance: the resolver, run on a fixture registry, writes a file whose count, maximum and names match.
Keys: the certificate fingerprint moves (whole module). Nothing else should.

**T2. The tau classes come from the member set.**
Files: `null_battery_combined_features.py`.
`MEMBER_TAU_CLASSES` becomes `tau_classes(member_set)`, using the prereg map: memory 0 gives tau 1, 1 to 20 gives 5, 21 to 63 gives 20, 64 to 327 gives 60, and anything longer gives 200. With the legacy set it returns exactly today's tuple, and a test pins that. Plan 3's reach standard only changes the memories fed in.
Tests: the legacy equality, a 240-member fixture histogram, and member stacks bit-identical to before at the legacy set.
Keys: certificate fingerprint only.

**T3. Static gate and the family-level `inputs_mismatch`.**
Files: `null_battery_combined_features.py`, `tests/unit/research/test_null_battery_combined_features.py`, `tests/unit/research/test_battery_pass*.py` (extend).
`static_gate()` becomes `static_sizes.gate_from_cells(__name__, 1, scenarios(), DIAGNOSTIC_CELLS, static=lambda c: (c.static_cell_sd,), time_of_day=lambda c: (0.0,))`, in the form of `null_battery_daily_residual`. `inputs_mismatch(spec: FamilySpec) -> list[str]` compares against the member-set file: the member names, horizon 5, every member `families.combined_features.centred` with tf 1d, `max_age_rows` 1 and no smoothing, and each member's declared memory. The book-level settings leave this function. They stay in `certified_inputs()` and `ridge_multi_config()`, which the certificate binds.
Tests: `battery_pass.make_record` accepts a matching family and names each difference for a family that does not match. The gate equals the maximum static level over the passing gating cells.
Keys: certificate fingerprint only.

**T4. The streaming core in `combiner_multi.py`.**
Files: `combiner_multi.py`, `tests/unit/research/test_combiner_multi.py`, and a new golden fixture under `tests/unit/research/fixtures/`.
Step 0, before any edit: capture goldens. These are the forecasts of today's `walk_forward_ridge_multi` on six seeded panels covering complete data, missingness, a constant member, an empty inner block, the anchor, and `min_members` at its edge. Save them as `.npy` files. This is the determinism proof for this edit while `repro_frozen` is vacuous.
Design:
- A `RowSource` protocol: `shape`, `rows(lo, hi) -> float32 [hi - lo, m, K]`, read in increasing order and restartable. A plain ndarray is the one-block source.
- Pass 1 accumulates the per-row moments block by block. Each block's prefix runs `np.cumsum` over the block's rows with the carry prepended as row 0. Never compute `carry + cumsum(block)`, because that sums in a different order and is not bit-identical.
- Pass 2 walks the refits with a rolling row buffer of `window_rows + embargo + refit_rows` rows (279 at the registered settings, derived), so each row is read once per pass.
- The in-memory call is the same code with one block.
- The kernel's per-row arithmetic does not change.
Tests:
- The goldens are bit-identical.
- Block sizes 1, 7, 64 and n are bit-identical to each other.
- A source that records its reads shows each row read once per pass.
- Peak traced memory at K = 199 and n = 4,000 is below the in-memory path's (tracemalloc).
Acceptance: every existing `test_combiner_multi.py` case passes unchanged.
Keys: certificate fingerprint only.

**T5. The family module `families/combined_features.py`.**
Files: new `src/intelligence/research/families/combined_features.py` and its test.
The module has `centred = features.centred` (the same object, so `_check_member_signal`'s identity check still holds), `NULL_BATTERY = "src.intelligence.research.null_battery_combined_features"`, and `validate_plant` and `make_plant`, which delegate to T11's `member_plant`. This module, not `features.py`, is the family module, so `battery_code_key(battery, family_module)` hashes it and `features.py` stays untouched.
Tests: `family_module` resolves it, `check_family_plant` accepts it, and the identity check passes.
Keys: fixed into the new pass's battery code key once the pass is bound. Edits after the battery stale that pass.

### Group B: not fingerprinted by `CERTIFIED_CODE_MULTI` (still before the battery: one head)

**T6. `CombinerSpec` gains `ridge_multi`.**
Files: `spec.py`, `tests/unit/research/test_spec*.py`.
Add `ridge_multi` to the `kind` Literal. Add `lambda_grid: tuple[float, ...] | None`, `inner_blocks: int | None` and `min_obs_fraction: float | None`, all three appended to `_OPTIONAL_COMBINER_FIELDS`. The validator says a `ridge_multi` takes `window_sessions`, `refit_sessions`, `lambda_grid`, `inner_blocks`, `min_obs_fraction`, `min_members` and `refit_anchor`, and no `penalty`, `min_obs` or signs.
Tests: every committed spec under `research/specs/` keeps its recorded hash, enumerated by a glob and not a list. The validator refuses each missing or foreign field.
Keys: none expected (`spec.py` is opaque to `battery_code_key`).

**T7. Runner admission for `ridge_multi`.**
Files: `runner.py` (`_COMBINER_KINDS`, `_combiner_features`, a new `_ridge_multi_settings`, `_combiner`, `_check_input_members`, `_check_supported_subset`, `_check_spec_tree`, `run_book`'s admission order, `static_gate`), and `tests/unit/research/test_runner*.py`. Do not touch `compute_residuals`, `_s1_input`, `FACTOR_SPECS` (certified) or any name in `RUNNER_STATISTIC_FUNCTIONS`.
Rules:
- `_combiner_features` returns `()` for `ridge_multi`. Its rules are part of the certified configuration, not optional cells.
- `_combiner` builds `MultiInputRidgeSpec(window_rows, refit_rows, embargo=fwd_span(h), lambda_grid, inner_blocks, min_obs_fraction, min_members, refit_anchor)`.
- For a `ridge_multi` book, `_check_input_members` keeps the column, pin, control and signal checks. It replaces `_admit` and `admit_book` with one check against the certificate: the member names equal the member-set file, every member route is tf 1d, `max_age_rows` 1 and unsmoothed, and every member's memory is at most the certified maximum.
- `run_book` runs `preflight_member_memory` before admission for this kind. It then builds `_ridge_multi_settings` from those memories in exactly the `ridge_multi_config` shape (members, `max_member_memory`, `memory_sessions` from `book_memory`, plus the eight settings). Admission compares it to the certificate. After S0, the memories from the manifest are recomputed and must equal the preflight ones, otherwise the run fails loudly.
- `static_gate` for this family goes through `battery_pass.require` and the T3 gate.
- `e17_persistent` is allowed on a book only when `kind == "ridge_multi"`.
Tests: one refusal per rule; a matching synthetic book is admitted against a fixture certificate; plain `ridge` and `equal_weight` books keep their refusals.
Keys: none expected. A run of the keys script proves it, since `run_book` is not in the hashed list.

**T8. S8 on the certified statistic.**
Files: `runner.py` (`run_book`), tests.
A `ridge_multi` book scores with `persistent_book_timing(..., overlap_sessions=h - 1, row_session_dates=...)`. Its `AttemptSeries.from_timing` carries the influence series and `(h - 1, persistence_lags)`. The record's `decision` gains `statistic`, `overlap_lags` and `persistence_lags`, as the family path writes them. `ctx.contribution` must be None, or the run is refused before the ledger (G11). The shift diagnostic stays on `booked.combined`.
Tests: on a synthetic book, the runner's t and p equal the battery's `book_ridge` arm called directly on the same arrays. The series carries its lags.
Keys: none expected.

**T9. Streamed S2 and S3: the member store.**
Files: new `src/intelligence/research/member_store.py`, `runner.py` (`run_book` calls it for `ridge_multi`), tests.
For each member in spec order:
- Call `compute_members` on a one-member `spec.model_copy` (the certified path, unchanged), then apply the membership mask as today.
- Run that member's S3 guards (`guards.integrity` and `_guard_input_member`).
- Write the member as a float32 plane, then evict its `sources.cache` entry.
Then transpose the planes into row slabs `[rows, m, K]` (one memmap) and write a bit-packed availability file of 1.8 GB at 199, derived, for T11. Then delete the planes. The `RowSource` over the slabs feeds T4. Present counts per cell (`member_coverage`) accumulate during the transpose. S1 and the panel stay as today.
Disk: about 57 GB of planes plus 57 GB of slabs at 199, peak about 114 GB, derived. At 240 it is about 136 GB. Free space on the host is unverified, so check it before the smoke.
Tests: on a small panel, the slab-backed stack equals `np.stack(columns).astype(float32)` bit for bit. The guards see the same arrays. Cache size stays bounded.
Keys: none expected (new module, and the hashed runner functions are untouched).

**T10. `run_book` on the store.**
Files: `runner.py`, tests.
S7 and S8 read the `RowSource`, never an ndarray stack. `stack_present` comes from T9's counts. The memory budget is asserted at start: estimated peak (prefix moments `2 x (n + 1) x K(K + 1)/2 x 8` bytes, plus the rolling buffer, plus about six `[n, m]` float64 arrays), checked against `MemAvailable`. The run refuses loudly before the ledger if the estimate exceeds the APR floor. A new key, `infra.run_guarded.mem_floor_gib.book_run`, is seeded in migration 661's successor, at the next free number at landing.
Tests: a synthetic `run_book` gives bit-identical results with the in-memory and the store source.

**T11. The member power plant.**
Files: new `src/intelligence/research/synthetic_members.py`, `power.py` (dispatch on plant type), `runner._power_problem` (dispatch), tests.
Plant, declared here for the registration:
- A latent signal f per name, AR(1) with tau 20, sd 1.
- Member k is `rho_k f + noise`. The noise is AR(1) at the member's tau class from T2, with a name-level common factor at 0.3 of variance, as in the battery.
- `rho_k` is drawn once from a seeded normal scaled so the members' summed signal share is fixed. The members are written on their real availability (the T9 bit mask).
- The target is `plant_coef * f + the null target`, on the real target mask.
Calibration bisects `plant_coef` on the oracle rank IC of f against the target. That needs `[n, m]` arrays only, never the stack, and replaces `combo_rank_ic` for this plant.
Draws are keyed by (replicate seed, member, session row) through a counter-based generator (`np.random.Philox` keyed per member, advanced per row), so neither block size nor worker count moves a draw.
The replicate runs T4's walker over a generating `RowSource` and scores with `persistent_book_timing`, the same statistic as the test. `PowerProblem` carries memmap paths, not arrays, so `pool.submit` pickles only paths.
Tests:
- Draws are bit-identical across block sizes.
- Members are independent of the target at `plant_coef` 0, with |corr| below 0.02 as in plan 1.
- Calibration converges on a fixture.
- A replicate at planted IC 0 rejects at about nominal over 200 seeds. This is a sanity check, not a certificate.
Keys: none expected.

**T12. The spec generator.**
Files: new `scripts/research/generate_combined_feature_spec.py` and its test. Outputs `research/specs/combined_features_h5.yaml` (family) and `research/specs/combined_features_book_h5.yaml` (book).
It reads the member-set file and the provenance config projection hash, and writes members in sorted column order (the stack's column order, so the order is deterministic). The book carries the prereg settings: combiner `ridge_multi` (252, 21, grid 0.1 to 100, 5 blocks, 0.08, 100, anchor 2004-01-02), R1, coverage 20, vol 60 at 0.5 finite, `scoring.timing_statistic` `e17_persistent`, power at the frozen planted IC.
Tests: a second run produces identical bytes. Every member passes `_check_input_column`. `inputs_mismatch` returns `[]` against the file.

**T13. Smoke and launcher.**
Files: `scripts/ops/ic_sweep_launch.sh` (mode `book-run`), `tests/unit/test_guarded_run_launch_paths.py`.
The smoke is synthetic: `run_book(mode="synthetic")` at full shape (n 5,530, m 12,857, K from the member-set file) on a synthetic panel, with T11's replicates at `--power-replicates 2`. It reports peak RSS for the process group and wall time for S2 (with stub sources), S7 and one replicate. Nothing real is read past S0, so no look is taken.
The mode is a frozen worktree whose HEAD is the certificate's commit, with BLAS pinned to one thread, `setsid -f`, a waiter armed in the launching step, workers from an APR key, and the T10 floor.
Acceptance: the smoke's peak RSS and times are written into this plan's section 6 before the real run is armed.

### Group C: after the battery (no code)

**T14. Bind.**
`certify_fitted_books.py <record> --kind ridge_multi`, then `battery_pass.make_record` for the family `combined_features` with the record, both in one commit with the record copy. An independent review, then CI.

**T15. Registration.**
The lead files the ledger entry (prereg 12) with these amendments:
- The member rule (T1).
- The admission rule: the certificate replaces per-member routes (T7).
- One record binds both the certificate and the pass (T3, T14).
- No contribution subset refits (T8).
- The power plant and the frozen planted IC (T11, after the power study of prereg 9).
- The member count and L as resolved.
The owner confirms it in the lead's session. Nothing real is read before this entry (ledger 2026-12-04b).

**T16. The real run.**
One launch through `book-run` at the bound head. Read once. The series joins vintage_1. Not selected is recorded as such.

Count: 16 tasks, 13 of them code (T1 to T13).

## 4. The certified-segment boundary

### 4.1 Fingerprint one: `certificate.CERTIFIED_CODE_MULTI`

The certificate fingerprints these whole modules:

- `combiner_multi.py`
- `null_battery_combined_features.py`
- `null_battery_persistent.py`
- `null_battery_daily_residual.py`
- `null_panels.py`
- `static_sizes.py`
- `factors.py`
- `transforms.py`
- `null_battery.py`
- the member-set file

It fingerprints these segments by name:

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

The tuple itself and `ridge_multi_config` live in `certificate.py`. Changing either changes what the certificate compares, so they freeze with the battery too.

### 4.2 Fingerprint two: the family pass

This is `battery_pass.battery_code_key(null_battery_combined_features, families.combined_features)`. It covers the battery's import closure, plus `RUNNER_STATISTIC_FUNCTIONS` (`compute_residuals`, `_s1_input`, `compute_members`, `_member_fn`, `member_input`, `_vol`), `FACTOR_SPECS`, `snapshot.session_dates`, `spec.resolve_member`, `spec._check_member_path`, `MEMBER_PREFIX`, and the `EXTRA_ENTRIES` modules: `transforms`, `factors`, `membership`, `align` and `smoothing`. Editing any of the runner functions or extra modules also stales every other family's stored pass. Plan 2 does not edit them.

### 4.3 What plan 2 may touch after the battery

Only these, and only for a defect:

- `runner.py` outside the certified and hashed names above: admission, `run_book` plumbing, power dispatch.
- `spec.py` outside `resolve_member`, `_check_member_path` and `MEMBER_PREFIX`.
- `power.py`.
- `member_store.py`.
- `synthetic_members.py`, if T5's family module does not import it at module level. T5 must import it lazily inside `make_plant`, and a test checks that `battery_code_key` is unchanged by an edit to it. If the closure does include it, it joins the frozen list and this line is struck.
- The generator script.
- The launcher.
- Tests.

Everything in 4.1 and 4.2, including `families/combined_features.py`, is frozen from the battery's commit until a new battery runs.

### 4.4 Order that runs the battery once

1. The 723 window lands its batch. The about 40 new columns are stored and registered, not merely landed. The member set is resolved only then.
2. T1 to T13 land as one batch on that head, after an independent review of the stack and the full suite at `-n 4` by exit code. The T13 smoke runs here.
3. The resolver writes the member-set file (T1) and the generator writes the specs (T12). Both are committed. This is the battery's commit.
4. todo 669 Parts A, B and C, and the counted all-timeframe answer, as plan 1 already requires.
5. The battery: smoke 1 and smoke 3 from the task 5 drafts on their own seed bases, then the declared run.
6. T14, T15, T16.

## 5. Risks, ranked

1. **The battery runs on a head plan 2 later has to edit.** This is the costliest failure: 208 core-hours or more. Mitigation: section 4's order, the 4.3 list, and a pre-battery check. T13's launcher refuses an `e17-battery` arm unless T1 to T13 are ancestors of HEAD, the member-set file is committed, and the generated specs exist. This check sits in the launcher, which is not certified.
2. **Memory, which scales with K squared.**
   - Prefix moments are `2 x (n + 1) x K(K + 1)/2 x 8` bytes. That is 1.76 GB at 199 and 2.56 GB at 240 for n = 5,530, and doubled while `cumsum` copies unless T4 accumulates in place (derived).
   - The rolling buffer is 279 x 12,857 x K x 4 bytes: 2.9 GB at 199 and 3.4 GB at 240. The inner CV's float64 block is about 1.2 GB at 50 rows and 240 (derived).
   - Estimated S7 peak is about 10 GB a process at 240 (derived, unmeasured). Four power workers come to about 40 GB on a 64 GB host with the DIMM watchdog.
   - The battery's 5.0 GB a worker was measured at 199 on the pre-T4 code. The battery's own cost also scales: roughly 208 x (240/199)^2, about 300 core-hours, if the moments kernel dominates (derived, unmeasured).
   - Mitigation: the T13 smoke measures before anything is armed, the T10 budget refusal, and power workers set by the smoke rather than by default.
3. **Determinism under streaming.** Summation order across blocks is the trap: `carry + cumsum(block)` is not `cumsum` of the whole. Others are worker-dependent draws, and the order of members and names.
   - T4's carry-prepended prefix, with tests across block sizes 1 to n.
   - T11's counter-based draws keyed by row.
   - T12's sorted member order.
   - One BLAS thread in the solves.
   - `repro_frozen` is vacuous until 746, so the T4 goldens captured before the edit are the proof.
4. **Look counting.**
   - Anything on real data past S1 before the ledger entry is a look. The T13 smoke is synthetic by construction, and its test asserts that `mode == "synthetic"` reads no snapshot.
   - Contribution subset refits write `research_run` rows, so they are off (T8).
   - The power study of prereg 9 uses T11 on real availability masks only.
   - A refusal after the ledger opens is charged, so every refusal T7 adds runs before `start_runs`.
5. **Admission semantics change (T7).** Dropping per-member route certificates for this kind rests on the ridge_multi cells standing for the composition. The cells model members with tau 200 or less and L from the longest memory. Stored members with longer true persistence are covered only through L. This needs to be stated in the ledger amendment and reviewed by an opus reviewer. It is not a silent edit.
6. **The member rule drifts with the 723 window.** If the about 40 new columns are not stored when the resolver runs, the battery binds a member count the run cannot meet, and the whole battery reruns. Mitigation: 4.4 step 1, plus the resolver refusing a column with no stored 1d rows (a T1 test).
7. **Disk.** Planes plus slabs come to about 136 GB at 240 (derived). Free space on the host is unverified. Mitigation: check before T13. Planes can be written and deleted per member group if space is short.
8. **S0 load time.** The 1d IC measure took 5 h 9 min (prereg 7, measured). The run's S0 over about 240 columns is unmeasured. It does not block anything, but it sets the heavy-slot window.

## 6. Measurements owed (filled by T13, before the real run is armed)

| Quantity | Value | Source |
|---|---|---|
| K resolved | | T1 |
| Peak RSS, S7 at full shape | | T13 |
| Peak RSS, one power replicate | | T13 |
| Wall time, S7 | | T13 |
| Wall time, one replicate | | T13 |
| Free disk on the store volume | | T9 |

## 7. Recommendation on sequencing

Build T1 to T13 now on `wip/442-plan2-*` branches, Group A first. T4 is the long pole and the riskiest, and T1 to T3 are small. Land them as one batch inside the 723 window, after the window's own batch and after the new columns are stored. Then resolve the member set and generate the specs on that head, and make it the battery's head. Do not run the 442 battery before the scope-all stage's compute and the counted all-timeframe answer: it is a 200 to 300 core-hour heavy job and would contend for the slot (derived), and the member set it binds does not exist until the window. Do not start the battery on the plan 1 head "to save time". Every Group A task voids it, and G3 and G4 show today's head cannot be bound to any real book at all.

Critical path: the 723 window (columns stored) -> T1 -> T2 and T3 -> T4 -> batch review and suite -> T13 smoke -> resolve and generate -> 669 Parts A to C and the counted answer -> battery (about 25 h at 8 workers at 199; more at 240) -> T14 -> T15 -> T16. T5 to T12 run in parallel with T4 and are off the critical path.

## 8. Not verified

- The about 240 member count after the 723 window (from the brief).
- Free disk on the host.
- Whether `services/ic_measure.py`'s closure reaches any file in Group B. The keys script settles it per task.
- The S0 load time at 240 columns.
- The real panel's row count once the warmup prefix is included.
- Whether `synthetic_members.py` falls inside `battery_code_key`'s closure under a lazy import (T5 test).
