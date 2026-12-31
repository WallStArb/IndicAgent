# Proposal: the daily book's universe and fill time, before the 442 read (2026-12-27)

**Status:** revised after the lead's opus review (adopt with changes, both pages; 2026-12-27); its cost table corrected
2026-12-28. Nothing changes: no spec, pin, launcher or ledger entry is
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

**Proposed:**

1. **Predicate: common stock and ADR only** (`security_type` CS, ADRC), applied with the members' universe filter, so S1
   factors come from the same names. No $25M floor. `security_type` is not point in time; the registration says so.
2. **Unscored names get no weight**, masked on weights only; the ridge still trains on them. A weight the statistic never
   scores is untested risk (about half of 2025 dollars on a random ranking, all instruments).
3. **Volatility floor:** `max(vol_i, p10)`, p10 computed after the mask, over scored names, each session. A floor, not an
   exclusion, so a quiet stock (a pinned merger target) cannot take a large weight. Fixed here, not tuned.
4. **Shorter memory: yes.** The preregistration's reach standard (section 4.6: 7 e-folds, a thousandth of the weight)
   puts L near 660 instead of 1,427 with all 199 members kept and no stored value changed. An earlier version of this
   page said shortening needed members dropped; that was wrong.

| Memory | L | A name trades after | Tested sessions from 2003-09 data (derived) |
|---|---|---|---|
| Declared, today | 1,427 | about 5.9 years | about 4,050 |
| Reach standard | about 660 | about 2.9 years | about 4,800, t up by about 9% |

   It halves the age tilt that part 2 creates, and E17 reruns anyway, so it adds no certification run. Against it: it is
   not built (the registry declares one memory per column), it needs its own ledger entry and determinism proof, and a
   shorter own-mean window removes more of a very persistent signal.

**Effect.**

- Members: none of the 199 is removed by rule; their cross-sectional ranks change. A dry S0 build must show coverage and
  constant columns on the new universe before anything is pinned.
- Breadth: at most 3,567 of 5,392 names, fewer after part 2 (not measured). If Sharpe scales with names to the power 0
  to 0.5, part 1 alone multiplies it by 0.81 to 1.0. Not measured.
- Factor exposure: random-rank volatility on total against residual returns is 1.25 for stocks only against 2.7 for all.
  A projection of weights off the loadings is not proposed for 442.

**Wording that keeps it blind.**

- `informed_by` lists the 1,896 counted looks and the 2026-12-16 selection read.
- This replaces the old 442. If the new certificate fails there is no fallback to the old one.
- Ledger 26c (static-size check and its ladder) is amended before any static-size verdict is read.
- STATE's "close execution is ruled only if 442 is selected" is superseded.

**What reruns.**

| Step | Hours of compute |
|---|---|
| Dry S0 build and a passed rehearsal at the final head | not separately measured |
| E17 certificate: void (new weights and target); cells use the measured volatility spread | about 47 |
| Part C, both blocks | about 21 (the 12-26 run) |
| Static-size count, synth and check | about 0.75 |
| Power record: stale; masks and study redone | not measured |
| Ridge floor recount, specs | small |

`power_refusals` (`scripts/ops/book_launch_check.py`) would pass the stale power record, since it checks the book name,
share and IC only; a check on the universe, mask and target is added. New code: the predicate
([design](2026-12-26-per-strategy-universe-design.md)), the weight mask, the floor, the reach standard, the close target.

**Total and date.** About 69 hours of compute plus the unmeasured steps, one heavy job at a time, after the 12-28 data
switch is verified. With build and review done by about 12-29 (judged), the hold-lift ask is not before about 2027-01-02,
and later if any step fails.

**Synthetic size check of the old universe (2026-12-27):** five cells of 100 runs (300 names, 4,900 sessions,
measured volatility spread; near-cash and short-bond funds accruing a bill yield; null members built as independent
series or from the names' own past returns; accrual on and off; one stocks-only control). Rejection at 0.05 is 0.01 to
0.03 and none passes 4.04, so the accruing funds do not inflate the test here. Not covered: S1 is not re-run, no
monthly distributions, no volatility clustering. The problem the proposal fixes is cost and untested weight, not size.

## Page 2: fill time (goes to the owner)

The fill time is part of the target, so it is fixed before any result can inform it.

| Rule | What it needs | Delay after the signal's close |
|---|---|---|
| Next open (today) | nothing | overnight |
| Next morning, 09:35 on | 5m bars for every name; thin below $5M | overnight plus minutes |
| Same-day close, signal at about 15:45 | all 199 features rebuilt as of 15:45 from 5m bars (held from 2003-09 for the names checked) | none |
| **Middle of the next session**, open plus 30 minutes to close minus 30 minutes | the window price table (in build: for each name and day, the mean of the window's 5-minute closes, from the raw 5-minute bars; lead rulings 2026-12-28 about 15:10 to 15:30 EST); a name-day is missing under 20% of the window's bars (13 of 66 on a full day) | one full session |
| Next session's close | a close-based target; no new data | one full session |

| Half-spread, bp, common stock and ADR names, name-weighted | Open 09:30 to 10:00 | Window 10:00 to 15:30 | Close 15:30 to 16:00 |
|---|---|---|---|
| Median | 35.5 | 11.0 | 6.7 |
| p75 | 70.8 | 21.2 | 13.2 |

Correction 2026-12-28. The first version of this table read 21.3 and p75 42.6 at the open and 6.5 and p75 13.3 at the
close. Those were the calibration file's per-bucket values averaged by the common stock and ADR name count. The
per-bucket values are medians over all security types, so fund quotes sit inside stock buckets; and for the open and
close windows the file's p25 and p75 are an assumed band, flagged `band_assumed`, each bucket's all-day ratio applied
to the window median, not a measured quantile. The table now gives the measured figures on common stock and ADR
names: the median and p75 across names, weighted by the 3,645 names in each dollar-volume bucket at the last month-end
before 2025-12-22, a mean over the same three quote days. The window column is the mid-session window of 2026-12-28.

Ledger 2026-12-19a 30-minute windows on three 2026 quote days, no stress day; not auction impact. 53% of stocks and ADRs
are under $25M a day, so ledger 26b applies: a per-name position limit in the registration, and the spread re-measured on
more days including a stressed one before promotion. The 09:35 spread is not measured separately.

**In force from 2026-12-28: the middle of the session.** Superseded 2026-12-28 by the owner's ruling in the lead
window: no fills right at the open or right at the close; the daily blend fills over the middle of the session. The rule
is written in the fill rule's ledger entry, in draft on 2026-12-28, which the lead files. The recommendation below stays
for the record.

**Recommended: fill at the next session's closing auction**, target `ln(close[T+1+h] / close[T+1])`, charged the
close-window half-spread.

- Cost per dollar traded falls about 80% (35.5 to 6.7 at the median, 70.8 to 13.2 at p75); for the mid-session
  window of 2026-12-28 about 70% (35.5 to 11.0, 70.8 to 21.2).
- The stored close matched the official auction print on every name-session of a 33-session scan, the stored open on 62%
  (mean gap 5.5 bp). That is shown on about 233 names in 2026 only.
- No new data or feature pipeline, and a full session to compute and submit.
- What it gives up: one session of the forecast. Fast members (one-day reversal and gap inputs) lose most. How much is a
  question about returns, so it is a counted test and is not run here.

Rejected: 09:35 (pays the opening spread and needs intraday bars); 15:45 signal (a large feature build for a few hours of
delay).

**What it changes.** 442's target and spec; a ledger entry and the owner's ruling, since the executable-return rule says
open to open; E17, Part C and the power record rerun as on page 1. Todo 847 and later books take the same target and redo
their cost screens. Looks: none for choosing now; comparing open against close on real returns costs one declared look per
variant, and none is run unless declared before the 442 read.

**Not verified:** close-auction cutoffs and fill quality at our size; that a session's delay leaves enough edge; 09:35
spreads; spreads in stress periods.

## Review note (2026-12-27, lead)

Reviewed by an opus subagent, `codex` and `agy`: adopt with changes on every choice. Dispositions, carried into the
build:

- Weights are ranked and centred over scored names only, after the mask.
- The floor is computed over finite, eligible, scored names, with defined behaviour when coverage is sparse.
- The power study and certification use the exact mask, floor and training behaviour; the battery carries the measured
  volatility mix; the launch check refuses a power record whose universe, mask or target differ.
- The 26b per-name position limit is in the backtest, not only live.
- Shorter memory goes in only if built with its determinism proof before E17 arms; else the declared memory stands.
- Fill time (page 2) is the owner's ruling. One real read is never used to choose between open and close.
- Not closed: security type is not point in time; cost figures rest on three 2026 quote days, not auction impact.
