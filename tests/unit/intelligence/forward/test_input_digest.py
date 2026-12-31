"""Digests of the forward book's captured inputs (plan 188-02)."""

import numpy as np
import pytest

from src.intelligence.forward.input_digest import session_digest, table_digest

KEYS = [("A", "2026-12-30"), ("B", "2026-12-30"), ("C", "2026-12-30")]


def _columns(**changes):
    base = {
        "close": np.array([1.5, np.nan, 3.0]),
        "volume": np.array([10, 20, 30], dtype=np.int64),
        "vendor": np.array(["massive", None, "alpaca"], dtype=object),
        "covered": np.array([True, False, True]),
        "ex_date": np.array(["2026-12-01", "NaT", "2026-12-03"], dtype="datetime64[D]"),
    }
    return {**base, **changes}


KINDS = {"close": "float", "volume": "int", "vendor": "text", "covered": "bool", "ex_date": "time"}


def _digest(columns, keys=KEYS, kinds=KINDS):
    known = {name: kinds.get(name, "float") for name in columns}
    return table_digest(keys, columns, known)


BASE = _digest(_columns())


def test_row_and_column_order_do_not_matter():
    order = [2, 0, 1]
    columns = {name: values[order] for name, values in reversed(_columns().items())}
    assert _digest(columns, [KEYS[i] for i in order]) == BASE


@pytest.mark.parametrize(
    "changes",
    [
        {"close": np.array([1.5, np.nan, np.nextafter(3.0, 4.0)])},
        {"close": np.array([1.5, 0.0, 3.0])},
        {"volume": np.array([10, 20, 31])},
        {"vendor": np.array(["massive", "", "alpaca"], dtype=object)},
        {"vendor": np.array(["massive", "None", "alpaca"], dtype=object)},
        {"covered": np.array([True, True, True])},
        {"ex_date": np.array(["2026-12-01", "2026-12-02", "2026-12-03"], dtype="datetime64[D]")},
        {"extra": np.array([1.0, 2.0, 3.0])},
    ],
)
def test_any_changed_value_or_column_changes_it(changes):
    assert _digest(_columns(**changes)) != BASE


def test_an_added_or_removed_row_changes_it():
    assert _digest({n: v[:2] for n, v in _columns().items()}, KEYS[:2]) != BASE


def test_every_nan_is_one_value():
    other = np.frombuffer(np.uint64(0xFFF8000000000001).tobytes(), dtype=np.float64)[0]
    assert np.isnan(other)
    assert _digest(_columns(close=np.array([1.5, other, 3.0]))) == BASE


def test_storage_width_is_not_content():
    narrow = _columns(
        close=np.array([1.5, np.nan, 3.0], dtype=np.float32),
        volume=np.array([10, 20, 30], dtype=np.int32),
        ex_date=np.array(["2026-12-01", "NaT", "2026-12-03"], dtype="datetime64[s]"),
    )
    assert _digest(narrow) == BASE


def test_an_int_column_read_beside_a_null_is_the_same_content():
    ints = _digest({"volume": np.array([10, 20, 30])})
    assert _digest({"volume": np.array([10.0, 20.0, 30.0])}) == ints
    missing = _digest({"volume": np.array([10.0, np.nan, 30.0])})
    assert missing == _digest({"volume": np.array([10, None, 30], dtype=object)}) != ints


def test_an_all_missing_column_does_not_depend_on_its_dtype():
    nulls = np.array([None] * 3, dtype=object)
    for name in ("close", "volume"):
        assert _digest({name: nulls}) == _digest({name: np.full(3, np.nan)})


@pytest.mark.parametrize(
    ("name", "values"),
    [
        ("volume", np.array([1.5, 2.0, 3.0])),
        ("close", np.array(["1", "2", "3"], dtype=object)),
        ("covered", np.array([1, 0, 1])),
        ("ex_date", np.array(["2026-12-01T00:00:00.000000001"] * 3, dtype="datetime64[ns]")),
    ],
)
def test_a_value_that_is_not_its_declared_kind_refuses(name, values):
    with pytest.raises(ValueError, match=name):
        _digest({name: values})


def test_a_column_without_a_declared_kind_refuses():
    with pytest.raises(ValueError, match="kinds"):
        table_digest(KEYS, _columns(), {})


def test_the_input_arrays_are_not_modified():
    close = np.array([1.5, -0.0, 3.0])
    _digest({"close": close})
    assert np.signbit(close[1])


@pytest.mark.parametrize(
    ("keys", "columns"),
    [
        ([KEYS[0], KEYS[0], KEYS[1]], _columns()),  # which duplicate wins would be arbitrary
        (KEYS[:2], _columns()),  # lengths differ
        (KEYS, {"mixed": np.array([1, "a", None], dtype=object)}),
        (KEYS, {"wide": np.zeros((3, 2))}),
        (KEYS, {"z": np.array([1j, 2j, 3j])}),
    ],
)
def test_ambiguous_input_refuses(keys, columns):
    with pytest.raises(ValueError):
        _digest(columns, keys)


def test_an_empty_table_has_a_digest_that_names_its_columns():
    empty = _digest({"close": np.array([])}, [])
    assert empty != _digest({"open": np.array([])}, [])


def test_the_session_digest_reads_every_table_and_the_column_order():
    tables = {"bars": BASE, "membership": table_digest([("A",)], {}, {})}
    digest = session_digest(tables, ["f1", "f2"])
    assert digest == session_digest(dict(reversed(tables.items())), ["f1", "f2"])
    assert digest != session_digest(tables, ["f2", "f1"])
    assert digest != session_digest({"bars": BASE}, ["f1", "f2"])
    assert digest != session_digest({**tables, "bars": tables["membership"]}, ["f1", "f2"])


@pytest.mark.parametrize(
    ("tables", "names"), [({}, ["f1"]), ({"bars": BASE}, []), ({"bars": BASE}, ["f1", "f1"])]
)
def test_a_session_without_tables_or_with_a_bad_column_list_refuses(tables, names):
    with pytest.raises(ValueError):
        session_digest(tables, names)
