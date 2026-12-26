# Test cadence: certified test shapes and a synthetic screen

Status: proposed 2026-12-26, owned by [todo 859](../../.planning/todos/pending/859-test-cadence-certified-shapes.md). Not
independently reviewed. It changes no gate, hold or run.

## Answer

The machine can run several counted tests a week; November 2026 did it (four families, 16 completed series, counted runs 11-22 to
11-25). Compute did not stop it. The 12-03 owner reset deleted those results, and later code edits made the stored battery passes
stale. The fix is one spec-driven battery per test shape, passes bound to the code they depend on, and a synthetic screen that
rejects ideas before they cost a look. More tests will not by themselves find an edge. At today's bar one real idea at Sharpe 0.6 is
selected about 5% of the time, and the retest list holds eight ideas, of which two fit a standard shape as they stand, two may, and
four need a route of their own. After one or two weeks at that pace, ideas are the limit.

## Where the time goes

| Item | Recorded cost | What it certifies | Reusable |
|---|---|---|---|
| Part C, selection attestation (persistent StepM) | 35.3 h at 4 workers; rerun block 1 10.3 h at 8, block 2 running | the selection procedure over the vintage | yes, any book inside its limits |
| E17 battery for 442's fitted ridge | 47.7 h at 4 workers | one fitted-book kind, 199 members, one member set | only an identical composition |
| E17 battery for one family (family 10, one block) | about 1 h at 16 workers, from commit times | that family's members only | no |
| Rehearsal of a book | about 3 h | that book's real data path | no |
| Counted family run; selection read over 1,896 series | about 45 to 60 min a panel; 12 min | the test itself | no |

The first book (442) was filed 09-26 and is unread; it built its own path as it went. Two failed plain StepM batteries (12-14,
12-15; 8 to 16 h a run) came first. Part C passed on 12-20, was voided on 12-21 by code edits, and is running again: block 1 of the
rerun equals the first record cell for cell, so ten hours bought no new evidence. Four real-data defects surfaced only after
certification, for want of a rehearsal. The owner hold has stood since 12-22.

## What is reused today, and what forces a rerun

There are 13 `null_battery*` modules, about 3,400 lines. Two attest selection, five are core routes or the combined book, six serve
one idea each. Two of the six are the daily residual battery with another spec.

- `scripts/research/battery_reuse.py` reuses StepM records only. It matches battery, sessions, simulations, repetitions, familywise
  rate, seed base, studentize mode, block mean, horizons and the StepM code hash.
- A family pass (`battery_pass.py`) binds members, horizon, construction and warmup, plus a hash of the whole import closure of the
  battery and family. All three stored passes (daily residual, seasonality, family 10) are stale at 561bd8b5b. Family 9's was voided
  when family 10 landed, because one idea's file sits in the other's closure. Todo 820 narrowed only StepM's hash.
- A fitted-book certificate (`certificate.py`) binds 57 named code entries, the ridge settings and the exact member set.
- Stored-feature routes (`null_battery_persistent.admit`) already match a shape: discrete fields plus a memory bound. This is the
  mechanism to extend. Its blind spot: a window built upstream and declared as 0.

## The bar and what cadence buys

An upper bound on StepM's bar (Bonferroni, 0.05 one-sided), gross, 15.5 tested years, independent sessions.

| Attempts in the vintage | z bar | Sharpe for even odds | Power at 0.4 / 0.6 / 0.8 / 1.0 |
|---|---|---|---|
| 1,897 (442 is the next look) | 4.04 | 1.03 | .007 / .05 / .19 / .46 |
| 1,997 (about five weeks at the target pace) | 4.06 | 1.03 | .007 / .05 / .18 / .45 |
| 2,897 (about a year at the target pace) | 4.14 | 1.05 | .005 / .04 / .16 / .42 |
| 6,067 (adding the declared 1h, 15m and 5m sweeps) | 4.31 | 1.09 | .003 / .03 / .12 / .36 |

- An idea costs about four looks (members and book, each on the primary and core panels), so four or five ideas a week is about 20
  looks. That barely moves the bar. The 4,170 intraday looks equal about four years of it.
- If 50 tests were all real at Sharpe 0.6, about two would be selected; at 0.4, fewer than one in three such programs selects any.
- A book just selected at Sharpe 1.03 needs about 23 years of forward data to confirm at the half haircut; three years needs about
  2.9.
- E17 batteries check size at 0.05, 0.01 and 0.00167. The selection bar is near 0.00003; only Part C covers that tail.

## The free screen

Synthetic power at the bar plus planned cost charges no look. The queue has 38 rows marked for retest: 27 are rated low and 2 no,
which leaves nine, and one of those is 442's own idea. The other eight, by shape (defined below):

- A: 52-week high; also volume-price and dominance, and sector-residual statistical arbitrage, if computed from the daily panel.
- B: the cross-timeframe family (stored 1d features), if registered at horizon 5.
- None: cross-timeframe divergence (intraday source), spread and pair reversion (time-series construction), overnight versus
  intraday (intraday legs), cross-asset time-series momentum (narrow universe, not a daily rank).

Seasonality and volume and order flow, rated yes but not marked for retest, also fit A. Where a prior Sharpe is on record it is 0.2
to 0.5, so none reaches even odds alone. Members at Sharpe 0.4 need 7 in one book at zero correlation, 10 at 0.05, 18 at 0.1, and
never get there at 0.2. So the list is really one or two combined books.

## Approaches

1. Freeze data for weeks and certify each book by hand, faster. The per-idea battery stays, and a long freeze collides with the 650
   switch and the Massive end date. Rejected.
2. A counted fast screen of the whole list, full treatment for the best. Same history and statistic, so the screen is the test;
   testing again adds looks and no evidence. Rejected.
3. Certified shapes, a synthetic screen first, and one pinned data snapshot per batch. Recommended.

## The shapes

| Shape | Covers | Statistic | Status |
|---|---|---|---|
| A. Daily price or volume rank | equal-weight daily members computed from the panel, horizon 5 | plain E17 | cells exist in four modules; to be merged |
| B. Stored 1d feature | the same book on stored features, fast or slow | `e17_persistent` | built; todo 669 Parts A and B not run |
| C. Fitted combination | many members through the multi-input ridge | `e17_persistent` | 442's composition only; corners could cost up to four runs of 47.7 h, so it waits for a second combined book |

Two tests share a shape when these match exactly: statistic, bar clock, horizon and overlap, construction, combiner and settings,
factor vintage, input kind and any stage after it. Certified bounds, measured on the spec's real inputs before any statistic is
read, cover the rest: weight persistence, true memory, names per session, share of missing cells, static sizes. Plain E17 already
fails its horizon-1 stored-feature cell at a 60-session time constant, so A's persistence bound may exclude slow members, 52-week
high possibly among them. B's candidate certificate names stored features, so it does not admit them either. Such a member keeps
running step 2's battery on its own spec, as family 9 did when it passed in November, until a corner covers it.

What would pass silently without a check, so each is refused until a shape certifies it: event or sparse members, inputs that arrive
late (short interest, filings), members reading volume without a volume panel in the null, windows hidden upstream, gaps not at
random (dividend coverage), narrow universes, close or auction targets, and intraday legs. The static-size precondition stays. Size
must be shown at every corner of the bounds. A failed corner shrinks them through a new declared run; it is never dropped from a
passing record.

## Refactor steps

Nothing 442 imports changes before its read. Seeds and bounds are declared in the ledger before a run.

1. Screen the eight rows (now; no heavy slot). Fold it into the head quant's open ten-candidate synthetic screen:
   `book_power_screen.py` at z 4.04 and the cost screen; write each verdict in its queue row. Each reads test, combine or drop, with
   its assumed Sharpe and source.
2. One spec-driven battery for shape A (new file and test now; one review). `null_battery_daily_shape.py` has `scenarios_for(spec)`
   and `simulate_for(spec, scenario, seed)`: members, warmup and horizon from the spec, with weekday session dates, an optional
   volume panel, and each old battery's own cell list, session count and name count as inputs. Test: on fixed seeds it returns the
   same t and p as `null_battery_high_anchor`, `null_battery_seasonality` and `null_battery_volume_shock`. It loosens nothing.
3. After the 442 read (one review): the driver, `battery_pass.battery_scenarios`, `static_sizes.gate_for` and `runner.static_gate`
   call batteries with no spec today; pass it through. In the same change bind passes to named definitions (`battery_code_key`,
   following `stepm_closure.py`). Tests: editing an unrelated family file leaves the key unchanged; editing the member's function,
   S1, R1 or `timing_test` moves it. Record new passes only after this.
4. Delete `null_battery_high_anchor`, `null_battery_seasonality`, `null_battery_volume_shock` (579 lines) with their three test
   files (227 lines), the stale passes and the empty waiver table, once `NULL_BATTERY` and the determinism workload point at the new
   module. After the read too; `null_battery_daily_residual` stays (442 imports it).
5. Run 669 Parts A and B for shape B (heavy, not yet timed; its smoke gives the time). Admit the route after the read.
6. Certified bounds (one review; about 4 to 12 heavy hours, estimated from family 10): add `ShapeCertificate` and `admit_shape(spec,
   measured)` beside `admit`. Tests: a spec outside any one bound is refused and names it; an unmeasured quantity is refused. Until
   then each idea runs step 2's battery on its own spec.
7. Batch the counted work: one pinned S0 snapshot (`run_spec.py --snapshot`), one ledger entry listing every spec, and one StepM
   read. Extend `rehearse_book.py` to family specs, so real-data defects surface before certification.

## What it saves, what it risks, what we track

An idea in shape A stops needing a 150 to 260 line module, tests and review after step 4, and its own battery (about 1 h at 16
workers) after step 6. Steps 2 to 4 give most of that gain, for shape A ideas only; step 6 matters once batteries, not ideas, limit
the week. Five ideas a week then need roughly 10 heavy hours of counted runs. Part C holds six persistent attempts and 442 uses one,
so five are spare: two single-member shape B ideas with a core twin, then a larger Part C.

The main risk is a bound that admits a test the cells did not represent: a false selection with a certificate behind it. The
November results were read, so any new registration of those families lists them under `informed_by`.

Weekly, under K1.3 and K1.4: ideas screened and counted, looks charged, the bar, and heavy hours by type (empty reruns shown).

## Owner decisions

1. Bind E17 passes to named code instead of the whole import closure, after the 442 read (step 3)? Recommend yes.
2. Let a shape certificate admit an idea without its own battery (step 6)? It loosens a gate. Recommend yes.
3. Let further persistent books use Part C's five spare attempts, not rerun it per family (ledger 2026-11-28a)? Recommend yes.
4. Confirm the todo 669 Parts A and B declaration (synthetic, charges no look)? Recommend yes.
5. Keep the 4,170 intraday looks behind the daily books? Recommend yes.
