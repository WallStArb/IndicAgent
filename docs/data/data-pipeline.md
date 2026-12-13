# Data pipeline

**Version:** 4.0
**Status:** current
**Last Updated:** 2026-12-12

The streaming path was removed (audit A1); data arrives by nightly batch backfill, and git history holds the old design.

Vendor answers are stored in `ohlcv_raw`, and canonical `market_data_ohlcv` is a selection from raw by `bar_source_policy`. The research pipeline reads canonical bars (`docs/foundation/layer-map.md`). asyncpg needs an explicit JSONB codec on a bare connection, or JSONB returns as strings (details in `docs/reference/gotchas.md`).

See also: `docs/data/data-provider.md`, `docs/data/data-foundation.md`, `docs/concepts/dag-execution.md`.
