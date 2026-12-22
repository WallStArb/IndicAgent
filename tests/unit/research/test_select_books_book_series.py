"""The 442 book's series, as S8 produces it on a synthetic cell, goes through the ledger's series
check and the whole selection read; and a counted row without a series blocks that read."""

from __future__ import annotations

import pytest

from scripts.research import select_books
from scripts.research.stepm_null_battery import stepm_source_sha256
from src.intelligence.research.ledger import PERSISTENT_STATISTIC, check_persistent_series
from tests.unit.research.test_runner_ridge_multi import (  # noqa: F401 - pytest fixture
    _runner_book_test,
    null_book,
)
from tests.unit.research.test_select_books import _LAST, _read, _row, _vintage

_BOOK_HASH = "3e" * 32


def _book_row(series, fields):
    return _row(
        "book",
        spec=_BOOK_HASH,
        concept="book",
        sessions=series.sessions_as_dates(),
        d_s=series.values.tolist(),
        influence_sessions=series.influence_dates(),
        influence=series.influence_values(),
        influence_overlap_lags=series.overlap_lags,
        influence_persistence_lags=series.persistence_lags,
        statistic=fields["statistic"],
        concept_name="book",
        kind="book_test",
        spec_path="research/specs/book.yaml",
        spec_blob="{}",
        code_commit="c" * 40,
    )


def _read_with(tmp_path, monkeypatch, rows, end, **record_change):
    """The read the registration entry names: overlap kappa against a persistent record."""
    record = {
        "battery": select_books.PERSISTENT_BATTERY,
        "studentize": "persistent_overlap_kappa",
        "persistent_attempts": 1,
        "overlap_lags": [4],
        "max_persistence_lag": 10_000,
    } | record_change
    return _read(
        tmp_path,
        monkeypatch,
        rows,
        record_extra=record,
        stepm_sha=stepm_source_sha256(True, "draw_overlap_kappa"),
        studentize="draw_overlap_kappa",
        last_session_attempt=(_BOOK_HASH, end),
    )


def test_the_synthetic_book_series_passes_the_ledger_check_and_every_read_gate(
    tmp_path, monkeypatch, null_book  # noqa: F811 - the imported fixture
):
    _, series, fields = _runner_book_test(null_book)
    assert fields["statistic"] == PERSISTENT_STATISTIC
    check_persistent_series({"decision": fields}, "completed", series)
    row = _book_row(series, fields)
    end = max(row["influence_sessions"])
    assert end != _LAST  # the case the separate declaration exists for
    report = _read_with(tmp_path, monkeypatch, _vintage() + [row], end)
    assert report["refusals"] == [] and report["result"] is True
    assert report["attempts"] == 17


def test_the_book_series_is_refused_above_the_records_persistence_lag(
    tmp_path, monkeypatch, null_book  # noqa: F811 - the imported fixture
):
    _, series, fields = _runner_book_test(null_book)
    row = _book_row(series, fields)
    ceiling = series.persistence_lags - 1
    report = _read_with(
        tmp_path,
        monkeypatch,
        _vintage() + [row],
        max(row["influence_sessions"]),
        max_persistence_lag=ceiling,
    )
    assert report["refusals"] == [
        f"a persistent attempt's persistence lag exceeds the attested {ceiling}"
    ]


@pytest.mark.parametrize("status", ["failed", "started"])
def test_one_counted_row_without_a_series_blocks_the_whole_vintage_read(
    tmp_path, monkeypatch, status
):
    """A book run that errors or is killed after the ledger row opens: every other attempt of the
    vintage has its series, and none of them exempts it, so nothing on the vintage can be read."""
    gap = _row("book", spec=_BOOK_HASH, concept="book", status=status, sessions=None) | {
        "concept_name": "book",
        "kind": "book_test",
    }
    rows = _vintage() + [gap]
    report = _read(tmp_path, monkeypatch, rows)
    assert report["result"] is False
    assert report["refusals"] == ["1 charged runs have no series"]
