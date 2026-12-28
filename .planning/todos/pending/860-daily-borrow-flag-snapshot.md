---
objective: O1
status: pending
priority: P1
filed: 2026-12-26
source: opus architecture review 2026-12-23 finding F6; lead ruling 2026-12-26
claimable: true
---

# Daily borrow-flag snapshot

## Why

A book with a short side needs to know which names could have been borrowed on each date. The broker serves only today's
value, so every uncaptured day is lost. The IBKR capture went with IBKR (migration 590).

## State

First snapshot 2026-12-26: `data/alpaca/assets/assets-20261226T214934Z.json.gz` (Alpaca `/v2/assets`, 14,467 active US
equities, 4,851 shortable, 4,852 easy to borrow). The paper host answered; the live host refused these keys, so record
the host used. Flags only: no fee or available quantity.

On main 2026-12-26: the capture script, its service, timer and test (3d604b842, d8f77e7ff). The timer is not installed;
that follows the 2026-12-28 switch.

## Done when

- [ ] A tracked script and a daily timer write one dated file a day, files only, no database write, and fail loudly on
      an empty or short answer.
- [ ] A missed day raises an alert in a test (or the 843 freshness monitor covers it).
- [ ] The files are on the second host copy.
