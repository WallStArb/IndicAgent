# Data Foundation: reference data, contracts and roll architecture

**Version:** 2.0.0
**Status:** current for the two-table model and `get_active_contracts()`; the roll batch it once described is deleted. Condensed 2026-12-12 (full text at commit `ebcbf9f7a`).
**Last Updated:** 2026-12-12

The WHY and WHAT of the reference data layer: the two-table contract model, how instruments resolve at runtime and the futures roll calendar. The roll batch (`production/scripts/roll_batch.py`, its unit and timer) was deleted on 2026-11-14 (todo 614 row 5); the `roll_events` table stays. Streaming consumers of the contract list are dormant.

## Two-table reference model

`instruments` holds the static template of every symbol: `symbol`, `base`, `contract_details` (JSONB: asset class, exchange, tick size, point value, sector, name, session id), `is_active`, `expiry`. A futures base symbol (`NG`, `ES`) lives here as a template; the actual front-month (`NGN6`) is resolved from `contract_metadata`.

`contract_metadata` holds runtime state: `symbol`, `base_symbol`, `asset_class`, `exchange`, `is_front_month`, `roll_from`, `roll_to`, `roll_date`, `expiry_date`, `first_notice_date`, `roll_gap`, `roll_direction`, `roll_detected_at`, `confirmation_count`. Invariant: exactly one row per `base_symbol` has `is_front_month = true`, and a promotion flips old and new in one transaction.

The split keeps config changes apart from operational roll promotions, and lets non-futures instruments (`SPY`, `EURUSD`) sit in `instruments` with no `contract_metadata` row.

## `get_active_contracts()`

The single function that bridges reference data to runtime consumers (`src/config/settings.py`):

```python
get_active_contracts(settings: Settings | None = None, *, dimension: str) -> list[Instrument]
```

- It reads front-month futures from `contract_metadata` and active non-futures from `instruments`, builds `Instrument` objects that inherit tick size, point value, session and exchange from the base template, and caches the result for 60 seconds under `_settings_lock`.
- On a DB error it returns the last valid cache; a cold start with no cache returns an empty list and retries next cycle.
- It is module-level, not a `Settings` method, and `dimension` is keyword-only and required (`backfill`, `compute`, `compute_1d`, `live`: the universe definitions). Call `get_active_contracts(settings, dimension="compute")`; a call without `dimension` raises.

## Roll calendar (reference)

Futures expire on a fixed calendar. `src/config/contracts.py` holds `FUTURES_ROLL_CYCLES`, `derive_roll_chain()`, `get_expiry_date()` and `get_roll_window()`; the roll window runs from expiry minus 14 days to expiry minus 3 days.

| Asset class | Cycle | Symbols |
|---|---|---|
| Equity index, interest rates, volatility | Quarterly: H M U Z | ES NQ RTY YM, ZN ZF ZB ZT, VX |
| Energy | Monthly: all 12 | CL NG |
| Metals | Monthly: all 12 | GC SI HG |
| Grains | 5-month: H K N U Z | ZC ZS ZW |

CME month codes: F=Jan G=Feb H=Mar J=Apr K=May M=Jun N=Jul Q=Aug U=Sep V=Oct X=Nov Z=Dec.

Expiry formula caveat: `get_expiry_date()` is approximate by contract family (quarterly equity and rates: third Friday of the expiry month; CL and NG: 3 business days before the 25th of the prior month; grains: Friday closest to the 15th). It applies the NG rule to GC, SI and HG, which really expire in the last 3 business days of the delivery month, so its date is 5 to 9 days early for them. Never decide that a contract is expired from the formula alone; combine it with a bar-recency check of 28 hours (not 24: the CME weekend gap runs from Friday about 20:00 UTC to Sunday about 21:00 UTC).

## Key files

| File | Role |
|---|---|
| `src/config/settings.py` | `get_active_contracts()` with the 60 s cache |
| `src/config/contracts.py` | roll cycles, chain derivation, expiry and window |
| `services/bar_auditor.py` | gap detection |

See also: `docs/data/data-provider.md`, `docs/data/data-pipeline.md`, `docs/architecture/architecture-dag-topology.md`.
