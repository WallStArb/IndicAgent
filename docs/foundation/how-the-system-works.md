# IndicAgent: how the system works and why

**Status:** current as of the date below; a dated snapshot, not updated with every change
**Last updated:** 2026-12-31
**Audience:** an outside reader who has not seen the code

## Summary

IndicAgent is a research machine. It searches US stock data for small, repeatable patterns, and it is built to prove itself wrong before it believes any of them.

Its intended output is a book: a fixed recipe that turns market data into a portfolio of many small long and short positions. A book earns money only after it passes a test on data nobody looked at while building it.

Where it stands on 31 December 2026:

- No edge is established, and nothing trades real money.
- The first full screen tested single daily features. It recorded 1,896 looks at the data and selected 62 of them. Those 62 are candidates, not results. A book built from them gets no pass on the same history; only new data can test it.
- The first complete book, called the daily blend, is still in the checks that come before its one counted test.
- The steps after that test (frozen book, forward run, capital) are designed but not built.

The next three sections are the overview. The sections marked "In detail" go one level deeper, and the last ones cover a worked example, known limits and questions for a reviewer.

## The thinking

The default answer is "no edge", and a wrong answer that looks right is worse than a crash. The approach borrows from what is publicly known of Renaissance Technologies: many weak signals, combined in one model, judged by measurement and not by story.

Most of the design follows from a few choices:

| Choice | Alternative rejected | Why |
| --- | --- | --- |
| Test whole books, not single ideas | Pass or fail each idea alone | Useful signals are individually too weak to pass alone. Filtering them first removes what the combination needs. |
| Count every look at the data | Count only the formal tests | Try enough things and some look good by luck. The number of tries is the price of the search. |
| Confirm once, on unseen data | Trust a strong result on searched data | A search cannot confirm what it found, because people adapt each try to the last one. |
| Keep costs out of the test, but require profit after costs to go further | Subtract costs from every test | "Is the pattern real?" and "does it pay?" are separate questions. Mixing them hides both answers. |
| Let every pre-declared signal into the book | Drop signals whose results look weak | Choosing by results leaks the future into the test. The model may shrink a weak signal; a person may not remove it because of its results. |
| Linear models first | Start with machine learning | A flexible model finds a data error before it finds a weak real signal. |
| Keep raw data, rebuild the rest | Store only cleaned data | Any later result can be recomputed when a rule or a correction changes. |

Two past failures shaped these rules.

**A leak that looked like edge.** An early machine learning model seemed to beat the linear one. At one timeframe, about 90% of the gain came from a join that let it see prices slightly early. A strategy that had passed its tests ranked stocks on the same leaking signal and was withdrawn.

**A real pattern that did not pay.** The first family studied was same-time-of-day price patterns. The effect was statistically strong, but it sat mostly at the opening and closing auctions. No version tried was profitable after measured trading costs.

## Architecture at a glance

The system is one pipeline. Each stage does one job and passes its output forward, and no later stage changes an earlier stage's data.

```mermaid
flowchart TB
    subgraph D["Data"]
        direction LR
        RAW["Raw store<br/>Vendor answers, stored before any processing"] --> PX["Research prices<br/>One trusted source per bar, adjusted for splits"]
        PX --> UNI["Stock universe<br/>Which securities qualify each month"]
    end
    subgraph R["Research"]
        direction LR
        FEAT["Features<br/>One number per stock per bar, with no opinion"] --> MEAS["Measurement<br/>How well each feature ranks later returns"]
        FEAT --> TEST["Book test<br/>Combine signals, set positions, judge the whole"]
        MEAS --> REC
        TEST --> REC[("Record of looks<br/>Every counted result, good or bad")]
    end
    subgraph P["Proof and capital: designed, not built"]
        direction LR
        FROZEN["Frozen book<br/>The exact recipe that passed"] -.-> FWD["Forward run<br/>Same code on new data, results sealed"]
        FWD -.-> CAP["Capital<br/>Starts small, after one passed confirmation"]
    end
    D --> R
    R -.-> P
```

The record of looks sits in the middle on purpose: a book can only move on by being judged against every counted try. The count restarted in December 2026, when the data was rebuilt; earlier results are treated as ideas, not evidence.

## Process at a glance

An idea earns belief in two stages. Searched data can only nominate a book; unseen data decides.

```mermaid
flowchart TB
    subgraph S["Searched data, up to 23 December 2025"]
        A["Step 1: Write it down<br/>Signals, stocks and pass rule, before any result"] --> B["Step 2: Check the test itself<br/>On made-up returns: can it find an edge, or fake one?"]
        B --> C["Step 3: Run once, counted<br/>Recorded whatever it says"]
        C --> E{"Step 4: Judge against all<br/>Still strong, given every counted try?"}
        E -->|"no"| N["Keep the record<br/>A new version is a new try and raises the count"]
        N --> A
    end
    E -.->|"selected, and the version with costs built in, tested as its own try, is expected to pay"| F["Step 5: Freeze the book<br/>Nothing can change, and the test date is set"]
    subgraph U["Unseen data, only after the freeze: designed, not built"]
        G["Step 6: Run it forward<br/>Results sealed until the test date"] -.-> H["Step 7: Confirm once<br/>The data is then used up"]
        H -.-> I["Step 8: Fund it, small<br/>Size grows only with real results after costs"]
    end
    F -.-> G
```

Unseen data is the scarcest resource in the project. It cannot be bought or made faster, and each stretch of it can be used once.

The overview ends here. The sections below go into detail.

## In detail: data

Vendor answers are stored before anything is derived from them, and everything used in research is derived from that store by rule. If a rule changes, the derived tables are rebuilt. Raw data is kept, with two exceptions: data from two former vendors was removed when they were dropped, and a security that fails a written data-quality rule may be deleted.

- **Sources.** Massive supplies day and minute bars back to September 2003. Alpaca supplies a second nightly feed. By default, daily research bars come from Massive; 5-minute bars come from Massive before 16 November 2026 and from Alpaca from that date. A few hundred securities have dated exceptions.
- **Raw, then canonical.** A bar first lands in a raw table under its vendor's name. A separate policy table says which vendor is trusted for each timeframe and date, and a selection step builds the research table from it.
- **Corrections.** When a vendor changes a bar it already served, the new value replaces the old one and the old one is logged. Our split adjustments are made when research prices are built, and dividends are added when returns are calculated. Alpaca's bars arrive already adjusted for splits.
- **Missing stays missing.** Gaps are never filled with a guess or a carried-forward price. Bars with no trading are excluded from research.
- **Which securities count.** At each month-end a rule on security type, price, trading history and liquidity decides which securities belong to the research universe. Prices and volumes are those known at the time. The security type can come from a later list, which tilts the early years toward companies that survived. The rule has admitted 12,857 securities, including 3,293 exchange-traded funds and many companies that later failed or delisted. This reduces survivorship bias but does not remove it.

**Which data defects matter.** A defect blocks a test only if it could change the answer, such as a split-sized price error over many days. Smaller defects are counted and disclosed beside the result. Chasing every imperfection would mean never running a test.

## In detail: features, regimes and measurement

A feature is one number per stock per bar, such as recent volatility or distance from a yearly high. Features carry no opinion about direction; measurement decides whether they predict anything.

**Features.** They cover price, volume, price structure, the distribution of returns, liquidity and movement after market effects are removed. Each one is registered with its definition, and a feature used in a book declares its memory, meaning how far back it reads. A value stays blank until enough history exists.

**Controls.** Some registered features are deliberately useless, and one deliberately cheats by reading a future return. If the useless ones look good, or the cheat is not caught, the measuring process is broken. Controls can never join a book.

**Measurement.** The basic measure is the information coefficient (IC): the rank correlation between a feature today and the return that follows. Returns run from the next session's open to a later open, so a signal is never credited with a price that had already passed. Useful ICs are expected to be small, around 0.01 to 0.03.

**Regimes.** A regime describes the conditions the market is in, such as high or low volatility. The design uses regimes to describe where a result came from, never to pass or fail a book. With dozens of regimes, one of them is likely to look good by chance.

The measurement layer proposes ideas and monitors features over time. It selects nothing. Selection happens only through the counted tests described below.

## In detail: building and testing a book

A book is four frozen parts: its signals, how they are weighted, how the forecast becomes positions, and how fast it trades. Changing any part makes a new book and a new counted attempt.

1. **Panel.** Collect the data for every stock and date, exactly as it was knowable then, and take a fingerprint of it.
2. **Target.** Compute the return to predict, with market and group movements removed. What remains is specific to each stock.
3. **Signals.** Signals enter in families. A family shares one idea and is written down before it touches real returns, with its mechanism, who is on the losing side, and what would prove it wrong.
4. **Guards.** Automatic checks refuse a signal that uses future data, misstates its memory or has too many gaps.
5. **Combiner.** A model sets the weight of each signal using past data only, then predicts the period after it. It moves forward and refits on a fixed calendar. The options are equal weights and ridge regression, which shrinks weak and overlapping signals.
6. **Construction.** Stocks are ranked by forecast and scaled so volatile names get smaller positions. Longs and shorts balance in dollars.
7. **Book test.** One statistic is computed for the whole book, and the run is recorded whatever the outcome.

**What the statistic asks.** Each session, it multiplies each position by that stock's return over the holding period, with market and group movements removed, minus the stock's own older average return. The average uses only data from before the signal's memory begins. A book therefore gets no credit for simply holding stocks that usually rise. It gets credit for being in the right stocks at the right time.

**Costs.** Spread, price impact and fees are not in the statistic. They decide the next step: a book expected to lose money after costs is not promoted, however strong its test.

## In detail: evidence

Tests on searched data only decide which book deserves a real trial. The real trial is one test on data nobody has seen.

**What counts as a look.** Any run that produces a number a person could see from real returns is recorded with its full daily series, including runs that fail afterwards. Tests on made-up data do not count. Neither does fitting inside a training window that nobody inspects.

**Single features and books.** The unit that can earn capital is a book, never a lone feature. A sweep of single features is still part of the test: how many looks it will take is declared before the run, and each feature and horizon is recorded twice, once betting that it rises with returns and once that it falls. A selected feature is a candidate for a book, not a result. A book built from it is a further attempt, so both the choice of the feature and the way the book is built are charged.

**Selection.** A method called Romano-Wolf StepM judges all counted looks together. It is designed to keep the chance of even one false pick at 5% for a fixed list of tries. It does not fully cover ideas shaped by earlier results, which is one reason the unseen test exists. It accounts for overlap: ten small variations of one book cost about as much as one try, and ten unrelated books cost about ten.

**Checks before a real run.** These judge no signal on real returns, so they spend nothing. One size check reads real returns without any signal and reports only whether it stayed within its limit:

- A power study asks whether the test could detect a realistic edge. If not, the test is refused.
- A rehearsal runs the whole path with real inputs and random returns, to find breakages early.
- A false-alarm check runs the statistic on thousands of simulated markets with no edge, to confirm it rarely claims one.

**Promotion and confirmation (designed).**

- A promoted book must be expected to profit after conservative costs, using a return estimate reduced for selection luck. The method for that reduction is not set yet, and nothing is promoted without it.
- Its unseen period starts after the book is frozen. The one exception is a book built only on the two oldest price-only families, which may count from 24 December 2025. All data from that date onward is closed to research runs by a setting that is written once. A few earlier looks did read some of it, which is why every other book starts at its own freeze.
- If an AI model helped shape the book, the period also starts after that model's training cutoff, since the model may have learned from earlier data.
- The test date is fixed at the freeze, at most five years out. A book with less than an even chance of passing by then is not promoted.
- Capital starts small, sized from the cautious end of the unseen-period result alone.

## In detail: software

Data moves one way through small programs that each do one job. Most of the rules below exist to turn a silent error into a loud one.

| Rule | What it prevents |
| --- | --- |
| Only knowable facts: a calculation for a date reads only what was available by then | Results that depend on the future |
| One writer: each table, or declared part of one, is written by a single module | Two programs quietly overwriting each other |
| Repeatable to the bit: same data, code, recipe and type of processor give an identical result | Results nobody can reproduce |
| No filled values: missing data stays blank | Invented prices creating patterns |
| Traceable: each result records the data, code and settings behind it | A number with no known origin |
| No thresholds in code: tunable values live in one versioned registry, except values fixed by a registered test | Hidden settings nobody reviewed |
| Separate calculation, storage and messaging | A fault in one spreading to the others |

**Stack.** Python for services and research, PostgreSQL with TimescaleDB for storage, Redpanda (Kafka-compatible) for messages, FastAPI and a Next.js dashboard for access, and Prometheus and Grafana for monitoring. Work runs as nightly batches; there is no live streaming feed today.

**Code layers.** General infrastructure sits at the bottom and holds no trading logic. Market logic sits above it, and the running services sit on top. Lower layers never import from the services above them.

**Shared vocabulary.** One glossary defines each term, and one naming rule carries a concept's name through code, tables and services. Automatic checks fail when retired terms return.

## In detail: how the work is run

One person owns the project, and AI agents do most of the design, building and reviewing under written rules. The owner sets goals, holds a veto and decides anything irreversible or outward-facing.

- **Question, delete, simplify, speed up, automate, in that order.** Work that does not shorten the path to a counted test, or protect one, waits.
- **Rules are written before results.** Each test's signals, universe, statistic and pass rule are registered first. Changes to the method go in an append-only ledger with what was already known at the time.
- **Independent review.** Any change that could move a counted result, a shared table or a running job is reviewed by an agent that did not write it. Major plans can also go to AI models from other vendors.
- **Proof that code edits changed nothing.** After an edit to the statistics code, recorded past calculations are replayed and must match exactly.
- **Automatic checks.** Most tests, plus style, database and naming checks, run on every published change.
- **Failures become mechanisms.** When the same kind of mistake happens twice, the fix is to remove its cause or add a loud check. A written reminder is the last resort.
- **Refusals are kept.** Rejected ideas stay on record with the reason, so they are not rediscovered as new.

## Worked example: the daily blend

The daily blend is the first complete book. It starts from 199 daily features across US common stocks and American depositary receipts (foreign companies traded in the US), and it gets one counted attempt.

| Part | Choice | Reason |
| --- | --- | --- |
| Signals | The daily features recorded by an earlier screen that met mechanical rules, minus the controls: 199, one of them switched off for incomplete data | The list was fixed by rule before any result; choosing by results would leak the future into the test |
| Weights | Ridge regression on the past 252 sessions, refit every 21 | Prices overlapping signals together and shrinks weak ones |
| Holding period | 5 sessions | A project convention fixed beforehand, not picked from results |
| Trading price | Average of 5-minute prices from 10:00 to 15:30 New York time, the day after the signal; a missing exit price falls back to a daily close | Avoids the open and close, where forced buying and selling distorts prices |
| Test data | Data from 2004 to 23 December 2025, scored from about the end of 2009 | The model and the statistic need earlier years to start; later data is kept for confirmation |

Before the counted run, the blend must clear the checks in order: the power study, the rehearsal, the false-alarm check and a matching check on the selection method. The owner then has to approve the run. As of 31 December 2026 the counted run has not happened, and the checks are being repeated because the code has changed since they last passed.

Three outcomes are possible:

- **Not selected.** The result is recorded, and this exact book is not rerun. A new version is a new counted attempt.
- **Selected, but unprofitable after costs.** The pattern may be real, but the book is not promoted.
- **Selected and profitable after costs.** A version with its trading costs built in is tested as its own attempt. Only then can a book be frozen for unseen data.

None of these outcomes puts money at risk directly.

## Known limits

The largest known weakness is that the bar may be too high for a realistic edge. The figures below are from an internal method review on 27 December 2026. They use the Sharpe ratio, which is yearly return divided by its volatility.

- **Detection.** One test planned in advance needs a true Sharpe of about 0.42 for even odds of success over 15.5 years of data. After 1,896 looks, that rises to about 1.03.
- **Confirmation.** The three-year limit on the unseen test needs a true Sharpe of about 1.44. A plausible first book, at 0.4 to 1.0, could not be promoted under today's rules. Because planning halves what the searched data shows, a book would in practice need about 2.9 there.
- **Slow signals.** The statistic removes each stock's own older average, so long-lasting tilts such as value or low risk lose most of their credit.
- **Costs.** Spread estimates rest on three trading days in 2026. The cost of borrowing stocks to short is not modeled, and its history is not available.
- **Delisted companies.** Dividend records are incomplete for some of them. The blend uses price change alone in those cases, which understates their returns. The estimated tilt against companies that no longer trade is 0.5% to 1.9% a year.
- **Earlier exposure.** The count restarted in December 2026 after a data rebuild. Earlier tests on the same history are disclosed but not counted, so the true search is larger than the count. That is why only unseen data can confirm a book.
- **New stocks.** The statistic needs years of a stock's own history first. For the blend that is about six years, so younger companies do not count toward the result.
- **Not built.** The forward run, risk limits and order handling exist as designs only.

## Questions for a reviewer

1. Is the bar set in the right place, given that a plausible book could not be promoted?
2. Does the statistic measure timing skill fairly, or does it discard too much of what slow signals earn?
3. Is counting single-feature looks and whole books in one pool the right way to price the search?
4. Is ridge regression on 252 sessions sensible for about 199 overlapping signals?
5. Where could information from the future still enter?
6. What would you delete?

## Glossary

| Term | Meaning |
| --- | --- |
| Book | A frozen recipe that turns data into a portfolio of positions; the unit that is tested |
| Combiner | The model that sets how much weight each signal gets |
| Edge | A repeatable advantage that remains after trading costs |
| Feature | One number computed per stock per bar |
| Family | A group of signals that share one idea, written down before testing |
| Look | One recorded result from real returns that a person could see |
| IC | Information coefficient: the rank correlation between a feature and the return that follows |
| Power | The chance that a test detects an edge that is really there |
| Regime | The conditions the market is in, such as high or low volatility |
| Sharpe ratio | Yearly return divided by its volatility |
| Spread | The gap between buying and selling prices, paid on each trade |
| StepM | The method that judges every look together and limits false picks |

## Sources

This overview summarizes the project's own documents, read on 31 December 2026:

- [Unified research-to-production design](../plans/2026-09-26-unified-research-to-production-design.md), the full technical design
- [Evidence framework](../plans/2026-09-24-evidence-framework.md), why testing works this way; its fixed limit of 30 tests was later replaced by counting every look
- [Methodology ledger](../plans/methodology-change-ledger.md), every change to the method
- [Method review, 27 December 2026](../research/method-review-2026-12-27.md), the source of the figures under known limits
- [Blend design](../plans/2026-12-06-combined-feature-book-prereg-draft.md), an earlier draft; the trading price and stock universe were changed later
- [System overview](system-overview.md), [principles](principles.md) and [the twenty-two truths](north-star-truths.md)
