---
status: pending
priority: P0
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
the closed list's last list, 851 scope): 228 tickers, 2,726 ticker-days. Intraday bars
are owed for every name too: last section.

Dry run of the existing point-in-time planner with the 12-02 and 12-24 `tickers_active` captures (nothing written):

| Class (12-23 set) | Count | What it needs |
|---|---|---|
| New security, or a ticker reused | 238 | planner places them; every span starts late (2,230 ticker-days) |
| FIGI already live on a name (rename, return), and the names 851 lists as having no span | 26 | end or add a span on the existing symbol, never a new security |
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
   preregistered). Earlier history of names that existed at 11-09 stays with 851.
4. Load each new span from its start (December reloads itself while open; November by hand).
5. Unkeyed names: choose between a `security_identifier` scheme for ticker-only identity, flagged so compute skips it,
   and an OpenFIGI fetch with a unique name match.

## Ends of delisted names (prepared 2026-12-31, nothing applied)

Nothing ended a span after the archive end, so a delisted name stays open and unresolved: 377 names in December's load record, and
142 of November's candidates excused against a limit of 60. `ops_span_end_plan` proposes an end when the active list, the delisted
list, the identifiers and the day files agree; `ticker_entity_map_writer --end-spans` applies it. The 12-31 plan ends 211 delisted
spans (24 names stay excused in November) and carries 17 renames. November stays refused for other causes: 14 identity doubts, 27 split doubts (limit 0) and 20 names
with no identity.

- [ ] Between 442's dry S0 and its read: load the listings and install the increment (shown to touch nothing 442 reads; repeat the
  check on the day).
- [ ] After the segment replay's S0: apply the ends and renames, load November and December again, derive, then the month-end.
- [x] A batch for renames: the same plan and command end the span and open one under the new ticker. Of 20 names on 12-31, 17 are
  in the plan; BKH is ruled out (HZN is its own instrument), FULC and RLYB move in price more than the vendor's splits explain.
- [ ] Rule on the 14 identity doubts and the split doubts.
- [ ] Call the plan, the ends and the increment from the nightly, so none of this is by hand again.

## Guards

- Research membership after 11-09 is a closed list with a pinned candidate digest. New spans start after 11-09, so the
  list at L does not move; show `candidates_at_l` unchanged in the rehearsal. Not traced: what a rename span adds to the
  442 panel through `ticker_event_current` readers (`short_interest_source`).
- New instruments are inactive: the Alpaca nightly does not pull them, so their bars end with the Massive files.
- The rehearsal and install lock the identity tables: not beside the nightly, the 1227 snapshot or the 12-28 switch.

## Risk

Whether the reference lists and day files are served after the 2027-01-09 plan change is not verified (843 says the plan
ends; the owner's account shows a move to Starter). Without them the refresh needs another listing source.

- [ ] Name the listing source used if Massive stops serving reference lists after 2027-01-09.

## Done when

- No archived ticker-day after 11-09 is without a raw 1d row or a listed reason, checked nightly
  ([843](843-whole-market-capture-and-one-freshness-monitor.md)).
- Raw 5m holds every name the map places, from 2003-09-10 on: each 5-minute slot traded in the minute files has a raw
  row or a listed reason, shown by the check in the last section.
- Canonical 5m, 15m and 1h are stored for every loaded name and kept current nightly, shown by the same check.

Related: [851](851-identity-holes-before-a-names-first-span.md).

## Caution on the increment's `continuation` rows (lead review 2026-12-26)

The predecessor named in `span_accounting.csv` can be the wrong security type: ELRYW names the IPXG
shares, EVRLW the MACI shares, NTH the KCA.U unit. Do not extend a span from that column before
matching on security type, or listing every candidate under the issuer CIK.

## Massive nightly holds (merged from todo 854)

The nightly's first load held every name the identity check flags (63 on 2026-12-25, none active) as `identity_doubt`
on 1d and 5m in `bar_hold`. Derivation and selection skip a held name until a manual release, and the month-end universe
build refuses while a candidate is held. A flagged name with `tier_5m` rows makes the unit exit 1 (`excluded_names`).
The twelve preferred classes held on a CIK change wait on [851](851-identity-holes-before-a-names-first-span.md).

- [x] Rule on `BEP~1533232`, `BIP` and `NG~00D25424` (cleared, `config/bars/identity_cleared.csv`; 8f81c0bf3,
      91b5531de, 5c04664a3).
- [x] The nightly exits 0 on a night that loads new files: 12-31 07:09 EST, the 12-30 file loaded, 1d and 5m recorded. Before that it exited 0 on 12-27 and 12-28, neither of which loaded a new file; on 12-30 it
      failed on DNS, then on the 5m gate while run beside the Alpaca nightly; the solo rerun passed with the gate exact. Never start
      the two together.
- [ ] Rule on and release the other holds before the next month-end build. 12-30 journal: new `BHAVR`, `ZOOZW`; held but
      no longer flagged `CMSpB~201533`, `CMSpC~201533`, `EPpC` (release by hand after the ruling).
- [ ] A name no longer flagged but still held is skipped by selection while the 5m gate still expects it
      (`ops_massive_load.py`, expected count): release it or fix the count.
- [x] November 2026 5m loaded and recorded 2026-12-30, AAOX excluded (its hole: todo 650).
- [ ] First run: report any canonical row that changes value (SITM 2026-12-01 expected, a 3:1 rescale; say which side is
      right).

## 5m, 15m and 1h for every name (owner 2026-12-31; after the 442 read, raw load by 01-22)


- [ ] Load `ohlcv_raw` 5m for names with daily bars that were never a universe member (owner 2026-12-26, load all names;
  lead 2026-12-31: after the 442 read). Full-year query 2003-2025: 19,315 names, 89,199 name-years with no 5m. None is on
  the 442 study grid. `ops_massive_load` refuses a name with no membership row, so the loader needs that gate widened.
  The minute files are on disk (5,864 sessions, 2003-09-10 to 2026-12-30, names and sizes match the manifest; sha256 not
  rehashed), so this does not depend on the vendor plan. Lists:
  `logs/lead/price-table-1230/supplement_name_years.csv`.
- [ ] The nightly loads 5m for every placed name too. Today it passes the `tier_5m` names, and `--all-tickers` refuses 5m.
- [ ] Canonical: select 5m from raw for every loaded name, then derive 15m and 1h from it (`bar_derivation --stage grid`, which
  reads stored 5m, never the files). It writes `market_data_ohlcv`, so it starts after the 442 replay's S0. Disk is not
  measured: 3ad58d sizes it on both hosts first, and the load does not start without room for it.
- [ ] Nightly after that: canonical 5m is Alpaca's after 2026-11-16 and the Alpaca nightly pulls active names only, so the rest
  need the Massive 5m policy change ([650](650-forward-feed-covers-a-quarter-of-the-stage-2-members.md)).
- [ ] Completeness check of raw 5m against the minute files, and of canonical 5m, 15m and 1h against it, every name and year. `slot_coverage`
  (`services/bar_integrity_intraday.py`) judges only the months a name is in `tier_5m`, and the scrub judges only bars that
  exist, so neither could show this gap. Shape: start from the files; for each (ticker, session) compare the 5-minute slots
  that traded with the raw Massive 5m rows of the security holding the ticker that day; count each as loaded, explained (no
  span, held, excluded) or missing, by name and year, with no remainder. Then, for each (name, session), count canonical 5m
  against raw 5m in the regular session (extended hours stay raw only), and 15m and 1h against the edges that 5m implies. Look first at extending
  `scripts/ops/bars/ops_unloaded_days.py`, which does this for 1d. It is a disclosure: it gates nothing in 442 and fails no data
  gate. Run it after the load and report the missing count beside the load's.
