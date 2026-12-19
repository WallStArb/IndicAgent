# Data dictionary plan (2026-12-19)

Plan for todo 806. Findings: `logs/lead/data-dictionary-findings-1219.md` (a session scratch file; the numbers below are copied from it).

## Findings

- Feature definitions live only in code: 150 kernels and 442 output columns; 10 kernels carry a compute docstring; `Kernel` has no description field; 52 of 442 columns appear in `docs/foundation/glossary.md`.
- Database comments: 97 of 1,131 columns and 59 of 77 tables.
- 63 of 205 glossary headings are absent from `src`, `services` and migrations (crude match; many are banned or retired terms, so the real drift is smaller).
- Lineage is already covered: kernels declare their inputs and carry a per-kernel code key.

## Decision

No catalog service now. Unity Catalog (Apache-2.0, pre-1.0, a Java server with its own metadata store) has no way to register or front Postgres or TimescaleDB tables, its business-vocabulary layer is a prototype planned for 1.0, and a second glossary breaks the one-definition rule. Build the small checked tool first (todo 806). The entity and concept layers the owner asked for are an idea with a promotion trigger: `docs/ideas/platform-semantic-and-entity-layer.md`.

## Steps

1. Check first whether a required `Kernel.description` moves the per-kernel code key. It does (`Kernel` hashes the module source), so the edit waits for the key-move batch.
2. A required one-line `Kernel.description`, about 150 short descriptions for the existing kernels, in the key-move batch.
3. A new `check_data_dictionary` tool under `tools/`, built like `tools/check_glossary.py`, with a baseline that only shrinks: fail on a kernel output with no description, and on a new research-path column with no comment and no glossary entry; report each non-banned glossary term with no code symbol.
4. A generated data dictionary page under `docs/reference/` from the live schema and the registry (table, column, comment, writer, kernel inputs); a test pins that the committed page equals the generator's output.
5. Wire the checker into `tools/lint_env_check.sh` and CI. Run `tools/lint_env_check.sh` on the head before every docs push (main went red on 2f3d8748e, fixed by d7380400e).

## Dependency

Step 2 rides the key-move batch (`logs/lead/key-move-batch-plan-1217.md`): it moves the per-kernel code keys and the rebuild key. Steps 3 to 5 are new files and can start earlier with the checker in baseline mode.

## Out of scope

Unity Catalog, a semantic-model server, any new service. The entity and concept layers wait for their trigger (idea doc above).
