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
-- Reverse (never an edit of this file): a new migration above 691, in this order: config_schema rows from migration 538,
-- then the config_guarded_key rows from 689 inserted again (its foreign key needs the schema row), then a new
-- config_history row per key at max(version)+1 (633: append-only, versions rise), then config_state at that same
-- version (632's deferred trigger needs the state version to equal the newest history version). The guard rows go in
-- before the history row so the version-judged audit (692) treats the reversal as a guarded write. That history insert
-- names each key and its value as string literals: the audit matches exact literals, and an insert ... SELECT with a
-- LIKE pattern (the 538 shape) leaves the row unexplained, exits 1 and refuses every counted run. The audit's fold
-- (tools/check_apr_guard.py, guard_fold) reads that later insert after this delete, so the keys are guarded again with
-- no edit here; the retirement assertion of tests/unit/test_apr_guarded_keys.py is edited in the same change.
-- No column type change, so no VACUUM.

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
