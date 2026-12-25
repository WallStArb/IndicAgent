# Pre-registration draft: the timing kill test (entry restated at the official opening print)

Status: DRAFT 2026-12-22, unapplied; nothing counted, nothing filed, no tape of the 60 sessions pulled, no weight computed. Written by senior dev 7fbee6 for lead 29586f. Form: `docs/plans/archive/2026-12-19-auction-to-auction-hold-prereg-draft.md`. It gates the grid of `docs/plans/archive/2026-12-22-holding-horizon-entry-exit-timing-prereg-draft.md` (58 looks, unfiled): lead ruling 2026-12-22, kill test first, no grid first.

## 1. Question

The opening-slot results that the timing grid builds on enter at the stored 15m open. The auction scan (`logs/lead/step1-full-1221b`, cell C) found the stored open 5.5 bp on average from the opening cross, 18.26 bp at the 90th percentile of the absolute gap, in the 33 tape sessions of 2026. Does restating the entry to the official opening print cost the family's opening-slot book more than the kill line a session, on sessions that belong to the search data? If it does, the stored-open edge the grid would optimise around is mostly the stored open, and the grid is not filed.

## 2. Test, declared before any tape of these sessions is read

- Sessions: the 60 contiguous NYSE sessions 2025-09-29 to 2025-12-22 (the 2025-11-28 half day included; the calendar sets its close). All are on the search data (before 2025-12-24). None of the 33 tape sessions of 2026 is used; they stay confirmation data.
- Names: the 233 compute-eligible names of the scan (`instruments.is_active AND compute_eligible`).
- Weights: the opening slot's, keep 0.1, dollar neutral, for each of `same_slot_mean5` and `same_slot_mean20`, fixed before the open from prior sessions (signal row 25 as the family does).
- Statistic per member and session: D_s = sum(w_i g_i) / sum(|w_i|) over names with a weight and a usable gap, g_i = `gap_open15m_print_bp` (the stored 15m open over the official opening print, signed, bp), w_i the signed weight. D_s is the change in entry P&L per unit traded from entering at the print instead of the stored open. The loss is -D_s. Script: `scripts/research/timing_kill_test.py` (fixture-tested). It reads no profit and loss; the weights are, by the family's definition, a function of the five or twenty prior sessions' same-slot returns, which is not a read of the sessions scored.
- Print definition, set-aside rule and void share: those of the scan (official open print = listing venue condition 16 within 60 s of the open, earliest by SIP time; a row with a stored value more than 100 bp from the print is set aside and counted; the member is void when the unusable share of |w| averages 0.1 or more).
- Verdict per member: mean loss over the sessions with weights (59 of the 60, section 2a) at most the kill line passes, above it fails. Study verdict: both pass, file the grid; a fail or a void on either member, park the timing study. A mean exactly on the line passes. The standard error of the mean is reported beside it and does not move the verdict.

## 2a. Amendment 2026-12-22, from the weights run, before any D_s or loss exists

The exploration weights (`scripts/research/timing_exploration_weights.py`, run 2026-12-22 on the 233-name snapshot) cover 59 of the 60 sessions: 2025-12-01 has no opening-slot weights. The opening slot of a session trades on the alpha at the previous session's last grid row, and the previous session of 2025-12-01 is the 2025-11-28 half day, which holds 14 valid bars of the 26 on the grid, so that row is padding and carries no position. Every other session reads a valid row. Found from the weights files alone; no gap, D_s or loss has been computed.

Rule, declared now: the test still reads the 60-session span. 2025-12-01 counts as an unusable share of 1.0 for both members (a session with no weight at all), which adds 1/60 = 0.017 to the average unusable share, under the 0.1 void line. D_s and the mean loss are computed over the 59 sessions with weights. The script reports its unusable share over the sessions that have weights, so the void test reads the mean over 60 sessions with 1.0 for 2025-12-01, that is (sum of the 59 shares + 1) / 60; the script is made to do this before the test runs. The weights script is not changed.

## 3. Kill line

KILL_LINE_BP = 0.71 bp per unit traded (lead ruling 2026-12-22; an earlier figure of 0.64 came from an unverified advisory, has no source in any file and is withdrawn). Derivation, declared before any tape is read: D_s is the signed entry-price error per unit traded and the loss is -D_s, the amount by which the recorded opening-slot edge is overstated by entering at the stored open instead of the print. The recorded gross edge at the declared anchor (opening slot, keep 0.1, entry at the 09:30 open, exit at 10:00) is E = 1.42 bp per unit traded, the mean of the two members (auction hold prereg, iteration 4, lines 65 to 79). The line is half of it, 1.42 / 2 = 0.71. If the entry artifact explains at least half of the gross edge, what is left is at most 0.71 bp against a half-spread of 1.2 to 1.9 bp (iteration 4, half the median 5m half-spread 1.93, 1.51, 1.51 and 1.21 bp at the four exits), which cannot clear cost with margin; the timing study is then parked. Below the line the grid is filed. Disclosed: at the 11:00 exit the recorded edge is 1.01, and half of it would be 0.505, a stricter line; the 10:00 exit is the declared anchor and the 0.71 line is not moved by what the 11:00 figure would give. The script takes the line as an argument and has no default.

## 4. Looks

Two: one per member (`same_slot_mean5`, `same_slot_mean20`), one sign (the loss, tested against a line, not a significance test). Lead ruling 2026-12-22: both are counted looks even though no profit and loss is read. They join the ledger count at filing, 1,897 plus 2 if filed first. A void or a fail is still a counted attempt. No cell, entry row or keep is varied.

## 5. What passing and failing each trigger

- Both members pass: the kill test does not kill the timing study; the grid draft is the next filing, with its own looks and ledger entry, after the E17 chain.
- Either member fails: the timing study is parked; the stored-open edge is not a timing result, and the stored-open gap becomes the first finding of the restated opening slot (the auction hold's 2b route).
- A void on either member: parked until the unusable share is explained; the verdict is not read as a pass.

## 6. What it does not claim

No edge, no sign, no result about exits, names per side or the horizon. A pass means the restated entry costs at most the line on 60 sessions of 2025, on 233 names, with weights as the family defines them; it does not show the edge exists, survives costs, or that the grid will find anything. A fail says nothing about a later entry. The sessions are one quarter of 2025, and the stored-open gap measured in 2026 (33 sessions) is not evidence about 2025.

## 7. Tape pull plan (not run)

- The 60 dates: 2025-09-29,2025-09-30,2025-10-01,2025-10-02,2025-10-03,2025-10-06,2025-10-07,2025-10-08,2025-10-09,2025-10-10,2025-10-13,2025-10-14,2025-10-15,2025-10-16,2025-10-17,2025-10-20,2025-10-21,2025-10-22,2025-10-23,2025-10-24,2025-10-27,2025-10-28,2025-10-29,2025-10-30,2025-10-31,2025-11-03,2025-11-04,2025-11-05,2025-11-06,2025-11-07,2025-11-10,2025-11-11,2025-11-12,2025-11-13,2025-11-14,2025-11-17,2025-11-18,2025-11-19,2025-11-20,2025-11-21,2025-11-24,2025-11-25,2025-11-26,2025-11-28,2025-12-01,2025-12-02,2025-12-03,2025-12-04,2025-12-05,2025-12-08,2025-12-09,2025-12-10,2025-12-11,2025-12-12,2025-12-15,2025-12-16,2025-12-17,2025-12-18,2025-12-19,2025-12-22.
- Tool: `scripts/infrastructure/massive/massive_tape_slice.py`. It has no family filter: `FAMILIES = ("trades_v1", "quotes_v1")` is fixed, `list_days` keeps a day only when both files exist, and `download` fetches both. Without a change it pulls both families.
- Size, from the 33 tapes on disk (2026 sessions; the 2025 quarter is not measured, a listing without `--apply` sizes it exactly): trades_v1 files median 3.19 GB (1.86 to 4.97 GB), 102 GB for 33 days, so about 191 GB for 60 days (111 to 298 GB); quotes_v1 median 10.47 GB (6.77 to 21.3 GB), 350 GB for 33 days, so about 628 GB for 60 days. Both families: about 820 GB.
- Disk check (`df`, 2026-12-22): 968 GB free of 1.9 TB. The script refuses a pull whose new files exceed `--cap-gb` (default 400) and stops each file at `--min-free-gb` (default 400), so it can use at most 568 GB. Both families fail the cap; trades only (about 191 GB, free about 777 GB after) fits both limits.
- Required change for trades only (not made; a small tracked-script edit, one independent review round because it is a download tool beside timers): a `--families` option (default both) that `list_days` and `download` honour. The scan has the same gap: `session_days` requires both tapes and `scan_quotes` always runs, so a trades-only scan needs a `--trades-only` flag that skips the quotes (the mid-quote gap columns stay empty) and takes days from the trades tapes alone; the kill test reads only `gap_open15m_print_bp`.
- Command once changed (do not run before E17 launches, about 11:45Z): `nice -n 19 ionice -c3 .venv/bin/python -m scripts.infrastructure.massive.massive_tape_slice --days <the 60 dates> --families trades_v1 --workers 2` first without `--apply` (lists and sizes, writes nothing), then with `--apply`. A killed run resumes from the manifest.
- Heavy registry: `massive_tape_slice` is not in `scripts/ops/heavy_jobs.txt` (checked 2026-12-22; `scan_auction_gaps` is). It is network and disk bound, not database bound, so the guards and timers do not see it. Beside E17 it competes for disk and page cache, not for the database. Recommendation: do not register it as heavy (a registered job would block, and be blocked by, the E17 launch); run it at idle priority with 2 workers, after the launch, and keep one heavy job at a time for the scan itself.
- Scan on the 60 sessions (trades only, after the changes): `scan_auction_gaps` reads the stored bars from the database, so it is a heavy-registered job and waits for a free slot after E17 launches or after the day timers; no database statement over 30 seconds before E17 launches. The 33-session two-family scan took 15,605 s at `--jobs 4`; the trades-only 60-session time is not measured.

## 8. Weights, two routes (ruled 2026-12-22: the exploration route for this kill test only)

- Runner route: weights from the runner's family 1 opening-slot series with `trade_slots: [0]` and `keep: 0.1` (todo 457; design `docs/plans/archive/2026-12-22-family1-slot-subset-construction-design.md`), exported per session and name for the 60 sessions. This is the route the counted work uses; it waits for the 457 build and its landing (the lead's rule: land before Part C is redeclared if ready at the end of E17, else after the 442 read).
- Exploration route, disclosed: compute the kernels `same_slot_mean5` and `same_slot_mean20` (`src/intelligence/research/families/intraday_periodicity.py`) from the stored 15m returns of the 233 names, rank, keep the top and bottom 0.1, scale each side to 0.5, outside the runner. It reads past stored 15m returns for the weights (not the scored sessions' own P&L) and no target. It is a one-off script, not counted by the runner, and its output is a disclosure with the script and its seed in the entry; it would be a counted design choice that the weights equal the runner's within a stated tolerance, checked on the 33 tape sessions' stored bars where both exist. If the route is the exploration one, the verdict is a kill test only and the grid, if filed, re-confirms on the runner's weights.

## 9. Open list

| # | Item | Decides |
|---|---|---|
| 1 | The kill line: 0.71 bp, half of E = 1.42 at the anchor; ruled and declared above | lead, ruled |
| 2 | The `--families` change to the slice tool and the `--trades-only` change to the scan, with one review round | lead (a sonnet builder, started 2026-12-22) |
| 3 | Weights route: the disclosed exploration path for this kill test only; the grid reconfirms on runner weights after 457 | lead, ruled |
| 4 | Mean or upper confidence bound: the mean | lead, ruled |
| 5 | Whether the two looks are charged to the ledger count although no profit is read (ruled yes) | lead, confirmed |
| 6 | The 2025 tape sizes (list without `--apply`) | whoever runs the pull |

## 10. Draft ledger line (not filed)

Draft ledger entry, written before any pull: "Kill test of the entry and exit timing study. Two members, `same_slot_mean5` and `same_slot_mean20`, opening-slot weights at keep 0.1 on the 233 names, 60 sessions 2025-09-29 to 2025-12-22; statistic the weighted signed gap of the stored 15m open to the official opening print; kill line 0.71 bp per unit traded on the mean loss; both pass files the grid, otherwise the study parks. Adds 2 looks. No profit and loss is read."
