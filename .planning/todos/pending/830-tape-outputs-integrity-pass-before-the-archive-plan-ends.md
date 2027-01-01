---
objective: O2
status: pending
priority: P0
filed: 2026-12-23
source: lead handoffs and memory, 2026-12-23
claimable: false
---

# Tape outputs: integrity pass before the archive plan ends

Deadline: 2027-01-09. The Massive plan ends then, and a lost or damaged tape day cannot be re-fetched.

The pull is done through 12-30: the coverage check of 2026-12-31 lists 500 sessions with none missing. Left: the sha256 pass,
then the last sessions before the plan ends.

- [ ] `--hash` run that exits 0: sha256 manifest over the tape outputs (kept window files and earlier full day files).
- [x] (2026-12-31, through 12-30) Days on disk checked against the expected session list; missing or failed days listed.
- [x] (2026-12-31) Re-pull every missing or failed day, then repeat the checks.
- [ ] Pull 12-31 and each later session the plan serves before 2027-01-09, then a closing `--hash`.
- [x] Land `wip/tape-windows` (`massive_tape_windows.py` and its test, the +15 minute version the pull runs).

## Tool

`python -m scripts.infrastructure.massive.massive_tape_integrity --data-root <checkout> --through <last session>`
checks records, files and session coverage and prints the days to pull by route; add `--hash` once nothing heavy
is running to verify sha256 and write `data/massive/tape_sha256.txt`.
Closing proof: a `--hash` run that exits 0 after the last re-pull, before 2027-01-09. It reads each full-day file
twice (sha256, then `gzip -t`), so run it as the one heavy job.

## Second copy

- [x] Second copy of `data/massive/tapes`: ruled no. Owner, typed in the lead window about 07:58 EST 2026-12-28: "tapes
      no". The question was whether to buy about 2 TB of storage for the standby. Do not ask again unless the owner raises it.
- [x] Second copy of `data/massive/tape_extracts` (the tape summaries): yes. Owner, chief window 2027-01-01, "copy yes"
      (STATE `copy`); it replaces the 12-28 ruling for these files only. First copy verified that day by sha256 on the
      standby: 116 files, 4,981,586,752 bytes, 0 mismatches. A quote day goes on a delete list only when its three extract
      files are verified on both hosts; the standby's nightly mirror also takes the directory.

Exposure accepted (disk read 2026-12-30): 593 GB on one disk of the primary host, 93 full trade days (243 GB) and 33 full
quote days (350 GB), 2025-09-29 to 2026-12-03. A disk failure before 2027-01-09 costs a re-pull; after it the files are gone.
The nightly mirror leaves this directory out, and none of the 93 trade days is among the 402 days in `tapes_windows_46`,
so the window files do not stand in for them. The 33 quote days are the only quotes held (todo 840 took no sample); the
spread figures of ledger 2026-12-19a could not be recomputed without them. The hash manifest detects damage, it does not
restore a file.

- [ ] After the `--hash` run, check the standby's copy of the window files against the same manifest.

Recompression (todo 827) is not a copy.

## Extracts, then the full days go

Owner 2026-12-31 ("ticks yes", told it is permanent): the full-day files are deleted once checked extracts are kept. Lead
2026-12-31: the quote days go once all 33 pass, then the trade days once all 93 pass. Narrow and wide window files and the
standby's partial files are not covered. Runs as one heavy job, before the `--hash` pass.

Order per day (lead 2027-01-01): quote extract and check, then trade summary and check while the quote file is still held, then the trade
windows, then delete. A quote day goes only after its checked trade summary.

- [ ] The 33 quote days: `massive_quote_spread_extract extract` and `check`; `massive_trade_summary_extract extract` and `check` with the
      day's trade file (pull it where it is not held); then `massive_tape_retire delete --family quotes_v1`.
- [ ] The 93 trade days: `massive_tape_retire cut` and `check`, the trade summary and its check, then `delete --family trades_v1`.
- [ ] Trade summaries of more days (owner and lead 2027-01-01): the 44 quote days, 2016, 2021 to 2025, then 2017 to 2020. Sessions before
      2025-01-02 need the summary and the auction prints only.
- [ ] Historical quote days for the named cost check, 442's (ledger 2027-01-01a; lead 2027-01-01): 44 days, two a year 2004 to 2025,
      01-03 to 01-07, one stream, never beside a heavy job, 300 GB floor. Run `quote_day_picks` once after the entry is on main and
      add its days to the entry; then per day `massive_tape_slice --families quotes_v1 --days <day> --apply --min-free-gb 300 --data-root <checkout>`, `extract`, `check`,
      `massive_tape_retire delete --family quotes_v1 --days <day> --expect 1`.
- [ ] Report summary against full size per day to the lead after the first full day.
- [ ] Record the space freed here and in 827, and correct the exposure paragraph above.

Quotes: only this per-minute summary is kept. No new quote pull or storage unless a named cost check needs one (owner 2027-01-01
in the chief window: "we dont need quotes at all in my opinion but up to you"; lead's decision the same day).

Kept for every name of a quote day: spread, mid, quote sizes and seconds of invalid quotes by minute. Gone for good: single
quotes, quotes outside 09:30 to 16:00 New York, and trades outside the open and close windows on those days.

## Capture facts

The window filter compared times as doubles until 2027-01-01, so in the files captured before then a trade within 256 ns
of a window edge can be on the wrong side. They are not captured again (lead 2026-12-31). Files cut later are exact.

Windows are open-1 to open+46 and close-46 to close+15 minutes, in `data/massive/tapes_windows_46`. The narrow `tapes_windows`
directory goes only after every day's wide copy is verified to contain it and the owner says yes (827).
