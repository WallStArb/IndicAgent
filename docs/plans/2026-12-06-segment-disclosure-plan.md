# Segment disclosure: the implementation plan (todo 747)

Status: PLAN 2026-12-06 (Task 6 reconciled with the lead's HMM ruling, same day); tasks 1 to 5 are built, the rest is open in todo 747; kept until the 442 read. As written then: it executes in the re-pin window after the scope-all stage's compute, because every task touches `src/intelligence/research/`. Design: `docs/plans/2026-12-06-segment-disclosure-design.md` (drafted by indicagent-3b; read it first, this plan argues from it). Reconciled with lead indicagent-1f's brief of 2026-12-06: the design stands, and this plan adds the regime-state axis and the feature-by-state view, which the design names and does not build. One worker in a detached worktree off `origin/main`, task by task, each task test first; the checkboxes are its scope list.

**Goal:** every family and book record carries a disclosure table by liquidity and idiosyncratic-volatility segment (and by a security's volatility state), the segment series add up to the pooled statistic, and nothing in the table can become a look unless a person registers it first.

**Architecture:** one new pure module (holding the per-name terms too, as per-name calls of `timing_series`), one evidence schema step, one migration for the APR keys. No spec field, panel field, snapshot byte or ledger table changes, so no recorded spec hash moves. The DAG manifest is untouched.

**Tech stack:** numpy, scipy, pytest.

## What this plan leaves to later items

- The size axis: no point-in-time share count exists, so a size tercile would restate liquidity (design section 3). It opens when an as-filed shares history exists, as a data-adjacency item.
- The regime-state mechanism as its own registered family (its own preregistration and look count). Filed as a todo draft in Task 7, not built here.
- The time-series regime table of unified design 5.2 rule 1 (market regimes by `regime_group`): a second caller of the same function with a time-series label column, named in the design and not built here.

## Global constraints

- The pooled statistic stays the test statistic and is never recomputed from the table. A segment is disclosure, never a test, never a gate.
- Labels are point in time: the label at row d uses bars through d only. A trailing window that includes a forward-return input is a defect.
- Additivity: each name sits in exactly one segment of an axis (`unclassified` included), so the segment series sum to the pooled `D_s` up to rounding. A test pins that for every axis.
- Counting: a table adds no attempt and no look. A segment promoted from it is a registered member with its own preregistration and ledger declaration, or a counted attempt with `informed_by` naming the record it came from.
- Every tunable number is an APR key under `alpha.research.segment.*`: `liquidity_window_sessions` (60), `idio_vol_window_sessions` (60), `min_names` (30) and `min_tested_sessions` (the floor below which a segment reports a mean and no t; its default is set in Task 4 and recorded as `[initial_estimate]`). The split into terciles is a definition, registered in the ledger entry, not a key.
- The bucket definitions are registered in a ledger entry before the first record that carries the table. Changing a window after a result is a new table, never an edit of a recorded one.
- No real-data read in any task. Every array is synthetic, except the one smoke at the end of Task 5, which reads the stored 1d panel and writes nothing.
- Style: exception variable `error`; `datetime.now(UTC)` only; no attribution lines in commits; no em dashes in docs.

## Review focus

Failure classes a builder is most likely to miss; each has its test in the task that owns the code.

1. The per-name terms must be exactly what `timing_series` summed, including the `live` rule and the expanding mean fbar. A parallel re-derivation that differs in one edge case breaks additivity on the first real run (Task 2).
2. The daily statistic of a book is the influence series (`timing_influence`), not `D_s`. The table must say which series each segment contribution is of, and the HAC t of a segment uses the pooled statistic's own bandwidth rule (Newey-West for `e17`, the widened bandwidth for `e17_persistent`) (Task 3).
3. A trailing 60-session statistic must be masked until 60 sessions of history exist; a short history is `unclassified`, not a label from fewer sessions (Task 1).
4. Ties in a cross-section are ordered by the panel's symbol order, so the split is deterministic; a test shuffles nothing and relies on the order (Task 1).
5. A session with fewer than `min_names` eligible names has no split, and every name on it is `unclassified`; the overlap matrix must not divide by an empty cell (Tasks 1 and 3).
6. The schema moves from v4 to v5; `tests/unit/research/test_runner_evidence.py` pins the keys and moves with it. An old v4 record read by a v5 reader has no `segments` key and must read as absent, not as zero segments (Task 4).
7. A regime label is a stored column. It enters only through S0's read, which applies `refuse_regime_columns` (every covering batch from the walk-forward rebuild writer); a sweep-style direct read is the path ledger 2026-11-25c rejected (Task 6).
8. The state axis is the volatility state only (the probability rule on `hmm_vol_prob_turbulent`, two states, calm and turbulent). The trend label is not a segment axis: it separates on volatility and vol-of-vol, not on direction (Task 6). Its two states per name must not be conflated with a trend state in any table heading or report.

---

Standing gate for every task (lead ruling 2026-12-07): before each commit run `tests/unit/research/test_member_sources.py::test_recorded_battery_code_keys_are_unchanged` and `tests/unit/research/test_battery_pass.py::test_committed_records_are_current_passes_for_a_registered_spec`; a red is a stop, not a re-record.

Intraday rows (lead ruling 2026-12-07): the label variables are daily. An intraday row takes the label of its name-session, computed from the daily variable, so there is one label per name-session at every clock. A trailing window of 60 sessions over intraday rows (60 x 78 bars on 5m) is never built.

### Task 1: the labels

**Files:**
- Create: `segments.py` in `src/intelligence/research/`
- Test: `test_segments.py` in `tests/unit/research/`

**Interfaces:**
- Produces: `liquidity_variable(close, volume, window)`, `idio_vol_variable(residual_bar, window)`, and `tercile_labels(variable, has_position, min_names)`, an int8 array `[n, m]` with 0, 1, 2 for low, middle, high and -1 for `unclassified`. Used by Tasks 2, 3 and 6.

- [ ] Liquidity: trailing median of `close * volume` over the window, masked until the window is full, row d reading rows d-window+1 through d.
- [ ] Idiosyncratic volatility: trailing standard deviation of `Residuals.bar` over the window, same masking and the same point-in-time rule.
- [ ] Tercile split per row among names that have a position and a finite variable; ties by symbol order; fewer than `min_names` eligible names gives no split.
- [ ] Tests: a hand-built panel where the labels are known; the point-in-time test (replace every value after row d and the label at d is unchanged); the masking test; the ties test; the `min_names` boundary (29, 30).

### Task 2: the per-name terms

**Files:**
- Modify: `segments.py` (not `timing.py`; amended 2026-12-07, lead ruling: any edit to `timing.py` moves `battery_pass.battery_code_key` and voids the recorded E17 battery passes, so `timing.py` stays untouched)
- Test: `test_timing_terms.py`

**Interfaces:**
- Consumes: the same arguments as `timing_series` and `timing_influence`.
- Produces: `timing_terms(...)`, `[n_sessions, m]`, whose row sum over names is exactly `timing_series`'s output on every tested session, and `influence_terms(...)` for the daily influence series.

- [x] One source of the `live` rule and fbar: `timing_terms` and `influence_terms` call the certified `timing_series` and `timing_influence` on one name's columns at a time (exact: fbar_L, the history count, `live`, rbar_j and c_tj are per name, and the tested sessions depend on `trade` alone). Amended 2026-12-07 from "refactor `timing.py` to share one inner computation": a bit-identical refactor still moved the battery code key.
  - Amendment 2026-12-09: `influence_terms` was deleted (no user); `segment_table` forms each segment's influence series itself through `timing_influence` on the weights masked to its label.
- [x] The additivity test on random synthetic data with holes, short histories and a non-position stretch: `timing_terms.sum(axis=1)` equals `timing_series` to 1e-12 where tested, NaN where not.
- [x] The same test for the influence series.
- [ ] Determinism: `repro_frozen` per the rule that replaces the voided verdicts (todo 746); `tools/gate.py` runs it.

### Task 3: the table

**Files:**
- Modify: `segments.py`
- Test: `test_segments_table.py`

**Interfaces:**
- Consumes: Task 1 labels, Task 2 terms, the pooled HAC bandwidth.
- Labels are per name-session: on an intraday panel the table reads the daily label of each name-session, never a label computed over intraday rows (lead ruling 2026-12-07).
- Built 2026-12-07: `segment_table(weights, fwd, has_position, trade, labels, rule, ...)` forms the Task 2 terms itself and, under the influence rule, calls `timing_influence` on the weights masked to each label (D is linear in the weights, so the segment influence series add up to the pooled one). `hac_rule(statistic, bars_per_session, overlap_sessions, persistence_lags)` mirrors the pooled tests: `e17_persistent` on a daily series always uses the influence series (overlap 0 when none is given), and every segment reuses the pooled P.
- Planned: `segment_table(terms, labels, hac_rule)` returning, per axis and per label: name-days, mean names a session, mean contribution a session, share of the pooled mean, the HAC t at the pooled statistic's own bandwidth, the hit rate; and `overlap_matrix(labels_a, labels_b)`.

- [x] Segment series (terms summed within a label per session) plus `unclassified` sum to the pooled series; the test pins it for each axis.
- [x] The overlap matrix is the share of name-days in each pair of labels, with empty cells reported as zero, never a division by zero.
- [x] A segment with fewer than a floor of tested sessions reports its mean and a null t, not a t from a handful of sessions (the floor is one of the `alpha.research.segment.*` keys).
- [x] Tests: the additivity pin; a planted effect concentrated in the low-liquidity tercile appears there and nowhere else; the bandwidth rule is the pooled one (a test with persistent weights gets the widened bandwidth).

### Task 4: the record and the APR keys

**Files:**
- Modify: `evidence.py`, `tests/unit/research/test_runner_evidence.py`
- Create: one migration (APR Step 1: `config_schema`, `config_history` and `config_state` in one transaction; the next free number at landing, checked by `tools/gate.py`)
- Test: the pinned-keys test and a migration test
- Built 2026-12-07: migration 664; `min_tested_sessions` is 60, E17's own history floor (`timing.MIN_HISTORY_SESSIONS`). `segments.SEGMENT_KEYS` names the keys and `SegmentConfig.from_apr` builds the settings from the caller's APR read with no default (a missing key refuses); `segments_record(config, tables, overlap)` is the record block (scalars and the series each t is of, no per-session arrays); `evidence.segments_of` reads it and returns None for a record without the key. The `ConfigService.get` read and the `RunContext` field are Task 5's, beside the consumer, so `run_spec` does not refuse before 664 is applied.

- [x] `evidence_record` takes an optional `segments` block and writes it under a `segments` key when given; the schema string moves to `research_evidence_v5` with the version comment.
- [x] The pinned-keys test moves with it; a v4 record has no `segments` key and the reader treats it as absent.
- [x] The APR keys land in one migration, with provenance notes (`[conventional]` for the 60-session windows, `[initial_estimate]` for `min_names` and the tested-session floor) and not as ML learning targets.
- [x] Tests: the key set with and without `segments`; the migration guard (a state row is its key's newest history row).

### Task 5: the runner

**Files:**
- Modify: `runner.py` (the family and book scoring paths only)
- Test: `test_runner_segments.py`

- [ ] Constraint (lead ruling 2026-12-07): the segment table is called outside every runner statistic function that `battery_pass.battery_code_key` names (`RUNNER_STATISTIC_FUNCTIONS` and the assignments), so adding it moves no battery code key; the standing gate checks it.
- [ ] Intraday panels: the labels come from the daily variable per name-session (the standing ruling above), not from intraday rows.
- [ ] At scoring time the runner holds `panel.close`, `panel.volume`, `Residuals.bar` and the tested weights; it forms the labels once and passes the table to `evidence_record` for every family member and every book. No panel field, snapshot or spec changes.
- [ ] The first use is the books of the selection set and the combined-feature book (todo 442); the table is computed for every attempt the runner scores from then on.
- [ ] Tests: a synthetic book run whose record carries the table; the record's pooled statistic is identical with and without the table (the table never moves the decision).
- [ ] One smoke on the stored 1d panel after the scope-all run's records exist: a finished attempt is re-scored read-only and its table is checked for additivity against the stored pooled series. It writes nothing.

### Task 6: the volatility-state axis

**Files:**
- Modify: `segments.py`, the S0 read path for the label column
- Test: `test_segments_regime.py`

**Ruling (lead 1f, 2026-12-06, after the opus design review of the HMM):** the state axis is the volatility state, `regime_volatility` at K=2, read as the stored state through S0 with no key change. The trend HMM is not used as a segment axis. The measured reasons, return-free, 1d, about 380 names from 2012: the trend states separate on realized volatility (a within-name gap of 0.91 sd against 0.37 sd for a shifted null) and vol-of-vol (0.96 against 0.35), and on same-day return barely (0.19 against 0.16); the up and down labels match the sign of the day's return on 51 percent of days; momentum ranks the states down, ranging, up in only 29 percent of name-years; the median run is 9 days, about 14.5 switches a year, against 2.5 a year for the volatility state. Phase 171 reached the same verdict (`171-FINAL-VERDICT.md`). The plan discloses this in the table's header text.

This task is the owner's concept: whether a feature's or a book's result differs by a security's state.

**Label check, 2026-12-14 (the gate of the 2026-12-09 lead ruling).** The state axis is the probability rule, not the stored label: turbulent where `hmm_vol_prob_turbulent > 0.5` (the argmax at K=2, a definition and not an APR key). Read-only, no returns: the first 200 names by `md5(symbol)` among the completed 1d `feature_vectors` batches (all under one code key, `13a8247b3f76`), every 1d row. 183 names have rows; 298,150 rows store both `regime_volatility` and the probability, none stores only one; 5,357 rows (1.80 percent) differ between `regime_volatility = 'turbulent'` and the probability rule; the only labels are `calm` and `turbulent`.

**Held: the S0 wiring.** The registry marks `hmm_vol_prob_turbulent` path dependent and not anchored, and S0's stored-column read (`snapshot._feature_rows_to_grid`, through `feature_inputs.column_memory_bars`) refuses such a column (B1g) before `refuse_regime_columns` is reached. Under the same ruling a block on that path holds this task and calls for a guard todo. `attempt_segments` accepts the states and the calm probabilities (both or neither); no runner path passes them.

- [ ] The label is `segments.state_codes` of `hmm_vol_prob_turbulent` (the label check above; this replaces the stored `regime_volatility` label), read through S0 (with `hmm_vol_prob_calm`) so `refuse_regime_columns` applies to the covering batches. It is a per-name, per-row label like the liquidity tercile, so it goes through the same split and table functions with no new code path (two labels, not terciles: the split function takes the label set as an argument).
- [ ] A name-row with no stored state (an unwritten segment, a refused fit) is `unclassified`, which is reported, never filled.
- [ ] A row's label is the causal decode at that row; the stored column is a fixed input, so the test is that the table reads row d of it only (replace the stored labels after d and the segment series up to d do not move).
- [ ] The state set is the two of the probability rule (`segments.STATES`); `state_codes` takes the stored turbulent and calm probabilities together and refuses a stored label array, a pair that does not sum to one (a K above 2 puts mass in neither column) and NaN in only one of them (amended 2026-12-14, 2026-12-15); the wiring selects both columns by name (`hmm_vol_prob_turbulent`, `hmm_vol_prob_calm`) and a pinning test is owed with that wiring, because the values cannot tell the two columns apart.
- [ ] The report header states that the trend HMM is not an axis and why (the numbers above), so a reader does not read the volatility state as a direction state.

### Task 7: the feature-by-state view and the regime-state family todo

**Files:**
- Create: a todo draft under `logs/lead/` for the lead to file (no `.planning/todos` write from a worker); no code.

- [ ] Feature IC by state: a counted sweep attempt's cells split by the state label, reported as disclosure beside the pooled IC. It reads new cross-sections inside a state, so it is a look unless declared: the view is built only for attempts already counted, its cell count is declared in a ledger entry first, and a state chosen from it is a registered member before any read that selects it. The plan builds nothing here until the lead rules the declaration.
- [ ] The regime-state family todo draft: the 13 HMM columns hold about five distinct ideas (the entropy duplicates the state probability at rank correlation -1.00 and -0.99, calm duplicates turbulent at -0.99, the three trend probabilities sum to 1, duration and churn are one measurement from two sides at -0.78 and -0.47); about 66 to 82 percent of probability values are within 0.02 of 0 or 1; pooled R2 against seven realized-volatility columns is at most 0.07 against a shuffled-null at most 0.025 (400 names, 1d, from 2012, return-free). It is tested once through S0 with its own preregistration and look count (ledger 2026-11-25c), after the state definition is ruled. The opus design review (2026-12-06) recommends keeping only the volatility state (`hmm_vol_prob_turbulent` or the label, and `hmm_vol_duration`), dropping the other volatility columns (exact functions of the turbulent probability at K=2, or near zero) and the seven trend columns, and testing the HMM against a per-name causal percentile of log 60-day realized volatility; those are separate todo drafts, not this plan.

## Gates

- Research code: built on a `wip/` branch in a detached worktree off `origin/main`, landed in the re-pin window; the determinism proof of todo 746 on every task that edits `timing.py` or `runner.py`.
- No edit to a module a live fingerprinted run imports until it is quiet (`timing.py` and `runner.py` sit in the recorder and runner closures).
- An independent review at opus of this plan, then of each landing; the suite by exit code on the final head of the stack; `tools/lint_env_check.sh` before the push.
- The ledger entry that registers the bucket definitions lands before the first record that carries the table.

## Open for the owner, with a recommendation each

1. The size axis. Recommendation: two axes (liquidity, idiosyncratic volatility) plus the regime-state axis once ruled; file the as-filed shares history as a data-adjacency item.
2. Terciles or quartiles. Recommendation: terciles (about a thousand names a segment on this universe).
3. The state label for Task 6 is settled by the lead's ruling: the probability rule on `hmm_vol_prob_turbulent` (turbulent above 0.5), two states; the label check of 2026-12-14 replaced the stored `regime_volatility` label. The trend retirement goes to the owner in the action sheet (section 19), not here.
