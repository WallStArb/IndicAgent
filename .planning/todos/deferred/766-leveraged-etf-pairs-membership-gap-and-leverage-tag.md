---
objective: O1
gate: "the leveraged ETF family is chosen as the next test"
priority: P3
filed: 2026-12-10
source: owner question 2026-12-10 (a daily-rebalanced short of leveraged ETFs and their inverse mirrors); idea in docs/ideas/idea-notes.md, "Leveraged and inverse ETF pair decay"
claimable: false
---

# Leveraged and inverse ETF pairs: diagnose the membership gaps, add a leverage tag

## What

Part 1 (read-only diagnosis) is done; its result is below. Part 2 writes a migration and waits for the scope-all pin and a migration number, so the todo is not claimable (2026-12-19 landing note: the frontmatter said claimable true while part 2 was open).

1. In `universe_membership` several pair legs stop before the fund did (SQQQ at 2021-12-31, SPXU and SPXS at 2020-12, TMV at 2020-03, SOXS at 2022-02), and SDS and TZA show only `CS` rows for 2003 to 2005 although the ETFs exist from 2006 and 2009. Find out whether each case is the liquidity rule working as designed, a bar-data gap, or a symbol reuse, and report counts. Do not change membership.
2. Add `leveraged` and `inverse` entries to `tag_vocabulary` and human-set `instrument_tags` rows with the leverage factor and the partner instrument, from the fund's prospectus facts, for the pairs listed in the leveraged ETF section of the idea notes. A fund continues under successor instruments named `SYM~<key>` after a vendor FIGI change (part 1 finding), so each tag attaches to every instrument of the fund, not only the bare symbol. Hand-written rows only through the tag registry path; no ticker lists in code.

## Done when

- Part 1: a table of every pair leg with its first and last membership date, last bar date and the cause of any early exit, in the todo's closure note.
- Part 2: the tag rows exist with a stated source per row, `is_materiality_eligible()` unaffected, an independent review passed.

## Part 1 result (indicagent-0f, 2026-12-09, read-only; no membership or data changed)

Cause, all twelve early exits: not the liquidity rule and not a missing fund. The vendor point-in-time map keys a fund by composite FIGI; when the FIGI changes (a reverse split, a rename from "Shares" to "ETF"), the pit-anchor map places the successor under a second instrument `SYM~<key>` and the bare symbol ends. The funds continue under the `~` instruments. Two further facts, measured:

1. A one-month hole at every key change. The predecessor's last bar is a month-end session and the successor's first raw bar is the next month-end (28 to 33 days later); `ohlcv_raw` holds nothing for either key in between (SQQQ: 12 raw 1d rows 2021-12-15 to 2021-12-31 under `SQQQ`, then 20 rows from 2022-01-31 under `SQQQ~00QBB5Z4`; January 2022 sessions are absent from both). Across all `~` instruments, 127 of 135 predecessor-successor joins within 70 days show a 25 to 35 day gap and none is under 6 days, so this is general to key changes, not specific to these funds (the count joins `~` symbols only; a bare predecessor is not in it).
2. A scale break at the join. Predecessor last close against successor first close: SQQQ 5.94 to 934.50, SPXU 5.92 to 601.40, SPXS 3.91 to 398.10, SOXS 4.27 to 74880.00, UVXY 4.63 to 9040.00, FAZ 5.25 to 347.50, TZA 4.68 to 340.40, SDS 7.06 to 195.30, LABD (2nd) 3.57 to 637.80, LABD (1st) 3.46 to 36.46, SVXY 14.17 to 29.55, TMV 5.33 to 12.66. The successor series sit on a scale adjusted for later reverse splits while the predecessor does not; whether the split rescale rows already cover these joins was not checked here (one level check per join, per the verify-by-level rule, is the next step).

SDS and TZA: the bare symbols are 2003 to 2005 common stocks (SUNGARD DATA SYSTEMS, TV AZTECA), symbol reuse. The ETFs are `SDS~1174610` (2006-07 to 2008-11), `SDS~0JVLBSN8` (2009-06 to 2021-12), `SDS~00PTJG39` (2022-01 on); `TZA~0B4RCM54` (2009-06 to 2021-02), `TZA~00JLF4M3` (2021-03 on). Their membership rows exist under those symbols.

Table (instrument, membership first to last, last bar, cause). Membership dates are month-ends of the stage 2 builds; last bar from `market_data_ohlcv_tradeable` 1d.

| leg | membership | last bar | cause |
|---|---|---|---|
| TQQQ, UPRO, FAS, TNA, TMF, SOXL, LABU | first month to 2026-10-30 | 2026-11-13 | none; still one key |
| SQQQ | 2010-05-28 to 2021-12-31, then `SQQQ~00QBB5Z4` 2022-04-29 to 2026-10-30 | 2021-12-31 | FIGI change, month hole (Jan 2022) |
| SPXU | 2009-09-30 to 2020-12-31, then `~00N2ZYJ6` 2021-04-30 on | 2020-12-31 | FIGI change, month hole |
| SPXS | 2012-09-28 to 2020-12-31, then `~00JLK7V0` 2021-04-30 on | 2020-12-31 | FIGI change, month hole |
| SOXS | 2010-07-30 to 2022-02-28, then `~00QFMLC3` 2022-06-30 on | 2022-02-28 | FIGI change, month hole |
| TMV | 2009-09-30 to 2020-03-31, then `~00DW07R9` 2020-07-31 on | 2020-03-31 | FIGI change, month hole |
| FAZ | 2009-09-30 to 2021-02-26, then `~00JLM3X5` 2021-06-30 on | 2021-02-26 | FIGI change, month hole |
| LABD | 2015-08-31 to 2018-02-28; `~0JZCP1B1` 2018-06-29 to 2020-07-31; `~099SHGJ5` 2020-11-30 on | 2018-02-28; 2020-07-31 | two FIGI changes |
| UVXY | 2012-05-31 to 2021-04-30, then `~024QY1Y6` 2021-08-31 on | 2021-04-30 | FIGI change, month hole |
| SVXY | 2012-01-31 to 2018-08-31, then `~024TG624` 2018-12-31 on | 2018-08-31 | FIGI change, month hole |
| SDS, TZA | bare symbol is a 2003 to 2005 stock | 2005-08-11, 2005-07-15 | symbol reuse; ETF under `SDS~...`, `TZA~...` |

Each successor's membership starts one quarter-end after its first bar (the liquidity rule's 60-session window), so the membership gap after each key change is about three months on top of the missing month. That part is the rule working as designed.

Consequence for part 2 and the strategy: a pair leg is not one symbol. The tag rows must attach to every `SYM~key` instrument of a fund, and any test that spans a key change needs the lineage joined and the month hole disclosed. The month hole is general (127 of 135 joins) and is a data-integrity question for the lead, outside this todo.

## Part 2 status (still pending; drafted 2026-12-10, not applied)

The tag migration is a draft at 7022d7ecd (branch removed 2026-12-30, commit in ~/backups bundles); it is not on main, the table below keeps its filing work, and the number 669 it carried is a placeholder (take the next free migration number at landing and check for a clash). It needs an independent review first. As drafted it seeds tags `leveraged` (absolute multiple above 1) and `inverse` (negative multiple; SVXY at -0.5 carries `inverse` only, deliberately) and human `instrument_tags` rows for the 19 funds of the listed pairs (plus SSO), attached to every `SYM~key` instrument of a fund by `split_part(symbol, '~', 1)`; the bare SDS and TZA symbols are excluded. `valid_from` is per instrument: its own first 1d bar in `market_data_ohlcv_tradeable`, or a verified launch date where earlier and the instrument is the first of its ticker (evidence `date_source`). Rolled-back dry run: 2 vocabulary rows, 52 tag rows (30 leveraged, 22 inverse); the live DB held 0 before and after. Still open: apply, independent review, and a read-back that `is_materiality_eligible()` is unaffected. The draft's contract test is in the same commit.

### Draft table from 7022d7ecd (branch removed 2026-12-30, commit in ~/backups bundles)

`valid_from` is per instrument (the bare ticker first, `~key` successors after); L marks a verified launch date, else the
first 1d bar read 2026-12-09. The draft marks every row verified; rows without a filing rest on a peer fact-check only.

| Fund | Multiple | valid_from | Source as recorded |
|---|---|---|---|
| TQQQ | 3 | 2010-02-09 L | peer fact-check of ProShares, no URL |
| SQQQ | -3 | 2010-02-09 L; ~00QBB5Z4 2022-01-31 | peer fact-check of ProShares, no URL |
| UPRO | 3 | 2009-06-23 L | peer fact-check of ProShares, no URL |
| SPXU | -3 | 2009-06-23 L; ~00N2ZYJ6 2021-01-29 | peer fact-check of ProShares, no URL |
| SPXS | -3 | 2012-06-29; ~00JLK7V0 2021-01-29 | SEC 497K 2026-02-27, 000119312526078569 |
| SDS | -2 | ~1174610 2006-07-11 L; ~0JVLBSN8 2009-06-30; ~00PTJG39 2022-01-31; not bare SDS | peer fact-check of ProShares, no URL |
| SSO | 2 | 2006-06-19 L | peer fact-check of ProShares, no URL |
| SOXL | 3 | 2010-03-31 | peer fact-check of Direxion, no URL |
| SOXS | -3 | 2010-04-15; ~00QFMLC3 2022-03-31 | SEC 497K 2026, 000119312526078538 |
| FAS | 3 | 2009-06-30 | SEC 497K 2026-02-27, 000119312526078524 |
| FAZ | -3 | 2009-06-30; ~00JLM3X5 2021-03-31 | SEC 497K 2026-02-27, 000119312526078502 |
| TNA | 3 | 2009-06-30 | SEC 497K 2026-02-27, 000119312526078554 |
| TZA | -3 | ~0B4RCM54 2009-06-30; ~00JLF4M3 2021-03-31; not bare TZA | SEC 497K 2024, 000119312524050349 |
| LABU | 3 | 2015-05-28 L | peer fact-check of Direxion, no URL |
| LABD | -3 | 2015-05-29; ~0JZCP1B1 2018-03-29; ~099SHGJ5 2020-08-31 | SEC 497K 2026, 000119312526078614 |
| TMF | 3 | 2009-06-30 | peer fact-check of Direxion, no URL |
| TMV | -3 | 2009-06-30; ~00DW07R9 2020-04-30 | SEC 497K 2026, 000119312526078626 |
| UVXY | 1.5 | 2011-10-03 L; ~024QY1Y6 2021-05-28 | SEC 8-K 000119312518059052 (2x to 2018-02-26, 1.5x from 02-27) |
| SVXY | -0.5 | 2011-10-03 L; ~024TG624 2018-09-28 | SEC 8-K 000119312518059052 (-1x to 2018-02-26, -0.5x from 02-27) |

Reverse splits found in filings (ratio, after the close of the date): SOXS 1:5 2017-04-28, 1:10 2019-06-27, 1:10
2022-03-25, 1:10 2024-04-12, 1:20 2026-03-04, 1:10 2026-07-14; TZA 1:4 2013-04-01, 1:4 2015-09-09, 1:5 2019-06-27, 1:8
2021-03-01, 1:10 2026-07-14; FAZ 1:4 2013-04-01, 1:4 2015-09-09, 1:5 2019-06-27, 1:8 2021-03-01; SPXS 1:5 2013-08-19,
1:5 2017-04-28. FAS, TMV and LABD splits were not searched in full.

Reverse splits, secondary sources only: SOXS 1-for-10 after the close 2024-04-12; SOXS and TZA 1-for-10 after the close 2026-07-14; SPXS, FAZ, LABD 1-for-10 on 2025-09-26 and TMF 1-for-20 about 2023-12-04.
Update 2026-12-10 (0f, lead ruling after the opus review of the draft): every row of the draft now ships verified true (FAS, FAZ, TNA, SPXS, SOXS, LABD, TMV from the 2026 497K summary prospectuses, TZA from its 2024 497K; urls in the evidence source). The earlier per-fund verified flags (11 true, 8 false) are superseded by this line.

Not rechecked 2026-12-19: every Part 1 count, date and price above (membership dates, 127 of 135 joins, scale breaks, split dates) was measured on 2026-12-09 and 2026-12-10 and has not been re-measured against main.

Follow-on (not part of the draft): the tags cover the 19 funds of the pair set only, not every leveraged or inverse fund. About 348 other ProShares and Direxion tickers (SPXL, QLD, SH, QID and others) stay untagged. A later migration tags them through the same vocabulary once a strategy needs them; any test that reads the tags as "all leveraged funds" would be wrong until then, which both vocabulary descriptions say.
