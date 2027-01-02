---
objective: O2
status: pending
priority: P2
filed: 2026-12-25
source: read-only count of 2026-12-25; lead ruled the same day to disclose before the 442 read and fix after it
owner: lead
claimable: false
---

# Identity: missing spans, missing sessions, reused tickers, and the company-to-ticker table

Absorbs 848, 716, 849, 862, 782, 624, 810.

## What it gets us

Canonical bars are loaded by identity span (`ticker_event`). This is the one identity todo: every name that traded has
its bars under the right security from its first session, no series mixes two issuers, and one dated company-to-ticker
table exists.

## Order and gates

- After the 442 read and its segment replay: spans, loads and selections are canonical writes and change the research
  universe. Code is prepared before the read.
- The load and rebuild are part of the one rebuild ([846](846-dividend-data-fix.md) stage 2), after the code work.
  [847](847-next-tradeable-daily-book.md) may run before it, with the missing names disclosed (lead ruling).
- Spans land as a map amendment through the pit ticker map (`ticker_entity_map_writer`); the pit map owns identity.
  New spans move the pinned closed-list candidate digest, so state the change in the preregistration before any freeze
  that uses it.
- A file in a fingerprinted closure (`integrity_checks.py`, `member_history.py`) lands only while no counted run or
  `ic_measure` run is pinned or resumable.
- Load from the Massive day files on disk (no vendor needed after 2027-01-09).

## Sessions traded before a name's first span

Canonical 1d is absent before the first live span. HPQ's span starts 2015-10-19; the day files hold HPQ from 2003-09-10.
Count 2026-12-25, members missing 63 or more sessions (script and rows in `logs/lead/identity-hole-1225.{py,csv,md}`):

| mechanism | members | ever tier_5m | name-years missing |
|---|---|---|---|
| Name is on the map's `before_first_event` gap list (the HPQ type) | 39 (35 stock, 4 ETF) | 33 | 238 |
| Other span starts, mostly month-end | 270 (187 ETF, 70 stock, 13 ADR) | 103 | 502 |

- All 39 miss a year or more; 32 are confirmed by identifier (same FIGI under the same ticker before the span start, run
  dropped as `already_live`, `span_accounting.csv`, map of 2026-11-21).
- Of the 270, 122 miss a year or more; 3 have identifier evidence.
- Largest of the HPQ type: FCEL, GE, HON, ITT, OCN (3,100 sessions each), HPQ (3,048), NOV (2,721). AIG's bars start
  2009-07-02, so 2008 is absent.
- Renames are mostly split across two instruments (TAP and RKY, TRV and STA, M and FD, ELS and MHC), not missing. They
  still shorten every long lookback and membership; the fix differs.

Not measured: gaps between a name's later spans. Member counts undercount.

Owner 2026-12-25 09:00 EST, relayed by the chief, exact: "we shpuld be filling these data gaps". Owner 09:43 EST,
relayed, exact: "1 yes", to "Fill the price history gaps after the first book's result (442), rather than before?"
(told: no delay, done in the rebuild already planned after the result, code prepared now, 442 runs without this history).

Month-end class (lead ruling 2026-12-25): the pit map starts a span at the first month-end the snapshot could key the
ticker. Before that, 166 names (159 name-years, mostly ETFs) were not in the active list and 100 (328 name-years) were
listed with no composite FIGI and no CIK. Ruled: extend runs back over the unkeyed months only; absent months stay out
until a second witness exists; every name mismatch goes to a reviewed list, never the rule. No write or install before
the 442 read and a dated preregistration amendment. Rule fixed before the first plan run
(`src/intelligence/bars/ticker_entity_map_backfill.py`, `scripts/ops/bars/ops_pit_backfill_plan.py`): trading unbroken (no
absence of `GAP_SESSIONS` = 5 or more sessions and no close-to-close step of `PRICE_JUMP` = 1.5 times; a split-dated step
also stops); no other live span holds the ticker or symbol; the month's one active record has no identifier, the anchor
record's type and an overlapping name. Tightened after review: a name matches only on words other than instrument words
(ADR, fund, trust, technology and the like); months that match the keyed record before them at least as well as the anchor
go to the reviewed list.

Dry plan of the dropped runs (2026-12-25, `ops_pit_backfill_plan --dropped-runs`, the 39 gap-list members and the 13
spanless names): 56 spans for 51 names (`data/pit_backfill_plan/20261225g/`). CFFN gets nothing (its run starts after its
span). ABCB, T, WSBF, IGF, SCZ and TUR add days, not years (month-end class). The when-issued runs ACAw, MSGw, HPQw, FNFw
and HLTw are refused (`refused.csv`, reason `when_issued`; lead ruling 2026-12-25). Nothing is written to the database.

- [ ] A review of the dry plan before any apply.
- [ ] Map amendment that places the 32 identifier-confirmed names first (`ticker_entity_map_writer`).
- [ ] Load 1d from the Massive day files on disk, with the splits and dividends inside the recovered period.
- [ ] Rebuild membership and features for the changed names.
- [ ] Diagnose the month-end class before deciding whether to fix it, and decide on the two-instrument renames.
- [ ] HPQ has no bars before 2015-10-19 (found by the spin-off count); other names of that kind unchecked.

## Done when

- The standing unloaded-days check of [843](843-whole-market-capture-and-one-freshness-monitor.md) runs and reports these
  names as filled.
- The HPQ-type names hold canonical 1d from their first traded session or carry a written reason, and the month-end and
  rename classes have a fix or a recorded decision.
- Every instrument with canonical 1d bars has a span or a recorded reason it cannot, and the universe build says so.
- One dated company-to-ticker table exists.

Old text: `git show fe1ec86f3:.planning/todos/pending/851-identity-holes-before-a-names-first-span.md`.

## From 848: names with no ticker span are outside the universe

The universe build (`_PLACED_SYMBOLS_SQL` in `services/universe_membership_writer.py`), the 1d corpus and the panel read
only days a live span places on a symbol. Count 2026-12-24: 13 equity instruments, all active, have no live span: ACA
ACVA BZH CCO CRH FTAI KVUE LXP MSGS PSKY QRVO ROKU WBD (the other 22 spanless instruments are futures and FX; no inactive
equity). 10 delisted 2026-10-02 to 11-09. PSKY renamed to SKYD on 10-06 (same share-class FIGI). CRH and FTAI trade;
Massive serves no FIGI for them, only a CIK. Cause: the map needed an IBKR ISIN (9 names) or a FIGI in Massive's answer
(CRH, FTAI); PSKY was asked on a date it was not listed. None has a `universe_membership` row, a 1d `feature_vectors` row
or a Massive 1d raw row, so run 9e302e3b and the 442 panel omit them. The universe rule would have admitted 1,212
name-months since 2016 (723 in the 5m tier), about 12 names a month in 2025, 0.2 percent of the cross-section; latest
month 5 names (CRH FTAI KVUE LXP ROKU). Not counted: months before 2016, tickers that never became instruments, members
whose spans cover only part of their bars.

Lead ruling 2026-12-24: disclose for 442, fix after the read. The fix costs spans for 13 names, 1d features for them (S0
refuses a member without a 1d batch), a rebuild of past membership months (the writer only appends) and a dated amendment.

- [ ] Spans for CRH (from 2006-03-01, `CRH~1267753` holds the ticker before), FTAI, PSKY and SKYD (650 lane).
- [ ] Spans for the 10 delisted names: find why the point-in-time build skipped them and fix that rule.
- [ ] Membership rebuild with them, with the November and December builds after the read.

Old text: `git show fe1ec86f3:.planning/todos/pending/848-names-with-no-ticker-span-are-outside-the-universe.md`.

## From 716: place the thirteen liquid equities with no Massive span, and record MSGS to MSGK

The same thirteen names as 848, compared one by one. Each is Alpaca only from 2016 and has no Massive raw row (the
all-ticker load wrote raw only for placed spans). Median close x volume in $M and canonical 1d span:

| name | $M | canonical 1d | identifiers (2026-11-26 overview capture) |
|---|---|---|---|
| ROKU | 502.1 | 2017-09-28 to 2026-11-06 | FIGI BBG001ZZPQJ6 |
| KVUE | 353.0 | 2023-05-04 to 2026-10-30 | FIGI BBG01GHX8D41 |
| WBD | 330.6 | 2022-04-11 to 2026-10-05 | FIGI BBG011386VF4 |
| QRVO | 125.7 | 2016-01-04 to 2026-10-02 | FIGI BBG007TJF1N7 |
| PSKY | 102.1 | 2025-08-07 to 2026-10-05 | FIGI BBG01VS5NK99 |
| MSGS | 31.6 | 2016-01-04 to 2026-10-26 | FIGI BBG007FG0C23 |
| CRH | 27.2 | 2016-01-04 to 2026-11-27 | CIK 0000849395 only |
| LXP | 18.4 | 2016-01-04 to 2026-10-30 | FIGI BBG000BQ87G8 |
| ACVA | 17.7 | 2021-03-24 to 2026-10-15 | CIK 0001637873 only |
| ACA | 15.8 | 2018-11-01 to 2026-10-22 | FIGI BBG00MH45044 |
| FTAI | 9.5 | 2016-01-04 to 2026-11-27 | CIK 0001590364 only |
| BZH | 7.1 | 2016-01-04 to 2026-10-19 | FIGI BBG000C09J59 |
| CCO | 2.5 | 2016-01-04 to 2026-10-14 | FIGI BBG000SSC5C9 |

Without a composite FIGI the prereg key falls back to CIK plus share class plus type. "No identifiers" in Amendment
2026-11-21b meant our instruments (IBKR never resolved them), not Massive. MSGK (active) carries MSGS's FIGI
BBG007FG0C23 and CIK 0001636519: MSG Sports was renamed MSG Knickerbockers at the 2026-10-27 regular-way date of the
Knicks and Rangers separation, one security. MSGR (BBG024DQ0TL0, CIK 0002132873, listed 2026-10-21) is the spun-off MSG
Rangers, already `MSGR~24DQ0TL0` with Massive 1d from 2026-10-30. Size (2026-11-30, entry rule approximated): 1,213
name-months since 2016 against 604,489 member name-months, 566 above the 5m tier floor; several are takeover targets or
split companies, so the omission drops some takeover-premium returns. Lead ruling 2026-11-30: disclose at each freeze as
already preregistered; do not hold a pin for it. The overview capture of 2026-12-02 holds entries for all 13 plus MSGK
and MSGR (checked 12-31).

- [ ] Placement, later, as a heavy window after the first counted sweep: give each instrument its identifier and place its
      pit runs as spans (the P1 install path: scratch map, review, rehearsal, install), then the Massive 1d load for the new
      spans, the canonical rebuild and the membership rebuild
      (`docs/operations/stage2-membership-rebuild-runbook.md`). The rename MSGS to MSGK becomes a span change under one key,
      under `docs/foundation/instrument-onboarding-sop.md`; MSGR keeps its own instrument.
- [ ] Record the closed-list effect: these names left the active list before L = 2026-11-09 except CRH and FTAI, so the
      closed-list candidate hash moves only by the two that are live at L; state the change in the preregistration before
      any freeze that uses it.
- [ ] After the placement window, all 13 have live Massive spans, and the membership build admits each one on the
      month-ends where it meets the rule (or a written reason per name it does not).
- [ ] MSGS and MSGK read as one security across 2026-10-27, and todo 714's `freshness_1d` and `session_coverage` failures
      for MSGS clear or are explained by the rename.

Old text: `git show fe1ec86f3:.planning/todos/deferred/716-place-the-thirteen-spanless-liquid-equities.md`.

## From 849: an empty-history span past a name's first stored 1d bar hides holes

`ohlcv_empty_history` says a vendor served nothing for a span. `judge_name_1d`
(`src/intelligence/bars/integrity_checks.py`) and `member_proven_start` (`src/intelligence/bars/member_history.py`) count
every session inside it as answered. So a span that reaches past the first bar hides holes, lifts `session_coverage` and
can date a proven start too early. Count 2026-12-24: 17 of 218 1d spans reach the first tradeable bar or later; 12 overlap
by one bar. Of the other five (POWI, MDU, ODFL, OLED, AZTA, all first bar 2003-09-10), only POWI's proven start depends on
the span: 223 sessions with no bar (2006-08-02 to 2006-10-27, 2006-12-19 to 2007-08-10) count as answered, and the start
moves from 2003-09-10 to 2007-08-13 without it (span 2000-01-03 to 2007-08-10).

- [ ] One shared rule for both functions: a span answers no session on or after the name's first stored bar. Test first,
      with a POWI-shaped case. Check the 1d coverage in `services/corpus_rerun_data_gate.py`, which reads the same spans.
- [ ] A moved proven start changes which name-years a counted test reads. Land it only while no counted run or
      `ic_measure` run is pinned or resumable (both files are in fingerprinted import closures), and disclose each start
      that moves.

Old text: `git show fe1ec86f3:.planning/todos/pending/849-empty-history-spans-past-the-first-stored-bar.md`.

## From 862: a cleared identity row cannot follow a vendor that alternates issuer CIKs

`config/bars/identity_cleared.csv` holds one row a name, for one exact set of listing identifiers. Where the vendor
alternates the issuer CIK between `tickers_active` captures, a released name is held again on the next change and its
canonical bars come and go. Twelve preferred classes stay held for this reason; this replaces the 2026-12-27 ruling to
release them. Ours is the CIK `security_identifier` holds:

| names | ours | 12-26 | 12-27 | 12-28 | 12-30 |
|---|---|---|---|---|---|
| PCGpA, B, C, D, E, G, H, I, X | 0001004980 | 0000075488 | 0001004980 | 0000075488 | 0000075488 |
| CMSpB~201533, CMSpC~201533 | 0000201533 | 0000811156 | 0000201533 | 0000811156 | 0000201533 |
| EPpC | 0000887396 | 0001506307 | 0000887396 | 0001506307 | 0000887396 |

- [ ] PCGpX's listing names PG&E Corporation, not Pacific Gas and Electric Company, and needs its own look.
- [ ] A cleared row may hold a reviewed set of issuer IDs for one name. An ID outside the set still holds the name; a
      change inside the set changes nothing. After the 442 read, with the identity repair group (851 and
      [857](857-load-all-names-and-keep-the-identity-map-current.md)).
- [ ] Done when the twelve stay released across a capture that changes their CIK.

Old text: `git show fe1ec86f3:.planning/todos/pending/862-identity-cleared-row-holds-a-set-of-issuer-ids.md`.

## From 782: sessions under Nasdaq's temporary D suffix are missing

After some reverse splits and reorganizations a name trades about 20 sessions as TICKER+D. No span covers that ticker, so
the loader skips them and canonical 1d has a hole (ASML 2007-10-01 to 10-26, 20 sessions as ASMLD; GPRE 2008-10-15 to
11-07, 18 as GPRED). A scan of the day files (runs of 9 to 25 sessions, base ticker absent, 1d on both sides) finds 44
runs and 847 missing sessions; 10 runs (9 names, 193 sessions) fall in universe member years: PEIX, IAC, ETFC, CTIC (two),
CRAY, BANR, ATVI, ASML, AMCC. Shorter, longer and edge runs are not counted, and a D ticker that is a different security
is not excluded name by name. P2: several also carried an unrecorded split on that date (todo 781, closed; d1bab8a62). 5m:
ASML 2007 is a tier month and is expected to keep failing slot_coverage after the 32-name load (inferred). The old text
waits for todo 650's identity work, and a 1d write moved the inputs of run 8432096a, so it waited for the 771 recheck and
slot K replays.

- [ ] With todo 781: add the D-ticker spans for the member-year runs and load them.
- [ ] Todo 781's pin check needs five of these loaded: ETFC 2010, CTIC 2007 and 2011, FNSR 2009 and ROSG 2011. The last
      two are outside the member-year list above: ROSG's run has no member year, and the scan missed FNSR because its FNSR
      span already stops at 2009-09-30, so only three D sessions fell inside a span.
- [ ] Rename-month holes (from 793): about 71 names fail 5m slot_coverage with whole sessions missing in single rename
      months (WYND 2018-06, DAY 2024-02, XIFR 2025-02); the sessions sit under a predecessor ticker we do not hold, so 1d
      has the same hole. 21 of 17,420 tier_5m name-years of 2018-2025 (0.12%): disclosed, not gated. For each rename month,
      identify the predecessor ticker's bars from the vendor ticker history (Massive `ticker_event`, day files), load them
      under the surviving symbol by the identity path and re-measure the 1d and 5m verdicts, or record the month as
      unrecoverable with the evidence. Estimate 4 to 8 h (not measured). Breakdown in
      `logs/lead/770-g3-class-breakdown-1217.md`.

Old text: `git show fe1ec86f3:.planning/todos/deferred/782-temporary-d-suffix-sessions-missing-from-bars.md` and
`git show 204020db2:.planning/todos/pending/793-rename-month-tracing-from-predecessor-tickers.md`.

## From 624: reused-ticker history reaches canonical (SN and the other breaks)

Canonical `SN` holds two securities: Sanchez Energy (CIK 0001528837, month-ends 2011-12-30 to 2023-06-30, Alpaca real
volume 2016-01-04 to 2019-02-19, then 1,118 zero-volume sessions) and SharkNinja (CIK 0001957132, from 2023-07-31). The
defect is a cross-issuer return series. Ruling 2026-11-17: the pit ticker map owns identity; no proven-start floor. State
2026-12-02: disclosed, not material (787 Sanchez bars sit outside every membership year and before the hole;
`proven_start_1d` 2023-07-31, `session_coverage` passes; a bar reaches a member row only through a declared memory above
about 1,170 sessions or a reader that counts bars; neither exists). Excluding SN under the data-exclusion rule (`.claude/rules/market-data.md`) would delete a valid
series and is not the rule. Gate: the pit map settles SW and SLM. P3.

Identity cuts ruled from bar evidence and witnesses (the sweep holds an identity line for each of FAF, SN, SSB, SW and
THRM in `config/corporate_actions/sweep_dispositions.csv`; an identity line whose break is gone fails `--strict` at once,
so remove it when the cut applies):

| name | cut | security before the cut |
|---|---|---|
| SN | 2023-07-31 | Sanchez Energy |
| FAF | 2010-06-02 | parent First American Corp (CIK 0000855182, then CoreLogic); FAF is CIK 0001472787 |
| SSB | 2004-03-09 | Citigroup structured note, the note's Massive bars run 2003-09-11 to 2004-03-08 and are not SouthState; from 2004-03-09 Massive matches IBKR (South State) |
| SW | 2024-07-08 | other issuers under Alpaca's current-symbol key; Smurfit Westrock CIK 0002005951 |
| THRM | 2012-06-13 | Thermage bars 2006-11-10 to 2009-01-09; Gentherm CIK 0000903129 after |

SNEX (route row) and RTX (Alpaca route rescale plus the Carrier and Otis disposition) are applied; SVRA's three steps were
ruled real moves (same CIK 0001160308).

- [ ] Measure the class from the map and `ohlcv_raw` (read-only), with a count and the names: how many active names have raw
      bars under a ticker before the security's own first date by the map (start with the coverage-red set of the D4 rerun;
      NIQ and BELFA have raw holes of their own).
  Coverage-red names on 2026-12-02, not checked for reused tickers: ACA, BOW, CTVA, KVUE, LXP, MSGS, PSKY, ROKU, SCCO.
- [ ] ARES: its map span overlaps its Alpaca-only policy window; its Alpaca row was to be re-windowed to 2018-11-26 after
      the s3 install. Check that it was.
- [ ] Decide the mechanism with the 609 and `wt-pit-map` owners; write it into the unified design section on identity.
      (Either selection filters bars by the map's span for the instrument, or the instrument row carries the security's
      first date and canonical selection starts there.)
- [ ] Build in a detached worktree after Part F and the post-D1 landings; rebuild affected names' canonical.
- [ ] SN canonical starts 2023-07-31 and `session_coverage` and `proven_start_1d` pass without a floor; no name's series
      crosses two CIKs by the map; independent review; unit suite exit code.
- [ ] SW 2016-05-16 stays listed by the sweep (verdict `unrecorded_split`, so an identity line cannot rule it): exclude
      Alpaca's SW bars before 2024-07-08 by the pit map span.
- [ ] SSB: the pit lists the note as holder to 2014-05-30, which would exclude ten valid South State years. The map span
      needs the bar-evidenced cut (2004-03-09) and a recorded known pit gap. Also CIK 0000935113 appears for AMERIGON in
      three 2012 snapshots against Gentherm 0000903129: the identity key needs the entity's CIK.
- [ ] HLT 2016-12-13: decide which entity the Massive series before 2017-01-03 belongs to (the Hilton spin-offs and reverse
      split of January 2017 meet where Massive's history starts).
- [ ] ENOV 2022-03-21: a ticker whose security changed in March and April 2022; needs the pit map's span before a
      mechanism.
- [ ] SLM: the installed map keeps an open span from 2003-09-10 while its gap row `ticker_claimed_by_other_security` says
      another security (id b0b4501b) held the ticker 2005-07-11 to 2011-12-16. The policy plan clipped the range to
      Alpaca-only (2016-01-04 to 2026-11-16), so a Massive row in that window has no canonical winner. Leave the rows until
      the map settles it (lead ruling 2026-11-17).
- [ ] HZN: Black Hills (BKH, last bar 2026-11-13) became Bright Horizon Energy (NYSE: HZN, from 2026-11-16); `instruments`
      already holds an older inactive HZN issuer. Onboard the new HZN by the onboarding SOP, its own instrument, not BKH's
      continuation (ledger 2026-11-24h; BKH has a `listing_end`, migration 616).
- [ ] BIP Inc.: BIPC merged into it (last session 2026-11-20, `listing_end`, migration 619) and `instruments` holds inactive
      `BIP` rows from an older issuer. Onboard the new listing as its own instrument when it has bars.

Old text (vendor price levels, per-break evidence): `git show fe1ec86f3:.planning/todos/deferred/624-reused-ticker-history-in-canonical-sn.md`.

## From 810: an issuer keyed by CIK linked to listings by composite FIGI

Design: section "Entity table design" of [the data dictionary plan](../../../docs/plans/2026-12-19-data-dictionary-plan.md)
and [the idea doc](../../../docs/ideas/platform-semantic-and-entity-layer.md). The old gate waited for a preregistration
naming a filing field as a member input; the owner's later phase order (2026-12-26) puts this table in the one data
rebuild, and the later ruling is used. The blocker stays: the vendor CIK is the current issuer stamped on every month-end
(DIS carries its 2019 holding-company CIK from 2003), so a join for years before a CIK last changed needs a dated source.

- [ ] Entity table (`listing_issuer`: listing key, CIK, validity from `security_identifier` and `ticker_event`,
      evidence class, read view), CIK split out of `cik_ticker`, planner and writer as in the design; migration number
      checked at write time.
- [ ] EDGAR header pull, design first (lead ruling 2026-12-19: header-only holds): filing index and submission headers as
      filed (CIK, form type, filing date, period, filer name and former names), no financial statement data sets. Which
      index gives them; raw table under the raw-capture rules; fair-access limits and a generic contact header, never
      personal details; size; how a header becomes a `listing_issuer` span (`as_filed_header`); the earnings events table
      would use the same capture. Done when the design is in that plan section and the lead rules.

Old text: `git show fe1ec86f3:.planning/todos/deferred/810-entity-table-issuer-by-cik-listing-by-figi.md` and
`git show 204020db2:.planning/todos/pending/817-edgar-filing-header-pull-for-dated-cik-history.md`.

## One writer mode to open a span by hand (from 857, lead ruling 2027-01-01)

- [x] `services.ticker_entity_map_writer --open-span`, with its way back (`--retract-span`), dry run by default (built
      2027-01-01; no span applied yet). It covers the three closed
      names of 857 rule 2, a reopen after a load, and the two verified spans for CRH (Massive from 2006-03-31) and FTAI
      (from 2015-05-15) on their existing instruments (comparison and rolled-back rehearsal:
      `logs/lead/857-hand-0101/crh-ftai/`). Typing CRH and FTAI in `security_type` afterwards moves the pinned candidates
      digest (todo 848's population, now in this file).

Dry run of 2027-01-01 (rolled back, `logs/lead/857-hand-0101/open-span-dry-0101.out`, after the review fixes):

- A start before the first loaded capture that confirms the name (2026-11-10 is the oldest loaded) needs `--start-proof`; a
  name the listing does not confirm by identifier (CRH, FTAI) needs `--identity-proof` as well. Read `matched_on` for
  each name at apply.
- So AGXI, NLST, NTZ, RITR and SKYD, which traded before a loaded capture confirmed them (first confirmations 12-04,
  12-04, 12-24, 12-19 and 11-10), each need that proof written at apply time.
- CRH and FTAI open from 2016-01-04, where the close comparison starts. CRH from 2006-03-31 and FTAI from 2015-05-15
  stay a gap: nothing on disk proves those days.
- Both also need `--attach-cik` after the open, or the identity check leaves them unresolved (rehearsed rolled back).
- SKYD opens before 2026-11-09, so typing PSKY in `security_type` later moves the pinned candidates, as typing CRH and
  FTAI does. `--retract-span` refuses once the removal would move them.
- BFLR has ended: it is refused. PSKY's own sessions before SKYD have no span.

## A closed span (lead ruling 2027-01-01; built, applied after landing)

- [x] `--open-span` with a required start and end, proven by the delisted list or by a dated capture taken while the
      name was listed, with the same conflict refusals. It covers BFLR, PSKY from 2025-08-07 to 2026-10-05 and about ten
      names of this file delisted between 10-02 and 11-09 (KVUE and ROKU among them). Loading is every name, complete.

## Composite FIGI against the month-end lists (read-only count, 2027-01-01)

Of 17,013 map names holding a composite FIGI with a month-end list inside a span, none contradicts the newest such list.
40 differ from some older list: 23 under the same share class, 17 under another (XOM, BLK, APA, SIRI among them). They
look like reorganisations, which change a FIGI by right; not proven one by one. Nothing changed (lead ruling).
`logs/lead/857-hand-0101/composite-contradicted-0101.csv`. No action.
