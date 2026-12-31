"""Digests of the forward book's captured inputs, one per session (plan 188-02).

The capture keeps what was known on the night. A digest says whether a later read of the same
session is the same content: equal means a rerun with nothing to write, different means a revision,
which raises the alarm and keeps the first record.

Content, not storage: row order, column order and number width do not matter; any value, row,
column or missing value does. Every NaN is one value, and -0.0 equals 0.0. The bars' own month
digest (`src.intelligence.bars.digest`) is a different object and is not replaced by this one.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Mapping, Sequence
from typing import Literal

import numpy as np

DIGEST_ALGORITHM = "sha256-forward-input-v1"


ColumnKind = Literal["float", "int", "bool", "text", "time"]
_EXACT = 2**53  # beyond this a float64 no longer holds every integer
_PLAIN = {"int": int, "bool": bool, "text": str}


def _plain(kind: str, value: object) -> object:
    """One int, bool or text value, or None when missing; anything else refuses. An int column
    read beside a NULL arrives as floats, so a whole float is that int."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return None
    if kind == "int" and isinstance(value, float) and value.is_integer() and abs(value) < _EXACT:
        return int(value)
    if type(value) is not _PLAIN[kind]:
        raise ValueError(f"{value!r} is not {kind}")
    return value


def _column_bytes(kind: ColumnKind, values: np.ndarray) -> bytes:
    """The values in one canonical form for their declared kind."""
    if values.ndim != 1:
        raise ValueError(f"{values.ndim} dimensions, expected 1")
    if kind == "time":
        if values.dtype.kind != "M":
            raise ValueError(f"dtype {values.dtype} is not datetime64")
        times = values.astype("<M8[us]")
        if not np.array_equal(times.astype(values.dtype), values, equal_nan=True):
            raise ValueError("times finer than a microsecond")
        body: bytes = times.tobytes()
        return body
    if kind == "float":
        numbers = (float, int, type(None))
        if values.dtype.kind == "O" and not all(type(v) in numbers for v in values.tolist()):
            raise ValueError("values that are not numbers")
        if values.dtype.kind not in "fiO":
            raise ValueError(f"dtype {values.dtype} is not a number")
        canonical = values.astype("<f8") + 0.0  # a copy; -0.0 becomes 0.0
        canonical[np.isnan(canonical)] = np.nan
        body = canonical.tobytes()
        return body
    return json.dumps([_plain(kind, value) for value in values.tolist()]).encode()


def table_digest(
    keys: Sequence[tuple[str, ...]],
    columns: Mapping[str, np.ndarray],
    kinds: Mapping[str, ColumnKind],
) -> str:
    """sha256 over one captured table: `keys` name its rows, `columns` align with them, and `kinds`
    declares each column, so the same content digests alike however the driver typed it."""
    if len(set(keys)) != len(keys):
        raise ValueError("duplicate row keys")
    if kinds.keys() != columns.keys():
        raise ValueError(f"kinds {sorted(kinds)} for columns {sorted(columns)}")
    order = sorted(range(len(keys)), key=lambda i: keys[i])
    hasher = hashlib.sha256(json.dumps([DIGEST_ALGORITHM, [keys[i] for i in order]]).encode())
    for name in sorted(columns):
        values = np.asarray(columns[name])
        if len(values) != len(keys):
            raise ValueError(f"column {name}: {len(values)} values for {len(keys)} rows")
        try:
            body = _column_bytes(kinds[name], values[order])
        except ValueError as error:
            raise ValueError(f"column {name}: {error}") from error
        hasher.update(json.dumps([name, kinds[name], len(body)]).encode())
        hasher.update(body)
    return hasher.hexdigest()


def session_digest(tables: Mapping[str, str], column_list: Sequence[str]) -> str:
    """sha256 over a session's table digests by name and the ordered feature column list (a replay
    must use the same order, ruling 3 of 188-CONTEXT)."""
    if not tables:
        raise ValueError("no captured tables")
    if not column_list or len(set(column_list)) != len(column_list):
        raise ValueError("the column list is empty or repeats a name")
    body = [DIGEST_ALGORITHM, sorted(tables.items()), list(column_list)]
    return hashlib.sha256(json.dumps(body).encode()).hexdigest()
