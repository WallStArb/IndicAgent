"""Todo 733: a load's file list lives once per file in ohlcv_load_file, and the compact note plus
the join reconstructs the old detail byte for byte. Pure parts here; the SQL runs on temp shadow
tables (live_db) so the proof is exercised end to end without touching ohlcv_load."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

import services.ohlcv_ingress_contract as contract
from scripts.ops.bars import ops_load_lineage_compact as compact_tool


@pytest.fixture(autouse=True)
def _private_run_lock_key(monkeypatch):
    """The tool's advisory lock key is database-wide; tests that run it against the live
    database in parallel workers (-n 4) would block each other on it, so each test takes its own."""
    monkeypatch.setattr(
        compact_tool, "_RUN_LOCK_KEY", f"ops_load_lineage_compact_test_{uuid.uuid4()}"
    )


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
            # one second apart, in seeding order, as loads arrive
            [(i, c, d, past + timedelta(seconds=n)) for n, (i, c, d) in enumerate(rows)],
        )
    conn.commit()


def _log_kinds(log):
    return [json.loads(x)["kind"] for x in log.read_text().splitlines()]


def _compact_ids(conn):
    with conn.cursor() as cur:
        cur.execute("SELECT load_id FROM ohlcv_load WHERE lineage_file_ids IS NOT NULL")
        ids = {r[0] for r in cur.fetchall()}
    conn.commit()
    return ids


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
    # a load the new writer stored compact before the first run: the cutoff stops at it, so it
    # is neither a candidate nor in any range's proof nor in the coverage count
    written = uuid.uuid4()
    writer_at = datetime.now(UTC) - timedelta(minutes=30)
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO ohlcv_load (load_id, caller, detail, loaded_at, lineage_file_ids) "
            "VALUES (%s, 'massive-1d-load', %s, %s, ARRAY[999])",
            (written, contract.compact_detail(_old_detail())[0], writer_at),
        )
    conn.commit()
    log = tmp_path / "proof.jsonl"
    assert compact_tool.apply(conn, log, size=2) == 0
    header = json.loads(log.read_text().splitlines()[0])
    assert datetime.fromisoformat(header["cutoff"]) == writer_at
    kinds = _log_kinds(log)
    assert kinds[0] == "header" and kinds[1:] == ["planned", "committed"] * (len(kinds) // 2)
    with conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM ohlcv_load_file")
        assert cur.fetchone()[0] == 3  # each file once
        cur.execute("SELECT load_id, detail, lineage_file_ids FROM ohlcv_load")
        state = {r[0]: r[1:] for r in cur.fetchall()}
    conn.commit()
    for load_id, _, _old in rows[:2]:
        assert state[load_id][1] is not None and '"files"' not in state[load_id][0]
    assert state[rows[2][0]] == (rows[2][2], None)  # not reconstructible: kept whole
    assert state[rows[3][0]] == (rows[3][2], None)
    assert compact_tool.verify(conn, log) == 0
    # a rerun on the same log resumes after the last range and finds nothing left to do
    size = len(log.read_text())
    assert compact_tool.apply(conn, log, size=2) == 0
    assert len(log.read_text()) == size
    assert compact_tool.verify(conn, log) == 0
    # a new log once rows are compacted: refused (its cutoff would not be the one they were
    # proved under) unless the operator names the cutoff
    with pytest.raises(SystemExit, match="backfill-compacted rows exist"):
        compact_tool.apply(conn, tmp_path / "lost.jsonl", size=2)
    assert not (tmp_path / "lost.jsonl").read_text()
    assert compact_tool.apply(conn, tmp_path / "named.jsonl", size=2, cutoff=writer_at) == 0
    with pytest.raises(SystemExit, match="names another"):
        compact_tool.apply(conn, log, size=2, cutoff=writer_at - timedelta(seconds=1))
    # tamper one compact row: the proof log catches it
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE ohlcv_load SET detail = replace(detail, 'LNC', 'XXX') WHERE load_id = %s",
            (rows[0][0],),
        )
    conn.commit()
    assert compact_tool.verify(conn, log) == 1


def _three_compactable(conn):
    rows = [(uuid.uuid4(), "massive-1d-load", _old_detail(suffix=f"; {i}")) for i in range(3)]
    rows.sort(key=lambda r: str(r[0]))
    _seed(conn, rows)
    return rows


@pytest.mark.live_db
@pytest.mark.requires_db
def test_a_batch_committed_but_unlogged_is_still_proved_and_resumed(conn, tmp_path, monkeypatch):
    """A crash after the commit and before the `committed` line: the planned line, written and
    fsynced before the commit, still proves the rows, and the coverage check counts them."""
    rows = _three_compactable(conn)
    log = tmp_path / "proof.jsonl"
    real = compact_tool._write

    def crash_on_committed(out, line):
        if line["kind"] == "committed":
            raise KeyboardInterrupt("killed between the commit and the log line")
        real(out, line)

    monkeypatch.setattr(compact_tool, "_write", crash_on_committed)
    with pytest.raises(KeyboardInterrupt):
        compact_tool.apply(conn, log, size=2)
    monkeypatch.setattr(compact_tool, "_write", real)
    assert _log_kinds(log) == ["header", "planned"]
    assert _compact_ids(conn) == {r[0] for r in rows[:2]}  # the batch did commit
    assert compact_tool.verify(conn, log) == 0
    # without the planned line the coverage check refuses the log: 2 compacted, 0 proved
    lines = log.read_text().splitlines()
    unlogged = tmp_path / "unlogged.jsonl"
    unlogged.write_text(lines[0] + "\n")
    assert compact_tool.verify(conn, unlogged) == 1
    # the resume starts after the found-compacted range and finishes the rest
    assert compact_tool.apply(conn, log, size=2) == 0
    assert _log_kinds(log) == ["header", "planned", "planned", "committed"]
    assert _compact_ids(conn) == {r[0] for r in rows}
    assert compact_tool.verify(conn, log) == 0


@pytest.mark.live_db
@pytest.mark.requires_db
def test_a_batch_that_rolled_back_is_not_a_failure_and_is_redone(conn, tmp_path, monkeypatch):
    rows = _three_compactable(conn)
    log = tmp_path / "proof.jsonl"
    real = compact_tool.compact_load_lineage

    def fail(cur, batch):
        raise RuntimeError("does not reconstruct")

    monkeypatch.setattr(compact_tool, "compact_load_lineage", fail)
    with pytest.raises(RuntimeError):
        compact_tool.apply(conn, log, size=2)
    monkeypatch.setattr(compact_tool, "compact_load_lineage", real)
    assert _log_kinds(log) == ["header", "planned"] and _compact_ids(conn) == set()
    assert compact_tool.verify(conn, log) == 0  # rolled back, not a mismatch
    # the resume marks it rolled back and redoes the same range; the redo alone is proved
    assert compact_tool.apply(conn, log, size=2) == 0
    kinds = _log_kinds(log)
    assert kinds == ["header", "planned", "rolled_back"] + ["planned", "committed"] * 2
    assert _compact_ids(conn) == {r[0] for r in rows}
    assert compact_tool.verify(conn, log) == 0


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


@pytest.mark.live_db
@pytest.mark.requires_db
def test_verify_refuses_ranges_that_overlap(conn, tmp_path, capsys):
    _three_compactable(conn)
    log = tmp_path / "proof.jsonl"
    assert compact_tool.apply(conn, log, size=2) == 0
    lines = log.read_text().splitlines()
    second = json.loads(lines[3])
    assert second["kind"] == "planned"
    second["first"] = json.loads(lines[1])["last"]  # starts where the first range ended
    lines[3] = json.dumps(second)
    log.write_text("\n".join(lines) + "\n")
    assert compact_tool.verify(conn, log) == 1
    assert "OVERLAP" in capsys.readouterr().err


@pytest.mark.live_db
@pytest.mark.requires_db
def test_a_second_apply_cannot_start_while_one_holds_the_run_lock(conn, tmp_path):
    import psycopg

    _three_compactable(conn)
    with psycopg.connect(_DSN, connect_timeout=3, autocommit=True) as other:
        other.execute(compact_tool._TRY_LOCK_SQL, (compact_tool._RUN_LOCK_KEY,))
        with pytest.raises(SystemExit, match="holds the run lock"):
            compact_tool.apply(conn, tmp_path / "proof.jsonl", size=2)
        other.execute(compact_tool._UNLOCK_SQL, (compact_tool._RUN_LOCK_KEY,))
    assert not (tmp_path / "proof.jsonl").exists()
    assert compact_tool.apply(conn, tmp_path / "proof.jsonl", size=2) == 0
    # the run released its lock: another session can take it
    with psycopg.connect(_DSN, connect_timeout=3, autocommit=True) as other:
        taken = other.execute(compact_tool._TRY_LOCK_SQL, (compact_tool._RUN_LOCK_KEY,))
        assert taken.fetchone()[0]


def test_the_default_log_lives_under_the_repo_root_not_the_cwd():
    root = Path(compact_tool.__file__).resolve().parents[3]
    assert compact_tool.DEFAULT_LOG == root / "logs" / "ops_load_lineage_compact.jsonl"
    assert (root / "scripts" / "ops" / "bars").is_dir()


# --- the writer, end to end on temp shadow tables ----------------------------------------------

# the shadow copies ohlcv_load's shape; before migration 652 it lacks lineage_file_ids, after
# 652 LIKE copies it, so the fixture adds it only when missing
_WRITER_SHADOW = (
    "CREATE TEMP TABLE ohlcv_load (LIKE {source} INCLUDING DEFAULTS INCLUDING CONSTRAINTS)",
    "ALTER TABLE pg_temp.ohlcv_load ADD COLUMN IF NOT EXISTS lineage_file_ids integer[]",
    _SHADOW[1],
)
# post-652 shape, simulated: a temp copy of ohlcv_load that already has the column
_POST_652 = (
    "CREATE TEMP TABLE ohlcv_load_652 (LIKE public.ohlcv_load INCLUDING DEFAULTS INCLUDING "
    "CONSTRAINTS)",
    "ALTER TABLE pg_temp.ohlcv_load_652 ADD COLUMN IF NOT EXISTS lineage_file_ids integer[]",
)
_JOINED_SQL = (
    "SELECT l.load_id, l.detail, l.lineage_file_ids, "
    "array_agg(ARRAY[f.file_date, f.etag, f.sha256, f.last_modified] ORDER BY u.ord) "
    "FROM ohlcv_load l CROSS JOIN LATERAL unnest(l.lineage_file_ids) WITH ORDINALITY AS u(id, ord) "
    "JOIN ohlcv_load_file f ON f.file_id = u.id GROUP BY l.load_id, l.detail, l.lineage_file_ids"
)


@pytest.fixture(params=["live_shape", "post_652"])
def writer_conn(request):
    psycopg = pytest.importorskip("psycopg")
    try:
        connection = psycopg.connect(_DSN, connect_timeout=3)
    except Exception:
        pytest.skip("local PostgreSQL not reachable")
    with connection.cursor() as cur:
        source = "public.ohlcv_load"
        if request.param == "post_652":
            for statement in _POST_652:
                cur.execute(statement)
            source = "pg_temp.ohlcv_load_652"
        for statement in _WRITER_SHADOW:
            cur.execute(statement.format(source=source))
    connection.commit()
    try:
        yield connection
    finally:
        connection.close()


def _lineage(files):
    return {"definition_epoch_ids": ["None"], "files": files, "n_untraded_rows_all_files": 0}


def _joined(conn):
    with conn.cursor() as cur:
        cur.execute(_JOINED_SQL)
        rows = cur.fetchall()
        cur.execute("SELECT file_id, file_date, etag, sha256, last_modified FROM ohlcv_load_file")
        by_id = {r[0]: list(r[1:]) for r in cur.fetchall()}
    conn.rollback()
    return rows, by_id


def _assert_reconstructs_the_old_note(conn, lineage_of, suffix_of=lambda load_id: ""):
    """Each load row's ids name its files in order, and its note plus the join is what the old
    writer stored: the full lineage's note (same horizon) plus the later notes."""
    rows, by_id = _joined(conn)
    assert rows
    for load_id, detail, ids, files in rows:
        lineage = lineage_of(load_id)
        assert [by_id[i] for i in ids] == lineage["files"] == files
        note = json.loads(detail.removeprefix("lineage: ").split("; ")[0])
        assert "files" not in note
        horizon = None if note["horizon"] is None else datetime.fromisoformat(note["horizon"])
        old = contract._lineage_note(lineage, horizon) + suffix_of(load_id)
        assert contract.reconstruct_detail(detail, files) == old
    return rows


@pytest.mark.live_db
@pytest.mark.requires_db
def test_the_row_writer_stores_the_files_once_in_order_and_the_old_note_reconstructs(
    writer_conn, monkeypatch
):
    from services.ohlcv_raw_writer import RawDelta
    from tests.unit.services.test_ohlcv_ingress_contract import _RAW_PARAMS, _raw

    def delta(rows):
        r = rows[0]
        return RawDelta(r.symbol, r.timeframe, r.vendor, r.kind, 0, len(rows), 0, 0)

    monkeypatch.setattr(contract, "preview_series", lambda conn, rows, answered_at: delta(rows))
    monkeypatch.setattr(contract, "write_raw", lambda conn, rows, **kw: (delta(list(rows)),))
    monkeypatch.setattr(
        contract, "_select", lambda conn, spans, offered, params, horizon: (0, 0, 0, 0, 0)
    )
    # files out of sorted order, and one named twice: the ids keep the loader's order
    files = [FILES[0], FILES[1], FILES[0]]
    lineage = _lineage(files)
    result = contract.apply_raw_contract(
        writer_conn,
        [_raw(0, symbol="AAPL"), _raw(1, symbol="AAPL"), _raw(0, symbol="MSFT")],
        caller="massive-5m-load",
        request_id=uuid.uuid4(),
        answered_at=datetime.now(UTC),
        params=_RAW_PARAMS,
        lineage=lineage,
    )
    writer_conn.commit()
    assert result.n_new == 3
    rows = _assert_reconstructs_the_old_note(writer_conn, lambda _: lineage)
    assert len(rows) == 2 and len(_joined(writer_conn)[1]) == 2  # two loads, each file once


@pytest.mark.live_db
@pytest.mark.requires_db
def test_the_batch_writer_stores_each_symbols_files_in_order_and_the_old_note_reconstructs(
    writer_conn, monkeypatch
):
    from services.ohlcv_raw_writer import CLS_NEW, CLS_SUPERSEDED
    from tests.unit.services.test_ohlcv_raw_bulk import (
        _ContractParams,
        _patch_writer,
        _two_series,
    )

    # rows in batch order are AAA, AAA, BBB; BBB's one offer is superseded, a later note
    _patch_writer(monkeypatch, [CLS_NEW, CLS_NEW, CLS_SUPERSEDED])
    monkeypatch.setattr(contract, "lock_selections", lambda cur, symbols, timeframe: None)
    monkeypatch.setattr(contract, "vendor_is_ranked", lambda cur, timeframe, vendor: True)
    other = ["2006-12-27", "7d96", "17" * 32, "2026-03-30T17:39:25.132Z"]
    lineage = {"AAA": _lineage([FILES[1], FILES[0]]), "BBB": _lineage([other, FILES[1]])}
    result = contract.apply_raw_contract_batch(
        writer_conn,
        _two_series(),
        caller="massive-5m-load",
        params=_ContractParams(),
        lineage_by_symbol=lineage,
    )
    writer_conn.commit()
    assert result.n_superseded == 1
    with writer_conn.cursor() as cur:
        cur.execute("SELECT load_id, symbol FROM ohlcv_load")
        symbol_of = dict(cur.fetchall())
    writer_conn.rollback()
    rows = _assert_reconstructs_the_old_note(
        writer_conn,
        lambda load_id: lineage[symbol_of[load_id]],
        lambda load_id: (
            "; 1 offers older than the stored answer superseded"
            if symbol_of[load_id] == "BBB"
            else ""
        ),
    )
    assert len(rows) == 2 and len(_joined(writer_conn)[1]) == 3
