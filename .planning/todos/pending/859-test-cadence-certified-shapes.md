---
objective: O1
status: pending
priority: P1
filed: 2026-12-26
source: owner 2026-12-26, relayed by the chief, "so we need to architect that more refactor and refine the process"
claimable: false
---

# Test cadence: certified test shapes and a synthetic screen

Absorbs 669, 634, 752, 797.

**This is a condition, not a phase.** A battery for a test shape is built only when a named idea that needs it has passed the
power and cost screen (lead ruling 2026-12-30). Until then only the two boxes under "Now" are open work. Nothing 442 imports
changes before its read.

## What it gets us

One spec-driven battery per test shape instead of a module per idea, passes bound to the code they depend on, and a power and
cost screen before any look is charged. The unit of a counted test is a combined book of published members (lead ruling
2026-12-30). [Design](../../../docs/plans/2026-12-26-test-cadence-design.md). The design finds all three stored family passes stale,
so no todo cites one as a pass.

## Now

- [ ] Due now that step 1 is done: the precedent term's synthetic kill test, once, as pinned in its
      [design](../../../docs/research/intel-precedent-engine.md) (no look; heavy slot unless the lead names it light).
- [ ] The weekly line reported under K1.3 and K1.4.

## Later

- Question 1: not ripe; it loosens a gate, so it is the owner's. Gate: the 614 closure moves have landed (2027-01-01, lead).
- Question 2 waits for the bounds table.
- Question 3: its old reason is gone (442 parked; slow signals alone cover costs). Gate: 847 names a slow input that passes its
  simulation; then the lead decides and asks the owner with new wording. The stop stands (2027-01-01, lead).
- Question 4: closed, no. A larger Part C is declared when needed (2027-01-01, lead).
- Question 5: closed, answered: daily before intraday (owner 2026-12-24).
- Question 6: not ruled for all tests. The next book's spec names its target, the blend's mid-session fill being the default
  (the window costs more than the close and misses the first hours, part of that design). A different target goes to the owner
  with that book. `research.md` is unchanged until then; certified null cells stay a condition (2027-01-01, lead).
- [ ] Step 2, only when a named idea that needs it passes the screen: `null_battery_daily_shape.py` and its test, equal on fixed
      seeds to the three modules it replaces.
- [ ] Step 3 (rule A): spec passed through the driver and gates, the Part C hash unchanged.
- [ ] After a yes to question 1, step 4: family code hashed by definition.
- [ ] Step 5 (rule A): the three per-idea batteries, their tests and the stale passes deleted; the seasonality module
      stays until the two captures that run it are replaced.
- [ ] After a yes to question 3, step 6: Parts A and B of the persistent route ("From 669" below).
- [ ] Step 7: bounds table and allow-list written, question 2 asked, corners run once.
- [ ] Step 8: first batch from one snapshot, one ledger entry and one selection read.
- [ ] Lead ruling 2026-12-26: the next certificate after 442's covers the construction that would trade (eligible names, names per
      side, costed trading rate, borrowable shorts from todo 860); the bounds table states it.
- [ ] Edge lane (from closed todo 852): one session holds it and delivers one preregistration draft with every look declared.

The read rule for the look of ledger 2026-12-26f is in [442](../deferred/442-attempt1-single-family-and-pod-books-e17-memory-rule.md): it binds
only once it is in the filed registration entry, before the read.

## Refused today

| What | Refused until |
|---|---|
| The eleven failing persistent cells listed under "From 669" | each holds, or an owner ruling |
| Residual momentum and `reversal_5_skip1` | the 547 hold is met |
| Books over a daily series, `rk_vwap_dev` members | their boxes under "From 669" close |
| A book with a calendar member | the binding under "From 634" is built (it fails loudly today) |
| 187-08 ridge and kappa books | the certificate is made again ("From 752") |
| Economic members | a battery cell and a certificate exist ("From 797") |

## Done when

A new daily price book goes from its spec to a counted result with no new battery module, and a second idea runs on a
certificate it did not build.

Old text: `git show fe1ec86f3:.planning/todos/pending/859-test-cadence-certified-shapes.md`.

## From 669: the horizon-5 stored-feature route

The route landed (99a1b527c, migration 624, `select_books` refuses an unattested horizon). Its Part C belongs to 442. Gate: before the
H-B low-risk family registers (its row is in `docs/ideas/2026-12-04-post-sweep-hypothesis-queue.md`; ledger 2026-11-28a). Parts A and B
wait for a yes to owner question 3 (rule A: a pass edits pinned files).

- [ ] Parts A and B (seed bases 23M and 24M, 21M and 22M): ledger draft 2026-11-27b was never appended; the owner confirms
  it, then they run as heavy jobs (run sheet below;
  the draft is `docs/research/draft-ledger-2026-11-27b-persistent-battery-second-look.md`), then `bind_battery_pass.py`.
- [ ] E17 for books over daily series, and B3 power.
- [ ] From todo 588: the static-mean and time-of-day stress cells cannot fail by construction (dollar-neutral weights and the
  lagged cell mean remove them), so either the static gate certifies nothing and is deleted, or real panels carry a
  static component the cells do not model. Decide with a measured real-data example.
- [ ] From todo 588: the two `rk_vwap_dev` certificates stay withheld. Rebuild the volume-basis proof (tag
  `archive/588e-volume-basis-2026-11`) only when a preregistration names an `rk_vwap_dev` member.
- [ ] Members with memory: the certificate's memory bound is blind to builder-windowed pass-through columns (declared 0,
  true window 21 to 252); take the true window or refuse them before any new certificate.
- [ ] (586) The persistent battery's failing gating cells must hold: f1d_tau60, f1d_tau200, f1d_static_tau200, f5m_tau200, f1d_s5_tau200, f1d_s21_tau5, f1d_s63_tau5, f1d_s63_tau60, f1h_s21_tau5, rk_price_percentile_w126_1d, book1h_f1d_tau200. Members on those routes stay refused until then; the recovered statistic is on main (`hac_persistence.py`).
- [ ] (547) Owner hold, S1 drift: the daily residual momentum members and `reversal_5_skip1` are not certified (S1 leaks a per-name drift); no real run of that family before an S1 from the rebuilt table and a fresh pre-registration with a new seed base.
- [ ] (547) Books over a daily series still use the original statistic; close before one exists. B3 power still open.
- [ ] Todo 547 options A or B for the reversal book, decided before H-B registers.
- [ ] Disclose in draft 2026-11-27b item 10 and in the H-B registration: a refused persistent attempt is written failed with no series, which is a charged gap, and `select_books` then refuses the whole vintage until it is resolved.

The 547 hold also stands as a prerequisite in [847](847-next-tradeable-daily-book.md). Each box is closed by a passing cell, a recorded
refusal or an owner ruling. Settled by ledger 2026-11-28a: the E21 clean-data lift extends to feature-vector families by
materiality, persistent members leave vintage 1 if a part fails, and the H-B attested count is 6 (no exploration look; a second
persistent family reruns Part C first).

### Parts A and B run sheet

Seeds and pass rules are declared in draft 2026-11-27b; copy them verbatim into the lead record before the first run. Heavy, one at a time, under `setsid` with the DIMM watchdog (`ic_sweep_launch.sh battery` runs only the StepM driver; for `e17_null_battery.py` reuse `run_guarded` from `scripts/ops/guarded_run_common.sh` as `family10_block2_rerun.sh` does). `$V` is the main checkout's `.venv/bin`.

- [ ] Smoke (timing only, discarded): `$V/python scripts/research/e17_null_battery.py <scratch>/h5_smoke.json --battery src.intelligence.research.null_battery_persistent_h5 --cells f1d_h5_tau200 --sims 20 --workers 4 --seed-base 1`
- [ ] Part A (rerun of the failed horizon-1 cell): `--battery src.intelligence.research.null_battery_persistent_adjusted --cells f1d_tau200 --sims 1000 --workers 4 --seed-base 23000000`, then `--seed-base 24000000`.
- [ ] Part B (h5 route, 7 cells): `--battery src.intelligence.research.null_battery_persistent_h5 --sims 1000 --workers 4 --seed-base 21000000`, then `--seed-base 22000000`.
- [ ] Only after A and B pass: one commit adds `null_battery_persistent_h5.candidate_certificate()` to `null_battery_persistent._REPORT_PASSING` and the passed stress cell to `null_battery_persistent_h5.PASSED_STRESS_CELLS`, citing the records.

Full handoff text: `git show 9bc8020be:docs/research/handoff-669-656-landing-2026-11-27.md`. Design and member tables:
`git show 940b5d2fa:.planning/todos/pending/669-shared-horizon-5-1d-feature-route-in-the-runner.md`.
Old text: `git show fe1ec86f3:.planning/todos/pending/669-shared-horizon-5-1d-feature-route-in-the-runner.md`.

## From 634: session dates for calendar members

Gate: the first book with an H-C member; not before any book registration that contains one. `runner._member_fn` binds
`session_dates` for a member marked `needs_session_dates` (the H-C members in `families/seasonality.py`).
`synthetic._member_stack` (power calibration) and the member stack in `runner.run_book` do not, so such a book raises a
TypeError at the power calibration step. Checked 2026-12-31: still so. It is a known loud failure, and no book holds such a
member today.

- [ ] One helper builds a member's callable for any path (the family run, the power check, the book run) and binds the dates from the
  path's own panel.
- [ ] A unit test builds a book with an H-C member on a synthetic dated panel and runs the power calibration to completion.
- [ ] `tools/gate.py` passes.

Old text: `git show fe1ec86f3:.planning/todos/deferred/634-book-and-power-path-bind-session-dates-for-calendar-members.md`.

## From 752: make the 187-08 fitted-book certificate again

Gate: a spec names a 187-08 ridge or kappa book. `research/certificates/e17_fitted_books.json` is stale (the combiner moved), so
`fitted_book_refusal` refuses any such book with "the certified code has changed". Done when a 187-08 book is admitted by a
certificate that matches the tree, or the 187-08 books are retired. The 442 certificate is a separate one.

- [ ] Rerun the 187-08 battery on a committed tree and write the certificate with `certify_fitted_books.py` (kind `ridge`).
- [ ] Add `hac.hac_total_test` to the 187-08 list (`certificate.CERTIFIED_CODE`) only with the recertification: the list and the
      certificate move together. Today only the multi-input list has it.
- [ ] (639) The new certificate notes whether its cell counts match the voided one (book memory is unchanged for every existing
      spec).

Old text: `git show fe1ec86f3:.planning/todos/deferred/752-recertify-the-187-08-fitted-book-certificate.md`.

## From 797: a battery cell for economic members

Gate: the counted reads are done and the economic input work has landed. That work (plans 184-13 and 184-14) is held as commit
a3562b395, not on main, and lands with the second stage of [858](858-macro-and-sector-regime-layer.md). The refusal and the shift test
described here come with it. The cell edits the battery and the runner, both in the persistent-hash and E17 closures.

- [ ] First pick a signal that gives the series a cross-sectional shape: a per-symbol loading fitted in-fold, an interaction with a
      feature, or a timing statistic that reads the series as a market-level exposure. An economic series is one value per row, the
      same for every symbol, so under the `centred` signal every symbol ties, the alpha is 0 on every row and the statistic is
      degenerate. Then plant the edge on the cell. Estimate: a design half day.
- [ ] An E17 battery cell for a step-function daily series (values change only at release dates, monthly and weekly cadences)
      aligned to the book clock with max-age staleness (NaN beyond `max_age_sessions`), with its null and planted calibration run
      through the battery's own path.
- [ ] The planted release-time test: the value predicts the return of the session it is released in; unshifted t large, shifted t
      collapses.
- [ ] A certificate that covers it, and `admit` accepting the economic kind. Then the real and exploration refusal is deleted and
      its test with it.
- [ ] If a ridge_multi economic book is wanted: extend the shift test to a stored stack. Until then `run_book` refuses one at the
      start.
- [ ] Record the final keys at the landing head. The shift test never feeds selection and carries no verdict.

Old text: `git show fe1ec86f3:.planning/todos/deferred/797-economic-series-e17-battery-cell.md`.
