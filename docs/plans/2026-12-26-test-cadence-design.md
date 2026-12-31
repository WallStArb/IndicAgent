# Test cadence: certified test shapes and a synthetic screen

Status: proposed 2026-12-26, owned by [todo 859](../../.planning/todos/pending/859-test-cadence-certified-shapes.md). Reviewed
once on 2026-12-26; revised 2026-12-30 after the retest screens and the 12-28 and 12-30 rulings, and that revision
reviewed by Codex and AGY the same day (last section). It changes no gate, hold or run.

## Answer

Keep the free screen. Count combined books of published members, not single ideas. Build a new battery only when a named
idea that needs it passes the screen (lead ruling 2026-12-30).

The machine ran four single families from 11-22 to 11-25. For single ideas compute did not set the pace; ideas with
power do. The retest screens of 12-27 show no row that clears both power and cost, so a run of
single-idea tests would add looks and raise the bar without a likely selection. More tests alone also promote nothing:
confirmation binds harder than selection ([method review](../research/method-review-2026-12-27.md)).

## Where the time goes

| Item | Recorded cost | What it certifies | Reusable |
|---|---|---|---|
| Part C, selection attestation (persistent StepM) | 35.3 h at 4 workers; rerun 10.3 h and 11.0 h at 8, both blocks passed 12-26 | the selection procedure over the vintage | up to six persistent attempts; the closure moves void the 12-26 records |
| E17 battery for 442's fitted ridge | 47.7 h at 4 workers | one fitted-book kind, 199 members, one member set | only an identical composition |
| E17 battery for one family (family 10, one block) | about 1 h at 16 workers, from commit times | that family's members only | no |
| Counted family run; selection read over 1,896 series | about 45 to 60 min a panel; 12 min | the test itself | no |

The first book (442) was filed 09-26 and is unread; it built its own path as it went. Two failed plain StepM batteries (12-14, 12-15; 8 to
16 h a run) came first. Part C passed on 12-20 and ledger 2026-12-21b voided it. Under todo 820's narrower hash the code had not changed,
and 2026-12-25b kept the rerun by ruling; its block 1 equals the first record. Four real-data defects surfaced only after certification, for
want of the rehearsal (about 3 h) built on 12-24.

## What is reused today, and what forces a rerun

The owner ruled on 2026-12-30 that three pieces of code move out of the certificate keys, in two moves into
`research/synthetic_daily.py`, before the 442 proof, so that later small edits stop forcing its reruns. The keys
described here are those before the move.

There are 13 `null_battery*` modules, about 3,400 lines. Two attest selection, five are core routes or the combined book, and six serve one
idea each; two of those six are the daily residual battery with another spec.

- `battery_reuse.py` reuses StepM records only, matched on battery, sessions, simulations, repetitions, familywise rate, seed base,
  studentize mode, block mean, horizons and code hash.
- A family pass (`battery_pass.py`) binds the spec's inputs plus the import closure of battery and family; most of the runner, spec and
  snapshot modules are already left out. All three stored passes are stale at 561bd8b5b. Family 9's was voided when family 10 landed,
  because one idea's file sits in the other's closure.
- `null_battery_persistent.admit` already matches a stored-feature route on discrete fields plus a memory bound. This is the mechanism to
  extend; it misses a window built upstream and declared as 0.

The 12-26 Part C records are bound to the persistent StepM hash `4a9c3d44b4af`. The closure moves change it to
`1bea3fb2`, so both records are void and the baseline for later work is the Part C the 442 rebuild runs (lead,
2026-12-30). Ledger 2026-12-26e bars any move of `4a9c3d44b4af` before the read it covers, so an amending ledger entry
lands with the closure moves.

## The bar

An upper bound on StepM's bar (Bonferroni, 0.05 one-sided), gross, 15.5 tested years, independent sessions.

| Attempts in the vintage | z bar | Sharpe for even odds | Power at 0.4 / 0.6 / 0.8 / 1.0 |
|---|---|---|---|
| 1,898 (442 included) | 4.04 | 1.03 | .007 / .05 / .19 / .46 |
| 2,898 (1,000 more looks) | 4.14 | 1.05 | .005 / .04 / .16 / .42 |
| 6,068 (adding the declared 1h, 15m and 5m sweeps) | 4.31 | 1.09 | .003 / .03 / .12 / .36 |

The count behind the first row is 1,896 `research_run` rows, the off-table look of ledger 2026-12-26f, then 442.

- A look is one attempt: the book test, each member evidence run and each subset refit a person sees (unified design
  7.1). The unit below runs the book only, so it charges one look for each panel it is run on.
- The 26f look has no `research_run` row, and `select_books` refuses a read whose `--declared-n-looks` differs from
  its row count, so declaring the off-table look there stops the read. The lead accepted this rule on 2026-12-30; it
  binds only once written in the 442 registration entry, before the read: declare the N rows to the tool, name the
  off-table look beside them, and count an attempt as selected only if its reported `adjusted_p` is at most 0.05 x N /
  (N + 1), about 0.04997. The other 0.05 / (N + 1) is the share 26f was judged at (z about 4.04), so the family-wise
  rate stays at most 0.05 over all N + 1 looks whatever their correlation. It tightens the read slightly and changes
  no code, APR value or StepM battery record.
- A book just selected at Sharpe 1.03 needs about 23 years of forward data to confirm at the half haircut; three years needs about 2.9.
- E17 batteries check size at 0.05, 0.01 and 0.00167. Part C simulates 27 series, a tail near 0.002 per attempt. The bar at 1,898 is near
  0.00003, and nothing cited here attests StepM's size that far out.

## The free screen

Synthetic power at the bar plus planned cost charges no look. It ran on 12-27 on ten queue rows
([screens](../ideas/2026-12-25-price-time-ideas.md#retest-screens-2026-12-27)); the figures below are from there.

| Row | Power | What stops it |
|---|---|---|
| Stat arb, PCA residuals | 0.05 to 0.80; 0.05 to 0.42 on 2003-2007 | power on the recent period; cost, below |
| Overnight versus intraday | 0.02 to 0.85 | fails the half-spread; needs a close-to-open target |
| 52-week high; volume and order flow | below 0.01 | power; inputs already in the blend |
| Seasonality; cross-asset momentum | at most 0.09 | power |
| Spread reversion; two cross-timeframe rows; volume-price | not computed | no usable published size |

The screen stays the entry step for any new member or book.

**Stat arb cost at the window fill: a rough sensitivity, not a cost verdict.** The screen charged the open and the close. The 12-28 fill ruling sets
the daily blend's target at the mean 5-minute close from open plus 30 minutes to close minus 30 minutes. Name-weighted
half-spreads for stocks and ADRs, median and p75: open 35.5 and 70.8 bp, window 11.0 and 21.2, close 6.7 and 13.2. These
are not split by dollar volume, so each window cost below is the screen's open cost times window/open and, separately,
its close cost times window/close, shown as the range of the two. Cost and net are % a year at 0.25 / 0.5 traded a day,
against gross at half on 2003-2007 of 4.3 to 6.1 / 5.9 to 7.7.

| Names, spread | Window cost | Net |
|---|---|---|
| Above $25M, median | 3.4 to 3.8 / 6.8 to 7.6 | +0.5 to +2.7 / -1.7 to +0.9 |
| Above $25M, p75 | 6.2 to 6.9 / 12.3 to 13.8 | -2.6 to -0.1 / -7.9 to -4.6 |
| Above $250M, median | 1.5 to 2.0 / 3.0 to 3.8 | +2.3 to +4.6 / +2.1 to +4.7 |
| Above $250M, p75 | 2.6 to 3.4 / 5.1 to 6.6 | +0.9 to +3.5 / -0.7 to +2.6 |

This does not show that the row clears cost: the scaling is not a measurement by bucket, the cost of one session's delay
from the paper's fill is not measured, and the above $250M figures leave out the lost breadth. It shows only that the
screen's open-price cost verdict should be redone on measured window spreads before it rejects the row. Power on
2003-2007 is 0.05 to 0.42 at 15.5 years and 0.09 to 0.63 at 20 either way.

## Approaches

Recommended: certified shapes, a synthetic screen first, one pinned data snapshot per batch. Rejected: freezing data for weeks and
certifying each book by hand, since the per-idea battery stays and the freeze collides with the 650 switch and the Massive end date; and a
counted fast screen with full treatment for the best, since on the same history and statistic the screen is the test.

## The unit of a counted test

A combined book of members from published papers, signs and horizons copied by rule. Proposed book rules, from the
method review and not yet ruled: equal weights; common stocks and ADRs only; a volatility floor; partial trading toward
the target; weights neutral to the market and group loadings; built only if it passes the power and cost screens.

Scope of the 2026-12-30 ban ruling, in the owner's words: a strategy assembled from past results on the 2003 to 2025
data gets no pass on those years and is tested only forward; strategies built from published research or inputs are
tested as today. So it narrows the evidence framework's rule that a variant enters the next book version, counted on the
same data: a version whose members, signs or settings were chosen from a read gets no pass there. A screen "combine"
verdict reads no return and is unaffected. The words do not cover registering a November family again unchanged; the
ledger entry the ruling owes should say.

An equal-weight book of daily panel members is shape A; a fitted one is shape C.

## The shapes

| Shape | Covers | Statistic | Status |
|---|---|---|---|
| A. Daily price or volume rank | equal-weight daily members computed from the panel, horizon 5 | plain E17 | cells exist in four modules; to be merged |
| B. Stored 1d feature | the same book on stored features, fast or slow | `e17_persistent` | built; todo 669 Parts A and B not run |
| C. Fitted combination | many members through the multi-input ridge | `e17_persistent` | 442's composition only; corners could cost up to four runs of 47.7 h, so it waits for a second combined book |

Two tests share a shape when these match exactly: statistic, target (the fill window included), bar clock, horizon and overlap, construction, combiner and settings, factor
vintage, input kind and any stage after it. Certified bounds, measured on the spec's real inputs before any statistic is read, cover the
rest: weight persistence, true memory, names per session, share of missing cells, static sizes. Plain E17 already fails its horizon-1
stored-feature cell at a 60-session time constant, so A's persistence bound may exclude slow members, 52-week high possibly among them. B
admits stored features only. Such a member runs step 2's battery on its own spec, as family 9 did in November.

Admission is by allow-list and fails closed. A certificate names the member functions and panel inputs it covers; any other function or
input is refused. Each spec must declare its true window, input arrival lag, event or calendar timing, coverage gaps and universe; a missing
declaration is refused, and one the measured inputs contradict is refused. Late inputs, sparse events, volume without a synthetic volume
panel, narrow universes, close or auction targets and intraday legs are on no list. A shape certifies the target its cells used;
the window target is on no list until cells represent it (question 6). The next certificate covers the construction that
would trade: eligible names, names per side, costed trading rate and borrowable shorts (lead, 2026-12-26). The static-size precondition stays.

Size must hold at every corner of the bounds. A failed corner is final: the shape is not certified, and no smaller bounds, other seeds or
tuning are tried, the rule ledger 2026-12-17c item 5 and 2026-12-22a already set. A retry needs the owner's own new entry.

## Refactor steps

Nothing 442 imports changes before its read, except the closure moves above on the owner's yes. Part C hashes `static_sizes`, `null_battery_persistent`, `null_battery_persistent_h5` and
`null_battery_daily_residual` whole, and every later selection read needs that hash current, so no step edits them. Each step's test asserts
that `stepm_closure.narrow_sha256()` equals the value of the 442 rebuild's Part C (`1bea3fb2` after the closure moves);
an edit that must touch them waits for the larger Part C below.

1. Done 2026-12-27: ten rows screened (table above). F4 and F8 carry no verdict. The precedent term's synthetic kill
   test, which waited for this step, is due.
2. Only when a named idea that needs it has passed the screen: one battery for shape A (new file and test, one review),
   built on `synthetic_daily.py` after the closure moves land. `null_battery_daily_shape.py` has `scenarios_for(spec)`, `simulate_for(spec,
   scenario, seed)` and `static_gate_for(spec)`, taking each old battery's cells, sizes, weekday dates and volume panel as inputs. Test: on
   fixed seeds, the same t and p as `null_battery_high_anchor`, `null_battery_seasonality` and `null_battery_volume_shock`, and the same static-gate outputs. The persistence bound is fixed before any candidate's
   weights are read.
3. After the read (one review): pass the spec through the driver, `battery_pass.battery_scenarios` and `runner.static_gate`, which calls
   `static_gate_for` itself. Loosens nothing if the static-gate outputs of step 2 match.
4. With step 3 and only on a yes to question 1: hash family code by definition. Still whole: the battery, its generators, S1, R1, timing,
   the combiner and `families/common.py`. By name: today's runner, spec and snapshot definitions, `member_sources`' functions, and each
   member function of the spec with every module-level name it reads. Refused, as in ledger 2026-12-25b: an unlisted name, a name bound
   twice, `import *`, `eval`, a package taken as an object. Known gaps, as there: a listed object changed through an alias or by an unlisted
   helper, and a call made by string. `stepm_closure.py` hashes families whole, so only its checks are reused. Tests: an edit to an
   unrelated family leaves the key alone; an edit to the member, S1, R1 or `timing_test` moves it.
5. Delete those three batteries (579 lines), their tests (227 lines), the stale passes and the empty waiver table, once `NULL_BATTERY` and
   the determinism workload point at the new module. After the read. The committed captures `13a8247b3f76` and
   `1bee60d66539` run `null_battery_seasonality._arms`, and the gate refuses a changed or deleted capture, so that module
   stays until replacement captures are taken and accepted.
6. After the read, on a yes to question 3 (recommended no for now): 669 Parts A and B (heavy, not timed). A passing route goes in a new `shape_certificates.py`,
   which the runner passes to `admit(request, certificates)`. That alone opens nothing for shape B: its gate counts stress
   cells from a list in a file Part C hashes, so its gate edit lands with the larger Part C.
7. Bounds for shape A: write the bounds table and allow-list, bring question 2 to the owner, then run the corners (about 4 to 12 heavy
   hours, estimated from family 10). Until then each idea runs step 2's battery on its own spec.
8. Batch counted work: a passed rehearsal with no real results at the code to be run, before anything is certified or
   pinned (ledger 2026-12-24e); then one S0 snapshot (`run_spec.py --snapshot`), one ledger entry, one StepM read. Let `rehearse_book.py` take a family.

## What it saves, what it costs, what we track

Not scheduled or timed: steps 2 to 8 wait on a passing idea, the 442 read or an owner answer. No rate of counted tests
is projected for combined books until one has been run.

A shape A member stops needing its own module, tests and review after step 5, and its own battery after step 7. Shape B
costs another Part C: it has six persistent places and 442 takes one. A larger one costs more than today's (not timed),
and if it fails, persistent members leave vintage 1 (2026-11-28a item 3).

The main risk is a bound that admits a test the cells did not represent: a false selection with a certificate behind it. New registrations
of the November families list their read results under `informed_by`; that discloses and gives no pass. The bar
table uses 15.5 tested years, the daily blend's span; a single short-memory signal has about 20, where even odds need a
Sharpe of 0.90, not 1.03. Weekly, under K1.3 and K1.4: ideas screened and counted, looks
charged, the bar, and heavy hours by type, empty reruns shown.

## Owner questions

None is needed before outside review. The chief holds them until the 442 read.

1. After the 442 read, may a battery pass stay valid when code outside a named list changes (step 4)? A yes loosens a gate: today any edit
   to the family files a battery imports voids the pass; after it, an edit the list wrongly leaves out would go unnoticed. Recommend yes, asked
   after the closure moves land, since they remove part of the cost first.
2. Not asked yet. Once the bounds table exists: may an idea inside it run with no battery of its own? A yes loosens a gate: the idea is
   trusted because similar synthetic ones passed. One failed corner ends the shape, with no second try. Do not approve it yet.
3. May 669 Parts A and B run, after the 442 read? A yes loosens a stop: it gives one failed cell (20 false alarms against a limit of 18) a
   second try in two blocks on new seeds, where one failed block is not final (the pair is judged pooled). The 0.00167 level is disclosed and
   `hostile_h5_tau200` never gates, both looser than the every-corner rule above. A pass opens the horizon-5 stored-feature route. If either part fails, slow-signal members leave vintage 1. 442's members are of that kind, so running it earlier
   would put 442 at risk; the entry must also say what a later failure does to a 442 result already read. Recommend no for
   now: no screened slow idea passes, so a yes buys nothing yet and risks 442's kind of member.
4. May one more slow-signal family use the places 442 leaves in Part C? A yes loosens 2026-11-28a item 4 and 2026-12-17c item 8, which want
   a larger Part C first, and it saves one idea's wait. Recommend no: declare the larger one.
5. Do the 4,170 intraday looks stay behind the daily books? A yes loosens nothing; it only sets the order. Recommend yes.
6. Should new daily tests use the daily blend's mid-session target, unless the idea is about the open or the close? The
   12-28 ruling names the 442 book only. A yes changes the executable-return rule (today open to open,
   `.claude/rules/research.md`): it needs a ledger line and certified null cells for the new target before any test, drops
   the overnight and opening exposure, and its results do not compare with open-to-open ones, which stay counted.
   Recommend yes.

## Review 2026-12-30

Codex and AGY reviewed the revision; each finding was checked against its source. Fixed: Part C status, the look count
and bar table, how a combined book is charged, a rule for the 26f look (added after the review, ruled by the lead), the persistent hash after the closure moves, the
captures that hold step 5, rehearsal before pin, the ban's scope, the window-cost wording, static-gate equivalence and
the persistence bound in steps 2 and 3, what a new target needs in question 6, and the single-idea cadence figures
(deleted). Not changed: the unmatched names in step 4 (the same known gaps ledger 2026-12-25b accepted, and question 1
asks for the loosening); what a later 669 failure does to a read 442 (question 3 already puts it in that entry); the two
other items in todo 859, which have no other todo to hold them.
