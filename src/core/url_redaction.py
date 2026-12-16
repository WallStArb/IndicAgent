"""Redaction of secret query parameters (API keys, tokens) from URLs, params and log text.

`httpx` logs every request URL at INFO through the stdlib `httpx` logger, and error text from
httpx, requests and urllib embeds the URL, so a key carried in the query string reaches a log
unless it is masked at the logging layer. `RedactSecretsFilter` does that for every provider.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Mapping
from typing import Any

__all__ = ["REDACTED", "RedactSecretsFilter", "redact_params", "redact_text", "redact_url"]

REDACTED = "REDACTED"
SECRET_PARAM_NAMES = frozenset(
    {"api_key", "apikey", "key", "token", "access_token", "secret", "password"}
)

# `api_key` also matches its url-encoded form `api%5Fkey`.
_NAME_ALT = "|".join(n.replace("_", "(?:_|%5F)") for n in sorted(SECRET_PARAM_NAMES))

# name=value inside a query string or free text; the value runs to the next delimiter. The
# word boundary leaves `monkey=`, `primary_key=` and `sort_key=` readable.
_PARAM = re.compile(
    r"(?P<pre>[?&;]|\b)(?P<name>" + _NAME_ALT + r")=(?P<value>[^&\s\"'#<>]*)",
    re.IGNORECASE,
)

_HEADER_NAMES = ("authorization", "x-api-key", "apca-api-secret-key", "apca-api-key-id")

# "name": "value" in JSON or Python-repr text; either quote style, backslash escapes inside the
# value. The two alternatives of the value body are disjoint, so matching is linear.
_JSON_FIELD = re.compile(
    r"(?P<name>(?P<nq>[\"'])(?:"
    + "|".join(re.escape(n) for n in [*sorted(SECRET_PARAM_NAMES), *_HEADER_NAMES])
    + r")(?P=nq)\s*:\s*)(?P<vq>[\"'])(?:\\.|(?!(?P=vq))[^\\])*(?P=vq)",
    re.IGNORECASE,
)

# `Authorization: Bearer X`, `Authorization: "Bearer X"`, `x-api-key: X`; the scheme word stays,
# the credential goes.
_HEADER = re.compile(
    r"(?P<name>\b(?:" + "|".join(_HEADER_NAMES) + r")\s*[:=]\s*)(?P<q>[\"']?)"
    r"(?P<scheme>(?:bearer|basic|token)\s+)?[^\s,;\"'&]+",
    re.IGNORECASE,
)

# `password: x`, `secret: x` only when the name is the whole token (`my_secret:` stays).
_COLON = re.compile(
    r"(?P<name>(?<![\w-])(?:password|secret)\s*:\s*)(?!" + REDACTED + r"\b)[^\s,;\"'&}]+",
    re.IGNORECASE,
)


def redact_text(text: str) -> str:
    """Mask secret query parameters, JSON secret fields and credential headers in `text`."""
    text = _PARAM.sub(lambda m: f"{m['pre']}{m['name']}={REDACTED}", text)
    text = _JSON_FIELD.sub(lambda m: f"{m['name']}{m['vq']}{REDACTED}{m['vq']}", text)
    text = _HEADER.sub(lambda m: f"{m['name']}{m['q']}{m['scheme'] or ''}{REDACTED}", text)
    return _COLON.sub(lambda m: f"{m['name']}{REDACTED}", text)


def redact_url(url: str) -> str:
    """`url` with the value of each secret-named query parameter replaced by `REDACTED`."""
    return redact_text(str(url))


def redact_params(params: Mapping[str, Any]) -> dict[str, Any]:
    """A copy of a params mapping with the value of each secret-named key replaced."""
    return {k: REDACTED if str(k).lower() in SECRET_PARAM_NAMES else v for k, v in params.items()}


class RedactSecretsFilter(logging.Filter):
    """Masks secret query parameters in the message and string args of every record it sees."""

    def filter(self, record: logging.LogRecord) -> bool:
        # A filter must never raise into the code that logged: without it, a bad `%d` or a
        # raising __str__ is swallowed by Handler.handleError, which prints the raw args to
        # stderr. On any failure the record is replaced by a withheld notice (fail closed).
        try:
            # format first: redacting the template would swallow a `%s` placeholder after `key=`
            message = redact_text(record.getMessage())
            exc_text = None
            if record.exc_info and record.exc_info[1] is not None:
                exc_text = redact_text(logging.Formatter().formatException(record.exc_info))
        except Exception as exc:
            record.msg = f"log redaction failed ({type(exc).__name__}); message withheld"
            record.args = ()
            record.exc_info = None
            record.exc_text = None
            return True
        record.msg = message
        record.args = ()
        if exc_text is not None:
            record.exc_text = exc_text
            # exc_info is cleared on purpose: handlers such as the OTel LoggingHandler read it
            # directly and would bypass the redacted exc_text.
            record.exc_info = None
        return True
