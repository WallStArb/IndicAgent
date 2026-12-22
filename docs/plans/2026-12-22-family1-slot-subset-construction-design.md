# Family 1 slot-subset construction: the trade mask and the keep gate in the runner

Status: DESIGN 2026-12-22, nothing built. Todo 457 (deferred), todo 442 item 2, todo 801 (auction hold). Supersedes the local lane design `logs/lead/auction-hold-construction-design-1220.md` (approved by the lead 2026-12-20) where the two differ; the differences are listed in section 1. Code citations are file and line at main `cd838941f`, read with `git show`; nothing was run. Labels: READ is from code or a document; GUESS is an estimate with its basis.

## 1. End state

Family 1 is counted through the runner, not outside it. One family spec per declared series set runs in `real` or `exploration` mode and records each member's E17 statistic and return series:

- the opening slot, the closing slot and open plus close, each at keep 0.5 and 0.1, horizon 2, on the 233 names and on the 201-name replication list (todo 457 step 2);
- the auction-to-auction hold: opening slot only, keep 0.1, horizon 26 (open to close), members `same_slot_mean5` and `same_slot_mean20` (prereg `docs/plans/2026-12-19-auction-to-auction-hold-prereg-draft.md` section 4);
- per-session, per-name weights written as a content-hashed artifact beside each gated run's record (search data before 2025-12-24; the 33 tape sessions wait on the owner ruling in section 7);
- an E17 H0 battery that covers every declared (slots, keep, horizon) combination, with one pass record per combination, before any of them is charged.

Changes against the 1220 design, each found by reading `cd838941f`:

1. The runner cannot produce weights for the 33 tape sessions, so the route the lead set on 2026-12-22 for cell C ("weights from the runner", todo 457 then the counted 2b restatement) does not work as written. The sessions run from 2026-03-11 to 2026-12-03, after `alpha.validation.oos_start` (2025-12-24), and `snapshot.py` refuses any panel whose end passes it (`snapshot.py:1326-1333`). They lie inside family 1's confirmation span: E18 rule 4 and UD-20 (`docs/plans/2026-09-26-unified-research-to-production-design.md`, lines 63 and 364) keep the 2025-12-24 start for price-only families 1 and 2. The 2b declaration's line "the 2 series join the search-data StepM universe" is wrong on its face, since these are not search data. Section 7 sets out the ruling the owner has to make.
2. `battery_pass.battery_input_hash` dumps the construction block whole (`battery_pass.py:140`, `spec.construction.model_dump(mode="json")`). If the two new fields were plain fields on `ConstructionSpec`, they would enter that dump as `null` even when unset and change the input hash of every stored pass, including the 442 combined-feature pass. A serializer on `ConstructionSpec` that drops them while unset prevents this (section 4.1), and `battery_pass.py` stays untouched.
3. Only the family path is touched. The six `resolve_rule` call sites on the book path (`runner.py:2445, 2529, 3401, 3493, 3568, 3795`) stay as they are, because `BookSpec` refuses the new fields.
4. The battery scores every declared combination on each simulated panel, so one run covers all of them (section 8), in place of one battery run per combination.

## 2. What exists outside the runner, and what the runner lacks

Outside the runner (exploration, voided rows, real exposure):

- `scripts/research/family1_conviction_gating.py:51` `gated_weights(alpha, vol, keep, coverage_floor, direction)`: centred rank over vol, names strictly between `keep` and `1 - keep` in rank fraction dropped (line 79), each side scaled to 0.5. This is the definition the counted runs must reproduce.
- `scripts/research/family1_slot_profile.py:47` `subset_rows(name, bars_per_session)`: signal rows per subset (row 25 the opening slot, row 23 the closing slot). It scores with `memory_sessions=m.slot_history_sessions` (line 128), not with `timing.e17_memory`; the counted runs use the runner's memory.
- `scripts/research/family1_liquid_close.py`: the liquidity groups; not part of this build.

In the runner at `cd838941f`:

| Need | Where it would go | What is there |
|---|---|---|
| Keep gate | a `ConstructionRule` (`construction.py:34`, protocol with `weights`, `returns`, `reads_plan`) | `RankVolNeutral` (`construction.py:79`) at keep 0.5 only; `resolve_rule` (`construction.py:160`) knows five names |
| Slot-subset trade mask | after `_trade` (`runner.py:1878`) in `run_family` (`runner.py:2071`, mask built at 2182) | every valid scored row is traded |
| Spec fields | `ConstructionSpec` (`spec.py:296`) | no `keep`, no `trade_slots`, and no `_OPTIONAL_CONSTRUCTION_FIELDS` tuple (the others are at `spec.py:698-732`) |
| Open-to-close target | `panel.forward_returns` (`panel.py:166`) with `horizon = bars_per_session` | present: `_forward_returns_close_exit` (`panel.py:206`) ends any exit that would pass the session's last bar at its final close |
| Battery routing | `static_gate` (`runner.py:1994`) reads `NULL_BATTERY` from the family module | family 1 names `null_battery` (`intraday_periodicity.py:35`); no battery scores a slot subset or a keep |
| Per-name weights output | none | `contribution.py` is member attribution for S8 books (design 13), not per-name weights; there is no `run_spec.py` |
| Weights past oos_start | none | refused at snapshot build |

## 3. Slot definitions, UTC and DST

- The panel is the 15m grid, 26 rows a session, stamped at bar start and anchored on the NYSE session (`nyse_sessions`, America/New_York). A slot is a row index inside the session, never a UTC clock time, so daylight saving changes nothing: slot 0 is 09:30 to 10:00 New York time whether that is 13:30 or 14:30 UTC.
- Slot j covers rows 2j and 2j + 1. Its alpha is placed on row `d * 26 + 2j - 1` (`place_slot_alpha`, `intraday_periodicity.py:49`), the bar before the slot. Slot 0's row is the previous session's row 25; slot 12 (15:30 to 16:00) is row 23.
- `trade_slots: [j, ...]` names slots by this index. The mask is true on `row mod 26 == (2j - 1) mod 26` for each listed j. Validators: integers in `[0, bars_per_session / 2)`, strictly increasing, no duplicates, non-empty.
- Half days (13:00 close, 14 traded bars): rows 14 to 25 have `valid` false (`panel.py` line 5 docstring). A slot 0 entry the session after a half day has no placement row, so that session carries no position. This is the same rule the lead set for the restatement (2026-11-30 excluded because 2026-11-27 has no row 25), and it falls out of the mask with no code. The closing slot on a half day has no row 23 and is not traded. The hold entered on a half day exits at the 13:00 close through the close-exit rule.
- Targets: horizon 2 from row 23 ends at the session's final close (the close-exit rule); horizon 26 from any row ends at the next session's final close, so on slot 0's row it is `ln(close_last(s+1) / open_first(s+1))`. Executable returns only: entry at an open, exit at an open or the session close, never close to close.

## 4. The construction rule and the spec fields

### 4.1 Spec fields

`ConstructionSpec` gains two optional fields:

```
keep: float | None = None          # 0 < keep <= 0.5; None means no gate
trade_slots: tuple[int, ...] | None = None
```

- `spec.py` gets `_OPTIONAL_CONSTRUCTION_FIELDS = ("keep", "trade_slots")` beside the other `_OPTIONAL_*_FIELDS` tuples, and `ConstructionSpec` gets a wrap-mode `model_serializer` that deletes each key in that tuple whose value is None. Every `model_dump` of a construction block then omits the unset fields: the family canonical form, the book canonical form (`BookSpec` shares `ConstructionSpec`) and `battery_input_hash` (`battery_pass.py:140`). `_family_dump`, `_book_dump` and `battery_pass.py` need no change. Without the serializer, every recorded spec hash and every stored pass hash moves. The serializer touches none of the names the e17 keys hash in `spec.py` (`resolve_member`, `_check_member_path`, `MEMBER_PREFIX`).
- `keep` set to 0.5 is refused by the validator. It would be a second spelling of the ungated rule with a different spec hash, which is a free look.
- `trade_slots` requires `family` to be `intraday_periodicity` (checked in `_check_spec_tree`, `runner.py:1677`), since slot indices mean nothing on another family's rows. `keep` is allowed with `name: rank_vol_neutral` only.
- `BookSpec` refuses either field with a validator error (lead ruling 5, 2026-12-20). A book is never silently ungated.

### 4.2 The rule

New module `keep_gate` in the research package (not yet written), pure numpy:

- `keep_gate_weights(alpha, vol, *, keep, coverage_floor, direction) -> (weights, has_position)`: the `gated_weights` definition, average ranks over ties, no per-side minimum, an empty side or fewer than `coverage_floor` valid names gives no position.
- `KeepGated`: implements `ConstructionRule` (`reads_plan = False`), wrapping the rank arm.
- `resolve(spec, bars_per_session) -> ConstructionRule`: returns `construction.resolve_rule(spec, bps)` unchanged, the same object, when `keep` is unset, else `KeepGated`.
- `slot_rows(n_rows, bars_per_session, slots) -> np.ndarray[bool]`: the mask of section 3.

Runner seams, family path only: `_shift_diagnostic` (`runner.py:1971`) and `run_family` (`runner.py:2193`) call `keep_gate.resolve` in place of `resolve_rule`; `run_family` narrows `trade` after line 2182 with `trade &= keep_gate.slot_rows(...)` when `trade_slots` is set. No function the e17 keys hash by name changes (`compute_residuals`, `_s1_input`, `compute_members`, `_member_fn`, `member_input`, `_vol`, `overlap_sessions_for`). Weights stay computed on every row; the mask decides which rows are scored and turned over.

The load-bearing property: with both fields unset, `keep_gate.resolve` returns the identical rule object and the trade mask is today's, so every existing spec runs the same arithmetic.

### 4.3 The battery input hash

`battery_pass.py:140` is unchanged; the serializer in 4.1 does the work. A test recomputes `battery_input_hash` for every spec with a stored pass and requires each value unchanged. A gated spec hashes differently from family 1's, because keep and slots appear in its dump, so no gated spec can match an ungated pass.

## 5. Keep gate semantics and no lookahead

Every input to a weight on row t is known at the close of row t:

- `alpha` on slot j's row is the mean of the name's slot-j residual returns over the previous `window_sessions` sessions (`same_slot_mean`), ending before the slot traded.
- `vol` is `_vol` over the trailing `vol_window_sessions` of residual bar returns up to row t.
- Ranks and the keep cut are taken across names on row t only. The gate never reads the target, a later row, or a full-span statistic (no span-wide rank fraction, no span-wide dispersion threshold; the outside script's `dispersion` output is a diagnostic and is not carried in).
- S1 residuals are the runner's walk-forward fit (`compute_residuals`); the hold reaches it with `horizon = 26`, which lengthens the S1 lag (`fwd_span` 27 rows) through the existing code.
- E17 memory for the hold: `e17_memory(slot history, 26, 26, 20)` = 20 sessions; the weight on session s's last row reads sessions s - 19 to s and `fbar_L` reads below s - 20 (READ, 1220 design section 3).

A test feeds a panel whose target is replaced by noise after row t and requires the weights through row t unchanged.

## 6. Per-session, per-name weights

When `keep` or `trade_slots` is set, and only then, `run_family` writes an `.npz` for each member beside the run's working directory and records its sha256 on the run record. Ungated specs, the two committed captures among them, get no file and no new record field, so the record shape does not change and the no-op property holds (test 4 asserts it). The file holds:

- `timestamps` [rows traded], `symbols` [names], `weights` [rows traded, names] float64 (NaN where no position), `member`, `spec_hash`, `snapshot_hash`, `code_commit`;
- only the rows the trade mask keeps, so the hold writes one row a session (233 names x 3,767 sessions is about 7 MB a member);
- written in every mode for a gated spec, synthetic included, so the new capture's replay covers it. It is output, not input: nothing reads it back in the runner.

This is what lets the restatement reprice entry: P&L at the cross is the weights times the cross-priced target, computed by the restatement script from this file and the scan rows.

## 7. The 33 tape sessions: an owner ruling before any build

The weights for 2026-03-11 to 2026-12-03 need a panel past oos_start, which `snapshot.py` refuses. Family 1's confirmation span starts at 2025-12-24 (E18 rule 4, UD-20: price-only families 1 and 2 "keep the 2025-12-24 start"; prereg section 5 repeats it and calls a later start "a stricter ledger choice"). So the tape sessions are confirmation data. Even weights alone read 2026 slot returns, because those are the signal's inputs. The 2b restatement as declared therefore spends part of family 1's one confirmation span before the book is frozen. It is not a free read.

Recommendation: do not run 2b on the current rule. The owner rules one of two things, and this design builds nothing for the 33 sessions until that ruling:

- Park 2b. This is the recommendation. Its expected t is 0.36, so it can only size the entry-price effect on 33 sessions, while it costs confirmation data and the oos guard. The entry-price question is answered in the forward span itself, where the forward runner prices at the crosses.
- Run 2b and move family 1's forward start past 2026-12-03, recorded in the ledger as the stricter choice. The confirmation then waits for later data.

Only if the owner rules the second option is the mechanism built, as step 4 of section 13:

- `snapshot.build` takes an optional `forward_read: Path` (a ledger entry file). With it set, the end may pass oos_start only when the file exists, names the spec hash being run, records the new forward start, and quotes the owner's words with a time. Its sha256 goes into the snapshot manifest. `oos_start` is never written. With it unset, the guard behaves as it does today.
- A `forward_weights` mode computes S1 residuals, members and weights, writes the section 6 file, and refuses to compute the target, the timing statistic or any P&L. It writes no `research_run` row; the ledger entry is the record.
- The 2 series are recorded as a disclosed read of 2026 data, not as members of the StepM universe of search data before 2025-12-24. The 2b declaration (`logs/lead/auction-hold-2b-declaration-DRAFT-1222.md`) is corrected before it is filed.
- `snapshot.py` changes, so an Arm 1 `ic_sweep_recheck --replay-head` report is owed at that head (section 11).

## 8. E17 H0 coverage (todo 442 item 2)

New module `null_battery_slot_subset` in the research package (not yet written); `intraday_periodicity.py` stays pointed at `null_battery` for ungated specs, and `runner.static_gate` routes a spec with `keep` or `trade_slots` set to the new module (a name check before the `NULL_BATTERY` lookup, so the family module is not edited and family 1's e17 closure is not touched).

- Cells: family 1's twenty `null_battery.scenarios()` (`null_battery.py:265`), same names, same order, so seeds by position are unchanged.
- Null: H0 as family 1's battery defines it per cell (no cross-sectional predictability of the residual slot return; the `s1` cells send synthetic prices through `runner.compute_residuals`, here at the configuration's horizon).
- Configurations scored on each simulated panel, inside one simulation, so the panel draw and the S1 fit are shared and no extra random number is drawn: slots {[0], [12], [0, 12]} x keep {None, 0.1} at horizon 2 (keep None with a slot mask is the ungated slot subset; the mask alone changes the tested series), plus [0] at keep 0.1 at horizon 26. Seven configurations, each with both members.
- Pass records: one per configuration, each with its own `battery_input_hash`; a configuration not declared here has no pass and is refused, never charged.
- Simulations: 1,000 per cell, the driver's default (`scripts/research/e17_null_battery.py:338`, `--sims 1000`), the same count family 1's battery runs; 20,000 in all, each scoring 7 configurations x 2 members. Pass rule unchanged from `battery_pass` (pooled rejection rate at most 0.06, no cell failure).
- Static sizes: `static_gate()` returns family 1's gate under the new battery's name; static sizes are a property of the panel.
- Cost, GUESS: the hold configuration's target needs a second residual horizon, so a simulation runs two S1 fits. Basis: twenty cells x 1,000 simulations of about 1,500 sessions x 60 names; scoring seven configurations is cheap next to panel generation and S1. Estimate 3 to 12 hours at 4 workers in the heavy slot. Time one plain cell and one `s1` cell before asking for the slot, as the lead ruled 2026-12-20.

### Pass rule per configuration

Not declared and not live: the lead files the ledger entry and the owner confirms before any slot-subset battery runs. It keeps the 1 percent familywise false-failure target over a configuration's own 96 checks, the same target family 1 holds over its 33, and follows the method of ledger entry 2026-12-21c. Against the joint rule as first written (672 checks at family 1's per-check bounds) it is a loosening: the per-check bounds rise from 75 to 77 at 0.05 and from 22 to 24 at 0.01, a 6 percent oversized configuration passes 96 checks with probability 0.659 instead of 0.439, and a pass says nothing about the sibling configurations. The ledger entry therefore counts as loosening a pass rule and needs the owner's confirmation before any slot-subset battery runs (opus review of 376db8089).

Owed at landing (opus review of 376db8089, none changes a result by itself):
- Record the arms judged and the bound quantile in the pass record's `binding`, so a passed slot-subset record says it was judged per configuration. Today it keeps the driver's joint `failures` list and 75-bound rows.
- The driver (`scripts/research/e17_null_battery.py`) prints SIZE FAILS and exits 1 for a run that `battery_pass` admits under the per-configuration rule. Make the driver's exit and message agree with the pass rule, or document that a chain reads `battery_pass`, not the exit code.
- Boundary tests at the other two levels (24 passes and 25 fails at 0.01; the matching pair at 0.00167), not only at 0.05; replace the arms-None comparison test, which compares a call with itself, by frozen expected outputs for the stored records.
- `bind_battery_pass.py:98` names the file `{family}_{date}.json`: binding seven configurations of one family needs a configuration name in the file name (or `--out-dir` per configuration), or the second same-day bind is refused.
- Rerun the gate at the landing head. The last pass (2026-12-22 23:30Z) was at a local, unpushed merge of `2b7f9ffac` onto main `95c4d7d97` (`152249f12`): lint env, unit (`--workers 4`) and the replays of captures `13a8247b3f76` and `1bee60d66539` passed; the e17 combined key and the three stored `battery_input_hash` values equalled those at `cd838941f`. Capture `d994d82fd102` is new on the branch, so this run did not replay it.
- Disclose the coverage waiver in the landing body: `src/intelligence/research/battery_pass.py:235,292,322,495;src/intelligence/research/keep_gate.py:0;src/intelligence/research/null_battery_slot_subset.py:0;src/intelligence/research/runner.py:1994,2070,2255;src/intelligence/research/spec.py:307,315,430,592,731`. The `battery_pass.py` lines are the code that judges passes (`config_arms`, `problems`, `make_record`, `require`); no capture runs them. Line numbers are merge-base numbers, so take the string the landing gate prints.

The joint rule (family 1's bound quantile 1 - 0.01 / 33 applied to all seven configurations) would judge 7 configurations x 2 members x 16 gating cells x 3 levels = 672 checks at a quantile built for 33. Each configuration is a separate book test, so each is judged on its own arms only: 16 gating cells x 2 members x 3 levels = 96 checks, bound quantile 1 - 0.01 / 96 = 0.9998958, so each book test keeps the 1 percent familywise of E17. A failure in another configuration's arms does not block this one. Each configuration's pass record still binds its own input hash, and the battery's diagnostic cells still never gate.

All numbers below are computed with `scipy.stats.binom` (`binom.ppf` for the bounds, the function the driver uses at `scripts/research/e17_null_battery.py` line 110; `binom.sf` and `binom.cdf` for the tails), 1,000 simulations, levels 0.05, 0.01 and 0.00167. None is measured on a battery run. The method reproduces the ledger's own figures for the combined-feature certificate (11 gating cells, 33 checks): bounds 75, 22, 8; familywise false failure 0.0065 at quantile 1 - 0.01 / 33 and 0.212 at 0.99; pass probability of an oversized book 0.754 and 0.082 (6 percent), 0.953 and 0.441 (5.5 percent).

| Quantity (computed) | Value |
|---|---|
| Bounds at quantile 1 - 0.01 / 33 (family 1's present rule) | 75, 22, 8 |
| Bounds at quantile 1 - 0.01 / 96 (per configuration) | 77, 24, 8 |
| False failure of ONE configuration, 96 checks, per-configuration bounds, exact integer tails | 0.0064 (nominal ceiling 0.01; independent checks at the nominal quantile 0.00995) |
| False failure of ONE configuration, 96 checks, family 1's bounds 75, 22, 8 | 0.019 |
| False failure of ALL SEVEN under the joint rule, 672 checks, family 1's bounds, exact integer tails, independent checks | 0.124 |
| Same, nominal quantile: Bonferroni ceiling 672 x 0.01 / 33 | 0.204 |
| Same, nominal quantile, independent checks 1 - (1 - 0.01 / 33)^672 | 0.184 |
| False failure of all seven if each is judged per configuration, any one failing | 0.044 (exact tails), the price of asking seven separate questions |
| Probability a configuration oversized by 6 percent passes (true size 6 percent at 0.05, the other two levels scaled by 1.2, as in 2026-12-21c) | 0.659 per configuration rule; 0.439 under family 1's bounds on the same 96 checks; 0.003 that all seven pass under the joint rule |
| Same at 5.5 percent (scale 1.1) | 0.944 per configuration rule; 0.869 under family 1's bounds |

Parameters of the oversized-book rows, the same as 2026-12-21c: a check passes when its rejection count is at most the bound, the count at level a is Binomial(1,000, 1.2 a) for 6 percent (1.1 a for 5.5 percent), and the checks are treated as independent (a product of per-check pass probabilities). The simulated panels are shared across a cell's arms and configurations, so the checks are positively dependent, and the real false failure and pass rates differ from the independent values; shared panels make the false-failure rate lower than the independent figures. That is a statement about direction, not a measurement.

What it gives up. A configuration whose statistic over-rejects passes more often than under family 1's bounds (0.659 against 0.439 at 6 percent). The rule trades that for a false alarm on a sound configuration of 0.0064 in place of 0.019.

## 9. Keys and closures

Values: persistent `cb9f083894cd`, rebuild `d994d82fd102`, e17 combined-feature `fc1ee3ddb8ed` at `cd838941f` (lead's figures). Family 1's e17 key was `c909f4fd08cb` at `ebfd809c7` and is re-measured at `cd838941f`. Membership below is READ from the closure measurement at `ebfd809c7` (`logs/lead/auction-hold-closure-measure-1220-ebfd809c7.txt`): `runner`, `snapshot`, `spec` and `battery_pass` are hashed by named functions only in the e17 keys and whole in the persistent key; a new module enters a closure only through a module already in it.

| File | Change | persistent | e17 combined, e17 family 1 | rebuild | ic_measure jobs |
|---|---|---|---|---|---|
| `spec.py` | two fields, tuple, two drops, helper | moves (whole) | unchanged if no named function changes; measure | no | no |
| `runner.py` | two call sites, mask, weights file, mode, routing | moves (whole) | unchanged (seven named functions untouched); measure | no | no |
| `battery_pass.py` | none (serializer in `spec.py`) | | | | |
| `snapshot.py` | `forward_read` argument, only if the owner rules for 2b (section 7) | measure | opaque by name; measure | measure | measure |
| `keep_gate.py` (new) | | enters via runner | enters only if a named function imports it; expected no | no | no |
| `null_battery_slot_subset.py` (new) | | enters via runner's routing | expected no | no | no |
| `construction.py`, `portfolio.py`, `timing.py`, `panel.py`, `null_battery.py`, `families/intraday_periodicity.py` | none | | | | |

Frozen closures the build must not move while they are live:

- The 442 E17 battery launching at `cd838941f` hashes the e17 combined-feature closure: 74 modules at `ebfd809c7`, including `construction`, `portfolio`, `book`, `timing`, `transforms`, `legs`, `factors`, `panel`, `guards`, `evaluate`, `null_battery`, `synthetic`, `horizon`, `membership`, `static_sizes`, `null_panels`, `null_battery_combined_features`, `combiner`, `combiner_multi`, `families.intraday_periodicity`, and the named functions of `runner`, `spec`, `snapshot`, `battery_pass`. The battery runs from the shared checkout, so no file in the checkout is touched.
- Part C (the persistent StepM attestation, redeclared at the key-move head) hashes the persistent closure: 119 modules including `spec.py`, `runner.py`, `evidence.py`, `battery_pass.py`, `power.py`, `certificate.py`, `statistics/stepm.py` and `stepm_persistent.py`, whole. This build moves the persistent hash. The brief places the landing after the 442 counted read and the key-move batch. This design departs from that and recommends landing inside the key-move batch, because the batch is the one point where the persistent hash moves anyway. The two choices cost:
- Inside the batch: Part C's head waits for build steps 1 to 3 and their opus review, about 1.5 builder days (GUESS).
- After the batch: the persistent hash moves a second time, so Part C reruns again (two blocks in the heavy slot).
If the batch is ready before steps 1 to 3 pass review, it lands without this build, and the second option applies.

Prebuild: a detached worktree off `cd838941f` on `wip/457-slot-subset` (`git worktree add --detach`, then a branch), never the shared checkout; `/home/bg/dev/indicagent/.venv/bin/pytest -n 0 -p no:cacheprovider`. Before the first edit, run the 1220 closure script at the branch base and record the keys; after each step, again. At landing the branch rebases onto the key-move batch's head, re-measures, and the pin entry records before and after.

## 10. Migration and APR

None. `keep` and `trade_slots` are preregistered spec values (APR-exempt: pre-registered design constants, changed only by a new spec hash). `SLOT_BARS` stays the member's definition. The battery's simulation count is the module constant family 1's battery already uses. The forward read writes a ledger file, not a table. If the builder finds any numeric in the new modules that is neither a definition nor a spec value, it goes to APR in the same commit.

## 11. Determinism proof

1. Keys before the first edit (section 9).
2. `.venv/bin/python tools/gate.py` from the branch worktree after each step: both committed captures (`research/captures/13a8247b3f76`, `1bee60d66539`) replay bit-identical through the merge base's `replay.py`. They exercise the ungated path, which is the no-op property.
3. Changed-line coverage: add one capture that runs `run_family` in synthetic mode on the hold spec and on [0, 12] at keep 0.1 horizon 2, so the gate, mask and weights file lines are replayed, not waived. A waiver only for the `forward_weights` refusal branch and the `forward_read` guard, each with its reason (no capture may read past oos_start).
4. Only if step 4 is built (owner ruling, section 7): `snapshot.py` is edited, so an Arm 1 `ic_sweep_recheck --replay-head` report taken at the branch head is passed as `--arm1-report`.
5. No new random draw; average ranks make weights independent of name order (test 3).
6. Spec hashes: the new fields are in `_OPTIONAL_CONSTRUCTION_FIELDS`, so `tests/unit/research/test_spec_hashes_pinned.py` holds unchanged.

## 12. Test plan

1. Spec: every pinned family and book spec hash unchanged; fields absent from both canonical forms and from a bare `ConstructionSpec.model_dump` while unset; validators refuse keep 0, keep above or equal to 0.5, slot out of range, unsorted or empty slots, slots on another family, either field on `BookSpec`.
2. Battery input hash: recomputed for every spec with a stored pass, unchanged; differs between keep set and unset.
3. Weights: `keep_gate_weights` equals `family1_conviction_gating.gated_weights` row for row at keep 0.1 and 0.3 on random panels with NaNs and ties; name permutation commutes; empty side and coverage floor give no position.
4. No-op: family 1's spec through the new seams gives the same weights, trade mask, timing series and run record keys, bit for bit, with no weights file; `keep_gate.resolve` returns the same object.
5. Mask: rows for [0], [12], [0, 12] on 26 rows and on 8 rows; a half day followed by a session gives no slot 0 position.
6. Target: synthetic panel with a half day; the 26-bar target on row 25 equals `ln(close_last(s+1) / open_first(s+1))`, the 13:00 close on a half day, NaN on the panel's last row.
7. No lookahead: noise after row t leaves weights through t unchanged.
8. Memory: `e17_memory` for the hold spec is 20; `select_books.horizon_sessions` is 1; the stored series ends with one trailing zero and passes `last_session_refusals`.
9. Routing: a gated spec is refused on family 1's pass and admitted on its own configuration's pass (fake records); an undeclared configuration is refused.
10. Battery: `scenarios()` equals family 1's names in order; one simulation scores seven configurations and draws the same random stream as an ungated one.
11. Weights file: written in synthetic mode for a gated spec only, sha on the record, one row a session for the hold.
12. Forward read (only if step 4 is built): `snapshot.build` past oos_start refused without `forward_read`, refused with a file missing the spec hash or the quote, accepted otherwise (no DB: the guard is tested on its pure check); `forward_weights` refuses target and timing.

## 13. Build order

Each step is one builder session (sonnet), on `wip/457-slot-subset`, gated by its tests, ruff, black, `tools/check_glossary.py` (glossary entries for `keep gate` and `trade slot` land in step 1) and `tools/gate.py`.

1. Spec fields, `_OPTIONAL_CONSTRUCTION_FIELDS` and the `ConstructionSpec` serializer, `keep_gate.py`; tests 1 to 3, 5, 7. Gate: every pinned hash unchanged.
2. Runner seams (two call sites, mask, routing stub that refuses), weights file, the new capture; tests 4, 6, 8, 11. Gate: `tools/gate.py` green, keys measured, e17 keys unchanged.
3. `null_battery_slot_subset.py`, routing live; tests 9, 10; time one plain and one `s1` cell. Gate: the cost guess replaced by the timing; opus review of steps 1 to 3 (they move a gate and a run start).
4. Not built unless the owner rules to run 2b with a later forward start (section 7). If so: `snapshot.py` argument and `forward_weights` mode; test 12; Arm 1 report. Gate: opus review; nothing run past oos_start before the ledger entry exists.
5. Landing: rebase into the key-move batch after the 442 counted read, full suite, `tools/lint_env_check.sh`, keys before and after in the pin entry. Then the battery in the heavy slot, then the counted runs in the order of todo 457 and prereg section 6. The 33-session read happens only on the owner's ruling in section 7.

## 14. Risks and silent failures

- A serializer that fails to drop a None field moves every recorded spec hash, or stales every stored pass, the 442 pass included. Tests 1 and 2 are the guard; they must read the stored records, not a fixture.
- `keep_gate.resolve` returning a new but equal rule object breaks nothing visible and voids the no-op proof's meaning; test 4 checks identity.
- The mask built from a clock time in place of a row index would drift an hour across DST and pass every test on a single-season fixture. Slot rows come from row index only.
- A half day shifting row numbering: the grid keeps 26 rows a session with invalid rows; a panel loader that compacts them would move every slot after a half day. Test 5 pins it.
- The battery scoring seven configurations could draw extra random numbers if a configuration resamples; then seeds by position shift and every cell's null changes. Test 10 compares streams.
- Keep 0.1 on 20 valid names holds 2 names a side (disclosed in the prereg); a row with ties at the cut can hold more on one side. Not a defect, but the battery must see the same ties: it uses the production function.
- The 33-session read is the largest hazard. Under the current rule it spends family 1's confirmation span. Running it without the owner's ruling and a recorded later forward start would contaminate the one confirmation the family gets.
- The 2b restatement has expected t 0.36: whatever it reads, it cannot confirm or kill the edge. Its use is the sign and size of the entry-price effect, nothing more.
