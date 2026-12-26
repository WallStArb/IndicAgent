-- Migration 710: repoint concept_registry doc paths that no longer exist on main (todo 826)
--
-- 11 paths named in concept_registry metadata and description were moved or deleted. Archived plans point at
-- docs/plans/archive/, deleted files at the commit that last held them (<sha>^:<path>), and the deleted idea
-- inbox at the hypothesis queue, which holds both of its rows. Only metadata and description change; names,
-- statuses and every other column are asserted untouched. concept_recipe is append-only, so its sources keep
-- the old paths. No schema change, so no VACUUM. Re-appliable: a replacement is skipped where the new text is
-- already present, and a database without these rows is a no-op.

BEGIN;

CREATE TEMP TABLE _ucr_before ON COMMIT DROP AS SELECT * FROM concept_registry;

CREATE TEMP TABLE _ucr_path_map (old_path text PRIMARY KEY, new_path text NOT NULL) ON COMMIT DROP;
INSERT INTO _ucr_path_map (old_path, new_path) VALUES
    ('.planning/IDEAS.md', 'docs/ideas/2026-12-04-post-sweep-hypothesis-queue.md'),
    ('.planning/todos/completed/073-cross-sectional-relative-value-feature-family.md',
     '6a5c3c5c2^:.planning/todos/completed/073-cross-sectional-relative-value-feature-family.md'),
    ('.planning/todos/completed/074-microstructure-proxy-feature-family.md',
     '6a5c3c5c2^:.planning/todos/completed/074-microstructure-proxy-feature-family.md'),
    ('.planning/todos/completed/075-small-feature-additions-entropy-dollar-bars-subbar.md',
     '6a5c3c5c2^:.planning/todos/completed/075-small-feature-additions-entropy-dollar-bars-subbar.md'),
    ('.planning/todos/completed/077-outcome-target-refinements-vol-normalized-residual-overnight.md',
     '6a5c3c5c2^:.planning/todos/completed/077-outcome-target-refinements-vol-normalized-residual-overnight.md'),
    ('.planning/todos/completed/213-rolling-vp-suppressed-for-1d-never-independently-reviewed.md',
     '6a5c3c5c2^:.planning/todos/completed/213-rolling-vp-suppressed-for-1d-never-independently-reviewed.md'),
    ('docs/plans/2026-09-02-personal-scale-edge-determination-plan.md',
     'docs/plans/archive/2026-09-02-personal-scale-edge-determination-plan.md'),
    ('docs/plans/2026-09-25-family1-intraday-periodicity-prereg.md',
     'docs/plans/archive/2026-09-25-family1-intraday-periodicity-prereg.md'),
    ('docs/plans/2026-09-25-family2-overnight-intraday-prereg.md',
     'docs/plans/archive/2026-09-25-family2-overnight-intraday-prereg.md'),
    ('docs/plans/2026-09-25-multi-timeframe-horizon-design.md',
     'docs/plans/archive/2026-09-25-multi-timeframe-horizon-design.md'),
    ('docs/research/intel-confluence-detection-persistence-layer.md',
     'cddd0dfcd^:docs/research/intel-confluence-detection-persistence-layer.md');

DO $$
DECLARE m record;
BEGIN
    FOR m IN SELECT old_path, new_path FROM _ucr_path_map LOOP
        UPDATE concept_registry SET metadata = replace(metadata::text, m.old_path, m.new_path)::jsonb
         WHERE position(m.old_path IN metadata::text) > 0 AND position(m.new_path IN metadata::text) = 0;
        UPDATE concept_registry SET description = replace(description, m.old_path, m.new_path)
         WHERE position(m.old_path IN description) > 0 AND position(m.new_path IN description) = 0;
    END LOOP;

    IF EXISTS (
        SELECT 1 FROM concept_registry c FULL JOIN _ucr_before b USING (concept_id)
         WHERE (to_jsonb(c) - 'metadata' - 'description') IS DISTINCT FROM (to_jsonb(b) - 'metadata' - 'description')
    ) THEN
        RAISE EXCEPTION 'migration 710 changed a column other than metadata or description';
    END IF;
END $$;

COMMIT;
