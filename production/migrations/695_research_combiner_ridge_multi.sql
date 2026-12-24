-- Migration 695: the multi-input ridge's combiner code (todo 442).
--
-- A book_test run writes {research_combiner: <kind>} on its combiner and book recipes, and the
-- ledger refuses an unregistered code. Migration 530 registered ridge, equal_weight and pod.

INSERT INTO controlled_vocabulary (namespace, code, label, description, sort_order)
VALUES
    ('research_combiner', 'ridge_multi', 'ridge_multi',
     'Walk-forward ridge with one input column per member', 4)
ON CONFLICT (namespace, code) DO NOTHING;
