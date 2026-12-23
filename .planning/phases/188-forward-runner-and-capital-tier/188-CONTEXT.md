# Phase 188, minimum slice (todo 745): plan

Status: draft for the lead, 2026-12-23. Plan only; nothing here is executed. Owner ruling 2026-12-23 ("yes 1-7, no 8",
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
- Fields: book concept and recipe version; spec hash; the `book_test` attempt id; snapshot and universe hash; code
  commit and key of the test; commit and key of the forward run (different, tied by the P5 parity proof); pinned APR
  values; member list; todo 644 disclosure (member counts per month-end until the asset list exists); every model that
  shaped the book with training cutoff and source (ledger 2026-12-23b; unknown cutoff refuses); forward start as the
  latest of all applicable starts; confirmation statistic; power-dated test date (refused beyond 3 years); loss limit.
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
- A digest over the whole history each night, so a later vendor revision is told apart from a code change.
- Waits on: todo 650 phase 2 for forward bars and features of inactive members. Until then capture covers what exists
  and reports coverage.

### P3. `book_position` and `BookPositionWriter`

- Append-only, keyed (book, recipe version, session, instrument); columns: as-of time, target weight, run digest.
- A rerun with identical values is a no-op; a differing value raises a revision alarm and keeps the first.
- No Kafka: the blueprint keeps sealed positions off the bus. `BookTracker` writes a result file in an owner-only
  directory, the writer (separate `BaseBatch`) reads it, verifies the digest, inserts, deletes the file. Compute never
  persists rows.

### P4. `BookTracker`

- Oneshot nightly unit. Supports `ridge_multi` with `rank_vol_neutral` only; any other kind refuses loudly.
- Runs from a pinned worktree at the book's forward commit, not from main: a refactor on main must not stop or move a
  frozen book. A code-key mismatch refuses.
- Same panel start as the research spec, end moved forward. A shorter window would change the prefix sums and lose bit
  parity.
- Fails loudly on: member coverage below the in-sample band, a member no longer computed, a missing month-end. A held
  name that stops trading is booked at the delisting return.
- Heavy: a `ridge_multi` build over 2004 onward every night. Peak memory and time are to be measured from the 442
  `book_test` record before the unit is scheduled; it takes the heavy slot unless the measurement says otherwise. The
  todo's "no heavy slot" does not hold for this book kind.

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
- Seal enforcement, stated honestly: add `book_position` and the capture tables to the forward-span guard's APR list
  (a tripwire for careless agent reads only, and the hook is the owner's to install). Separate database roles (design
  14.5) are the real control and are not in this slice; the blueprint requires them before any agent gets data access.

## Blocks a real forward span, not the build

Todo 650 phase 2; a `book_test` in the selection set; the confirmation-test design; the todo 536 hook before any read.

## Open with the lead (sent 2026-12-23)

1. P5 as a separate last landing, after E17 and 442.
2. First book kind: `combined_features_book_h5` (`ridge_multi`) only.
3. Fold todo 825 into P1.
