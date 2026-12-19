# Data dictionary plan (2026-12-19)

Plan for todo 806 (806a). Re-measured 2026-12-19 by read-only queries and a registry import; the earlier scratch findings are superseded by the numbers here.

## Where a feature definition belongs

The unified concept registry (UCR, `concept_registry`) already holds one row per feature (domain `feature`: 326 rows, 288 active, 18 candidate, 20 deprecated) with a NOT NULL `description`, `status`, `group_name` and `metadata.formula_short` (300 rows), seeded by migration 284. The kernel stays the compute contract (inputs, memory, warmup). So the definition lives in UCR, not in a second store: no sidecar file, no `Kernel.description` field (806b is dropped unless the gap report shows UCR cannot carry it).

## Gap, measured

- Kernels 150, outputs 442; 134 are underscore-prefixed internals (intermediates and `_is_none` masks) that need no row; 308 are public.
- UCR feature rows without a kernel output: 20, all deprecated (fine).
- Outputs without a UCR row: 136 = 134 internals plus 2 public outputs, `regime` and `regime_volatility`.
- Rows with a live output: 306; 73 have a description under 25 characters (restated names, for example `cci_mid`, `stoch_k_slow`, `hurst`); none empty.
- `group_name` is free text: 12 values plus 13 NULL.
- Database comments: 97 of 1,131 base-table columns and 59 of 77 base tables carry a comment (1,423 columns counted if views are included).
- Glossary: 52 of the output columns are named in `docs/foundation/glossary.md`.
- No code in a closure reads `concept_registry.description` (the only hits are comments in `feature_vector.py`), and the table has one trigger (parent deprecation cascade), so a description update moves no code key and is not blocked by an immutability trigger.

## Decision

No catalog service, no RDF/OWL store, no hand-built concept map before a counted read. Nearest existing pieces: SCH is the nearest taxonomy, UCR the nearest ontology, the glossary plus `tools/check_glossary.py` the nearest semantic layer. What is missing is one entity key (todo 810), not a server. The wider idea is `docs/ideas/platform-semantic-and-entity-layer.md`.

## Steps (806a)

1. Gap report (this plan's measurements, re-run at the start of the work).
2. A new `check_data_dictionary` tool under `tools/`, built like `tools/check_glossary.py`, with a baseline that only shrinks: kernel outputs compared with UCR rows (underscore outputs excluded by rule; baseline the 2 missing rows and the 73 thin descriptions); a new research-path column with no comment and no glossary entry; map each non-banned glossary term and the registries (APR, ITR, CVR, SCH, UCR) to a code symbol, reported not failed.
3. One pass rewrites the 73 thin descriptions, drafted from the kernel code (a sonnet draft, an opus check) and landed as one data migration (688) that asserts the before and after counts and that every other column is untouched (`feature_lifecycle` is the sole feature-domain writer and `ConceptRegistryService` only flips status, and neither updates a description).
4. A generated page `docs/reference/data-dictionary.md` and its machine-readable snapshot `data-dictionary.json` (the 326 UCR feature rows with kernel and inputs, plus a cross-registry index table), written by `tools/check_data_dictionary.py --live --write-page`, which refuses an empty live read. Two guards: a CI unit test (no database) fails on a public kernel output missing from the snapshot or thin in it, and pins page == render(snapshot); `--live` fails if the snapshot differs from the live UCR rows (staleness), so run it at every landing that touches UCR feature rows or kernels. A database integration test cannot gate here: the CI replay database holds other feature rows than live (migration 688 failed there twice for that reason).
5. A CVR namespace for feature groups (`group_name` is free text); populate `redundancy_group` only if a use exists.
6. Wire the checker into `tools/lint_env_check.sh` and CI. Run `tools/lint_env_check.sh` and the doc tests on the head before every docs push.

## Decision: label outputs have no feature row

`regime` and `regime_volatility` stay without a UCR row (named allow-list `LABEL_OUTPUTS_WITHOUT_ROW` in the checker, which fails if an entry gains a row or loses its output): a feature row would change the IC sweep's admitted set (`ic_sweep_recorder._admitted`), so revisit with the key-move batch or when a counted test reads them. The description pass therefore updates the 73 thin rows only (migration 688, no insert).

## Related todos (parked until the lead rules)

807 SCH history (the 1,551 rows all dated 2026-09-25 to 2026-10-03); 808 universe classification coverage (1,509 of 12,857 universe symbols); 809 the `us_session_equity` current-classification path; 810 an entity table (issuer by CIK linked to listings by composite FIGI); 811 six human ITR tags dated before 2020.

## Out of scope

A catalog service, an RDF/OWL store, a business ontology server, a hand-built filing concept map before a counted read (trigger: a preregistration names an XBRL field or filing section as a member input; then map only those tags, with filing date and as-filed value).
