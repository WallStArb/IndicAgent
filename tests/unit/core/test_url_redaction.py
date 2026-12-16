"""Secret query parameters are masked in URLs, params, exception text and every log record."""

import ast
import io
import logging
import time
from pathlib import Path

import httpx
import pytest

from src.core.url_redaction import (
    REDACTED,
    RedactSecretsFilter,
    redact_params,
    redact_text,
    redact_url,
)

KEY = "abc123SECRET"


def test_key_in_the_middle():
    out = redact_url(f"https://x.test/o?series_id=GDP&api_key={KEY}&file_type=json")
    assert out == f"https://x.test/o?series_id=GDP&api_key={REDACTED}&file_type=json"


def test_key_at_the_end():
    assert (
        redact_url(f"https://x.test/o?a=1&api_key={KEY}")
        == f"https://x.test/o?a=1&api_key={REDACTED}"
    )


def test_uppercase_param_name():
    out = redact_url(f"https://x.test/o?API_KEY={KEY}&Token={KEY}")
    assert KEY not in out and out.count(REDACTED) == 2


def test_params_dict():
    out = redact_params({"series_id": "GDP", "api_key": KEY, "Password": "p"})
    assert out == {"series_id": "GDP", "api_key": REDACTED, "Password": REDACTED}


def test_exception_message_carrying_the_url():
    error = httpx.ConnectError(f"failed GET https://x.test/o?api_key={KEY}&x=1")
    assert KEY not in redact_text(f"{type(error).__name__}: {error}")


def test_url_without_secrets_is_unchanged():
    url = "https://x.test/o?series_id=GDP&monkey=1&file_type=json"
    assert redact_url(url) == url


@pytest.mark.parametrize("name", ["apikey", "key", "token", "access_token", "secret", "password"])
def test_every_secret_name(name):
    assert KEY not in redact_url(f"https://x.test/o?{name}={KEY}")


def test_filter_masks_httpx_request_log_line():
    record = logging.LogRecord(
        "httpx",
        logging.INFO,
        "f",
        1,
        'HTTP Request: %s %s "%s"',
        ("GET", f"https://x.test/o?api_key={KEY}", "HTTP/1.1 200 OK"),
        None,
    )
    assert RedactSecretsFilter().filter(record)
    assert KEY not in record.getMessage() and REDACTED in record.getMessage()


def test_filter_masks_traceback_text():
    try:
        raise ValueError(f"https://x.test/o?api_key={KEY}")
    except ValueError:
        import sys

        record = logging.LogRecord("x", logging.ERROR, "f", 1, "boom", (), sys.exc_info())
    RedactSecretsFilter().filter(record)
    assert KEY not in (record.exc_text or "")


def test_service_logging_handler_redacts_httpx_logger(tmp_path, monkeypatch):
    import src.core.service_utils as su

    monkeypatch.setattr(su, "_configured_log_file", None)
    monkeypatch.setattr(su.sys, "excepthook", su.sys.excepthook)
    root = logging.getLogger()
    saved = root.handlers[:], root.level
    log_file = tmp_path / "svc.log"
    try:
        su.setup_service_logging(str(log_file))
        logging.getLogger("httpx").info("HTTP Request: GET https://x.test/o?api_key=%s", KEY)
        for h in root.handlers:
            h.flush()
    finally:
        root.handlers[:], root.level = saved[0], saved[1]
    text = log_file.read_text()
    assert KEY not in text and REDACTED in text


def test_provider_and_core_log_calls_do_not_pass_raw_url_or_params():
    """A `logger.<level>(..., url=..., params=...)` in src/providers or src/core must wrap the value."""
    root = Path(__file__).resolve().parents[3] / "src"
    levels = {"debug", "info", "warning", "error", "exception", "critical"}
    offenders = []
    for path in [*(root / "providers").rglob("*.py"), *(root / "core").rglob("*.py")]:
        for node in ast.walk(ast.parse(path.read_text())):
            if not (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr in levels
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id in {"logger", "log"}
            ):
                continue
            for kw in node.keywords:
                if kw.arg in {"url", "params"} and not (
                    isinstance(kw.value, ast.Call)
                    and getattr(kw.value.func, "id", "") in {"redact_url", "redact_params"}
                ):
                    offenders.append(f"{path.name}:{node.lineno}")
    assert not offenders, offenders


@pytest.mark.parametrize(
    "name", ["monkey", "primary_key", "sort_key", "cache_key", "series_key", "my_token_count"]
)
def test_key_suffixed_names_stay_readable(name):
    text = f"https://x.test/o?{name}=value&{name}=2 {name}=3"
    assert redact_text(text) == text


def test_json_field_masked():
    out = redact_text('{"series": "GDP", "API_Key": "' + KEY + '", "Token":"' + KEY + '"}')
    assert KEY not in out and out.count(REDACTED) == 2 and "GDP" in out


def test_json_non_secret_field_untouched():
    text = '{"primary_key": "abc", "monkey": "x"}'
    assert redact_text(text) == text


def test_header_style_text():
    out = redact_text(f"headers: Authorization: Bearer {KEY}, x-api-key: {KEY}")
    assert KEY not in out and "Bearer " + REDACTED in out


def test_url_encoded_param_name():
    out = redact_text(f"https://x.test/o?api%5Fkey={KEY}&access%5ftoken={KEY}&a=1")
    assert KEY not in out and out.endswith("&a=1")


WITHHELD = "log redaction failed"


def test_filter_bad_format_record_is_withheld():
    record = logging.LogRecord("x", logging.INFO, "f", 1, "n=%d k=%s", ("text", KEY), None)
    assert RedactSecretsFilter().filter(record) is True
    assert record.msg.startswith(WITHHELD) and record.args == () and KEY not in record.msg


def test_filter_raising_str_is_withheld():
    class Bad:
        def __str__(self):
            raise RuntimeError("no")

    record = logging.LogRecord("x", logging.INFO, "f", 1, "v=%s", (Bad(),), None)
    assert RedactSecretsFilter().filter(record) is True
    assert record.msg.startswith(WITHHELD) and record.exc_info is None


def test_bad_format_never_leaks_secret_or_raises(capsys):
    logger = logging.getLogger("t.url_redaction.bad")
    logger.propagate = False
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.addFilter(RedactSecretsFilter())
    logger.addHandler(handler)
    try:
        logger.error("n=%d apikey=%s", "notint", KEY)
    finally:
        logger.removeHandler(handler)
    err = capsys.readouterr().err
    assert WITHHELD in stream.getvalue()
    assert KEY not in stream.getvalue() and KEY not in err


@pytest.mark.parametrize(
    "text",
    [
        "{'api_key': '%s'}",
        "headers={'Authorization': 'Bearer %s'}",
        '{"api_key": "%s"}',
        "{'Token':\"%s\"}",
        'Authorization: "Bearer %s"',
        "password: %s",
        "secret: %s",
        "APCA-API-SECRET-KEY: %s",
        "APCA-API-KEY-ID: %s",
        "{'APCA-API-KEY-ID': '%s'}",
    ],
)
def test_more_secret_shapes_redacted(text):
    out = redact_text(text % KEY)
    assert KEY not in out and REDACTED in out


def test_bearer_scheme_stays_in_quoted_header():
    assert redact_text('Authorization: "Bearer abc"') == f'Authorization: "Bearer {REDACTED}"'


def test_json_value_with_escaped_quotes():
    out = redact_text(r'{"password": "ab\"c-rest", "n": 1}')
    assert "c-rest" not in out and '"n": 1' in out
    out = redact_text(r"{'password': 'ab\'c-rest'}")
    assert "c-rest" not in out


@pytest.mark.parametrize(
    "text",
    [
        "my_secret: x",
        "client-password: x",
        "the token and Authorization header are words",
        "key_count: 5 sort_key: a cache_key: b series_key: c my_token_count: 3",
        "primary_key: 1 monkey: 2",
    ],
)
def test_names_and_plain_words_stay_readable(text):
    assert redact_text(text) == text


@pytest.mark.parametrize(
    "line",
    [
        '"api_key": "' * 20000,
        "'password': '" + "\\a" * 70000,
        "Authorization: " * 14000,
        "secret:" + " " * 200000,
        "x-api-key=" + '"' * 200000,
        "{'token': '" + "a" * 200000,
    ],
)
def test_no_catastrophic_backtracking(line):
    start = time.perf_counter()
    redact_text(line[:200000])
    assert time.perf_counter() - start < 0.1


def test_otlp_style_handler_receives_redacted_record():
    seen: list[logging.LogRecord] = []

    class Capture(logging.Handler):
        def emit(self, record):
            seen.append(record)

    handler = Capture()
    handler.addFilter(RedactSecretsFilter())
    logger = logging.getLogger("t.url_redaction.otlp")
    logger.propagate = False
    logger.addHandler(handler)
    try:
        logger.error("GET https://x.test/o?api_key=%s", KEY)
    finally:
        logger.removeHandler(handler)
    assert KEY not in seen[0].getMessage() and REDACTED in seen[0].getMessage()


def test_log_bridge_attaches_filter_to_handler_without_class_attr(monkeypatch):
    import src.observability.log_bridge as lb

    stub_cls = type("LoggingHandler", (logging.Handler,), {"__module__": "opentelemetry.sdk._logs"})
    stub = stub_cls()
    other = logging.NullHandler()
    root = logging.getLogger()
    root.addHandler(stub)
    root.addHandler(other)
    monkeypatch.setattr(lb, "LoggingInstrumentor", type("LI", (), {}))
    try:
        lb._attach_redaction()
    finally:
        root.removeHandler(stub)
        root.removeHandler(other)
    assert any(isinstance(f, RedactSecretsFilter) for f in stub.filters)
    assert not other.filters


def test_log_bridge_attach_never_raises(monkeypatch):
    import src.observability.log_bridge as lb

    class Boom:
        @property
        def _logging_handler(self):
            raise RuntimeError("x")

    monkeypatch.setattr(lb, "LoggingInstrumentor", Boom())
    lb._attach_redaction()
