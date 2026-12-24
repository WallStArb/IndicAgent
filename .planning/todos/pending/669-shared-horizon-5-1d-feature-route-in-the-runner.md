---
status: pending
objective: O1
priority: P2
filed: 2026-11-24
source: indicagent-3d family-order note (docs/plans/2026-11-24-family-order-after-1d-corpus.md), lead ruling 2026-11-24
---

# Horizon-5 1d stored-feature route: Parts A and B, the refused routes and the holds

## What

The route landed (99a1b527c, migration 624, `select_books` refuses an unattested horizon). Its Part C battery belongs to
[442](442-attempt1-single-family-and-pod-books-e17-memory-rule.md) now. Left here: the declared Parts A and B runs, the
routes still refused and the owner hold.

Gate: before H-B registers (deferred [800](../deferred/800-idea-lane-prereg-drafts-register-and-run.md), ledger
2026-11-28a).

## Open

- Parts A and B (seed bases 23M and 24M, 21M and 22M): ledger draft 2026-11-27b was never appended; the owner confirms
  it, then they run as heavy jobs (`docs/research/handoff-669-656-landing-2026-11-27.md`), then `bind_battery_pass.py`.
- E17 for books over daily series, and B3 power.
- From todo 588: the static-mean and time-of-day stress cells cannot fail by construction (dollar-neutral weights and the
  lagged cell mean remove them), so either the static gate certifies nothing and is deleted, or real panels carry a
  static component the cells do not model. Decide with a measured real-data example.
- From todo 588: the two `rk_vwap_dev` certificates stay withheld. Rebuild the volume-basis proof (tag
  `archive/588e-volume-basis-2026-11`) only when a preregistration names an `rk_vwap_dev` member.
- Members with memory: the certificate's memory bound is blind to builder-windowed pass-through columns (declared 0,
  true window 21 to 252); take the true window or refuse them before any new certificate.

- [ ] (586) The persistent battery's failing gating cells must hold: f1d_tau60, f1d_tau200, f1d_static_tau200, f5m_tau200, f1d_s5_tau200, f1d_s21_tau5, f1d_s63_tau5, f1d_s63_tau60, f1h_s21_tau5, rk_price_percentile_w126_1d, book1h_f1d_tau200. Members on those routes stay refused until then; the recovered statistic is on main (`hac_persistence.py`).
- [ ] (547) Owner hold, S1 drift: the daily residual momentum members and `reversal_5_skip1` are not certified (S1 leaks a per-name drift); no real run of that family before an S1 from the rebuilt table and a fresh pre-registration with a new seed base.
- [ ] (547) Books over a daily series still use the original statistic; close before one exists. B3 power still open.

## Done when

Each box is closed by a passing cell, a recorded refusal or an owner ruling.

Design and member tables: `git show 940b5d2fa:.planning/todos/pending/669-shared-horizon-5-1d-feature-route-in-the-runner.md`.
