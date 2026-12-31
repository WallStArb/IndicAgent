"""A counted selection starts on a clean APR guard audit (todo 818 item 1b)."""

import argparse
import asyncio
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts" / "research"))
import select_books  # noqa: E402


def _args(**kw):
    base = dict(
        diagnostic=False, declared_n_looks=1, last_sessions=1, last_session_attempt=None, unstored_looks=0,
        dsn="postgresql://x",
        vintage=None, battery=None, studentize="draw",
    )  # fmt: skip
    return argparse.Namespace(**{**base, **kw})


def test_a_counted_read_stops_when_the_guard_audit_fails(monkeypatch):
    def refuse(dsn=None):
        raise SystemExit("the APR guard audit failed")

    async def report(*a, **k):
        raise AssertionError("the report was built after a refused audit")

    monkeypatch.setattr(select_books.check_apr_guard, "require_clean_guard", refuse)
    monkeypatch.setattr(select_books, "build_report", report)
    with pytest.raises(SystemExit, match="guard audit"):
        asyncio.run(select_books.main(_args()))


def test_a_diagnostic_read_does_not_run_the_audit(monkeypatch):
    async def report(*a, **k):
        return {"result": True}

    def never(dsn=None):
        raise AssertionError("audit ran for a diagnostic")

    monkeypatch.setattr(select_books.check_apr_guard, "require_clean_guard", never)
    monkeypatch.setattr(select_books, "build_report", report)
    assert asyncio.run(select_books.main(_args(diagnostic=True))) == 0
