# Unified orthogonalization layer (stub)

Date: 2026-07-14, superseded 2026-07-18. Status: SUPERSEDED, never built. Kept at this path because `.planning/IDEAS.md` and `stratification-dimension-unification.md` cite it. Full text: git history before this commit.

Proposal: one `OrthogonalizationEngine` batch service applying "residualize, measure incremental value, threshold" at four layers: feature (partial or residual IC), regime (substitution test plus orthogonality study), prediction (incremental R2 of combining predictors) and portfolio (position correlation matrix, effective N from eigenvalues, Kelly f* = mu / (sigma2 x N_eff)).

Verdict: not wanted as a unified service; each level already had a home. Feature level was rejected by the retrieval-engine rescope (a second redundancy implementation next to the live Ledoit-Wolf cluster deflation). Regime level went to the stratification unification gates (partial-IC-Sharpe improvement above 10% in at least one joint cell with N > 20,000 bars). Prediction level was moot once retrieval outputs became ordinary predictors. Portfolio level duplicated the sizing and risk phase.

Idea worth keeping (the only open item): the shared operation is the same at every layer, but design the shared contract only after the second and third layers have shipped real implementations (rule of three). Then extract only a Ring 0 math library (residualization, partial correlation, incremental R2, effective N via eigenvalues) into `src/core/`, not a shared service or governance contract, since each layer's plumbing differs. Trigger and status live in `.planning/IDEAS.md` ("Generic orthogonality/redundancy gate").
