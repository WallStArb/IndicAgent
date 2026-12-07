# Bottom-up architecture audit of the v3.x system (stub)

Date: 2026-07-02. Status: historical audit; most findings were acted on (v2.x deleted, ensemble chain deleted in phase 186). Full text: git history before this commit.

Method: direct inspection of the running system (systemd state, live row counts, `config_state` against code greps, full reads of the v3.0 core services). Findings worth keeping as lessons:
- The documented "two coexisting pipelines" story was false on the ground: the v2.x real-time path was dead, 42 of 70 tables had zero rows, and the v3.0 feature leg published into a topic with no consumer unit. Check live state before trusting a status doc.
- The OOS holdout existed as a config key (`alpha.validation.oos_start`) and was enforced nowhere; the corpus run trained through the last bar. The most important rigor gap found; led to the write-once key and the OOS evaluation protocol.
- 98.3% of alpha events sat in the 5m band already shown cost-negative, and the cost-hurdle APR keys were all 0.0 so the gate was a no-op.
- `market_data_ohlcv` was about 81% synthetic padding (SPY 5m: 855,626 of 1,050,794 rows with volume = 0); led to the tradeable view and the no-fill invariant.
- APR calibration had never happened (zero `ml_learned` writes), and about 15 `alpha.*` keys had no reader.
- A single `regime` column mixed cross-sectional and per-symbol HMM label vocabularies with no scope qualifier.
- `ON CONFLICT DO NOTHING` with a static `weight_version` silently kept stale ensemble weights (silent wrong answers are worse than loud crashes).
- Clustering was computed twice by different algorithms, one output orphaned; `feature_registry` duplicated `dataclasses.fields()`.

Restructuring proposed: delete v2.x in fact and in docs; stop void-publishing; name and formalize the corpus run; enforce or delete the OOS key; fix regime label integrity before trusting more IC; fix the weight lifecycle; share a batch-service common layer; consolidate the instrument registries; session-canonical bars.

Outcome: synthesized into `docs/foundation/business-requirements.md` (cites this audit for what the system actually did on 2026-07-02); the removals are recorded in `.planning/STATE.md` and the phase 185-45 and 186 records.
