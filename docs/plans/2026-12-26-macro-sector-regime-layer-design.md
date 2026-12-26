# Macro and sector regime layer: design

**Status:** proposed 2026-12-26, head-quant review round 1 applied, nothing built. Owning todo: [858](../../.planning/todos/pending/858-macro-and-sector-regime-layer.md).
No return, IC or book result was read and no look taken. `market_regimes` counts below stop before `oos_start` (2025-12-24), except its last-row dates; `macro_features` counts and dates are all after it (disclosed in ledger 2026-12-26d).

Owner 2026-12-26, relayed: "we will need to refactor/refine/iterate/improve macro and sectorvregime lable vector/layer with opus and head quant before we rebuild".

**In short:** seven macro states and one sector state (measured for 11 sectors). The only sector member is **one** declared member, the sum over sectors of a name's loading times that sector's state. It is one look, not 11.

What it holds: the next rebuild of `feature_vectors`, the intraday rerun (todo 584) included. It does not hold the feed switch (todo 650) or the daily blend (todo 442), which keeps its declared features.

## What exists

- `market_regimes`: 5.2 million rows, four groups (equity, rates, fx, commodity) at 5m, 15m, 1h and 1d. Last rows are 2026-08-10 to 08-14. No sector or theme state is stored, as the chief observed.
- The writer, `services/cross_sectional_regime_model.py` (1,034 lines), has no timer. The nightly regime auditor checks the per-symbol labels, not this table.
- No research code reads the table. The readers are a dashboard freshness route, a vocabulary check and a summary card. The per-regime disclosure that unified design 5.2 requires on every book is not wired, so the daily blend, the first book, would run without it unless 5.2 is amended first.
- `feature_vectors` also stores market-wide columns (`vix_z`, `flight_quality`, `yield_slope_z` and others) and per-symbol HMM states. A market-wide column is the same for every name on a day, so it cannot rank names.
- `economic_series_observation` holds rates and spreads with a measured availability time. Its timer is disabled; the last rows are mid-December.
- `instrument_classification` has 1,551 rows, all starting 2026-09-25 or later. `sector_pit` correctly refuses any earlier session.
- `instrument_tags` holds measured sensitivities for 261 names, overwritten in place on each run, so past values are gone.

## What is wrong, beyond stale

1. **The stored rows came from a different set of bars.** 1,956 of 6,848 daily equity rows and 858 of 3,005 daily rates rows fall on weekends; today's daily bars have none. The table cannot be reproduced.
2. **Intraday windows are the wrong length.** About 73% of equity and rates 5m rows are outside the regular session, but the code converts days to bars at 78 a day. A "252-day" window covers far fewer days.
3. **Three groups measure a one-bar shock, not a state.** Rates, fx and commodity take the z-score of a single bar's return. In fx, `weak_dollar` means "not up half a deviation on this bar" and covers 90% of days.
4. **Some names are false.** "Contango" and "backwardation" are the second difference of price; no futures curve is read. "Steep" means TLT beat SHY, which is long yields falling: a duration move, and closer to flattening.
5. **Equity breadth uses today's tag list** at every past date. 126 of those names have bars in 2004 and 364 in 2025; dead names are absent.
6. **The expanding rank remembers all history,** so no fitted book can declare a memory for it (E17, design 4.5).
7. **No availability time.** A daily row is stamped 00:00 UTC of its session but uses that session's close, so a join on `ts` can leak a day.

## Approaches

| | A. Repair the four groups | B. One daily set of continuous states | C. Fitted or latent states |
|---|---|---|---|
| What | Fix windows, breadth, names; rerun | Few trailing measures per session, macro and sector, no stored labels | HMM or clustering over many inputs |
| For | Smallest change | Point in time by construction; finite memory; small enough to check fully | Could find structure we did not name |
| Against | Keeps 31 labels and an intraday copy nobody reads; still no sector state | Discards the old labels | Fit windows and state counts add looks; earlier candidates failed the scrambled-data control |

**Recommendation: B.** C stays a queue row and must beat B and the scrambled-data control in its own counted test.

## The layer

One row per state per session, computed from data available by that session's close. All windows are in sessions, live in APR, and are initial estimates fixed before any result.

| Scope | State | Definition | Inputs | First value, about |
|---|---|---|---|---|
| macro | `market_volatility` | 20-session realized volatility | SPY | 2004-10 |
| macro | `market_breadth` | Share of members above their 200-session average | `universe_membership` at the prior month-end, dead names included | 2005-07 |
| macro | `rate_change` | 60-session change in the 10-year yield | DGS10 | 2005-07 |
| macro | `curve_slope` | 10-year less 2-year yield | DGS10, DGS2 | 2005-07 |
| macro | `credit_return` | 60-session total return, high yield less Treasuries | HYG, IEF | 2008-07 |
| macro | `dollar_return` | 60-session total return | UUP | 2008-05 |
| macro | `commodity_return` | 60-session total return | DBC | 2007-05 |
| sector (11) | `sector_trend` | 126-session total return less SPY's, over its volatility | The 11 sector ETFs | 2005-03; real estate 2017-04, communications 2019-12 |

- Each row stores the raw value and its rank within the trailing 252 sessions. Research uses the rank. The rank at t is recomputed from the observations known at t, not from earlier stored rows, so a yield state is valid from the day its history was published.
- `available_at` is the later of the session's close and the latest availability of any input used. The longest reach is 452 sessions, declared, so E17 can add it to a book's memory.
- `T10Y2Y` and `BAA10Y` are not inputs: their measured availability starts in January 2014. DGS10 and DGS2 start in mid-2005. The ICE spreads start in 2023.
- A yield older than five business days, a sector ETF that did not exist, or a breadth day short of the coverage floor is missing, never filled. Breadth will be missing after 2026-11-13 until todo 650 gives every member daily bars.
- Intraday panels read the last state whose `available_at` is at or before the decision time. There is no intraday copy.
- **Sector states come from ETF prices, so they need no membership history.** A name's link to a sector is a separate, measured quantity: its trailing 252-session loading on each sector ETF after removing SPY, computed on read from the panel's past bars for every name, dead ones included. This is the point-in-time answer to the owner's 2026-12-24 rows. Vendor industry codes are a cross-check only: 7,528 of 15,626 captured securities have one, and 282 have more than one date.
- **Themes are left out of the gate.** The same function works on theme ETFs, but picking "AI" or "quantum" today and testing it on the past is hindsight, and tickers are reused (the `AIQ` bars of 2003 to 2017 predate the AI fund).

**Splits and distributions.** Prices are canonical `market_data_ohlcv` closes, which are split-adjusted from `corporate_action`. A later split rescales a name's whole past, which cancels in a return and in close over average, so it adds no lookahead. (`runner.py` says stored features use "unsplit bars"; that means symbol segments cut at a suspect dividend, not share splits.)

- Five of the 11 sector funds (XLB, XLE, XLK, XLU, XLY) split 2 for 1 with ex-date 2025-12-05. All five are recorded, and their canonical closes show no step.
- XLF is a real trap. On 2016-09-19 it handed out its real estate holdings, worth $4.44 a share. The canonical close falls from 23.62 to 19.31, and the Yahoo and IBKR dividend records that `total_return` prefers lack the event; only Massive has it. Applied, the day's return is +0.7%, not -20%. The layer needs this distribution, or financials' trend is wrong for 126 sessions. It enters as a declared override in the layer's definition version: this one event is read from the Massive dividend record (ex-date 2016-09-19), and check 11 judges total returns, since a price-only second source shows the same fall.
- Massive dividend amounts are as declared, so they go through `split_adjusted_amounts` before use.

**Storage.** `market_regimes` keeps its name and purpose with new columns; the old rows are handled by owner decision 3. Keep `regime_group` (now `macro` or `sector`) and `ts`; add `state_name`, `state_value`, `state_rank`, `available_at` and `definition_version`; drop `tf`, `regime_label` and `regime_prob_vector`. The key is group, state, version, `ts`. Each run writes a `provenance_batch` row. A changed definition is a new version beside the old one, never an overwrite; the writer's existing replace guard covers restated bars.

## How it enters research

1. **Never alone in a cross-sectional book.** A macro state is constant across names. It enters as member times state, through the S7 slot (todo 548), after a base book exists.
2. **Sector state times a name's loading varies by name,** so it can be a member. It is one member and one look. See the limit below before carding it.
3. **Disclosure.** Each book reports by the bottom, middle and top third of each macro state's rank. The thirds are fixed here and derived on read. Disclosure never gates and never picks a book (UD-07).
4. **Every use that can select is a counted look,** declared in the ledger before the read: each state, window, interaction and sector variant. A state noticed in a disclosure table and then used is a new look with `informed_by`.
5. The prior is poor: 0 of 270 regime cells persisted in earlier work. The layer's first value is honest disclosure and the sector member, not timing.

**What the sector member can and cannot test.** The runner scores against S1 residuals. S1 removes the market, a statistical group factor and five principal components, so it takes out most of a sector's own move. Neighbour lead-lag was dropped on 2026-12-25 partly for this reason. "Names exposed to a rising sector rise" is a claim about raw returns; the current target asks only whether exposed names beat what their group and factors explain, which may be near zero by construction.

So, before any sector member gets a test card, a synthetic check through the real S1 code:

- Plant a sector trend that predicts the next returns of exposed names at half the published size of industry momentum, on simulated sector, market and name returns.
- Score the member against the raw target and against the S1 residual. Report the share of the planted effect that survives, and the power through the book statistic.
- Power below 0.5 on the S1 target: no card, and the queue row records why. A no-effect arm must also hold its nominal size.

Testing the owner's raw-return claim would need a target that keeps sector moves. That is a methodology change with its own ledger entry, and it overlaps the industry momentum row (todo 441).

**What happens to the 5.2 disclosure.** Only the partition changes: three thirds of seven states (21 cells) replace the four old groups (31 cells). Every quantity 5.2 lists is kept: share of P&L, mean, HAC t, IC, hit rate and effective observations, for the book and by member and family. The regime-explained share is kept for the book, as the adjusted R-squared of its daily return on the thirds of all seven states, and per state.

## Gate: checked without returns

Measured on sessions before `oos_start`. These constants are fixed by this table; a change needs a dated amendment before the check is rerun. The first four macro states and the nine sector states with full history are required: if one fails a check, the gate fails. The others are optional and may be dropped before any result is read. Unless a row says otherwise, the span runs from the state's first value to the last session before `oos_start`.

| # | Check | Pass |
|---|---|---|
| 1 | Recompute 200 random sessions per state with inputs cut at `available_at` | 0 differences |
| 2 | Two full runs from the same inputs | Bit-identical |
| 3 | Rows on non-session days, or with an input later than `available_at` | 0 |
| 4 | Sessions with a value, from each state's first value | At least 98%; missing days listed |
| 5 | Breadth: members with a close and 200 sessions of history, among members old enough | At least 90% that day, else missing |
| 6 | Identity: `curve_slope` against `T10Y2Y` | Within 0.02 on 99% of days |
| 7 | Independent source: `market_volatility` against the same measure on the Yahoo S&P 500 close | Rank correlation at least 0.99 |
| 8 | `credit_return` against the 60-session fall in `BAA10Y`, from 2014 | Rank correlation at least 0.5 |
| 9 | Redundancy: absolute rank correlation of each pair of macro states, over the sessions where both have values | At most 0.80 |
| 10 | Freshness alarm, tested by withholding a day | Fires when a state is more than one session behind |
| 11 | Jumps: every one-day total-return move above 12% in the 16 funds, after splits and distributions | Each matches a second source within 0.5%; 0 unexplained |
| 12 | Split-shaped breaks open in the member-years breadth reads (the existing A3 sweep) | 0 |

When check 9 fails, a required state always stays. An optional state that clashes with a required one is dropped; of two optional states, the later in the table is dropped. If two required states clash, both stay, the pair is recorded as redundant, and a counted test may use only one of them.

Also reported, not gated: the number of separate top-third and bottom-third episodes. A state with fewer than 10 of either is disclosure only, because it cannot support a conditional test.

This gate shows the states are correct, causal and distinct. It cannot show they are useful; only a counted test can. The scrambled-data control needs IC, so it belongs to that test.

## What is deleted

The stored `market_regimes` rows and `macro_features` cannot be rebuilt, so their deletion is owner decision 3 and nothing here deletes them.

- The four signal modules, label tiers and smoothing, the intraday paths and the tag routing in `alpha.regime.groups`, with their APR keys. Two things stay until `tag_calibrator` moves off them: `alpha.regime.realized_vol_window` and `vix_z_window`, and `_compute_vix_pct_rank`, which `factor_math.py` imports from `breadth_vol.py`.
- Code that names dropped columns changes in the same commit: `src/config/vocabulary_drift.py` reads `regime_label`, and the compression segments and the replace guard's cell key use `tf`. The runner's import closure holds neither that file nor `regime_signals` (checked 2026-12-26).
- Market-wide columns in `feature_vectors`, in the one rebuild todo 844 already plans, after the 442 read because 442 may hold them as members.

## Cost

Estimates, not measured: about 18 rows a session, 100,000 in all, against 5.2 million today. Breadth is the only heavy input, about 12,900 names of daily closes, a few GB of memory and minutes of time in one process. Loadings on a 12,857-name panel are about 3 GB at float32 for 11 sectors, computed one sector at a time. No GPU, no worker pool, and it can share the host with a light job.

## Order

1. Independent opus review of this document, then the ledger entry: it adopts the gate table and amends unified design 5.2, which names the four old groups.
2. Turn on the economic series timer, and backfill to date.
3. Build the pure state functions on fixtures. They sit outside the 442 closure; check `code_identity.import_closure` before the first edit.
4. Handle the old rows as the owner decides, then migrate, write, run the gate, record the result.
5. After the 442 read: the panel read, the loadings and the disclosure table, which edit research modules and need the determinism proof. These are not part of the gate and do not hold the rebuild.

The rebuild may start once step 4 passes and the 442 read is done.

The return states use dividends. All 16 funds have Yahoo coverage from launch or before 2003 with no recorded date dispute, so the layer does not wait for todo 846. The one known hole is the XLF distribution above; todo 516 owns spin-offs in research returns.

## Owner decisions

1. **Do themes wait?** Recommended: yes, until the sector member has been counted. After that, themes come from a dated list built by a rule, never a hand-picked one.
2. **Does this gate also hold the intraday rerun (todo 584)?** Recommended: yes, as the owner asked, but release it if this gate becomes its last blocker. These states are not stored in `feature_vectors`; the rebuild needs this layer only to settle which market-wide columns it drops.
3. **May the old regime rows and `macro_features` be deleted?** They are 5.2 million label rows and 5,977 rows from nine days in June 2026, neither of which can be rebuilt. Recommended: yes, after both are exported to a file, checked by row count and hash, and copied to the standby host. The labels are wrong and no research code reads them. Until you say yes, both are kept: the old table is renamed and gets no writes, and the new states go into a fresh `market_regimes`. This does not hold up the work.

**For the owner to know:** your idea that names in a rising sector should rise is about raw returns. Today's test target strips out most sector movement, so a weak result there would not disprove it.
