# Futures in the research universe: tabled

**Status:** Idea, tabled by the owner. Not planned; reopen only when the conditions below hold.
**Author:** Claude Sonnet 5.5, interactive session, 2026-10-03, from the owner's decision stated in
conversation. The archived-doc pointers were checked to exist; none of their designs was re-verified
against today's code.
**Origin:** Futures were the starting point of the project. They were tabled because roll and symbol
changes added complexity the core system did not need while it was being refined.

## State today

- `instruments` holds 18 futures (ES, NQ, YM, RTY, ZT, ZF, ZN, ZB, CL, NG, GC, SI, HG, ZC, ZS, ZW, VIX,
  VX) and 4 FX pairs (EURUSD, GBPUSD, USDCHF, USDJPY), all `is_active = false`, with no bars.
  `contract_metadata` has 52 rows from the earlier roll work.
- The 1,529 active names are equities and ETFs. Commodity, rate, currency and managed-futures
  exposure comes through funds (USO, DBMF, KMLM, CTA and similar), which carry their own roll cost
  and decay.
- The nightly roll batch (unit, timer and script) was deleted on 2026-11-14 (todo 614 row 5);
  its logic is in git history.

## Why it is hard

A futures series is a chain of contracts, not one instrument. Each roll changes the symbol, leaves a
price gap between contracts, and needs a rule for which contract is front, when to switch and how to
adjust history. Research needs a point-in-time contract history; the panel assumes one symbol per
row over the whole span (`point_in_time`, `no_fill`, `asset_agnostic`).

## Conditions to reopen

1. 185 and 186 have landed and the forward runner (188) is running, so the system is no longer being
   refined underneath this.
2. A written roll and back-adjustment rule, decided before any bar is fetched (the select-without-
   outcomes rule applies).
3. A point-in-time contract history as an input to S0, so a read for t sees the contract that was
   front at t.
4. A margin-based cost model for promotion; the commission-per-share model does not apply.
5. A family that needs futures, such as trend or carry across asset classes that the ETFs cannot
   express. Without one, there is no reason to build it.

## Earlier work

Archived, kept for history. Check each before reusing; the roll agents they describe were deleted.

- `eac9f6c6a:docs/research/archive/futures-roll-simplification.md` (adopted 2026-05-26): calendar-driven nightly
  batch in place of a 24/7 roll agent.
- The roll batch plan and the earlier detection and lifecycle designs (stubs deleted 2026-12-26;
  `git show 5c39a310b:docs/plans/archive/<name>` for `2026-05-26-roll-compute-simplification.md`,
  `2026-03-17-automated-roll-detection-design.md` and `2026-04-02-contract-lifecycle-automation-design.md`).
  Kept from them: the exchange publishes the roll calendar, so use it instead of detecting rolls from bars;
  a roll is captured as a data event, never a manual settings edit; steady state has no manual step, and
  audit windows align to sessions, not to a fixed completeness threshold.
- The former idea inbox: its three roll bullets were folded into the section below on 2026-12-05.

## Roll ideas absorbed from the idea inbox (2026-12-05)

Folded here when the idea inbox was compressed; they are ideas, not plans.

- Roll premium/discount feature: the spread between front and back month at roll time is a
  contango/backwardation signal, informative for storage-stress commodities and for equity indexes
  (dividend and rate expectations).
- Continuous contract support: services would use named contracts (correct for trading) while a
  parallel continuous-adjusted series serves indicator computation; at roll the named-contract bars
  keep a one-time price gap that the adjusted series removes.
- Roll detection architecture: a dedicated `roll_events` table, a signed `roll_gap` convention and
  per-symbol month-cycle specs.

## Expiry caveat (from a retired data doc)

A formula-based expiry date is approximate. The removed `get_expiry_date()` applied the natural gas rule to GC, SI and HG, which expire in the last three business days of the delivery month, so its dates ran 5 to 9 days early. Never call a contract expired from a formula alone: combine it with a bar-recency check of 28 hours (the CME weekend gap runs from about Friday 20:00 to Sunday 21:00 UTC).
