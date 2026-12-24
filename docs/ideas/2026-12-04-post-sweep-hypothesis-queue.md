# Post-sweep hypothesis queue (idea, 2026-12-04)

**Status:** idea, not a registration; the status index below is current (2026-12-22), the ranking and notes after it are as of 2026-12-05 except where dated. Drafted by indicagent-61 for lead e2 at the owner's request
to ideate. No look is taken from this document. Every family below needs a preregistration and a
ledger declaration of its n_looks before its first real-data read (E21, E18). Priors cited are
published results or judgment, labeled "not evidence": counted testing restarted from zero on the
rebuilt corpus (ledger 2026-12-03b), so no earlier family result counts here.

## Every idea family and its status

The one list of ideas for testing (swept 2026-12-22; update the row in the commit that changes it). Status is one of not started, drafted, filed, running, read, parked, dropped, or unclear with the reason. Looks are what a ledger entry, preregistration or STATE records.

Shared context: the owner hold of 2026-12-22 stops every step that charges a look ([STATE](../../.planning/STATE.md)). All runs on the historical span share one StepM universe, vintage_1, holding the 1,896 counted 1d looks; counts before ledger 2026-12-03b are voided.


### Queued and drafted

| Idea | What it is | Status | What blocks it | Looks (declared or charged) | Doc or todo |
|---|---|---|---|---|---|
| Combined-feature ridge book | One book over every admitted daily feature, fitted walk-forward | running (attestation battery); registration entry not filed | E17 battery, then Part C, bind commit, owner registration; owner hold | 1 attempt, not yet charged (read at 1,897) | [todo 442](../../.planning/todos/pending/442-attempt1-single-family-and-pod-books-e17-memory-rule.md), [draft](../plans/2026-12-06-combined-feature-book-prereg-draft.md) |
| 1d IC sweep and selection read | Every stored 1d feature column tested, StepM selects | read | intraday records and their read still to run | 1,896 charged | [ledger](../plans/methodology-change-ledger.md) 2026-12-16a |
| Intraday IC sweep (1h, 15m, 5m) | The same sweep on intraday clocks | filed (looks declared, not run) | intraday data gate | declared 1h 1,044, 15m 1,560, 5m 1,566; no charge recorded | [todo 584](../../.planning/todos/pending/584-corpus-rerun-fix-manifest.md), [ledger](../plans/methodology-change-ledger.md) 2026-12-09b |
| Auction-to-auction hold | Hold the same-slot signal from one auction to the next | drafted; the step 1 open-price scan is read | todo 457 build after the 442 read; owner hold | 0 charged; declared 4 plus 2 restatement | [todo 801](../../.planning/todos/deferred/801-auction-to-auction-hold-register-and-run.md), [draft](../plans/2026-12-19-auction-to-auction-hold-prereg-draft.md) |
| 33-session auction restatement | Restate the opening-slot result at the opening cross | parked (owner: 2026 stays unseen) | rechecks use older days | covered by the row above | [STATE](../../.planning/STATE.md) |
| Entry, exit and names-per-side timing grid | Choose when to enter, when to exit and how many names, on one declared grid | drafted | 09:31 and 09:35 entries owed (minute data for them); kill test first; E17 chain; owner hold | 0 charged; 64 series declared, owed entries not counted | [draft](../plans/2026-12-22-holding-horizon-entry-exit-timing-prereg-draft.md) |
| Timing kill test | Check that the opening-slot weights do not already lose on 60 tape sessions | drafted | trades-only scan (heavy slot; the 60 tape days are pulled); ledger entry; owner hold | 0 charged; 2 declared | [draft](../plans/2026-12-22-timing-kill-test-prereg-draft.md) |
| Holding horizon for slower books | Test 1 to 60 session holds on the 442 book and later books | not started (block C of the timing draft, not charged by it) | each new horizon needs its own battery | none declared | [doc](holding-horizon-and-entry-exit-timing-study.md) |
| Daily residual momentum and reversal | Stock-specific momentum and short-term reversal on 1d | filed (frozen preregistration, not run) | gating-cell battery (todo 731) and the select_books refusal | 0 charged; 6 declared | [todo 441](../../.planning/todos/deferred/441-price-only-daily-families-931-names-prereg.md), [todo 731](../../.planning/todos/deferred/731-stepm-battery-daily-residual-gating-cells.md), [prereg](../plans/2026-10-27-daily-residual-momentum-reversal-prereg.md) |
| H-B low risk | Low-volatility names earn more per unit of risk | drafted | 442 first; todo 547 decision; E21 ruling | 24 sweep cells already in the 1,896 (8 a column, derived); 6 more declared | [todo 800](../../.planning/todos/deferred/800-idea-lane-prereg-drafts-register-and-run.md), [draft](../plans/2026-12-18-low-risk-family-prereg-draft.md) |
| Short interest (queue family 1) | Heavily shorted names, or rising short interest, earn less next month | parked, not retired (days to cover fails the null size check, 2026-12-23) | a statistic free of the numerator bias (section 1 below) | 0 charged; 4 declared | [todo 736](../../.planning/todos/deferred/736-short-interest-pit-table.md), [draft](../plans/2026-12-04-family1-short-interest-prereg-draft.md) |
| Earnings announcement premium (queue family 2) | Names earn a premium around earnings announcements | parked (underpowered at 36 quarters) | 8-K parser and event table; held text has gaps | 0 charged; 2 declared | [todo 742](../../.planning/todos/deferred/742-earnings-event-table-and-window-kernel.md), [draft](../plans/2026-12-18-earnings-announcement-premium-prereg-draft.md) |
| Post-earnings drift | Returns drift in the direction of the earnings surprise | dropped (owner retired the member) | no point-in-time EPS | none | queue section 2 below |
| News attention (queue family 3) | News days continue, no-news moves reverse | not started | news revision probe; no free feed after 2027-01-09 | 0; 4 planned | queue section 3 below |
| Fundamentals (queue family 4) | Profitable, low-accrual, cheap names earn more | parked (retired from the queue by the owner; lives as a charter) | no honest dating of statements | 0; 8 planned | [charter](2026-12-05-fundamentals-lane-charter.md) |
| Biotech net cash and runway (special situations) | Small biotechs priced near or below cash with a coming catalyst | drafted | universe ruling and owner confirmation | 0 charged; 24 declared in the draft | [idea](biotech-net-cash-runway.md), [draft](../plans/2026-12-05-special-situations-biotech-prereg-draft.md) |
| Cross-timeframe family | ctf_momentum and ctf_vwap_align on daily bars | drafted | heavy slot, pinning | 16 sweep cells already in the 1,896; 2 more declared | [todo 802](../../.planning/todos/deferred/802-ctf-family-register-and-run.md), [draft](../plans/2026-12-19-ctf-family-prereg-draft.md) |
| Cross-timeframe divergence (queue family 5) | An intraday read that disagrees with the daily read predicts the next days | drafted (skeleton) | intraday features; divergence kernel | 0; 4 declared | [skeleton](../plans/2026-12-05-families-2-5-6-7-prereg-skeletons.md) |
| Realized skewness and semivariances (queue family 6) | Skew of 5m returns over five days predicts the next week | drafted (skeleton) | intraday pin and kernels; turnover cost | 0; 4 declared; seen `ret_skew_z` IC to disclose | [skeleton](../plans/2026-12-05-families-2-5-6-7-prereg-skeletons.md), [note](2026-11-15-item5-realized-semivariance-readiness-note.md) |
| The machine proposes (systematic edge finding, owner 2026-12-05, asked again 2026-12-23) | A standing program: generate candidates, test them at scale with every look counted, propose new families | not started | build-ahead lanes after the 442 read; its first generated families run after the named families | 0; each proposal declares its own | [section below](#the-machine-proposes-owner-2026-12-05), [todo 603](../../.planning/todos/deferred/603-base-feature-scouting-and-data-adjacency-register.md), [todo 440](../../.planning/todos/deferred/440-generated-family-grammar-daily-ohlcv-931-names.md) |
| Generated grammar (queue family 7) | Machine search over a registered grammar of daily price and volume | drafted (skeleton); lazy enumerator on a wip branch | largest build; grammar registration | 0; about 2 planned | [todo 440](../../.planning/todos/deferred/440-generated-family-grammar-daily-ohlcv-931-names.md), [skeleton](../plans/2026-12-05-families-2-5-6-7-prereg-skeletons.md) |
| Spread and pair reversion (queue family 8) | Cointegrated or Kalman/OU spreads revert | parked (deferred; old verdict DEAD, reopened by the owner) | time-series construction (todo 548 part B) | 0; 4 planned | [todo 559](../../.planning/todos/deferred/559-cointegration-spread-family-preregistration.md) |
| Regime-conditioned selection (queue family 9) | Select members by regime state | parked (deferred) | S7 regime slot and a base book | 0; 4 planned | [todo 548](../../.planning/todos/deferred/548-style-spread-regime-slot-and-time-series-construction.md) |
| Rolling beta x volatility state | Beta preference flips between calm and turbulent states | drafted | runner state axis (todo 747); contrast ruling | 16 sweep cells already in the 1,896; 8 more declared | [todo 800](../../.planning/todos/deferred/800-idea-lane-prereg-drafts-register-and-run.md), [draft](../plans/2026-12-18-rolling-beta-regime-interaction-prereg-draft.md) |
| Information discreteness x residual momentum | Momentum built from many small moves lasts longer | parked | own battery pass and determinism proof | 0; 1 series parked | [draft](../plans/2026-12-18-information-discreteness-momentum-prereg-draft.md) |
| Leveraged ETF pair decay | Short both a leveraged ETF and its inverse | drafted (skeleton) | membership gap and leverage tag (todo 766); open fields | none charged; count open | [idea](leveraged-etf-pair-decay.md), [skeleton](../plans/2026-12-10-leveraged-etf-pair-decay-prereg-skeleton.md) |
| 15m and 5m book certificates | Certify books on intraday clocks so families can run there (route, not a signal) | drafted | five owner questions (todo 748) | certificates add none | [todo 748](../../.planning/todos/deferred/748-15m-and-5m-book-certificates.md), [draft](../plans/2026-12-06-multiclock-book-certificates-prereg-draft.md) |

### Older families to refresh or first run

Family numbers F are the verdict ledger's; results before 2026-12-03b are voided.

| Idea | What it is | Status | What blocks it | Looks (declared or charged) | Doc or todo |
|---|---|---|---|---|---|
| F1 intraday same-slot periodicity | A stock repeats its return in the same half-hour slot | unclear: pre-reset book v1 refused; now carried by the auction hold and timing drafts | see those rows | pre-reset looks voided | [verdict ledger](../research/construction-verdict-ledger.md) section 1 |
| F1b first to last half-hour | The first half-hour predicts the last | not started | design only | none declared | [verdict ledger](../research/construction-verdict-ledger.md) section 1 |
| F2 overnight versus intraday | Split returns into overnight and in-session parts and trade each | unclear: registered 2026-09-25 before the reset; no refresh registered | fresh preregistration | none declared | [verdict ledger](../research/construction-verdict-ledger.md) section 1 |
| F3 ETF and cross-asset lead-lag | ETFs or related assets move before their constituents. Group-to-group form (daily is our choice; the source allows several timeframes): one group's regime or state predicts another group's forward returns (rates to precious metals and energy, industrial metals to rates, energy to equities, staples strength to risk assets, volatility state to equities, where the equity regime label is already partly VIX-derived so the test is what it adds beyond that label); pairs and lags declared in advance, every pair and lag counted | not started | design only | none declared | [verdict ledger](../research/construction-verdict-ledger.md) section 1 |
| F4 short-term reversal (todo 423) | Recent losers bounce | unclear: design only in the ledger; R1 to R3 sit inside the daily residual registration | see daily residual | see daily residual | [verdict ledger](../research/construction-verdict-ledger.md) section 1 |
| F5 period-end marking (owner) | Prices are pushed at period ends | not started | power check | none | [verdict ledger](../research/construction-verdict-ledger.md) section 1 |
| F6 period-end flows (owner) | Window dressing and tax-loss selling | not started | power check | none | [verdict ledger](../research/construction-verdict-ledger.md) section 1 |
| F7 index reconstitution | Trade index additions and deletions | parked (held) | no event history source | none declared | [verdict ledger](../research/construction-verdict-ledger.md) section 1 |
| F8 options expiry flows | Pinning and release around expiry | not started | open-interest capture declined; `dealer_hedging_flow` verdict DEAD (pre-reset) | none | [verdict ledger](../research/construction-verdict-ledger.md) section 1 |
| F9 price anchoring (52-week high) | Names near their 52-week high keep rising | not started (earlier preregistration void) | fresh preregistration; close member input (todo 653) | pre-reset looks voided | [void draft](../plans/2026-11-15-family9-52week-high-prereg-draft.md) |
| F10 volume and order flow | Bar-based order-flow measures predict returns | not started | step 0 power check | none | [verdict ledger](../research/construction-verdict-ledger.md) section 1 |
| Volume shock (family 10 preregistration) | Volume shocks predict returns | not started (earlier preregistration void) | fresh preregistration; close member input | pre-reset looks voided | [void draft](../plans/2026-11-15-family10-volume-shock-prereg-draft.md) |
| H-C seasonality | Seasonal return patterns | not started (earlier preregistration void) | fresh preregistration | pre-reset looks voided | [backlog](ranked-backlog-2026-11-15.md) |
| Industry momentum and sector lead-lag (F11 remainder) | Sectors lead their names and keep trending | unclear: part of todo 441; whether A5 includes it was not checked | point-in-time classification | none declared | [todo 441](../../.planning/todos/deferred/441-price-only-daily-families-931-names-prereg.md), [shortlist](signal-published-prior-shortlist.md) |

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
| Overnight futures path to ETF open | Overnight futures move predicts the ETF open | not started | futures data tabled | none declared | [thesis](../research/data-edge-source-thesis.md) |
| Volatility scaling of the momentum member | Scale momentum by the inverse of its own recent variance; market-state conditioning later | not started | needs a base book | none declared; 1 first, 3 in all planned | [shortlist](signal-published-prior-shortlist.md) item 6 |
| Stock-bond rebalancing pressure | After stocks drift overweight in a stock-bond mix, the index falls the next day | not started | time-series construction (todo 548) | none declared; 2 planned | [shortlist](signal-published-prior-shortlist.md) item 7 |
| Treasury auction cycle | Treasury ETFs fall before an auction and recover after | not started | auction calendar not captured; todo 548 | none declared; 1 to 2 planned | [shortlist](signal-published-prior-shortlist.md) item 8 |
| Aggregate short interest as a market-wide regime input | High short interest across the market predicts low returns (distinct from queue family 1, per name) | not started | needs a base book; publication-dated short interest and shares outstanding | none declared; 1 planned | [shortlist](signal-published-prior-shortlist.md) item 10 |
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
| Corporate-action events | Dividend-month premium and similar | not started | preregistration | none declared | [verdict ledger](../research/construction-verdict-ledger.md) section 3 |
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
that bind. H-B low risk (`docs/plans/2026-12-18-low-risk-family-prereg-draft.md`) is the first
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
are in `docs/ideas/ranked-backlog-2026-11-15.md`; the rules that bind every family are in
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

Pre-registration drafts, not registrations, nothing counted from them: family 1 in `docs/plans/2026-12-04-family1-short-interest-prereg-draft.md`; families 2, 5, 6 and 7 as skeletons in `docs/plans/2026-12-05-families-2-5-6-7-prereg-skeletons.md`; the special situations lane (the charter is `docs/ideas/biotech-net-cash-runway.md`) in `docs/plans/2026-12-05-special-situations-biotech-prereg-draft.md`, whose catalyst rule version 1 and its 200 audit labels are in `docs/plans/2026-12-05-catalyst-rule-v1-audit.md`.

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

- **Hypothesis:** shortlist item 5. RSkew and the normalized semivariance difference from 5m returns
  over 5 sessions predict the next week. Sign -1 for skew.
- **Data:** in the corpus (5m tier). `ret_skew_z` has seen corpus IC (disclose).
- **Looks:** 4 series, on vintage_1.
- **Prior, not evidence:** Amaya, Christoffersen, Jacobs and Vasquez (2015), 19 bp a week, t 3.70.
- **Build:** readiness note `docs/ideas/2026-11-15-item5-realized-semivariance-readiness-note.md`. The
  tier conditions it lists are met by the scope-all corpus. Kernels are missing but small.
- **Ranked low on S:** the note's own arithmetic has weekly turnover costing 6 to 20 bp against about
  9.5 bp net.
- **Kill:** as in the note.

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
