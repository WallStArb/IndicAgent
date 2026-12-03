---
status: completed
priority: P3
filed: 2026-11-27
source: stage_1d data watch, unit c6364f4d of run dcb7caa4 (lead ruling 2026-11-27)
---

# The stored dividend_yield column ignores Massive dividend coverage

## What

The feature factory reads only Yahoo coverage and Yahoo or IBKR events for `dividend_yield` (`services/backfill_feature_factory.py`, `_DIVIDEND_COVERAGE_SQL` and `_DIVIDEND_AMOUNTS_SQL`; the comment cites todo 651). The research snapshot counts Yahoo else Massive as `div_covered`. The two disagree for every name that only Massive covers.

Numbers (2026-11-27): `dividend_event_coverage` holds 1,529 Yahoo names, 14,295 Massive names and 930 IBKR-derived names. In unit c6364f4d of run dcb7caa4 (25 names, ABVT to ACET), none of the names has Yahoo coverage and `dividend_yield` is non-null on 0 of 38,945 rows. Massive covers ACC (70 events, 2004-11-18 to 2022-04-12), ACCO (35, 2018-02-28 to 2026-10-28), ACES (31, 2018-12-20 to 2026-11-10), ACAT (31, 2004-02-10 to 2016-01-31) and ACAS (24, 2003-12-12 to 2009-08-24); their stored yield is all NaN.

## Consequence

Stored `dividend_yield`, and every column derived from it, treats Massive-only names as unknown. The snapshot's total-return path counts them as covered. A family that reads the stored yield sees a thinner panel than the one its returns come from. The yield-linked columns are already flagged non-evidence on price-only targets in the first IC report draft (ledger draft 2026-11-27a), so no recorded result is wrong.

## Options

1. The kernel reads Massive coverage and events at the next re-pin. This is a recompute of the stored column under a new pin, and the factory edit moves the code key (never edit it under a live run).
2. A family that needs the yield reads it from the snapshot (`div_covered` and the total-return path) and the stored column stays Yahoo-only, disclosed.

Recommendation: option 2 until a re-pin is scheduled for another reason, then option 1 in the same pin.

## Gates

Option 1: /simplify and /review, a recompute of the stored column, and the research determinism check if `src/intelligence/research/` moves. Option 2 is a family design note, no code.

## Not blocking

No counted test reads `dividend_yield` today.

## Build status 2026-11-28 (indicagent-b9, re-pin batch with todo 691)

Option 1 is built: `reconciled_amounts` takes the coverage sources in the research snapshot's order (Yahoo, then Massive; `DIVIDEND_COVERAGE_ORDER` in the factory, bound to `dividends.COVERAGE_SOURCES` by a test, literals so the research package stays out of the rebuild key). A date belongs to the first source whose span minus its recorded gaps covers it; that source's events apply (Yahoo/IBKR amounts as before, Massive's own amounts); a Massive ex-date declared after the fact is unknown, as the snapshot rules. Yahoo-covered names keep their values (no Yahoo gaps exist) except at two edges, both now as the snapshot rules: an event is judged by the bar its ex-date lands on (an ex-date on a non-bar day just before the span start now counts on the first covered bar), and an ex-date before the first bar is ignored instead of landing on it. Massive-only names (unit c6364f4d: ACC, ACCO, ACES, ACAT, ACAS) gain a stored yield.

The 8 `dividend_yield` G2 rulings of ledger 2026-11-27c mostly stay: those names are Yahoo-covered, and their late first value is bars that start before any coverage. Massive starts earlier only for PRSU (2003-12-03 against Yahoo's 2004-06-23) and SJNK (2012-04-02 against 2012-04-10); the screen reports a ruling that no longer matches a failing cell as `ruled_stale`, to delete then.

## Status 2026-12-01 (landed in the re-pin batch)

Option 1 landed on main in the re-pin batch (b4ba4f566, with todo 691; batch tip e0055dd4b, ledger 2026-11-30a). The stored column is recomputed only by a corpus run at the new pin. Closes when the first run at the new pin passes `feature_complete` with the column recomputed (and the `ruled_stale` G2 rulings for PRSU and SJNK, if reported, are deleted).

## Closed 2026-12-03 (lead e2)

Run 0380ad27-d0d0-4119-aec9-3fdcc130d746, the first run at the new pin to finish, passed its `feature_complete` screen at 2026-12-03T19:17Z: failing columns G1 0, G2 0, G3 0; G6 failing columns 0; stale rulings 0 (`logs/lead/closures-dd6898ae.out`, PASS lines at 19:17:31Z). Run dd6898ae, named in the row above, was replaced by 0380ad27 because its pinned screen predated ledger 2026-12-03g (e97cccc1e).
