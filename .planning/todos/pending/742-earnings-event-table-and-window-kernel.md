---
objective: O1
status: pending
priority: P3
filed: 2026-12-05
source: indicagent-61 prereg skeletons for queue families 2, 5, 6, 7 (docs/plans/2026-12-05-families-2-5-6-7-prereg-skeletons.md), lead indicagent-e2 request 2026-12-05
claimable: false
---

# Earnings events: item 2.02 parser, event table and window kernel (queue family 2)

## What

Queue family 2 (announcement premium, `docs/ideas/2026-12-04-post-sweep-hypothesis-queue.md`) has no machine form until three pieces exist; its spec hash cannot be computed before them.

## Scope

- [ ] Item 2.02 parser over `filings_8k_text` `items_text` (event dates only, no values); precision and recall audited on a hand-labelled sample of 200 filings before any look.
- [ ] `earnings_events` table: single writer, insert-only, availability the end of `filing_date`; the held text covers 2010 to 2012 and 2020 on only (vendor depth gap, re-queried 2026-12-05).
- [ ] The 3-session window kernel and the panel field it reads; then the spec and its hash.

## Boundaries

Held until the key unfreeze and the family 1 landing batch (todo 736). No event date joined to a return before the registration is filed.
