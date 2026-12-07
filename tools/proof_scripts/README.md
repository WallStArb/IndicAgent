# Proof scripts (todo 746 replay set)

Replacement proofs for the voided frozen verdicts, run against a worktree with `REPO=<worktree>`
(classify.py hard-codes the shared checkout path instead). All but classify.py read
`market_data_ohlcv_tradeable` up to 2025-10-01 through `Settings().database_url`; none writes.

- `startindep.py SYM TF NSESS SINCE`: computes the `session_vp` and `session_levels` outputs and
  `above_wk_vwap` on the full history and on a slice starting at the 21st session. It prints the last
  bar offset where the two differ and lists columns that converge after their declared
  `anchored_reach`. NSESS is parsed but unused.
- `g2check.py SYM TF SINCE`: the same full-versus-later-start replay (start at one third of the rows)
  for the 11 group 2 columns, compared with each column's declared effective memory (OK or LATE). It
  then diagnoses late mismatches in `momentum_vol_regime_product`, `hv_ratio` and `momentum_z_fast`,
  including the float32 stored dtype.
- `g3check.py SYM...`: on real daily bars, rebuilds the five bar statistics (`BAR_STATISTICS_COLUMNS`)
  from a window cut to each column's `builder_reach` at about 40 end points and counts mismatches
  against the full-history build (0 expected). Also prints the build time per row.
- `g3cost.py`: times `build_bar_statistics_series` and `build_distribution_series` over the 20
  names with the most daily rows since 2025-09-01.
- `classify.py`: for a hard-coded list of column names, reports whether `refuse_path_dependent`
  or `refuse_builder_path_dependent` refuses it, labelling each path, builder, regime or ok.

These are one-off proofs, not CI tests; they carry no assertions beyond what they print.
