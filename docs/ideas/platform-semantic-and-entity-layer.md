# Semantic and entity layer for filings and documents (idea, 2026-12-19)

**Where it lands (lead 2026-12-26):** later, when the first filing family is tested; its entity table (810) comes earlier,
with the data rebuild.

**Status:** idea, not a plan. Owner request 2026-12-19: as filings and documents are saved, names and definitions multiply and the system needs a semantic and ontology layer on top of the glossary (the owner's words; this doc calls it the semantic and entity layer). Step one is todo 806 (a checked data dictionary); this doc holds the rest until a trigger fires. No Unity Catalog and no catalog service now (reasons below).

## Problem

Every saved source adds names. The Massive capture of 2026-12-19 holds 5.9 GB of 10-K sections and 623 MB of 8-K text, plus statements, float and ratios. Massive statements are not point in time (silently restated), so EDGAR as-filed is the source of record (`project_massive_statements_not_pit`). Without a map from what a filing calls a thing to what this repo calls it, a feature or a test that reads filing data carries its own private meaning, which breaks the one-definition rule (`docs/foundation/glossary.md`).

## Three layers

1. Entities. Company, filer CIK, and security and ticker with point-in-time identifier history (renames, reused tickers, mergers). The repo already has `ticker_entity_map_writer` and the membership security-identity rules; the layer states one entity key and its history in one place.
2. Concepts. Filing sections and tags mapped to our fields and glossary terms, as filed (see the filing notes below).
3. Documents. Each saved document or filing tied to the terms and columns it defines or feeds, with its filing date and capture date.

Built on the glossary, the registries (ITR, CVR, SCH, UCR), the feature registry and todo 806. Not on Unity Catalog: it has no Postgres story (PostgreSQL is only its own metadata store; nothing registers or fronts Postgres or TimescaleDB tables), it is a pre-1.0 Java server with unstable APIs, its business-vocabulary layer is a prototype branch planned for 1.0, and a second glossary breaks the one-definition rule. Every table here is in one TimescaleDB.

## Concepts layer: how filings use terms (general knowledge of SEC filings, not verified against our holdings)

- The same item gets different labels across a company's own filings and across companies; XBRL tags (us-gaap plus company extension tags) and line labels drift independently over years.
- Period meaning: a 10-K is annual, a 10-Q is a quarter plus year-to-date, so one tag can mean a three-month or a cumulative amount depending on context.
- Restatements: keep every as-filed value with its filing date; never overwrite with the latest.
- Units, scale and sign conventions differ by filer.
- Text sections (risk factors, 8-K items) carry no tags, so the concept comes from the heading and the wording.

Design consequence: the concept map is tag or heading to our term, with an effective filing date, plus a baseline-checked tool that flags an unmapped or newly appearing tag, built like `tools/check_glossary.py` and todo 806 (a baseline that only shrinks).

## Stub design (no table, no migration yet; opus review 2026-12-19)

What already exists: SCH (`classification_node`, `instrument_classification`) is the nearest taxonomy, UCR (`concept_registry`) the nearest ontology, the glossary plus its checker the nearest semantic layer. The missing piece is one entity key, not a server.

- Identifier history: `security_identifier` (cik_ticker 18,245 rows, composite_figi 17,111, share_class_figi 15,263, isin 1,519) with `valid_from` and `valid_to`, and `ticker_event`. Over the 12,857 symbols ever in `universe_membership`, 3,492 (27%) have a cik_ticker and 9,365 (73%) a composite FIGI; the two are disjoint (cik_ticker is the key minted only where no composite FIGI is served), and the current issuer CIK is already in `reference_raw` for 94.1 percent of the names (vendor CIK is not point in time; design: data dictionary plan, section Entity table design). The entity table (todo 810) is an issuer keyed by CIK linked to listings by composite FIGI, with CIK split out of `cik_ticker`.
- Concept stub: a tag or heading maps to a glossary term or a registry symbol, with an effective filing date; it carries no definition of its own.
- As-filed rule: every value keeps its filing date and is never overwritten by a later one.
- Refused by design: an RDF/OWL store, a catalog service, a business ontology server, a hand-built concept map before a counted read.

## Promotion trigger

A preregistration names an XBRL field or a filing section as a member input, or 10-K or 8-K data becomes a feature input; then map only those tags, with filing date and as-filed value. Until then the idea stays here and todo 806 (the data dictionary: required `Kernel.description`, `tools/check_data_dictionary.py`, a generated page) is the first step. A promotion needs a plan doc, a preregistration for any look it enables, and a ledger declaration.

## Not decided

Where the concept map lives (a table, a committed CSV, or the registries), how entity keys are minted, and whether the checker extends `check_data_dictionary.py` or stands alone.
