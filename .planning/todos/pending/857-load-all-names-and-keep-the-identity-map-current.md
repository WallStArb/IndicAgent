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

- [ ] Load the listings and install the increment by hand, on the lead's word over the rehearsal's counts (442 is parked, so nothing waits).
- [ ] Then apply the ends and renames, load November and December again, derive, then the month-end.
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
  Measured 2027-01-01 over 12-26 to 01-01: the Alpaca active asset list detects ends, new tickers and most renames, and
  carries no FIGI, CIK, type or delisted date. Repeat on 2027-01-08 over that full trading week; both lists are captured daily
  until then. Rule for the nightly: a new ticker without confirmed identifiers is held and alerts, never given a guessed key.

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

## 5m, 15m and 1h for every name (owner 2026-12-31; after the 442 read and its segment replay, raw load by 01-22)

The minute files are read once. That pass writes raw 5m for every remaining name; canonical 5m, then 15m and 1h, are built from
the database, never re-read from files (owner, STATE "Load all names").

- [ ] One pass over the minute files for every placed name and year with no raw 5m, members included, 2026 to date too.
  Full-year query 2003-2025: 19,315 names never in a universe month, 89,199 name-years; 2026 is not counted yet. None of
  those 19,315 is on the 442 study grid. Lists: `logs/lead/price-table-1230/supplement_name_years.csv`. It runs `--raw-only`, which today takes
  only names with a membership row, so that gate is widened. The files are on disk (5,864 sessions, 2003-09-10 to
  2026-12-30, names and sizes match the manifest; sha256 not rehashed), so this does not depend on the vendor plan. Disk is not
  measured: 3ad58d sizes raw and canonical on both hosts first, and the load does not start without room.
- [ ] Two gaps accepted at the raw-only review (19da3cf4b, 2027-01-01): an unmarked month is alerted for one run only, so
  if the pending file cannot be written on a month's last loading night the alert ends after 26 h (until fixed, act on it
  the same day); a kill between a download and the marking of a late file leaves that day in the manifest but not owed.
- [ ] The nightly loads raw 5m for every placed name. Today it passes the `tier_5m` names and `--all-tickers` refuses 5m.
  Names outside the tier load raw only until the canonical step below; `--raw-only` refuses `--identity-file`, which the
  nightly passes, so this needs code.
- [ ] Before that build: replace the `partial_constituents` rows in `bar_quality_flag` with a count column on the 15m and 1h bars
  (lead 2026-12-31). The flags hold about 68M rows at about 300 bytes each, against about 33 for the bar itself; every name's 15m and
  1h would add about 85 GB of them (estimate from 60 names). Readers to move first: `services/bar_derivation.py`, the
  reconciliation audit and its checks, `ops_canonical_summary_card.py` (it counts rows by rule). The table stays for real quality flags. Compare old and new answers on
  every stored bar before the rows go. Room for the bars themselves: about 90 GB (estimate from 14 sample days).
- [ ] Canonical: select 5m from raw for every loaded name, then `bar_derivation --stage grid` for 15m and 1h.
  November 2026 raw for names outside the tier (seeded at the nightly's landing) has sessions before 11-16, where the 5m
  policy still gives Massive: early November becomes selectable for those names here.
- [ ] Nightly after that: canonical 5m is Alpaca's after 2026-11-16 and the Alpaca nightly pulls active names only, so the rest
  need the Massive 5m policy change ([650](650-forward-feed-covers-a-quarter-of-the-stage-2-members.md)).
- [ ] Completeness check, every name and year. `slot_coverage` (`services/bar_integrity_intraday.py`) judges only the months a
  name is in `tier_5m`, and the scrub judges only bars that exist, so neither could show this gap.
  - Raw: start from the files. For each (ticker, session), compare the 5-minute slots that traded with the raw Massive 5m
    rows of the security holding the ticker that day. Each slot is loaded, explained (no span, excluded by list, outside the NYSE
    regular session, which the loader drops) or missing, with no remainder. A held name still loads raw, so a hold explains nothing here.
  - Canonical: for each (name, session), 5m against raw 5m in the regular session, and 15m and 1h against the edges that
    5m implies. A hold is a written reason here.
  - Extend `scripts/ops/bars/ops_unloaded_days.py` if it fits: it compares canonical 1d by day and exits 1 on unexplained
    rows; the 5m mode reads `ohlcv_raw` by slot and only reports.
  - A disclosure: it gates nothing in 442 and fails no data gate. Done when missing is zero or each remainder is listed
    with its reason.

## Not built by landing 2 (2027-01-01)

- [ ] Reopen for renames with accepted loads: `--end-span S --ticker T --valid-to open --accept-loaded-rows` does it
      and lists the load rows (built 2027-01-01 with 851's mode); the rehearsal is still open. The nightly only proposes
      renames until then. One writer step that
      retires the new span, reopens the old one and lists the rows loaded under the retired span; rehearse it rolled back on
      one of the 2027-01-01 renames once a load cites its new span (lead ruling 2027-01-01).
- [ ] Rule 2: the three closed names are reopened by the `--open-span` mode in
      [851](851-identity-holes-before-a-names-first-span.md).
- [ ] CRH and FTAI (ruling 1c) are typed by hand with the same mode.
- [ ] `ops_massive_reference_capture` accepts a dashed `--captured-at`, and the raw writer then skips the folder without a
      word (it reads 8-digit manifest names only). Refuse the dashed form.

## The freshness guard stays (lead ruling 2027-01-01)

A night with no list, or a refused key, ends `stale_captures`: no load, no identity change, files kept, and the next good
night loads the backlog. A day loaded against a list older than it can miss a new name for good.

- [ ] If the vendor still serves day files after 01-09 but no lists, loading stops every night until another list source
      is in. Compare Alpaca's list with Massive's on 2027-01-08; the ruling on what the nightly then trusts is due that day.

## Open: a stale map on the night that records a month (codex read, 2027-01-01)

- [ ] A map update that refuses on the night loading a month's last session leaves that month recorded on the old map.
      The next good night loads only open months, and the stale gauge returns to 0, so nothing names the month again.
      Reproduced on the nightly's fakes (stale 11-30, good 12-01: November is not reloaded). An open month heals by
      itself. The lead rules on a fix.


## Splits on held names (2027-01-02)

Recorded splits on held names reach canonical 1d only when the hold lifts, 12-24 to 01-02 here (CRIS, LAB~00S8WQB6,
TGL, TGHL).
