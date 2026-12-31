# generated_family grammar: design and pre-registration draft (attempt 3b)

**Status:** DRAFT 2026-12-06, unapplied; parked here 2026-12-30 from `wip/440-grammar-design` (6e135bb44); the five owner questions in `docs/operations/owner-action-sheet.md` section 15 are open, and it is checked against the rules then in force before it is filed. Written by indicagent-61 on lead indicagent-45's seven-part brief (lane assignment 2026-12-06). Nothing is counted from this document; no real-data read precedes it. Design and preregistration inputs only; no code this session.
**Author:** indicagent-61, 2026-12-06. Home: todo 440 (queue family 7); registration inputs: todo 744.
**Governing rules:** E15 as amended by E18, E17 (decision statistic and memory), E21 (every measured cell counted, the bound declared before the run); unified design section 6.1 and section 16's standing rules (`docs/plans/2026-09-26-unified-research-to-production-design.md`, ebdd5d531); the queue's cost section (`docs/ideas/2026-12-04-post-sweep-hypothesis-queue.md`); the family 7 skeleton (`docs/plans/archive/2026-12-05-families-2-5-6-7-prereg-skeletons.md`). Form: the family 1 prereg draft (`docs/plans/2026-12-04-family1-short-interest-prereg-draft.md`).
**Owner standing rule (2026-12-05, recorded 6f30e7a79):** the machine generates hypotheses and proposes members inside families and new families. A proposal is a hypothesis, never evidence, and enters through a pre-registration before its first real-data read.

## 1. Scope

What this document fixes: the grammar's hypothesis space (inside existing families first), the admissibility rules a candidate passes before it can register, the dedup rule, the registration record's shape, and the counting discipline. It is also the preregistration draft for attempt 3b, the grammar's first run. The boundary with the scouting ladder (todo 603, steps 2 to 4): the ladder proposes data sources and primitive families, the grammar enumerates and registers over the terminal set fixed here. A ladder output enters only as a dated amendment that makes a new grammar version, never mid-run. Schedule (owner 2026-12-05): built ahead, landed in the re-pin window after the scope-all stage's compute; the first generated families run after the named families.

## 2. Definitions

Checked against `docs/foundation/glossary.md`; no new term without a definition here.

- **Grammar configuration.** One registered tuple: terminal set, operator set, window menu, maximum depth and size, enumeration order, in-fold selection rule, panel set, seed where one exists. Its hash is pinned at registration; changing any member is a new configuration.
- **Candidate.** An enumerated expression. It has a canonical hash (section 5) as its identity. A candidate is never a look and the library is never materialized (design 6.1.5).
- **Selected member.** A candidate's pooled out-of-fold series from the in-fold selection rule (section 6). It enters the vintage_1 StepM universe as a member of the configuration's attempt.
- **Emitted proposal.** A candidate named into a family pre-registration. A proposal is a hypothesis, never evidence; it is a look the moment its first real-data read happens (section 8).
- **Attempt.** As the glossary defines it: one counted, priced by the selection test. This design adds no new kind of attempt.

## 3. The grammar, version 1 (daily OHLCV, the stage 2 universe)

Version 1 enumerates on the daily clock over the point-in-time `universe_membership` panel (the todo's 931 names are the current stage 2 count; the universe is data, re-derived at run time, never a constant). Intraday terminals wait for grammar v2 behind todo 748's book certificates (open question 2).

- **Terminals (v1).** Daily returns (1-session log), log volume, log dollar volume, daily range (high minus low over open), the overnight and intraday return legs of the daily bar, calendar position (day of week, day of month), and the cross-sectional aggregates of each terminal (market and, where coverage allows, SCH sector mean and dispersion). Days since the last earnings event are not a terminal at v1 (the events table does not exist). Excluded at v1: raw-price levels (the raw-price feature antipattern), any terminal whose formula exactly reproduces an existing stored column (checked against `concept_registry` definitions at registration; the no-rematch list, section 5), and sector aggregates if SCH covers under 95 percent of the panel names (open question 3).
- **Operators, all causal by construction (design 6.1).** Lag, difference, trailing mean, trailing z-score, trailing rank (time-series), cross-sectional demean, cross-sectional rank, product of two terms. Ten operators; no learned operator, no division except by a positive trailing mean (a scale, never a signal, so no sign flipping through division).
- **Window menu (fixed).** 1, 5, 21, 63, 126, 252 sessions. Never swept; a new menu is a new grammar version.
- **Depth and size (fixed).** Maximum depth 2 (one operator on a terminal, or one operator on one such term), maximum nodes 7, matching design 6.1's "depth 2 to start".
- **Enumeration order (fixed, deterministic).** Breadth-first by depth, then by operator index in the order listed, then by window index in the menu order, then by terminal index in the order listed. A lazy generator walks this order; nothing downstream may reorder it.
- **Inside existing families first.** Each candidate declares its home family by operator signature: the mechanism classes of the ledger families map to signature patterns fixed in the registration (for example, a trailing z-score of returns under a cross-sectional rank is reversal-shaped; a difference of trailing means over two windows is momentum-shaped). A candidate whose signature matches no registered family class is still enumerated, but only classified ones can be emitted as proposals in v1 (new-family generation is v2; open question 5 carries the emission rule).
- **Declared memory.** Every candidate derives its E17 memory from its parse tree (the longest window chain plus the declared slots), design 4.5. The derivation is mechanical and part of admissibility (section 4).

## 4. Admissibility before registration

Structural only; nothing in this section reads real data. Every candidate passes at enumeration time:

1. Causal by construction: the grammar emits only the ten causal operators on lagged windows.
2. Finite declared memory: the parse-tree derivation terminates and is finite (design 4.5, E17's L rule).
3. Measurable at the timeframe: every primitive is a stored, registered, timeframe-applicable, non-timestamp-only quantity, the same rule the intraday n_looks entry states for columns (`docs/plans/methodology-change-ledger.md`, the measurable-column rule of 2026-12-04a and the intraday entry).
4. The sweep's refusal classes, applied structurally, all three of `services/ic_sweep_recorder.py`'s `_inadmissible`: path dependence (`refuse_path_dependent` in `src/intelligence/research/feature_inputs.py`, B1g: a stored value that depends on the series start has no finite memory); a pass-through of a path-dependent builder (`refuse_builder_path_dependent`, transitive through the subtree, todo 674); and regime origin (the walk-forward provenance check needs the covering batches, which neither the sweep nor the grammar's fold machinery reads, so the candidate is refused and disclosed). The expanding-output refusal of `src/intelligence/research/kernel_source.py` excludes any generated output with no finite memory. This is the 601 lesson in operator form: the grammar cannot generate what the sweep would refuse.
5. Data-quality classes on synthetic probes (owner ruling 2026-11-09): constant output, all-NULL output, exact duplicate of another candidate (section 5), and the volume, lookahead and basis probe analogs, each run on synthetic arrays the registration fixes.
6. Not an exact reproduction of a stored column (the no-rematch list).

There is no outcome-based admission (design 6.1.2: "No admission"). Nothing that reads real data may refuse a candidate; weakness and redundancy are handled by in-fold selection and ridge, never by a screen. A screen on the vintage before a walk-forward book on the same vintage leaks future information into the book (evidence framework section 6).

## 5. The dedup rule

The grammar must not regenerate the same candidate under a different name, within a run, across configurations, or across grammar versions.

- **Canonical form.** The parse tree serialized after: (a) constant folding; (b) dropping identity compositions (a lag of zero, a rank of a rank with identical parameters, `x - x`, `x / x` over the same subtree) and folding nested lags (`lag(lag(x, a), b)` is `lag(x, a + b)`; with lag and depth 2 in the grammar this escape is live, so the folding is part of the form, not an afterthought); (c) sorting the children of commutative operators (the product only; the other nine operators are not commutative); (d) numeric constants in a canonical decimal form. The candidate's identity is the sha256 of the canonical serialization.
- **Within a run.** The lazy generator skips any hash it has already emitted, so the enumeration never computes a duplicate block.
- **Across configurations.** The registration record carries the emitted-hash set of each configuration. A hash a new configuration re-emits is recorded as a duplicate and is not a new candidate: it is the same look if it is ever read, charged once.
- **Across grammar versions.** The same: v1.1 re-emitting a v1 hash names it in its ledger row as the same candidate (E18's no-silent-repeat rule; the ledger refuses only a true repeat). Changing the grammar after any result is a new, outcome-informed attempt with `informed_by` recorded (design 6.1.3).
- **No-rematch.** A candidate whose canonical form matches a stored column's kernel formula is refused at registration (admissibility item 6). The inventory of stored formulas is todo 744's checklist; the check is formula-level, not correlation-level, so it reads no data.

## 6. The in-fold selection rule, fixed before any panel is read

Todo 744's inventory, stated once and never swept:

- **Panels.** `universe_membership` primary and `universe_membership_core` (the families' two panels), 1d, scored only before `alpha.validation.oos_start`; the forward span is never read.
- **Target.** The S1 single-security residual target on the stage 2 universe, the one attempt 3b waits for per todo 440.
- **Folds.** Five expanding walk-forward folds over the scored span; each training span is at least 750 sessions; the final fold's out-of-fold span is at least 250 sessions. Fold boundaries are calendar-deterministic.
- **Criterion.** In-fold mean per-session cross-sectional rank IC of the candidate against the target. A candidate is inadmissible in a fold where it is finite on fewer than 20 names on any scored session (the construction coverage floor the families use).
- **Selection.** Exactly one candidate per fold: the highest in-fold mean IC, ties broken by canonical hash in lexicographic order (deterministic, reads no data).
- **Contribution.** One pooled out-of-fold series per panel: the concatenation of each fold's selected candidate's out-of-fold span, scored end to end by E17's timing statistic. A panel whose folds elect no candidate (every candidate inadmissible in every fold) contributes absence: that panel has no series, never a shorter one. The two panels are deduplicated against each other: if both elect the same canonical hash, the configuration contributes one series and the core panel's record names the duplicate (the same hash twice in StepM would double-count one idea). The configuration therefore contributes at most 2 series, one per panel (the skeleton's declaration), per configuration per grammar generation: a v2 grammar is a new attempt with its own declared 2, and the vintage universe grows only by the sum the declarations name.
- **Selection never sees out-of-fold rows.** The criterion is computed on the training span only; a fold's out-of-fold rows enter nothing until the selected candidate's series is scored on them after selection.
- **Fold boundaries (fixed).** The scored span (first scored session through the last session before `alpha.validation.oos_start`) is divided into 5 consecutive test spans of equal session count, floor division, remainder sessions to the last span. Fold k trains on the scored span's start through test span k's start (expanding). A fold whose training span is under 750 sessions makes the registration refuse: the span cannot host the design, and no boundary is shifted to make it fit.
- **Weighting.** The pooled series enters the S7 combiner with the other members; ridge weights it, fitted walk-forward on past data only, the existing `src/intelligence/research/combiner.py` machinery. No new selector is designed here.

## 7. Registration semantics

What registers, when, and where:

- **The configuration registers before any run.** The record: grammar version and hash; the terminal, operator and window sets verbatim; depth and size caps; the enumeration order; the selection rule of section 6; the battery cell id for the grammar size (section 8); the panel set; the declared n_looks in the exact strings the run's parser reads. The 2026-12-03i lesson binds: the bound is derived from the measurable declarations (admissibility items 3 and 4 applied to the terminal set), never hand-counted, and a run refuses unless the declared bound equals the attempts it will record. A real run refuses a dirty tree and a HEAD that is not an ancestor of origin/main, the sweep's rule.
- **A candidate registers as a UCR row when it is emitted as a proposal.** Enumerated-but-unselected candidates are not registered (the library is lazy and disposable); a candidate worth naming enters `concept_registry` (namespace `generated`, status `candidate`) carrying: the canonical hash (unique), the canonical form, the grammar version and configuration hash, the home family from the signature classification, the derived memory L, the admissibility checklist results, the panel, timeframe and horizon declaration, and a null pre-registration pointer. Only `ConceptRegistryService` flips the status; the lifecycle is the UCR's: `candidate` at emission, `shadow_only` at its first real-data read, `active` only through the standing promotion rules.
- **The attempt is a `research_run` row** registered before computing, so an aborted run is still counted (evidence framework section 6).
- **An emitted proposal's first read is a methodology-change-ledger entry** like any family registration, with the owner's veto window.

## 8. The counting discipline

Layered so the grammar's multiplicity is priced before it can touch data, and each generated hypothesis is a look the moment it is read:

1. **The configuration is one attempt** (design 6.1.3): one ledger row, registered before compute, charged once. Its internal multiplicity never charges per candidate; a library of 5,000 candidates is one attempt, not 5,000.
2. **The internal multiplicity is priced by the battery cell at the grammar size.** The shared H0 battery rule (size at 0.05, 0.01 and 0.00167 over 1,000 simulations, the B2 shared rule) runs on null panels at the declared candidate count and correlation structure through the full in-fold selection and the E17 statistic. A failed cell refuses the run before any real-data read. This is the honest price of "the grammar may be wrong about its own multiplicity": if selection leaks, size breaks, and the battery sees it.
3. **The selected out-of-fold members are declared and counted.** At most 2 series, one per panel and deduplicated across panels (section 6), enter the vintage_1 StepM universe and appear in the n_looks declaration. The cap is per configuration per grammar generation: each new configuration declares its own, so a chain of grammar versions grows the vintage universe by the declared sum, never by an uncounted drip. The vintage universe moves from about 4,898 series to about 4,900; the one-sided Bonferroni bound stays about z 4.26 (the queue's cost section), and StepM prices the correlated cells below that.
4. **An emitted proposal is a look at its first real-data read.** It charges the ledger count like any family member (the daily-residual precedent: members charge `alpha.research.budget_m`), declares its own n_looks, and stands in StepM. Since E18 (migration 516) the ledger does not refuse past M: `alpha.research.budget_m` = 30 remains the book-version power bar divisor (`alpha.research.screen_alpha` / M) and the disclosure count, and every attempt is priced by StepM at `alpha.selection.stepm.fwer`. Open question 1 asks whether emitted proposals should face a harder rule.
5. **A grammar changed after a result is a new, outcome-informed attempt** (`informed_by` recorded, design 6.1.3), and a hash it re-emits stays the same look (section 5).

## 9. Guards and compute

Design 6.1.4 and 6.1.5, restated as commitments: the S3 causality probe runs on a sample of generated members and `temporal_integrity` covers their inputs; generated members pass the missing-member rule and the E17 memory rule; the library is never materialized (about 5,000 candidates x 931 names x 5,000 sessions is about 93 GB in float32); in-fold IC uses per-fold sufficient statistics, one candidate block at a time, as `src/intelligence/research/combiner.py` already does for ridge. Determinism holds from the enumeration order and the fixed rules; once code exists, `repro_frozen` applies to every edit under the grammar's modules.

## 10. Gates, kill and forward

- **No-look gates, in order, none reads real data:** (1) the battery cell at the grammar size holds at all three sizes; (2) the declared n_looks equals the measurable bound derived from the registrations; (3) todo 744's inventory is complete (terminals, operators, windows, depth, order, selection rule, panel set, seed). A failed gate refuses the run; it counts nothing, because no data was read.
- **Counted kill:** the configuration's pooled series not in the StepM rejection set closes the attempt. There is no second configuration added after seeing a result.
- **Promotion:** as everywhere, net expectation at or above zero after costs (Alpaca: commission zero, sell-side fee plus spread) and one forward confirmation on the book's own unsearched span.
- **Forward source:** daily OHLCV keeps a feed (the queue's lapse check keeps family 7 on daily OHLCV), so a detection can start a forward span.

## 11. What the interim read forbids

Until the owner adopts the design and the registration is filed with its ledger entry:

- No enumeration against real data, and no fold, window, terminal or selection-rule choice from anything read on this data. The order is fixed: this draft, the owner's veto window, the registration entry, the battery cell, then the run.
- No candidate is measured outside the configuration's attempt; no emitted proposal reads data before its family pre-registration is filed.
- A look taken early is a counted attempt with `informed_by` disclosure, never a quiet one.

## 12. Open questions for the owner

1. **Hard cap or count-and-price for emitted proposals.** E18 removed the refusal past M = 30; today every attempt is recorded and StepM prices them all, with M the book-version power bar divisor and disclosure count. Should generated-emitted family pre-registrations face the hard budget instead (the brief's phrasing "the budget is 30 for the vintage" read literally), or does current law apply? Recommendation: current law; a hard cap on the machine's output while named families pass through it unpriced would be a rule the evidence does not treat symmetrically.
2. **Intraday terminals in v1.** Design 6.1 lists returns at each clock; todo 440 scopes v1 to daily OHLCV and todo 748's certificates gate intraday family runs. Recommendation: v1 daily only; intraday terminals arrive as grammar v2 after 748.
3. **SCH sector terminals.** SCH holds 1,551 symbols; sector coverage of the panel names and the point-in-time rule need a check before sector aggregates register. Recommendation: exclude them from v1 if coverage is under 95 percent.
4. **Corpus terminals.** May the grammar use scope-all computed columns as terminals (reuse), or only raw primitives? Recommendation: raw primitives only in v1; reuse would make the grammar's multiplicity depend on another run's output and couple two counted paths.
5. **Emission authority.** Who names an emitted proposal into a family pre-registration? Recommendation: the standing rule of design 6.1.6 (a selected member with lasting contribution earns the emission), with the owner's veto per family as everywhere.

## 13. Draft ledger entry (not filed)

"Registration of the generated_family grammar, configuration v1 (attempt 3b). Counted design choices: the terminal, operator and window sets verbatim; depth 2, size 7; the breadth-first enumeration order; five expanding folds, one selected candidate per fold, one pooled out-of-fold series per panel, at most 2 series into vintage_1; the battery cell at the grammar size as the multiplicity price; the canonical-hash dedup across configurations and versions. No admission screen exists; selection is in-fold only (design 6.1.2). Looks: the configuration attempt plus at most 2 series, declared before the run; no emitted proposal has read data. Lookahead guard: causal operators only, declared memory per parse tree, the forward span never read."

## 14. Not registered here

New-family generation and intraday terminals (grammar v2, behind 748 and open question 2); learned operators; regime-conditioned enumeration; the scouting ladder's steps 2 to 4 (todo 603); the build itself (todo 440's enumerator, selector and battery cell code, landed in the re-pin window).
