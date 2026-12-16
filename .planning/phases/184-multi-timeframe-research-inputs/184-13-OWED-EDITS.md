# 184-13 owed edits (spec.py, snapshot.py) and plan corrections

Written 2026-12-16 by 0f15f1 on wip/184-13-economic-block. Built: `src/intelligence/research/economic_inputs.py` and
`tests/unit/research/test_economic_block.py` (19 tests, closure-free; spec.py and snapshot.py untouched). The edits below
apply as one reviewed batch after the counted 1d read and todo 746, with the determinism proof and an opus review.

## Plan corrections found against the live table (2026-12-16)

1. The Task 1 gate "only release_record and declared_rule" cannot hold table-wide: the table holds assumed_lag (SP500 and
   others not reloaded), fetch (revision rows stamped with fetch time), first_vintage (release date = first vintage date, errs
   late) and declared_rule. The module allows release_record, first_vintage, fetch and declared_rule (each at or after the
   true publication) and refuses assumed_lag, per requested series, naming B8a. The gate is the per-series refusal, not a
   table-wide count.
2. Revision rows exist (THREEFYTP10 has 8,725). Aligning raw rows on available_at would serve a revision of an old
   observation as the latest value. `economic_arrays` emits the headline: the latest vintage of the latest observation date
   published so far, one entry per availability time.
3. `economic_on_clock` takes `dst_session_days` (datetime64[D] per book row) so the age counts NYSE sessions on intraday
   books too; it masks cells older than `max_age_sessions` in the returned idx as well as the value, so 184-14's
   `check_alignment` reads what the value read. Returns (value, age int32, idx int32), -1 where nothing is read.
4. ECONOMIC_SQL `$3` is the earliest observation_date (not available_at): lower it by the largest max-age span plus the longest release lag (5 to 9 days for THREEFYTP10, weeks
   for monthly series; the opus review's point) before the first scored row, or drop the bound (about 105k rows with allowed bases). It has no available_at lower bound, so a revision stamped before the window still sets the state.

## spec.py (MemberInputSpec; plan Task 2)

- `kind` Literal gains `"economic"`; new optional fields `max_age_sessions: int | None = Field(default=None, ge=0)` and
  `knowledge_cutoff: datetime | None = None` (UTC-aware). Both required for kind economic, forbidden otherwise; `column` holds
  the series_id; kind economic forbids config_projection_hash, coverage_floor, windows, max_gap_rows (restrict 184-06's
  required-config_projection_hash branch to feature and kernel).
- Every economic member of a family and of a book pins the same cutoff (refused at load, 184-REVIEWS row 8).
- Add both new field names to `_OPTIONAL_MEMBER_FIELDS`-style dump dropping (unset keys dropped from the input dict) so every
  pinned spec hash is unchanged (`test_spec_hashes_pinned.py`).

## snapshot.py (build_panel)

- New keyword `economic: tuple[tuple[str, ...], datetime] | None = None` (series ids, cutoff K). Inside the pool `try`: fetch with
  ECONOMIC_SQL, `check_bases`, `economic_arrays`; store `extra` arrays `econ__<series>__value` and `econ__<series>__available_at`;
  manifest sub-dict `economic: {series, knowledge_cutoff: format_iso_ts(K), rows per series, basis counts per series}`.
- Refuse K later than oos_start or later than the build time; a requested series with no rows under K raises (B8a).
- Tests owed there: changing K changes the snapshot hash; rows with available_at > K are never stored.

## Verification owed at landing

repro_frozen bit-identical (vacuous until todo 746's replacement; tools/gate.py fails loudly on a research edit, correct),
full unit suite, `grep -rn economic_series_observation_current src/intelligence/research` empty, opus review (name the model).

## 184-14 (runner.py, evidence.py) owed, with what is already built

Built here, closure-free: `economic_inputs.shift_one_session(available_at, dst_closes_at, dst_session_days)` (the pure
`-k shift_calendar` transform; each release moves to the calendar close of the session after its first eligible row) and
its tests. `economic_on_clock` raises when a read cell would have a negative age (session days earlier than the closes).
Owed in the closure batch: the runner economic branch (member dispatch on the book clock, `_economic_shift_test` rerunning
E17 on `shift_one_session` output, S3 `check_alignment` over the returned idx, explicit economic refusal in real and
exploration mode before `admit`), `shift_test=` in `evidence_record`, a supplied snapshot must match the spec-pinned cutoff,
and the pending todo for the economic E17 battery cell with its PRIORITIES row (file at landing, next free number then).
