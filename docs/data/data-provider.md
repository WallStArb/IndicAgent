# Provider and Bar Architecture

**Version:** 3.0
**Status:** current for the dormant streaming path; condensed 2026-12-12 (full text at commit `ebcbf9f7a`)
**Last Updated:** 2026-12-12

> How raw market data flows from any provider into the canonical bar stream: provider isolation, failover, source tagging.

The streaming path is dormant while no feed exists. Today's data arrives by nightly batch into `ohlcv_raw` (Alpaca nightly; Massive historical already loaded), and canonical `market_data_ohlcv` is a selection from raw by `bar_source_policy` (`docs/foundation/canonical-truth-registry.md`). IBKR is removed; only the `vendor = 'ibkr'` raw rows and their source labels remain. The text below is the design the streaming services (`services/provider_merger.py`, `services/bar_aggregator.py`) still implement.

## Provider isolation

The system is provider-neutral: canonical instrument symbols, stream keys and the DB schema carry no provider identity. A source plugs in by implementing `BaseProvider` (`src/providers/base_provider_agent.py`), normalizing through `src/core/bar_normalizer.py` and publishing to `market.bars.raw.<provider>` (topic keys through `src/core/stream_keys.py`). All providers run at once; `ProviderMerger` subscribes to every raw topic and selects which bars reach `market.bars`.

Normalization resolves provider quirks (symbol mapping, tick format, timestamp alignment) into the `BarMessage` schema (`src/core/schemas/bar_message.py`); no provider-specific logic passes that boundary. Canonical rows carry `(vendor, kind)` through `src/intelligence/bars/vendor_kind.py`.

## ProviderMerger: routing, failover, quality

Routing is per asset class: `settings.provider_routing_config` maps `asset_class` to its authoritative provider. A bar from the authoritative provider (or a promoted failover) is published to `market.bars` with a `ProviderQualityEvent`; any other bar only updates silence tracking. Failover is per symbol (`_promoted[symbol]`): one symbol can move to a secondary alone, and the promotion clears, with a recovery event, when the primary resumes. Quality events go to `market.data.quality`, a side channel that never touches the hot path.

## Exchange-aware filtering and flat bars

The bar a provider serves for a zero-volume period is a placeholder, not a trade. The streaming design emitted flat bars (`is_flat_bar`, open = high = low = close = last close, volume 0) to keep a gap-free index. Batch canonical data does not: compute and measurement read `market_data_ohlcv_tradeable` (`volume > 0`), and missing is NaN (research invariant `no_fill`). Do not build on flat bars.

## Key files

| File | Role |
|---|---|
| `src/providers/base_provider_agent.py` | `BaseProvider`, the contract for all providers |
| `services/provider_merger.py` | routing, failover, quality side-channel |
| `src/core/bar_normalizer.py` | source tag constants and normalization |
| `src/core/bar_accumulator.py` | stateless windowed aggregation of 1m bars to higher timeframes |

See also: `docs/data/data-foundation.md` (reference data and contracts), `docs/data/data-pipeline.md` (tiers), `src/providers/CLAUDE.md`.
