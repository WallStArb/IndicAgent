-- Todo 733: a Massive load's file list is stored once per file, not once per symbol.
--
-- The Massive loaders write one ohlcv_load row per symbol series-chunk, and each row's lineage
-- note listed every day file it read as [date, etag, sha256, last_modified]: about 7.3M rows
-- repeating the same tuples (about 18.6 GB of TOAST, measured 2026-12-04). ohlcv_load_file holds
-- each file once; ohlcv_load.lineage_file_ids holds a row's files in their original order, and
-- the note keeps the rest of the lineage. The note plus the joined tuples reconstruct the old
-- detail byte for byte (services/ohlcv_ingress_contract.py reconstruct_detail); the backfill of
-- the existing rows is scripts/ops/bars/ops_load_lineage_compact.py, run in a quiet window.
--
-- DDL only: CREATE TABLE and a nullable column with no default change the catalog, not the 22 GB
-- table. The four values are text, stored exactly as the loader recorded them.
--
-- Landing guard: apply this before the writer code lands (the code inserts lineage_file_ids),
-- and only after chain-post-ic DONE (ops_massive_load writes through the contract).

BEGIN;

-- ADD COLUMN takes ACCESS EXCLUSIVE on ohlcv_load: never queue behind a long reader
SET LOCAL lock_timeout = '5s';

CREATE TABLE ohlcv_load_file (
    file_id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    file_date text NOT NULL,
    etag text NOT NULL,
    sha256 text NOT NULL,
    last_modified text NOT NULL,
    CONSTRAINT uq_ohlcv_load_file UNIQUE (file_date, etag, sha256, last_modified)
);

COMMENT ON TABLE ohlcv_load_file IS
    'One row per vendor file a load read (date, ETag, sha256, LastModified as recorded), written by '
    'the ingress contract; ohlcv_load.lineage_file_ids names a load row''s files in order (todo 733).';

ALTER TABLE ohlcv_load ADD COLUMN lineage_file_ids integer[];

COMMENT ON COLUMN ohlcv_load.lineage_file_ids IS
    'The ohlcv_load_file ids of the files this load read, in the loader''s order; the detail note '
    'holds the rest of the lineage (todo 733).';

GRANT SELECT, INSERT ON ohlcv_load_file TO bar_derivation_writer;

-- Lineage is permanent (capture law 528: nothing recorded is dropped): a file row is never
-- updated or deleted, so every load row's ids keep resolving.
CREATE FUNCTION ohlcv_load_file_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'ohlcv_load_file is append-only (todo 733, law 528): % refused', TG_OP;
END;
$$;
CREATE TRIGGER trg_ohlcv_load_file_immutable BEFORE UPDATE OR DELETE OR TRUNCATE ON ohlcv_load_file
    FOR EACH STATEMENT EXECUTE FUNCTION ohlcv_load_file_immutable();

COMMIT;
