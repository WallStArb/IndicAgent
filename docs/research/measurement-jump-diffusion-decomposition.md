# Jump/Diffusion Decomposition (stub)

Status: DEAD, run 2026-08-07. Stub 2026-12-18. The full text moved to `docs/research/archive/measurement-jump-diffusion-decomposition.md` (history: `git log --follow -- docs/research/archive/measurement-jump-diffusion-decomposition.md`; last full commit before the move `803294354`). The old path stays because `docs/research/construction-verdict-ledger.md` (append-only) and the thesis doc cite it. Verdict summary: `docs/research/summary-cards/legacy-jump-diffusion-decomposition.md`; ledger row `jump_diffusion_decomposition`.

Candidate: bipower-variation `jump_ratio` as a feature, tested for partial IC beyond `garch_ratio` and `hurst`. Origin: post-mortem of Phase 167's retraction (the `ctf_momentum` lookahead, todo 243), part of the discovery track.

## Result (SPY pilot, run 2026-08-07)

DEAD. `n_boot=500`, `block_size=26`, joined n=2,206. The confidence interval crosses zero pooled (partial IC 0.0210, CI [-0.0228, 0.0676]) and in all five regimes (largest, `trending_down`, 0.0679 at n=144, CI [-0.0207, 0.1851]), which is the pre-registered dead rule. The jump ratio adds no incremental IC on this pilot. Script: `scripts/analysis/jump_diffusion_decomposition_spy_pilot.py`.
