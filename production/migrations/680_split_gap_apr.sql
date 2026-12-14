-- 680: APR keys of the unrecorded-split finder and pin check (todo 781,
-- src/intelligence/bars/split_record_gap.py). Gate constants: changed only by a dated amendment.
BEGIN;

INSERT INTO config_schema (config_key, value_type, default_value, min_value, max_value, description)
VALUES
('infra.bars.split_gap.record_window_days', 'int', '45', 1, 120,
 'A split row no vendor event claims, within this many days of a vendor split, may be it under a wrong date [rca_analysis] (todo 781). Not a learning target.'),
('infra.bars.split_gap.level_tol', 'float', '0.1', 0.001, 0.25,
 'A confirmed unrecorded split: observed close ratio within this of the vendor factor [conventional] (todo 781). Not a learning target.'),
('infra.bars.split_gap.visible_tol', 'float', '0.25', 0.001, 0.5,
 'The pin check fails on a level step within this of the vendor factor [rca_analysis] (todo 781). Not a learning target.'),
('infra.bars.split_gap.max_gap_days', 'int', '7', 1, 30,
 'Confirmed: at most this many calendar days between the closes either side [conventional] (todo 781). Not a learning target.'),
('infra.bars.split_gap.visible_max_gap_days', 'int', '60', 1, 120,
 'Visible: the same bound for the pin check [rca_analysis] (todo 781). Not a learning target.'),
('infra.bars.split_gap.min_ratio', 'float', '1.5', 1.1, 3.0,
 'A ratio nearer 1 than this cannot be judged by level [rca_analysis] (todo 781). Not a learning target.'),
('infra.bars.split_gap.member_before_days', 'int', '62', 0, 400,
 'A universe_membership month this many days before a split still reads it: 21 sessions plus one month [conventional] (todo 781). Not a learning target.'),
('infra.bars.split_gap.member_after_days', 'int', '397', 0, 800,
 'A membership month this many days after a split still reads it: 252 sessions plus one month [conventional] (todo 781). Not a learning target.'),
('infra.bars.split_gap.reverse_residual_ratio', 'float', '1.5', 1.1, 2.0,
 'A reverse split is written on tape and vendor when the move left after the vendor factor is within this factor [rca_analysis] (todo 781, lead ruling 2026-12-14). Not a learning target.')
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_state (config_key, config_value, version)
VALUES
    ('infra.bars.split_gap.record_window_days', '45', 1),
    ('infra.bars.split_gap.level_tol', '0.1', 1),
    ('infra.bars.split_gap.visible_tol', '0.25', 1),
    ('infra.bars.split_gap.max_gap_days', '7', 1),
    ('infra.bars.split_gap.visible_max_gap_days', '60', 1),
    ('infra.bars.split_gap.min_ratio', '1.5', 1),
    ('infra.bars.split_gap.member_before_days', '62', 1),
    ('infra.bars.split_gap.member_after_days', '397', 1),
    ('infra.bars.split_gap.reverse_residual_ratio', '1.5', 1)
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT NOW(), config_key, 1, config_value, 'migration_680',
       'Initial values for the unrecorded-split finder and pin check (todo 781)'
  FROM config_state
 WHERE config_key LIKE 'infra.bars.split_gap.%'
   AND NOT EXISTS (SELECT 1 FROM config_history h
                   WHERE h.config_key = config_state.config_key
                     AND h.changed_by = 'migration_680');

COMMIT;
