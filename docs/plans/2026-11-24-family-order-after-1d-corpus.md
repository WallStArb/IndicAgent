# Family rules after the corpus: what still binds

Status: condensed 2026-12-05 to the rules that still bind. The order of families after the counted
answer is `docs/ideas/2026-12-04-post-sweep-hypothesis-queue.md`; the books and the forward span
that come before them are `docs/plans/2026-12-05-path-to-first-frozen-book.md`. The design note of
2026-11-24 (indicagent-ee: the vintage-1 outcomes, the look accounting and a ranked list written
before the counted state was reset) is in git history as of `0fd37ebc5`. Its outcomes were voided
by ledger 2026-12-03b and count toward nothing.

## Limits that bind every family

- E21 lift. The 2026-11-22 lift covers price-derived 1d families and the 2026-11-28a ruling extends
  it to feature-vector families by materiality. A family on a new data source needs its own
  clean-data ruling.
- `no_fill`. Warmup is masked by declared memory (B1g). Path-dependent columns are refused. A
  regime column is refused unless every covering batch comes from the rebuild writer (B1j,
  `feature_inputs.refuse_regime_columns`).
- Runner routes. Input members run at horizon 1, equal weight, in one family, never beside
  residual-return members (`runner._check_supported_subset`, `_check_input_mix`; todo 588 m3). The
  horizon-5 route from a stored 1d column to a 1d book landed with todo 669; its battery runs
  (Parts A, B and C) are open. Every family since E23 is at h = 5.
- Selection statistic. Selection uses the statistic the member is certified on (ruled 2026-11-27):
  `statistics/stepm.py` stays byte-identical and `statistics/stepm_persistent.py` re-tests a
  persistent member's series at its recorded overlap and persistence lags.
- Kernels. A family cannot dodge the corpus by recomputing a stored column as a kernel at its
  stored window (design D5, `kernel_source.py` docstring).
- Quality. Fundamentals are not held as point-in-time facts
  (`docs/ideas/2026-12-05-fundamentals-lane-charter.md`), so quality is not testable on the vintage.

## Regime columns

The 13 HMM columns are object dependent: a value exists only where a segment is written (ledger
2026-11-24d). Rules for a regime-segmented spec:

- A name-day without a written segment is NaN, never a state and never a default bucket.
- The spec discloses the per-year share of member cells that have a written segment
  (`pilot_hmm_written_share`).
- Degenerate-occupation refusal is a causal but non-random selection on each name's own path
  (todo 583: at K = 3, 21.5 percent of 1d segments refused and 1.7 percent of names with no
  output). That selection must be stated, not corrected.
- A contrast that recomputes the unconditional member on the same name-days is a new series and is
  counted.
- Conditioning enters only as one pre-registered S7 variant on continuous states, never on buckets
  (design 5.2).
- The labels are seed-brittle at one restart (todo 108, measured 2026-12-01): the first
  regime-conditioned family registered triggers the multi-seed rebuild, with a methodology-change
  entry.

## IC measure and the runner

`ic_measure` is a measurement and proposer (`alpha.ic_measure.horizons` 1d: 1, 5, 21, 63). E21
counts every recorded cell as a `research_run` evidence attempt through the sweep recorder (todo
671), and a sweep declares its `n_looks` from the registry before it records (ledger 2026-12-03i;
the 1d batch is 1,624). Targets are price-only and disclosed (ledger 2026-11-24e, todo 666); a
counted family that holds across a session boundary declares `panel.total_return`. A family the
sweep prompts carries `informed_by`.

## Risks that still bind

1. Forward power. Books with `feature_vectors` members confirm only after their freeze and never
   before 2026-08-08, and a power-dated test more than 3 years out refuses promotion (E18). Slow,
   low-IC members may never confirm; check the span synthetically before a book is frozen.
2. Total-return thinning. Dividend coverage is 59.7 percent of member cells (ledger 2026-11-21d)
   and the uncovered member names are dead. A total-return family is scored mostly on covered
   names, which tilts toward survivors: disclose it.
3. The heavy slot. The batteries, the records and every counted run share one slot under the DIMM
   cap, so a family's cost is the heavy hours it adds.

## The combined-feature book (owner 2026-12-05)

After the books built from the selected cells, the first new research design is one book over every admitted daily feature at once: a regularized linear combination fitted walk-forward with in-fold signs and judged as one counted attempt. The fitting stays inside training folds, which E18 does not count; the book's out-of-sample series is the attempt. Todo 442 holds its prerequisites, the multi-input battery certificate at the real member count. It runs beside the frozen daily residual family.

## Segment disclosure (owner 2026-12-05)

Every family and book test reports its result by liquidity, size and idiosyncratic-volatility segment, beside the pooled figure, and the search steers toward the segments where effects are strongest. The pooled statistic stays the test statistic: a segment becomes a counted member only when it is registered as one, before the read that would choose it. Todo 747 holds the build.

## Timeframes by default (owner 2026-12-05)

Features and families include daily and intraday bars by default: every feature is computed and tested on every stored timeframe (5m, 15m, 60m, daily), and a family found on an intraday clock is registered on that clock and at the daily horizon from the intraday source when the data allows. A narrower scope is the exception and states why. Todo 748 holds the 15m and 5m book certificates.

## The machine proposes (owner 2026-12-05)

The machine generates hypotheses, tests them at scale, and proposes new ideas inside existing families and new families. A proposal is a hypothesis, never evidence: it enters through a pre-registration and a ledger declaration before its first real-data read, the grammar's in-fold selection is fixed before the panel is read, and a proposal chosen because a person saw a result says so. Todos 440 and 603 hold the generation; queue family 7 is its first family.
