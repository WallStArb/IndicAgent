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

## Entity table design (todo 810, design only, 2026-12-19)

Read-only measurements on live, 2026-12-19. Nothing is built; the build trigger stays as in the idea doc (a preregistration names a filing field as a member input), and the earnings events table (`docs/plans/archive/2026-12-19-earnings-events-table-and-audit-protocol-draft.md`, keyed by CIK) is the first consumer that would fire it.

### Premise corrected

The todo read the 27 percent (CIK) and 73 percent (composite FIGI) as a coverage gap in the CIK. It is not: of the 12,857 universe symbols, 3,492 hold a `cik_ticker` row and 9,365 a `composite_figi`, and 3,492 + 9,365 = 12,857 with no overlap. `cik_ticker` is the fallback key the point-in-time map mints only for a record with no composite FIGI (`ticker_entity_map_pit.py`, key rule of 2026-11-13). The CIK itself is served for nearly every name and already sits in `reference_raw`: `pit_snapshots` (5.83 million records, 4.86 million with a `cik`, 279 month-end snapshots, 15,417 distinct CIKs) and `overview` (30,426 of 36,869 records carry `cik`). It was never extracted into an identifier table.

### What the join fails on today

Share of `universe_membership` rows (one per name and as-of date) whose symbol has a `cik_ticker` row, and of summed `median_dollar_volume`:

| year | rows with a CIK | dollar volume with a CIK |
| --- | --- | --- |
| 2005 | 42.5 percent | 27.8 percent |
| 2010 | 29.6 | 12.2 |
| 2015 | 20.7 | 10.6 |
| 2020 | 5.4 | 1.1 |
| 2025 | 4.0 | 0.9 |

Over all rows 5.9 percent of dollar volume. By tier: tier_5m rows 5.3 percent of dollar volume, other rows 18.9 percent. So a filing keyed by CIK reaches almost none of the current names today.

### Coverage when the CIK is extracted from `reference_raw` (current issuer only)

Rule measured: a composite FIGI maps to the CIK the vendor served for that FIGI (`pit_snapshots` records and `overview`), unioned with the existing `cik_ticker` rows. Name-level, not span-dated. The opus check (2026-12-19) re-ran these numbers and they hold, but it found that the vendor CIK is the current issuer stamped on every month-end, so these are coverage of the current issuer, not point-in-time coverage.

| view | names | dollar volume |
| --- | --- | --- |
| all 12,857 universe symbols | 12,097 (94.1 percent) | 97.9 percent |
| tier_5m names (5,192) | 4,957 (95.5 percent) | 97.9 percent (tier_5m rows) |

The 760 names left are 622 ETFs, 136 common stocks and 2 ADRs. A ticker-keyed join reaches more names (12,217) but 732 carry an overview whose composite FIGI differs from the symbol's own (a reused ticker), so the key is the FIGI, never the ticker string. The by-year share (91 to 99 percent of rows) is a name-level share against the current CIK and is not a point-in-time figure; do not read it as a filing-join hit rate.

### The snapshot CIK is not point in time (blocks the span rule)

Verified: DIS carries CIK 0001744489 (the 2019 holding company) in all 279 month-end snapshots from 2003-09-30; the 2003-09-30 snapshot holds 81 CIKs above 1,300,000, numbers assigned years later. The vendor stamps today's issuer on history. So a first-served and last-served span dates nothing, and a 2010 filing under the predecessor CIK (old Disney filed as 0001001039) would find no row and nothing would count it. Also: 4,551 (FIGI, month-end) pairs carry two CIKs in one snapshot (concurrent, not sequential, for example a trust and a series CIK); the `overview` endpoint is the current state (its active records carry no `as_of`), so it cannot date a span; and each month holds both an active and an inactive list that keep serving a delisted FIGI.

Consequence for the design: the vendor CIK is a current-issuer fact (`issuer_now`), usable to key today's filings to today's listing, but a dated predecessor-CIK history needs another source (the as-filed header of each filing names its filer CIK and date; a succession table). That source is EDGAR, recorded as closed in the earnings draft, so a filing join for years before the CIK last changed cannot be built from held data. The build therefore waits for that ruling as well as for the preregistration trigger.

### Sources for the remaining gap

1. Massive reference already held: current issuer for 94.1 percent of names; no dated predecessor history.
2. EDGAR `company_tickers.json` (general knowledge, not measured): current ticker to CIK only.
3. As-filed headers (each filing names its filer CIK and name on its date): the only dated witness, and it needs EDGAR. The earnings draft records EDGAR as closed (todo 735); that todo file is not in `.planning/todos/pending`, so confirm its status first.
4. The 622 ETFs: no CIK served; no filing-field member input names an ETF; disclose, do not chase.

### Unverified

780 of the 14,936 composite FIGIs map to more than one CIK (539 universe names). Samples show concurrent pairs (ONEY, IMKT.A) and trust and series flips for ETFs, not clean successions; the full cause is not classified.

### Shape (if the dated source is ruled in)

Do not change `security_identifier` (insert-only with retire-once; `cik_ticker` rows stay as the FIGI-less key). Add one record table:

- `listing_issuer(listing_key text NOT NULL, cik text NOT NULL, valid_from date NOT NULL, valid_to date NULL, evidence_class text NOT NULL, reference_raw_id uuid NOT NULL, retired_at, retired_reason)`. `listing_key` is the composite FIGI, or the `cik_ticker` key for a FIGI-less record (a NULL FIGI would never conflict under `=`, so the key is one non-null column). `cik` is ten digits as held. `evidence_class` is a CVR namespace seeded by the migration (the migration therefore inserts those codes; todo 814's test covers them): `as_filed_header` (a dated filing witness), `issuer_now` (the vendor's current issuer, valid from the capture date only), `cik_ticker_key`. Exclusion constraint: one CIK per (`listing_key`, period) among unretired rows, `gist` on `daterange(valid_from, valid_to, '[)')`, the pattern of `ex_security_identifier_one_security`; insert-only and retire-once through `retire_once_append_only()` with a row trigger, a TRUNCATE statement trigger and `CHECK ((retired_at IS NULL) = (retired_reason IS NULL))`; `reference_raw_id` a foreign key; no foreign key on the FIGI. A plain table.
- Writer: a pure planner (no I/O, no clock, the form of `plan_pit_map`) and a `BaseBatch` subclass. A vendor CIK enters only as `issuer_now` from the capture date, never from a month-end snapshot span; a CIK served alone for fewer than a persistence count of consecutive snapshots is not accepted (the count a dated design constant, not tuned); a FIGI served with two CIKs in one snapshot is unplaced and counted. The planner reads the active and inactive lists separately and never extends a span from an inactive record past its delisting date.
- Report: filings whose CIK maps to no span in the filing's era, counted by year (the real coverage figure); the writer refuses when a year it covered before drops.
- The migration number is checked at write time.
- Read view `listing_symbol_issuer`: `listing_issuer` joined to `security_identifier` (composite FIGI, same period) and `ticker_event`, giving `(cik, symbol, valid_from, valid_to)`.

### What a filing join needs

For a filing row (accession, cik, filing_date) the symbols are the rows of `listing_symbol_issuer` with that CIK whose span contains the filing date. The result is one-to-many (several listings of one issuer); the consumer states its rule (all listings, or a named class) in the preregistration, and a rule naming a share class needs `share_class_figi`, which this table does not carry. A filing with no span in its era returns nothing and is counted, never guessed. Availability stays the filing table's `available_from`.

### Tests

A planner unit test (a rename keeps a FIGI, a reused ticker starts a new span, a two-CIK month is unplaced, a stray one-snapshot CIK is refused, an inactive record does not extend a span, the same inputs give the same plan byte for byte); an integration test for the constraint and the append-only guard.

### Open for the lead

Ruled 2026-12-19 (lead): the trigger stays a preregistration naming an XBRL field or filing section as a member input (todo 742 is the likely first consumer; nothing is built before such a preregistration exists); EDGAR as-filed headers are reopened as the dated CIK source for the design (todo 817, parked). Still open: whether the 760 uncovered names (622 ETFs) are accepted as disclosed.

## Out of scope

A catalog service, an RDF/OWL store, a business ontology server, a hand-built filing concept map before a counted read (trigger: a preregistration names an XBRL field or filing section as a member input; then map only those tags, with filing date and as-filed value).
