"""Config-dictionary readers and the lookahead and active-scale fallbacks."""

from __future__ import annotations

from typing import Any

from src.config.config_schema import decode_value
from src.config.config_service import ConfigService

# The schema value_type a default's Python type stands for, to decode a raw text value.
_DEFAULT_VALUE_TYPE: dict[type, str] = {
    bool: "bool",
    int: "int",
    float: "float",
    list: "json",
    dict: "json",
}


def cfg(cfg_dict: dict[str, Any], key: str, default: Any) -> Any:
    """The value of `key` in an APR dict, or `default` if unset (todo 700).

    A dict from `load_apr_dict_async` (or `src.config.apr_read`) holds values `decode_value`
    already parsed by their schema type. A raw text value (a hand-built dict) is decoded with
    `decode_value` by the default's type, never cast: `bool("false")` is True and
    `list("[1, 3]")` splits characters. A decoded number meets a numeric default as the type
    its schema declares (int or float, the schema decides, never the default's Python type).
    Any other disagreement of kind (bool, number, str, json) raises TypeError, so a caller
    whose default does not match the key's schema type fails loudly;
    tests/unit/test_apr_cfg_defaults.py checks every call site against the migrations.
    """
    val = cfg_dict.get(key)
    if val is None:
        return default
    if isinstance(val, str) and not isinstance(default, str):
        value_type = _DEFAULT_VALUE_TYPE.get(type(default))
        if value_type is None:
            raise TypeError(
                f"cfg({key!r}): cannot decode a raw value for a {type(default)} default"
            )
        return decode_value(val, value_type)
    if _kind(val) != _kind(default):
        raise TypeError(
            f"cfg({key!r}): the stored value is {type(val).__name__}, the default "
            f"{type(default).__name__}; make the default match the key's schema type"
        )
    return val


def _kind(value: Any) -> str:
    """The kind cfg() compares: bool, number (int or float), json (list or dict), or the type."""
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, (int, float)):
        return "number"
    if isinstance(value, (list, dict)):
        return "json"
    return type(value).__name__


LOOKAHEAD_FALLBACKS_BY_TF: dict[str, dict[str, int]] = {
    "5m": {"fast": 1, "mid": 6, "slow": 12, "extended": 39},
    "15m": {"fast": 1, "mid": 2, "slow": 5, "extended": 10},
    "1h": {"fast": 1, "mid": 2, "slow": 20, "extended": 60},
    "1d": {"fast": 1, "mid": 2, "slow": 5, "extended": 10},
}
"""Todo 146's confirmed per-tf IC lookahead grid, as bar-count VALUES .
1h's slow(20)/extended(60) are unchanged from the old global default -- these bar
counts were never the problem; the now-removed same-ET-session completeness gate
(todo 208) was. Whether 20/60 bars is still the *right* grid for 1h once measured
under the corrected, session-agnostic completeness definition is a separate, open
tier-count/spacing question (todo 208's Step 3, deliberately deferred, not settled
by this table). The alpha.ic.lookahead.* APR keys retired with the old ic_engine
stack (phase 186 plan 23). Its one remaining consumer is ops_oos_holdout_eval.py, which
refuses since migration 575 and goes with todo 554; the IC writer's grid is
alpha.ic_measure.horizons."""


def get_list_config(cfg_service: ConfigService, key: str, default: list) -> list:
    """A JSON-array APR key via `ConfigService.get_sync()`. The service cache holds values
    `decode_value` parsed by type; a raw text (a test double's cache) is decoded the same way.
    Anything but a list raises TypeError (todo 700: never the default in place of a bad value)."""
    v = cfg_service.get_sync(key, default)
    if isinstance(v, str):
        v = decode_value(v, "json")
    if not isinstance(v, list):
        raise TypeError(f"APR key {key!r} is not a JSON array: {v!r}")
    return v
