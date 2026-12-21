-- Migration 690: guard the two dividend dispute-rule keys (todo 818, item 4; opus check 2026-12-19)
--
-- Apply: owner-reserved. It is applied before the key-move batch lands: until it is, the guard audit exits 1 (the fold
-- expects these two keys in config_guarded_key) and no counted run starts.
-- Gap: migration 689 guards the APR keys whose value moves results, built from the code reads it could see. The S0 snapshot
-- (src/intelligence/research/snapshot.py, _DISPUTE_RULE_KEYS) also reads threshold.dividend_event.source_yield_rel_tolerance and
-- threshold.dividend_event.noise_margin, which decide which dividend events a snapshot treats as disputed and so the total-return
-- prices of every panel; the snapshot manifest records them (dispute_rule), but neither key was guarded.
--
-- Change: both keys join config_guarded_key (group research_statistics). Same trigger, same limits as 689: a tripwire for
-- careless writes, not a boundary. tests/unit/test_apr_guarded_keys.py now reads every migration that seeds the guard and scans
-- research, statistics and measure for any APR key literal, with an explicit allow-list of the unguarded ones.
--
-- Not guarded, by the same rule as 689's threshold.bar_integrity.*: threshold.dividend_event.prev_close_max_age_days decides which
-- Massive dividend events the writer stores (a data-path key, stored rows change without this guard noticing).
--
-- Seed and idempotence as in 689: INSERT ... SELECT joined to config_schema (a database without a key guards fewer), the DO block
-- asserts every present listed key is guarded. No column type change, so no VACUUM.
-- Reverse: DELETE FROM config_guarded_key WHERE config_key IN (the two keys below).

BEGIN;

CREATE TEMP TABLE _guard_seed (config_key text PRIMARY KEY, group_name text NOT NULL) ON COMMIT DROP;
INSERT INTO _guard_seed (config_key, group_name) VALUES
    ('threshold.dividend_event.noise_margin', 'research_statistics'),
    ('threshold.dividend_event.source_yield_rel_tolerance', 'research_statistics');

INSERT INTO config_guarded_key (config_key, group_name, reason)
SELECT g.config_key, g.group_name, 'read by the S0 snapshot as the dividend dispute rule; its value moves which dividend events a panel adjusts for (todo 818)'
  FROM _guard_seed g
  JOIN config_schema s ON s.config_key = g.config_key
ON CONFLICT (config_key) DO NOTHING;

DO $$
DECLARE
    n_present integer;
    n_guarded integer;
BEGIN
    SELECT count(*) INTO n_present FROM _guard_seed g JOIN config_schema s ON s.config_key = g.config_key;
    SELECT count(*) INTO n_guarded FROM config_guarded_key k JOIN _guard_seed g ON g.config_key = k.config_key;
    IF n_guarded <> n_present THEN
        RAISE EXCEPTION 'migration 690: % of % listed keys present in config_schema are guarded', n_guarded, n_present;
    END IF;
END $$;

COMMIT;
