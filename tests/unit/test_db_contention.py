"""The heavy-slot database probe (todo 706): the foreign-backend bound, its threshold edges, the
refusal text, and the job's own database sockets read from a fake /proc."""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.ops import db_contention as probe

_T0 = "2026-11-29T20:00:00Z"


def _row(pid: int, state: str = "active", start: str = _T0, **kw):
    row = {
        "pid": pid,
        "backend_start": start,
        "state": state,
        "usename": "postgres",
        "application_name": "",
        "client_addr": "172.18.0.1",
        "client_port": 51000 + pid,
        "session_s": 7200.4,
        "query": "SELECT l.symbol FROM canonical_bar_lineage l",
    }
    return {**row, **kw}


_PARAMS = probe.Params(min_session_age_s=600.0, window_s=10, busy_share=0.8, max_foreign=0)


def _samples(active_in: dict[int, int], n: int = 10, start: str = _T0):
    """n samples; backend pid is active in the first active_in[pid] of them, idle after."""
    return [
        [_row(pid, "active" if i < k else "idle", start) for pid, k in active_in.items()]
        for i in range(n)
    ]


@pytest.mark.parametrize(("active", "busy"), [(10, True), (8, True), (7, False), (0, False)])
def test_a_backend_is_busy_at_the_share_edge(active, busy):
    found = probe.busy_backends(probe.candidates(_samples({4242: active})), 0.8)
    assert [b.row["pid"] for b in found] == ([4242] if busy else [])


def test_a_chunked_reader_counts_and_an_idle_pool_does_not():
    """The 2026-11-29 replay: many short reads keep a backend active in nearly every sample, with
    a fresh query each time; an idle pool or a LISTEN connection is never active."""
    samples = [
        [
            _row(1, query=f"SELECT ... chunk {i}"),
            _row(2, state="idle"),
            _row(3, state="idle in transaction"),
        ]
        for i in range(10)
    ]
    found = probe.candidates(samples)
    assert [(b.row["pid"], b.active, b.samples) for b in found] == [(1, 10, 10)]
    assert found[0].row["query"] == "SELECT ... chunk 9"  # the last active sample is shown


def test_a_reused_pid_is_a_new_backend():
    samples = [[_row(7, start="2026-11-29T20:00:00Z")] for _ in range(5)] + [
        [_row(7, start="2026-11-29T21:00:00Z")] for _ in range(5)
    ]
    found = probe.candidates(samples)
    assert [(b.row["backend_start"], b.active) for b in found] == [
        ("2026-11-29T20:00:00Z", 5),
        ("2026-11-29T21:00:00Z", 5),
    ]
    assert probe.busy_backends(found, 0.8) == []


def test_no_samples_find_nothing():
    assert probe.candidates([]) == []


@pytest.mark.parametrize(
    ("busy", "own", "max_foreign", "floor", "over"),
    [
        (0, 0, 0, 0, False),
        (1, 0, 0, 1, True),  # a launch: no job yet, any busy backend is foreign
        (2, 2, 0, 0, False),  # the job's own two busy readers are not foreign
        (3, 2, 0, 1, True),
        (1, 5, 0, 0, False),  # idle own sockets never make the floor negative
        (2, 0, 2, 2, False),  # at the allowed count passes
        (3, 0, 2, 3, True),  # one over refuses
    ],
)
def test_the_foreign_floor_and_its_threshold_edges(busy, own, max_foreign, floor, over):
    verdict = probe.Verdict(busy, own, max_foreign)
    assert verdict.foreign_floor == floor
    assert verdict.over is over


def test_the_report_gives_the_window_and_every_candidates_share():
    found = [
        probe.Busy(_row(4242, query='SELECT l.symbol,\n   (l."timestamp")  FROM x l'), 9, 10),
        probe.Busy(_row(77, application_name="lock:bar_derivation:5m", query="x" * 200), 2, 10),
    ]
    lines = probe.report(probe.Verdict(1, 0, 0), found, _PARAMS).splitlines()
    assert lines[0] == (
        "1 client backends busy (active in 80% of 10 1 s samples, session over 600s), the job "
        "holds 0 database sockets: at least 1 foreign, allowed 0; 2 active in any sample"
    )
    assert lines[1] == (
        "pid 4242 (postgres, 172.18.0.1:55242) active 9/10 (90%, busy), session 7200s: "
        'SELECT l.symbol, (l."timestamp") FROM x l'
    )
    assert lines[2].startswith("pid 77 (postgres, lock:bar_derivation:5m) active 2/10 (20%, below)")
    assert lines[2].endswith("x" * probe.QUERY_HEAD)


def test_params_refuse_a_missing_key():
    apr = {k: "1" for k in probe.APR_KEYS[1:]}
    with pytest.raises(LookupError, match="min_session_age_s"):
        probe.Params.from_apr(apr)
    full = dict(zip(probe.APR_KEYS, ("600", "10", "0.8", "0"), strict=True))
    assert probe.Params.from_apr(full) == _PARAMS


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


@pytest.mark.parametrize(("active", "code"), [(0, 0), (10, 1)])
def test_main_exits_by_the_verdict_and_prints_only_a_refusal(monkeypatch, capsys, active, code):
    async def read(_dsn):
        return _PARAMS, _samples({4242: active})

    monkeypatch.setattr(probe, "_read", read)
    assert probe.main([]) == code
    out = capsys.readouterr().out  # printed on every run: a clear one is evidence too
    assert out.startswith(f"{code} client backends busy")
    assert ("pid 4242" in out) is bool(code)
