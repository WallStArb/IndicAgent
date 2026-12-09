---
status: pending
priority: P2
filed: 2026-11-19
source: preregistration Amendment 2026-11-18 (closed list), item 4 and build item B-C
owner: lead
---

# Disclose the closed list's member count and excluded newcomers at every freeze and confirmation

## What

The adopted amendment requires, at every book freeze and every forward confirmation, the member count at each month-end after L = 2026-11-09 and the count of securities on Alpaca's active asset list that date that are absent from the list at L (the excluded newcomers), so the decay of breadth is a number and not an assumption. The count of newcomers needs the Alpaca asset list as a source (todo 643 captures it; until then the member counts alone are disclosable).

## Done when

The freeze and confirmation reports print both numbers per month-end after L from the ledger (`rule_id = 'stage2-closed-list'` rows) and the captured asset list, and a test pins the section.

## Status 2026-11-24 (todo consolidation pass)

No freeze or confirmation report code exists. Tier raised to P2: the first book freeze needs it. Owner-adopted.

## Absorbed 2026-12-03: todo 643 (Alpaca asset-list witness)

The asset list this todo needs is the former todo 643 (preregistration Amendment 2026-11-18, build item B-A). It is a witness only, never an admission source. Scope kept: the nightly writes Alpaca's asset list to raw (one row per asset per capture, last-wins with the revision log, law 528); a short measurement records whether the Alpaca asset id is stable across ticker changes (unverified today) and decides whether the witness is relied on; a report lists the names whose asset id or name changed since L. Until it exists the member counts alone are disclosable. Optional per the amendment; no capture code exists. Keep any edit to `src/intelligence/bars/*` until after the rerun pin (inside the code key). Not blocking the closed-list build.

## Priority note (moved from PRIORITIES.md, 2026-12-09)

Required at the first book freeze: member counts per month-end after the stage 2 list, plus excluded newcomers once 643 lands. Put the code in the freeze record (todo 745), not in `universe_membership.py` (inside the rebuild closure). Owner-adopted. Absorbs the former 643 (the nightly Alpaca asset-list witness, optional, measure asset-id stability first).
