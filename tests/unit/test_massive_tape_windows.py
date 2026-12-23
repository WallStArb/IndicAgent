import gzip
import subprocess
from datetime import UTC, datetime

import pytest

from scripts.infrastructure.massive import massive_tape_windows as w

HEADER = (
    "ticker,conditions,correction,exchange,id,participant_timestamp,price,sequence_number,"
    "sip_timestamp,size,tape,trf_id,trf_timestamp"
)
OPEN = datetime(2025, 12, 22, 14, 30, tzinfo=UTC)
CLOSE = datetime(2025, 12, 22, 21, 0, tzinfo=UTC)


def _row(ticker, at):
    ns = int(at.timestamp()) * 10**9
    return f'{ticker},"12,37",0,11,1,{ns},10.0,1,{ns},100,1,0,0'


def _write(path, rows, header=HEADER):
    with gzip.open(path, "wt") as fh:
        fh.write("\n".join([header, *rows]) + "\n")


def test_windows_keep_open_and_close_rows_of_every_name(tmp_path):
    at = lambda h, m: OPEN.replace(hour=h, minute=m)  # noqa: E731
    rows = [
        _row("A", at(14, 28)),  # before the open window
        _row("A", at(14, 29)),
        _row("ZZ", at(14, 44)),
        _row("ZZ", at(14, 45)),  # the upper edge is open
        _row("A", at(18, 0)),
        _row("A", at(20, 59)),
        _row("ZZ", at(21, 14)),
        _row("ZZ", at(21, 15)),
    ]
    _write(tmp_path / "day.csv.gz", rows)
    out = tmp_path / "out.csv.gz"
    counts = w.filter_day(tmp_path / "day.csv.gz", out, w.windows_ns(OPEN, CLOSE))
    assert counts == {"open_rows": 2, "close_rows": 2, "names": 2}
    with gzip.open(out, "rt") as fh:
        kept = fh.read().splitlines()
    assert kept == [HEADER, rows[1], rows[2], rows[5], rows[6]]
    assert sorted(p.name for p in tmp_path.iterdir()) == ["day.csv.gz", "out.csv.gz"]


@pytest.mark.parametrize("kind", ["truncated", "columns", "empty_window"])
def test_a_source_that_cannot_be_verified_leaves_no_output(tmp_path, kind):
    source = tmp_path / "day.csv.gz"
    rows = [_row("A", OPEN), _row("A", CLOSE)]
    if kind == "columns":
        _write(source, rows, header="ticker,sip_timestamp,price")
    elif kind == "empty_window":
        _write(source, rows[:1])
    else:
        _write(source, rows * 2000)
        source.write_bytes(source.read_bytes()[:-20])
    with pytest.raises((RuntimeError, subprocess.CalledProcessError)):
        w.filter_day(source, tmp_path / "out.csv.gz", w.windows_ns(OPEN, CLOSE))
    assert [p.name for p in tmp_path.iterdir()] == ["day.csv.gz"]


def _item(size):
    key = w.tape.tape_key("trades_v1", OPEN.date())
    return w.tape.TapeFile(key, OPEN.date(), "trades_v1", size, "etag1", "x")


def _staged(root, rows):
    source = root / "staging" / f"{OPEN.date()}.etag1.csv.gz"
    source.parent.mkdir(parents=True)
    _write(source, rows)
    return source


def test_capture_removes_the_source_only_after_the_capture_is_recorded(tmp_path):
    source = _staged(tmp_path, [_row("A", OPEN), _row("A", CLOSE)])
    edges = w.windows_ns(OPEN, CLOSE)
    assert w.capture_day(None, _item(source.stat().st_size), edges, 0, tmp_path)
    assert not source.exists()
    held = w.held_keys(tmp_path / "no-tapes", tmp_path)
    assert held == {_item(0).key}
    assert w.other_windows(tmp_path, {OPEN.date(): (OPEN, CLOSE)}) == []
    later = CLOSE.replace(hour=22)
    assert w.other_windows(tmp_path, {OPEN.date(): (OPEN, later)}) == ["2025-12-22"]
    (tmp_path / "trades_v1/2025/12/2025-12-22.csv.gz").write_bytes(b"short")
    assert w.held_keys(tmp_path / "no-tapes", tmp_path) == set()


def test_a_failed_capture_keeps_a_sound_source_and_drops_a_damaged_one(tmp_path):
    source = _staged(tmp_path, [_row("A", OPEN)])  # sound, but no close rows
    edges = w.windows_ns(OPEN, CLOSE)
    with pytest.raises(RuntimeError):
        w.capture_day(None, _item(source.stat().st_size), edges, 0, tmp_path)
    assert source.exists() and not (tmp_path / "manifest.jsonl").exists()
    source.write_bytes(source.read_bytes()[:-20])
    with pytest.raises((RuntimeError, subprocess.CalledProcessError)):
        w.capture_day(None, _item(source.stat().st_size), edges, 0, tmp_path)
    assert not source.exists()


@pytest.mark.parametrize("name", ["tapes", "a/b", "..", "."])
def test_out_name_cannot_point_at_the_full_tapes_or_outside(tmp_path, name, capsys):
    (tmp_path / "data/massive/tapes").mkdir(parents=True)
    (tmp_path / "data/massive/tapes/manifest.jsonl").write_text("")
    with pytest.raises(SystemExit):
        w.main(["--data-root", str(tmp_path), "--days", "2025-12-22", "--out-name", name])
    assert "--out-name" in capsys.readouterr().err
