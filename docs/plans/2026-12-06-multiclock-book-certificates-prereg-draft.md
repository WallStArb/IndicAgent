# Multi-clock book certificates: design and pre-registration draft (todo 748)

**Status:** DRAFT 2026-12-06, unapplied; the five todo 748 owner questions are still open (landed on main as a draft on 2026-12-17, owner relayed "do 1 and 2", from the branch `wip/748-clock-certificates` commits 826000c17, 25ae8fcb9, 405f7b74c). Written by indicagent-61 on lead indicagent-45's assignment (2026-12-06). Nothing is counted from this document; no real-data read precedes it. Design and preregistration inputs only; no code this session.
**Author:** indicagent-61, 2026-12-06. Home: todo 748 (owner decision 2026-12-05, item 4 of the edge-finding walkthrough, recorded d4f194a28).
**Governing rules:** the owner's multi-clock ruling (d4f194a28: every feature is computed and tested on every stored timeframe, 5m, 15m, 60m and daily; a family found on an intraday clock registers on that clock and at the daily horizon from the intraday source when the data allows; net expectation decides which registration counts); the unified design's section 16 standing rules (ebdd5d531); E15 as amended by E18, E17, E21; the shared canonical hash space of the grammar's design section 5 (`docs/plans/2026-12-06-generated-family-grammar-prereg-draft.md`) and the ladder's counting composition (its section 5, `docs/plans/2026-12-06-scouting-ladder-design-prereg-draft.md`); the intraday n_looks draft entry (`logs/lead/ledger-draft-intraday-nlooks.md`) as the sizing basis. Form: the family 1 prereg draft.

## 1. Scope

What this document fixes: the certificate design per clock (the battery blocks that certify a route before any family registers on it), the 5m-to-daily slow route beside the existing 1h and 15m ones, the counting discipline for cross-clock registration composed with the grammar's and the ladder's canonical hash space, and the sizing with its basis named. What the blocks actually unblock, verified against `src/intelligence/research/runner.py` and `src/intelligence/research/null_battery_persistent.py`: the runner refuses 15m and 5m books at spec load today because those book timeframes are absent from the supported-subset map (an empty source tuple) and no certificate carries them as book timeframes (`_BOOK_BARS` holds 1d and 1h only); the B-15m and B-5m blocks remove exactly those two refusal layers. The slow route is the opposite case: a 5m source on a daily book is already admitted for feature members (the supported map admits it, and a passing certificate `_feature_cert("5m", "1d", ...)` exists today; only the two vwap-dev routes are withheld, on the volume-basis ground). B-5m-to-1d's value is therefore not unblocking but pinning: it certifies the route as it will actually run, with the aggregation ruled (open question 2) before any family uses it. Schedule: build-ahead on a `wip/` branch (the runner and battery code sit in pinned closures), landed in the re-pin window after the scope-all stage's compute; the battery runs take the heavy slot after the counted answer.

## 2. The route table

A route is a triple: source timeframe, book timeframe, horizon set (in book bars). A family spec runs only on a route a passing certificate covers; the spec-load refusal is the enforcement, and it stays until the route's cells pass. Routes in force after this design:

| Route | Source | Book | Horizons (book bars) | Certificate | Status |
|---|---|---|---|---|---|
| 1d book, 1d source | 1d | 1d | the certified daily set | existing | in force |
| 1h book, 1d source | 1d | 1h | one bar | existing | in force |
| 1h to daily | 1h | 1d | daily | existing | in force |
| 15m to daily | 15m | 1d | daily | existing | in force |
| 15m book | 15m | 15m | 2, 5, 10 bars | new block B-15m | unblocking: removes the supported-subset refusal (15m absent as a book tf) and the certificate lookup (no certificate carries a 15m book) |
| 5m book | 5m | 5m | 6, 12, 39 bars | new block B-5m | unblocking: removes the same two refusal layers for a 5m book |
| 5m to daily (the slow route) | 5m | 1d | daily | new block B-5m-to-1d | strengthening: the route admits feature members today; the block pins the aggregation and certifies it as it will run |

The horizon sets are the sweep's declared per-clock horizons (todo 748's scope rows), not a new menu; extending one is open question 1. Each horizon certifies from its own cell rows: a block's certificate record carries one sub-block per horizon (its cells, its seed bases, its size results), so "one failing horizon refuses that horizon, not the route's others" is checkable against the record at landing, not an assertion about an undivided block. Two existing refusals stay in force on the new routes, named so the table cannot be read as lifting them: the persistence-widened timing statistic stays refused on every book test, and the combiner stays equal weight (the todo's "equal weight first"; a ridge book on a new route is a later, separately certified block).

## 3. The certificate blocks

The shared H0 battery rule, per clock, one block per route: size held at 0.05, 0.01 and 0.00167 over 1,000 simulations per cell, through the full member path and the E17 statistic, on null grids at the route's real shape (the clock's canonical RTH bars per session: 5m 78, 15m 26, 60m 7, daily 1; the grid scenario is declared before the block runs, hostile cells included). The machinery is the battery the daily certificates already run (`null_battery_persistent` and its `CertificateRequest`: identity, window, smoothing half life, source tf, book tf, horizon, combiner, age and gap bounds, source memory bars); the design adds no new selector and no new statistic, only new route cells under the same rule.

Declarations before any block runs, bound in the same commit as the block's records (todo 748's rule, the ledger-disclosure pattern):

- the route (source, book, horizon set) and the grid's bars per session;
- the seed bases for the block (which seeds, per position, per scenario);
- the cells' size levels and simulation count (the shared rule's, verbatim);
- what the block will write (the certificate records) and where they bind.

A block that fails at any size refuses its route (or its horizon, per section 2). A refused route stays refused until a new declared block passes; there is no re-run of the same block after a failure without a new declaration naming what changed and why the change is not outcome-informed (nothing was read on real data, so a re-declared block after a mechanical fix is legal; after any real-data number exists, it is outcome-informed and is a counted amendment).

## 4. The 5m-to-daily slow route

The route computes a daily-horizon target from the 5m source's aggregation of the daily bar, beside the existing 1h and 15m to daily routes. Why it is not a second look at the same signal: its target is a different object from the 5m book's within-session target (a daily open-to-open span versus an intraday span), so its series is a different attempt with its own overlap structure; where the two series correlate because they share the 5m source, StepM prices the correlation exactly as it prices the sweep's correlated cells. The same holds where a 5m-to-daily series and a 1d-source series of the same construction both exist: the aggregation pinned to the canonical grid makes their inputs nearly the same, so they are near-tied series; StepM's stepwise correction treats near-tied series as one effective test, and the promotion pick is the only chooser. That is the mechanism, stated so the double-count instinct meets it on sight. Nothing dedups across clocks: the owner's rule registers the family on the intraday clock and at the daily horizon, both, and net expectation decides which registration counts at promotion, never in the selection universe.

The route's open design point is the daily bar definition at the seam (open question 2): canonical 1d is Massive to the seam then Alpaca, and a 5m-aggregated daily bar differs from it at session edges unless the aggregation is pinned to the same session grid. The certificate's null grid uses the same aggregation the route will use, whatever the owner rules, so the cells certify the route as it will run.

## 5. The counting discipline, composed with 440 and 603

- **Certificates carry no look count.** A battery block is synthetic: no real data, no look, like the grammar's battery cell (its section 8). Route admission is machinery.
- **A family registering on a certified route is one attempt per route.** The cross-clock question answered: a family found on the 5m clock and at the daily horizon from the 5m source is two attempts, two series in the vintage_1 StepM universe, both counted and both declared; neither is a re-read of the other. StepM prices their correlation; the promotion rule (net expectation positive after costs) picks what goes forward, per the owner's ruling. Gross intraday results are not a promotion case.
- **Series identity is the canonical hash plus the route coordinates.** The grammar's and the ladder's shared hash names the construction; the route (source tf, book tf, horizon) names where it runs. The route coordinates attach after the canonical form, so nested-lag folding happens first: `lag(lag(x, 1), 5)` on two routes is one construction, two series. The same construction on two routes is two series, both counted; the same construction twice on one route is one series, refused as a duplicate by the shared hash space's rules. The UCR row stays one per canonical hash: the row names the hypothesis, the attempts and StepM series are that hypothesis's measured instances per route, so "one UCR row" and "two series" do not contradict.
- **Declaration before any read.** A registered family names its route and certificate id, and its n_looks is derived from measurable declarations (the 2026-12-03i lesson), never hand-counted. The per-clock measurable columns are known now (section 6); the admitted-member counts arrive with the intraday records.
- **E18 semantics as everywhere:** nothing refuses past `alpha.research.budget_m` = 30; M is the book-version power bar divisor and a disclosure count; StepM at `alpha.selection.stepm.fwer` prices every attempt.

## 6. Sizing, with the basis named

What is known now, from the intraday n_looks draft entry (its table, calibrated on the 1d record's 2 x 203 x 4 = 1,624):

| Clock | Measurable columns | Horizons | Declared sweep looks |
|---|---|---|---|
| 1d | 203 | 4 | 1,624 |
| 1h | 205 | 2 | 820 |
| 15m | 204 | 3 | 1,224 |
| 5m | 205 | 3 | 1,230 |

The three intraday records charge 3,274 looks to vintage_1 in all; the certificates themselves add none. What the certificates need that does not exist yet: the admitted-member count per clock (which of the measurable columns survive the intraday records' counted answer). The estimate, stated with its basis: the 1d record admitted 203 of 236 admitted-registry columns (0.86); applying that ratio to the per-clock measurable columns gives about 176 members per intraday clock (about 176 at 1h, 175 at 15m, 176 at 5m), with the basis named and a re-derivation trigger: the counts are re-derived from the intraday records the day the counted answer lands, and any family registration declares its actual member count then. What the estimate does and does not touch, stated exactly: it does not block the blocks' timing or shape (a block's grid is the route's shape: bars per session x the horizon set), but it is planning-only; the blocks run after the counted answer anyway and must use the re-derived counts, and everything derived from the member counts, including the blocks' member-stack cost and any core-hours estimate, inherits the estimate's uncertainty until then. The member-count ambiguity failure mode is closed by the split: the uncertainty lives in cost planning and in the registered families' derived declarations, never in whether a route is certified.

## 7. Gates, kill and forward

- **No-look gates for each block, none reads real data:** (1) the block's declarations are complete (section 3) and bound in the commit; (2) the grid scenario is the route's real shape; (3) the shared rule's sizes and simulation count are verbatim. A failed block refuses its route; it counts nothing.
- **The heavy slot:** battery blocks run after the counted answer, one at a time, under the guarded launchers.
- **Counted:** a family registering on a certified route is the attempt (section 5). Not in the StepM rejection set closes it. Promotion: net expectation at or above zero after costs; gross intraday results are not a promotion case.
- **Forward:** the forward 5m and 15m sources exist through the Alpaca capture (canonical 5m is Massive to the archive end, then Alpaca SIP), so a detection on an intraday route can start a forward span; the daily slow route's forward span uses the same forward daily data as every daily family.

## 8. What the interim read forbids

Until the owner adopts the design and the registrations are filed: no battery block runs before its declarations and the owner window; no family registers on an uncertified route; no route or horizon is added after any real-data number exists except as a declared, `informed_by` amendment; the draft precedes any peek, in the order draft, owner veto window, registration entries, blocks in the heavy slot, then registrations. A block run early is a counted attempt with `informed_by`, never quiet.

## 9. Open questions for the owner

1. **The horizon sets.** 15m: 2, 5, 10 bars; 5m: 6, 12, 39 bars, the sweep's declared per-clock horizons. Final for this design's blocks, or does the counted answer's per-clock record extend them before the blocks run? Recommendation: certify exactly these; extensions are new declared blocks, never silent.
2. **The 5m-to-daily daily bar.** The aggregation that defines the route's daily target at the session edges and at the Massive-to-Alpaca seam. Recommendation: pin the route to the same session grid the canonical daily uses, and state the seam handling in the block's declarations before it runs.
3. **The sizing basis.** Is the 0.86 admission-ratio estimate (section 6) an acceptable basis for the registration and cost planning until the intraday records land, given the blocks run after the re-derivation anyway? Recommendation: yes, with the named re-derivation trigger; the figure is planning-only.
4. **One attempt per route.** Section 5's rule (a family on two clocks is two attempts, both counted; net expectation decides promotion). Confirm, or rule a narrower registration. Recommendation: confirm; it is the owner ruling's text applied to counting.
5. **Seed-base binding.** The todo's "records bound in the same commit" as the certificate records' disclosure pattern. Recommendation: confirm; it matches the ledger-disclosure pattern the battery already uses.

## 10. Draft ledger entry (not filed)

"Registration of the multi-clock book certificates (todo 748). Counted design choices: the route table's three new blocks (15m book at horizons 2, 5, 10 bars; 5m book at 6, 12, 39 bars; the 5m-to-daily slow route, which the runner admits for feature members today and which this block pins to the ruled aggregation) under the shared battery rule, sizes 0.05, 0.01 and 0.00167 over 1,000 simulations; per-horizon sub-blocks in the certificate records, each with its cells, seed bases and size results; the block declarations bound in the records' commit; one attempt per route with series identity the canonical hash plus route coordinates and one UCR row per hash; the sizing basis the 1d admission ratio 0.86 with its re-derivation trigger, planning-only. The persistence-widened statistic and the non-equal-weight combiner stay refused on the new routes. Looks: the certificates charge none; registrations charge per route as families register. Lookahead guard: no block reads real data; no family registers on an uncertified route."

## 11. Not registered here

The family builds that will use the routes; the grammar's v2 intraday terminals and the ladder's intraday walks, which these certificates unblock (the grammar's open question 2 and the ladder's open question 2); 1m (unloaded); regime-conditioned certificates; the 60-minute book's new horizons beyond the one-bar certificate.
