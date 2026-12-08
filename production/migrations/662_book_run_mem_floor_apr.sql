-- 662: the plan 2 heavy jobs' memory floors (todo 442; docs/plans/2026-12-07-442-plan2-counted-run.md, T10, T13, T17).
--
-- infra.run_guarded.mem_floor_gib.book_run: the memory in GiB the launcher (scripts/ops/ic_sweep_launch.sh mode book-run,
-- plan 2 T13) guarantees a ridge_multi book run; it hands the value to run_book as RunContext.mem_floor_gib, and the
-- run refuses when its estimated S7/S8 peak (member_store.book_run_peak_bytes) exceeds it or MemAvailable. Seeded at
-- 24: the estimate at full size (n 5,530, m 12,857, K 240, a 21-row block) is about 10 GiB (prefix moments 2.6 GB,
-- the walker's ring and block 3.7 GB, eight [n, m] float64 planes 4.6 GB), plus the power replicates and headroom;
-- [initial_estimate], raised to T10's estimate at full shape when that exceeds it and replaced by the counted run's
-- measured peak RSS plus 10 percent; the T13 smoke runs at a small shape (lead ruling 2026-12-07) and never sets it.
--
-- infra.run_guarded.mem_floor_gib.member_masks: the floor of the T17 mask extractor (mode member-masks,
-- scripts/ops/extract_member_masks.py). Seeded at 8, the schema minimum. The extractor streams (lead ruling 2026-12-07):
-- each read is placed one symbol chunk at a time and each mask is written and released when complete. Code read at
-- n 5,780 sessions, m 12,857, K 240 and half the cells present: one [n, m] bool plane is 74 MB and at most about three
-- are resident (bar presence, target and a temporary while the target is derived; or a mask and the pack round-trip
-- check's two unpacked planes), about 0.23 GB; one chunk's rows (APR snapshot_feature_chunk_symbols, 100 live, 500 code
-- default) are 289,000 rows at 100 and 1.4 M at 500 (2.9 M if a chunk is fully present), about 250 B a row with
-- `_locate`'s temporaries, 0.07 to 0.7 GB; plus the interpreter, numpy and asyncpg: under 1.5 GB. K no longer enters.
-- Measured with tracemalloc at n 5,780, K 3, half present (fake rows as fresh tuples, not asyncpg Records): m 500 chunk
-- 100 peaks at 75 MB, m 1,000 chunk 100 at 78 MB, m 1,000 chunk 500 at 354 MB; the whole-run implementation it replaces
-- peaked at 737 MB at m 500 chunk 100 (about 36 GB scaled to full shape, matching the earlier 34 GB code read).
--
-- infra.run_guarded.mem_floor_gib.s0_grid: the floor of the S0 grid producer (mode s0-grid, scripts/ops/build_s0_grid.py).
-- Seeded at 16 from a code read on the same assumptions: the bar row list (6.5 GB), `presence_bars`' per-symbol lists
-- and arrays (about 1.5 GB) and `snapshot.build_grid`'s three float64 [n, m] planes and per-symbol stamps (about 3 GB):
-- about 11 GB, plus headroom.
--
-- Both [initial_estimate]; each is replaced by its job's measured peak RSS (the launcher's peak_rss_mb) plus 10 percent,
-- never below it. Read only by the launcher: no unit identity, corpus apr_hash, recipe or spec hash moves. Idempotent;
-- no table is rewritten, so no VACUUM is owed.
-- Reverse: DELETE the rows of these keys from config_history, config_state and config_schema.

BEGIN;

INSERT INTO config_schema (config_key, value_type, default_value, min_value, max_value, description)
VALUES
('infra.run_guarded.mem_floor_gib.book_run', 'int', '24', 8, 512,
 '[initial_estimate] Memory in GiB the launcher guarantees a ridge_multi book run (todo 442, plan 2 T10, T13); run_book refuses when its estimated S7/S8 peak exceeds it or MemAvailable. Seeded from the full-size estimate (about 10 GiB) plus the power replicates and headroom; raise it to T10''s full-shape estimate and set it from the counted run''s measured peak RSS plus 10 percent; the small-shape T13 smoke never sets it. Not a learning target.'),
('infra.run_guarded.mem_floor_gib.member_masks', 'int', '8', 8, 512,
 '[initial_estimate] Memory in GiB the launcher guarantees the plan 2 T17 mask extractor (mode member-masks; todo 442). Seeded at the schema minimum: the extractor streams (one chunk''s rows and about three [n, m] bool planes resident), a code read of under 1.5 GB at n 5,780, m 12,857, K 240 and half the cells present, corroborated by a reduced-shape tracemalloc run (354 MB at m 1,000 with chunk 500); set it from the job''s measured peak RSS plus 10 percent, never below it. Not a learning target.'),
('infra.run_guarded.mem_floor_gib.s0_grid', 'int', '16', 8, 512,
 '[initial_estimate] Memory in GiB the launcher guarantees the plan 2 S0 grid producer (mode s0-grid; todo 442, R12). Seeded from a code read of its peak at half the cells present (the bar row list, presence_bars and build_grid''s three [n, m] planes, about 11 GB) plus headroom; set it from the job''s measured peak RSS plus 10 percent, never below it. Not a learning target.')
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_state (config_key, config_value, version)
VALUES
    ('infra.run_guarded.mem_floor_gib.book_run', '24', 1),
    ('infra.run_guarded.mem_floor_gib.member_masks', '8', 1),
    ('infra.run_guarded.mem_floor_gib.s0_grid', '16', 1)
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT NOW(), config_key, 1, config_value, 'migration_662',
       'Initial value for a plan 2 heavy job memory floor [initial_estimate]'
  FROM config_state
 WHERE config_key IN ('infra.run_guarded.mem_floor_gib.book_run',
                      'infra.run_guarded.mem_floor_gib.member_masks',
                      'infra.run_guarded.mem_floor_gib.s0_grid')
   AND NOT EXISTS (SELECT 1 FROM config_history h
                   WHERE h.config_key = config_state.config_key
                     AND h.changed_by = 'migration_662');

COMMIT;
