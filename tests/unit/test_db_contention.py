"""The heavy-slot database probe (todo 706): the foreign-backend bound, its threshold edges, the
refusal text, and the job's own database sockets read from a fake /proc."""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.ops import db_contention as probe


def _row(pid: int, query: str = "SELECT l.symbol FROM canonical_bar_lineage l", **kw):
    row = {
        "pid": pid,
        "usename": "postgres",
        "application_name": "",
        "client_addr": "172.18.0.1",
        "client_port": 51000 + pid,
        "age_s": 7200.4,
        "query": query,
    }
    return {**row, **kw}


@pytest.mark.parametrize(
    ("long_active", "own", "max_foreign", "floor", "over"),
    [
        (0, 0, 0, 0, False),
        (1, 0, 0, 1, True),  # a launch: no job yet, any long backend is foreign
        (2, 2, 0, 0, False),  # the job's own two long reads are not foreign
        (3, 2, 0, 1, True),
        (1, 5, 0, 0, False),  # idle own sockets never make the floor negative
        (2, 0, 2, 2, False),  # at the allowed count passes
        (3, 0, 2, 3, True),  # one over refuses
    ],
)
def test_the_foreign_floor_and_its_threshold_edges(long_active, own, max_foreign, floor, over):
    verdict = probe.Verdict(long_active, own, max_foreign)
    assert verdict.foreign_floor == floor
    assert verdict.over is over


def test_the_refusal_names_pid_client_age_and_the_query_head():
    rows = [
        _row(4242, query='SELECT l.symbol,\n   (l."timestamp")  FROM canonical_bar_lineage l'),
        _row(77, application_name="lock:bar_derivation:5m", query="x" * 200),
    ]
    text = probe.report(probe.Verdict(2, 0, 0), rows, 600.0)
    lines = text.splitlines()
    assert lines[0] == (
        "2 client backends active over 600s, the job holds 0 database sockets: "
        "at least 2 foreign, allowed 0"
    )
    assert lines[1] == (
        "pid 4242 (postgres, 172.18.0.1:55242) active 7200s: "
        'SELECT l.symbol, (l."timestamp") FROM canonical_bar_lineage l'
    )
    assert lines[2].startswith("pid 77 (postgres, lock:bar_derivation:5m) active 7200s: ")
    assert lines[2].endswith("x" * probe.QUERY_HEAD)


def _proc(root: Path, pid: int, pgid: int, sockets: dict[str, tuple[int, str]]) -> None:
    """A fake /proc/<pid>: stat with its pgid, fd links to its sockets, and a tcp table whose
    rows are inode -> (remote port, state)."""
    entry = root / str(pid)
    (entry / "fd").mkdir(parents=True)
    (entry / "net").mkdir()
    (entry / "stat").write_text(f"{pid} (python3 -m x) S 1 {pgid} {pgid} 0 -1\n")
    header = "  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode\n"
    rows = [
        f"   {i}: 0100007F:C350 0100007F:{port:04X} {state} 00000000:00000000 00:00000000 00000000  1000        0 {inode}"
        for i, (inode, (port, state)) in enumerate(sockets.items())
    ]
    (entry / "net" / "tcp").write_text(header + "\n".join(rows) + "\n")
    for n, inode in enumerate(sockets):
        (entry / "fd" / str(n)).symlink_to(f"socket:[{inode}]")
    (entry / "fd" / "9").symlink_to("/dev/null")


def test_own_sockets_count_the_groups_established_database_connections(tmp_path: Path):
    _proc(tmp_path, 100, 100, {"11": (5432, "01"), "12": (5432, "01"), "13": (8080, "01")})
    _proc(tmp_path, 101, 100, {"21": (5432, "01"), "22": (5432, "06")})  # 06: TIME_WAIT
    _proc(tmp_path, 200, 200, {"31": (5432, "01")})  # another group: not the job's
    (tmp_path / "self").mkdir()
    assert probe.own_db_sockets(100, 5432, tmp_path) == 3
    assert probe.own_db_sockets(200, 5432, tmp_path) == 1
    assert probe.own_db_sockets(999, 5432, tmp_path) == 0


def test_a_socket_in_the_table_but_not_held_by_the_process_is_not_counted(tmp_path: Path):
    _proc(tmp_path, 100, 100, {"11": (5432, "01")})
    table = tmp_path / "100" / "net" / "tcp"
    table.write_text(
        table.read_text()
        + "   9: 0100007F:C351 0100007F:1538 01 00000000:00000000 00:00000000 00000000  1000        0 99\n"
    )
    assert probe.own_db_sockets(100, 5432, tmp_path) == 1


def test_a_probe_that_cannot_reach_the_database_exits_2(monkeypatch, capsys):
    async def unreachable(_dsn):
        raise OSError("connection refused")

    monkeypatch.setattr(probe, "_read", unreachable)
    assert probe.main([]) == 2
    assert "db_contention cannot judge: OSError: connection refused" in capsys.readouterr().out


@pytest.mark.parametrize(("rows", "code"), [([], 0), ([_row(4242)], 1)])
def test_main_exits_by_the_verdict_and_prints_only_a_refusal(monkeypatch, capsys, rows, code):
    async def read(_dsn):
        return 600.0, 0, rows

    monkeypatch.setattr(probe, "_read", read)
    assert probe.main([]) == code
    out = capsys.readouterr().out
    assert ("pid 4242" in out) is bool(code)
