---
objective: O2
status: pending
priority: P1
filed: 2026-12-23
source: lead reminder in logs/lead/key-move-batch-plan-1217.md and logs/lead/massive-pull-list-1219.md, 2026-12-19
claimable: false
---

# Dated Massive pulls before the archive plan ends

Deadline: 2027-01-09. The plan ends then. The lead assigned this to session indicagent-7ad43e, beside todo 830.

Files only under `data/massive`, no database load. Run with nice 19, one stream at a time, not beside another tape
stream or heavy job.

## Weekly day and minute aggregates

Both datasets have files on disk through 2026-12-22 (checked 2026-12-23). Repeat weekly, the last one close to the deadline:

1. `PYTHONPATH=. nice -n 19 .venv/bin/python scripts/infrastructure/massive/massive_download.py --datasets day_aggs_v1,minute_aggs_v1 --date-from <last session + 1> --date-to <today> --inventory-only --refresh-inventory`
2. The same without `--inventory-only` and with `--min-free-gb 700`.
3. The same script with `--verify`.

- [ ] Weekly pulls through the last session the plan serves, each verified.

## Second REST reference capture, 2027-01-06

The first capture is `--captured-at 20261219`. Two dated captures give the restatement record. Never reuse a
`--captured-at`. Skip options contracts and forex or crypto aggregates.

- [ ] `massive_reference_capture --captured-at 20270106 --concurrency 4 --min-free-gb 700`, then `--verify`.
- [ ] `massive_final_capture --captured-at 20270106 --only news,filings --concurrency 2 --min-free-gb 700`, then `--verify`.
