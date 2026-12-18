# Jump/Diffusion Decomposition (stub)

Status: DEAD, run 2026-08-07. Stub 2026-12-18. The full text moved to `docs/research/archive/measurement-jump-diffusion-decomposition.md` (history: `git log --follow -- docs/research/archive/measurement-jump-diffusion-decomposition.md`; last full commit before the move `803294354`). The old path stays because `docs/research/construction-verdict-ledger.md` (append-only) and the thesis doc cite it. Verdict summary: `docs/research/summary-cards/legacy-jump-diffusion-decomposition.md`; ledger row `jump_diffusion_decomposition`.

Candidate: bipower-variation `jump_ratio` as a feature, tested for partial IC beyond `garch_ratio` and `hurst`. Origin: post-mortem of Phase 167's retraction (the `ctf_momentum` lookahead, todo 243), part of the discovery track.

## Result (SPY pilot, run 2026-08-07)

DEAD. `n_boot=500`, `block_size=26`, bootstrap seed 42 (the script's `--seed` default), `min_reliable_n=100`, joined n=2,206 (the thinnest cell, `trending_down`, has n=144).

| Cell | n | partial_ic | 95% CI |
|---|---|---|---|
| POOLED | 2206 | 0.0210 | [-0.0228, 0.0676] |
| regime=ranging | 319 | 0.0253 | [-0.1084, 0.1472] |
| regime=transition_down | 660 | 0.0253 | [-0.0466, 0.1008] |
| regime=transition_up | 469 | 0.0269 | [-0.0799, 0.1259] |
| regime=trending_down | 144 | 0.0679 | [-0.0207, 0.1851] |
| regime=trending_up | 614 | 0.0116 | [-0.0848, 0.1116] |

The confidence interval crosses zero in every cell, pooled and all five regimes, which is the pre-registered dead rule. The jump ratio adds no incremental IC beyond `garch_ratio` and `hurst` on this pilot.

Script `scripts/analysis/jump_diffusion_decomposition_spy_pilot.py` was deleted in `e2cc0299d` (186-16); read it with `git show e2cc0299d^:scripts/analysis/jump_diffusion_decomposition_spy_pilot.py`.
