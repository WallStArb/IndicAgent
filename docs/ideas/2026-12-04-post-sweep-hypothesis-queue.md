# Post-sweep hypothesis queue (idea, 2026-12-04)

**Status:** idea, not a registration; the status index below is current (2026-12-22), the ranking and notes after it are as of 2026-12-05 except where dated. Drafted by indicagent-61 for lead e2 at the owner's request
to ideate. No look is taken from this document. Every family below needs a preregistration and a
ledger declaration of its n_looks before its first real-data read (E21, E18). Priors cited are
published results or judgment, labeled "not evidence": counted testing restarted from zero on the
rebuilt corpus (ledger 2026-12-03b), so no earlier family result counts here. The sections after
"Before any of these runs" hold the detail merged from older idea documents on 2026-12-24.

## Every idea family and its status

The one list of ideas for testing (swept 2026-12-22; update the row in the commit that changes it). Status is one of not started, drafted, filed, running, read, parked, dropped, or unclear with the reason. Looks are what a ledger entry, preregistration or STATE records.

Shared context: the owner hold of 2026-12-22 stops every step that charges a look ([STATE](../../.planning/STATE.md)). All runs on the historical span share one StepM universe, vintage_1, holding the 1,896 counted 1d looks; counts before ledger 2026-12-03b are voided.


### Queued and drafted

| Idea | What it is | Status | What blocks it | Looks (declared or charged) | Doc or todo |
|---|---|---|---|---|---|
| Combined-feature ridge book | One book over every admitted daily feature, fitted walk-forward | running (attestation battery); registration entry not filed | E17 battery, then Part C, bind commit, owner registration; owner hold | 1 attempt, not yet charged (read at 1,897) | [todo 442](../../.planning/todos/pending/442-attempt1-single-family-and-pod-books-e17-memory-rule.md), [draft](../plans/2026-12-06-combined-feature-book-prereg-draft.md) |
| Second fitted daily book (unlike members) | One book of members unlike the 442 features; two screens so far: dividend month with residual momentum, then five price and volume members (10-K text change failed its coverage bar) | parked (screens 2026-12-25: power 0.03 for the first set, at most 0.04 and net negative at the open for the second) | members near Sharpe 0.6; cost at the open | none charged; 1 planned | [todo 847](../../.planning/todos/pending/847-next-tradeable-daily-book.md), [draft](../plans/archive/2026-12-25-price-only-book-prereg-draft.md) |
| Slower 442 book | The 442 forecast traded less often: five overlapping cohorts, `book_eligible` names, close execution | parked (2026-12-25: fails at the open at the p75 spread for persistence up to 0.99, power below 0.5) | 442 selected and read; close execution ruled | none charged | [draft](../plans/archive/2026-12-25-442-slower-book-prereg-draft.md), [todo 847](../../.planning/todos/pending/847-next-tradeable-daily-book.md) |
| 1d IC sweep and selection read | Every stored 1d feature column tested, StepM selects | read | intraday records and their read still to run | 1,896 charged | [ledger](../plans/methodology-change-ledger.md) 2026-12-16a |
| Intraday IC sweep (1h, 15m, 5m) | The same sweep on intraday clocks | filed (looks declared, not run) | intraday data gate | declared 1h 1,044, 15m 1,560, 5m 1,566; no charge recorded | [todo 584](../../.planning/todos/pending/584-corpus-rerun-fix-manifest.md), [ledger](../plans/methodology-change-ledger.md) 2026-12-09b |
| Auction-to-auction hold | Hold the same-slot signal from one auction to the next | drafted; the step 1 open-price scan is read | todo 457 build after the 442 read; owner hold | 0 charged; declared 4 plus 2 restatement | [todo 801](../../.planning/todos/deferred/801-auction-to-auction-hold-register-and-run.md), [draft](../plans/archive/2026-12-19-auction-to-auction-hold-prereg-draft.md) |
| 33-session auction restatement | Restate the opening-slot result at the opening cross | parked (owner: 2026 stays unseen) | rechecks use older days | covered by the row above | [STATE](../../.planning/STATE.md) |
| Entry, exit and names-per-side timing grid | Choose when to enter, when to exit and how many names, on one declared grid | drafted | 09:31 and 09:35 entries owed (minute data for them); kill test first; E17 chain; owner hold | 0 charged; 64 series declared, owed entries not counted | [draft](../plans/archive/2026-12-22-holding-horizon-entry-exit-timing-prereg-draft.md) |
| Timing kill test | Check that the opening-slot weights do not already lose on 60 tape sessions | drafted | trades-only scan (heavy slot; the 60 tape days are pulled); ledger entry; owner hold | 0 charged; 2 declared | [draft](../plans/archive/2026-12-22-timing-kill-test-prereg-draft.md) |
| Holding horizon for slower books | Test 1 to 60 session holds on the 442 book and later books | not started (block C of the timing draft, not charged by it) | each new horizon needs its own battery | none declared | [study](#holding-horizon-and-entry-and-exit-timing-study) |
| Daily residual momentum and reversal | Stock-specific momentum and short-term reversal on 1d | filed (frozen preregistration, not run) | gating-cell battery (todo 731) and the select_books refusal | 0 charged; 6 declared | [todo 441](../../.planning/todos/deferred/441-price-only-daily-families-931-names-prereg.md), [todo 731](../../.planning/todos/deferred/731-stepm-battery-daily-residual-gating-cells.md), [prereg](../plans/2026-10-27-daily-residual-momentum-reversal-prereg.md), [checks](#refresh-checks-for-the-older-families) |
| H-B low risk | Low-volatility names earn more per unit of risk | drafted | 442 first; todo 547 decision; E21 ruling | 24 sweep cells already in the 1,896 (8 a column, derived); 6 more declared | [todo 800](../../.planning/todos/deferred/800-idea-lane-prereg-drafts-register-and-run.md), [draft](../plans/archive/2026-12-18-low-risk-family-prereg-draft.md), [prior](#low-risk-members-on-the-residual-target-h-b) |
| Short interest (queue family 1) | Heavily shorted names, or rising short interest, earn less next month | parked, not retired (days to cover fails the null size check, 2026-12-23) | a statistic free of the numerator bias (section 1 below) | 0 charged; 4 declared | [todo 736](../../.planning/todos/deferred/736-short-interest-pit-table.md), [draft](../plans/2026-12-04-family1-short-interest-prereg-draft.md) |
| Earnings announcement premium (queue family 2) | Names earn a premium around earnings announcements | parked (underpowered at 36 quarters) | 8-K parser and event table; held text has gaps | 0 charged; 2 declared | [todo 742](../../.planning/todos/deferred/742-earnings-event-table-and-window-kernel.md), [draft](../plans/2026-12-18-earnings-announcement-premium-prereg-draft.md) |
| Post-earnings drift | Returns drift in the direction of the earnings surprise | dropped (owner retired the member) | no point-in-time EPS | none | queue section 2 below |
| News attention (queue family 3) | News days continue, no-news moves reverse | not started | news revision probe; no free feed after 2027-01-09 | 0; 4 planned | queue section 3 below |
| Fundamentals (queue family 4) | Profitable, low-accrual, cheap names earn more | parked (retired from the queue by the owner; lives as a charter) | no honest dating of statements | 0; 8 planned | [charter](2026-12-05-fundamentals-lane-charter.md) |
| Biotech net cash and runway (special situations) | Small biotechs priced near or below cash with a coming catalyst | drafted | universe ruling and owner confirmation | 0 charged; 24 declared in the draft | [idea](biotech-net-cash-runway.md), [draft](../plans/archive/2026-12-05-special-situations-biotech-prereg-draft.md) |
| Cross-timeframe family | ctf_momentum and ctf_vwap_align on daily bars | drafted | heavy slot, pinning | 16 sweep cells already in the 1,896; 2 more declared | [todo 802](../../.planning/todos/deferred/802-ctf-family-register-and-run.md), [draft](../plans/archive/2026-12-19-ctf-family-prereg-draft.md) |
| Cross-timeframe divergence (queue family 5) | An intraday read that disagrees with the daily read predicts the next days | drafted (skeleton) | intraday features; divergence kernel | 0; 4 declared | [skeleton](../plans/archive/2026-12-05-families-2-5-6-7-prereg-skeletons.md) |
| Realized skewness and semivariances (queue family 6) | Skew of 5m returns over five days predicts the next week | drafted (skeleton) | intraday pin and kernels; turnover cost | 0; 4 declared; seen `ret_skew_z` IC to disclose | [skeleton](../plans/archive/2026-12-05-families-2-5-6-7-prereg-skeletons.md), [detail](#6-realized-skewness-and-semivariances-from-5m) |
| The machine proposes (systematic edge finding, owner 2026-12-05, asked again 2026-12-23) | A standing program: generate candidates, test them at scale with every look counted, propose new families | not started | build-ahead lanes after the 442 read; its first generated families run after the named families | 0; each proposal declares its own | [section below](#the-machine-proposes-owner-2026-12-05), [todo 603](../../.planning/todos/deferred/603-base-feature-scouting-and-data-adjacency-register.md), [todo 440](../../.planning/todos/deferred/440-generated-family-grammar-daily-ohlcv-931-names.md) |
| Generated grammar (queue family 7) | Machine search over a registered grammar of daily price and volume | drafted (skeleton); lazy enumerator on a wip branch | largest build; grammar registration | 0; about 2 planned | [todo 440](../../.planning/todos/deferred/440-generated-family-grammar-daily-ohlcv-931-names.md), [skeleton](../plans/archive/2026-12-05-families-2-5-6-7-prereg-skeletons.md) |
| Spread and pair reversion (queue family 8) | Cointegrated or Kalman/OU spreads revert | parked (deferred; old verdict DEAD, reopened by the owner) | time-series construction (todo 548 part B) | 0; 4 planned | [todo 559](../../.planning/todos/deferred/559-cointegration-spread-family-preregistration.md) |
| Regime-conditioned selection (queue family 9) | Select members by regime state | parked (deferred) | S7 regime slot and a base book | 0; 4 planned | [todo 548](../../.planning/todos/deferred/548-style-spread-regime-slot-and-time-series-construction.md) |
| Rolling beta x volatility state | Beta preference flips between calm and turbulent states | drafted | runner state axis (todo 747); contrast ruling | 16 sweep cells already in the 1,896; 8 more declared | [todo 800](../../.planning/todos/deferred/800-idea-lane-prereg-drafts-register-and-run.md), [draft](../plans/archive/2026-12-18-rolling-beta-regime-interaction-prereg-draft.md) |
| Information discreteness x residual momentum | Momentum built from many small moves lasts longer | parked | own battery pass and determinism proof | 0; 1 series parked | [draft](../plans/archive/2026-12-18-information-discreteness-momentum-prereg-draft.md), [prior](#information-discreteness-and-residual-momentum) |
| Leveraged ETF pair decay | Short both a leveraged ETF and its inverse | drafted (skeleton) | membership gap and leverage tag (todo 766); open fields | none charged; count open | [detail](#leveraged-and-inverse-etf-pair-decay), [skeleton](../plans/archive/2026-12-10-leveraged-etf-pair-decay-prereg-skeleton.md) |
| 15m and 5m book certificates | Certify books on intraday clocks so families can run there (route, not a signal) | drafted | five owner questions (todo 748) | certificates add none | [todo 748](../../.planning/todos/deferred/748-15m-and-5m-book-certificates.md), [draft](../plans/archive/2026-12-06-multiclock-book-certificates-prereg-draft.md) |

### Older families to refresh or first run

Family numbers F are the verdict ledger's; results before 2026-12-03b are voided.

| Idea | What it is | Status | What blocks it | Looks (declared or charged) | Doc or todo |
|---|---|---|---|---|---|
| F1 intraday same-slot periodicity | A stock repeats its return in the same half-hour slot | unclear: pre-reset book v1 refused; now carried by the auction hold and timing drafts | see those rows | pre-reset looks voided | [verdict ledger](../research/construction-verdict-ledger.md) section 1 |
| F1b first to last half-hour | The first half-hour predicts the last | not started | design only | none declared | [verdict ledger](../research/construction-verdict-ledger.md) section 1 |
| F2 overnight versus intraday | Split returns into overnight and in-session parts and trade each | unclear: registered 2026-09-25 before the reset; no refresh registered | fresh preregistration | none declared | [verdict ledger](../research/construction-verdict-ledger.md) section 1 |
| F3 ETF and cross-asset lead-lag | ETFs or related assets move before their constituents. Group-to-group form (daily is our choice; the source allows several timeframes): one group's regime or state predicts another group's forward returns (rates to precious metals and energy, industrial metals to rates, energy to equities, staples strength to risk assets, volatility state to equities, where the equity regime label is already partly VIX-derived so the test is what it adds beyond that label); pairs and lags declared in advance, every pair and lag counted | not started | design only | none declared | [verdict ledger](../research/construction-verdict-ledger.md) section 1 |
| F4 short-term reversal (todo 423) | Recent losers bounce | filed as `reversal_21` inside the daily residual registration, not run; the 5-session members were dropped (A3) | see daily residual | see daily residual | [verdict ledger](../research/construction-verdict-ledger.md) section 1, [prereg](../plans/2026-10-27-daily-residual-momentum-reversal-prereg.md) |
| F5 period-end marking (owner) | Prices are pushed at period ends | not started | power check | none | [verdict ledger](../research/construction-verdict-ledger.md) section 1 |
| F6 period-end flows (owner) | Window dressing and tax-loss selling | not started | power check | none | [verdict ledger](../research/construction-verdict-ledger.md) section 1 |
| F7 index reconstitution | Trade index additions and deletions | parked (held) | no event history source | none declared | [verdict ledger](../research/construction-verdict-ledger.md) section 1 |
| F8 options expiry flows | Pinning and release around expiry | not started | open-interest capture declined; `dealer_hedging_flow` verdict DEAD (pre-reset) | none | [verdict ledger](../research/construction-verdict-ledger.md) section 1 |
| F9 price anchoring (52-week high) | Names near their 52-week high keep rising | not started (earlier preregistration void) | fresh preregistration; close member input (todo 653) | pre-reset looks voided | [void draft](../plans/2026-11-15-family9-52week-high-prereg-draft.md), [checks](#refresh-checks-for-the-older-families) |
| F10 volume and order flow | Bar-based order-flow measures predict returns | not started | step 0 power check | none | [verdict ledger](../research/construction-verdict-ledger.md) section 1, [daily volume prior](#high-volume-return-premium) |
| Volume shock (family 10 preregistration) | Volume shocks predict returns | not started (earlier preregistration void) | fresh preregistration; close member input | pre-reset looks voided | [void draft](../plans/2026-11-15-family10-volume-shock-prereg-draft.md), [prior](#high-volume-return-premium) |
| H-C seasonality | Seasonal return patterns | not started (earlier preregistration void) | fresh preregistration | pre-reset looks voided | [prior](#same-calendar-month-return-seasonality-h-c), [checks](#refresh-checks-for-the-older-families) |
| Industry momentum and sector lead-lag (F11 remainder) | Sectors lead their names and keep trending | unclear: part of todo 441; whether A5 includes it was not checked | point-in-time classification | none declared | [todo 441](../../.planning/todos/deferred/441-price-only-daily-families-931-names-prereg.md), [checks](#refresh-checks-for-the-older-families) |

### Reopened or never tested

No preregistration under the current count.

| Idea | What it is | Status | What blocks it | Looks (declared or charged) | Doc or todo |
|---|---|---|---|---|---|
| 15m single-name residual score (reopened) | The old single-name residual signal, without the per-name gate | not started | preregistration | pre-reset looks voided | [verdict ledger](../research/construction-verdict-ledger.md) section 2 |
| Fast range percentile long-short (reopened) | Cross-sectional range-position signal on a residual target | not started | preregistration | pre-reset looks voided | [verdict ledger](../research/construction-verdict-ledger.md) section 2 |
| Corpus features through a combiner (reopened) | The stored features combined into one book | unclear: looks carried by the 442 ridge book, no source says it closes this row | see 442 | see 442 | [verdict ledger](../research/construction-verdict-ledger.md) section 2 |
| Time-series momentum, cross-asset (reopened) | Assets that rose keep rising | not started | preregistration | pre-reset looks voided | [verdict ledger](../research/construction-verdict-ledger.md) section 2 |
| Stale reference price in closed-market ETFs | A fund whose home market is shut during US hours is priced by forecast; the effect must fall steadily from Asia to Europe to the Americas, else it is ordinary momentum | not started (unfavorable prior: authorized participants hedge it, and the open absorbs the rest) | preregistration | none declared | [thesis](../research/data-edge-source-thesis.md) |
| Immediacy provision in less liquid ETFs | At small size, take the other side of flows too small for institutions; any edge must sit in the less liquid half of the universe and at session boundaries | not started (cost floor is against it at 5m and 15m; the levered-sleeve version is DEAD; the concentration test was never run) | preregistration | pre-reset looks voided | [thesis](../research/data-edge-source-thesis.md), [verdict ledger](../research/construction-verdict-ledger.md) |
| Sector, industry and theme trend exposure (owner 2026-12-24) | Owner: "we should have groupings trebd like semis ai quabtum etc so if yhe sector and industry etc are major bullish all areas with exposure to that sectorvshoukd be positive". Weighted, many-to-many exposure; whether exposed names rise is a hypothesis to count | not started; after 442 | point-in-time history (build on `classification_node`, `instrument_classification` and `instrument_tags`, not a new taxonomy; 1,551 and 1,529 names, classification valid from 2026-09-25 or later, as checked by the chief); group trend defined in advance | none declared | overlaps F3 group-to-group lead-lag |
| Measured sector and theme sensitivities for every name (owner 2026-12-24) | Owner: "we need to get them to cover all". Full table of estimates, not only links passing the false-discovery filter; dead names included; computable at past dates from past data only | not started; likely after 442 (database write and counted-research design) | `services/tag_calibrator.py` measures only the `compute` universe (line 1280), and only passing links are read as coverage (261 names); loadings last estimated 2026-09-23 on pre-Massive prices (owner and chief), so rerun on current canonical bars | none declared | theme trend row above |
| Overnight futures path to ETF open | Overnight futures move predicts the ETF open | not started | futures data tabled | none declared | [thesis](../research/data-edge-source-thesis.md) |
| Volatility scaling of the momentum member | Scale momentum by the inverse of its own recent variance; market-state conditioning later | not started | needs a base book | none declared; 1 first, 3 in all planned | [prior](#volatility-scaling-of-the-momentum-member) |
| Stock-bond rebalancing pressure | After stocks drift overweight in a stock-bond mix, the index falls the next day | not started | time-series construction (todo 548) | none declared; 2 planned | [prior](#stock-bond-rebalancing-pressure-on-the-index) |
| Treasury auction cycle | Treasury ETFs fall before an auction and recover after | not started | auction calendar not captured; todo 548 | none declared; 1 to 2 planned | [prior](#treasury-auction-cycle-in-treasury-etfs) |
| Aggregate short interest as a market-wide regime input | High short interest across the market predicts low returns (distinct from queue family 1, per name) | not started | needs a base book; publication-dated short interest and shares outstanding | none declared; 1 planned | [prior](#aggregate-short-interest-as-a-market-wide-regime-input) |
| Higher-timeframe series combined | ctf_momentum with the other higher-timeframe series | unclear: overlaps the cross-timeframe family draft | - | none declared | [verdict ledger](../research/construction-verdict-ledger.md) section 3 |
| Adaptive regime-aware combiner weights | Combiner weights that change with regime | not started | gated; overlaps the walk-forward ridge | none declared | [note](../research/measurement-adaptive-combiner-weights.md) |
| Nonlinear combiner (N1) | Nonlinear mix of members | parked (inconclusive: unstable hyperparameters) | redesign | none declared | [note](../research/measurement-nonlinear-interaction-combiner.md) |
| Feature interaction layer | Product terms between features | not started | preregistration | none declared | [note](../research/intel-feature-interaction-factory.md) |
| Volume-price and dominance features | Old regime statistics tried as features | not started | preregistration | none declared | [verdict ledger](../research/construction-verdict-ledger.md) section 3 |
| Cross-sectional relative-value features | Rank a name against peers | not started | overlaps todo 421 | none declared | [verdict ledger](../research/construction-verdict-ledger.md) section 3 |
| OHLCV microstructure proxies | Spread and illiquidity estimates from bars | not started | - | none declared | [verdict ledger](../research/construction-verdict-ledger.md) section 3 |
| Small feature additions and dollar bars | Entropy, dollar bars, sub-bar measures. 5-bar change of the per-symbol `hmm_regime_prob` and `hmm_entropy` as plain continuous features, not a regime and never a gate | not started | - | none declared | [verdict ledger](../research/construction-verdict-ledger.md) section 3 |
| Momentum crowding state (comomentum, Lou and Polk 2022, not verified here) | Average correlation of residual returns inside the momentum winner group and the loser group, as a state for momentum books; published as preceding weak momentum over 1 to 2 years (a prior, not evidence). An earlier note chose not to use the paper's composite in favor of raw primitives; its two per-symbol candidates are correlation rank within the cross-section and the deviation of current beta from its long-run value (`docs/research/signal-renaissance-primitives-ohlcv.md`) | not started; unfavorable prior (slow effect, few independent episodes in our span) | power check; runner state axis (todo 747); reported, never gating | none declared | git history `eac9f6c6a:docs/research/archive/comomentum-crowding-metric.md` |
| Rolling volume profile at 1d | Distance from the price with most volume | not started | 1d columns not computed | none declared | [verdict ledger](../research/construction-verdict-ledger.md) section 3 |
| Outcome-target refinements | Better return targets (hedged, split) | unclear: ledger says mostly covered by S1 and F2 | - | none declared | [verdict ledger](../research/construction-verdict-ledger.md) section 3 |
| OHLCV primitive expansion | More basic price features | not started | - | none declared | [note](../research/signal-renaissance-primitives-ohlcv.md) |
| Extended-hours tape family | Premarket momentum and liquidity. The SIPs run 23 hours a day, five days a week from 2026-12-06, and Massive files hold pre- and post-market bars; canonical 5m stays RTH only and raw keeps the rest. A premarket range or volume feature would feed the overnight and intraday family if its verdict reopens | not started (owner 2026-11-09: raw only for now, summary features later) | kernels | none declared | [verdict ledger](../research/construction-verdict-ledger.md) section 3 |
| Corporate-action events | Dividend-month premium and similar | not started | preregistration | none declared | [verdict ledger](../research/construction-verdict-ledger.md) section 3, [checks](#refresh-checks-for-the-older-families) |
| Insider open-market purchases (Form 4) | Names whose officers and directors buy on the open market earn more over the next months | not started (data captured 2026-12-25, filing-date stamped) | CIK to listing dating (todo 810), 10b5-1 handling, power screen | none declared | [adjacency register](../reference/data-adjacency-register.md) |
| Night and day persistence | Names that rose overnight keep rising overnight and falling by day | parked (2026-12-25: a predictable gap can be edge, but the price it needs is not held) | official opens before 2025, or no lasting stored-open error; auction cost rule; a second declared statistic | none declared | [ideas](2026-12-25-price-time-ideas.md) |
| End-of-day reversal | The day's losers recover into the close | parked (screen 2026-12-25: power yes, cost no) | passive entry, or use as order timing for another book | none declared | [ideas](2026-12-25-price-time-ideas.md) |
| Neighbour lead-lag | Similar companies' recent returns lead a name's next week | dropped (kill review 2026-12-25: industry part removed by S1, rest below cost) | a design that is not mostly industry momentum | none declared | [ideas](2026-12-25-price-time-ideas.md) |
| Residual lag curve | One fitted curve over a name's own residual returns, 1 day to 12 months | not started | null size; overlap with 442 | none declared | [ideas](2026-12-25-price-time-ideas.md) |
| Precedent (nearest-neighbour) term | Neighbours in feature state, fitted to what the ridge leaves over | not started (ranked last) | weak in synthetic data | none declared | [ideas](2026-12-25-price-time-ideas.md) |
| Pretrained model as volatility forecaster | A time-series foundation model forecasts volatility | not started | - | none declared | [verdict ledger](../research/construction-verdict-ledger.md) section 3 |
| Equal-risk-contribution construction | Another way to size a book (not a signal) | not started | a book | none declared | [verdict ledger](../research/construction-verdict-ledger.md) section 3 |
| Equity stat arb: PCA or sector residuals | Residuals revert | not started (the statistical-factor K-selection verdict is DEAD, pre-reset) | rigor pass | none declared | [doc](signal-equity-stat-arb-method-map.md) |
| Equity stat arb: fundamental residuals | Revert residuals from size, value and momentum factors | not started | no fundamentals source | none declared | [doc](signal-equity-stat-arb-method-map.md) |
| Equity stat arb: ML on residuals | Model the residuals | not started | overlaps the grammar and combiner | none declared | [doc](signal-equity-stat-arb-method-map.md) |
| ETF or index arbitrage | Trade an ETF against its basket | dropped (ledger: not pursued, speed bound) | - | none declared | [doc](signal-equity-stat-arb-method-map.md) |
| Scoped regime states | World, market and sector states (owner) | not started | rigor pass | none declared | [doc](signal-scoped-regime-states.md) |
| Participation state and style spreads | Participation regimes; momentum on style spreads | not started | rigor pass; construction | none declared | [doc](signal-participation-state-style-spreads.md) |
| Sensitivity x regime interaction | Interact measured rate or market sensitivity with regime | parked (revision required; stub) | revision; partly carried by the rolling beta draft | none declared | [doc](signal-sensitivity-regime-interaction-primitives.md) |
| ITR extensions | Point-in-time and regime-conditioned instrument tags | not started | survey only | none declared | [doc](itr-extension-opportunities.md) |
| Quarterly seasonality and OPEX risk-off | Calendar risk-off around quarter ends and expiry | not started | preregistration (rigor pass done 2026-07-13, flags built) | none declared | [doc](signal-quarterly-seasonality-opex-risk-off.md), [test design](../research/signal-temporal-atomic-primitives.md) |
| Macro context layer | Market-wide series and events as state | not started | point-in-time macro data | none declared | [doc](signal-macro-context-layer.md) |
| Political and policy regime | Post-midterm and policy states | not started; forward-only by design (one preregistered S&P 500 look exists) | few events | 1 outside the vintage_1 count | [doc](signal-political-policy-regime.md) |
| Event catalog and impact | Catalog events and measure their effect | not started | - | none declared | [doc](from-ssfi/signal-event-catalog-and-impact-system.md) |
| Cross-asset factor sensitivity | Sensitivity to factors and cross-asset levels | not started | - | none declared | [doc](from-ssfi/signal-factor-sensitivity-cross-asset.md) |
| Convolutional raw-window representation | Learn features from raw bar windows | parked (stubbed 2026-12-05) | - | none declared | [doc](signal-convolutional-raw-window-representation.md) |
| Implied borrow cost | Borrow cost implied by options as a signal | not started | options prices | none declared | [doc](signal-implied-borrow-cost-from-listed-derivatives.md) |
| Front-weighted put ladder | An SPX put-selling structure. Wider parked idea: harvest the volatility risk premium (implied above realized), filtered by volatility state; needs option prices | not started | portfolio margin; no chain saved | none declared | [doc](signal-credit-put-reverse-diagonal.md) |
| Futures in the universe (owner) | Add futures to research | parked (owner tabled) | reopen conditions in the doc | none declared | [doc](futures-in-the-research-universe-tabled.md) |
| Macro-factor constructions | Deleted macro factor code, kept as reference | unclear: a reference note, not a queued idea | - | none declared | [appendix](signal-macro-context-layer.md) |
| Orderflow setups | Delta divergence, imbalance, absorption | not started | tick bid/ask data | none declared | [verdict ledger](../research/construction-verdict-ledger.md) section 3 |
| News sentiment and alternative data | Sentiment or other outside data | not started (queue: sentiment is never a member, counts only; an LLM-classified sentiment would rebuild the removed I8 path) | data source | none declared | [note](../research/data-alt-data-sources.md) |
| SEC filing text features | Features from risk-factor and 8-K text, a new data class. Primary source SEC EDGAR (free, acceptance timestamps); vendor wrappers key on filing date only | not started | semantic layer, todo 806 | none declared | [semantic layer](platform-semantic-and-entity-layer.md) |
| v2.x-era ideas (confluence, precedent) | Ideas written for the removed tier; includes multi-bar candle shapes (three soldiers or crows, morning or evening star, harami, engulfing), which are not stored | unclear: drafts against deleted code | - | none declared | [verdict ledger](../research/construction-verdict-ledger.md) section 3 |

Not idea families, so not listed: APR parameter evolution, the self-evolving agent harness, the model validation kit, the semantic and entity layer, the base-feature scouting ladder (todo 603, a process), and the stage 2 universe preregistration.

## What the queue must deliver

When the counted all-tf answer lands (the lead's timeline in `.planning/STATE.md`), the next
counted test starts the same day. The answer is one `select_books` read over the 4,898 vintage_1
attempts (ledger 2026-12-04b).
That read feeds the plan in `docs/plans/2026-12-04-post-alltf-ic-sequence.md`: book construction
from any selected cells, then the S8 book test. That sequence comes first and is not ranked here;
its next steps, to the first frozen book, are `docs/plans/2026-12-05-path-to-first-frozen-book.md` (future state: owner 2026-12-05, finding edge comes first and capital later).
This queue holds what runs next to it and after it.

Since 2026-12-05 this queue is the single order of families after the answer. The former
family-order note (`docs/plans/2026-11-24-family-order-after-1d-corpus.md`) keeps only the rules
that bind. H-B low risk (`docs/plans/archive/2026-12-18-low-risk-family-prereg-draft.md`) is the first
persistent family: ledger 2026-11-28a registers it after the first sweep, and it opens the
horizon-5 route every input-member family below uses. The families here are cited as queue family
N; the ledger's family numbers name other families.

## The cost that dominates: the bar on vintage_1

After the sweep, vintage_1's StepM universe holds about 4,898 series. The one-sided Bonferroni bound
at FWER 0.05 is z 4.26 there. It is 4.26 at 4,908 and 4.30 at 5,898, so a family's own 4 to 10
series barely move it. StepM prices the correlated sweep cells below Bonferroni, so the real bar is
lower, but it is still far above the 2.73 a 16-series universe asked for.

Two consequences:

- A family pays in its probability of clearing about z 4 over the in-sample span, not in its series
  count. A published effect that historically reads t 3 is unlikely to be selected. A new
  information source with a strong mechanism has the better odds.
- Every family on the historical span belongs on vintage_1. A vintage is a data span, and new
  columns over the same span do not make a new one. A separate selection universe for new-data
  families would be a methodology change: a ledger entry, the owner's veto, and decided before any
  look. I recommend against it. The honest cost is the bar, and the forward span (a new vintage,
  spent once) is where a selected book is confirmed.

## The forward source a family needs

A family whose data has no source after the Massive plan ends (2027-01-09) can be tested on the vintage, but a
detection cannot start its forward span until a feed exists, so it cannot reach capital (O4). At
equal V it ranks below a family with a feed. Queue families 1, 5, 6 and 7 keep a feed (FINRA files,
the corpus, the 5m tier, daily OHLCV); queue families 2 and 3 do not. The order with this term is
1, then 5, 6 and 7, then 2 and 3, then 8 and 9.

## Rulings that bind the charters (lead indicagent-45, 2026-12-05)

- Fundamentals and the stable-key dating rule: forward-only is the default and is not a methodology
  change. It follows from `temporal_integrity` and the settled Massive ruling (the statements are
  silently restated). A restated or backfilled value that enters a counted look is a declared
  methodology change, owner-ruled before the look. The lane is parked behind the triggers in its
  charter (`docs/ideas/2026-12-05-fundamentals-lane-charter.md`).
- The biotech preregistration draft's "outside the vintage_1 selection universe" is refused as
  drafted. A charter look runs inside the vintage_1 selection universe or the runner's declared
  point-in-time universe machinery; a separate universe is a methodology change that needs an
  owner ruling before the preregistration freezes. The idea stays, gated
  (`docs/ideas/biotech-net-cash-runway.md`).
- The ledger entries for both wait for the owner's confirmation in the lead's session.

## Ranking formula

V = (S x p) / C, an ordinal judgment, not a measurement:

- S: the net annualized Sharpe of the book if the effect is real here at half its published size,
  after the measured spreads (todo 553). Costs enter only here and never in a test statistic.
- p: the probability that the family's best member clears the vintage_1 StepM bar. It is the prior
  that the effect is real in this span, times the power at about z 4 over the span the data covers.
- C = 1 + L/10 + H/24 + B/40, where:
  - L is the series the family adds;
  - H is heavy-slot hours;
  - B is build hours before the first look.

S and p are priors, not evidence. They order the queue; they do not predict a result.

## Plan-end check (Massive plan ends 2027-01-09, owner correction 2026-12-19)

Nothing below loses data at the plan end. The record is the raw files under
`data/massive/reference/<endpoint>/<captured_at>/` (not `reference_raw`, which holds only an
earlier per-ticker pass). The captures used below:

| endpoint | captured as files | span |
|---|---|---|
| news | 20261126 (229 MB, month slices from 2016-06, verified, mirrored), 20261204 (running), plus the 12-08 last pass | dense from mid-2021: 553, 666, 845 and 704 articles on sampled days in 2021 to 2024 (probed 2026-12-04); 0 or 1 a day before 2021 |
| short_interest | 20261110, 20261126, 20261202, 20261204 | 2017-12-29 to 2026-10-15, delisted names included |
| short_volume | same | 2024-02-06 onward: the vendor's depth |
| income, balance and cash-flow statements | same | held raw (law 528); restated history, fails the dating test below |
| filings_8k_text | 20261126 (619 MB, monthly from 2000) | `filing_date`, `items_text`, `form_type` |
| float, ratios | same | current values only, not point in time |

The Benzinga earnings calendar is not entitled ("not entitled", probed 2026-12-04), so earnings
event dates come from 8-K item 2.02 filing dates already held.

The plan end (2027-01-09) cuts the forward feed. A family that a forward span would trade needs a source after
2027-01-09:

- short interest: FINRA's free twice-monthly files;
- 8-K filing dates: held on disk; EDGAR is closed as a source (todo 735, owner 2026-12-05);
- news: none free, so it needs renewal at go-live (owner's rule: renew only if needed then).

## Which held Massive data can be dated honestly

Owner rulings 2026-12-05: EDGAR is closed as a source (todo 735), and "if we have data already from Massive we can use it". A held dataset is usable in a counted test only where each figure can be dated to when it was knowable. The restatement probe (captures 20261110 against 20261204, 24 days) found 136,721 of 424,592 income-statement rows changed, 8,173 of them a changed value with `filing_date` unchanged, so a backtest on the statements as held reads revised numbers at their original dates. Forward-only dating (a value counts as known from the first capture that held it) is honest but has no history before 2026-11-10, so it supports no vintage test.

| Dataset | Availability rule | Passes | Basis |
|---|---|---|---|
| short interest | the end of FINRA's publication date (calendar captured from FINRA's own pages); a revision waits for its capture | yes | 0 value changes on 2,259,557 shared keys across four captures; table built (todo 736) |
| dividends | ex date; `declared_on` where served, else the session is unknown; unknown outside `dividend_event_coverage`, never zero | yes | stored (`dividend_events`) |
| splits | execution date; rows beyond the capture date gate on capture time | yes, as adjustment and identity | stored (`corporate_action`); no announcement date, so never a signal |
| ticker events | effective date of the change | yes, for identity spans only | stored (`ticker_event`); not a signal |
| 8-K filings text (event timing only) | the end of `filing_date`: the filing is known by the next session's open | yes, for event dates | `filing_date` is a date, not an acceptance time; items text is not used for values |
| news | `published_utc`, mapped to the next session open when it falls after the close | conditional | the first-publication time is unverified and a revision probe across the 20261126 and 20261204 captures has not run; run it before any look |
| economy series (FRED, NY Fed) | `available_at` with basis `assumed_lag` | conditional | values are the latest vintage, not ALFRED: a revised series (inflation, labor) carries revision lookahead; rates and index closes are not revised |
| related companies | capture time | no | snapshot with no history; forward-only |
| float | capture time | no | snapshot with no history; forward-only |
| ratios | capture day | no | snapshot built on restated statements; forward-only |
| income statements, balance sheets, cash flow | none honest; first-capture dating gives no history before 2026-11-10 | no | restated history (probe above) |

A family whose only data fails the test stays out of every counted test until a dating rule exists. A family may use a failing dataset forward-only, as a disclosed forward-span read, never in the vintage.

## Timeframes by default (owner 2026-12-05)

Features and families include daily and intraday bars by default. The scope-all run already computes every stored feature on 60m, 15m and 5m, and the counted sweep tests each on its own clock. The owner's decision adds:

- Every feature is computed and tested on every stored timeframe: 5m, 15m, 60m and daily. A narrower scope is the exception and states why.
- Every family found on an intraday clock is registered two ways when the data allows: on that clock, and at the daily horizon from the intraday source. Net expectation decides which one counts; gross intraday results are not a promotion case.
- 15m and 5m books are certified so families can run on those clocks (todo 748).
- The shape-of-day features built from the 5m bars (realized skewness and semivariance, the overnight-versus-intraday split, the volume clock) join the same program as queue family 6.
- 1m bars are not loaded now: they are not canonical, about five times the 5m rows, and no hypothesis needs them yet. Revisit when one does.

## The machine proposes (owner 2026-12-05)

The machine generates hypotheses, tests them at scale, and proposes new ideas inside existing families and new families. It is a standing program, not one family among others:

- Generation: a registered grammar over price and volume primitives (todo 440, queue family 7; its registration inputs are todo 744) and the scouting ladder over stored and adjacent data (todo 603, steps 2 to 4).
- Proposal: the machine's output is a list of candidate members for existing families and of candidate new families, each with its data need, look count and decay risk.
- Test: every proposal enters through a pre-registration and a ledger declaration before its first real-data read (E18, E21); the grammar's in-fold selection is fixed before the panel is read, and a proposal chosen because a person saw a result says so.
- Operation (owner, relayed about 00:14Z 2026-12-23: "doing it by hand manually is difficult for me"): agents do the legwork of propose, pre-register, test and report; the owner gets only short plain yes or no questions, few and batched.
- Schedule: built now beside the compute as build-ahead lanes, landed in the re-pin window after the scope-all stage's compute; the first generated families run after the named families in this queue.

## The old families, refreshed (owner 2026-12-05)

Before them sits the first new research design, the combined-feature book: one book over every admitted daily feature, fitted walk-forward and judged as one attempt (todo 442, owner decision 2026-12-05). Every test, these included, reports by liquidity, size and idiosyncratic-volatility segment (todo 747).

The owner ruled on 2026-12-05 that the old families are refined and refreshed on the new data with
all counters fresh. No result of theirs is evidence (ledger 2026-12-03b): each refresh is a new
attempt on vintage_1 that names its provenance. Their place in this order (lead indicagent-45,
2026-12-05):

| # | Family | Note | Where it sits |
|---|---|---|---|
| 1 | Daily residual (residual momentum and short-term reversal) | Pre-registration frozen for the rebuilt corpus (amendment A5, ledger 2026-12-03h) | First family after the books from the selection set; its StepM gating cells run before its selection (todo 731, about 8 h) |
| 2 | H-B low risk | Draft; registers after the first sweep (ledger 2026-11-28a) | After the daily residual; it opens the horizon-5 route every input-member family below uses |
| 3 | Queue families 1, 5, 6, 7, 2, 3, 8, 9 | Ranked below | In that order |
| 4 | H-C seasonality, family 9, family 10 | Earlier pre-registrations, void with their runs | Behind a fresh pre-registration and their inputs: family 9 and family 10 need the close member input (todo 653); each waits behind the families with a forward feed |

The ledger checks, the seen-data disclosures and the requirement statements each refresh must carry
are in [Refresh checks for the older families](#refresh-checks-for-the-older-families); the rules that bind every family are in
`docs/plans/2026-11-24-family-order-after-1d-corpus.md`.

## Data and power at a glance (2026-12-05)

Minimum detectable mean IC at the vintage_1 bar (z 4.26) is 4.26 x 0.03 x sqrt(h / T): 0.03 is an assumed per-session cross-sectional IC standard deviation (about 1,000 to 2,000 names; not measured on these series), h the horizon in sessions and T the scored sessions. The numbers size the families against each other; they are not a power analysis of any recorded series.

| # | Family | Held data | Dating rule | Minimum detectable effect |
|---|---|---|---|---|
| 1 | Short interest (days to cover, its change) | FINRA short interest as Massive serves it, 2017-12 to 2026-10, dead names kept | end of FINRA's publication date; revision waits for its capture | IC 0.013 (h 21, T about 1,960 from 2018-03) |
| 2 | Earnings announcement premium (8-K item 2.02 dates) | 8-K text 2010 to 2012 and 2020 on | end of `filing_date` | about 1.06 percent excess over the event window (z 4.26 x 1.5 percent assumed cluster-mean sd / sqrt(36)), 36 quarterly clusters on the held years (2010 to 2012, 2020 on); the 0.7 percent prior is below it |
| 3 | News attention | news from 2016-06, dense from mid-2021 | `published_utc` to the next open | IC 0.009 (h 5, T about 1,130) |
| 4 | Fundamentals | restated statements only | none honest for history; forward-only from 2026-11-10 | slow lane: IC 0.026 quarterly pooled (charter) |
| 5 | Cross-timeframe divergence | corpus | bar timestamps | IC 0.004 (h 5, T about 4,700) |
| 6 | Realized skewness and semivariances (5m) | 5m tier | bar timestamps | IC 0.007 (h 5, T about 2,000) |
| 7 | `generated_family` grammar | daily OHLCV | bar timestamps | not defined (in-fold selection, about 2 series) |
| 8 | Spread family | bars | bar timestamps | not defined (time-series construction) |
| 9 | Regime-conditioned selection | corpus | bar timestamps | not defined |

Pre-registration drafts, not registrations, nothing counted from them: family 1 in `docs/plans/2026-12-04-family1-short-interest-prereg-draft.md`; families 2, 5, 6 and 7 as skeletons in `docs/plans/archive/2026-12-05-families-2-5-6-7-prereg-skeletons.md`; the special situations lane (the charter is `docs/ideas/biotech-net-cash-runway.md`) in `docs/plans/archive/2026-12-05-special-situations-biotech-prereg-draft.md`, whose catalyst rule version 1 and its 200 audit labels are in `docs/plans/archive/2026-12-05-catalyst-rule-v1-audit.md`.

## Ranked queue

| # | Family | V | S | p | L | H | B | Dating test |
|---|---|---|---|---|---|---|---|---|
| 1 | Short interest: days to cover and its change | 0.073 | 0.6 | 0.25 | 4 | 1 | 24 | passes |
| 2 | Earnings events, announcement premium member only (8-K item 2.02 filing dates; the EPS-surprise drift member is out) | 0.024 | 0.4 | 0.10 | 2 | 1 | 16 | passes (event dates); drift member fails |
| 3 | News attention: news versus no-news drift | 0.025 | 0.5 | 0.10 | 4 | 1 | 24 | conditional (news revision probe first) |
| 4 | Fundamentals: gross profitability, accruals and earnings yield | not ranked | | | | | | fails: only restated statements are held; out of every counted test until a dating rule exists |
| 5 | Cross-timeframe divergence: an intraday read against the 1d read | 0.021 | 0.4 | 0.10 | 4 | 3 | 16 | yes (corpus) |
| 6 | Realized skewness and semivariances from 5m into the 1d target | 0.016 | 0.25 | 0.12 | 4 | 6 | 8 | yes (5m tier) |
| 7 | `generated_family` grammar over daily OHLCV (todo 440) | 0.014 | 0.6 | 0.10 | 2 | 24 | 80 | yes (daily OHLCV) |
| 8 | Spread family: cointegration, Kalman and OU (todo 559) | 0.010 | 0.5 | 0.05 | 4 | 2 | 40 | yes (bars) |
| 9 | Regime-conditioned selection through an S7 regime slot (todo 548 part A) | 0.008 | 0.3 | 0.05 | 4 | 2 | 24 | yes (corpus) |

Shared builds:

- Families 1 and 3 share one loader pattern: raw files to a point-in-time table, keyed on the time
  each fact became available, with one writer each.
- EDGAR is closed (todo 735, owner 2026-12-05). Family 2's B is the 8-K item parser and event table
  alone; family 4 has no honest data and is not ranked.
- Every input-member family also waits on the runner's horizon-5 feature route and its battery
  cells (todos 669, 586, 588). That cost is common to all of them and sits outside V.

### 1. Short interest

- **Hypothesis:** names with high days to cover (short interest over average daily volume), or a
  rising short-interest share, earn less over the next month. Sign -1, horizon 21, cross-sectional R1.
- **Data:** the short_interest files, 2017-12 to 2026-10, bi-monthly, delisted names included. Not in
  the corpus.
  - Availability is the FINRA publication date, about 7 business days after settlement, never the
    settlement date. The files carry no publication date, so the build derives it from FINRA's
    published calendar. This is the one lookahead trap, and the build's test pins it.
- **Parked 2026-12-23, not retired** (lead ruling; synthetic data only, no look taken). The E17
  statistic over-rejects for days to cover under a true null, in the hypothesis direction: the
  days-to-cover state (time constant about 115 sessions, loading on past returns) is older than the
  memory L = 86, so the weights share returns with the demeaning term `fbar_L`. Static-mean cell,
  return loading 0.3, rejections at 0.05 / 0.01 / 0.00167 against the certified bounds:

  | names, sims | test | mean t | rejected | bounds |
  |---|---|---|---|---|
  | 100, 300 | `timing_test` | +0.97 | 75 / 24 / 4 | 29 / 10 / 4 |
  | 100, 300 | `persistent_timing_test` | +1.02 | 85 / 32 / 7 | 29 / 10 / 4 |
  | 1,000, 100 | `timing_test` | +2.92 | 84 / 70 / 57 | 14 / 6 / 3 |
  | 1,000, 100 | `persistent_timing_test` | +3.04 | 87 / 72 / 56 | 14 / 6 / 3 |

  One sim at 4,500 names gave t = 7.8 (the run then stopped on the memory-module temperature limit);
  the universe holds about 4,100 to 5,300 names a year. The persistence correction only changes the
  standard error (median ratio 0.97 to 0.99), and the defect is in the numerator. Study:
  `logs/lead/family1-persist-1223/` (on the host, not in git), code at `e44d0e553`
  (`wip/family1-wiring`).
  **Reopens with** a statistic whose demeaning term shares no returns with the weights, or that
  otherwise removes the numerator bias, and holds the certified bound at realistic width. A better
  standard error alone does not qualify, and a longer memory was ruled out. The change member alone
  was not measured in this study.
- **Other families exposed to the same defect (reasoning, not measured):** it needs weights that
  persist past the memory L and an input that loads on past returns. Price-scaled fundamentals ratios
  (family 4) and biotech net cash to market cap have both. No other family has been assessed, so
  none is cleared. Each exposed family needs its null size check before it is registered.
- **Looks:** 2 members (days to cover and its 1-period change) x h21 x 2 panels = 4 series, on
  vintage_1. Short interest over shares outstanding is dropped (lead ruling 2026-12-04).
- **Mechanism:** short sellers are informed, and short-sale constraints slow the correction. Prior,
  not evidence: Hong, Li, Ni, Scheinkman and Yan (2016), days to cover; Asquith, Pathak and Ritter
  (2005); Boehmer, Huszar and Jordan (2010).
- **Build:** in progress (Lane B: the point-in-time `short_interest` table, availability calendar
  and writer); reader and kernels missing.
- **Slot:** about 1 h on the 1d panel.
- **Kill:**
  - no-look checks: coverage of universe name-months from 2018 at least 70 percent; the finite share
    per year; the signal's rank correlation with the selected sweep cells (it reads no target);
  - counted: not selected by StepM closes the family;
  - promotion: net expectation at or below zero means no forward span;
  - forward: needs the FINRA source built first.
- **Why first:** a new information source with the strongest published mechanism of the set, a
  monthly turnover that survives costs, and a free forward feed.

### 2. Earnings events from 8-K item 2.02 (usable only on held Massive data, subject to a point-in-time rule)

Only the announcement-premium member passes the dating test (event dates from the 8-K `filing_date`, available at the end of that date). The post-announcement-drift member needs an EPS surprise, whose only held source is the restated statements, so it is out of every counted test until a dating rule exists.

- **Hypothesis:** returns drift after an earnings announcement in the direction of the earnings
  surprise (out: its EPS is restated history, see the dating table). Names earn a premium in
  announcement windows. One member registered: the announcement-window premium.
- **Data:** event dates from filings_8k_text (2000 onward, item 2.02 required since 2004), parsed from
  `items_text` (event dates only, no values).
  - Availability: the end of the 8-K `filing_date` (a date, not an acceptance time), so the figure is
    known by the next session's open. The open-to-open targets already enter at T+1.
- **Looks:** 1 member x 2 panels = 2 series, on vintage_1.
- **Mechanism:** limited attention to earnings news. Prior, not evidence: Bernard and Thomas (1989);
  Frazzini and Lamont (2007), announcement premium. Martineau (2022) reports the drift largely gone
  in large caps after 2006, which is why p is 0.15.
- **Build:** missing (8-K item 2.02 parser, event table, window kernel).
- **Also from the published prior:** the premium is tied to the volume surge around announcements, and
  names with high past announcement volume earn the most (Frazzini and Lamont 2007). A predicted
  announcement date is built from prior announcement dates only; a projected date with no stored
  history is not point in time. Earnings-season conditioning was NOT_SHARPENED (0 of 249); that was a
  conditioning flag, not a name-level premium, but it is a seen look to disclose.
- **Post-announcement drift is declined on decay:** see [Declined](#declined-on-published-evidence).
- **Kill:**
  - no-look: item 2.02 events found for at least 80 percent of universe name-quarters in the held years (2010 to 2012, 2020 on); the
    filing-time-of-day unknown, so the end-of-date rule is used;
  - counted and promotion as family 1.
- Forward source: none held after the Massive plan ends (2027-01-09); EDGAR is closed, so a detection waits.

### 3. News attention

- **Hypothesis:** returns after a news day continue, and large moves without news reverse. Members:
  the article count per name per session, and the move conditioned on a no-news session.
- **Data:** the news files, dense from mid-2021. That gives about 4.5 dense years to `oos_start`
  (2025-12-24), the weakest power in the queue.
  - Availability: `published_utc` mapped to the next session open when it falls after the close.
  - Vendor `insights` sentiment appears only on recent articles. It is never a member: it is vendor
    generated, its timing is unproven, and an LLM-classified sentiment would rebuild the removed I8
    path. Counts only.
- **Vendor facts (probe 2026-11-20, todo 600):** Massive REST news is served from 2016-06-22 (MSFT
  2016-06, AAPL 2017-04, SPY 2020-04) and concentrates in large caps (a month holds 22 to 464 articles
  for the biggest names, 0 to 5 for small ones); 4 of 5 dead names sampled were empty, so any news
  feature is survivor-biased by construction. `published_utc` is the one point-in-time field. An article
  carries a mean of 7.1 tickers (max 58), so per-name attribution needs the per-ticker `insights` record
  (present on 559 of 565). Raw sample: `data/massive/reference/news_sample_20261120/`.
- **Looks:** 2 members x 2 panels = 4 series, on vintage_1.
- **Mechanism:** news resolves uncertainty and no-news moves are liquidity. Prior, not evidence:
  Chan (2003); Tetlock (2011).
- **Build:** missing (file loader into the DB, ticker to instrument mapping by date).
- **Kill:**
  - no-look: articles per universe name-session from 2021, at least 30 percent of names with any
    article in a month;
  - counted and promotion as family 1;
  - forward: needs a renewed feed. A detection without one waits for the owner's go-live call.

### 4. Fundamentals (usable only on held Massive data, subject to a point-in-time rule: none passes)

The only held source is the restated statements, ratios and float (table above), so this family stays out of every counted test until a dating rule exists. A forward-only read from 2026-11-10 is possible as a disclosed forward-span read, never in the vintage.

- **Hypothesis:** high gross profitability (gross profit over assets) earns more, high accruals earn
  less, and high earnings yield earns more. Horizon 21, sign declared per member.
- **Data:** none that passes. The held statements are restated history.
  - The Massive statements fail the dating test. The restatement probe (20261110 against 20261204, 24 days)
    found 136,721 of 424,592 income-statement rows changed, 8,173 of them a value changed with
    `filing_date` unchanged: lookahead with no trace (`docs/reference/data-adjacency-register.md`).
- **Looks:** 4 members x h21 x 2 panels = 8 series, on vintage_1.
- **Mechanism:** risk or mispricing of profitability and earnings quality. Prior, not evidence:
  Novy-Marx (2013); Sloan (1996). Value has been weak since 2007.
- **Build:** not started and not planned: no honest data (EDGAR closed, todo 735).
- **Kill:**
  - no-look: coverage of at least 70 percent of universe name-quarters from 2011;
  - counted and promotion as family 1.
- Forward source: none. Dividend-heavy members would declare `panel.total_return` (CLAUDE.md).

### 5. Cross-timeframe divergence

- **Hypothesis:** when an intraday feature's read disagrees with the same concept's 1d read, the
  coarse read wins (or loses) over the next days. This is the divergence framing from the
  cross-timeframe correlation note, not a generic combination.
- **Data:** in the corpus once scope-all's intraday `feature_vectors` exist; the sweep measures each tf
  alone. `ctf_*` columns read a higher tf and are excluded.
- **Looks:** 2 concepts x 2 panels = 4 series, on vintage_1. The members are named from the concept
  list before the sweep result is read, or the selection is `informed_by` the sweep and must say so.
- **Mechanism:** judgment, not published: horizon-specific traders disagree.
- **Build:** a divergence kernel over two tfs (missing, small).
- **Kill:** no-look: the cross-tf rank correlation of the chosen concept (already measured as low for
  momentum, rho -0.004 1d versus 15m, which leaves room); counted and promotion as family 1.

### 6. Realized skewness and semivariances from 5m

- **Hypothesis:** names with negative realized skewness of intraday returns over the past week earn more
  the next week, and names whose upside volatility dominates their downside volatility earn less. Sign -1
  for both members, h = 5.
- **Prior, not evidence:** buying the lowest and selling the highest realized-skewness decile earns 19 bp
  a week, t 3.70, not captured by Fama-French and Carhart factors, and realized volatility shows no strong
  relation (Amaya, Christoffersen, Jacobs and Vasquez 2015; the working paper reports 24 bp). Sorting on
  normalized good minus bad volatility, the realized up and down semivariances, gives large return
  differences (Bollerslev, Li and Zhao 2020; the 2014 draft called it relative signed jump variation).
  Judgment: moderate decay and crowding, since intraday bars on a broad panel limit who trades it.
- **Construction:** two members on the daily clock from 5m log returns over the past 5 sessions: RSkew
  and the normalized semivariance difference (definitions in the
  [skeleton](../plans/archive/2026-12-05-families-2-5-6-7-prereg-skeletons.md)). Pure kernels over the 5m panel
  aligned to the daily clock (S2b). In-session returns only, so the overnight gap never enters. No tick
  data or quotes.
- **Looks:** 2 members x 2 tier panels (point in time and core) at h 5 = 4 series, on vintage_1.
  `regime_volatility` disclosure.
- **Build:** the kernels are missing but small.
- **Data gate, all true before registration** (written 2026-11-15). Do not take conditions 1 to 7 as met;
  recheck each. Ledger 2026-12-19a moved the tier floors to $10M enter and $5M exit, keeps $25M and $12.5M
  only as the `book_eligible` flag for promotion, and makes the widened tier a new universe that is not yet
  rebuilt (it waits for the 442 counted read). The 5m data gate is pending. Condition 8 is open (todo 583).
  1. The 5m tier rule in force is adopted (`docs/plans/2026-11-15-stage2-5m-tier-and-intraday-universe.md`
     as changed by ledger 2026-12-19a), with its writer rule id.
  2. `universe_membership` is built with `tier_5m` (migration 597) and the member and tier counts by year
     are shown to the owner. Design expectation: about 1,313 tier members at a typical month-end (571 to
     2,539), 5,525 names ever in the tier.
  3. The measured 5m cost estimate is recorded before the first tier load (rows and feature-compute time
     per name-year, and disk), taken on current names. Planning figures to beat or revise: 46k
     whole-history name-years, 0.6 to 0.9 billion 5m rows.
  4. The tier's 5m is loaded from the Massive minute archive through the load engine with the per-year
     compare gate, and the corpus 5m data gate passes with `corpus_universe(conn, intraday=True)`; non-tier
     names carry no 5m term.
  5. 5m sessions per tier name-year pass `max_missing_session_fraction` (0.01) and each session's bar share
     passes `min_session_bar_fraction` (0.9). Massive emits no bar for a bucket without trades and the
     loader never fills: the registration reports per-name valid-session share and masks, never fills.
  6. One consolidated volume and price basis over 5m, checked as in the family 10 draft section 6 items 2
     to 4, on 5m rows.
  7. The 5m reader is declared per timeframe, `check_ic_universe_aligned` passes, and both panels exist,
     each member a counted series on each.
  8. Todo 583 (HMM regime outputs NULL on whole names) is fixed before any regime disclosure.
- **Costs** (never in the statistic, never a gate on registration): weekly full turnover makes this the
  one family where costs bind. The halved prior is about 9.5 bp a week; a long-short book turning over
  weekly pays two legs times two crossings of the half-spread. Measured open-window quoted half-spreads
  (ledger 2026-12-19a, three quote days) are about 21 to 25 bp for names of $10M to $100M a day, 16.8 bp
  for $100M to $250M and 7.6 bp above $250M, so (derived) the round of crossings costs about 30 bp a week
  even in the largest names and 84 to 100 bp in the $10M to $100M range. The 2026-11-15 note's 6 to 20 bp
  rested on 1.5 to 4.9 bp intraday-name estimates and understates it. Register after the data gate passes
  without waiting for costs, but state the measured spreads for the book's execution window, its turnover
  and the break-even arithmetic in the registration. A detection most likely fails promotion unless a
  pre-declared buy-hold band cuts turnover (Novy-Marx and Velikov 2016); adding the band later is its own
  counted look. This is why the family ranks low on S.
- **Seen data to disclose:** `jump_diffusion_decomposition` is DEAD (jump ratio added no partial IC beyond
  `garch_ratio` and `hurst`; a per-symbol test on a SPY 15m pilot, not a cross-sectional weekly one);
  corpus `ret_skew_z` has seen IC; todo 445's counted 5m look (run 2026-09-28: 240 features at 2 horizons
  on 233 `compute_eligible` names, 2016-01-01 to `oos_start`, 176 of 480 cells BH-significant, only
  `ret_autocorr_1` and `sweep_detected` clearing the cost hurdle) read 5m-derived features on this panel.
  The seen-name holdout applies.
- **Ledger:** the registration takes the next free methodology-change entry id, written before any
  real-data result, with 4 series.
- **Kill:** not in the StepM rejection set, or net expectation at or below zero after the measured spreads.

### 7. `generated_family` grammar (todo 440)

- **Hypothesis:** a registered grammar over daily OHLCV, with in-fold selection, finds timing the named
  families miss.
- **Looks:** one attempt per grammar configuration and panel, so about 2 series: the cheapest in looks
  per idea screened.
- **Cost:** the largest build (lazy enumeration, per-fold sufficient statistics) and a long heavy slot.
- **Prior:** none, by design.
- **Kill:** the in-fold selection must be fixed before the panel is read; a failed battery at the grammar
  size refuses the run.

### 8. Spread family (todo 559)

The owner reopened it, and the frozen verdict stands (0 of 6 ETF pairs, 0 of 471). It needs the
time-series construction (todo 548 part B), which the runner lacks (R1 only). p is low because the
mechanism was tested and failed in another vehicle. It ranks above 9 only because its build also
unlocks style spreads.

### 9. Regime-conditioned selection

This needs the S7 regime slot (todo 548 part A) and a base book. The prior is poor (0 of 270
persistence cells in the earlier work, which is not evidence now but is the only reading). Run it
only once a base book exists.

## Checked and not proposed

- Removed systems: nothing here uses `AlphaEngine`, an ensemble or alpha score, the v2.x signal path,
  or the I8 LLM stack. News is counts only.
- Short volume (2024-02 onward): too short a span to test in vintage. Park it for a forward-span
  disclosure.
- Float, ratios and the Massive statements: latest-known and overwritten without notice, never a
  point-in-time source. Unusable for history.
- Options: `options_contracts` is the contract list without prices, so implied measures are not testable.
- Old families (daily residual, H-C seasonality, family 9, family 10, H-B as run): no result of theirs
  is evidence. A member reused here is a new attempt and discloses that it was seen.
- Midterm or political regime: forward-only by its own design
  (`docs/ideas/signal-political-policy-regime.md`). It takes no vintage look.

## Before any of these runs

1. The post-sweep sequence (plan 2026-12-04) reads the counted answer first. Nothing here is chosen
   from that interim read.
2. Shared runner work: todo 669 (the h5 1d feature route), 586 (the failing battery cells) and 588
   (admission holes).
3. Per family:
   - a preregistration with members, signs, horizon and panels;
   - the no-look checks above;
   - a ledger entry with its n_looks before the first look;
   - the forward source named for promotion.
4. Carried gates (published-prior list and backlog, 2026-11-15):
   - the clean-data rule lifts and the S1 vintage is regenerated from the rebuilt tables;
   - the data gate passes for the scope the test reads;
   - the preregistration states its universe as of t, the seen-data disclosures, its look count, its
     costed construction for promotion and a synthetic power check against StepM at the selection
     universe's size;
   - executable targets only, `ln(open[T+N+1] / open[T+1])` from `panel.forward_returns`; daily clock or
     slower.

## Published priors: rules for reading them

Carried from the published-prior shortlist (research lane R1, 2026-11-15, checked then against ledger
sections 1 to 5). No real-data number exists for any hypothesis below; each enters only as a
preregistered family member or S7 variant, counted under E18 and E21. "Published" is what a cited paper
reports (abstract level unless stated); "our inference" is unverified.

- Every published number is a prior to count, never an expected result.
- Discounts: across 97 predictors, portfolio returns are 26% lower out of sample and 58% lower after
  publication (McLean and Pontiff 2016; the authors read the 26% as an upper bound on data mining). With
  microcaps controlled (NYSE breakpoints, value weights), 65% of 452 anomalies fail a t of 1.96, including
  96% of the trading-frictions category, and replicated ones are smaller than first reported (Hou, Xue and
  Zhang 2020). Anomalies with monthly turnover below about 50% mostly keep significant net spreads once
  built to reduce costs; few with higher turnover do (Novy-Marx and Velikov 2016).
- Our inference: the universe is large and mid caps plus ETFs, so the value-weighted replication numbers
  are the relevant prior. A working haircut on any published spread is one half, before costs.
- Ranking rule used (Musk step 1 first): rank high what runs on held data, fits an existing construction
  (R1, daily clock), turns over slowly and adds few series.
- Costs: measured quoted half-spreads by dollar-volume bucket are in ledger 2026-12-19a (open window about
  21 to 25 bp from $10M to $100M a day, 7.6 bp above $250M; all-day levels are lower). The earlier 1.5 to
  4.9 bp figures (ledger family 1 row) are for the intraday names and understate the wider universe. Each
  preregistration states the spread of its own execution window and its turnover before a costed
  construction.
- A `regime_volatility` disclosure is conditional on todo 583 (HMM outputs NULL on whole names in the 1d
  rebuild); until it is fixed a family reports no regime split rather than one over a partial panel.
- Look counts are members times declared horizons, declared before any run. A horizon of 21 sessions or
  more for a book needs the horizon-tied lag (todo 547, now carried by todo 669) and its own certificate.
- Already covered when the list was written, so not proposed: intraday periodicity (family 1), first to
  last half hour (1b), overnight versus intraday (2), lead-lag (3), short-term reversal (4), period-end
  marking and flows (5, 6), index reconstitution (7), options expiry (8), 52-week anchoring (9), volume
  and order-flow corpus members (10), residual and industry momentum (11), the grammar (12), style-spread
  factor momentum and the participation state, microstructure spread proxies, the dividend event family,
  PCA residual reversion and the reopened spread family. No owner idea was retired.

Related idea documents: `base-feature-scouting-and-the-research-ladder.md`,
`signal-scoped-regime-states.md`, `signal-participation-state-style-spreads.md`,
`signal-sensitivity-regime-interaction-primitives.md`, and the plan
`docs/plans/2026-11-09-regime-conditional-and-incremental-ic.md`.

## Published-prior detail

### Information discreteness and residual momentum

- **Statement:** among names with similar 12-1 residual momentum, those whose formation return arrived as
  many small same-sign days (continuous information) continue more than those whose return came in a few
  large days.
- **Published:** momentum falls monotonically from 5.94% for continuous-information stocks to -2.07% for
  discrete ones with similar formation returns; media coverage goes with discrete information (Da, Gurun
  and Warachka 2014). `ID = sign(PRET) x (%negative days - %positive days)` over the formation window. The
  effect sits at low ID, so the modifier is continuity, `-ID`.
- **Data:** 1d bars with `panel.total_return`. No news count is used, so the media channel is untested
  (vendor news facts under [news attention](#3-news-attention)).
- **Construction:** M1 (12-1 residual momentum) times a centered cross-sectional rank of `-ID`, on S1
  residual daily returns. Our inference on both parts: the paper sorts on ID within momentum groups and
  uses raw returns; the product on residuals is our transfer and is labelled as such.
- **Universe and span as first designed:** those of the daily residual family (`daily_unseen`, panel from
  2005-01-03, scored from 2007-03-01); restated at its own preregistration.
- **Looks:** 1 series at h = 5, 2 with h = 21. `regime_volatility` disclosure only.
- **History and next step:** it was added to the daily residual family as M3 (amendment A2) and dropped
  by amendment A4 (ledger 2026-11-21c) after its battery cell exceeded the size bound in three independent
  blocks; no look was spent. It may return only as its own later family with its own battery,
  preregistered before it runs. The parked form is
  `docs/plans/archive/2026-12-18-information-discreteness-momentum-prereg-draft.md`, which holds the current
  gates. No new kernel beyond a rolling count of signed days.
- **Decay and overlap:** widely circulated, so expect post-publication decay; turnover is that of monthly
  momentum. It modifies M1, so its series is highly correlated with M1's; StepM's joint bootstrap prices
  that.

### Low-risk members on the residual target (H-B)

- **Statement:** names with high recent maximum daily return, high residual volatility or high market beta
  earn lower subsequent residual returns.
- **Published:** the lowest minus highest MAX decile earns over 1% a month, and adding MAX reverses the
  negative idiosyncratic volatility relation (Bali, Cakici and Whitelaw 2011). High idiosyncratic
  volatility names earn very low returns (Ang, Hodrick, Xing and Zhang 2006). Low-beta assets earn
  positive risk-adjusted returns across asset classes, and the factor does poorly when funding tightens
  (Frazzini and Pedersen 2014); part of the support comes from the non-standard beta estimator
  (Novy-Marx and Velikov 2022).
- **Against:** 96% of the trading-frictions category fails under value weights. Our inference: expect a
  small effect in large caps; the case for testing is that it is cheap and low turnover.
- **Data and construction:** three members sharing a lottery-demand and leverage-constraint mechanism,
  the stored columns of the 584 batch (`docs/plans/2026-10-28-pre-rebuild-feature-additions-draft.md`):
  `max_daily_return` (a pure function of own bars; a research-layer copy would be a second definition),
  `idiosyncratic_volatility` (residual std against the fixed market series over
  `feature.idiosyncratic_volatility.window`, default 21; an S1-residual variant would be a separate counted
  member) and `equity_beta_z` (one rolling OLS estimator and one `feature.factor_beta.window` seed, never a
  second definition). No new kernel. SCH industry groups only if an industry-neutral form is declared up
  front. No book-leverage or funding-liquidity data beyond the stored FRED funding rates.
- **S1 interaction (our inference):** S1 removes factor return variation but keeps a name's mean residual,
  so a CAPM-style alpha survives; the PCs may partly span a low-risk factor, which the preregistration
  checks through the book's PC loadings.
- **Looks:** 3 series at h = 5, 6 with h = 21. `regime_volatility` disclosure. One preregistered S7 variant later, the funding state from
  the stored credit and funding series, counted separately.
- **Overlap to disclose:** the three columns' IC cells in the level 1 sweep (todo 601) are counted cells of the same
  selection universe; corpus `downside_deviation` and the volatility columns have seen IC; this family
  supersedes the volatility part of the ledger's never-tested cross-sectional relative-value row.
- **Crowding (our inference):** likely, mostly on the long side; a residual book holds both sides.
- **Current gates:** `docs/plans/archive/2026-12-18-low-risk-family-prereg-draft.md`.

### Same-calendar-month return seasonality (H-C)

- **Statement:** a name's average return in the same calendar month over prior years predicts its return in
  that month this year.
- **Published:** same-month returns persist across up to 20 annual lags, independent of size, industry,
  earnings and dividends (Heston and Sadka 2008). A same-month strategy earned about 13% a year in sample,
  with similar seasonalities in anomalies, commodities and country indices, and different seasonality
  strategies are only modestly correlated (Keloharju, Linnainmaa and Nyberg 2016). Seasonal effects are
  offset by reversals over the rest of the year, pointing to temporary mispricing (the same authors, 2021).
- **Data:** 1d bars with `panel.total_return` from 2005-01-03; dividends from `dividend_event_coverage`
  only (outside it unknown, never zero).
- **Lookback, pinned:** annual lags 1 to 5, never swept. First usable signal January 2010, about 190
  monthly cross-sections. Our inference: the effect is at each annual lag, so the first five carry it; a
  10-year lookback would leave about 11 years.
- **Construction:** two members, the same-month mean over lags 1 to 5 and the other-months mean over the
  same lags (the paper's control, which tends to reverse), constant within the month, scored daily.
- **Looks:** 2 series at h = 5; h = 21 after todo 547 (now in todo 669). No regime split beyond disclosure; the effect is a calendar mechanism.
- **Cheapest first test:** a kernel on monthly aggregated returns from the 1d panel; no new data.
- **Overlap:** January and quarter-end months overlap families 5 and 6; report the result with them
  excluded as a disclosure. It is not family 1, the intraday same-slot pattern. An earlier registration
  (ledger E23) is void (ledger 2026-12-03b).
- **Crowding (our inference):** moderate; published and replicated, monthly rebalance.

### High-volume return premium

- **Statement:** a name whose volume over the last day or week is unusually high against its own recent
  history rises over the following month; unusually low volume precedes declines.
- **Published:** not explained by return autocorrelation, announcements, market risk or liquidity; the
  authors attribute it to a visibility shock (Gervais, Kaniel and Mingelgrin 2001). The working paper
  reports it stronger when the volume shock comes without an extreme return.
- **Data:** 1d volume under the volume basis guard (todos 555, 560, 563). Canonical 1d is Massive through
  the archive end and Alpaca after it, so the vendor seam sits in the forward span, where a 50-session
  window straddling it is checked for a basis shift before confirmation. Trade count would sharpen it but
  is not stored; do not wait.
- **Construction:** last-session volume rank inside its trailing 50-session window, and the 5-session
  version, each orthogonalized to the same-window return.
- **Looks:** 2 series at h = 5, 4 with h = 21. `regime_volatility` disclosure.
- **Cheapest first test:** members of the daily volume-shock family (family 10).
- **Seen data to disclose:** `volume_pct` (todo 304, expanding percentile rank of `rel_volume`) is DEAD as
  a per-symbol regime, a conditioning test but a seen look on the same quantity; H-A
  `extreme_volume_divergence` FAILED (15m, within symbol); corpus `volume_z` and `rel_volume` have seen IC.
- **Crowding:** unknown; no replication was verified. Turnover is weekly.

### Volatility scaling of the momentum member

- **Statement:** scaling the residual momentum member by the inverse of its own recent realized variance
  improves its risk-adjusted payoff; separately, momentum pays less after market declines and in
  high-variance rebounds.
- **Published:** scaling momentum by trailing realized variance largely removes its crashes and roughly
  doubles its Sharpe ratio (Barroso and Santa-Clara 2015). Crashes occur in panic states, after declines
  with high volatility, when the loser leg behaves like a written call on the market (Daniel and Moskowitz
  2016). Profits concentrate after positive lagged three-year market returns (Cooper, Gutierrez and Hameed
  2004). Against: across 103 strategies, volatility-managed versions have a higher gross Sharpe for only
  53 (8 significant), and real-time mean-variance combinations including them do worse for 72 (Cederburg,
  O'Doherty, Wang and Yan 2020); a secondary summary lists momentum among the cases helped.
- **Against, locally:** the regime-conditional record is poor (0 of 270 persistence cells, earnings season
  0 of 249). The residual member already removes most crash exposure by construction (Blitz, Huij and
  Martens, cited by its draft). Our inference: 2005 to 2025 holds about three bear-and-rebound episodes
  (2008-09, 2020, 2022), far too few for the conditioning variants to have power.
- **Construction:** the scaling variant is a construction-rule change inside one book and needs only a
  base book. The conditioning variants are S7 regime-slot variants (todo 548), each counted, and enter
  through the ledger's existing regime-conditioned combiner row, not a new one.
- **Looks:** 1 for scaling; later 3 in total, adding the conditioning pair only after an episode count
  shows power. **Cheapest first test:** a synthetic power check at three episodes; expect a refusal and
  record it.

### Stock-bond rebalancing pressure on the index

- **Statement:** when equities have drifted overweight in a 60/40-style mix, the index falls the next day
  as rule-based rebalancers sell; month-end calendar rebalancing gives a slower version.
- **Published:** when stocks are overweight, funds sell stocks and buy bonds and equity returns fall 17 bp
  over the next day; estimated cost about $16 billion a year (Harvey, Mazzoleni and Melone 2025). The AFA
  version separates a threshold signal (intra-month) from a calendar one (month-end). The abstract gives
  one bp figure, not one per signal: read the per-signal estimates from the paper's tables before a
  preregistration cites them.
- **Data:** panel SPY and a long-history Treasury ETF, 1d. Our inference: the paper's next-day return is
  probably close to close; the open-to-open target may lose part of it, and the preregistration states
  which window the effect needs.
- **Construction:** a market-level time series (todo 548). One session horizon.
- **Looks:** 2 series (threshold, calendar). **Overlap:** the calendar member overlaps families 5 and 6
  and declares it. **Decay:** likely high; the paper's point is that others already trade ahead of the
  flow.

### Treasury auction cycle in Treasury ETFs

- **Statement:** Treasury prices fall in the days before an auction and recover after it, although timing
  and size are announced in advance.
- **Published:** Lou, Yan and Zhang (2013), tied to dealers' limited risk capacity and slow investor
  capital.
- **Data:** Treasury ETF 1d bars (TLT, IEF, SHY; confirm onboarding at spec time). The auction calendar is
  not captured: a small public schedule series in the economic series layer, with announcement date as
  availability time.
- **Construction:** event-time series on a few ETFs, 1 to 5 sessions around each auction (todo 548 and the
  schedule capture). **Looks:** 1 to 2 series. **Decay (our inference):** moderate; capacity-bound with
  tiny ETF spreads, but futures arbitrageurs already trade the cycle.

### Aggregate short interest as a market-wide regime input

- **Statement:** high aggregate short interest predicts low market returns; our inference, not tested by
  the paper, is that it may therefore condition cross-sectional members as a regime input.
- **Published:** it beat many popular predictors in and out of sample, annual R-squared about 13% (Rapach,
  Ringgenberg and Zhou 2016).
- **Data:** per-name short interest is captured and dated by FINRA publication (todo 736); the aggregate
  also needs shares outstanding by date, not verified as held.
- **Construction:** one S7 state variant after a base book exists. **Looks:** 1.

## Declined on published evidence

Do not spend a look on these without new evidence.

- **Pre-FOMC drift:** large pre-announcement equity returns from 1994 to 2011 (Lucca and Moench 2015),
  which essentially disappeared after 2015 (Kurov, Wolfe and Gilbert 2021). The forward span would test a
  dead effect. The calendar entry stays in the macro context layer as a schedule series for disclosure.
- **Post-earnings announcement drift:** began disappearing from non-microcap stocks in 2001 and was gone by
  2006 (Martineau 2022), though later work disputes the full demise. Without microcaps the prior is near
  zero; keep only the announcement premium. (The owner also retired the drift member: no point-in-time
  EPS.)
- **Market timing from the stored macro series:** standard equity premium predictors did poorly in and out
  of sample and were unstable (Welch and Goyal 2008); in a 2024 re-test more than a third of newer
  variables lost even in-sample significance (Goyal, Welch and Zafirov 2024). Credit, rate and funding
  series stay conditioning states, never direct market-return predictors.
- **Market-level intraday momentum:** the first half hour predicts the last on the index (Gao, Han, Li and
  Zhou 2018). Already covered: `retail_immediacy_provision` found ordinary intraday momentum everywhere and
  family 1b holds the residual form.

## Sources for the published priors

| Source | Venue | URL | Used for |
|---|---|---|---|
| Amaya, Christoffersen, Jacobs, Vasquez (2015), Does realized skewness predict the cross-section of equity returns? | Journal of Financial Economics 118(1) | https://econpapers.repec.org/RePEc:eee:jfinec:v:118:y:2015:i:1:p:135-167 | queue family 6 |
| Ang, Hodrick, Xing, Zhang (2006), The cross-section of volatility and expected returns | Journal of Finance 61(1) | https://econpapers.repec.org/RePEc:bla:jfinan:v:61:y:2006:i:1:p:259-299 | low risk |
| Bali, Cakici, Whitelaw (2011), Maxing out: stocks as lotteries and the cross-section of expected returns | Journal of Financial Economics 99(2) | https://econpapers.repec.org/RePEc:eee:jfinec:v:99:y:2011:i:2:p:427-446 | low risk |
| Barroso, Santa-Clara (2015), Momentum has its moments | Journal of Financial Economics 116(1) | https://econpapers.repec.org/RePEc:eee:jfinec:v:116:y:2015:i:1:p:111-120 | volatility scaling |
| Bollerslev, Li, Zhao (2020), Good volatility, bad volatility, and the cross section of stock returns | Journal of Financial and Quantitative Analysis 55(3) | https://ideas.repec.org/a/cup/jfinqa/v55y2020i3p751-781_2.html | queue family 6 |
| Cederburg, O'Doherty, Wang, Yan (2020), On the performance of volatility-managed portfolios | Journal of Financial Economics 138(1) | https://econpapers.repec.org/RePEc:eee:jfinec:v:138:y:2020:i:1:p:95-117 | volatility scaling |
| Cooper, Gutierrez, Hameed (2004), Market states and momentum | Journal of Finance 59(3) | https://academicnewsletter.sufe.edu.cn/info/361185 | volatility scaling |
| Da, Gurun, Warachka (2014), Frog in the pan: continuous information and momentum | Review of Financial Studies 27(7) | https://econpapers.repec.org/RePEc:oup:rfinst:v:27:y:2014:i:7:p:2171-2218. | discreteness |
| Daniel, Moskowitz (2016), Momentum crashes | Journal of Financial Economics 122(2) | https://econpapers.repec.org/RePEc:eee:jfinec:v:122:y:2016:i:2:p:221-247 | volatility scaling |
| Frazzini, Lamont (2007), The earnings announcement premium and trading volume | NBER Working Paper 13090 | https://www.nber.org/papers/w13090 | queue family 2 |
| Frazzini, Pedersen (2014), Betting against beta | Journal of Financial Economics 111(1) | https://econpapers.repec.org/RePEc:eee:jfinec:v:111:y:2014:i:1:p:1-25 | low risk |
| Gao, Han, Li, Zhou (2018), Market intraday momentum | Journal of Financial Economics 129(2) | https://econpapers.repec.org/RePEc:eee:jfinec:v:129:y:2018:i:2:p:394-414 | declined |
| Gervais, Kaniel, Mingelgrin (2001), The high-volume return premium | Journal of Finance 56(3) | https://ideas.repec.org/a/bla/jfinan/v56y2001i3p877-919.html | high volume |
| Goyal, Welch, Zafirov (2024), A comprehensive 2022 look at the empirical performance of equity premium prediction | Review of Financial Studies 37(11) | https://econpapers.repec.org/RePEc:oup:rfinst:v:37:y:2024:i:11:p:3490-3557. | declined |
| Harvey, Mazzoleni, Melone (2025), The unintended consequences of rebalancing | NBER Working Paper 33554 (also SSRN 5122748) | https://www.nber.org/papers/w33554 | rebalancing pressure |
| Heston, Sadka (2008), Seasonality in the cross-section of stock returns | Journal of Financial Economics 87(2) | https://academicnewsletter.sufe.edu.cn/info/357254 | seasonality |
| Hou, Xue, Zhang (2020), Replicating anomalies | Review of Financial Studies 33(5) | https://econpapers.repec.org/RePEc:oup:rfinst:v:33:y:2020:i:5:p:2019-2133. | discount |
| Keloharju, Linnainmaa, Nyberg (2016), Return seasonalities | Journal of Finance 71(4) | https://econpapers.repec.org/RePEc:bla:jfinan:v:71:y:2016:i:4:p:1557-1590 | seasonality |
| Keloharju, Linnainmaa, Nyberg (2021), Are return seasonalities due to risk or mispricing? | Journal of Financial Economics 139(1) | https://econpapers.repec.org/RePEc:eee:jfinec:v:139:y:2021:i:1:p:138-161 | seasonality |
| Kurov, Wolfe, Gilbert (2021), The disappearing pre-FOMC announcement drift | Finance Research Letters 40 | https://ideas.repec.org/a/eee/finlet/v40y2021ics1544612320315956.html | declined |
| Lou, Yan, Zhang (2013), Anticipated and repeated shocks in liquid markets | Review of Financial Studies 26(8) | https://econpapers.repec.org/RePEc:oup:rfinst:v:26:y:2013:i:8:p:1891-1912 | auction cycle |
| Lucca, Moench (2015), The pre-FOMC announcement drift | Journal of Finance 70(1) | https://econpapers.repec.org/RePEc:bla:jfinan:v:70:y:2015:i:1:p:329-371 | declined |
| Martineau (2022), Rest in peace post-earnings announcement drift | Critical Finance Review 11(3-4) | https://nowpublishers.com/article/Details/CFR-0122 | declined |
| McLean, Pontiff (2016), Does academic research destroy stock return predictability? | Journal of Finance 71(1) | https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2156623 | discount |
| Novy-Marx, Velikov (2016), A taxonomy of anomalies and their trading costs | Review of Financial Studies 29(1) | https://www.nber.org/papers/w20721 | discount, queue family 6 |
| Novy-Marx, Velikov (2022), Betting against betting against beta | Journal of Financial Economics 143(1) | https://pure.psu.edu/en/publications/betting-against-betting-against-beta/ | low risk |
| Rapach, Ringgenberg, Zhou (2016), Short interest and aggregate stock returns | Journal of Financial Economics 121(1) | https://econpapers.repec.org/RePEc:eee:jfinec:v:121:y:2016:i:1:p:46-65 | aggregate short interest |
| Welch, Goyal (2008), A comprehensive look at the empirical performance of equity premium prediction | Review of Financial Studies 21(4) | https://econpapers.repec.org/RePEc:oup:rfinst:v:21:y:2008:i:4:p:1455-1508 | declined |

Verification note: every source was confirmed through search results (bibliographic record and abstract); full texts were not read. Figures quoted are abstract-level: the McLean-Pontiff 26% and 58% from the SSRN abstract, the Harvey-Mazzoleni-Melone 17 bp and $16 billion from the NBER abstract (the threshold and calendar split is from the AFA version's description). Exceptions: the Gervais-Kaniel-Mingelgrin non-extreme-return point is from the working-paper version, and the Cederburg et al. note on momentum is from a secondary summary. Recheck each against the paper before it enters a pre-registration.

## Refresh checks for the older families

From the ranked backlog (indicagent-65 for the lead, 2026-11-15). Its ranking predates the 2026-12-03
reset and orders nothing; what follows is what a refresh of these items must carry. No result cited here
is evidence (ledger 2026-12-03b). Data facts behind it (stage 2 preregistration,
`docs/plans/2026-11-13-stage2-universe-preregistration.md`): 1d for every member from 2003-09-10, about
4,150 members at a typical month-end (2,947 to 6,041), 16,045 securities ever, two panels for every test
(point in time and constant core). The 2003 to 2007 close convention needs a third witness (todo 610)
before those years feed a daily test.

### Residual short-term reversal (family 4, todo 423)

- What is registered: `reversal_21` (21 sessions) at h 5, inside the daily residual family
  (`docs/plans/2026-10-27-daily-residual-momentum-reversal-prereg.md`). The two 5-session members
  (`reversal_5` and `reversal_5_skip1`) were dropped by amendment A3 (2026-11-18): the battery's statistic
  over-rejects for them. The frozen family (amendment A5, ledger 2026-12-03h) is
  `residual_momentum_12_1`, `residual_momentum_12_1_z` and `reversal_21`, six attempts over a primary and a
  price-only spec; the core panel is not registered. No new preregistration.
- Disclose: the 2026-09-13 TSMOM screen found a consistently negative `ctf_momentum` IC, which is
  short-term reversal territory (ledger section 5); exclude that screen's 231 names and window from the
  evidence (the B1 holdout). No recorded null.
- Requirement: the cheapest S1 residual member that shows whether the residual cross-section carries a
  short-horizon edge; it doubles as the control for residual momentum. Declare the overlap with family 11.
- Published, cited via todo 423 and not rechecked: Jegadeesh (1990), Lehmann (1990). Our inference: the
  effect is largest in small illiquid names and turns over fastest, so the costed construction, not the
  IC, is the binding question; the stage 2 floor of $1M median dollar volume sharpens that.

### 52-week-high anchoring (family 9)

- Disclose: the pooled corpus IC look (ledger section 5) found `high_52w_dist` at -0.058 at 1d h10 with 0
  or 1 of 227 names FDR-passing, the opposite sign to George and Hwang (2004), and
  `bars_since_high_fast_xs_ls_h5` is DEAD (net negative, 2026-09-11). State the expected sign before any run.
- Requirement: one test of whether position inside the 52-week range predicts beyond residual momentum.
  The seven pending members collapse to the George and Hwang ratio over 252 sessions; the stored columns
  are not read (price only, partial-window warmup).
- Data: 1d with `panel.total_return`; a price-only high manufactures a false signal on high-yield names
  (guard in `tests/unit/research/test_dividends.py`). 1 member, 2 series at h 5. Overlap with reversal and
  discreteness is high. Void draft: `docs/plans/2026-11-15-family9-52week-high-prereg-draft.md`.

### Industry momentum and daily sector lead-lag (family 11 remainder, todo 441)

- Residual momentum is the section 2 reopen of the TSMOM FAIL; the pairs-based forms are DEAD and closed.
  Todo 441's sector lead-lag leg is the 5m or 15m family 3, while ledger family 11 names a daily one.
- Requirement: does industry membership carry information the S1 sector residual removes. Delete the
  lead-lag leg first if classification does not cover dead names (11 sectors add 1 to 2 series and no
  breadth).
- Open check: the stage 2 documents do not state that dead-name securities get a point-in-time
  classification. 3 series at h 5.

### Dividend month premium and ex-dividend day pricing (corporate-action row, todo 428)

- Idea, not queued. Overlaps families 5 and 6 on calendar structure and says so.
- Requirement: one monthly indicator (expected dividend month from the name's own past payments) against
  the S1 residual. Ex-dividend day pricing has too few series and too much cost sensitivity and stays a
  disclosure item.
- Data: `dividend_events_reconciled` and split history. Outside `dividend_event_coverage` dividends are
  unknown, never zero, so the panel is the covered names, a survivor-leaning subset the registration
  discloses. 1 to 2 series, monthly horizon.

### Notes the status rows do not carry

- Trade count and average trade size: never stored (`ohlcv_raw` holds OHLCV only); capture is a schema
  change before any test.
- Cross-sectional rank columns (`momentum_rank_z`, `volatility_rank_z`, `volume_rank_z`): the S1 panel
  already applies the rank, so likely redundant (confirm in todo 558).
- Microstructure spreads and Amihud illiquidity: the kernels serve costs first; as features they sit in the
  weakest published category.
- Period-end families 5 and 6: a few dozen period ends a year, so a power check decides.
- Intraday volume and order flow (`up_vol_ratio_fast`, `ofi_z`, `obv_z`, `mfi_slow`): weak per-feature
  support; needs its own step 0 (residual effective n at 5m and 15m).
- Model classes (convolutional raw window, TimesFM features, ML on residuals, nonlinear combiner N1) are
  not hypotheses; they enter as S7 variants after a baseline book.
- Macro context and political regime: macro point in time is todo 482, and few independent events limit
  power.
- ETF-to-constituent lead-lag (family 3): needs a constituent map and a 5m to 1h clock, which conflicts
  with no hyper-trading at fast horizons.
- Extended-hours tape family: must position against family 2's overnight leg.
- Overnight versus intraday (family 2): the 2026-10-29 run found no member significant in the
  preregistered direction and the owner ruled it not evidence (incomplete data), so a refresh is a
  re-registration on the rebuilt table.
- Survivorship, sequential confirmation, book-stage risk measures, parameter search and agent harness ideas
  are in `platform-blueprint.md` section 14.

## Holding horizon and entry and exit timing study

Idea 2026-12-22, run under todo 832. Owner origin, typed to the chief between 02:00Z and 02:06Z on 12-22:
"we wouldvwant to pptimize holding times and entry or ecot times as well ibdont know if we everboptimized
the hold horizons". A request to design the study; nothing is charged while the hold stands.

**Known** (chief's search and lead's check, not a full audit):

- Family 1 exit and entry timing was read once on a small grid (iteration 4, 2026-09-29).
- Corpus IC was flat per square-root horizon at 10 sessions. Single features were measured at 1, 5, 21 and
  63 sessions in the counted 1d sweep (ledger 2026-12-16a; `alpha.ic_measure.horizons`), so a menu of long
  horizons is not blind to them and names that sweep in `informed_by`. That no book has been tested at 10
  sessions or more is unverified beyond a grep.
- The 442 book is a daily h = 5 book whose horizon was set by the path to the first book, not by a sweep.
- The IC term structure ranks features by horizon; it does not choose a book's holding period or time
  entries and exits inside a session.

**The grid, as it is declared:**

1. A fixed written grid before any run: holding horizons in sessions (for example 1, 2, 5, 10, 20, 40, 60)
   crossed with entry and exit slot offsets for the intraday-capable families (open, 15m offsets, close;
   the auction hold is the first instance).
2. Every cell is a counted look under E18; selection is Romano-Wolf StepM over the whole grid, never the
   best cell reported alone.
3. Executable returns only (market-on-open through `panel.forward_returns`); costs never enter the
   statistic, and promotion needs positive net expectation (the shortest horizons pay for turnover there).
4. Each new horizon needs its own attestation battery under the persistent overlap rule, about 35 hours a
   horizon on the current machine, so that cost gates the grid. Coverage checked 2026-12-23: StepM records
   cover plain attempts at 1, 5, 21 and 63 sessions, persistent attempts (what slow stored features need)
   at 5 only. A menu of 1, 5, 21 and 63 reuses more than 10, 20, 40 and 60 would.
5. The result is a horizon-and-timing surface per book, read once on search data before 2025-12-24 and
   never tuned afterwards. Only one frozen cell is confirmed forward, once; the grid never spends the
   unsearched span.

**Nested form** (2026-12-23): a fixed menu of holding periods in the spec, one picked inside each training
window, as the 442 draft picks its ridge penalty; the tested series is one attempt.

- It answers "does a book that chooses its own holding period earn more than zero", not "which period is
  best". The report hides per-horizon results; once a person or agent reads them, each is a charged look.
- It needs its own null battery with the choice inside the simulation, a memory and embargo covering the
  longest horizon on the menu, and one rule for scoring the switch between periods. The runner holds one
  horizon per book, so this is a build.
- Ruled form (todo 832): nested for slower books; the grid for `intraday_periodicity`
  (`docs/plans/archive/2026-12-22-holding-horizon-entry-exit-timing-prereg-draft.md`), where the question is the
  timing itself.

**Order:** after the 442 counted read, because every new horizon needs an attested battery and the heavy
slot is held until then. First cheap step with no battery: read the term structure already recorded at 1,
5, 21 and 63 sessions. A new horizon is a counted attempt (E21).

## Leveraged and inverse ETF pair decay

Idea 2026-12-10: short both legs and harvest the decay. Owner origin: the owner ran a strategy that stayed
short equal dollars of a long leveraged ETF and its inverse mirror, rebalanced daily at a fixed time.
Nothing is built. Data checks: todo 766; draft:
`docs/plans/archive/2026-12-10-leveraged-etf-pair-decay-prereg-skeleton.md`.

**Behavior.** A daily-reset fund with leverage L (negative for inverse) has log growth over a span of about
`L * r_index - (L^2 - L) / 2 * sigma^2`, so every such fund loses to variance drag, the inverse funds more
than the long ones at the same |L|. A 3x and a -3x fund on one index both decay in a choppy market.

**First question to settle on paper (derived, not measured).** With exactly opposite daily returns and an
equal-dollar short reset every day, first-order daily PnL is `-D * (r_bull + r_bear)`, zero before fees and
tracking error. Daily equal-dollar rebalancing therefore cancels the drag it is meant to capture, and any
return comes from something else:

- a rebalance time different from the funds' own reset at the close;
- tracking error and creation or redemption effects at the close;
- a hedge ratio that is not equal dollars (3x against 2x, or shares held fixed between rebalances, where
  drag accumulates);
- borrow rebate and financing, which this system does not hold.

The owner's actual rule (rebalance time, leg ratio, pair list, holding rule) decides which applies; it goes
into the preregistration before any real-data read.

**Fit with the system.**

- Pairs named: TQQQ/SQQQ, UPRO/SPXU and SPXS, SOXL/SOXS, FAS/FAZ, TNA/TZA, LABU/LABD, TMF/TMV, UVXY/SVXY,
  and SDS. Membership gaps are diagnosed (todo 766 part 1): the early exits come from vendor FIGI changes,
  so a leg continues under `SYM~<key>` instruments with a one-month hole at each change, and the bare SDS
  and TZA symbols are unrelated 2003 to 2005 stocks.
- The instrument tag registry has no leverage, inverse or pair-partner tag; the claim belongs there as
  human-set rows, never a hardcoded list (todo 766 part 2).
- A fixed rebalance time needs the intraday clock; market-on-open entry does not apply, so entry and exit
  prices come from a declared bar time (5m or 15m) through the research kernel.
- Costs gate promotion, not the search, but the strategy is cost dominated: the system holds no borrow cost
  or availability, so a net-of-cost promotion cannot be judged until it does. Disclose hard-to-borrow names
  and delistings (survivorship in both directions).
- A daily-rebalanced pair is high turnover; the owner prefers longer horizons, so test weekly and monthly
  rebalance variants of the same pair.
- The test must show the loss from a sustained one-way move when the shorts are not reset, reverse splits
  (frequent in these funds) and a fund liquidation.

**Next:** todo 766, then the owner's rule written into the preregistration. It counts against the look
budget like any family.
