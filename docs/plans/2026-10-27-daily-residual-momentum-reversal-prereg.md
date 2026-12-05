# Pre-registration: daily residual momentum and short-term reversal

> **Counted-state note (2026-12-05, owner refinement via indicagent-68, lead indicagent-45):** the runs this document described were deleted on 2026-12-03 (ledger 2026-12-03b) and count toward nothing; the owner voided the old verdicts on 2026-12-05 with the refinement that the old families are refined and refreshed on the new data with counters fresh. This document stays as the provenance base for that refresh. The pre-registration is frozen for the rebuilt corpus (ledger 2026-12-03h); its battery gap is todo 731. The text below is unedited.

**Author:** Claude (Opus 5.5, indicagent-5b research lane), 2026-10-27. Ledger families 11
(residual momentum, todo 441) and 4 (short-term reversal, todo 423), registered together as one
daily family because they share the panel, S1 target and construction, and because each must
declare its overlap with the other.
**Informed by:** todos 441 and 423; `docs/research/construction-verdict-ledger.md` families 4,
9 and 11 and the TSMOM row; `docs/plans/2026-09-25-family2-overnight-intraday-prereg.md` for
form.
**Governing rules:** unified design (`docs/plans/2026-09-26-unified-research-to-production-
design.md`) with E17 (decision statistic) and E18 (counted attempts, StepM selection) in
`docs/plans/methodology-change-ledger.md`. Build-first lifts for this family at phase 191 plan
20's 1d re-derive (owner amendment 2026-10-27).
**Status:** Frozen for the rebuilt corpus by amendment A5 (ledger 2026-12-03h, at `c6f4d1ee9`); written 2026-10-27 as a draft before any real-data number for any member. Registered after the
cross-AI review (section 8) and the build requirements (section 9). The runner's machine spec
must reproduce every value pinned here; a mismatch is a methodology change.

## 1. Hypotheses and mechanisms

**Residual momentum** (Blitz, Huij and Martens 2011, Journal of Empirical Finance, "Residual
momentum"; Gutierrez and Pirinsky 2007). A name's return over the past year, net of its factor
exposures, predicts its residual return over the following month. Total-return momentum loads
on time-varying factor exposures and crashes when factors reverse; residual momentum keeps the
firm-specific part, which the authors find roughly doubles the risk-adjusted premium and removes
most of the crash exposure. Mechanism: slow diffusion of firm-specific news (underreaction).
The most recent month is skipped, because it carries the opposite effect below.

**Short-term reversal** (Jegadeesh 1990; Lehmann 1990; Da, Liu and Schaumburg 2014, Management
Science, "A closer look at the short-term return reversal"). A name's residual return over the
past week or month reverses over the following week or month. Da, Liu and Schaumburg show the
reversal is concentrated in the residual, non-news component, consistent with liquidity
provision: the market maker who absorbs an order imbalance earns a reversal premium. Executable
open-to-open targets (CLAUDE.md, executable returns only) remove most bid-ask bounce from the
measured effect; the residual is stated in section 7.

The two pull against each other over the skipped month: a name up strongly last month is a
reversal short and, over the year, a momentum long. That is the point of testing them together
on one target (section 3, overlap).

**Not in this family** (stated so nothing here is read as a failure of them):
- Industry momentum (Moskowitz and Grinblatt 1999), todo 441's other daily branch, deferred and
  kept open there. The reason is data: industry portfolios need SCH industry labels as of each
  date, and SCH history before its 2026 records is present-day labels, which S1 rejected as
  look-ahead. (S1's statistical groups are price clusters, not industries; they absorb part of
  industry co-movement but do not make industry momentum absent from the residual.) Its family
  pins point-in-time industry portfolios and its own target (market-only or separately
  specified residuals).
- Sector-ETF lead-lag (todo 441 item 2) is intraday (5m or 15m): a later family.
- Price anchoring and slow reversal (ledger family 9): daily, overlapping in mechanism; its
  pre-registration must position against this one (section 7).

## 2. Data

- **Panel:** S0 daily snapshot, `tf: 1d`, one row per session, universe `compute_eligible_1d`
  (1,502 of 1,529 active names on 2026-10-27; the todos' 931 is stale). The universe is point in
  time on entry (a name has no row before its first bar) but not on exit: delisted names are
  absent, in S1's factor inputs as well as in positions. That is the survivorship limitation the
  owner accepted when retiring the survivorship bound (todo 514, 2026-10-09); the run reports
  position and S1 universe membership by date, and the verdict carries the disclosure. Panel span 2000-01-03
  to 2025-12-24 exclusive: about a quarter of names have daily bars from 2000, half from 2006.
- **Prices:** total-return (`panel.total_return: {suspect_yield: 0.10}`, todo 428). A daily
  target held across sessions carries every ex-dividend drop as a loss otherwise, which would
  manufacture reversal on high-yield names.
- **S1:** `vintage_1` on the members' universe of the daily panel (market, statistical group, 5
  principal components; 252-session window, 21-session refit). Members and target both read S1
  residuals.
- **Members' universe:** `daily_unseen` (build requirement B1): `compute_eligible_1d` names whose
  `instruments.created_at` is on or after 2026-09-13, minus the 13-symbol sleeve the TSMOM look
  read. On 2026-10-27 that is 1,269 of the 1,502 daily names. The excluded set is the union of
  every disclosed prior look's names (section 6): the 231 active instruments that existed on
  2026-09-13 (the screen's universe exactly, and the names the daily corpus IC looks read) and
  the sleeve (two of whose symbols, EMLC and VIXY, were created after the cutoff). The rule
  narrows the S0 panel before S1, as family 2's members universe does, so this is a data
  holdout, not only a position holdout: the excluded names' returns enter neither the members,
  the target nor S1's factors. The exact list is mandatory: if the rule cannot reproduce the
  screen's 231 names, the run refuses.
- **Scored span:** alpha rows from 2003-01-02 (`trading_start`) whose 5-session target completes
  inside the panel. The panel ends at 2025-12-24 exclusive, so the forward span is not in it at
  all; an alpha row whose exit open would fall on or after 2025-12-24 has a NaN target
  (`forward_returns` returns NaN past the panel's end), which makes the last scored alpha row
  about 2025-12-15. M1 and M2 need
  S1 loadings (252-session window, at least 126 finite) and then 252 sessions of residuals, about
  525 sessions after a name's first bar, so three years precede the scored start for names with
  bars from 2000; later-listing names enter when their own members first turn finite. The run
  reports each member's first non-NaN row and effective span per name and in total, and the S3
  memory guard refuses any output earlier than the declared memory allows. Sub-periods are
  reported, not voted: 2003-2008, 2009-2016, 2017-2025-12-23. The forward span (from `alpha.validation.oos_start`,
  2025-12-24) is never read.
- **Data quality:** the D0 labels (todo 501) are pinned in the snapshot manifest and disclosed;
  names whose daily history shortens in the 191-20 re-derive are listed from 3a's first-bar TSV
  in the run record.

## 3. Members

All members read S1 residual daily returns `e[s, i]` (close to close, known at s's close) for
sessions up to and including the signal row d, and place alpha on row d, formed at d's close;
the target enters at d+1's open, so no member reads a return inside the target's window. Sums
need at least half the window's sessions finite (the standardized member also at least 2 and a
positive sd), else NaN. Signs are applied inside each member; the construction direction is +1.

| Member | statistic for row d | sessions read | Sign | slot_history_sessions |
|---|---|---|---|---|
| M1 residual_momentum_12_1 | sum of e over d-251 .. d-21 | 231 | +1 | 252 |
| M2 residual_momentum_12_1_z | mean(e) / sd(e, ddof 1) over the same sessions as M1 (the volatility-standardized form of Blitz et al., who scale formation-period residual returns by their own residual sd) | 231 | +1 | 252 |
| R1 reversal_5 | sum of e over d-4 .. d | 5 | -1 | 5 |
| R2 reversal_21 | sum of e over d-20 .. d | 21 | -1 | 21 |
| R3 reversal_5_skip1 | sum of e over d-5 .. d-1 (one-session skip, todo 423) | 5 | -1 | 6 |

None of these is a canonical form of its paper. M2 is closest to Blitz, Huij and Martens (their
12-1 residual return over formation-period residual volatility), adapted to S1's 252-session
model in place of a 36-month three-factor regression and to a one-week target in place of a
monthly holding period; M1 is its unstandardized variant. R1-R3 are S1-residual reversal
proxies: Da, Liu and Schaumburg remove expected returns and analyst-forecast cash-flow news and
sort within industry, which S1's price clusters do not replicate. A point-in-time
within-industry reversal is a later diagnostic, outside this attempt.

Declared memory per member is `declared_memory_rows(slot_history_sessions, 1, vintage_1)`:
slot history plus S1's 252 + 21 sessions (M1, M2: 525 rows; R1: 278; R2: 294; R3: 279).

**Overlap, declared.** R2's window (the last month) is exactly the month M1 and M2 skip, so the
members are built not to share sessions. Within a book they enter the S7 combiner as separate
members with their stated signs; the combiner, not this pre-registration, weighs them. Family 9's
members (`rsi_slow`, `price_percentile_slow` and others) read the same daily prices over similar
windows; family 9 registers after this one and states its correlation with R1-R3.

## 4. Target and construction

- **Target recipe:** the panel kernel's executable return `ln(open[d+h+1] / open[d+1])` on row
  d, residualized by S1 with the forward-horizon lag (`residual_returns(..., horizon=h)` through
  the runner's `transform.s1_target(panel, h, vintage_1)`): the loadings applied at row d are fit
  only on rows whose own forward windows end before d+1, so no target-window return enters a
  loading. The S3 causality probe perturbs bars inside the target window and must leave alpha and
  the loadings in force at d unchanged.
- **One spec, h = 5:** `daily_residual_h5`. Five member evidence runs, each a counted attempt
  that joins the vintage-1 StepM universe (E18); nothing else is charged by this registration.
- **E17 on a multi-session target (methodology-change-ledger E17 amendment 2026-10-27).** E17's
  L, the window fbar_L excludes, was each signal's memory in sessions, which keeps fbar_L clear
  of the signal's inputs only when the target ends inside its entry session (every target
  before this family). A daily target at row r runs open[r+1] .. open[r+1+h], so L is now the
  memory plus h (`timing.e17_memory`; the last session is the overnight move into the exit
  session); with L equal to the memory, the B2 battery's 5-session reversal member had mean H0 t
  +0.55 and rejected 15% at 0.05 (60 simulations), and with the amended L, on a battery panel
  with overnight gaps, its mean t is about 0. Intraday L is unchanged, so no recorded run moves.
- **HAC lag at h = 5, open.** A 5-session target overlaps the next 4 rows', and the Bartlett
  weights of E17's Newey-West lag (floor(4 (n/100)^(2/9)), about 9 at n 5,800) do not fully
  cover that overlap: in the same 60 simulations the reversal members' H0 t had sd 1.07 to 1.14
  and rejected about 8% at 0.05. B2 must hold at full size (1,000 simulations per cell); if it
  does not, the run waits for a second E17 amendment tying the HAC lag to the horizon, the same
  one h = 21 needs.
- **Not run: h = 21**, the canonical momentum holding period. Its targets overlap for 20
  sessions, more than the Newey-West lag, so E17 as adopted would overstate its t. It waits for
  a methodology-change-ledger amendment that ties the HAC lag to the horizon (lag at least h - 1)
  and a battery cell at h = 21; it is then a new spec and its own counted attempts.
- **No book here, and no promotion from this registration.** It creates five member evidence
  attempts only. A book that combines these members (with family 9 or others) is its own
  registration: it pins the combiner, standardization, missing-member rule, construction,
  horizon rule and book memory (member memory plus the combiner's training reach).
- **Construction:** R1 rank-vol-neutral (direction +1, coverage floor 20, trailing residual vol
  over 60 sessions with at least half finite). Daily rebalancing of an h-session target overlaps
  positions; the E17 statistic's HAC lag covers the overlap.
- **Costs:** disclosed, never in the statistic: 1-5 bps per side as family 2; reversal at h = 5
  turns over most, and its promotion needs positive net expectation (E18).

## 5. Evidence and the test

E17: one-sided HAC t on the per-session D_s series of each member's R1 book, memory per member
as declared above; the static-size precondition must pass at the measured static sizes of the
daily panel before any real-data run (build requirement B2). The shift null is reported as a
diagnostic. Each member run writes its D_s series through S6 and joins the vintage-1 StepM
selection universe (E18); no member has a bar of its own. A book combining these members with
other families is a separate attempt.

## 6. Disclosed prior looks at this data

- **2026-09-13 screen** (`ctf_momentum`, which at 1d is a 14-period RSI, against the 2-session
  forward return, as a per-symbol time-series IC): pooled IC -0.0261, single names -0.0280, ETFs
  -0.0239, on the 231 then-active symbols (128 single names, 103 ETFs) over their full history.
  That is a reversal hint seen in-sample. Its names are excluded from the
  members' universe (B1); its window cannot be excluded (it covered the full history), so the
  hint is disclosed as having shaped R1-R3's existence, not their parameters, which are the
  literature's (one week, one month, one-session skip).
- **TSMOM on the 13-symbol sleeve** (FAIL 2026-09-24, p 0.22, positive in 3 of 3 sub-periods):
  time-series momentum of total returns on ETFs, a different signal on different names. M1 and M2
  are the ledger's named reopen of that failure as cross-sectional residual momentum.
- **Daily corpus IC looks** (ledger family 9 and section 5): the feature corpus's IC term
  structure for slow daily price features (`rsi_slow`, `price_percentile_slow`, `stoch_k_slow`,
  `dist_from_high_slow` and others) was read on raw, not residual, forward returns on the
  intraday-scope names, and found predictability not decayed by the longest horizon measured.
  These are price-anchoring and oscillator features, not residual returns, and they shaped the
  family 9 and family 4 boundary; R1-R3's existence and parameters come from the literature, not
  from those results, and the 231 names they were read on are outside the members' universe.
- Families 1 and 2 ran on 15m data of the intraday-scope names; nothing daily-residual was
  measured.
- The forward span has not been read for any daily-residual quantity.

## 7. Known risks, stated before the run

- **Bid-ask bounce residual:** open-to-open targets remove the close-quote bounce; the opening
  auction's own spread is not removed. R3 (one-session skip) is the stated control: a reversal
  that lives only in R1, not R3, is mostly microstructure.
- **Survivorship:** the universe is today's active names (the owner retired the survivorship
  bound 2026-10-09, todo 514). It inflates reversal on losers most; disclosed, with the D0
  labels.
- **Power at h = 5 for slow members:** M1 and M2 change slowly, so their weekly books carry
  few independent bets a year; B3 states each member's minimum detectable IC before the run, and
  a member below the bar still runs, is counted and discloses its power.
- **Dividends:** price-only daily data would manufacture reversal at ex-dates; the total-return
  panel removes it, and the family 9 guard test shows the mechanism.
- **Delisting returns:** names that delisted are mostly absent; the sensitivity requested in
  todo 441 is reported from the D0 labels where a delisting date is known.

## 8. Review record

Round 1 (2026-10-27, Codex gpt-5.6-terra, read-only; AGY was out of quota until about
2026-11-03): 5 HIGH, 4 MEDIUM, 1 LOW, verdict "register after fixes". Taken:
- HIGH, h = 21 overlap exceeds E17's Newey-West lag: h = 21 removed until an E17 horizon-lag
  amendment; h = 5 kept with an overlapping-target battery cell (sections 4, 9).
- HIGH, power check underspecified: B3 now pins generator, persistence, IC grid, R and the
  statistic, as a disclosure.
- HIGH, the seen-name fallback: removed; the exact 231 names come from `created_at`, and the run
  refuses if the rule cannot reproduce them; the position-versus-data holdout is stated.
- HIGH, target residualization not pinned: section 4's target recipe and its S3 probe.
- HIGH, universe not point in time on exit: stated as the owner-accepted survivorship limit,
  reported by date (section 2).
- MEDIUM: industry momentum's deferral reason corrected; attempt count enumerated (five) and
  books moved to their own registration; scored start moved to 2003 with per-member spans;
  daily corpus IC looks disclosed. LOW: canonical forms versus variants labelled, M2's formula
  written out.
Round 2 (2026-10-27, Codex): 2 HIGH, 5 MEDIUM, 1 LOW, verdict "register after fixes". Taken:
- HIGH, scored end: stated in target terms (the panel ends before the forward span; late alpha
  rows have NaN targets).
- MEDIUM: literature labels corrected (no member is canonical); no-promotion stated; the seen
  set is now the union of every disclosed look's names, the sleeve included (EMLC and VIXY were
  not excluded by the cutoff alone), and S1 is fit on the members' universe, so the holdout is a
  data holdout; B2 enumerates the five members at their own memories with the spec's
  construction; B3 at 1,000 replicates.
- HIGH, construction vol in E17 memory: not taken as a memory change. E17 as adopted takes L
  from the signal, and the family 1 and 2 batteries held with R1's trailing vol in the loop; B2
  runs the 60-session vol exactly as the spec does, so if vol in the weights biases D_s the
  battery fails and the run waits.
Found while building B2, outside the review: E17's L did not cover a multi-session target
(amended, section 4), and the HAC lag at h = 5 is open (section 4).

## 9. Build requirements before the first real-data run

- **B1** `members_universe: daily_unseen` in S0: `compute_eligible_1d` names with
  `instruments.created_at >= 2026-09-13`. The screen (`scripts/analysis/tsmom_per_symbol_ic_
  screen.py` at 9adf3f2d4) ran on the 231 symbols then active, all of them instruments created
  before that date; on 2026-10-27, 231 active and 253 total instruments predate it, so the rule
  excludes the screen's names exactly (and 22 inactive ones it never saw). The list and its hash
  are pinned in the snapshot manifest, as `us_session_equity` is.
- **B2** an E17 H0 battery module for this family (`null_battery_daily_residual`) scoring each
  of the five members at its own amended memory through the spec's construction (R1, 60-session
  trailing vol) on the h = 5 overlapping target, plus their equal-weight book, in gaussian,
  static-mean, late-listing, hostile and S1 cells, with size holding at 0.05, 0.01 and 0.00167
  over 1,000 simulations per cell; and the static-size precondition passing on the real
  1,269-name panel.
- **B3** synthetic power, disclosed before the run, not a gate (member runs have no power bar
  under E18). Generator: the residual-space synthetic (`synthetic.py`) on the real daily panel's
  availability mask, plant persistence AR(1) phi 0.0 (reversal, turns over in days, todo 423) and
  0.98 (momentum), planted rank IC 0.005, 0.01 and 0.02, R = 1,000 replicates per cell, each
  scored by the real E17 statistic through R1 at h = 5 with each member's declared memory and
  the production HAC lag. Reported: power at one-sided 0.05 and each member's minimum detectable
  IC at 80% power.
- **B4** phase 191 plan 20's 1d re-derive has landed (3a's notice); its first-bar TSV is
  attached to the run record.
- **B5** the spec `research/specs/daily_residual_h5.yaml` reproduces every value above and is
  added to the pinned spec-hash test before its first run.

## 10. Amendments before the first real-data number

**2026-10-29, panel start.** Section 2 pins the panel at 2000-01-03 and the scored span from
2003-01-02. The snapshot builder cannot build a daily panel before 2005: `get_market_calendar`
covers 2005-01-01 onward (`_PMC_RANGE_START` in `src/core/market_calendar.py`, in the 186-26
fingerprinted closure, so not edited between stages), and `build_grid` rejects bars on days the
calendar does not know (the first attempt failed on 1,256 dates from 2000-01-03). No real-data
number for any member exists, so this is a registration correction, not a response to a result:
the panel starts 2005-01-03, the scored span 2007-03-01 (the first row with M1 and M2's 525-session
memory for a name listed at the panel start) through 2025-12-23, and the sub-periods are 2007-03-01
to 2011-12-31, 2012 to 2018 and 2019 to 2025-12-23 (the first holds the 2008 crisis). Everything
else in sections 1 to 9 stands. Extending the calendar to 2000 is todo 564's rebuild batch; a later
spec on the longer panel would be a new spec with its own counted attempts.

**DRAFT amendments A1 and A2, 2026-11-15 (not adopted; recorded before any real-data number).** Full rationale and the sixth member's definition are in `docs/plans/2026-11-15-published-prior-top3-prereg-drafts.md` (H-A). They take effect only when the owner adopts them; until then sections 1 to 9 and the 2026-10-29 amendment stand.
- **A1, universe.** Section 2's members universe (`daily_unseen` on `compute_eligible_1d`, 1,269 names) is replaced by the stage 2 membership: primary panel `universe_membership` and core panel `universe_membership_core` (names that are members at 90 percent or more of the month-ends), each member a counted series on each panel. The B1 seen-name list (the screen's 231 names and the TSMOM sleeve) stays as a pinned exclusion from both panels, through the exclusion-list feature B-U. S1 vintage 1 is regenerated on the membership panel. Section 2's survivorship paragraph no longer applies: the membership is point in time on exit. Sections 3 to 5 and the span are unchanged. Attempts become five members times two panels (10).
- **A2, sixth member.** Add M3 `residual_momentum_12_1_continuity` (M1 times the centered cross-sectional rank of continuity, defined in the drafts doc, H-A), sign +1, slot history 252, declared memory 525. Attempts become six members times two panels (12). B2 reruns with M3 and the equal-weight book at full size; B3 states M3's minimum detectable IC; `daily_residual_h5.yaml` gains the member and is re-added to the pinned spec-hash test. M3's overlap with M1 is declared: its series is highly correlated with M1's and StepM's joint draw prices that. Machine form staged 2026-11-18, taking effect when the lead records the adoption in the ledger (owner delegated the adoption to the lead 2026-11-18): `research/specs/daily_residual_h5.yaml` (primary panel) and `daily_residual_h5_core.yaml` (core panel); the kernel is `families/daily_residual.residual_momentum_continuity`. Its continuity rank is taken over every name with a finite ID on row d, including a name whose residual is NaN on d or that is not a member that day; those are masked afterwards. The null battery lists M3 with the spec. Size gate record (2026-11-18): the first full battery block (seed-base 0, 1,000 simulations per cell) had two exceedances at the deepest level in `daily_static_means` (reversal_5 and reversal_5_skip1, 6 against a bound of 5), identical on the pre-amendment code at the same seeds; the pooled replication on a second seed block (seed-base 1,000,000) also failed under the per-test 0.99 bound; the E17 amendment of 2026-11-18 made the gate family-wise and the whole battery reruns once on fresh seed base 2,000,000 (todo 636), all blocks retained. Todo 636 holds the declaration, recorded before the second block launched.
- **A3, 2026-11-18 (adopted through the lead, owner veto reserved).** `reversal_5` and `reversal_5_skip1` (R1 at w = 5 and R3) are dropped from the family: their null battery size excess is small and real. The family is M1, M2, M3 and `reversal_21`, with the equal-weight book; attempts become four members times two panels, 8. Ledger: "Amendment A3 to the daily residual family"; todos 636 and 638.
- **A4, 2026-11-21 (adopted through the lead, owner veto reserved).** M3 (`residual_momentum_12_1_continuity`, A2) is dropped for battery size excess: `daily_s1_hostile` at alpha 0.05 exceeded its bound in three independent blocks and the pooled replication on seed bases 5,000,000 and 6,000,000 failed there (240 > 233). The family is M1, M2 and `reversal_21` with the equal-weight book of those three; attempts become three members times two panels, 6. The book of three needs its own pooled replication (seed bases 7,000,000 and 8,000,000). Ledger: "2026-11-21c"; todo 636.

## 11. Audit against main and draft amendment A5, 2026-12-03 (DRAFT, not frozen; nothing here is adopted until the lead rules)

Written by indicagent-61 for lead e2 after the 2026-12-03 reset (ledger 2026-12-03b), before the first 1d IC sweep's answer exists, and revised once after an independent review (11.4). Sections 1 to 10 stand verbatim as history; where this section and an earlier one disagree, this section is the proposal.

**Blindness, disclosed.** The author drafted 11.1 to 11.3 without reading any research result (`research_run`, `research_run_series`, `feature_ic_scores`, sweep logs, the body of ledger 2026-11-22c). The independent reviewer then reported two pre-reset results it had met in governing text: ledger 2026-11-28b quotes the voided 2026-11-25b selection (`reversal_21` on the primary panel at t 3.46), and commit cc2e3c704's message says that selection picked `reversal_21` on both panels. The author therefore read the old verdict before folding the review in. The decisions this revision changed (A5.3, A5.4, A5.5 and A5.6) were all raised by the review on point-in-time, coverage, sign and cost grounds, and none drops, adds or re-weights a member or moves a parameter. The lead rules on whether that is enough (Q5).

### 11.1 Findings (main at 2026-12-03)

1. **A reopened idea, not a new one.** The three members ran as counted attempts on the pre-reset corpus (ledger 2026-11-22b and 2026-11-22c, both panels, 2005-01-03 to 2025-12-24). Ledger 2026-12-03b voids them as evidence and restarts the count on the rebuilt corpus, and it requires a reopened family to name its old verdict. The rebuilt corpus revises the bars (Massive from 2003-09-10, rule d2-v6) but not the markets or the years, so the in-sample run is a replication on revised data. The family's independent test is its forward-span confirmation. Under E18 (ledger, "Forward span per book"), a book with `ctf_momentum`-like members (the 1d RSI, which is reversal-like, as `reversal_21` is) confirms only on data after the book's freeze date and never before 2026-08-08. A power-dated test date more than 3 years out refuses promotion.
2. **Universe.** `universe_membership` (stage 2) runs from 2003-12-31 (its first non-empty month-end; the build ledger starts 2003-09-30 with three empty months) to 2026-10-30, over 12,857 names. 6,086 of them leave membership before 2025-11-28, and membership exit is not delisting. The seen-name holdout (`universe_exclusion: seen_names`) still reproduces its pinned hash (255 names, checked read-only 2026-12-03). Section 2's pre-A1 universe and survivorship text are superseded.
3. **The core panel looks ahead.** `universe_membership_core` (A1) keeps names that are members at 90 percent or more of every built month-end inside the span (`core_symbols`). Selection on survival to 2025 is not point in time (invariant `point_in_time`).
4. **The target kernel is current.** It is `panel.forward_returns` open to open, residualized by S1 with the forward-horizon lag (section 4).
5. **The total-return NaN rule is a measured survivorship filter.** Outside known dividend coverage, prices are NaN (`dividends.py`), so those name-sessions drop out. Ledger 2026-11-21d measured this on `daily_residual_h5` itself:
   - 59.7 percent of member cells are covered.
   - 4,738 dead members have no coverage at all.
   - A Massive claim ends 0.75 payment intervals after a name's last ex-date, so a name that cuts its dividend leaves the panel before its terminal decline.
   - Dead non-payers are under-represented. The primary panel is therefore survivor-tilted in the same direction as the core panel, though less.
6. **E17 at h = 5, and the StepM attestation.**
   - The runner passes `overlap_sessions = h - 1` on a daily series (`runner.py:1701`, the flat-top kernel of todo 547's decision).
   - The family's pooled battery pass (`research/battery_passes/daily_residual_2026-11-21.json`, seed bases 7,000,000 and 8,000,000, no failures) binds both specs at today's code (`battery_pass.require`, checked 2026-12-03).
   - The battery input hash does not cover the panel dates, the universe, `total_return` or `trading_start`. A change to any of them keeps the pass bound, but the pass then attests nothing about them.
   - The battery is 100 synthetic names by 2,000 sessions and does not simulate missing data correlated with exit (finding 5).
   - Todo 547's hold (S1 refit on the rebuilt table, then a fresh declared battery) applies again once a read is counted. The S1 is fit at run time from the rebuilt panel, so the refit is automatic. Whether the 7M and 8M blocks, run before the rebuild, satisfy the "fresh battery" half is open (Q6).
   - StepM studentizes the stored D_s. A daily e17 attempt stores no influence series (only `PersistentTimingResult` does), so 547's cause-2 fix reaches the E17 statistic but not selection.
   - The block-126 StepM attestation (todo 698) does not exist yet. The only record on main is block 20 (2026-11-23), and ledger 2026-11-28c attests the plain daily family in `daily_gaussian` only. Selection of these attempts is pending that battery.
7. **Look count.** At least three attempts are charged, one per member on the primary panel (six if the core panel stays counted). Failed or killed attempt rows are charged as before (2026-11-22b). Each attempt joins vintage_1's StepM universe beside the sweep's 1,888. There is no double count: a correlated sweep column is a separate attempt whose correlation StepM's joint resampling prices. The equal-weight book is its own registration. The size certification had a synthetic retry history: seed blocks 0 to 8,000,000, with five-member, four-member and three-member families, and members dropped in A3 and A4 after battery failures. That is forking in the certification, not a real-data look, and is disclosed with the run.
8. **Costs.** Members cannot promote, and the spec's 1 to 5 bp per side is a diagnostic. The measured execution facts are 2026 facts: zero commission, and a median half-spread of 1.5 to 1.9 bp midday on the liquid names and 3.6 to 4.9 bp on the rest (3.9 and 9.5 bp at 10:00). The open-auction cost has not been measured.
9. **Delisting returns are dropped, in effect at the lagged mean.** A held cell whose target is NaN contributes 0 to D_s (`timing.py`: `w * (r - fbar)` only where the target is finite), which equals imputing the cell's target as `fbar_L`. Any other imputation x enters as `w * (x - fbar_L)` on the S1-residual log scale. `listing_end` records 9 names (4 acquired, 4 merged, 1 taken private, 0 delisted). `AttemptSeries` stores D_s only, not weights or positions.
10. **Panel span.** The calendar starts 2000-01-01 (`_PMC_RANGE_START`), which lifts the 2026-10-29 reason for 2005. The binding limits are the membership's first non-empty month-end (2003-12-31) and canonical 1d from Massive (2003-09-10).
11. **Stale requirements.** B1 is superseded by A1. B4 (phase 191's re-derive) is superseded by the pinned rebuilt corpus. The D0 labels are superseded by the pinned run's data gate (materiality rule, owner 2026-11-20) and the todo 512 exclusions.

### 11.2 Draft amendment A5 (proposed; effective only on the lead's ruling and a ledger entry carrying the spec hash, before any real-data number on the rebuilt corpus)

- **A5.1 Provenance and confirmation.**
  - The registration names the old verdict: the voided 2026-11-25b selection read, ledger 2026-11-28b, cited as reported in the blindness note above.
  - It states that the in-sample run is a replication on revised data.
  - Its confirmation span starts at the book's freeze date and never before 2026-08-08 (E18). The registration states the power-dated test date, and a date more than 3 years out means the family does not run (Q4).
- **A5.2 Panel span.**
  - `panel.start` is the first session after the membership's first non-empty month-end, 2004-01-02, a data-availability rule fixed before any result. `end_exclusive` stays `alpha.validation.oos_start` (2025-12-24).
  - `scoring.trading_start` is computed in the freeze commit from the calendar: the first session with 525 sessions of history from 2004-01-02. It is pinned there, not taken from a run's guard.
  - The sub-periods' breakpoints are unchanged: [trading_start, 2011-12-31], [2012-01-01, 2018-12-31], [2019-01-01, 2025-12-23]. They are reported, not voted.
- **A5.3 Core panel.** The core panel does not run in this registration. A series selected on survival is not run as a diagnostic either, because every real-data backtest is counted. A point-in-time core (members at 90 percent of the trailing 36 month-ends as of each date) is later work with its own attempts and battery binding. The ruling rests on point-in-time grounds only (Q1).
- **A5.4 Dividend coverage, before the freeze.**
  - Option (a), a coverage rule. A Massive-queried ticker span that lists no dividend event is a known zero: the name was queried and is a non-payer. The rule is validated against Yahoo on live non-payers, recorded as a dated amendment of the 2026-11-21d rule, and its code lands and is reviewed before the freeze.
  - Option (b), if (a) is not adopted: the primary panel is labelled survivor-conditioned in the verdict, beside the core panel's reason for removal.
  - Either way, a return-free count on the rebuilt corpus (member cells covered, by year and by whether the name ends before the forward span) is reported with the run (Q2).
- **A5.5 Delisting and missing-target sensitivity (a diagnostic, not counted; build requirement B7).**
  - An offline script replays the R1 weights from the run's snapshot hash and spec. Positions are not stored, so the replay is the only source.
  - It classifies every held cell with a NaN target by cause: the bar series ends (with the `listing_end` reason where one exists), a coverage end (finding 5), a suspect-yield split, or a gap.
  - It recomputes the D_s mean with each imputed log residual x entering as `w * (x - fbar_L)`. Ends without a reason are imputed by condition before the end: ln(0.70) for NYSE and AMEX, ln(0.45) for Nasdaq (Shumway 1997; Shumway and Warther 1999), applied only if the price before the end was under $5 or the trailing 12-month return was in the bottom decile. ETFs get 0. Recorded acquired, merged and taken-private ends get 0 to +20 percent as a bracket.
  - The floor is ln(0.01), never ln 0.
  - It is reported in both directions beside the verdict and never enters the statistic. The script is outside every closure and is reviewed before the run reads.
- **A5.6 Costs for the book registration (E18; these members cannot promote).** The book that would reuse them pins, before any result:
  - per name and date, a half-spread from daily bars (Abdi and Ranaldo 2017, or Corwin and Schultz 2012), calibrated to the measured 2026 Alpaca levels;
  - the open-auction cost measured on the first five minutes of the 5m tier before the book registers, not asserted;
  - SEC and FINRA fees on sells; commission 0, with $0.0035 per share as the sensitivity;
  - a borrow schedule for shorts: general collateral plus a hard-to-borrow tier, by price and size;
  - the cost of hedging the S1 factor exposure;
  - turnover from the realized weights at the true capital scale. D_s carries the full weight on every row, which is five times one tranche's capital, so net trade per session is (1/5) times the sum of |w_d - w_(d-5)|.
  - Net expectation is computed on the traded book's returns, not on D_s. Promotion needs a positive lower quantile of net expectation (E18).
- **A5.7 Freeze.** The freeze is the push to origin of the spec and this section, plus a ledger entry carrying the spec hash. It precedes any read of sweep output: ic_measure or recorder logs, `feature_ic_scores`, recorded sweep series or the `select_books` report. If the sweep answer is read first, the family takes the forward-only route of Q4 and no in-sample run. The sweep's correlated columns are disclosed as a concurrent look unread at the freeze.
- **A5.8 Housekeeping.** Section 2's pre-A1 text, B1 and B4 are marked superseded. The spec header carries the new hash, the spec re-enters the pinned spec-hash test (B5), and `battery_pass.require` passes at the frozen commit.

### 11.3 Questions for the lead (or owner)

- Q1. A5.3: drop the core panel from this registration (recommended), or build the point-in-time core first?
- Q2. A5.4: adopt the known-zero coverage rule (a) before the freeze, or label the primary panel survivor-conditioned (b)?
- Q3. Do member attempts charge `alpha.research.budget_m` after the reset, and does the sweep's 1,888 charge it? Ledger 2026-12-03b sets the count to 0 but does not say how sweep attempts are charged against M.
- Q4. Given the replication's weak in-sample information and the E18 confirmation rule, run the in-sample replication and then confirm forward, or skip to a forward-only registration once the span after 2026-08-08 and the freeze is long enough (A5.1, A5.7)?
- Q5. The author read the old verdict while folding the review (blindness note). Does this revision stand, or does another session that has not read it redo 11.2?
- Q6. Do the 7M and 8M battery blocks satisfy 547's "fresh battery on the fresh vintage", or does the family need a new declared block on the rebuilt panel's availability? The pass hash does not see the panel.

### 11.4 Review record

Round 1, 2026-12-03, an independent Claude reviewer subagent; Codex and AGY are not installed on this host. It was read-only and told not to read results. Verdict: "needs another round", with 4 HIGH, 3 MEDIUM and 3 LOW findings. All taken into 11.1 and 11.2:
- HIGH, coverage is a measured survivorship filter: findings 5 and A5.4.
- HIGH, the forward span is unqualified: findings 1 and A5.1.
- HIGH, the delisting imputation is mis-specified (NaN contributes 0, which is `fbar_L`, not a zero return; the ln 0 floor; Shumway applied by venue and condition; no stored positions): findings 9 and A5.5.
- HIGH, costs: per-date spreads, an unmeasured auction cost, borrow, the hedge, the tranche scale, and the lower quantile on the traded book (A5.6).
- MEDIUM, a diagnostic core series is still counted: A5.3.
- MEDIUM, the 547 hold, influence not stored for daily attempts, and the attestation still pending: finding 6.
- MEDIUM, a freeze keyed to the push plus the ledger, before any sweep read, `trading_start` computed at the freeze, and a pinned fallback: A5.7 and A5.2.
- LOW, "first non-empty" month-end, "at least" attempts and the synthetic battery retry history: findings 2 and 7.
- LOW: the battery code key does not hash the runner's `overlap_sessions` call site, and the battery does not simulate exit-correlated missing data (finding 6). Not fixed here; it is a battery-binding gap for the lead to file.
- The reviewer reported its accidental exposure to the voided 2026-11-25b result; see the blindness note.

### 11.5 Lead rulings 2026-12-03 and the Q2 validation rule (written before the count is run)

Lead e2 ruled on 2026-12-03:
- Q1: the core panel is dropped (A5.3). No core build.
- Q2: option (a), with (b) declared as the fallback. A Massive dividend capture that returned no event for a name is a vendor answer, not a fill, under the raw capture rule. It is validated before the freeze by the rule below. If the rule passes, the known-zero rule applies. If it fails, the primary panel is labelled survivor-conditioned and a price-only arm of the same spec runs as the declared sensitivity. Either way the 2026-11-21d coverage numbers are disclosed.
- Q3: both charge `alpha.research.budget_m`. Ledger 2026-12-03b restarts the count at 0, and every look on vintage_1 after it charges M: the sweep's 1,888 first, then each member attempt.
- Q4: the in-sample replication runs as a counted look, disclosed as a replication of an exposed hypothesis on revised data. It cannot promote, but it can kill: a replication with the wrong sign ends the family. Promotion rests only on forward confirmation from the freeze date, never before 2026-08-08 for the reversal member (A5.1).
- Q5: the revision stands. The exposure is disclosed, and no member, parameter or weight moved.
- Q6: the fresh battery is the block-126 StepM run on the new vintage. Whether it covers this family's cells is checked in 11.6.
- A5.7 is accepted. The todo 709 parser (`tools/ic_build_share.py`) reads timing lines only, never an IC value, so it is not a read of sweep output.

**Q2 validation rule, fixed before the query runs.** The query is read-only and uses no returns.
- Population: names with a Yahoo coverage row in `dividend_event_coverage` (source `yahoo`) and at least one Massive ticker span in `ticker_event_current`.
- Name-years: calendar years 2004 to 2025 that lie wholly inside the union of the name's Massive ticker spans (valid_to open counts as 2026-11-09) and wholly inside its Yahoo coverage interval.
- A name-year is "Massive no-event" when `dividend_events` holds no Massive row for the name with an ex-date in that year.
- It "agrees" when `dividend_events` also holds no Yahoo row for it in that year.
- Pass, when both hold:
  1. agreeing name-years / Massive no-event name-years is at least 0.99;
  2. no disagreeing name-year is a recurring payer (two or more Yahoo ex-dates in the year) or split-shaped (a Yahoo event with amount / prev_close above 0.10, the `suspect_yield`).
- Otherwise it fails, and fallback (b) applies. The counts, the share and every disagreeing name-year with its class are recorded in 11.6.
- The comparison is between vendors on years both claim to cover. It cannot see a dividend both vendors missed, so the residual of 2026-11-21d's phase A (0.099 percent silent misses on live names) stays disclosed.

### 11.6 Q2 validation result and the Q6 battery check (2026-12-03, read-only, no returns)

**Q2: FAIL, so fallback (b) applies.** The query ran on 2026-12-03 under the rule of 11.5 (pushed first, 49ae1337e).
- Population: 22,796 name-years over 1,469 names.
- Massive no-event name-years: 7,423 over 845 names. Yahoo also has no event in 6,836 of them, a share of 0.92092, below the 0.99 bound.
- Of the 587 disagreeing name-years, 460 are recurring payers (two or more Yahoo ex-dates in the year) and 8 are split-shaped (a Yahoo yield above 0.10).
- The disagreements concentrate in two places: bond and index ETFs in 2004 to 2006 (DIA, NAD, LQD, TLT, AGG, IEF, SHY, TIP, FXE, with 8 to 13 monthly payments a year), and regular payers in single years (for example PSA 2022, CG 2013 to 2019, KKR 2012 to 2015, LUMN 2011 to 2019, SBGI 2007 to 2012).
- So a Massive no-event year is not evidence of no dividend, and the known-zero rule (a) is not adopted.
- The primary panel `daily_residual_h5` is labelled survivor-conditioned in the verdict: total-return cells exist only where dividends are known, and dead non-payers are under-represented (2026-11-21d: 59.7 percent of member cells covered, 4,738 dead members with no coverage).
- The declared sensitivity is `daily_residual_h5_price_only.yaml`: the same spec with price-only targets, which keeps those names. It is three counted attempts that charge M (Q3). It cannot promote: price-only targets carry ex-date drops that manufacture reversal.
- The query and its output are `docs/research/2026-12-03-q2-dividend-known-zero.sql` and `.txt` (the output lists the first 60 disagreements).

**Q6: the block-126 run covers the gaussian cell only.**
- The 698 battery (`null_battery_stepm`, settings of 2026-11-28b and 2026-11-28c) simulates this family's four arms (the three members and `book_equal`) at every 1d horizon (1, 5, 21, 63), overlapping as `panel.forward_returns` does, inside every plain StepM cell. So StepM's selection over these overlapping long-memory arms is attested at block 126, but only in `daily_gaussian`.
- It does not simulate the family's other gating cells at the StepM level: `daily_static_means`, `daily_late_listings`, `daily_hostile`, `daily_hostile_no_static` and `daily_s1_hostile`. The last is the cell where 547's S1-drift pattern lived. The persistent mixture (`null_battery_persistent_h5_stepm`) is for stored-feature persistent members, not these residual-return members, so it does not close the gap.
- Cost of the gap. Estimated from one simulation of each cell at 4,000 sessions and h = 5, single thread, on a busy host:
  - simulation time is 0.8 s for each cell except `daily_s1_hostile`, which takes 10.9 s;
  - 698's measured 233 core-seconds per simulation index over 20 cells is about 11.7 s per cell-simulation;
  - one extra `daily_s1_hostile` StepM cell at the four horizons is about (4 x 10.9 + 8.5) s x 1,000 simulations, about 14.5 core-hours, or about 3.6 h at 4 workers;
  - all five gating cells are about 31 core-hours, or about 8 h at 4 workers;
  - adding them is a change under `src/intelligence/research` (a new cell set for the StepM driver), so `repro_frozen` and a review apply.
- Per the lead's Q6 ruling, the family's selection waits for that run at block 126 after the 1d battery. The freeze does not wait: a freeze is not a run.

### 11.7 Freeze (proposed; effective when the lead pushes it with the ledger entry)

The registration freezes these files at the commit that carries this section, before any read of 1d sweep output (A5.7):
- `research/specs/daily_residual_h5.yaml`, spec hash d749707d9b67176d2b0a77b12dcee18ca62e958780e9bbbfef5be60d04157705 (primary, survivor-conditioned);
- `research/specs/daily_residual_h5_price_only.yaml`, spec hash 03517286eb34db528c5816f95db8f9f2e1ac662924b63bd4a878bbd8b1471492 (the declared sensitivity).

`daily_residual_h5_core.yaml` is not registered (A5.3); its header says so. `battery_pass.require` returns `record` for both registered specs at the frozen commit. The counted attempts are six: three members on each spec. Each charges `alpha.research.budget_m` after the sweep's 1,888.
- The run waits for:
  - the block-126 StepM attestation including the cells of 11.6;
  - B7, the offline delisting and missing-target replay script, reviewed before the run reads.
- The verdict carries:
  - the replication disclosure (A5.1);
  - the survivor-conditioned label and the price-only sensitivity;
  - the 2026-11-21d coverage numbers;
  - the B7 sensitivity;
  - the forward confirmation rule (from the freeze date, never before 2026-08-08).
