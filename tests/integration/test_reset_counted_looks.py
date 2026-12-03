"""Integration test: the reset tool deletes the counted looks in one transaction (disposable DB).

Proves in the database what the unit tests only assert on paper: with the guard triggers disabled
inside one transaction the rows go, the five triggers are enabled again, a stale archive manifest
rolls everything back, and a started run refuses.
"""

from __future__ import annotations

import psycopg
import pytest

from scripts.ops import ops_reset_counted_looks as reset
from src.intelligence.research.ledger import Identity, PostgresLedger, RunRequest
from tests.integration.db import TEST_DB_URL
from tests.integration.test_research_ledger import _commit, _hash, _name

pytestmark = [pytest.mark.integration, pytest.mark.requires_db]


def _manifest(conn: psycopg.Connection) -> dict:
    live = reset.fingerprints(conn)
    return {
        "verified": True,
        "fingerprints": {t: {"rows": f.rows, "md5": f.md5} for t, f in live.items()},
    }


def _triggers(conn: psycopg.Connection) -> dict[str, str]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT tgname, tgenabled FROM pg_trigger WHERE tgname = ANY(%s) "
            "AND tgrelid = ANY(%s::regclass[])",
            ([n for _, n in reset.ALL_TRIGGERS], list(reset.PLAIN_TABLES)),
        )
        return dict(cur.fetchall())


async def _seed_run() -> str:
    family, member = _name(), _name()
    ledger = PostgresLedger(TEST_DB_URL)
    ids = [
        Identity(family, "family", "f"),
        Identity(member, "member", "m", {"window": 5}, (family,)),
    ]
    request = RunRequest(
        kind="evidence",
        spec_path="research/specs/test.yaml",
        spec_hash=_hash(),
        spec_blob="members: []",
        code_commit=_commit(),
        vintage=_name(),
    )
    runs = await ledger.start_runs(request, ids, [member])
    return runs[member]


async def test_reset_refuses_a_started_run_then_deletes_after_it_ends() -> None:
    run_id = await _seed_run()
    with psycopg.connect(TEST_DB_URL, autocommit=True) as conn:
        live = reset.fingerprints(conn)
        assert reset.judge(live, reset.started_run_count(conn), None).action == "refuse"
        with pytest.raises(RuntimeError, match="refused inside the transaction"):
            reset.delete_counted_looks(conn, _manifest(conn))
        assert live["research_run"].rows >= 1
        conn.execute(
            "UPDATE research_run SET status = 'failed', finished_at = now() WHERE run_id = %s",
            (run_id,),
        )
        manifest = _manifest(conn)
        deleted = reset.delete_counted_looks(conn, manifest)
        assert deleted["research_run"] == manifest["fingerprints"]["research_run"]["rows"]
        after = reset.fingerprints(conn)
        assert all(f.rows == 0 for f in after.values())
        assert set(_triggers(conn).values()) == {"O"}
        assert len(_triggers(conn)) == len(reset.ALL_TRIGGERS)


async def test_a_stale_manifest_rolls_back_and_leaves_the_triggers_on() -> None:
    run_id = await _seed_run()
    with psycopg.connect(TEST_DB_URL, autocommit=True) as conn:
        conn.execute(
            "UPDATE research_run SET status = 'failed', finished_at = now() WHERE run_id = %s",
            (run_id,),
        )
        stale = _manifest(conn)
        stale["fingerprints"]["research_run"]["md5"] = "0" * 32
        with pytest.raises(RuntimeError, match="refused inside the transaction"):
            reset.delete_counted_looks(conn, stale)
        assert reset.fingerprints(conn)["research_run"].rows >= 1
        assert set(_triggers(conn).values()) == {"O"}
        # leave the table clean for the next test: a good manifest deletes it
        reset.delete_counted_looks(conn, _manifest(conn))
