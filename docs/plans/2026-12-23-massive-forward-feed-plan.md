# Massive daily files as the forward feed: design

Superseded in part, 2026-12-25: the owner runs both feeds. The Alpaca nightly is on again beside the Massive daily load, and
"only data feed" and "the Alpaca pulls are stopped" below no longer hold (ruling and scope: `.planning/STATE.md`, "Data feed").

Owner 2026-12-23: Massive is the only data feed for now. Scope and rulings: lead cbcddc. Open work and state: todo 650.
Order, lanes and gates: T3 to T9 of `docs/plans/2026-12-05-path-to-first-frozen-book.md`. Parts A (nightly, identity
check, split gap tool) and B (1d raw catch-up) are done; their numbers are in this file's git history.

Rulings: Massive from 11-16 for every name; 5m for every name after the 442 replay (owner 2026-12-31, todo 857; was `tier_5m` only); splits come from Massive's splits REST and are
recorded only in part C; a name under a doubtful span is never loaded; no canonical write before the 442 read unless
a dry run shows zero change before 11-16; the lead is told before any migration or timer stop.

The timing clause above ("no canonical write before the 442 read unless") is replaced by the later landing window rule in
`PRIORITIES.md` (lead, 2026-12-24, 54034cb70). The rest stands.

## Facts the loader relies on

- The vendor stamps day bars at 21:00 New York of the previous day in files from 12-07; the reader takes both stamps
  and stores midnight of the file's date.
- Catch-up is explicit, not self-healing: the 5m newest raw day is a global maximum, so a month is never asked again for
  names with no tier load. Load by `--years` and `--month`.
- The nightly refuses a month that starts before the archive end, so November is loaded by hand behind
  `ops_selection_gate --compare`.

## Part C design

1. Record the splits. Massive is unadjusted. Rows already dated for the Alpaca seam (SNDK, VIXM, SITM) are
   superseded, or the Massive sessions before their date show a false step. A new split rescales the name's whole
   history.
2. Stop the derivation timers (lead first). A default policy change marks every name, so a migration is otherwise an
   unattended apply at the next 05:20Z.
3. Policy: retire the two Alpaca default rows from 11-16 and insert Massive (append-only table). Before it lands, the
   stage 2 preregistration needs a dated amendment: its closed-list text names Alpaca after the seam.
4. Derivation reads the capture set (the `capture_universe` module, on main as 5d25e8d97) instead of active
   names; dry run, then apply. About 2.5 h a night at 11,400 names (scaled from 19 minutes for about 1,500).
5. 5m catch-up, grid, then install the units: derivation and dependent audits after the 12:00Z load.

1d (steps 1 to 4) and 5m are separate applies: the November build and the 1d flag need only 1d.

Gate: S0's verdict query takes each symbol's latest verdict with no date bound, so the before/after comparison covers
bars, digests and verdicts.

## Identity rules

- Identity is resolved as of the night a name is loaded. 1,443 of 11,439 capture ids differ from the ticker they
  trade under, renames run about 20 a month, and 16 of 132 new tickers reused one an ended span once held.
- The hazard is silent: a reassigned ticker returns another security's bars under our symbol, and a renamed one
  returns nothing, which reads as "did not trade".
- Hard refusals, never a fallback ticker: the pinned identity is gone, the ticker is held by another security,
  two capture symbols resolve to one security, or an unpinned name's ticker now belongs to a security created
  after our span ended.
- The month-end guard does not supply this for Massive: a loaded day file counts as the answer for every name
  (`_DAILY_FILE_VENDORS` in `services/universe_membership_writer.py`), so a renamed, unmapped or excluded name with
  no raw bar passes as "did not trade". Part C adds the per-night record of unresolved names the guard refuses on.
- A refused name stays refused until a ruling, and it blocks the month. A cleared name needs an explicit month reload.
- Each night's identity register is stored in `reference_raw` (law 528).
- A rename closes the old span and opens a new one from the register's date. Candidate test: a ticker stops and
  a new one opens the next session within 2 percent of its last close.
- A failed load is recorded as failed for every name in it, never as "none".

## After 2027-01-09

Owner 2026-12-26 (relayed by the chief): "we have the cheap 29 data plan still", and to which plan it is, "stocks". The paragraph below is superseded as far as a cheaper plan serves bars;
what a book's forward span can use is decided after the entitlement probe (todo 843).

The plan ends then, the Alpaca pulls are stopped and no other feed exists. No new spans, splits or bars arrive, so a
frozen book's forward span would stop accruing. What feeds bars after that date is the owner's decision, and so is
whether a cheaper Massive plan that still serves flat files is enough. Whether a name the vendor drops ends its span in
our records is still open (todo 536).
