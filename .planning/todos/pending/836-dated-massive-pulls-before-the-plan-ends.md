---
objective: O2
status: pending
priority: P0
filed: 2026-12-23
source: lead reminder in logs/lead/key-move-batch-plan-1217.md and logs/lead/massive-pull-list-1219.md, 2026-12-19
claimable: false
---

# Dated Massive pulls before the archive plan ends

Deadline: 2027-01-09. The Advanced plan ends then; a Stocks Starter feed is expected after it (843), which serves fewer years of files. The lead assigned this to session indicagent-7ad43e, beside todo 830.

Files only under `data/massive`, no database load. Run with nice 19, one stream at a time, not beside another tape
stream or heavy job.

The floor is 300 GB, not 700 (7ad43e, 2026-12-24): the running tape pull leaves about 405 GB free when it ends, so 700
refuses every pull. These pulls are small (under 1 GB a week of bars, about 20 GB for a reference capture), and 300 GB
stays above the book run's 200 GiB disk floor.

## Weekly day and minute aggregates

Both datasets have every NYSE session on disk from 2003-09-10 through 2026-12-23, hashed with no defects on ubuntu1 and,
through 12-22, on the ubuntu2 copy (2026-12-24). Repeat weekly, the last one close to the deadline:

1. `PYTHONPATH=. nice -n 19 .venv/bin/python scripts/infrastructure/massive/massive_download.py --datasets day_aggs_v1,minute_aggs_v1 --date-from <last session + 1> --date-to <today> --inventory-only --refresh-inventory`
2. The same without `--inventory-only` and with `--min-free-gb 300`.
3. The same script with `--verify`.

- [ ] Weekly pulls through the last session the plan serves, each verified.

## Second REST reference capture, 2027-01-06

The first capture is `--captured-at 20261219`. Two dated captures give the restatement record. Never reuse a
`--captured-at`. Forex and crypto daily bars and the options contract list are no longer skipped;
[843](843-whole-market-capture-and-one-freshness-monitor.md) (owner 2026-12-24) owns their order and budget.

- [ ] `massive_reference_capture --captured-at 20270106 --concurrency 4 --min-free-gb 300`, then `--verify`.
- [ ] `massive_final_capture --captured-at 20270106 --only news,filings --concurrency 2 --min-free-gb 300`, then `--verify`.
- [ ] Ask once more for 2014-04 to 06 (filing index, Forms 3 and 4, 10-K sections), which answered empty or thin, to tell a
      vendor hole from a capture fault (`docs/ideas/platform-new-data-layer.md`).

## Status 2026-12-24

Bars verified through 12-23 (11,720 records, 0 defects); the 20261224 reference capture verifies (334,136 records, 0
defects). The 2027-01-06 step here and step 7 of 843 are one list: run it once.
