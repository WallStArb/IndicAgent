# Stage 2 preregistration amendment: Massive as the daily vendor after the archive end

Status: DRAFT, not adopted (todo 650 T5, written 2026-12-25). It changes nothing until it is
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

## What does not change

The closed list (L = 2026-11-09, rule id `stage2-closed-list`, no entrants) and its pinned
candidate set; the floors, window, price test and security types; the gates; every built
membership month. The 270 live 1d symbol rows (all Alpaca, all closed on or before 2026-11-16)
are kept: none serves a session after the archive end.

Canonical before 2026-11-16 keeps its vendor, but each split recorded here rescales that name's
whole earlier history.

## Disclosures

- Unrecorded splits. The split gap of 2026-12-25 lists 345 splits from 2026-11-16: 74 on tickers no
  span covers and 218 unrecorded or misdated. Of the 218, 187 are unrecorded with no stored event
  matching ticker, date and factor in `reference_raw` (newest 2026-11-10), 28 are unrecorded with
  one (all 28 announcements on 2026-12-25), and 3 names (VIXM, SNDK, SITM) hold a market split dated for the Alpaca seam that needs
  redating (SITM also holds an Alpaca route correction, which is not a market split). None of the 215
  unrecorded is recorded yet.
- A stored page is not enough on its own: the Massive closes around each split are after
  `alpha.validation.oos_start`, which the split record tool by design never reads. Reading them for
  this data check needs the owner's recorded ruling and a ledger disclosure; neither exists. An
  event whose stored pages were all served before its execution date is an announcement and also
  needs a newer splits capture.
- CBSH (active, 1.05 stock dividend, 2026-12-01) is unrecorded. The level test refuses every
  ratio under 1.5 even with a witness (4 of the 215 unrecorded), and Yahoo listed no event for
  that date on 2026-12-25. It needs a ruling.
- An unrecorded split leaves a false step in canonical 1d, and the membership price and liquidity
  tests read it. Neither the membership build's lag check nor `--changed-only` derivation reliably
  catches a `massive_reference` row: both compare `recorded_at`, which is the splits page's serve
  time, with the last derivation, so a row inserted today can look older than it. Every name given a
  split row is therefore re-derived without `--changed-only` before canonical is read. A split
  nobody recorded is seen by neither.

## Open

- The treatment of splits that cannot be witnessed (hold the name, or disclose).
- The number of candidates the guard refuses once Massive is derived after the archive end (not
  measured; needs the capture-set derivation, todo 650 T4).
- The vendor after the Massive plan ends on 2027-01-09 (owner).
- The policy plan rehearsed on 2026-12-25 pins live row ids and a raw fingerprint; it is rebuilt at
  T5 if either has moved.
