-- 707: the bar writer role reads the record of whole vendor loads (todo 650).
--
-- 5m selection runs under bar_derivation_writer and reads ohlcv_feed_load_current to judge a
-- Massive session after the archive end (services/bar_selection.py); 702 grants that role nothing,
-- so the first such load would fail with "permission denied". Apply after 702, before the 5m policy
-- ranks Massive after the archive end.
-- Reverse: REVOKE SELECT ON ohlcv_feed_load_current FROM bar_derivation_writer;

GRANT SELECT ON ohlcv_feed_load_current TO bar_derivation_writer;
