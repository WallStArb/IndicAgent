# Providers and bars

**Version:** 4.0
**Status:** current
**Last Updated:** 2026-12-12

The streaming path was removed (audit A1); data arrives by nightly batch backfill, and git history holds the old design.

Alpaca captures nightly into `ohlcv_raw`; Massive historical bars are already loaded. Canonical `market_data_ohlcv` is a selection from raw by `bar_source_policy` (`docs/foundation/canonical-truth-registry.md`). IBKR is removed; only the `vendor = 'ibkr'` raw rows and their source labels remain. Compute and measurement read `market_data_ohlcv_tradeable` (`volume > 0`), and missing is NaN (research invariant `no_fill`).

## Key files

| File | Role |
|---|---|
| `src/providers/base.py` | normalized wire models and the batch history protocol |
| `src/intelligence/bars/vendor_kind.py` | the `(vendor, kind)` a canonical row carries |
| `src/core/bar_normalizer.py` | source tag constants and normalization |

See also: `docs/data/data-foundation.md` (reference data and contracts), `docs/data/data-pipeline.md`, `src/providers/CLAUDE.md`.
