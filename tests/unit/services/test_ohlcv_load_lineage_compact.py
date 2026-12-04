"""Todo 733: a load's file list lives once per file in ohlcv_load_file, and the compact note plus
the join reconstructs the old detail byte for byte. Pure parts here; the SQL runs on temp shadow
tables (live_db) so the proof is exercised end to end without touching ohlcv_load."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime, timedelta

import pytest

import services.ohlcv_ingress_contract as contract
from scripts.ops.bars import ops_load_lineage_compact as compact_tool

FILES = [
    ["2006-12-29", "b92161e77884d5180ea18dab6ff05fda", "f9" * 32, "2026-03-30T17:39:30.013Z"],
    ["2006-12-28", "24eab9a94898a8653f81d77059a69421", "16" * 32, "2026-03-30T17:39:28.582Z"],
]


def _old_detail(files=FILES, suffix: str = "") -> str:
    lineage = {
        "definition_epoch_ids": ["None"],
        "files": files,
        "n_untraded_rows_all_files": 0,
        "ticker_events": {"64e8ca14-633d-4bd7-9ef8-cfb23ef891bb": "LNC"},
    }
    return contract._lineage_note(lineage, datetime(2026, 11, 12, 4, 21, tzinfo=UTC)) + suffix


@pytest.mark.parametrize("suffix", ["", "; restatement flagged: x 2 of 9; 3 offers older than"])
def test_compact_detail_round_trips_byte_for_byte(suffix):
    old = _old_detail(suffix=suffix)
    compact, files = contract.compact_detail(old)
    assert '"files"' not in compact and compact.endswith(suffix)
    assert files == [tuple(f) for f in FILES]
    assert contract.reconstruct_detail(compact, files) == old
    assert len(compact) < len(old)


def test_a_detail_that_would_not_reconstruct_is_kept_whole():
    unsorted = "lineage: " + json.dumps({"files": FILES, "a": 1})  # keys not sorted
    assert contract.compact_detail(unsorted) is None
    assert contract.compact_detail('lineage: {"file": "a"}') is None
    assert contract.compact_detail("restatement flagged: x") is None


def test_a_file_entry_of_another_shape_is_refused():
    with pytest.raises(ValueError, match="four strings"):
        contract.split_file_lineage({"files": [["2006-12-29", "etag", "sha"]]})
    assert contract.split_file_lineage({"file": "a"}) == ({"file": "a"}, None)
    assert contract.split_file_lineage(None) == (None, None)
    # an empty list stays in the note (it would dump the same as no key), and the row stays whole
    assert contract.split_file_lineage({"files": [], "a": 1}) == ({"files": [], "a": 1}, None)
    assert contract.compact_detail(_old_detail(files=[])) is None


def test_the_note_written_today_reconstructs_the_note_written_before():
    """The writer's new note plus the file list equals what the old writer wrote."""
    lineage = json.loads(_old_detail().removeprefix("lineage: "))
    rest, files = contract.split_file_lineage(lineage)
    new_note = contract._lineage_note(rest, None)
    old_note = contract._lineage_note(lineage, None)
    assert contract.reconstruct_detail(new_note, files) == old_note


# --- live: temp shadow tables -----------------------------------------------------------------

_DSN = "postgresql://postgres:postgres@localhost:5432/indicagent"
_SHADOW = (
    "CREATE TEMP TABLE ohlcv_load (load_id uuid PRIMARY KEY, caller text NOT NULL, detail text, "
    "loaded_at timestamptz NOT NULL DEFAULT now(), lineage_file_ids integer[])",
    "CREATE TEMP TABLE ohlcv_load_file (file_id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY, "
    "file_date text NOT NULL, etag text NOT NULL, sha256 text NOT NULL, last_modified text NOT "
    "NULL, CONSTRAINT uq_ohlcv_load_file UNIQUE (file_date, etag, sha256, last_modified))",
)


@pytest.fixture
def conn():
    psycopg = pytest.importorskip("psycopg")
    try:
        connection = psycopg.connect(_DSN, connect_timeout=3)
    except Exception:
        pytest.skip("local PostgreSQL not reachable")
    with connection.cursor() as cur:
        for statement in _SHADOW:
            cur.execute(statement)
    connection.commit()
    try:
        yield connection
    finally:
        connection.close()  # temp tables go with the session


def _seed(conn, rows):
    past = datetime.now(UTC) - timedelta(hours=1)
    with conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO ohlcv_load (load_id, caller, detail, loaded_at) VALUES (%s, %s, %s, %s)",
            [(i, c, d, past) for i, c, d in rows],
        )
    conn.commit()


@pytest.mark.live_db
@pytest.mark.requires_db
def test_backfill_compacts_proves_and_verifies(conn, tmp_path):
    other = [["2006-12-27", "7d96", "17" * 32, "2026-03-30T17:39:25.132Z"]]
    rows = [
        (uuid.uuid4(), "massive-1d-load", _old_detail()),
        (uuid.uuid4(), "massive-1d-load", _old_detail(FILES + other, "; 2 offers older")),
        (uuid.uuid4(), "massive-5m-load", "lineage: " + json.dumps({"files": FILES, "a": 1})),
        (uuid.uuid4(), "alpaca-nightly-5m", _old_detail()),  # another caller: untouched
    ]
    _seed(conn, rows)
    log = tmp_path / "proof.jsonl"
    assert compact_tool.apply(conn, log, size=2) == 0
    with conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM ohlcv_load_file")
        assert cur.fetchone()[0] == 3  # each file once
        cur.execute("SELECT load_id, detail, lineage_file_ids FROM ohlcv_load")
        state = {r[0]: r[1:] for r in cur.fetchall()}
    conn.commit()
    compacted = [r for r in rows[:2]]
    for load_id, _, old in compacted:
        assert state[load_id][1] is not None and '"files"' not in state[load_id][0]
    assert state[rows[2][0]] == (rows[2][2], None)  # not reconstructible: kept whole
    assert state[rows[3][0]] == (rows[3][2], None)
    assert compact_tool.verify(conn, log) == 0
    # tamper one compact row: the proof log catches it
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE ohlcv_load SET detail = replace(detail, 'LNC', 'XXX') WHERE load_id = %s",
            (rows[0][0],),
        )
    conn.commit()
    assert compact_tool.verify(conn, log) == 1
    # a rerun finds nothing left to do
    assert compact_tool.apply(conn, tmp_path / "second.jsonl", size=2) == 0
    lines = (tmp_path / "second.jsonl").read_text().splitlines()
    assert all(json.loads(x)["compacted"] == 0 for x in lines)


@pytest.mark.live_db
@pytest.mark.requires_db
def test_a_row_that_would_not_reconstruct_after_the_write_rolls_the_batch_back(conn, monkeypatch):
    load_id = uuid.uuid4()
    _seed(conn, [(load_id, "massive-1d-load", _old_detail())])
    real = contract.reconstruct_detail
    calls = {"n": 0}

    def flaky(detail, files):  # honest during planning, wrong on the read-back
        calls["n"] += 1
        return real(detail, files) if calls["n"] == 1 else "corrupt"

    monkeypatch.setattr(contract, "reconstruct_detail", flaky)
    with pytest.raises(RuntimeError, match="does not reconstruct"):
        with conn.transaction(), conn.cursor() as cur:
            contract.compact_load_lineage(cur, [(load_id, _old_detail())])
    with conn.cursor() as cur:
        cur.execute("SELECT detail, lineage_file_ids FROM ohlcv_load")
        assert cur.fetchone() == (_old_detail(), None)
