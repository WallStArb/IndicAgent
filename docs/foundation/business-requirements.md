# IndicAgent — Business Requirements

**Version:** 2.0.0
**Status:** current; condensed 2026-12-12 to the vision sections that still hold (full text at commit `db2290695`)
**Last Updated:** 2026-12-12
**Purpose:** what the system is, why it exists and which kinds of modules it can grow. The layers as
built are in `docs/foundation/layer-map.md`; the pipeline of record is
`docs/plans/2026-09-26-unified-research-to-production-design.md`; how evidence is judged is
`docs/plans/2026-09-24-evidence-framework.md`.

---

## 1. Vision & Core Value

**What this is:** a quantitative research platform that discovers trading edge empirically
rather than assuming it. Renaissance Technologies' methodology is the explicit model: measure
everything, trust statistics over narrative, promote nothing until it has earned its place
through evidence.

**Core value:** no feature, model, or combination is trusted until it has demonstrated real,
out-of-sample predictive power against actual forward returns — measured on the complete
unbiased dataset, never on a hand-picked subset that already looks good.

**The inversion this replaced:** the prior approach (v2.x, archived) had researchers write rules
for what counts as a tradeable pattern, then check whether it worked — the same bias every
discretionary trader has, wrapped in code. The current approach reverses the order: produce
many simple, independent measurements of the market; let statistical evidence, not human
judgment, decide which measurements combine into a signal and how much weight each gets.

**Endgame (the actual tie-breaker):** this system exists to eventually trade the owner's
personal capital — not to become a product sold to others, not as a pure research exercise.
Every decision below — which data source is worth adding, which tier is worth building next,
which extension is premature — gets judged against "would I trust this with real money," not
against technical interest or completeness (`.planning/PROJECT.md`, confirmed 2026-07-05).

---

## 2. System Scope: Three Kinds of Modules

Everything the platform does, or could do, falls into one of three module kinds. They are
architecturally distinct — not three sizes of the same thing — and are connected only through
the data bus (Kafka topics), never by direct calls (`CLAUDE.md` DAG Invariant 5). This is the
same rule already governing today's single-vector pipeline (with the owner's 2026-12-23 exception: people, agents and screens may use read APIs and send requests to the service that owns a record), applied forward to a system that
may eventually run several.

1. **Intelligence modules** — produce a statistically-validated view of expected forward return
   for one instrument, from one data source. This is the entire system today (V1 Quant). Every future intelligence module (§3) is the same pattern, pointed at a different data source. Nothing about adding a new intelligence module
   should require touching an existing one.
2. **Decision/Action modules** — take one instrument's intelligence output and decide whether
   and when to act on it: size, enter, exit. Scope is deliberately singular — one instrument at
   a time. The earlier TradeAgent (execution vehicle) and
   AegisAgent (risk overlay: sizing, drawdown limits) ideas are carried into
   `docs/ideas/platform-blueprint.md` (sections 7, 9 and 13). A Decision module consumes a frozen book's output and never changes its weights.
3. **Portfolio modules** — a genuinely different scope: many instruments considered together,
   where correlation, capital allocation, and risk budgeting produce a different right answer
   than any single instrument's view would suggest in isolation. The earlier PrimeAgent (portfolio
   management) ideas are in `docs/ideas/platform-blueprint.md` (sections 7 and 13). Does not exist yet, and isn't a bigger
   version of a Decision module — it's a different consumer of the same upstream intelligence.

**On the "parked" vision docs:** `PROJECT.md`'s Endgame note parks the `vision-0N-*` product docs
because their *commercial-product framing* (building this for other people) is out of scope.
That framing is parked — the underlying module concepts are not. Read through the personal-
live-trading lens instead of the product lens: AegisAgent and TradeAgent map to Decision/Action
(§2.2 above), PrimeAgent maps to Portfolio (§2.3), and DerivAgent/QualAgent/FlowAgent/FundAgent
map to future Intelligence modules (§3) rather than to standalone products. **Known
inconsistency, not resolved here — and one level deeper than it first looks:** whether V8
Fundamental exists as its own vector is itself unsettled (§3, §5 item 1 — the glossary only
canonically recognizes V1/V3/V5/V7). Layered on top of that, the retired v3 north star maps V7 Qualitative →
QualAgent and V8 Fundamental → FundAgent as separate vectors, while the retired roadmap scope map
describes QualAgent itself as covering "fundamental/qualitative intelligence" (combined) and
lists FundAgent as "scope unclear, titles only." Which vision doc owns which vector is unresolved
at two levels, not one — flagged in §5, not guessed at here.

Building Decision or Portfolio modules now would be premature — §4 states the bar V1 Quant has to clear first, and nothing downstream should be designed in detail before that bar is cleared.

---

## 3. Intelligence vectors

**Canon vs. draft — the vector count itself is not settled.** `docs/foundation/glossary.md` (the
authoritative term source, per house rule "glossary wins on collision") formally recognizes only
**V1 Quant, V3 Macro, V5 Flow, V7 Qual** as vectors, and is explicit that a vector is "not a
synonym for tier" — I1-I4 are measurement tiers *within* V1, not vectors in their own right.
The retired v3 north star doc (`signal-08-intelligence-refactor.md` was folded into it in the
2026-07-06 reorg; its split is kept in this section and in `docs/plans/archive/2026-12-12-retired-reference-docs.md`) proposed splitting V1's internal tiers into four additional standalone vectors
(V2 Microstructure, V4 Calendar, V6 Derivatives/Gamma, V8 Fundamental) — a proposal that has still
never been reconciled back into the glossary, which as of this writing recognizes only V1/V3/V5/V7.
The table below presents that eight-vector version because it's the only place a full
cadence taxonomy exists, but **do not treat V2/V4/V6/V8 as canonical** until that reconciliation
happens (§5):

| Vector | Domain | Cadence kind | Status |
|---|---|---|---|
| V1 Quant | Price/volume | Bar-aligned | Built |
| V2 Microstructure | Order flow (OFI/CVD) | Bar-aligned | Folded into V1's features today; tick-data upgrade later |
| V3 Macro | Cross-asset (VIX, yield curve, breadth) | Bar-aligned | Folded into V1's features today |
| V4 Calendar | Time structure | Bar-aligned | Folded into V1's features today; needs no new data |
| V5 Flow/Positioning | COT, dark pools, short interest | Ambient | Not built — new data required |
| V6 Derivatives/Gamma | GEX, vol surface, VRP | Ambient | Not built — new data required |
| V7 Qualitative | News, sentiment, narrative | Ambient | Not built — new data required |
| V8 Fundamental | Earnings, macro releases | Ambient | Not built — new data required |

**Bar-aligned vectors (V1-V4)** produce a score every bar and feed the emission decision
directly. **Ambient vectors (V5-V8)** update at their own cadence — weekly, quarterly,
event-driven — and, per the retired v3 north star, are meant to act as a *conviction modifier* on the
bar-aligned decision (tilting the emission threshold up or down) rather than firing a signal
directly, with a `valid_until` timestamp that decays an unrefreshed score to neutral rather than
holding a stale value. The measurement gate applies to every vector: none earns data spend until its score shows positive out-of-sample IC.

---

## 4. The bar before anything new

Before a new intelligence, Decision or Portfolio module is designed in detail, V1 Quant has to
produce a book that passes the evidence framework: selected under a counted screen, positive net
expectation after real costs, and confirmed once on its own unsearched forward span
(`docs/plans/2026-09-24-evidence-framework.md`, ledger E15 to E18). Until then the honest posture on
Decision and Portfolio modules and on new data sources is: name them, understand roughly where they
fit, and do not build them.

---

## 5. Open strategic questions

1. **Do V2, V4, V6 and V8 exist as vectors (§3)?** The glossary recognizes V1, V3, V5 and V7 only.
   Either ratify the eight-vector table into the glossary or fold the four back into their parents.
2. **Conviction modifier or fill-forward column (§3)?** `docs/research/data-alt-data-sources.md`
   proposes filling a slow-cadence value into `feature_vectors` and measuring it by IC like any
   feature; the ambient pattern above tilts the decision instead. Nothing states which applies when.
3. **Which vision doc owns which future vector (§2)?** Downstream of question 1.
4. **Is a Portfolio module in scope before Decision modules exist?** It has no designed
   infrastructure, and personal capital implies a small number of concurrent positions.
5. **Build order, if new sources are pursued** (`data-alt-data-sources.md`): Flows, then Kalshi as
   regime conditioning, then Fundamentals, then Qualitative.
