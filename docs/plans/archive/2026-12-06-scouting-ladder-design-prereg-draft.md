# The scouting ladder: design and pre-registration draft (steps 2 to 4)

**Status:** DRAFT 2026-12-06, unapplied; parked here 2026-12-30 from `wip/603-ladder-design` (8ad9a2e35); the five owner questions in `docs/operations/owner-action-sheet.md` section 17 are open, and it is checked against the rules then in force before it is filed. Written by indicagent-61 on lead indicagent-45's seven-part brief (lane released 2026-12-06). Nothing is counted from this document; no real-data read precedes it. Design and preregistration inputs only; no code this session.
**Author:** indicagent-61, 2026-12-06. Home: todo 603, steps 2 to 4 (owner decision 2026-12-05, recorded 6f30e7a79, the machine-proposes half of the hypothesis-generating program).
**Governing rules:** the same law as the grammar's design: E15 as amended by E18, E17, E21; unified design section 6.1 (`docs/plans/2026-09-26-unified-research-to-production-design.md`, ebdd5d531); the owner rulings of 2026-11-09 recorded in todo 603 (discovery over deletion, extended hours raw only, the blind model proposer); the counting composition with the grammar's design (`docs/plans/archive/2026-12-06-generated-family-grammar-prereg-draft.md`, sections 5 and 8). Form: the family 1 prereg draft.
**The boundary in one line:** the ladder PROPOSES, the grammar (todo 440) REGISTERS. Every step of the pipeline has exactly one owner (section 7); the two lanes share no files.

## 1. Scope

What this document fixes: what adjacency means for the ladder's walk (section 2), the ladder's steps 2 to 4 as the owner's ruling scopes them (section 3), the admission gate set a proposed candidate passes before registration, in the grammar's terms (section 4), and the counting composition (section 5). It is also the preregistration for the ladder's first measured pass. Schedule: build-ahead, landed in the re-pin window after the scope-all stage's compute; proposals run after the named families, like the grammar's.

## 2. Two registers, kept distinct

The word adjacency names two different objects in this program. The design keeps them apart and gives the second its own name.

- **The data adjacency register** (glossary term, landed at rung 0, `docs/reference/data-adjacency-register.md`, refreshed 2026-11-28): one row per field each source serves or could serve, diffed against what we hold. It is evidence about SOURCES. A ladder proposal may cite its rows as motivation, but the register is not what the ladder walks.
- **The feature adjacency map** (new term, defined here): the map over ADMITTED features the ladder walks. For each admitted feature it derives, mechanically and formula-level, from `concept_registry` rows and kernel definitions: (a) its construction line, the kernel and inputs that produce it; (b) its parameter neighborhoods, the same construction at the other window-menu positions (the menu is the grammar's fixed one: 1, 5, 21, 63, 126, 252); (c) its composition partners, the cross-product of the admitted features of other families, enumerated mechanically, with the motivation for any pairing attached per pair at walk time (a source row or a stated mechanism, section 3's walk rule) and never stored in the map. The map is derivable, never stored as a hand-maintained list, and grows only three ways: a new admission derives its row; a dated amendment names a new composition class; a grammar version widens the operator or window vocabulary. It never grows from anything read on real data: no IC, no verdict, no return enters the map (the blind-proposer rule applies to the whole walk).

Walking to a neighbor is a proposal like any other: the neighborhood is a source of candidates, never a license. A 63-session z-score proposed because a 21-session one is admitted is measured and counted exactly like a first proposal.

## 3. The ladder's steps, as the owner's ruling scopes them

**Step 2, capture.** The register's entitled-and-cheap list, each item with its size and the ruling it needs; capture itself carries no look count (the 2026-11-09 ruling). The one large open item is the dated ticker overview sweep (shares outstanding by date, and market cap from 2022, as of a past date; about 362,010 requests, about 50 minutes at the measured 122 requests per second, against a plan that lapses about 2026-12-10): an outward request that is the owner's to rule (open question 1). Extended-hours bars stay raw per the owner's 2026-11-09 ruling; their summary features (pre-market return, range, volume share, after-hours return) arrive later as a kernel over raw, gated behind todo 748's certificates (open question 4). 1m stays unloaded.

**Step 3, the admission gate set as code.** Section 4. The gates run on the candidate's spec and on synthetic probes: no target, no return, no real-data read of any kind. "No IC before admission" and "no model admits a feature" bind literally.

**Step 4, rejections and the count.** A rejected proposal is a `concept_registry` row with status `deprecated` and a reason code from the gate taxonomy in its metadata (the live check allows no `rejected` status); every proposal, admitted or not, is a logged, timestamped spec with its mechanism (the blind-proposer record shape). `n_looks` is declared in the existing research ledger before each measured run and counts the measured features of that run (the 2026-11-09 ruling: counting measured features, sharing declared).

**The walk order, fixed before any data (the preregistration's core).** The first pass proposes, in order: (1) source-motivated candidates: register rows that are entitled, cheap and not held, each proposal naming the rows that motivate it; (2) construction-line completions: declared kernels with unused parameter-menu positions; (3) parameter neighborhoods of admitted features, menu positions only; (4) motivated compositions: depth-1 pairs across families, each carrying a source row or a stated mechanism, never an exhaustive sweep (the 2026-11-09 interaction rule; exhaustive enumeration is the grammar's turf, and where the two overlap, the shared hash space of section 5 makes the duplicate harmless for counting and refused for registration: the second arrival of the same hash is a `duplicate`, so one hypothesis is one UCR row whichever lane proposed it first). Deeper compositions, new operator classes, and regime-conditioned constructions are not in v1.

## 4. The admission gates

The gate list is todo 603 step 3's, stated with what each checks and its rejection reason code. Every gate is structural or synthetic; the split of authority with the grammar follows in section 7.

| Gate | What it checks structurally | Reason code |
|---|---|---|
| causality | no input at or after the decision time; the construction is expressible in the grammar's causal operators | `not_causal` |
| memory | finite declared memory derivable from the parse tree (E17's L rule, design 4.5); expanding outputs refused | `no_finite_memory` |
| NaN not fill | the spec declares missing as NaN; no carry-forward or placeholder in the construction | `fill_in_spec` |
| asset agnostic | no asset-class branch in the construction; asset class is data | `asset_branch` |
| point in time | every input is available by the decision time under its source's availability rule | `not_pit` |
| unit free | scale-free or normalized by a declared positive scale | `unit_bound` |
| coverage floor | the declared minimum finite names per session (the families' floor 20) is met by construction, not by data | `coverage_unmeetable` |
| uniqueness | not an exact duplicate of an admitted column: formula-level against the no-rematch list and the grammar's canonical form | `duplicate` |
| never the target | the construction reads no target, return, forward price or anything derived from them | `is_target` |

Data-quality statistics of an admitted candidate (coverage and NaN shares on the discovery span, per the 2026-11-09 review line) are measured at registration time, are reads of features only (never a target), are declared, and are not looks: the look is the first read against a target or return, section 5.

## 5. The counting composition with the grammar's section 8

One identity, one ledger, one selection universe:

- **One hash space.** A ladder proposal's construction expression is serialized by the grammar's canonical form (its section 5: constant folding, identity compositions, nested-lag folding, commutative sort, canonical constants) and takes a sha256 identity. Grammar-emitted and ladder-proposed candidates share it, so the same idea cannot pass both lanes under two names. A proposal whose hash matches a grammar-emitted candidate, an admitted column, or a prior proposal is refused as `duplicate`.
- **A proposal is a hypothesis, never evidence** (the standing rule): it enters through a pre-registration before its first real-data read, exactly like a grammar emission.
- **A proposal is a look the moment its first target read happens**, charged like any family member, declared in the measured run's n_looks, and its measured series joins the vintage_1 StepM universe. Since E18 (migration 516) nothing refuses past `alpha.research.budget_m` = 30: M is the book-version power bar divisor and a disclosure count, and StepM prices every attempt. The grammar's open question 1 (hard cap versus count-and-price) covers the ladder's emissions identically; this design does not relitigate it.
- **The vintage universe moves by the declared sum.** Each measured pass declares its n_looks before running (the 2026-12-03i lesson: derived from measurable declarations, never hand-counted); the bound moves from about 4,900 by what the passes declare.
- **A registration-time statistic never removes a candidate from a measured pass.** The carve-out above holds only if the doorway stays shut: a candidate whose coverage or NaN share is poor is still measured and charged, or not measured at all with the refusal logged as a look-equivalent disclosure. Nothing between the gates and the measured look is ever dropped for thin coverage; that would be selection on data, uncharged.

## 6. The blind model proposer

Allowed by the owner's 2026-11-09 ruling under four rules, restated as this design's commitments: the model never sees IC, verdicts or returns; every proposal is a timestamped spec with a mechanism, logged always and counted once measured; admission is mechanical and only `ConceptRegistryService` flips status; refining results into neighborhoods is proposed as new candidates and counted, never auto-applied. The walk of section 3 is mechanical and needs no model; the model lane is the same pipeline with a different proposer. Whether it opens in v1 is open question 3.

## 7. The boundary statement: one owner per step

| Step | Owner | The other lane's role |
|---|---|---|
| source evidence (the data adjacency register) | 603, rung 0, landed | the grammar cites rows as terminal motivation |
| candidate generation (the walk, the model lane) | 603 | the grammar's enumeration is its own generator |
| dedup identity (the canonical form and hash) | 440, its section 5 | both lanes serialize with it; neither redefines it |
| admission gates (the code and their running) | 603, section 4 | the gate classes are expressible in 440's terms; 440's review checks that |
| the registration record (UCR rows, lifecycle) | 440, its section 7 | `ConceptRegistryService` alone flips status; neither session does |
| counting (n_looks, the ledger, StepM) | 440, its section 8, composed here | both lanes declare before any read |
| capture (outward requests) | 603, step 2 | each outward request is the owner's ruling first |

Neither lane claims registration, and neither lane's proposals bypass the other's gates: a grammar emission passes the same nine gates; a ladder proposal takes the same canonical hash.

## 8. Gates, kill and forward

- **No-look gates for the first measured pass, none reads a target:** (1) the walk order and the candidate list it produces are frozen in the registration; (2) every candidate carries a passed gate checklist and a logged spec; (3) the n_looks declaration equals the measurable bound; (4) todo 744's inventory and the grammar's registration exist, so the shared hash space and the registration record are real.
- **Counted kill:** the pass's measured series not in the StepM rejection set closes the pass. A gate-rejected proposal costs its candidate row, not a look (nothing was read); a proposal that passes the gates but is never measured costs nothing at all. The measured pass's ledger discloses both classes, so the disclosure is complete.
- **Promotion:** as everywhere; a detected proposal follows the same family path (pre-registration, E17, StepM, net expectation, one forward confirmation).
- **Forward source:** a proposal whose data has no post-lapse feed ranks lower (the queue's rule) but is still testable on the vintage; a detection without a feed waits.

## 9. What the interim read forbids

Until the owner adopts the design and the registration is filed: no walk against real data; no gate softened or added from anything read; no candidate measured outside a declared pass; the preregistration precedes any peek, in the order draft, owner veto window, registration entry, measured pass. A look taken early is counted with `informed_by`, never quiet.

## 10. Open questions for the owner

1. **The dated ticker overview sweep.** Shares outstanding and market cap as of past dates (about 362,010 requests, about 50 minutes at the measured rate) against a plan lapsing about 2026-12-10. Run it, or let the entitlement lapse? Recommendation: run it before the lapse; it is the only dated shares source in sight and the fundamentals lane's market-cap leg has none (the biotech charter's open gap).
2. **The ladder's v1 clocks.** 60-minute bars are in the default clocks, and the grammar's v1 is daily. Recommendation: the ladder's v1 walk is daily-only for symmetry; 60-minute and 15-minute walks open with todo 748's certificates.
3. **The blind model proposer in v1.** The ruling allows it; the mechanical walk needs no model. Recommendation: design now (section 6), open it after the first mechanical pass proves the pipeline end to end.
4. **Extended-hours summary features.** Bars stay raw per the ruling; the summaries need a kernel over raw. Recommendation: schedule behind todo 748's certificates, as grammar v2's intraday terminals do.
5. **Composition ownership.** The grammar enumerates products exhaustively; the ladder proposes motivated depth-1 pairs. Recommendation: keep the split as designed (section 3, walk item 4); the shared hash space makes the overlap harmless where motivation and enumeration coincide.

## 11. Draft ledger entry (not filed)

"Registration of the scouting ladder's first pass (todo 603, steps 2 to 4). Counted design choices: the walk order (source-motivated, construction-line completions, parameter neighborhoods, motivated depth-1 compositions); the nine admission gates and their reason codes; the shared canonical hash space with the grammar; proposals logged as timestamped specs with mechanisms; rejections as `concept_registry` deprecated rows; data-quality statistics on the discovery span declared as feature-only reads. Looks: the pass's measured features, declared before the run; capture and registration carry no look count. Lookahead guard: no gate or walk reads a target; a proposal is a look at its first target read."

## 12. Not registered here

The model proposer's opening (v1 or v2, open question 3); intraday walks (behind 748); extended-hours summaries (behind 748); depth-2 compositions and new operator classes (the grammar's v2); regime-conditioned construction (unified design 5.2's own lane); the build itself (step 3's gate code, landed in the re-pin window).
