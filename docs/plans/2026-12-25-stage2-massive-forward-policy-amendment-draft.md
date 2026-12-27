# Stage 2 preregistration amendment: Massive as the daily vendor after the archive end

Status: ADOPTED 2026-12-27 (lead ruling, todo 650 T5). It takes effect with the 1d policy write and is entered
in `docs/plans/2026-11-13-stage2-universe-preregistration.md`. No counted look is added.

Status of looks at adoption: return-based runs on the universe exist before this date (research ledger), so this is
a dated design choice under E18, not a pre-look change to the universe. No month after L is built
(`universe_membership` ends 2026-10-30), and no signal, test or selection statistic is computed on canonical 1d from
2026-11-16. Data checks have read prices there: ledger 2026-12-09c (a log-return jump scan of every session since the
switch), 2026-12-25e, 25i, 26d, 26f, 26g. The split rows recorded at the switch rescale the whole pre-2026-11-16
history of each name given one, 52 of them members at 2026-10-30, which earlier runs could read.

## What changes

1. Daily vendor. The 1d policy default becomes Massive for every date (`massive`, no fallback).
   Both live defaults (Massive to 2026-11-16, Alpaca from 2026-11-16) are retired by id. Canonical
   1d before 2026-11-16 selects as before. From 2026-11-16 it is served from Massive day bars, so
   bars already derived from Alpaca are restated, and a name with no Massive bar has no bar.
2. Capture guard wording (Amendment 2026-11-29). The clause "Massive is the 1d policy vendor only
   through 2026-11-16, and its sessions after L are loaded" is replaced by: Massive is the 1d
   policy vendor for every session, and a day file answers for a candidate only when its day is in
   the record of a whole load. A day file does not answer for a name whose identity was unresolved
   when its month was loaded, and an identity-doubt hold refuses the month. This is what
   `services/universe_membership_writer.py` implements; no rule code changes with this amendment.
3. Splits. Massive day bars are unadjusted, so every split of a fed name after the archive end
   needs a `corporate_action` row before canonical takes Massive across it. The level test is in
   `src/intelligence/bars/split_record_gap.py`; the writer is in `scripts/ops/bars/`.
4. Derived names. The daily derivation reads the 1d capture set (every closed-list candidate with a live span, plus
   every active name; `services/capture_universe.py`) and every other name with Massive 1d raw from 2026-11-16. The
   1d verdicts judge the capture set in the nightly audit, and every member in `ops_member_verdicts_1d`. A captured
   name is judged to the last delivered session unless it has a `listing_end` row. Only a name outside the capture
   set is judged to the earliest of its membership month-end, the day before the archive end and its last stored bar
   (ledger 2026-12-26a).
5. Holds. A name with an unrecorded, duplicated or misdated split and sessions after the archive end gets no new
   canonical bar (a misdated row holds it only where Massive supplies them). The derivation records the hold
   (`bar_hold`, reason `split_doubt`, migration 711) and releases it once the doubt is gone; a missing splits
   capture holds every Massive name and records nothing. A held name is listed, never read as "did not trade".
   No hold is released on an ended span before the 1d policy write.
   The month-end guard excuses a split-doubt name only on days a recorded load holds, from the hold's first affected
   day, lists it, and refuses past `threshold.universe_membership.max_excused_split_doubt` (ledger 2026-12-27b).
6. Names with no Massive span. CRH and FTAI have none, so the Massive default would remove their bars from
   2026-11-16. Each gets a 1d Alpaca policy row from 2026-11-16.

## What does not change

The closed list (L = 2026-11-09, rule id `stage2-closed-list`, no entrants) and its pinned
candidate set; the floors, window, price test and security types; the gates; every built
membership month. The 270 live 1d symbol rows (all Alpaca, all closed on or before 2026-11-16)
are kept: none serves a session after the archive end. The two rows of item 6 are new and do.

Canonical before 2026-11-16 keeps its vendor, but each split recorded here rescales that name's
whole earlier history. That is the only change before 2026-11-16 that is expected: any other new, changed or
removed bar there stops the apply.

## Disclosures

- Unrecorded splits. The split gap of 2026-12-26 lists 345 splits from 2026-11-16: 74 on tickers no
  span covers and 218 unrecorded or misdated, of which 3 (VIXM, SNDK, SITM) are market splits dated for the
  Alpaca seam. The tape read of 2026-12-25 (ledger 25i) proposes 192 rows (52 members at 2026-10-30, 20 in the
  5m tier) and blocks 23. None is recorded yet. A blocked name is held, not guessed.
- The closes around each split after `alpha.validation.oos_start` were read for this data check only, under the
  owner's ruling and ledger 25i. No look is charged and no further rows are read.
- CBSH (active, 5% stock dividend, ex 2026-12-01) is witnessed by the issuer's declaration (lead ruling
  2026-12-26). It is recorded dated 2026-11-30, factor 1.05, as a market row and an `alpaca/sip_rth` route row.
- An unrecorded split leaves a false step in canonical 1d, and the membership price and liquidity
  tests read it. Neither the membership build's lag check nor `--changed-only` derivation reliably
  catches a `massive_reference` row: both compare `recorded_at`, which is the splits page's serve
  time, with the last derivation, so a row inserted today can look older than it. Every name given a
  split row is therefore re-derived without `--changed-only` before canonical is read. A split
  nobody recorded is seen by neither.

## Open

- The number of candidates the guard refuses once Massive is derived after the archive end (not
  measured; needs the capture-set derivation, todo 650 T4).
- The vendor after the Massive plan ends on 2027-01-09 (owner).
- The policy plan rehearsed on 2026-12-25 pins live row ids and a raw fingerprint; it is rebuilt at
  T5 if either has moved.
