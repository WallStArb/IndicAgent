-- Migration 691: retire three contribution APR keys no code reads (todo 813, todo 812 follow-up)
--
-- alpha.research.contribution.shapley_samples, shapley_seed and cluster_corr were read by the run launcher into
-- ContributionConfig fields and by nothing else (the sampled Shapley and the correlation clusters were never wired;
-- both functions are deleted with this change). The launcher no longer reads them, so the guarded-key test
-- (tests/unit/test_apr_guarded_keys.py) reads migration 689's seed list minus the keys a later migration deletes
-- from config_guarded_key.
--
-- Order: the guard row first (config_guarded_key has a foreign key to config_schema, no cascade), then state and
-- schema in the same transaction (632's deferred constraints need both removed together, as in 676). config_history
-- rows stay (633: append-only). Apply only after the code that stops reading the keys is live (the key-move batch) AND
-- after the 442 counted read and every replay at a pre-batch head: every frozen run_spec copy (the worktrees of a
-- pre-batch head) treats the three keys as required and stops with "APR keys missing" when they are gone.
-- Reverse, in this order: config_schema rows from migration 538, then the config_history rows (633), then config_state at
-- version max(history)+1, then config_guarded_key rows from 689 last (its foreign key needs the schema row). A reversal
-- must also delete the three keys from the retirement list the audit reads (it scans this file), or the guarded-key test
-- keeps treating them as retired. No column type change, so no VACUUM.

BEGIN;

DELETE FROM config_guarded_key WHERE config_key IN (
    'alpha.research.contribution.cluster_corr',
    'alpha.research.contribution.shapley_samples',
    'alpha.research.contribution.shapley_seed'
);

DELETE FROM config_state WHERE config_key IN (
    'alpha.research.contribution.cluster_corr',
    'alpha.research.contribution.shapley_samples',
    'alpha.research.contribution.shapley_seed'
);

DELETE FROM config_schema WHERE config_key IN (
    'alpha.research.contribution.cluster_corr',
    'alpha.research.contribution.shapley_samples',
    'alpha.research.contribution.shapley_seed'
);

COMMIT;
