# Segment disclosure: design draft (todo 747)

Status: DESIGN 2026-12-06, reconciled with the lead's brief; the implementation plan is `docs/plans/2026-12-06-segment-disclosure-plan.md`, which adds the regime-state axis named in section 6. Written by indicagent-3b for lead indicagent-45. No return, target, IC value or sweep result was read to write it; the reads are code and documents. Nothing here is filed or counted.

Governing rules: owner ruling 2026-12-05 (todo 747; unified design 5.2 rule 5): every family and book test reports by liquidity, size and idiosyncratic-volatility segment; the pooled statistic stays the test statistic; a segment chosen for promotion is declared before the read that chose it, or it is a counted member. Research invariants `no_fill` and `point_in_time`. APR: every tunable number is an APR key.

## 1. Intent

A reader of any attempt should see which names carry its effect: published anomalies concentrate in smaller, less liquid, more volatile names, and the search steers toward the segments where effects are strongest. The table is disclosure. It decides nothing, gates nothing and is never a test.

## 2. What exists today (read 2026-12-06)

- The parked StratificationDimension design (phase 145) is a plan with no code. Its reusable part is vocabulary: a `causality_basis` per provider and labels that mean something only as a (dimension, label) pair. Its regime hosts are not what this needs.
- The evidence record (`evidence.py` `evidence_record`, schema `research_evidence_v4`) carries per-period means and a per-member contribution block, and no per-name breakdown. Its keys are pinned by `tests/unit/research/test_runner_evidence.py`.
- At scoring time the runner holds everything the table needs: `panel.close`, `panel.volume`, the S1 residual returns (`Residuals.bar`) and the tested weights. No panel field, snapshot or spec has to change.
- There is no point-in-time market capitalization anywhere. Float and shares come from restated statements, and the one stored size-like column, `size_proxy`, is the trailing mean of `ln(close * volume)` over 63 sessions: a smoothed log dollar volume, which is a liquidity measure.
- The stage 2 universe's own liquidity statistic is the trailing 60-session median of close times volume (the stage 2 pre-registration).

## 3. Finding for the owner: the size axis

The ruling names three segments. Two can be built honestly today. Size cannot: the only size-like quantity is dollar volume, so a "size" tercile would restate the liquidity tercile under another name, and a reader would take "small names" for what is in fact "illiquid names". An earlier draft already met this and called dollar volume a size bucket (the special-situations pre-registration draft, 2026-12-05, rejects market-cap terciles because shares are unstable).

Recommendation: ship the two honest axes now and open the size axis when a point-in-time shares source exists (an as-filed shares history, a data-adjacency item). The alternative, reporting `size_proxy` as size with an overlap matrix beside it, is honest only if the reader reads the matrix; it is the owner's call (section 8).

## 4. The bucket definitions, fixed before any return is read

Each is point in time: a name's label at row d uses bars through d only.

| Axis | Variable at row d | Source in the runner | APR key (default) |
|---|---|---|---|
| Liquidity | Trailing 60-session median of close times volume | `panel.close`, `panel.volume` | `alpha.research.segment.liquidity_window_sessions` (60) |
| Idiosyncratic volatility | Trailing 60-session standard deviation of the S1 residual return | `Residuals.bar` | `alpha.research.segment.idio_vol_window_sessions` (60) |
| Size | Not built until a point-in-time shares source exists (section 3) | none | none |

Why these: the liquidity statistic is the one the universe itself is built on, so a reader can relate a segment to membership; the residual return is the quantity the book predicts, so its volatility is the book's own idiosyncratic risk. The windows are the owner's to change; changing one after a result is a new table, never an edit of a recorded one.

Rule: at each row, names with a position and a finite variable are split into terciles of that row's cross-section (low, middle, high), ties ordered by the panel's symbol order. A session with fewer than `alpha.research.segment.min_names` (30) eligible names has no split. A name with no variable, or on a row with no split, is `unclassified`.

Terciles rather than quartiles: about a thousand names a segment on this universe, so a segment mean is stable; terciles are also the earlier draft's choice.

## 5. The table

Per segment, per axis:

- name-days, and the mean number of names a session;
- the segment's mean contribution to `D_s` a session, and its share of the pooled mean;
- the HAC t of that contribution, at the pooled statistic's own bandwidth rule (Newey-West for `e17`, the widened bandwidth for `e17_persistent`);
- the hit rate.

The contributions are additive: each name belongs to exactly one segment on an axis, so the segment series, `unclassified` included, sum to the pooled `D_s` up to rounding. A test pins that. The pooled statistic stays the runner's own number and is never recomputed from the table.

Beside the axes, an overlap matrix: the share of name-days in each pair of labels, so a reader sees how redundant two axes are.

## 6. How it is built

- A new pure module, `segments.py` in `src/intelligence/research/`: the two variables, the tercile split, the per-name timing terms, and the table. Pure functions over arrays; state nowhere.
- `timing.py` keeps its certified definitions. The per-name terms are formed by one new function beside `timing_series`, with the same inputs and the same `live` rule, so the terms are exactly what the statistic summed.
- `evidence_record` gains a `segments` argument and key in every family member record and every book record; the schema moves from v4 to v5 and the pinned-keys test moves with it.
- The APR keys land with one migration (APR Step 1: `config_schema`, `config_history` and `config_state` in one transaction).
- The regime table of design 5.2 rule 1 is a second caller of the same function with a time-series label column instead of a per-name one. It is named here, not built here.

What does not change: no spec field (every recorded spec hash holds), no panel field, no snapshot byte, no ledger table.

## 7. Counting and steering

The table discloses an attempt already counted. It adds no attempt and no look: it reads only the terms the statistic already read. A segment that a person then promotes is a registered member with its own pre-registration and ledger declaration, or it is a counted attempt with `informed_by` naming this record.

## 8. Open questions for the owner

1. The size axis. Recommendation: two axes until a point-in-time shares source exists; file the source as a data-adjacency item.
2. Terciles (recommended) or quartiles.

## 9. Cost

A few passes over arrays the runner already holds: negligible beside any run.

## 10. Gates

- Research code: build ahead on a `wip/` branch and land in the re-pin window; the determinism proof todo 746 rules by then.
- An independent review of the spec and of the landing; the suite by exit code.
- The bucket definitions are registered in a ledger entry before the first record that carries the table.
