# IndicAgent Intelligence Platform Documentation

**Version:** 3.0
**Status:** current
**Last Updated:** 2026-12-26

---

## Documentation Taxonomy

Start at `foundation/system-overview.md`. Each folder owns a domain: `foundation/` (canonical designs, registries and vocabulary), `operations/` (runbooks), `reference/` (lookup: gotchas, cheatsheet, API notes), `plans/` (operative designs, the methodology ledger, preregistrations). The layers as built are `foundation/layer-map.md`; the IC rules are `foundation/ic-measurement-methodology.md`.

Docs declare a `Status` (`draft`, `design`, `current`, `archived`; see `foundation/documentation-system.md` §3). Read it before citing a doc.

---

## Working on the platform?

**→ [System overview](foundation/system-overview.md)**: start here; the pipeline, the corpus run, the layer and ring map, and the one owning file for each fact
**→ [CLAUDE.md](../CLAUDE.md)** — Primary reference: architecture, commands, conventions, gotchas
**→ [Unified research-to-production design](plans/2026-09-26-unified-research-to-production-design.md)**: the governing design (adopted 2026-09-26, E18)
**→ [Roadmap](../.planning/ROADMAP.md)** - Phases and open plan boxes; order is in [priorities](../.planning/todos/PRIORITIES.md)
**→ [Ideas](ideas/)** — Research and strategy docs (living workspace)

---

## Folder Index

### `foundation/` — stable — Immutable truths

WHY+WHAT: principles, naming rules, AI working rules. These change rarely.

| File | Description |
|------|-------------|
| `how-the-system-works.md` | The architecture, the process and their reasons, for an outside reader; includes known limits |
| `north-star-truths.md` | The twenty-two truths in plain language, and where each is enforced |
| `principles.md` | Renaissance principles applied to market intelligence |
| `ic-measurement-methodology.md` | IC measurement rules as built (`src/intelligence/measure/`) |
| `glossary.md` | Controlled vocabulary — every domain term has exactly one definition |
| `product-laws.md` | Six philosophical and economic principles governing product reality |
| `naming-system.md` | Complete vocabulary system — rings, taxonomy, surfaces, evolution |
| `documentation-system.md` | Documentation taxonomy and verification lifecycle |
| `design-principles.md` | How components and code are shaped; the binding DAG invariants are in CLAUDE.md |
| `system-overview.md` | The map: pipeline, corpus run states, layers and rings, fact-owner table, links to every canonical doc |
| `corpus-run-lifecycle.md` | Corpus run lifecycle: steps, gates, hold and quiesce, resume, apr_hash versus code key, who writes what |
| `counted-answer-runbook.md` | The counted answer from pilot to `select_books`: steps, preconditions, writes, known failure modes |
| `look-counting.md` | What a look is, `vintage_1`, how `n_looks` is derived and declared before a record, attestation |
| `layer-map.md` | Every pipeline layer as built: tables, single writers, modules (test-enforced) |
| `canonical-truth-registry.md` | Vendor truth: provider matrix and why each canonical writer is the one; the full table-to-writer list is `layer-map.md` |
| `adaptive-parameter-registry.md` | APR full specification — all tunable numeric values |
| `apr-calibration-backlog.md` | APR calibration backlog |
| `instrument-data-model.md` | Base entity model for symbols — `instruments`/`instrument_metadata`/`instrument_annotations`/`instrument_tags`, how ITR and CVR attach on top |
| `instrument-tag-registry.md` | ITR full specification — instrument classification/exposure tags, TagCalibrator |
| `instrument-onboarding-sop.md` | Instrument onboarding SOP: source, select, classify, manifest, backfill, verify, promote |
| `controlled-vocabulary-registry.md` | CVR full specification — symbolic taxonomies, VocabularyService, drift auditor |
| `unified-concept-registry.md` | UCR full specification: recipe lifecycle, ConceptRegistryService; the recipe book (built in phase 187) |
| `security-classification-hierarchy.md` | SCH: asset class > sector > industry group > industry, point-in-time and append-only (Layer 1 built in Phase 182) |
| `musk-5-step-process.md` | Musk's 5-step design process: make requirements less dumb, delete, simplify, accelerate, automate |
| `performance-investigation-sop.md` | Performance and throughput investigation SOP |
| `harness-improvement-sop.md` | Harness improvement SOP: instrument, retro, mechanize, predict, judge, prune, recurse (core, owner 2026-11-27) |
| `timescaledb-compressed-column-migration.md` | TimescaleDB compressed-column migration pattern |
| `business-requirements.md` | IndicAgent business requirements |

### `operations/` — stable — Sysadmin HOW

Production procedures: deployment, monitoring, troubleshooting. Check each Status line.

| File | Description |
|------|-------------|
| `operations-infrastructure.md` | Systemd, Docker, servers, deployment |
| `operations-database.md` | TimescaleDB: tables, nightly bar chain, Postgres settings, migrations |
| `operations-observability.md` | Operational runbook: Grafana dashboards, alert rules, troubleshooting |
| `operations-security.md` | Where access state, tunnel ingress and secrets are recorded |
| `operations-disaster-recovery.md` | DR: WAL archive, base backups, restore drill, data mirror, RPO and RTO |
| `owner-action-sheet.md` | Owner action sheet: the open owner steps and decisions with commands, checks, deadlines and recommendations |
| `operations-promotion-protocol.md` | Promotion protocol: StepM selection, positive net expectation, one forward confirmation |
| `corpus-rerun-runbook.md` | The corpus rerun step runner (186-31): launch, resume, disk, refusals, recovery |
| `guarded-run-runbook.md` | Guarded heavy launches: host gate, DIMM watchdog, pilot, stage, IC measure, run-exit and memory records |
| `corpus-first-run-disclosures.md` | Disclosures of the first corpus run |
| `post-rerun-regime-and-concept-prep-runbook.md` | Regime and concept preparation after a corpus rerun |
| `stage2-membership-rebuild-runbook.md` | Rebuild of the stage 2 universe membership |
| `split-sweep-gate.md` | Split sweep gate parameters |
| `economic-series-alfred-reload-runbook.md` | Reload of the FRED series with ALFRED release dates |
| `script-archive-stubs.md`, `branch-archive-stubs.md`, `log-artifact-stubs.md` | Stubs of deleted scripts, branches and logs |
| `massive-step7-runbook.md` | Massive admission step 7 record: policy, what left canonical, check ids cited by scripts, Part F (done) and Part G (huge pages, not executed); the `SEAM=` archive-end line |

### `development/` — stable — Developer HOW

Local development procedures: setup, testing, profiling.

| File | Description |
|------|-------------|
| `setup.md` | New machine setup, environment, dependencies |
| `testing.md` | Running unit and integration tests, markers, CI |
| `alerting.md` | Incident response runbook |

### `reference/` — stable — Quick lookup

Cheat sheets, gotchas, configuration, naming and documentation standards for fast lookup.

| File | Description |
|------|-------------|
| `cheatsheet.md` | Common commands and workflows |
| `gotchas.md` | Known pitfalls and solutions |
| `public-site-copy.md` | How the public site is written, its copy guard and how to ship a change |
| `configuration.md` | Configuration reference |
| `db-maintenance.md` | Compression, retention, vacuum and routine database health checks |
| `data-dictionary.md` | Data dictionary (checked by `tools/check_data_dictionary.py`) |
| `api/rest-endpoints.md` | REST API routes |
| `research-cross-section-nan-audit.md` | Audit of NaN columns in cross sections (cited by a test) |
| `server-migration-runbook.md` | The 2026-11-12 server cutover: ubuntu1 primary, ubuntu2 backup (WAL archive and base backups); cutover record |
| `massive-plan-entitlements.md` | What the Massive REST API answered on our paid plan on 2026-11-10, captured empirically (todo 600) |
| `data-adjacency-register.md` | What each vendor field is, when it is knowable and whether we store it (refreshed at the quarterly scouting pass) |
| `alpaca-api.md` | Alpaca API facts the integration depends on (execution rail + 5m data vendor), current |
| `databento-api.md` | Databento API facts and open questions (candidate third data vendor), draft |
| `clearstreet-api.md` | Clear Street API facts and open questions (execution venue, no market data), draft |
| `external-links.md` | External links and resources |

### `plans/` — Design specs, preregistrations and implementation plans

Design documents, preregistrations and phase implementation plans (living workspace). New design specs go here, named `YYYY-MM-DD-<topic>-design.md`. Docs may be filename-stable (edited in place); check for a stale dated fork of an undated doc before citing either. `archive/` takes only parked preregistration drafts; its older plans are being removed.

### `superpowers/` — Earlier specs and plans (legacy location)

Two specs from July and September 2026 that source comments cite by path. New design docs use `plans/`.

### `research/` — Research notes and verdict records

Research documents, the generated `research-ledger.md` (a report of registry concepts and attempts, rendered from the database by hand with `scripts.research.render_research_ledger`; idea status is in the hypothesis queue under `ideas/`; the hand-edited `construction-verdict-ledger.md` is frozen) and design explorations. Docs may be filename-stable (edited in place). `archive/` holds superseded and historical research.

### `analysis/` — Analysis outputs

Outputs and reports from past measurements (for example BIC k selection, the HMM look-ahead pilot, the T5 per-symbol CSVs).

### `ideas/` — Research workspace

The [hypothesis queue](ideas/2026-12-04-post-sweep-hypothesis-queue.md) is the one list of ideas to test, with [idea notes](ideas/idea-notes.md) behind it; the [platform blueprint](ideas/platform-blueprint.md) holds platform ideas. Living workspace: how ideas and plans are kept is in `.planning/PLANNING-SYSTEM.md`. `from-ssfi/` holds ideas imported from the sibling ssfi project; many of their internal references point at that project's docs.

---

## External Links

- [TimescaleDB Docs](https://docs.timescale.com/)
- [Redpanda Docs](https://docs.redpanda.com/)
