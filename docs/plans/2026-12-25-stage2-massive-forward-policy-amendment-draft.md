# Stage 2 preregistration amendment: Massive as the daily vendor after the archive end

Status: DRAFT, not adopted (todo 650 T5, written 2026-12-25, figures updated 2026-12-26). It changes nothing until it is
ruled and entered in `docs/plans/2026-11-13-stage2-universe-preregistration.md`. It must be
adopted before the 1d policy write. No counted look is added.

Pre-look status: open. The adopting entry states it at the time of adoption. At drafting,
`universe_membership` holds no month after 2026-10-30.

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
4. Derived names. The daily derivation and the 1d verdict report read the 1d capture set (every closed-list
   candidate with a live span, plus every active name; `services/capture_universe.py`), not the active names.
   An inactive name is judged to the earliest of its membership month-end, the day before the archive end and its
   last stored bar.
5. Holds. A name with an unrecorded split and sessions after the archive end gets no new canonical bar, whatever
   feed supplies them; a misdated row holds it only where Massive supplies them. A held name is listed, never read
   as "did not trade".

## What does not change

The closed list (L = 2026-11-09, rule id `stage2-closed-list`, no entrants) and its pinned
candidate set; the floors, window, price test and security types; the gates; every built
membership month. The 270 live 1d symbol rows (all Alpaca, all closed on or before 2026-11-16)
are kept: none serves a session after the archive end.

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
