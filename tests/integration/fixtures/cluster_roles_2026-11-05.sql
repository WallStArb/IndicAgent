-- Cluster roles the schema baseline grants to. A schema-only pg_dump carries GRANT and OWNER
-- statements but never the roles themselves (they are cluster objects), so a fresh test cluster
-- needs them before schema_baseline_2026-11-05.sql applies. Production creates them in migration
-- 380; tests/unit/test_integration_cluster_roles.py fails if the baseline names a role missing here.
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'ohlcv_observation_writer') THEN
        CREATE ROLE ohlcv_observation_writer NOLOGIN;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'bar_derivation_writer') THEN
        CREATE ROLE bar_derivation_writer NOLOGIN;
    END IF;
END
$$;
