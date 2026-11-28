"""Config schema models and validation for Phase 109 config foundation.

Pydantic v2 models mirroring the config_schema / config_state / config_history DB tables.
Only OPS config is managed here — INFRA keys live in .env, STRUCT keys in code.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, Field


class ConfigSchemaEntry(BaseModel):
    """Mirrors config_schema DB table (no category, no depends_on per plan spec)."""

    config_key: str
    value_type: str
    default_value: str | None = None
    min_value: float | None = None
    max_value: float | None = None
    allowed_values: list[str] | None = None
    is_secret: bool = False
    version: int = 1
    description: str | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class ConfigChange(BaseModel):
    """Represents a completed config change returned from ConfigService.set()."""

    key: str
    value: Any
    version: int
    changed_at: datetime
    changed_by: str
    reason: str | None = None


class ConfigValidationError(Exception):
    """Raised when a config value fails validation or the key is not allowed."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class ConfigVersionConflict(Exception):
    """Raised when an optimistic-lock version check fails on set()."""

    def __init__(self, expected_version: int, actual_version: int) -> None:
        super().__init__(f"Version conflict: expected={expected_version}, actual={actual_version}")
        self.expected_version = expected_version
        self.actual_version = actual_version


@dataclass
class ValidationResult:
    """Result of validate_value() — indicates whether a value is valid."""

    valid: bool
    reason: str | None = None
    encoded: str | None = None  # the string to store, set when valid


_BOOL_TEXT = {"true": True, "1": True, "false": False, "0": False}


def _refuse_constant(name: str) -> None:
    """json.loads hook: NaN and Infinity are not JSON and never equal themselves on a read."""
    raise ValueError(f"{name} is not a JSON value")


def _finite_float(text: str) -> float:
    """json.loads hook: a number too large for a float (1e400) would read back as infinity."""
    number = float(text)
    if not math.isfinite(number):
        raise ValueError(f"{text} does not fit a finite float")
    return number


def _load_json(text: str) -> Any:
    return json.loads(text, parse_constant=_refuse_constant, parse_float=_finite_float)


def encode_value(value: Any, value_type: str) -> str:
    """The string `config_state` stores for `value`, which `decode_value` reads back as the
    same value. Raises ValueError when the value is not of the declared type, so a
    value that would not parse is never stored (todo 697).

    - int: an int or an integer string; a bool or a float is refused.
    - float: a finite int, float or numeric string, stored as its repr; a bool, NaN or
      infinity is refused.
    - bool: a bool, or one of 'true'/'false'/'1'/'0' in any case, stored as 'true' or 'false'
      (raw-text readers such as services/batch_support/config.py compare to 'true').
    - str/string: any str.
    - json: a str must already be valid JSON and is stored as given (never encoded twice); any
      other value is encoded with compact separators and must be JSON-serializable.
    """
    vt = value_type.lower()
    if vt == "int":
        if isinstance(value, bool) or not isinstance(value, (int, str)):
            raise ValueError(f"Expected int, got {type(value).__name__}")
        try:
            return str(int(value))
        except ValueError as error:
            raise ValueError(f"Cannot convert {value!r} to int") from error
    if vt == "float":
        if isinstance(value, bool) or not isinstance(value, (int, float, str)):
            raise ValueError(f"Expected float, got {type(value).__name__}")
        try:
            number = float(value)
        except (ValueError, OverflowError) as error:
            raise ValueError(f"Cannot convert {value!r} to float") from error
        if not math.isfinite(number):
            raise ValueError(f"Expected a finite float, got {value!r}")
        return repr(number)
    if vt == "bool":
        if isinstance(value, bool):
            return "true" if value else "false"
        if isinstance(value, str) and value.lower() in _BOOL_TEXT:
            return "true" if _BOOL_TEXT[value.lower()] else "false"
        raise ValueError(f"Expected bool ('true'/'false'), got {value!r}")
    if vt in ("str", "string"):
        if not isinstance(value, str):
            raise ValueError(f"Expected str, got {type(value).__name__}")
        return value
    if vt == "json":
        if isinstance(value, str):
            try:
                _load_json(value)
            except ValueError as error:  # JSONDecodeError is a ValueError
                raise ValueError(f"Not valid JSON: {error}") from error
            return value
        try:
            return json.dumps(value, separators=(",", ":"), allow_nan=False)
        except (TypeError, ValueError) as error:
            raise ValueError(f"Not JSON-serializable: {error}") from error
    raise ValueError(f"Unknown value_type: {value_type!r}")


def decode_value(text: str, value_type: str) -> Any:
    """The typed value of a stored config string: the inverse of `encode_value` and the one
    reader every path uses (ConfigService, the batch loader, the Kafka consumer). A string its
    type cannot parse raises ValueError, never falls back to the raw text (todo 697)."""
    vt = value_type.lower()
    if vt == "int":
        return int(text)
    if vt == "float":
        number = float(text)
        if not math.isfinite(number):
            raise ValueError(f"Expected a finite float, got {text!r}")
        return number
    if vt == "bool":
        try:
            return _BOOL_TEXT[text.lower()]
        except KeyError:
            raise ValueError(f"Expected bool ('true'/'false'/'1'/'0'), got {text!r}") from None
    if vt == "json":
        return _load_json(text)
    if vt in ("str", "string"):
        return text
    raise ValueError(f"Unknown value_type: {value_type!r}")


def validate_value(value: Any, schema: ConfigSchemaEntry) -> ValidationResult:
    """Validate a config value against its schema entry.

    Checks:
    - Type compatibility (`encode_value`: the value must encode to a string that parses back)
    - Numeric range (min_value / max_value)
    - Allowed values membership

    Returns ValidationResult(valid=True, encoded=<the string to store>) on success or
    ValidationResult(valid=False, reason=...) on failure. Never raises.
    """
    vt = schema.value_type.lower()
    try:
        encoded = encode_value(value, vt)
    except ValueError as error:
        return ValidationResult(valid=False, reason=str(error))
    numeric = float(encoded) if vt in ("int", "float") else None

    # --- Range check (only for numeric types) ---
    if vt in ("int", "float") and numeric is not None:
        if schema.min_value is not None and numeric < schema.min_value:
            return ValidationResult(
                valid=False,
                reason=(f"Value {numeric} is below min_value={schema.min_value}"),
            )
        if schema.max_value is not None and numeric > schema.max_value:
            return ValidationResult(
                valid=False,
                reason=(f"Value {numeric} exceeds max_value={schema.max_value}"),
            )

    # --- Allowed values check ---
    if schema.allowed_values is not None:
        allowed_lower = [av.lower() for av in schema.allowed_values]
        if encoded.lower() not in allowed_lower:
            return ValidationResult(
                valid=False,
                reason=f"Value {value!r} not in allowed_values={schema.allowed_values}",
            )

    return ValidationResult(valid=True, encoded=encoded)
