# Phase 188, minimum slice (todo 745): plan

Status: design-level draft for the lead, 2026-12-23. Plan only; nothing here is executed. The per-plan files
`188-01-PLAN.md` to `188-07-PLAN.md` carry files and tests. Owner ruling 2026-12-23 ("yes 1-7, no 8",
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
  all applicable starts; confirmation statistic; power-dated test date (at least six sessions after the last scored signal);
  loss limit with its `sigma_LR`, z and horizon; lock-file hash and BLAS build; the base snapshot hash is appended after the freeze row is written.
- Freezing is never refused for a promotion condition: every selected book is shadowed (7.3.6) and forward time cannot
  be recovered. A test date beyond 3 years (7.3.5) or an unknown training cutoff (2026-12-23b item 3) records the book
  as not promotable. A cutoff established later is an appended row, never an update.
- Todo 825's fields (entry timing and holding period, assumed cost and capacity, limits and retirement conditions, refit
  history, readable card generated from the database) are decided in this plan, not in a second design.
- Waits on: nothing to build. A real freeze waits on the confirmation-test design (E16/E17 power test or sequential),
  which needs its study and ledger entry first, and on a `book_test`.

### P2. Input capture (the only nightly unit of the book)

Two things cannot be recovered later: the freeze date and the inputs as known on the day. Capture from P2 landing, for
the candidate book's inputs, before any freeze.

- Store rows: bar rows with the previous session's open and close (split seam check), the member rows with feature code
  key and APR hash, membership, dividend and split rows, APR values, the ordered column list, `captured_at` and a digest.
- A session below the coverage band on own-date rows (features and bars) is recorded as not covered and becomes an
  unscored zero tranche; later nights still run. The finite total-return price gate is applied at the block run.
- Bars for every panel column, the re-served tail with fetch times (it decides each stored bar's price scale around a
  split), `corporate_action` rows as recorded, and dividend coverage and gap rows. Coverage may arrive late: a block
  takes each session's covered flag as captured within the coverage lag, and waits for its input cutoff. Dividend coverage is a named span blocker (188-02).
- The frozen base snapshot (one per freeze) is kept until the test date.
- The migration that creates a capture table also adds it to the forward-span guard's APR list.
- Nothing writes `feature_vectors` or `universe_membership` on a schedule today; P7 does.

### P3. `book_position` and `BookPositionWriter`

- Append-only. A session header row (so a flat session differs from one that never ran) and nonzero weights.
- A row is the signal date's weights, what parity and the confirmation read. The held position is five buy-and-hold
  tranches from signal rows d-5 to d-1, always divided by 5; the loss limit reads that derivation and the confirmation
  never does. A missing expected header refuses.
- `late` is decided from the inputs' capture time; a late row is not scored and the count is reported.
- The migration adds the tables to the forward-span guard's APR list.
- A rerun with identical values is a no-op; a differing value raises a revision alarm and keeps the first.
- No Kafka and no file. `BookTracker` returns rows and `BookPositionWriter`, a separate `BaseBatch` class, is the only
  code that inserts them. No plaintext weights on disk.

### P4. `BookTracker`

- Oneshot, once per 21-session refit block, full history (frozen base plus captured sessions), no carried model state.
  Supports `ridge_multi` with `rank_vol_neutral` only. It recomputes the previous block as a drift alarm.
- Gate: prefix invariance on synthetic data (the panel truncated at s gives the same row s as the block run). Without
  that proof the block rebuild is not used.
- Runs from a pinned worktree at the book's forward commit, with the frozen lock-file hash and BLAS build.
- The worktree does not freeze the inputs: new rows whose feature code key or APR hash differs from the freeze record
  fail loudly. `provenance_batch` carries `code_key` for `feature_vectors`.
- Same panel start as the research spec, end moved forward. `walk_forward_ridge_multi` takes its window moments as
  differences of prefix sums from the panel's first row, S1 reads every name from its first membership, and
  `_load_panel` requires the spec's start, so a shorter window is not shown to be bit-equal.
- Fails loudly on: a member no longer computed, a missing month-end, a refit whose fit is None, flagged code-key rows.
  Thin coverage gives an unscored header, not a stop. Private `runner.py` steps are imported unedited, with a pinning test. A held name that stops trading is booked at the delisting return.
- Heavy slot. Time and memory are estimates until the 442 `book_test` and the first in-sample replay measure them.

### P5. Forward read mode, parity, truncation (the only closure edits)

- `snapshot.py`: accept an end past `oos_start` only with a frozen book id that `book_freeze` confirms, up to and including the
  freeze session; every other
  caller is unchanged. List any other `research/` edit this turns up separately before making it.
- Reference capture: in-sample weights and `sigma_LR`, volatility only, with a ledger line, after the hold lifts.
- Gate: `tools/gate.py`, an Arm 1 report for `snapshot.py`, independent review.
- Tests, on synthetic or in-sample data only: bit equality on the same inputs and ordered column list; truncation at t;
  empty columns padded mid-panel (discrete outcomes exact, forecast 1e-8 relative, weights 1e-6 total per row,
  provisional until measured).

### P6. Loss-limit monitor

- Reads `book_position` and captured prices: drawdown from peak of the held book's raw simple return, gross of cost,
  against `z * sigma_LR * sqrt(T)` (z = 2.81, 1 percent zero-edge breach rate, APR). A breach latches and blocks
  promotion; it never stops the run. "Not evaluated" differs from "no breach".
- Runs in the block chain after the tracker. Public facts only: it ran, input coverage, output digest, breach flag.
- Seal enforcement, stated honestly: the forward-span guard list (filled by the P2 and P3 migrations) is only a tripwire
  for careless agent reads, and the hook is the owner's to install. Separate database roles (design 14.5) are the real
  control and are not in this slice; the blueprint requires them before any agent gets data access.

### P7. Scheduled feature batch and membership build (plan only)

Nothing writes the book's inputs on a schedule today. See `188-07-PLAN.md`.

## Blocks a real forward span, not the build

Todo 650 phase 2; P7's scheduled builds; dividend coverage of the members; a `book_test` in the selection set; the confirmation-test design; the todo 536 hook before any read.

## Lead rulings (2026-12-23)

1. The forward read mode is its own last plan (188-05), landing only after E17 and 442 are quiet, with `gate.py` and the
   Arm 1 report.
2. The first freeze supports the 442 kind only (a `ridge_multi` book); every other kind refuses loudly. Memory
   and time are stated in 188-04.
3. Todo 825's fields are part of the freeze-record plan (188-01), and 825 closes with it.

## Plan files

188-01 freeze record, 188-02 input capture, 188-03 positions and writer, 188-04 `BookTracker`, 188-05 forward read and
parity, 188-06 loss monitor, 188-07
scheduled feature and membership builds. Order: nothing lands before the 442 read (ruling 6); then 07 and 02 first, since
only inputs are irrecoverable, then 01, 03, 04, 06; 05 last.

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

## Lead ruling on late rows in the held book (2026-12-23)

A late row is a zero tranche in the held book the loss limit reads, counted in the divisor, the same as a session
with no position. A shadow account could not have held weights whose inputs arrived after the entry open. The
late count is reported, so an outage is visible and does not read as a flat book.

## Lead rulings (2026-12-31)

These replace "in-sample band" and "coverage band" wherever this phase's plans use them.

- Coverage floors are one per input, over members past warm-up, as APR keys fixed from row counts before the first capture.
- A full 1d feature rerun comes after the 442 read and before the first forward capture (188-07, "First task").
