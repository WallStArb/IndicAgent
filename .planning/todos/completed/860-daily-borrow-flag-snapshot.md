---
objective: O1
status: completed
priority: P1
filed: 2026-12-26
source: opus architecture review 2026-12-23 finding F6; lead ruling 2026-12-26
claimable: false
---

# Daily borrow-flag snapshot

## Why

A book with a short side needs to know which names could have been borrowed on each date. The broker serves only today's
value, so every uncaptured day is lost. The IBKR capture went with IBKR (migration 590).

## State

First snapshot 2026-12-26: `data/alpaca/assets/assets-20261226T214934Z.json.gz` (Alpaca `/v2/assets`, 14,467 active US
equities, 4,851 shortable, 4,852 easy to borrow). The paper host answered; the live host refused these keys, so record
the host used. Flags only: no fee or available quantity.

On main 2026-12-26: the capture script, its service, timer and test (3d604b842, d8f77e7ff). The timer is installed
and ran on its own for the first time 2026-12-31 (07:30 New York).

## Done when

- [x] A tracked script and a daily timer write one dated file a day, files only, no database write, and fail loudly on
      an empty or short answer.
- [x] A missed day raises an alert in a test (or the 843 freshness monitor covers it).
- [x] The files are on the second host copy.

Done 2026-12-31: the first timer run wrote its file and manifest line. An alert rule test shows `BorrowCaptureMissed`
silent 25 hours after a capture and firing at 26 hours 30 minutes. The two earlier captures and the manifest on the second
host matched by sha256 before this run; later files follow in the nightly mirror. No capture exists for 2026-12-27 to 2026-12-29.
