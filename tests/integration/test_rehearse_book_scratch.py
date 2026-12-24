"""The rehearsal's own scratch database (design 2026-12-24 part 1): created from the migrated
template, holding the only ledger the tool writes, and dropped afterwards. The 442 book's records
go in through the real `start_runs`, and its row comes back through select_books' own query."""

from __future__ import annotations

import asyncio

import numpy as np
import pytest

from scripts.research import rehearse_book as rb
from src.intelligence.research import recipe, runner
from src.intelligence.research.ledger import AttemptSeries, RunRequest
from src.intelligence.research.spec import load_spec_from_file
from tests.integration import db
from tests.unit.research.test_rehearse_book import family, loaded, rehearse_once  # noqa: F401

pytestmark = [pytest.mark.integration, pytest.mark.requires_db]

BOOK = "research/specs/combined_features_book_h5.yaml"


def _exists(name: str) -> bool:
    with db.maintenance() as conn:
        return db._database_flags(conn, name) is not None


async def _write_book(dsn: str) -> None:
    book = load_spec_from_file(rb.ROOT / BOOK, root=rb.ROOT)
    subject = f"book.{book.model.book}"
    step = await rb.records_step(book, rb.ROOT, {}, dsn)
    assert step.failures == []
    request = RunRequest(
        kind="book_test",
        spec_path=book.path,
        spec_hash=book.spec_hash,
        spec_blob="0" * 40,
        code_commit="c" * 40,
        vintage="v",
        budget_m=1,
        screen_alpha=0.05,
        recipes=recipe.book_recipes(book, {}),
    )
    ledger = rb.scratch_ledger(dsn)
    started = await ledger.start_runs(request, runner.book_identities(book), [subject])
    days = np.arange("2020-01-01", "2020-03-01", dtype="datetime64[D]")
    noise = np.random.default_rng(0).standard_normal(len(days))
    statistic = rb.select_books.PERSISTENT_STATISTIC
    await ledger.finish_run(
        started[subject],
        status="completed",
        snapshot_hash="d" * 64,
        evidence={"decision": {"statistic": statistic, "t": 0.0, "p": 0.5}},
        series=AttemptSeries(days, noise, days, noise, 4, 60),
    )


def test_the_book_is_written_and_read_on_a_scratch_database_that_is_dropped() -> None:
    with rb.scratch_database() as dsn:
        name = dsn.rsplit("/", 1)[1]
        assert name.startswith(db.SESSION_PREFIX) and name != db.TEST_DB_NAME and _exists(name)
        asyncio.run(_write_book(dsn))
        rows, _, _, _ = asyncio.run(rb.select_books._load(dsn, "v"))
        peers, _, apr = asyncio.run(rb.live_universe(rb.read_only(dsn), "v"))
    assert not _exists(name)
    (book,), (peer,) = rows, peers
    assert len(book["sessions"]) == len(book["influence"]) == 60
    # PEER_SQL returns select_books' own fields and none of the row's results
    assert set(peer) == set(book) and None not in apr.values()
    assert peer["d_s"] is None and peer["influence"] is None
    assert (peer["decision_t"], peer["decision_p"], peer["gross_sharpe"]) == (0.0, 0.0, None)
    same = set(book) - {"d_s", "influence", "decision_t", "decision_p"}
    assert {k: peer[k] for k in same} == {k: book[k] for k in same}


def test_the_scratch_database_is_dropped_when_the_rehearsal_fails() -> None:
    with pytest.raises(RuntimeError, match="boom"):
        with rb.scratch_database() as dsn:
            raise RuntimeError("boom")
    assert not _exists(dsn.rsplit("/", 1)[1])


def test_a_read_only_connection_refuses_a_write() -> None:
    async def write(dsn: str) -> None:
        await rb._require_read_only(dsn)
        await _write_book(dsn)

    with rb.scratch_database() as dsn:
        with pytest.raises(Exception, match="read-only transaction"):
            asyncio.run(write(rb.read_only(dsn)))


def test_the_name_queries_run_on_the_schema() -> None:
    async def query(dsn: str) -> None:
        conn = await rb.connect_with_codecs(dsn)
        try:
            span = (rb.date(2004, 1, 2), rb.date(2025, 12, 24))
            assert await conn.fetch(rb._SUSPECT_YIELD_SQL, ["A"], *span, 0.1) == []
            assert await conn.fetch(rb._DIVIDEND_GAP_SQL, ["A"], *span) == []
            assert await conn.fetch(rb._DELISTED_SQL, ["A"], *span) == []
        finally:
            await conn.close()

    with rb.scratch_database() as dsn:
        asyncio.run(query(dsn))


def test_a_book_runs_from_the_ledger_to_the_stored_series(rehearse_once) -> None:  # noqa: F811
    """S0 aside, the whole path a counted run takes, on the real ledger."""
    with rb.scratch_database() as dsn:
        step, _ = rehearse_once(1, ledger=rb.scratch_ledger(dsn))
        rows, _, _, _ = asyncio.run(rb.select_books._load(dsn, "v"))
    assert step.failures == []
    (row,) = rows
    assert row["status"] == "completed" and rb.select_books.is_persistent(row)
    assert rb.select_books.persistent_refusal(rows) == []


def test_the_record_step_runs_from_the_command_down(tmp_path) -> None:
    loaded_442 = load_spec_from_file(rb.ROOT / BOOK, root=rb.ROOT)
    with rb.scratch_database() as dsn:
        record = asyncio.run(
            rb.rehearse(rb.ROOT, loaded_442, tmp_path, tmp_path, rb.read_only(dsn), "records")
        )
    assert record["failures"] == [] and record["passed"] is False
    assert record["steps"]["records"] == {"recipes": 203, "identities": 203}
