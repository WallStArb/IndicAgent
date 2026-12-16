---
objective: O1
status: completed
priority: P2
filed: 2026-12-15
source: todo 770 class A plan-only smoke (senior dev 0f15f1, 2026-12-15)
claimable: false
landed: 2026-12-16
---

# ops_bar_nightly sends a tilde-disambiguated DB symbol to the vendor, which answers 400

Not claimable (lead, 2026-12-15): `ops_bar_nightly.py` is timer-run, so the edit goes in a detached worktree off
origin/main with one independent review, and it waits for the 1d counted read.

## What

The leaf asks the vendor for the stored symbol. A symbol carrying a `~` disambiguator (a reused ticker, for example
`AAAU~0LPXX872`, the Goldman Sachs Physical Gold ETF, while an older fund held `AAAU` until 2020-12-01) is not a vendor
ticker: Alpaca answers 400 Bad Request (`logs/ops_bar_nightly.log`, `ops_bar_nightly.window_failed`, measured in the 770
class A plan-only smoke, `logs/lead/770-classA-plan-smoke-1215.out`). Sending the base ticker instead is wrong in general,
because a reused ticker returns whichever entity holds it on the date asked.

Measured 2026-12-15: 287 of the 1,471 class A names carry a `~`; 286 of the 287 have a `ticker_event_current` span open
through 2026-11-17. The 770 class A fill covers the 1,184 plain names only; the 287 stay failing in slot_coverage as a
disclosed class (`logs/lead/770-ledger-drafts-1215.md`).

## Scope

1. Map the DB symbol to its vendor ticker through `ticker_event_current` (`symbol`, `ticker`, `valid_from`, `valid_to`),
   clip each request window to the span, and write the bars under the DB symbol. A window outside every span asks nothing.
2. A symbol with no span fails loudly, never falls back to the base ticker.
3. Tests: a tilde name with an open span, a closed span that ends inside the window, a name with no span; the plain-name
   path is unchanged.
4. Then run the class A fill for the 287 names (a ledger line of its own) and refresh slot_coverage.

## Gates

Done-Coding SOP, with the independent review (a timer runs the module). Check the import closure of any pinned or live run
before the edit. No edit before the 1d counted read is done.

## Landed 2026-12-16

Landed as one squashed commit (three opus rounds, final LAND). Remaining follow-up, not done: a `~` symbol with a closed
then an open span whose window straddles both raises for the whole symbol (safe and loud, but it loads nothing for 151
symbols on a future history re-ask); split that into the open-span asks plus a counted refusal for the closed part once the
leaf sends an as-of date. The Class A fill now covers all 1,471 names in one pass (`logs/lead/770-final-order-1216.md`).
