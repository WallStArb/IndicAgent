# Phase 188, minimum slice (todo 745): plan

Status: design-level draft for the lead, 2026-12-23. Plan only; nothing here is executed. The per-plan files
`188-01-PLAN.md` to `188-06-PLAN.md` carry files and tests. Owner ruling 2026-12-23 ("yes 1-7, no 8",
decision 1): build the sealed forward test now, apart from the capital phase, record and capture first. No order, no money.

Sources: unified design 3, 7.3, 9, 10, 12; ledger E18 and 2026-12-23b; `docs/ideas/platform-blueprint.md` sections 6 and 7
("The seal"); todos 745, 825, 644, 650, 536.

## Out of the slice

Cost model, shrunk gross figure and promotion, sizing, borrow, impact, capacity, challenger protocol, portfolio,
orders, read APIs.

## What the code says (read 2026-12-23, main 1df78231b)

1. `snapshot.py` refuses `end_exclusive` past `alpha.validation.oos_start`, and a real `run_book` charges an attempt. The
   forward path calls neither as is. It needs the design 12.2 forward mode, keyed to a frozen book id.
2. The spec pins `end_exclusive`; editing it changes the spec hash. The forward end is a runtime argument.
3. Live edge: `walk_forward_ridge_multi` forecasts rows `p:q` whatever their target is, training ends `embargo` rows
   before `p`, and `rank_vol_neutral` ignores `fwd`. So the 442 book kind can position the newest row. Not yet checked
   end to end (S1, member functions, guards); the truncation test in P5 is that check.
4. `research_run` holds 1,896 evidence attempts and no `book_test`. Nothing can be frozen until one exists.
5. Persisted per attempt is the D_s series, not weights. Parity needs its own reference capture.
6. Every database connection is `postgres` (todo 536), so grants enforce no seal today.

## Plans, in landing order

Migration numbers are assigned at landing. Every plan that writes a table or runs on a timer gets an independent review.
Rollback for P1-P4, P6: revert the commit; the tables are new and nothing else reads them.

### P1. Freeze record

- One append-only table (`book_freeze`, name to be checked against the glossary) with UPDATE, DELETE and TRUNCATE
  refused by trigger; one writer, a small `BaseBatch`. It references `concept_recipe` and `research_run`, and copies
  only what those do not hold.
- Fields: book concept and recipe version; spec hash; the `book_test` attempt id and the selection read or pass record
  that put the book in the set; snapshot and universe hash; code commit and key of the test; commit and key of the
  forward run (different, tied by the P5 parity proof); pinned APR values; member list; each member's feature code key
  and APR hash (from `provenance_batch`); todo 644 disclosure (member counts per month-end until the asset list exists);
  every model that shaped the book with training cutoff and source (ledger 2026-12-23b); forward start as the latest of
  all applicable starts; confirmation statistic; power-dated test date; loss limit.
- Freezing is never refused for a promotion condition: every selected book is shadowed (7.3.6) and forward time cannot
  be recovered. A test date beyond 3 years (7.3.5) or an unknown training cutoff (2026-12-23b item 3) records the book
  as not promotable. A cutoff established later is an appended row, never an update.
- Todo 825's fields (entry timing and holding period, assumed cost and capacity, limits and retirement conditions, refit
  history, readable card generated from the database) are decided in this plan, not in a second design.
- Waits on: nothing to build. A real freeze waits on the confirmation-test design (E16/E17 power test or sequential),
  which needs its study and ledger entry first, and on a `book_test`.

### P2. Input capture

Two things cannot be recovered later: the freeze date and the inputs as known on the day. Recommendation: capture from
P2 landing, for the candidate book's inputs, before any freeze.

- Bars: already reconstructible from `ohlcv_raw` and `ohlcv_revision`. Store a per-session digest, not a copy. Verify in
  the plan's first task that the canonical selection as of a date can actually be rebuilt; if not, store the rows.
- Member features (`feature_vectors` is overwritten on recompute): store the new session's member-column rows, with
  as-of time and code key, append-only and compressed. Size it before choosing table or files.
- Membership rows, dividend rows used, APR values: digest per night, rows where the source overwrites.
- The migration that creates a capture table also adds it to the forward-span guard's APR list.
- A digest over the whole history each night, so a later vendor revision is told apart from a code change.
- Waits on: todo 650 phase 2 for forward bars and features of inactive members. Until then capture covers what exists
  and reports coverage.

### P3. `book_position` and `BookPositionWriter`

- Append-only, keyed (book, recipe version, signal session, instrument); columns: as-of time, target weight, run digest,
  `late` (computed after its entry open).
- A row is the signal date's weights, what parity and the confirmation statistic read. With horizon 5 the book's test
  scores overlapping returns, so one row is one day's tranche; the held position is derived from the open tranches, and
  the loss limit (P6) reads that derivation.
- The migration adds the table to the forward-span guard's APR list.
- A rerun with identical values is a no-op; a differing value raises a revision alarm and keeps the first.
- No Kafka and no file: the blueprint has sealed positions reach the writer in-process. One oneshot unit;
  `BookTracker` returns rows and `BookPositionWriter`, a separate `BaseBatch` class, is the only code that inserts them.
  Compute never persists its own rows. No plaintext weights on disk.

### P4. `BookTracker`

- Oneshot nightly unit. Supports `ridge_multi` with `rank_vol_neutral` only; any other kind refuses loudly.
- Runs from a pinned worktree at the book's forward commit, not from main: a refactor on main must not stop or move a
  frozen book. A code-key mismatch refuses.
- The worktree does not freeze the inputs: members are `feature_vectors` columns written nightly by main's feature code.
  New rows whose feature code key or APR hash differs from the freeze record fail loudly. `provenance_batch` carries
  `code_key` for `feature_vectors` (7 distinct keys over 2,316 daily batches today), so a kernel change on main stops
  the book until someone rules; that is the intended loud failure.
- Emits only sessions not yet written. A catch-up run computes from P2's captured inputs, never from tables revised
  since, and marks rows computed after their entry open as late.
- Same panel start as the research spec, end moved forward. `walk_forward_ridge_multi` takes its window moments as
  differences of prefix sums from the panel's first row, S1 reads every name from its first membership, and
  `_load_panel` requires the spec's start, so a shorter window is not shown to be bit-equal.
- Fails loudly on: member coverage below the in-sample band, a member no longer computed, a missing month-end. A held
  name that stops trading is booked at the delisting return.
- Open measurement: a `ridge_multi` build over 2004 onward every night may need the heavy slot, against the todo's
  "no heavy slot". Peak memory and time come from the 442 `book_test` record before the unit is scheduled.

### P5. Forward read mode, parity, truncation (the only closure edits)

- `snapshot.py`: accept an end past `oos_start` only with a frozen book id that `book_freeze` confirms; every other
  caller is unchanged. List any other `research/` edit this turns up separately before making it.
- Gate: `tools/gate.py`, an Arm 1 report for `snapshot.py`, independent review. Do not land until the E17 and 442 runs
  are quiet.
- Tests, on synthetic or in-sample data only: (a) replay the last in-sample sessions through the forward path, weights
  bit-equal to a reference capture from the research path; (b) truncate at t and compare row t, which catches lookahead
  and a dependence on future rows; (c) add a symbol with no history and re-compare, since new listings change the column
  set and pairwise float sums may then differ. If (c) is not bit-equal, the tolerance is the lead's ruling, not a silent
  default.
- P4 lands before P5 and can only run in-sample until then.

### P6. Loss-limit monitor, manifest, units

- Reads `book_position` and prices, emits a bare breach flag. People and metrics see four things only: it ran, input
  coverage, output digest, breach flag. No weights, P&L or figures in logs, metrics or alerts.
- `production/dag_manifest.yaml` row, systemd service and timer, `alert.lag.*` seed, `docs/foundation/layer-map.md`.
- Seal enforcement, stated honestly: the forward-span guard list (filled by the P2 and P3 migrations) is only a tripwire
  for careless agent reads, and the hook is the owner's to install. Separate database roles (design 14.5) are the real
  control and are not in this slice; the blueprint requires them before any agent gets data access.

## Blocks a real forward span, not the build

Todo 650 phase 2; a `book_test` in the selection set; the confirmation-test design; the todo 536 hook before any read.

## Lead rulings (2026-12-23)

1. The forward read mode is its own last plan (188-05), landing only after E17 and 442 are quiet, with `gate.py` and the
   Arm 1 report.
2. The first freeze supports the 442 kind only (a `ridge_multi` book); every other kind refuses loudly. Nightly memory
   and time are stated in 188-04.
3. Todo 825's fields are part of the freeze-record plan (188-01), and 825 closes with it.

## Plan files

188-01 freeze record, 188-02 input capture, 188-03 positions and writer, 188-04 `BookTracker`, 188-05 forward read and
parity, 188-06 monitor and units. Order: 01 to 04 and 06 may land while the heavy runs go on; 05 last.

## Lead rulings on the four design questions (2026-12-23, second set)

These replace the plan text above and in 188-01..06 where they differ. Plans are revised to match, then
independently reviewed, before any code.

1. Loss limit: drawdown from peak of the held book's raw simple return since forward start, gross of cost. The
   limit is fixed at freeze as `z * sigma_LR * sqrt(T)` (long-run daily sigma of the mean-removed in-sample held
   P&L, `T` sessions to the test date) at a 1 percent zero-edge breach rate (APR key; z = 2.81). A breach is a
   latched flag that blocks promotion; it never stops the run, moves the test date or removes the book. "Not
   evaluated" (no prices) is a different output from "no breach". 188-01 takes `sigma_LR` as a required freeze
   input supplied by the 188-05 reference capture; that capture replays a counted attempt, prints volatility only,
   needs a ledger line and waits for the hold. A bootstrap check of the breach rate precedes the first freeze.
2. Held position: five buy-and-hold tranches from signal rows d-5 to d-1, always divided by 5. The confirmation
   reads signal rows only. Every session has a header row, so flat differs from never ran; a missing expected
   header refuses. A late row is not scored; the count is reported; lateness is decided from timestamps alone.
3. New listings: the ordered column list is captured with the inputs and a replay uses it; same inputs and list
   require bit equality. A synthetic test pads empty columns mid-panel: discrete outcomes exact, forecast 1e-8
   relative, weights 1e-6 total per row (provisional until measured; a flipped discrete outcome comes to the lead).
4. Cadence: inputs are captured nightly; positions are computed once per 21-session refit block, full history, no
   carried model state. Condition: 188-04 proves prefix invariance on synthetic data (the panel truncated at s gives
   the same row s as the full block run, same exact/bounded split), including later-listed columns and later split
   and dividend rows. Without that proof, the block rebuild is not used.
5. Plan defects: all of these are folded into the revision.
   - The scheduled daily feature batch and month-end membership build do not exist (last 1d batch bar 2026-11-30,
     last membership as_of 2026-10-30, about 1,509 names with recent 1d bars against about 6,000 members). No span
     starts until they do and coverage is inside the in-sample band (todo 650). Check what a build on thin coverage
     would write before scheduling it.
   - The monitor books a delisting return rather than refusing on a missing price.
   - Capture stores bar rows, previous-session open and close (split seam check), column list and `captured_at`.
   - Catch-up marks rows late by input capture time, not compute time.
   - Coverage is checked on own-date rows before alignment, so a stale batch refuses.
   - Member count is read from the spec (199, not 240); memory figures are labelled estimates until measured.
   - The frozen base snapshot is kept until the test date (the confirmation reads targets more than L sessions old).
   - The freeze row records the lock-file hash and BLAS build; a difference refuses.
   - Block scratch lives in a private directory, is deleted on exit and failure, and fitted values stay out of
     logs and exceptions.
   - A refit whose fit is None refuses; the store keeps the database symbol beside any `~k` segment name.
   - The test date is at least six sessions after the last scored signal; a delisting sensitivity is reported
     beside the certified statistic, which is not changed.
6. Nothing lands or is applied before the 442 read: no membership or feature build, no migration, no edit in any
   import closure of the 442 path (188-05 `snapshot.py` included). A new membership build would add panel columns
   to the 442 book. Branch work is fine.
