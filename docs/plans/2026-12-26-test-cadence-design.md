# Test cadence: certified test shapes and a synthetic screen

Status: proposed 2026-12-26, owned by [todo 859](../../.planning/todos/pending/859-test-cadence-certified-shapes.md). Reviewed once on
2026-12-26; this version answers that review and has not been reviewed again. It changes no gate, hold or run.

## Answer

The machine can run several counted tests a week; it ran four families from 11-22 to 11-25. Compute did not stop it. The 12-03 owner reset
deleted those results, and later code edits made the stored family passes stale. The fix is one spec-driven battery per test shape, passes
bound to the code they depend on, and a synthetic screen that rejects ideas before they cost a look. More tests will not by themselves find
an edge. At today's bar one real idea at Sharpe 0.6 is selected about 5% of the time, and the retest list holds eight ideas, of which two
fit a standard shape as they stand, two may, and four need a route of their own. After one or two weeks, ideas are the limit.

## Where the time goes

| Item | Recorded cost | What it certifies | Reusable |
|---|---|---|---|
| Part C, selection attestation (persistent StepM) | 35.3 h at 4 workers; rerun block 1 10.3 h at 8, block 2 running | the selection procedure over the vintage | yes, up to six persistent attempts |
| E17 battery for 442's fitted ridge | 47.7 h at 4 workers | one fitted-book kind, 199 members, one member set | only an identical composition |
| E17 battery for one family (family 10, one block) | about 1 h at 16 workers, from commit times | that family's members only | no |
| Counted family run; selection read over 1,896 series | about 45 to 60 min a panel; 12 min | the test itself | no |

The first book (442) was filed 09-26 and is unread; it built its own path as it went. Two failed plain StepM batteries (12-14, 12-15; 8 to
16 h a run) came first. Part C passed on 12-20 and ledger 2026-12-21b voided it. Under todo 820's narrower hash the code had not changed,
and 2026-12-25b kept the rerun by ruling; its block 1 equals the first record. Four real-data defects surfaced only after certification, for
want of the rehearsal (about 3 h) built on 12-24.

## What is reused today, and what forces a rerun

There are 13 `null_battery*` modules, about 3,400 lines. Two attest selection, five are core routes or the combined book, and six serve one
idea each; two of those six are the daily residual battery with another spec.

- `battery_reuse.py` reuses StepM records only, matched on battery, sessions, simulations, repetitions, familywise rate, seed base,
  studentize mode, block mean, horizons and code hash.
- A family pass (`battery_pass.py`) binds the spec's inputs plus the import closure of battery and family; most of the runner, spec and
  snapshot modules are already left out. All three stored passes are stale at 561bd8b5b. Family 9's was voided when family 10 landed,
  because one idea's file sits in the other's closure.
- `null_battery_persistent.admit` already matches a stored-feature route on discrete fields plus a memory bound. This is the mechanism to
  extend; it misses a window built upstream and declared as 0.

## The bar and what cadence buys

An upper bound on StepM's bar (Bonferroni, 0.05 one-sided), gross, 15.5 tested years, independent sessions.

| Attempts in the vintage | z bar | Sharpe for even odds | Power at 0.4 / 0.6 / 0.8 / 1.0 |
|---|---|---|---|
| 1,897 (442 is the next look) | 4.04 | 1.03 | .007 / .05 / .19 / .46 |
| 2,897 (about a year at the target pace) | 4.14 | 1.05 | .005 / .04 / .16 / .42 |
| 6,067 (adding the declared 1h, 15m and 5m sweeps) | 4.31 | 1.09 | .003 / .03 / .12 / .36 |

- An idea costs about four looks (members and book, each on the primary and core panels), so four or five ideas a week is about 20 looks.
  The 4,170 intraday looks equal about four years of that.
- A book just selected at Sharpe 1.03 needs about 23 years of forward data to confirm at the half haircut; three years needs about 2.9.
- E17 batteries check size at 0.05, 0.01 and 0.00167. Part C simulates 27 series, a tail near 0.002 per attempt. The bar at 1,897 is near
  0.00003, and nothing cited here attests StepM's size that far out.

## The free screen

Synthetic power at the bar plus planned cost charges no look. Of 38 queue rows marked for retest, 27 are rated low, 2 no, and one is 442's
own idea. The other eight, by shape (defined below):

- A: 52-week high; also volume-price and dominance, and sector-residual statistical arbitrage, if computed from the daily panel.
- B: the cross-timeframe family (stored 1d features), if registered at horizon 5.
- None: cross-timeframe divergence (intraday source), spread and pair reversion (time-series construction), overnight versus intraday
  (intraday legs), cross-asset time-series momentum (narrow universe, not a daily rank).

Seasonality and volume and order flow, rated yes but not marked for retest, also fit A. Recorded prior Sharpes are 0.2 to 0.5, so none
reaches even odds alone; at 0.4 a book needs 7 uncorrelated members, 18 at correlation 0.1.

## Approaches

Recommended: certified shapes, a synthetic screen first, one pinned data snapshot per batch. Rejected: freezing data for weeks and
certifying each book by hand, since the per-idea battery stays and the freeze collides with the 650 switch and the Massive end date; and a
counted fast screen with full treatment for the best, since on the same history and statistic the screen is the test.

## The shapes

| Shape | Covers | Statistic | Status |
|---|---|---|---|
| A. Daily price or volume rank | equal-weight daily members computed from the panel, horizon 5 | plain E17 | cells exist in four modules; to be merged |
| B. Stored 1d feature | the same book on stored features, fast or slow | `e17_persistent` | built; todo 669 Parts A and B not run |
| C. Fitted combination | many members through the multi-input ridge | `e17_persistent` | 442's composition only; corners could cost up to four runs of 47.7 h, so it waits for a second combined book |

Two tests share a shape when these match exactly: statistic, bar clock, horizon and overlap, construction, combiner and settings, factor
vintage, input kind and any stage after it. Certified bounds, measured on the spec's real inputs before any statistic is read, cover the
rest: weight persistence, true memory, names per session, share of missing cells, static sizes. Plain E17 already fails its horizon-1
stored-feature cell at a 60-session time constant, so A's persistence bound may exclude slow members, 52-week high possibly among them. B
admits stored features only. Such a member runs step 2's battery on its own spec, as family 9 did in November.

Admission is by allow-list and fails closed. A certificate names the member functions and panel inputs it covers; any other function or
input is refused. Each spec must declare its true window, input arrival lag, event or calendar timing, coverage gaps and universe; a missing
declaration is refused, and one the measured inputs contradict is refused. Late inputs, sparse events, volume without a synthetic volume
panel, narrow universes, close or auction targets and intraday legs are on no list. The static-size precondition stays.

Size must hold at every corner of the bounds. A failed corner is final: the shape is not certified, and no smaller bounds, other seeds or
tuning are tried, the rule ledger 2026-12-17c item 5 and 2026-12-22a already set. A retry needs the owner's own new entry.

## Refactor steps

Nothing 442 imports changes before its read. Part C hashes `static_sizes`, `null_battery_persistent`, `null_battery_persistent_h5` and
`null_battery_daily_residual` whole, and every later selection read needs that hash current, so no step edits them. Each step's test asserts
that `stepm_closure.narrow_sha256()` is still `4a9c3d44b4af`; an edit that must touch them waits for the larger Part C below.

1. Screen the eight rows (now; no heavy slot) inside the head quant's ten-candidate synthetic screen, at z 4.04 plus cost. Each queue row
   then reads test, combine or drop, with its assumed Sharpe and source.
2. One battery for shape A (new file and test now; one review). `null_battery_daily_shape.py` has `scenarios_for(spec)`, `simulate_for(spec,
   scenario, seed)` and `static_gate_for(spec)`, taking each old battery's cells, sizes, weekday dates and volume panel as inputs. Test: on
   fixed seeds, the same t and p as `null_battery_high_anchor`, `null_battery_seasonality` and `null_battery_volume_shock`.
3. After the read (one review): pass the spec through the driver, `battery_pass.battery_scenarios` and `runner.static_gate`, which calls
   `static_gate_for` itself. Loosens nothing.
4. With step 3 and only on a yes to question 1: hash family code by definition. Still whole: the battery, its generators, S1, R1, timing,
   the combiner and `families/common.py`. By name: today's runner, spec and snapshot definitions, `member_sources`' functions, and each
   member function of the spec with every module-level name it reads. Refused, as in ledger 2026-12-25b: an unlisted name, a name bound
   twice, `import *`, `eval`, a package taken as an object. Known gaps, as there: a listed object changed through an alias or by an unlisted
   helper, and a call made by string. `stepm_closure.py` hashes families whole, so only its checks are reused. Tests: an edit to an
   unrelated family leaves the key alone; an edit to the member, S1, R1 or `timing_test` moves it.
5. Delete those three batteries (579 lines), their tests (227 lines), the stale passes and the empty waiver table, once `NULL_BATTERY` and
   the determinism workload point at the new module. After the read.
6. After the read, on a yes to question 3: 669 Parts A and B (heavy, not timed). A passing route goes in a new `shape_certificates.py`,
   which the runner passes to `admit(request, certificates)`. That alone opens nothing for shape B: its gate counts stress
   cells from a list in a file Part C hashes, so its gate edit lands with the larger Part C.
7. Bounds for shape A: write the bounds table and allow-list, bring question 2 to the owner, then run the corners (about 4 to 12 heavy
   hours, estimated from family 10). Until then each idea runs step 2's battery on its own spec.
8. Batch counted work: one S0 snapshot (`run_spec.py --snapshot`), one ledger entry, one StepM read. Let `rehearse_book.py` take a family.

## What it saves, what it costs, what we track

A shape A idea stops needing a 150 to 260 line module, tests and review after step 5, and its own battery (about 1 h at 16 workers) after
step 7. Five ideas a week need roughly 10 heavy hours of counted runs.

Shape B costs another Part C. At four looks an idea, two ideas need eight persistent places; Part C has six and 442 takes one, so one idea
fits and the ledger does not allow even that. A larger Part C, say 24 places, holds five ideas and 442. It costs more than today's 35.3 h at
4 workers (not timed), and if it fails, persistent members leave vintage 1 (2026-11-28a item 3).

The main risk is a bound that admits a test the cells did not represent: a false selection with a certificate behind it. New registrations
of the November families list their read results under `informed_by`. Weekly, under K1.3 and K1.4: ideas screened and counted, looks
charged, the bar, and heavy hours by type, empty reruns shown.

## Owner questions

1. After the 442 read, may a battery pass stay valid when code outside a named list changes (step 4)? A yes loosens a gate: today any edit
   to the family files a battery imports voids the pass; after it, an edit the list wrongly leaves out would go unnoticed. Recommend yes.
2. Not asked yet. Once the bounds table exists: may an idea inside it run with no battery of its own? A yes loosens a gate: the idea is
   trusted because similar synthetic ones passed. One failed corner ends the shape, with no second try. Do not approve it yet.
3. May 669 Parts A and B run, after the 442 read? A yes loosens a stop: it gives one failed cell (20 false alarms against a limit of 18) a
   second try in two blocks on new seeds, where one failed block is not final (the pair is judged pooled). The 0.00167 level is disclosed and
   `hostile_h5_tau200` never gates, both looser than the every-corner rule above. A pass opens the horizon-5 stored-feature route. If either part fails, slow-signal members leave vintage 1. 442's members are of that kind, so running it earlier
   would put 442 at risk; the entry must also say what a later failure does to a 442 result already read. Recommend yes.
4. May one more slow-signal family use the places 442 leaves in Part C? A yes loosens 2026-11-28a item 4 and 2026-12-17c item 8, which want
   a larger Part C first, and it saves one idea's wait. Recommend no: declare the larger one.
5. Do the 4,170 intraday looks stay behind the daily books? A yes loosens nothing; it only sets the order. Recommend yes.
