---
status: pending
objective: O1
priority: P1
filed: 2026-09-26
source: adopted unified design (todo 436), sections 4.1 and 4.5; Fable review items 3 and 6
---

# Attempt 1 as single-family books plus a pod book; E17 memory rule for fitted combiners

## What

1. `spec.py` `_check_book` refuses a book whose families differ in panel, horizon or factor spec,
   so families 1 (15m, horizon 2) and 2 (session legs, horizon 1) cannot share a book. Run them as
   two single-family books, then a pod book whose series is the session-level sum of their E17 D_s
   series (its own book type and attempt).
2. The runner passes `memory_sessions = max(slot_histories)` for books, which ignores a fitted
   combiner's training reach and a partial-adjustment rate below 1. Set L = member memory +
   combiner training reach + horizon-rule reach, and add ridge and kappa cells to E17's H0 battery
   before any attempt uses them.
3. Anchor combiner refits to calendar dates rather than the panel's first row, so forward runs
   refit on the same dates.

Owned by the phase 183 session (owner of `runner.py`, `timing.py`); coordinate before editing.

## Done when

Attempts 1a, 1b and 1c are runnable and the H0 battery covers fitted combiners.

## Owner decision 2026-12-05: the combined-feature book, first new research design

The owner approved this as the point of the system: after the books built from the selected cells, the first new research design is one book over every admitted daily feature at once, a regularized linear combination (ridge, walk-forward, in-fold signs), judged as one counted attempt. A combined forecast gains significance with the square root of its breadth, which is how many weak, imperfectly correlated signals become edge; the single-cell selection at the vintage bar keeps only the strongest cells. This todo's scope is that book's prerequisites, unchanged in substance: the multi-input battery certificate at the real member count (E17's memory rule for fitted books, combiner and partial-adjustment reach, with H0 cells), the spec, the registration and the run. Unpaused; it runs as soon as its certificate and battery cells are attested, beside the frozen daily residual family, which needs no build. Its results report by segment (todo 747).

## Design and plan (2026-12-06, indicagent-3b; on `wip/442-ridge-book-design` until they land)

Design and pre-registration draft: `docs/plans/2026-12-06-combined-feature-book-prereg-draft.md`. The certificate's plan: `docs/plans/2026-12-06-combined-feature-book-plan.md`. The draft's section 10 holds three owner questions (the memory standard, the missing-member rule, the combiner of the books from the selection set); the owner's veto window is open. Members: the 1d sweep's 203 recorded columns minus the four canary controls, 199.

### Scope (checkable)

- [ ] Certificate plan, tasks 1 to 5: the multi-input ridge with in-fold lambda and the missing-member rule; the 669 book-timing path taking the refit calendar; the battery module with twelve declared cells; a second fitted-book certificate keyed by combiner kind; the declared run, its smoke gate and its binding.
- [ ] Plan 2, the run: the family module and its power plant; the runner's route widening for a fitted combiner over stored features; S2 to S7 and the power replicates streamed in session blocks (the 199-member stack is 57 GB in float32); the generated 199-member spec; the registration and the real run.
- [ ] Plan 3, a methodology change: exact memory beside statistical reach in the registry (74 of the 199 members declare more than two years under the 40-e-fold float-precision rule; 396 sessions is the longest under the design's 1e-3 standard).

### Gates

- Builds ahead on a wip branch and lands in the re-pin window after the scope-all stage's compute; the certificate battery runs after todo 669's Parts A, B and C and after the counted answer, one heavy job.
- Seed bases declared in the ledger before the battery; a failed gating cell is recorded and never tuned away.
- Independent review of the spec and of every landing; the suite by exit code.
- No real-data read before the registration's ledger entry (ledger 2026-12-04b).

## Progress 2026-12-06 (indicagent-53)

Plan tasks 1 to 4 are built and reviewed on `wip/442-ridge-book` (task 4, a second certificate keyed by combiner kind with its own battery check and code list: 3fe19920f; the independent review's fingerprint gaps are fixed; the pinned keys are identical before and after). Task 5 (the ledger line, the smoke, the 208 core-hour run, the binding) is the lead's to schedule behind chain-scope-all; the 187-08 certificate's staleness is todo 752. The branch edits `timing_persistence.py`, so it lands with the 723 re-pin.
## Review 2026-12-07

An independent review of the certificate battery found five defects, fixed on `wip/442-battery-fixes` (not landed). The 208 core-hour job is the synthetic certificate battery of the `ridge_multi` combiner, not the counted run; the counted run is plan 2 (family module and power plant, runner route widening, streaming S2 to S7, the generated 199-member spec) and is unbuilt. Plan 2 must be finished before the battery runs: `combiner_multi.py`, `factors.py` and `transforms.py` are fingerprinted whole (`CERTIFIED_CODE_MULTI`), so any plan 2 edit to them after the battery invalidates the certificate and the 208 core-hours. Fixed: no launcher (the `e17-battery` mode, migration 661), a hard-coded member count and memory (read from the registry through `active_member_set()`), a certificate that did not bind member count and L, a driver that held every draw in memory and wrote once after about 25 h (per-cell files, resume, merge), and no concurrency smoke (smoke 3 in `docs/plans/2026-12-06-442-task5-drafts.md`). Open: `runner._ridge_settings` is passed only for the 187-08 `ridge` kind, so plan 2's runner route must pass the `ridge_multi_config`-shaped dict (including members and L) for a `ridge_multi` book, or admission refuses every real book.

## Priority note (moved from PRIORITIES.md, 2026-12-09)

New status 2026-12-05 (owner decision): unpaused as the combined-feature book, the first new research design after the books from the selected cells. One ridge book over every admitted daily feature, walk-forward, in-fold signs, judged as one attempt. Scope: the multi-input battery certificate at the real member count (E17's memory rule for fitted books), the spec, the registration, the run. Build ahead on a wip branch; lands in the re-pin window after the scope-all stage's compute. Design and plan 2026-12-06: `docs/plans/2026-12-06-combined-feature-book-prereg-draft.md` and `docs/plans/2026-12-06-combined-feature-book-plan.md`, on `wip/442-ridge-book-design`; 199 members, the four canary controls excluded.

- [x] Before the counted book: `member_store.s0_peak_bytes` models the pre-streaming read and its shift term (about 637 GiB) refuses every full-shape ridge_multi book; re-derive both in their own lane (K3.6 review, 2026-12-13). Done: S0 term sized from the streamed read (2caf19287); the shift diagnostic builds no covariance plan for a plan-free rule (0cfc9c3a8).

## Before the book run: checks nothing on the launch path makes (added 2026-12-23)

From the uncharged rehearsal at cd838941f (`logs/lead/442-writeside-rehearsal-1223.md`). By hand, before `book-run`:

- [ ] S2 split-segment refusal fixed (`InputSources.columns`; `wip/442-segment-fix`), rehearsed uncharged through S2 on the real panel; bind-rule amendment ruled by the owner.
- [ ] Part C passed, both blocks.
- [ ] The registration entry is filed and on `origin/main`.
- [ ] The owner has lifted the hold on charged attempts.
- [ ] `tools/check_apr_guard.py --live` from the bind tree exits 0, right after migration 692 is applied and again just before launch (`--check book-run` skips this audit).
- [ ] `infra.research_runner.workers.book_run` is 1 and MemAvailable is at least 28 GiB (`--check book-run` skips the memory gate).

Until the run, apply no migration that writes or retires a guarded APR key beyond the files in cd838941f: the bind
tree's guard audit would refuse, and the bind tree cannot be rebased. Migration 691 is in that tree and still waits for
the counted read and its replays (its header). The code fix is todo 799.

## Before the read (verified 2026-12-23, `logs/lead/review-claims-verify-1223.md`)

- [ ] Write down that promotion's net expectation is computed on simple returns of held positions, reported beside the log figure (the book sums log residual returns, which flatters a tilt toward rising volatility; size unmeasured).
- [ ] Put these measured shares in the registration entry (senior dev 166a8e, 2026-12-24, at `d89af426a`, cells from 2009-11-27;
  live cells are the book's history rule, an upper set; the live and split statistics were not re-reviewed):
  - No exit inside the hold: 0.255% of member cells, 0.071% of live cells (of 4,034 live: no dividend coverage at exit 2,250,
    listing end 828, bars end unrecorded 368, quarantined exit bar 226, missing bar or reused ticker 153, suspect split 110,
    coverage re-entry 99).
  - Outside the panel for want of dividend coverage: 5,550 of 12,857 names never covered; 6.1M priced member cells beside
    10.37M inside. Survivorship direction (recounted 7ad43e 2026-12-24, `logs/lead/442-noexit-counts-names-1224.json`): 1,704 of 2,910 names
    with a listing end before 2025-12-23 have bars and no covered session (59%) against 3,846 of 9,947 others (39%).
    Known class (ledger 2026-11-21d); disclosed, not a gate (standing owner ruling).
  - Splits: 2,214 names split, 9,085 by coverage re-entry and 579 by suspect yield; 28% of cells sit in split names, 3.9%
    before a split column's 126th close.
- [ ] Count the member cells with no exit inside the hold, by cause (delisting, total-return segment break), and disclose; no fit, no look. Today they score zero.
