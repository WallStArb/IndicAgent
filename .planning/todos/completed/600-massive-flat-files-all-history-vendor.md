---
status: completed
objective: O2
priority: P0
filed: 2026-11-07
source: owner ruling 2026-11-07 (reverses the 2026-11-04 decision not to buy pre-2016 history)
---

# Onboard Massive flat files as a vendor: all symbols, all history

## What

Owner 2026-11-07: "no reason not to have it and use it". Buy one month of the Massive Stocks
Advanced plan and keep every flat file. Owner 2026-11-09 sets the scope: both SIP aggregates
(`us_stocks_sip/minute_aggs_v1`, `us_stocks_sip/day_aggs_v1`) at full depth (2003-09-10) to
the present day. The files are unadjusted consolidated SIP. They replace the IBKR pre-2016
bottleneck (about 4 names an hour) and, for the first time, bring in delisted names.

## State (2026-11-10)

- Plan purchased; the paid S3 key is in `.env` as `MASSIVE_S3_*` (the dashboard
  `MASSIVE_API_KEY` is separate).
- Inventory: 5,829 trading days per dataset, minute 86.8 GB and day 1.0 GB, matching the NYSE
  calendar with no missing or extra days. Serve times (LastModified, ETag) for every key are
  in `data/massive/manifest/servetimes_*.jsonl`.
- Full download complete 2026-11-10: all 11,658 files (82 GiB) in `data/massive/files/`, manifest
  records for every inventory key, `--verify` re-hashed all of them with 0 defects. Downloader:
  `scripts/infrastructure/massive/massive_download.py` (credentials on stdin since 15719adb0).
- No separate pilot (owner 2026-11-10: Massive is used regardless). The checks that decide how names
  and spans load are section 8a of the admission design; the old runbook is archived
  (`docs/plans/archive/2026-11-09-massive-pilot-basis-study.md`).
- Admission design, ruled by the lead: `docs/plans/2026-11-10-massive-admission-db-design.md`.
  It is the admission-day execution plan, covering the vendor and kinds, the reader, the 5m
  rescale, the ticker map, the policy switch, and the docs that move with it.

## Rulings in force

- Massive is the yardstick (owner 2026-11-10). Disagreements count as incumbent defects only
  when a third witness agrees (design section 8a).
- Survivorship is measured and disclosed, never a gate (owner 2026-11-10: "there's no better
  option - its the best choice regardless if 70% or 100%").
- Raw is a mapped projection: the archived files are the as-served, ticker-keyed record, and
  a Massive load whose identity premise was wrong can be retracted by load id. This is a law
  528 amendment that the owner rules on together with the admission verdict.
- Pre-2016 5m: Massive primary with no default IBKR fallback; IBKR serves only the gap-list
  names, through symbol rows.
- Canonical stays split-adjusted: selection rescales Massive rows from `corporate_action_current`,
  pinned by a recorded-at horizon. Massive's splits endpoint, captured by a parallel lane,
  is the reconciliation input.
- Storage (lead 2026-11-09): the vendor files as delivered are the keep-everything artifact;
  1m loads into raw only if a hypothesis needs it. A Parquet mirror of canonical is a measured
  decision at the corpus-rerun pilot, not a default build.
- No corpus compute until the data is complete (2026-11-04). The IBKR 5m backfill runs until
  admission and stops then.

## Open

1. Backup of the files and the raw dumps, mandatory before the plan lapses (the files cannot be
   replaced afterwards). Destination (owner 2026-11-10): the owner's second machine (HX370, 64 GB,
   2 TB), pending setup. Today (2026-11-14) the archive has two copies in one site: ubuntu1 and the nightly pull mirror on ubuntu2 (`indicagent-data-mirror.timer`); there is no off-site copy (owner 2026-11-15, todo 618 closed as accepted risk); the owner dropped the HX370 copy on 2026-11-26. Shape when it is: copy
   `data/massive/files/` and `data/massive/manifest/` with checksums, then run the downloader's
   `--verify` against the copy (manifest sha256 is the proof), keep the copy read-only.
2. The owner's admission call (bundled with the law 528 amendment); no verdict step.
3. Admission execution per the design doc, section 8.
4. Deletion list after admission (owner 2026-11-07, strengthened 2026-11-10; Opus review
   before anything runs). Candidates: the IBKR pre-2016 leg (the 534 campaign and its fetcher
   lane), the 596 ask-ledger readers, the completeness gates the file manifest replaces, the
   per-era `bar_source_policy` matrix if one vendor suffices, and the IBKR gateway itself (the
   container, the 607 mitigation, the 544 upgrade decision) if IBKR keeps no data role.
   Delete mechanism, never data.
5. Measured decisions, later: consolidating the nightly update onto Massive (publish lag from
   runbook A12; Alpaca nightly is the incumbent); post-2016 consolidation onto one vendor;
   stage 2 universe (dead names, point-in-time membership, the key rule for reused tickers).
6. Layer refinements not covered by the design doc: session calendar as data (RTH, the 23/5
   SIP session from 2026-12-06, holidays and early closes, read by selection); `trade_count`
   (Massive `transactions`, Alpaca `n`) and Alpaca `vw` as nullable raw columns, kept out of
   compute until a consumer exists.
7. Filings (EDGAR index, 8-K, Form 4) were not captured with the reference set: size one month,
   then decide by 2026-12-01, before the plan lapses; EDGAR direct stays the clean source for
   original filing dates (moved from the archived catalog draft,
   `docs/plans/archive/2026-11-10-data-layer-catalog-and-refinements.md`).

## Done 2026-11-11 to 2026-11-13 (condensed 2026-12-06; detail in git history and the archive tags)

- done: raw loads 2026 to 2003, 1d and 5m, through the bulk path (02f14f247; tooling 1561842d7); per year the compare showed 0 real differences, canonical unchanged, unselected delta equal to the dry-run count; 403.3M Massive rows in raw by 2026-11-12.
- done: 8a load checks, rounds 1 to 5 (rounds archived as tags `archive/massive-8a-first-run-2026-11-12` and `archive/massive-8a-load-checks`, round 4 at 124607da4); the independent review of round 4 said NO (synthetic injection showed a systemic price defect could not stop an era), r5j fixed it. r5j verdict: Massive admitted for 1d 2014 to 2026 and 5m 2003 to 2006, 2009 to 2012, 2014 to 2026; stopped 1d 2004 to 2013 and 5m 2007, 2008, 2013 (5m 2013 is one December window with a defect on the incumbent side; the 1d close-definition goal stays in todo 610). The r5j and r5k out dirs are the admission record (copied to data/backups).
- done: IBKR 5m backfill ended permanently (owner 2026-11-12; fetcher timer disabled); the keep-the-IBKR-rows ruling was superseded by delete-after-three-gates, then by the OWNER RULING 2026-11-13 below.

## OWNER RULING 2026-11-13: IBKR is removed entirely

Measured before the ruling: the only IBKR data Massive lacks is 1d 1998-12-28 to 2003-09-10 (703 names, about 672k rows, survivors only on a pre-2008 last-trade close definition, so dropped too); the 22 non-Massive instruments are inactive with no canonical bars. Order: step 7 with the no-IBKR policy, its checks pass, export and restore-verify, delete IBKR raw (Part F, done, ledger E22), retire code, gateway and docs. The 8a runner and the per-era plan builder compare against IBKR and are not landed (tags `archive/massive-8a-load-checks`, branch step7-plan-8a-input archived); step 7 uses a single-policy plan.

## Open items added 2026-11-14 (lead review of the Massive plans)

8. Pin the seam. `archive_end_of` reads the live manifest, so any added file moves the Massive-to-Alpaca seam (files through 2026-11-13 give 2026-11-16; the runbook sets `SEAM=2026-11-12`; the B4 evidence used an earlier end). Step 7 takes one fixed seam date through an explicit override on the plan and the delta script, recorded in the runbook, and B4 is re-ruled against that date. Raw loads and manifest growth after it are harmless; a seam that drifts under a gate is not. Check which seam the B4 delta used before ruling. LANDED 2026-11-20: the archive end is the recorded pin `config/bars/massive_archive_end.json` (2026-11-16, manifest hash at record), read through `src/intelligence/bars/archive_end.py`; `archive_end_of` is deleted, the four consumers take `--archive-end DAY` only as an explicit rehearsal override.
9. Deadline list, all before the plan lapses about 2026-12-10: renewal decided (owner 2026-11-26: lapse, so the nightly leaf stays off and canonical stays on Alpaca after the seam); filings sizing and decision by 2026-12-01 (item 7); entitlement probe (one request per candidate REST endpoint family not in the 2026-11-10 capture; a 403 means not entitled); the final pass (reference capture into a new `captured_at` directory, file catch-up, `--verify` and `--verify-etag`) on the day the 2026-11-30 month-end list is served, 2026-12-01 or 12-02 (`docs/operations/massive-final-capture.md`); no off-site copy (owner decision; copies are ubuntu1 and the ubuntu2 mirror).
10. Nightly leaf. `scripts/ops/bars/ops_massive_nightly.py` keeps the archive and raw current. Scope ruled 2026-11-14: new days only, never a month older than the newest raw day, a vendor repost writes an ETag drift report and a warning and is never reloaded unattended, timer off until the renewal call.

## Lapse checklist 2026-11-15

Items 5, 7, 9 and 10 are laid out with dated steps, commands, what cannot be recaptured and a renewal recommendation (owner decision) in `docs/plans/archive/2026-11-15-massive-plan-lapse-deadlines.md`.

Lead ruling 2026-11-15 (indicagent-52, on the lapse checklist): no filings capture from Massive. If filings are ever needed, EDGAR direct is the source (free, acceptance timestamps, does not lapse), as its own todo. Item 7 closes on this ruling once the owner's renew-or-lapse call is recorded.

## Status after step 7 (D6, 2026-11-16)

Items 2 and 3 (the admission call and execution) and the canonical part of item 4 are done: step 7 rebuilt canonical from raw under d2-v6 through D4, and the seam is pinned at 2026-11-16 (item 8). Item 4's data deletion is Part F (pending). Still open and dated: item 1 (off-site copy decision, owner), item 5 (measured decisions), item 7 (filings sizing by 2026-12-01), item 9 (the deadline list before about 2026-12-10, including the renewal call) and item 10 (the nightly leaf, off until the renewal call). This todo stays pending until those close; it moves to completed with the last of them.


## Catch-up of 2026-11-20 (item 9 steps 1 and 2 done, lead ruling on the seam)

`--restat` checked 11,666 keys: 0 drifted, 6 new. The catch-up downloaded those 6 files (84.1 MB, exit 0): the day and minute files for 2026-11-16, 11-17 and 11-18. They sit on disk only; nothing is loaded into raw, and the seam stays pinned at 2026-11-16 until a deliberate re-ruling. `--verify` and `--verify-etag` are still to run (heavy slot).

The manifest's last file day is now 2026-11-18, so `archive_end_of(manifest)` returns 2026-11-19, not the pinned 2026-11-16. Readers of the live manifest that would move: `ops_massive_policy_plan --switch`, `ops_massive_switch_delta`, `ops_identity_witness`, `ticker_entity_map_writer` (witness archive end) and the `ops_massive_nightly` leaf (not installed; no Massive unit or timer exists). `run_609.sh` does not read the manifest, and the installed selection policy rows are data, so canonical is unchanged. Fixed the same day: the archive end is now a recorded pin (item 8), so manifest growth moves nothing.

## Entitlement probe and tape sizing (item 9 step 6, 2026-11-20)

The plan entitles (HTTP 200) beyond the 2026-11-10 capture: stocks news, related companies, aggregates, trades, quotes, last trade and NBBO, snapshots, technical indicators, filings text (10-K sections, risk factors, 8-K), economy series, options contracts and aggregates, forex and crypto aggregates. Not entitled (403): all Benzinga families, the options snapshot chain, indices. Status lines: `data/massive/reference/probe_20261120.jsonl`. Flat-file bucket: only `us_stocks_sip` serves; crypto, forex, the four futures venues, indices and OPRA options list but return 403.

Tapes (exact from the listing, 5,836 files each, 2003-09-10 to 2026-11-18): `trades_v1` 4,121.5 GB, `quotes_v1` 15,226.6 GB. No bulk capture (lead, 2026-11-20): the full tapes fit nowhere and no consumer names them. Only the cost-calibration slice is kept (8 sessions of 2026, 92 GB, ubuntu1 only), and the owner (2026-11-26) added the last 20 published sessions before the lapse (327 GB, tool `massive_tape_slice`); uses, sizes and timing are in `docs/operations/massive-final-capture.md`.

Findings recorded in the idea docs: economy raw has no vintage or `available_at`, so a per-series release-lag rule is required before any use (`docs/ideas/signal-macro-context-layer.md`); news is testable only from 2016-06, mostly large caps, empty for dead names, so survivor-biased by construction, `published_utc` the only point-in-time field (`docs/ideas/signal-published-prior-shortlist.md`). Economy and news samples are raw files only (`data/massive/reference/economy/20261120/`, `news_sample_20261120/`), not loaded.

## Final verification (item 9 step 3, 2026-11-20)

After the catch-up (11,672 keys), `massive_download --verify` exited 0 (11,672 records, 0 superseded, 0 defects) and `--verify-etag` exited 0, run one after the other from `logs/massive_verify_20261120/run.sh` (logs `verify.log`, `verify_etag.log`, exit codes in `exit_codes.txt`). Both finished in about 2 minutes together (log timestamps 02:08Z to 02:10Z), not the 10 to 25 estimated. No file needed repair.

Owner ruling 2026-11-26: lapse the Massive plan (about 2026-12-10); renew only if it is needed at go-live (the plan's purpose, 20-plus years of history for all stocks, is met). No HX370 copy. Items 9 and 10 reduce to the final capture and verified mirror; the nightly leaf stays off.

Owner rulings 2026-11-26: lapse the Massive plan (about 2026-12-10), renewing only if go-live needs it (the plan's purpose, 20-plus years of history for all stocks, is met); no HX370 copy; keep the tape slice and add the last 20 sessions (slippage calibration and possibly execution timing of time-based strategies). Items 9 and 10 reduce to the final capture and the verified mirror (`docs/operations/massive-final-capture.md`); the nightly leaf stays off.

Tape slice done 2026-11-27 (lead): 20 sessions 2026-10-29 to 2026-11-25, 40 files, 327.2 GB, 0 missing, clean rerun exit 0 (detail in `docs/operations/massive-final-capture.md`). Left before the lapse: the final pass on 2026-12-01 or 12-02, once the 2026-11-30 month-end list is served; no expiry date is needed and the owner is not asked (owner 2026-11-27).

Final-pass scope line (lead e6, 2026-11-30, todo 716): the final pass must re-capture the overview (`/v3/reference/tickers/{ticker}`, dated where delisted) and the pit-list entries of ROKU, KVUE, WBD, QRVO, PSKY, MSGS, CRH, LXP, ACVA, ACA, FTAI, BZH and CCO, plus MSGK and MSGR, and its `--verify` must list them. They are the thirteen liquid equities with no Massive span; the 2026-11-26 overview capture already holds every identifier (`data/massive/reference/overview/20261126/`), so this guards the verify, not a first fetch.

Final pass done 2026-12-02 (indicagent-6b, lane from 7c). Lapse about 2026-12-10, plan not renewed. Stages, each launched with setsid and logged as `logs/massive_final_pass_20261202_*.log`: restat 11,682 keys, 0 drifted, 4 new to the vendor (exit 0); refresh-inventory 4 files, 44.4 MB (exit 0); `--verify` 11,686 records, 0 superseded, 0 defects (exit 0); `--verify-etag` 11,686 md5 checked, 0 not single-part, 0 defects (exit 0); reference capture `20261202` 332,938 responses, 0 units failed, no denied endpoints (exit 0), 332,976 records after the pit snapshots; split check done; tar `data/backups/massive-reference-2026-12-02/reference.tar.gz` 9,479,421,466 bytes, gzip test ok. The final manifest key count is 11,686. Mirror: the 04:30Z pull on 2026-12-02 carried the new flat files, the 20261202 reference capture and the tar to ubuntu2; `--mirror-verify` exit 0 and an rsync dry run shows nothing missing outside `data/massive/tapes` (excluded by design); no push was needed. ubuntu2 root is at 94% (59 GB free) after the pull.

## Closed 2026-12-11 (fa616a, read-only check of the armed passes)

The armed lapse-week passes ran to completion; every line is from `logs/massive_lastpass_20261208.status` and its `.log.1` files, `logs/massive_mirror_check_20261209.status` and its `.log.1`.

- 2026-12-08 14:50Z reference capture exit 0: 333,325 responses, 0 units failed, no denied endpoints, manifest `20261208.jsonl`; `reference_verify` exit 0, 333,325 records, 0 defects.
- 2026-12-09 05:51Z `final` (filings, news, options contracts, economy, related companies) exit 0: 98,447 responses, 0 units failed; `final_verify` exit 0, 98,447 records, 0 defects.
- 2026-12-09 05:55Z `flat_refresh` exit 0 (6 files, 82.7 MB); `flat_verify` exit 0 (11,698 records, 0 superseded, 0 defects); `flat_verify_etag` exit 0 (11,698 md5 checked, 0 defects). The opportunistic 10:03Z `flat_refresh_0909` found nothing new and `flat_verify_0909` exit 0 (11,698, 0 defects). `done fails=0` at 10:06Z.
- Mirror after the last pass: `massive_mirror_check_20261209` at 10:12Z, after the 10:06Z verify: files 11,698 local and remote, reference 1,953,827 local and remote, manifest 9 and 9, 0 missing or differing; `final` mirror verify exit 0 (98,449 files, 7,814,912,091 bytes, missing 0, size differs 0). ubuntu2 root at 56% (386 GB free).
- The superseded 2026-11-10 reference tar was deleted after the 2026-12-02 tar replaced it.

Lapse numbers: 11,698 flat-file keys, 98,449 final-tree files, reference captures 20261202 and 20261208 on both hosts; no HX370 copy (owner 2026-11-26) and no off-site copy (accepted risk, todo 618). The plan lapsed about 2026-12-10 and was not renewed.

Items 1 to 4, 7 and 9 to 10 are done or ruled above. Items 5 and 6 are the only open content and move out of this todo: 5 (consolidating the nightly onto Massive, post-2016 one-vendor consolidation) is settled by the lapse (canonical stays Alpaca after the seam); 6 (session calendar as data; `trade_count` and Alpaca `vw` as nullable raw columns) has no home yet and wants a P3 todo.
