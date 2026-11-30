"""A config value is stored only as a string its type parses back (todo 697).

ConfigService.set stored str(value), so a dict for a json key landed as its Python repr
(`{'5m': [6, 12, 39]}`), which json.loads cannot read; three such versions sit in config_history.
"""

import asyncio
import json

import asyncpg
import pytest

from src.config.apr_read import apr_int
from src.config.config_schema import (
    ConfigSchemaEntry,
    ConfigValidationError,
    decode_value,
    encode_value,
    validate_value,
)
from src.config.config_service import ConfigService


def _schema(value_type: str, **kw) -> ConfigSchemaEntry:
    return ConfigSchemaEntry(config_key="alpha.test.key", value_type=value_type, **kw)


@pytest.mark.parametrize(
    "value",
    [
        {"5m": [6, 12, 39], "1d": [1, 5]},
        [{"symbol": "CHYM", "kind": "rebuild_pending"}],
        ["OZM", "MEOH"],
        3,
        None,
    ],
)
def test_a_json_value_that_is_not_a_string_is_stored_as_compact_json(value):
    stored = encode_value(value, "json")
    assert stored == json.dumps(value, separators=(",", ":"))
    assert json.loads(stored) == value


def test_a_json_string_is_stored_as_given_never_encoded_twice():
    text = '{"5m": [6, 12, 39]}'
    assert encode_value(text, "json") == text
    assert json.loads(encode_value(text, "json")) == {"5m": [6, 12, 39]}


@pytest.mark.parametrize(
    "value",
    ["{'5m': [6, 12, 39]}", "['OZM', 'MEOH']", "", "not json", "NaN", "-Infinity", '{"a": NaN}'],
)
def test_a_string_that_is_not_json_is_refused(value):
    with pytest.raises(ValueError, match="Not valid JSON"):
        encode_value(value, "json")
    assert not validate_value(value, _schema("json")).valid


@pytest.mark.parametrize("value", [{1, 2}, object(), {"x": float("nan")}])
def test_a_value_json_cannot_encode_is_refused(value):
    with pytest.raises(ValueError, match="Not JSON-serializable"):
        encode_value(value, "json")


@pytest.mark.parametrize(
    ("value", "stored"), [(5, "5"), ("5", "5"), (" -7 ", "-7"), ("1_000", "1000")]
)
def test_int_values_are_stored_canonically(value, stored):
    assert encode_value(value, "int") == stored
    assert int(stored) == int(value)


@pytest.mark.parametrize("value", [True, False, 2.5, "2.5", "five", None, [1]])
def test_int_refuses_bools_floats_and_non_numbers(value):
    with pytest.raises(ValueError):
        encode_value(value, "int")
    assert not validate_value(value, _schema("int")).valid


@pytest.mark.parametrize(
    ("value", "stored"), [(0.25, "0.25"), (3, "3.0"), ("1e-5", "1e-05"), (" 0.5 ", "0.5")]
)
def test_float_values_are_stored_as_their_repr(value, stored):
    assert encode_value(value, "float") == stored
    assert float(stored) == float(value)


@pytest.mark.parametrize(
    "value", [True, "nan", float("nan"), "inf", float("-inf"), "x", None, 10**400]
)
def test_float_refuses_bools_and_non_finite_values(value):
    """str(True) is 'True', which float() cannot read back; NaN passes every range check."""
    with pytest.raises(ValueError):
        encode_value(value, "float")
    assert not validate_value(value, _schema("float", min_value=0.0, max_value=1.0)).valid


@pytest.mark.parametrize(
    ("value", "stored"),
    [(True, "true"), (False, "false"), ("TRUE", "true"), ("0", "false"), ("1", "true")],
)
def test_bool_values_are_stored_as_true_or_false(value, stored):
    """A raw-text reader (services/batch_support/config.py cfg) compares to 'true', so a
    stored '1' would read as false there."""
    assert encode_value(value, "bool") == stored


@pytest.mark.parametrize("value", ["yes", 1, None])
def test_bool_refuses_anything_else(value):
    with pytest.raises(ValueError):
        encode_value(value, "bool")


def test_a_str_key_refuses_a_non_string():
    assert encode_value("abc", "str") == "abc"
    with pytest.raises(ValueError, match="Expected str"):
        encode_value({"a": 1}, "string")


@pytest.mark.parametrize(
    ("value", "value_type"),
    [
        ({"5m": [6, 12, 39], "1d": [1, 5]}, "json"),
        ('{"a": [1, 2.5, null, true]}', "json"),
        (None, "json"),
        ("[]", "json"),
        (7, "int"),
        ("-12", "int"),
        (0.1, "float"),
        ("2.5e3", "float"),
        (True, "bool"),
        ("FALSE", "bool"),
        ("1", "bool"),
        ("x y", "str"),
        ("", "string"),
    ],
)
def test_every_accepted_value_reads_back_through_the_one_decoder(value, value_type):
    """The contract: what set stores, decode_value reads back as the same value."""
    read = decode_value(encode_value(value, value_type), value_type)
    expected = {
        "json": lambda v: json.loads(v) if isinstance(v, str) else v,
        "int": int,
        "float": float,
        "bool": lambda v: v if isinstance(v, bool) else v.lower() in ("true", "1"),
    }.get(value_type, lambda v: v)(value)
    assert read == expected


def test_validate_value_carries_the_string_set_stores():
    result = validate_value({"a": 1}, _schema("json"))
    assert result.valid and result.encoded == '{"a":1}'
    assert validate_value("nope", _schema("json")).encoded is None


def test_range_and_allowed_values_still_apply():
    assert not validate_value(5, _schema("int", max_value=4)).valid
    assert validate_value("TRUE", _schema("bool", allowed_values=["true"])).valid
    assert not validate_value("x", _schema("str", allowed_values=["a", "b"])).valid


class _Txn:
    def __init__(self, refuse_at_commit: Exception | None = None):
        self.refuse_at_commit = refuse_at_commit

    async def __aenter__(self):
        return None

    async def __aexit__(self, exc_type, *exc):
        if exc_type is None and self.refuse_at_commit is not None:
            raise self.refuse_at_commit  # a deferred trigger fires at COMMIT
        return False


class _Conn:
    def __init__(self, value_type: str):
        self.value_type = value_type
        self.writes: list[tuple] = []
        self.history_value: str | None = None
        self.refuse: Exception | None = None
        self.refuse_at_commit: Exception | None = None
        self.newest_history_version: int | None = None

    async def fetchval(self, sql, *args):  # the key's newest config_history version
        return self.newest_history_version

    async def fetchrow(self, sql, *args):
        if "config_schema" in sql:
            return {"config_key": args[0], "value_type": self.value_type}
        if "config_history" in sql:  # revert_key reads one stored version
            return {"config_value": self.history_value}
        return None  # no current state row

    async def execute(self, sql, *args):
        if self.refuse is not None and "config_state" in sql:
            raise self.refuse
        self.writes.append((sql, args))

    def transaction(self):
        return _Txn(self.refuse_at_commit)


class _Pool:
    def __init__(self, conn):
        self._conn = conn

    def acquire(self):
        conn = self._conn

        class _Acquire:
            async def __aenter__(self):
                return conn

            async def __aexit__(self, *exc):
                return False

        return _Acquire()


def _service(conn: _Conn) -> ConfigService:
    service = object.__new__(ConfigService)
    service._db_pool = _Pool(conn)
    service._cache = {}
    return service


def test_set_stores_a_dict_as_json_in_state_history_and_outbox():
    conn = _Conn("json")
    service = _service(conn)
    value = {"5m": [6, 12, 39], "1d": [1, 5, 21, 63]}
    asyncio.run(service.set("alpha.ic_measure.horizons", value, reason="test"))
    stored = [args[3] if "config_history" in sql else args[1] for sql, args in conn.writes]
    assert len(stored) == 3  # history, state, outbox
    assert all(json.loads(s) == value for s in stored)
    assert service._cache["alpha.ic_measure.horizons"] == value


def test_set_refuses_a_python_repr_before_any_write():
    conn = _Conn("json")
    with pytest.raises(ConfigValidationError, match="Not valid JSON"):
        asyncio.run(_service(conn).set("alpha.ic_measure.horizons", "{'5m': [6]}"))
    assert conn.writes == []


def test_reverting_to_an_unparseable_version_is_refused_not_rewritten():
    """config_history holds three repr versions; a revert to one must not store it again."""
    conn = _Conn("json")
    conn.history_value = "{'5m': [6, 12, 39]}"
    with pytest.raises(ConfigValidationError, match="Not valid JSON"):
        asyncio.run(_service(conn).revert_key("alpha.ic_measure.horizons", 2, changed_by="t"))
    assert conn.writes == []


@pytest.mark.parametrize(
    ("text", "value_type"),
    [
        ("{'5m': [6]}", "json"),
        ("NaN", "json"),
        ("yes", "bool"),  # the consumer once read this as true, ConfigService as false
        ("", "bool"),
        ("2.5", "int"),
        ("nan", "float"),
        ("inf", "float"),
        ("x", "float"),
        ("abc", "decimal"),
    ],
)
def test_decode_raises_on_text_its_type_cannot_parse(text, value_type):
    with pytest.raises(ValueError):
        decode_value(text, value_type)


def test_the_kafka_consumer_keeps_the_last_good_value_and_counts_a_parse_failure(monkeypatch):
    """A message whose value does not parse is counted as parse_failed and logged; the cache
    keeps the last good value instead of the raw string the old consumer stored."""
    from src.config import config_consumer

    stale = []
    monkeypatch.setattr(
        config_consumer.CONFIG_STALE_TOTAL, "add", lambda n, labels: stale.append(labels)
    )

    messages = [
        {"config_key": "alpha.k", "config_value": "{'a': 1}", "value_type": "json"},
        {"config_key": "alpha.b", "config_value": "yes", "value_type": "bool"},
        {"config_key": "alpha.n", "config_value": "7", "value_type": "int"},
    ]

    class _Consumer:
        async def messages(self):
            for payload in messages:
                yield "topic", None, payload

    agent = object.__new__(config_consumer.ConfigConsumerMixin)
    agent.name = "test_agent"
    agent.running = True
    agent._config_prefixes = ()
    agent._config_cache = {"alpha.k": {"a": 0}}
    agent._config_loaded = False
    agent._config_consumer = _Consumer()
    asyncio.run(agent._reload_config_loop())

    assert agent._config_cache == {"alpha.k": {"a": 0}, "alpha.n": 7}
    assert [label["reason"] for label in stale] == ["parse_failed", "parse_failed"]


def test_a_guard_refusal_is_a_validation_error():
    conn = _Conn("int")
    conn.refuse = asyncpg.CheckViolationError("config_state alpha.test.key: 11 is outside [0, 10]")
    with pytest.raises(ConfigValidationError, match="Refused by the APR guard"):
        asyncio.run(_service(conn).set("alpha.test.key", 11, reason="test"))


def test_a_guard_refusal_at_commit_is_a_validation_error_and_leaves_the_cache():
    conn = _Conn("int")
    conn.refuse_at_commit = asyncpg.CheckViolationError(
        "config_state alpha.test.key version 2: not the newest config_history row of the key"
    )
    service = _service(conn)
    with pytest.raises(ConfigValidationError, match="Refused by the APR guard"):
        asyncio.run(service.set("alpha.test.key", 3, reason="test"))
    assert "alpha.test.key" not in service._cache


@pytest.mark.parametrize("text", ["1e400", '{"a": -1e999}'])
def test_a_json_number_beyond_a_finite_float_is_refused(text):
    with pytest.raises(ValueError):
        encode_value(text, "json")
    with pytest.raises(ValueError):
        decode_value(text, "json")


def test_set_writes_past_a_history_row_above_the_state():
    """A history row written directly (the guard judges only state writes) holds version 4 while
    the state holds none here: set must not reuse a recorded version (todo 696)."""
    conn = _Conn("int")
    conn.newest_history_version = 4
    asyncio.run(_service(conn).set("alpha.test.key", 3, reason="test"))
    assert {args[2] for _, args in conn.writes} == {5}  # history, state and outbox


@pytest.mark.parametrize(("value", "expected"), [(60, 60), ("60", 60), ("-3", -3)])
def test_apr_int_passes_an_int_and_decodes_int_text(value, expected):
    result = apr_int(value)
    assert result == expected and type(result) is int


@pytest.mark.parametrize("value", ["60.5", "true", ""])
def test_apr_int_refuses_text_that_is_not_an_int(value):
    with pytest.raises(ValueError):
        apr_int(value)


@pytest.mark.parametrize("value", [60.5, 60.0, True, None])
def test_apr_int_refuses_a_float_or_bool_never_truncating(value):
    with pytest.raises(TypeError):
        apr_int(value)
