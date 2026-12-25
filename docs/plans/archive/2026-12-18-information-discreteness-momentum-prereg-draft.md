# Pre-registration draft: information discreteness x residual momentum (parked)

Status: PARKED 2026-12-18, unapplied; nothing counted, nothing filed, no spec on disk, no return read. Not claimable until it has its own battery pass (below), the determinism proof path is open (todo 746) and the heavy slot frees. Form: `docs/plans/2026-12-04-family1-short-interest-prereg-draft.md`. Prior text: the information discreteness prior in `docs/ideas/2026-12-04-post-sweep-hypothesis-queue.md`.

Governing rules: E17, E18, E21, `.claude/rules/research.md` (executable returns only, controls never members, costs never enter a test statistic).

## 1. Prior history that binds this draft

Member M3 `residual_momentum_12_1_continuity` was dropped from the daily residual family by ledger amendment A4 (2026-11-21c): its battery cell `daily_s1_hostile` / M3 at alpha 0.05 exceeded its per-2,000 bound of 123 in three blocks (127, 126, 114) and failed the pooled replication, 240 against 233. No look was spent. Any return of this member needs its own battery pass, declared before it runs, with seed bases disjoint from those listed in 2026-11-21c.

## 2. Hypothesis and sign

Among names with similar 12-1 residual momentum, those whose formation return arrived as many small same-sign days continue more than those whose return came in a few large days (Da, Gurun and Warachka 2014, RFS). Published prior, not evidence. Sign +1 on the product of momentum and the centred cross-sectional rank of continuity. Residual-window product on S1 residuals is this lane's transfer of the paper's raw-return sort, labelled inference.

## 3. What is new and what is not

The path-shape ingredients are already stored columns, so they are not new:

- `updown_ratio_fast` and `updown_ratio_slow` (windows 5 and 20) and `efficiency_ratio_fast` and `efficiency_ratio_slow` (windows 10 and 50), kernels in `src/intelligence/features/kernels/price.py` near line 1313, wired in `src/intelligence/features/feature_factory_config.py`. They are likely among the 237 columns of the 1d sweep (ledger 2026-12-15d); UNVERIFIED which cells, check against the sweep record before filing.
- Only the 12-1 residual-window product of continuity with `residual_momentum_12_1` is new. Earlier drafts said no stored feature conditioned on path shape; that was wrong for the short windows and is withdrawn.

## 4. Members, looks and the family it joins

One member D1 (the product, sign +1), one horizon (h = 5), `kind: family`, `factor_spec: vintage_1`, construction `rank_vol_neutral`, windows read from APR. Series count: 1, as the prior doc states ("1 series (h = 5), 2 with h = 21"). The drafter's earlier figure of 2 was a convention (one series per panel on two panels); the panel convention of the other drafts is TO FILL against the daily residual prereg before filing. The series joins the vintage_1 StepM universe; the current universe count is TO FILL from the latest ledger n_looks entry (1d was 1896 on 2026-12-15d). The sweep IC of the stored columns has been seen, so the entry carries an `informed_by` disclosure. h = 21 waits for todo 547 and is a new counted attempt.

## 5. Must exist first

1. A new kernel and a research-layer family module for the 12-1 residual-window product (code in a detached worktree off `origin/main`, after the 442 chain ends).
2. Its own battery pass after amendment A4, all cells, declared before it runs.
3. Determinism proof for the research-layer edit (`repro_frozen`); vacuous until todo 746 is ruled, so `tools/gate.py` fails loudly on such an edit. Blocked until then.
4. Migration: none.

## 6. No-look probes

Reads no return: finite share per year of the product; rank correlation of the new continuity statistic with `residual_momentum_12_1`, with the stored volatility columns, and with `updown_ratio` and `efficiency_ratio` added as controls (never members). A look taken before filing is a counted attempt with `informed_by` disclosure.

## 7. Pass rule and heavy-order position

Detection: D1 in the Romano-Wolf StepM rejection set at 0.05 over the vintage_1 universe; a fail is a counted null and no window, sign or variant is added after a result. Promotion needs a book registration, positive net expectation after measured spreads (todo 553) and one forward confirmation. Compute cost: unknown, measure on the smoke. Claimable false; queue rank TO FILL from `docs/ideas/2026-12-04-post-sweep-hypothesis-queue.md`.

## 8. Open question for the lead

Is a battery-oversized statistic acceptable on a fresh battery, or does A4 imply a redesign (rank the product, or condition by terciles as the paper does)? Any redesign is declared before the battery runs.
