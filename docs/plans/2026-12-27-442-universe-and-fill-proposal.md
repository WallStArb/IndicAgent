# Proposal: the daily book's universe and fill time, before the 442 read (2026-12-27)

**Status:** draft for the lead's opus review and ruling. Nothing changes: no spec, pin, launcher or ledger entry is
edited, no look is taken, the hold stands. Chosen on inputs and cost arithmetic only. A change of fill rule goes to the
owner. Background: [method review](../research/method-review-2026-12-27.md).

## Page 1: universe and weights

**Problem.** The traded book weights centred rank over residual volatility with no floor. At 2025-12-22, on a random
ranking, ETFs are 34% of names and 86% of dollars; near-cash and short-bond-like funds take 47%.

| Group (2025-12-22, 5,392 eligible) | Share of names | Residual daily volatility p5 / p50 / p95, % |
|---|---|---|
| Common stock and ADR | 66.2% | 0.78 / 2.06 / 6.81 |
| Other ETF | 27.2% | 0.11 / 0.33 / 2.38 |
| Short-bond-like ETF (volatility bucket) | 5.6% | 0.033 / 0.079 / 0.165 |
| Near-cash ETF | 1.1% | 0.013 / 0.029 / 0.057 |

**Proposed, three parts:**

1. **Predicate: common stock and ADR only** (`security_type` CS, ADRC), applied with the members' universe filter, so S1
   factors come from the same names. Published effects being tested are stock effects, it has no free level, and it
   removes accruing funds. ETF data is kept; this is one book's universe.
2. **Volatility floor:** each session, `max(vol_i, p10 of vol across eligible names)`. A floor, not an exclusion, so a
   quiet stock (a pinned merger target) cannot take a large weight. p10 is fixed here, not tuned.
3. **Unscored names get no weight: yes.** A weight the statistic never scores is untested risk. About half of 2025 dollars
   (all instruments, random ranking) sit in such names. The cost: a name trades only after about 1,487 sessions (5.9
   years), an age tilt. The other route, dropping the longest-memory members to shorten L, changes the member set and is
   not proposed here.

**Effect.**

- Members: none of the 199 is removed by rule; their cross-sectional ranks change. A dry S0 build must show coverage and
  constant columns on the new universe before anything is pinned.
- Breadth: at most 3,567 of 5,392 names, fewer after part 3 (not measured). If Sharpe scales with names to the power 0 to
  0.5, part 1 alone multiplies it by 0.81 to 1.0; power falls unless the funds carried no signal. Not measured.
- Factor exposure: random-rank volatility on total against residual returns is 1.25 for stocks only against 2.7 for all.
  A projection of weights off the loadings is not proposed for 442.

**What reruns:** Part C both blocks (about 35 h), the static-size check (about 45 min), the dry S0 build, the rehearsal.
New code: the predicate ([design](2026-12-26-per-strategy-universe-design.md)), the floor and the scored-names mask.
442 therefore runs after the 12-28 data switch.

**Synthetic size check:** pending (`logs/lead/442-vol-cell-1227/`).

## Page 2: fill time

The fill time is part of the target, so it has to be fixed before any result can inform it.

| Rule | Half-spread, bp, median name: above $25M / above $250M | What it needs | Delay after the signal's close |
|---|---|---|---|
| Next open (today) | 17.4 / 7.6 | nothing | overnight |
| Next morning, 09:35 on | not measured separately; inside the 09:30-10:00 figure above | 5m bars for every name; thin below $5M | overnight plus minutes |
| Same-day close, signal at about 15:45 | 3.6 / 1.8 | all 199 features rebuilt as of 15:45 from 5m bars (held from 2003-09 for the names checked) | none |
| **Next session's close** | 3.6 / 1.8 | a close-based target; no new data | one full session |

Spreads are the ledger 2026-12-19a 30-minute windows (three 2026 days), not auction impact. Todo 855 holds the auction
impact estimates, which are not much cheaper at the open for Nasdaq names.

**Recommended: fill at the next session's closing auction**, target `ln(close[T+1+h] / close[T+1])`, charged the
close-window half-spread.

- Cost per dollar traded falls about 75 to 80%.
- The stored close matched the official auction print on every name-session of a 33-session scan; the stored open matched
  on 62% (mean gap 5.5 bp). The close is the price we can trust.
- No new data or feature pipeline, and a full session to compute and submit.
- What it gives up: one session of the forecast. Fast members (one-day reversal and gap inputs) lose most; slow ones lose
  little. How much is a question about returns, so it is a counted test and is not run here.

Rejected: 09:35 (pays the opening spread and needs intraday bars); 15:45 signal (a large feature build for a few hours of
delay).

**What it changes.**

- 442: the target and its spec, so it is a new hypothesis fixed blind; a ledger entry and the owner's ruling, since the
  executable-return rule says open to open. Part C reruns anyway for page 1, so bundling adds no certification run.
- Todo 847 and later books: same target; its cost screens redo at close spreads. The slower 442 draft becomes moot as a
  cost workaround.
- Looks: none for choosing now. Comparing open against close on real returns later costs one declared look per variant.
  A variant is not run unless declared before the 442 read.

**Not verified:** close-auction cutoffs and fill quality at our size; that a session's delay leaves enough edge; 09:35
spreads; spreads in stress periods.
