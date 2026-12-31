# Combined-feature book: the certificate plan (todo 442)

Status: PLAN 2026-12-06; built since (state in todo 442), kept until the 442 read. As written then: it executes in the re-pin window after the scope-all stage's compute. Written by indicagent-3b for lead indicagent-45. Spec: `docs/plans/2026-12-06-combined-feature-book-prereg-draft.md` (read both; the plan argues from the spec). One worker in a detached worktree off `origin/main`, task by task, each task test first; the checkboxes are its scope list. These edits sit under `src/intelligence/research/`, so the gate is whatever todo 746 rules by then; until then the lead's word on each landing replaces `repro_frozen`.

**Goal:** build what the 442 certificate needs and nothing that only the real run needs, so the battery can run once, be judged, and bind.

**Architecture:** three new pure-compute pieces and two small plumbing edits. A second combiner in a new module (the certified `RidgeSpec` does not move), one optional parameter on the 669 book-timing path, a battery module with twelve declared cells, and a second certificate file keyed by combiner kind. No table, service or writer is added; the DAG manifest is untouched.

**Tech stack:** numpy, scipy, numba (the existing moments-kernel pattern), pytest.

## What this plan leaves to two later plans

- The run (plan 2, after the certificate passes): the family module and its power plant, the runner route widening (`_check_supported_subset` refuses any combiner but equal weight for a stored-feature book, and `_COMBINER_KINDS` has no `ridge_multi` key), streaming S2 to S7 and the power replicates in session blocks, the generated spec with the 199 members, the registration and the real run.
- The memory standard (plan 3, a methodology change): exact memory beside statistical reach in the registry, with its ledger entry. The cells here take the longest member memory as a parameter, so the same battery serves either standard.

## Global constraints

- Member count 199 (the 1d sweep's 203 recorded columns minus the four canaries). Horizon 5. One bar a session.
- Combiner: training window 252 sessions, refit every 21 sessions on the exchange grid anchored at 2004-01-02, embargo `fwd_span(5)` = 6 rows, lambda grid 0.1, 0.3, 1, 3, 10, 30, 100 chosen inside each window by five-block cross-validation (ties to the larger lambda), `min_obs_fraction` 0.08, `min_members` 100.
- A missing member enters the fold's moments at its standardized mean and contributes no term to the forecast. Nothing is estimated for an absent member.
- Construction inside the cells, exactly as the registered book will run: R1, coverage floor 20 names a row, volatility window 60 sessions. Never the persistent battery's 20-session window: a cell that used it would certify a rule the run never executes.
- The gating arm is `book_ridge` on the 669 statistic (the influence series, bandwidth widened by the tested weights' persistence and by the overlap 4).
- The pass rule is fixed before the run: 1,000 simulations a cell, 4,000 sessions, a gating cell holds when `book_ridge` rejects at most the 99 percent binomial bound at 0.05 (67) and at 0.01 (18). The certificate writer judges those two levels; the driver's exit code also counts 0.00167 (bound 5), which is disclosed and refuses nothing. A failed cell is recorded and never tuned away.
- Amended 2026-12-21, ledger entry <B letter>: the certificate's per-check bound is the binomial quantile 1 - 0.01/33 at each level (75, 22, 8 at 1,000 simulations); declared before any E17 result.
- No real-data read in any task. Every array is synthetic.
- Style: exception variable `error`; `datetime.now(UTC)` only; no attribution lines in commits; no em dashes in docs.

## Review focus

Failure classes the spec implies that a builder is most likely to miss; each has its test in the task that owns the code.

1. A member constant on a training window (zero spread) must be absent for that block, not a division by zero (Task 1).
2. An inner block with too few finite targets must drop out of the lambda choice; a window with no usable block takes the largest lambda (Task 1).
3. A prediction row where every cell is under `min_members` is a NaN row, and R1's coverage floor then handles it (Task 1).
4. A path-built member must read returns up to t-1 only: replacing returns after t leaves the member at t unchanged (Task 3).
5. The driver seeds by position in the cell list it is given, so a `--cells` subset moves seeds: a smoke must not reuse the declared seed base (Task 5).
6. A cell that quietly reuses another battery's 20-session volatility window certifies a rule the run never executes, and the volatility window is invisible in L because member memory dominates: the test has to observe the window itself (Task 3).
7. A certificate that fingerprints only the new modules is voided by nothing when an edit lands in the older modules the cells import for their null world; the fingerprint and the driver's dirty check must both cover every module the cells ran (Task 4).

---

### Task 1: the multi-input ridge

**Files:**
- Create: `combiner_multi.py` in `src/intelligence/research/`
- Test: `test_combiner_multi.py` in `tests/unit/research/`

**Interfaces:**
- Consumes: `combiner._refit_grid`, `combiner.refit_positions`, `combiner.anchored_refit_positions`, `combiner._EXCHANGE`.
- Produces: `MultiInputRidgeSpec` and `walk_forward_ridge_multi`, used by Tasks 3 and 4.

```python
@dataclasses.dataclass(frozen=True)
class MultiInputRidgeSpec:
    window_rows: int
    refit_rows: int
    embargo: int
    lambda_grid: tuple[float, ...]
    inner_blocks: int
    min_obs_fraction: float
    min_members: int
    refit_anchor: datetime.date | None = None

    @property
    def training_rows(self) -> int: ...            # window_rows + embargo
    def combine(self, stack, target, *, row_session_dates=None) -> np.ndarray: ...


def walk_forward_ridge_multi(
    stack: np.ndarray, target: np.ndarray, spec: MultiInputRidgeSpec, *,
    row_session_dates: np.ndarray | None = None,
    fold_lambdas_out: list | None = None, fold_weights_out: list | None = None,
) -> np.ndarray: ...                                # [n, m] float64, NaN where not predicted
```

- [ ] **Step 1: write the failing tests**

```python
def test_complete_data_matches_the_certified_ridge():
    stack, target = _panel(t=40, m=5, k=3)          # seeded standard normals
    mine = MultiInputRidgeSpec(8, 4, 2, (1.0,), 2, 0.08, 1).combine(stack, target)
    certified = RidgeSpec(8, 4, 1.0, 2, 1).combine(stack, target)
    np.testing.assert_allclose(mine, certified, rtol=1e-9, atol=1e-12, equal_nan=True)

def test_a_missing_member_contributes_no_term():      # weights from the complete run, applied by hand
def test_lambda_is_the_inner_cv_minimum_of_a_slow_reference():  # explicit solves, no prefix sums
def test_lambda_ties_take_the_larger_value():
def test_a_constant_member_is_absent_for_its_block():
def test_an_inner_block_with_too_few_finite_targets_drops_out_and_no_block_takes_the_largest_lambda():
def test_a_cell_under_min_members_is_nan():
def test_standardization_uses_the_cells_that_enter_the_fit():
def test_refits_follow_the_calendar_anchor():
def test_two_calls_are_bit_identical():
```

- [ ] **Step 2: run them and watch them fail** with `ModuleNotFoundError` (`.venv/bin/pytest -n 0 -p no:cacheprovider tests/unit/research/test_combiner_multi.py`).
- [ ] **Step 3: implement the spec class and the walk-forward.** One pass of fused per-row accumulation, prefix-summed over rows, then one solve per refit per lambda. The per-row statistics, over the cells with a finite target:

```
cnt            cells with a finite target
sy             sum of y
n[a]           cells where member a is finite
sx[a], sy[a]   sum of x_a, sum of y, over those cells
sxx[a, b]      sum of x_a x_b over cells where both are finite
n_ab[a, b]     count of those cells
```

A fold over rows [lo, hi) standardizes each member over the cells that enter the fit, a finite target and the member finite (`mu = sx/n`, `sd` from `sxx[a,a]/n - mu^2`; zero sd within rounding makes the member absent) and forms the zero-filled standardized moments from the identity `E[z_a z_b] = (n_ab / cnt) * (sxx[a,b] / n_ab - mu_a mu_b) / (sd_a sd_b)`, and `c_a` the same way with `sxy` and `sy[a]`. `b(lambda) = solve(G + lambda I, c)`. The inner choice splits `[lo, hi)` into `inner_blocks` contiguous blocks, fits each on the rest by differencing the same prefix sums, and takes the summed squared error over finite targets; the grid is walked from the largest lambda down and the first minimum is kept. A cell's forecast is `sum over present members of z_k b_k`, NaN under `min_members` present or when the fold has fewer than `min_obs_fraction * window cells` with a finite target.
- [ ] **Step 4: run the tests and see them pass**, then `ruff check` and `black` on both files.
- [ ] **Step 5: commit** `git commit -m "combiner_multi: the multi-input ridge with in-fold lambda" -- <the two files>`.

### Task 2: the 669 book-timing path takes the refit calendar

**Files:**
- Modify: `src/intelligence/research/timing_persistence.py` (`persistent_book_timing`)
- Test: `test_timing_persistence.py` in `tests/unit/research/` (new)

**Interfaces:**
- Produces: `persistent_book_timing(..., row_session_dates: np.ndarray | None = None)`, passed through to `combiner.combine`.

- [ ] **Step 1: write the failing test**: a combiner stub whose `combine` records the `row_session_dates` it was handed; assert the stub sees the dates passed in, and `None` when none is.
- [ ] **Step 2: run it and watch it fail** (`TypeError: unexpected keyword argument`).
- [ ] **Step 3: add the parameter and pass it through** (the function hard-codes `row_session_dates=None` today).
- [ ] **Step 4: run the new test and `tests/unit/research/test_null_battery_persistent*.py`** (the callers of this path).
- [ ] **Step 5: commit.**

### Task 3: the battery module and its twelve cells

**Files:**
- Create: `null_battery_combined_features.py` in `src/intelligence/research/`
- Test: `test_null_battery_combined_features.py` in `tests/unit/research/`

**Interfaces:**
- Consumes: Task 1, Task 2; `null_battery_persistent._ar1`, `null_returns`, `_session_listed`, `_session_bounds`, `_WARMUP_SESSIONS`; `book.book_memory`; `portfolio.rank_vol_neutral_weights`, `trailing_vol`; `families.features.centred`.
- Produces (Task 4 reads the constants and `GATING_CELLS`; the driver reads the rest):

```python
RIDGE_WINDOW_SESSIONS = 252; RIDGE_REFIT_SESSIONS = 21; HORIZON = 5; MEMBERS = 199
LAMBDA_GRID = (0.1, 0.3, 1.0, 3.0, 10.0, 30.0, 100.0); INNER_BLOCKS = 5
MIN_OBS_FRACTION = 0.08; MIN_MEMBERS = 100
VOL_WINDOW_SESSIONS = 60; COVERAGE_FLOOR = 20    # the registered book's construction, its own constants
MEMBER_TAU_CLASSES = ((1, 17), (5, 32), (20, 53), (60, 23), (200, 74))   # (tau in sessions, members)

@dataclasses.dataclass(frozen=True)
class CombinedScenario:
    name: str; members: int = MEMBERS; names: int = 60; sessions: int = 4000
    tau_profile: str = "mix"            # "mix" | "fast" | "slow"
    path_built: bool = False            # members are causal statistics of the null's own returns
    max_member_memory: int = 1164       # the longest member's declared memory in force (L follows)
    t4_noise: bool = False; static_cell_sd: float = 0.0; factor_sd: float = 0.0
    vol_clustering: bool = False; late_fraction: float = 0.0; late_name: bool = False
    undefined_share: float = 0.0; s1: bool = False

GATING_CELLS: tuple[str, ...]; DIAGNOSTIC_CELLS = frozenset({"cfr_static_vol_stress"})
def scenarios() -> tuple[CombinedScenario, ...]
def spec_for(sc) -> MultiInputRidgeSpec
def cell_memory_sessions(sc) -> int
def member_stack(sc, seed, resid) -> np.ndarray          # float32 [n, m, K]
def simulate_detail(sc, seed) -> dict[str, tuple[float, float, int]]
def simulate(sc, seed) -> dict[str, tuple[float, float]]  # the driver's interface
def inputs_mismatch(spec) -> str | None
def static_gate(certificates=None) -> static_sizes.StaticGate
```

`scenarios()` returns, in this order (the driver seeds by position): `cfr_mix`, `cfr_fast`, `cfr_slow`, `cfr_path`, `cfr_t4`, `cfr_factor`, `cfr_static`, `cfr_late`, `cfr_hostile`, `cfr_hostile_n600`, `cfr_static_n600`, `cfr_static_vol_stress`. Stresses follow `null_battery_persistent.scenarios()` and its Part B cells (static at twice `MEASURED_STATIC_CELL_SD`, factor loadings 0.5 to 1.5 with sd 0.5, late listings 0.4 with a late name, S1 in the hostile cells). `cfr_late` adds `undefined_share` 0.2. The gating cells report one arm, `book_ridge`. The diagnostic cell reports three: `book_ridge`, `report_ridge_e17` (the plain `timing.timing_test`) and `report_equal_infold` (`EqualWeight` with in-fold signs over the same members), so `certify_fitted_books.book_cells` sees exactly one `book_` arm per gating cell.

- [ ] **Step 1: write the failing tests**

```python
def test_cells_are_the_twelve_declared_in_order():
def test_the_member_stack_has_the_declared_tau_classes_and_missingness():
def test_members_are_independent_of_the_target_under_h0():          # |corr| below 0.02
def test_a_path_built_member_reads_returns_up_to_t_minus_one_only():
def test_the_book_arm_is_scored_on_the_669_statistic_at_the_declared_L():  # 1164 + 5 + 258 = 1427
def test_the_book_is_built_with_the_declared_vol_window():   # a recording stand-in for trailing_vol sees 60 rows
def test_a_small_panel_runs_end_to_end_and_is_bit_identical_across_calls():
def test_inputs_mismatch_names_what_differs():
```

- [ ] **Step 2: run them and watch them fail** (`ModuleNotFoundError`).
- [ ] **Step 3: implement.** Members: for each tau class, `_ar1` streams with time constant tau, plus a name-level common factor at 0.3 of variance, NaN before listing (and NaN across a contiguous block of members for the `undefined_share` names), routed through `centred`. `cfr_path` members instead are lagged rolling means and Wilder recursions of the null's own returns at windows spread from 5 to 252 sessions. The book: `spec_for(sc)` with `refit_anchor=date(2004, 1, 2)`, `persistent_book_timing` with `overlap_sessions=HORIZON - 1` and the row dates from `null_battery_persistent._session_bounds`, the book's volatility from `trailing_vol` at `VOL_WINDOW_SESSIONS` rows and R1 at `COVERAGE_FLOOR`, memory from `book_memory` with the same volatility window. `inputs_mismatch` compares member count, horizon, and each member's column against the battery's list.
- [ ] **Step 4: run them and see them pass**, then ruff and black.
- [ ] **Step 5: commit.**

### Task 4: a second certificate, keyed by combiner kind

**Files:**
- Modify: `src/intelligence/research/certificate.py`, `scripts/research/certify_fitted_books.py`, `scripts/research/e17_null_battery.py` (the dirty-code check only)
- Test: `tests/unit/research/test_certificate.py` (extend)

**Interfaces:**
- Consumes: Task 3's constants and `GATING_CELLS`.
- Produces (plan 2's runner reads them): `CERTIFICATE_PATHS`, `CERTIFIED_CODE_MULTI`, `certified_paths(kind)`, `ridge_multi_config(module)`, `load_certificate(kind)`, `admission_refusal(kind, ...)` with the kind selecting path, fingerprint and config; `certify_fitted_books.py <record> --kind ridge_multi`.

- [ ] **Step 1: write the failing tests**

```python
def test_a_ridge_multi_book_is_admitted_only_by_its_own_certificate():
def test_required_cells_for_ridge_multi_are_the_gating_cells():
def test_the_certificate_pins_the_vol_window_and_the_coverage_floor():
def test_every_module_the_cells_import_is_in_the_multi_fingerprint():   # null world included
def test_the_187_08_certificate_still_matches_the_working_tree():       # old list and file unchanged
def test_the_writer_refuses_a_record_from_another_battery():
```

- [ ] **Step 2: run them and watch them fail** (`AttributeError: CERTIFICATE_PATHS`).
- [ ] **Step 3: implement.** `CERTIFICATE_PATHS = {"ridge": CERTIFICATE_PATH, "ridge_multi": "research/certificates/e17_fitted_books_ridge_multi.json"}`. `CERTIFIED_CODE_MULTI = CERTIFIED_CODE` plus whole-module entries for `combiner_multi`, `null_battery_combined_features`, `null_battery_persistent`, `null_battery_daily_residual`, `null_panels` and `static_sizes` (the cells' null world, fingerprinted whole as the 187-08 precedent fingerprints its battery), plus `timing_persistence.py: persistent_book_timing`, `timing_persistence.py: persistent_timing_test`, `hac_persistence.py: weight_persistence_lags`, `hac_persistence.py: persistent_total_test`. The 187-08 list and file are not touched. `certified_paths(kind)` returns the paths of the kind's list, and the driver's dirty check uses it, so an uncommitted edit in any module the cells ran marks the record dirty. `ridge_multi_config(module)` returns window sessions, refit sessions, the lambda grid as a list, inner blocks, `min_obs_fraction`, `min_members`, `vol_window_sessions` and `coverage_floor`; the writer stores it under the file's `ridge` key and picks the reader by kind (the 187-08 reader reads four constants the new battery does not define), so `fitted_book_refusal`'s equality check reads the same key for both kinds. `_base_cells` and the config-equality branch both gain their `ridge_multi` case: today the first returns nothing for any other kind and the second is guarded on `"ridge"`.
- [ ] **Step 4: run them and see them pass**, then ruff and black.
- [ ] **Step 5: measure the keys** before and after, from the worktree root with the shared checkout's virtualenv: save each run's output and diff them. Every value must be equal across the two runs and every `matches_stored_binding` must stay true. The rebuild key, the three IC measure job keys, `stepm_sha256` and the three battery code keys are what a pinned run reads.

```python
import json, sys, warnings
from pathlib import Path
warnings.filterwarnings("ignore")
from services.backfill_feature_factory import rebuild_code_key
from services.ic_measure import JOB_MONITORING, JOB_PROPOSER, JOB_REGIME_VOLATILITY, job_code_key
from scripts.research.stepm_null_battery import stepm_source_sha256
from src.intelligence.research import battery_pass

families = {
    "daily_residual": "src.intelligence.research.families.daily_residual",
    "family10_volume_shock": "src.intelligence.research.families.volume_shock",
    "seasonality": "src.intelligence.research.families.seasonality",
}
out = {
    "rebuild_code_key": rebuild_code_key(),
    "ic_measure": {
        j: job_code_key(j) for j in (JOB_PROPOSER, JOB_REGIME_VOLATILITY, JOB_MONITORING)
    },
    "stepm_sha256": stepm_source_sha256(),
    "battery": {},
}
for path in sorted(Path("research/battery_passes").glob("*.json")):
    record = json.loads(path.read_text())
    key = battery_pass.battery_code_key(record["battery"], families[record["binding"]["family"]])
    out["battery"][path.name] = {
        "key": key,
        "matches_stored_binding": key == record["binding"]["battery_code_key"],
    }
json.dump(out, sys.stdout, indent=1, sort_keys=True)
```

Run it as `PYTHONPATH=. /home/bg/dev/indicagent/.venv/bin/python keys.py > before.json` once before the first edit of this task and again as `after.json` after the last; `diff before.json after.json` prints nothing.
- [ ] **Step 6: commit.**

### Task 5: the declared run and the binding

No code. Each step has one checkable result.

- [ ] **Step 1: the ledger line, before anything runs.** The lead writes it: seed base, the twelve cells in order, the pass rule of the global constraints, the longest member memory in force, and "no real-data read".
- [ ] **Step 2: the smoke, on a seed base of its own** (never the declared one; Review focus 5): one simulation each of `cfr_mix`, `cfr_path` and `cfr_hostile_n600` at the declared size, timed on one thread. Measured 2026-12-06 (indicagent-f4, 8630d6b20): `cfr_mix` takes 30 s on one BLAS thread and 151 to 220 s with BLAS left at 24 threads (the same t and p to the last digit): the 199 x 199 solves oversubscribe the threads, 92 of 102 s in a 1,500-row profile. The driver's pool already pins one BLAS thread a worker (`make_worker_pool`, migration 281), so the full run is not exposed; only a bare single-process call is, and every ad hoc launch pins `OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1`; measured 2026-12-06 on one pinned thread: `cfr_hostile_n600` 223 s (as the prereg declares it, after the review's cell fix; 241 s on the first, mis-specified build) and `cfr_static_n600` 209 s, each at 5.0 GB peak resident (the earlier 95 to 125 s and 3.2 GB were estimates). More than twice any of them: stop and report before the full run.
- [ ] **Step 3: the full run, one heavy job in the slot.**

```
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 \
    .venv/bin/python scripts/research/e17_null_battery.py logs/research/combined_features_battery_<date>.json \
    --battery src.intelligence.research.null_battery_combined_features --sims 1000 --workers <4 or 8> \
    --seed-base <declared>
```

The whole cell list, no `--cells`. Measured cost: 208 core-hours (ten standard cells at 30 s is 83 h, the two 600-name cells at 223 s and 209 s are 120 h): about 25 h at 8 workers, 51 h at 4. The 600-name cells need 5.0 GB a worker (about 39 GB at 8). The sim count stays at 1,000: the bound of 67 at 0.05 is a 99 percent binomial bound at that count. The 600-name cells need about 3.2 GB a worker (about 26 GB at 8).
Amended 2026-12-21, ledger entry <B letter>: the certificate's per-check bound is the binomial quantile 1 - 0.01/33 at each level (75, 22, 8 at 1,000 simulations); declared before any E17 result.
- [ ] **Step 4: judge by the certificate writer, not by the driver's exit code.** Run `certify_fitted_books.py` in Step 5 only after reading the record: every gating cell's `book_ridge` arm at or under the bound at 0.05 and at 0.01 is a pass. The driver's exit 1 from 0.00167 alone (bound 5; about 0.7 percent a cell at nominal size, about 8 percent across eleven) is written beside the record and refuses nothing. Any failure at 0.05 or 0.01: record the per-cell rates, tune nothing, report to the lead with the options (the spec's section 6).
- [ ] **Step 5: on a pass, bind.** `.venv/bin/python scripts/research/certify_fitted_books.py <record> --kind ridge_multi`, then commit the record copy under `research/certificates/records/` and `research/certificates/e17_fitted_books_ridge_multi.json` in one commit. The family pass binds in plan 2, when the 199-member spec exists.
- [ ] **Step 6: an independent review of the landing**, then `tools/ci_status.py --wait`.


## Review record 2026-12-06 (opus reviewer, tasks 1 to 3)

Fixed on the branch: the hostile and diagnostic cells now follow the prereg table (hostile: mix, t4, factor, volatility clustering, late, static at twice the measured size, S1; the diagnostic cell: mix with static 0.3 and clustering; `cfr_slow` is tau 200 throughout, `cfr_fast` tau at most 20), pinned by a composition test; `inputs_mismatch` also compares the longest member memory and the embargo; a vacuous combiner test now puts its empty block inside the training window. Declared, not fixed: the multi-input ridge's pair moment is exact only for members centred on their own cells (the centred rank is; error about 1e-3 under missingness, documented in `combiner_multi.py`); the prereg's 'correlation, diagonal 1' wording and the plan's identity (diagonal n_a / cnt) disagree and the plan's identity is what the cells and the run share. Open for Task 4: nothing on this branch pins L until the certificate compares it; the member-by-member column check the plan names is not built.
