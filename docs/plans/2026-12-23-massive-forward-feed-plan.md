# Massive daily files as the forward feed

Owner 2026-12-23: Massive is the only data feed for now. Scope and rulings: lead cbcddc, todo 650.

Rulings: Massive from 11-16 for every name; 5m stays `tier_5m` only; splits come from Massive's splits REST and are
recorded only in part C; a name under a doubtful span is never loaded; no canonical write before the 442 read unless
a dry run shows zero change before 11-16; the lead is told before any migration or timer stop.

## Part A (built)

- Nightly: 1d loads every mapped name, 5m the `tier_5m` names from a generated file; both leave out the names the
  identity check flags at that load.
- `ops_massive_identity_check`: open spans whose listing identifiers differ, or whose ticker returns after a gap at
  another price. 58 of 13,222 on 2026-12-23.
- `ops_massive_split_gap`: 215 splits since 11-16 unrecorded (1 on an active name), 74 on tickers no span covers.
- Loader `--exclude-file`.
- The vendor stamps day bars at 21:00 New York of the previous day in files from 12-07; the reader takes both stamps
  and stores midnight of the file's date.
- Catch-up is explicit, not self-healing: the 5m newest raw day is a global maximum (12-03), so November is never
  asked for names with no tier load. Load `--years 2026 --month 11` and `--month 12`, both timeframes.

Dry runs 2026-12-23: 1d November 250,265 bars, December 199,232; 5m November 4,861,740, December 3,943,356.

## Part B (before the 442 read, only on a zero-change dry run)

1d raw catch-up for November and December. The month load includes 11-01 to 11-13, where Massive is ranked, so
selection can write canonical there.

## Part C (after the 442 read)

1. Record the splits. Massive is unadjusted. Rows already dated for the Alpaca seam (SNDK, VIXM, SITM) are
   superseded, or the Massive sessions before their date show a false step. A new split rescales the name's whole
   history.
2. Stop the derivation timers (lead first). A default policy change marks every name, so a migration is otherwise an
   unattended apply at the next 05:20Z.
3. Policy: retire the two Alpaca default rows from 11-16 and insert Massive (append-only table).
4. Derivation reads the capture set (the `capture_universe` module on `wip/650-capture-universe`) instead of active
   names; dry run, then apply. About 2.5 h a night at 11,400 names.
5. 5m catch-up, grid, then install the units: derivation and dependent audits after the 12:00Z load.

Gates: `_VERDICTS_SQL` takes each symbol's latest verdict with no date bound, so the before/after comparison covers
bars, digests and verdicts.

## Before the unit is installed (review 2026-12-23)

- The identity check reads the newest `tickers_active` capture (12-19) and nothing refreshes it: add a refresh step and
  refuse a stale capture. 122 open spans (97 active) have no comparable identifier.
- A reviewed allow list for cleared names (WFRD, active, is flagged and looks like a reorganisation), and a night
  status when an active or tier name is excluded. A cleared name needs an explicit month reload.
- November is loaded by hand (part B) behind `ops_selection_gate --compare`; the nightly refuses a month that starts
  before the archive end.

## Open

- 13 active names have no open span: ACA ACVA BZH CCO CRH FTAI KVUE LXP MSGS PSKY QRVO ROKU WBD.
- No new spans after the plan ends 2027-01-09: new listings and renames are not loaded. Watch unmapped tickers.
- Does the Starter plan include flat files (owner)?

## Inputs to parts B and C (not adopted)

From the 2026-11-29 batched-capture design (Alpaca, never built; stub in `docs/plans/archive/`). The measured drift
below compares Massive day files for 11-10 to 11-25 with the 1d capture set.

- Identity is resolved as of the night a name is loaded. 1,443 of 11,439 capture ids differ from the ticker they
  trade under, renames run about 20 a month, and 16 of 132 new tickers reused one an ended span once held.
- The hazard is silent: a reassigned ticker returns another security's bars under our symbol, and a renamed one
  returns nothing, which reads as "did not trade".
- Hard refusals, never a fallback ticker: the pinned identity is gone, the ticker is held by another security,
  two capture symbols resolve to one security, or an unpinned name's ticker now belongs to a security created
  after our span ended.
- The month-end guard does not supply this for Massive: a loaded day file counts as the answer for every name
  (`_DAILY_FILE_VENDORS` in `services/universe_membership_writer.py`), so a renamed, unmapped or excluded name with
  no raw bar passes as "did not trade". Before part C, record unresolved names per night and make the guard refuse on
  them.
- A refused name stays refused until a ruling, and it blocks the month.
- Each night's identity register is stored in `reference_raw` (law 528).
- A rename closes the old span and opens a new one from the register's date. Candidate test used: a ticker stops and
  a new one opens the next session within 2 percent of its last close (9 candidates, against 214 tickers that
  stopped and 21 absent from every file).
- A failed load is recorded as failed for every name in it, never as "none".
- Open there and still open: whether a name the vendor drops ends its span in our records. A delisting with no
  witness after the Massive plan ends is a forward-runner question (todo 536).
