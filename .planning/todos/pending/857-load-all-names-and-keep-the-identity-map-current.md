---
status: pending
priority: P1
objective: O2
filed: 2026-12-26
source: lead lane to 7ad43e; owner 2026-12-26 "load all names now, flag only gates compute" (STATE)
owner: lead
claimable: false
---

# Load every name in the Massive files, and keep the identity map current

## Cause

The map was last built 2026-11-21 from lists through 11-09 and nothing refreshes it. The loader also leaves flagged
names out of raw.

## Count (read only, 2026-12-26)

1d. On 12-23, 314 tickers have no raw row (240 with no span, 39 with only ended or retired spans, 35 with a live span).
Over every file after 11-09, 298 tickers lack a live span on some session, 5,110 ticker-days. 10-01 to 11-09 (before
the closed list's last list, 848 and 851 scope): 228 tickers, 2,726 ticker-days. 5m stays on `tier_5m`.

Dry run of the existing point-in-time planner with the 12-02 and 12-24 `tickers_active` captures (nothing written):

| Class (12-23 set) | Count | What it needs |
|---|---|---|
| New security, or a ticker reused | 238 | planner places them; every span starts late (2,230 ticker-days) |
| FIGI already live on a name (rename, return), and the 848 names | 26 | end or add a span on the existing symbol, never a new security |
| No FIGI and no CIK (mostly preferreds) | 15 | a provisional identity (migration) or a fetched identifier |
| Live span, left out by identity flag | 35 | load raw under the existing hold |

## Plan

1. Raw for flagged names: `ops_massive_load` and `_feed_load_plan` stop requiring the exclusion from raw. The hold
   already keeps the name out of selection and 5m derivation. Test first: 1d derivation skips it, and the year gate
   does not count its unselected slots as a failure. Confirmed reassignments still need their span ruled.
2. Daily increment, not a full replan: compare the newest `tickers_active` capture with the live map and sort each
   unplaced ticker into new, renamed, returned, reassigned or unkeyed. Additive spans and inactive instruments only.
   Runs after the capture and before the identity check and load. The captures it cites are loaded into `reference_raw`.
3. A span starts at the first traded day after the last capture without that holder (gap and price-jump rules of
   `ticker_entity_map_backfill.py`), never before 2026-11-10, under a new rule id (`pit-anchor-2026-11-15` is
   preregistered). Earlier history of names that existed at 11-09 stays with 848 and 851.
4. Load each new span from its start (December reloads itself while open; November by hand).
5. Unkeyed names: choose between a `security_identifier` scheme for ticker-only identity, flagged so compute skips it,
   and an OpenFIGI fetch with a unique name match.

## Guards

- Research membership after 11-09 is a closed list with a pinned candidate digest. New spans start after 11-09, so the
  list at L does not move; show `candidates_at_l` unchanged in the rehearsal. Not traced: what a rename span adds to the
  442 panel through `ticker_event_current` readers (`short_interest_source`).
- New instruments are inactive: the Alpaca nightly does not pull them, so their bars end with the Massive files.
- The rehearsal and install lock the identity tables: not beside the nightly, the 1227 snapshot or the 12-28 switch.

## Risk

Whether the reference lists and day files are served after the 2027-01-09 plan change is not verified (843 says the plan
ends; the owner's account shows a move to Starter). Without them the refresh needs another listing source.

## Done when

No archived ticker-day after 11-09 is without a raw 1d row or a listed reason, checked nightly
([843](843-whole-market-capture-and-one-freshness-monitor.md)). Related: [848](848-names-with-no-ticker-span-are-outside-the-universe.md),
[851](851-identity-holes-before-a-names-first-span.md).

## Caution on the increment's `continuation` rows (lead review 2026-12-26)

The predecessor named in `span_accounting.csv` can be the wrong security type: ELRYW names the IPXG
shares, EVRLW the MACI shares, NTH the KCA.U unit. Do not extend a span from that column before
matching on security type, or listing every candidate under the issuer CIK.

## Massive nightly holds (merged from todo 854)

The nightly's first load held every name the identity check flags (63 on 2026-12-25, none active) as `identity_doubt`
on 1d and 5m in `bar_hold`. Derivation and selection skip a held name until a manual release, and the month-end universe
build refuses while a candidate is held. A flagged name with `tier_5m` rows makes the unit exit 1 (`excluded_names`).
The twelve preferred classes held on a CIK change wait on [862](862-identity-cleared-row-holds-a-set-of-issuer-ids.md).

- [x] Rule on `BEP~1533232`, `BIP` and `NG~00D25424` (cleared, `config/bars/identity_cleared.csv`; 8f81c0bf3,
      91b5531de, 5c04664a3).
- [ ] The nightly exits 0 on a night that loads new files. It exited 0 on 12-27 and 12-28, neither of which loaded a new file; 12-30 failed on DNS, then on
      the 2026-12 5m gate (unselected count 2,026 off; likely the Alpaca nightly running beside it, not proven). Rerun it
      alone; a repeat of the difference is a defect. Never start the two together.
- [ ] Rule on and release the other holds before the next month-end build. 12-30 journal: new `BHAVR`, `ZOOZW`; held but
      no longer flagged `CMSpB~201533`, `CMSpC~201533`, `EPpC` (release by hand after the ruling).
- [ ] A name no longer flagged but still held is skipped by selection while the 5m gate still expects it
      (`ops_massive_load.py`, expected count): release it or fix the count.
- [ ] November 2026 5m has no recorded whole load (1d was loaded at the 12-28 switch).
- [ ] First run: report any canonical row that changes value (SITM 2026-12-01 expected, a 3:1 rescale; say which side is
      right).
