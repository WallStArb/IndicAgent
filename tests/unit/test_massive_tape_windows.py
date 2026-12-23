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
        _row("ZZ", at(15, 15)),
        _row("ZZ", at(15, 16)),  # the upper edge is open
        _row("A", at(20, 13)),  # before the close window
        _row("A", at(20, 14)),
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


QUOTE_HEADER = (
    "ticker,ask_exchange,ask_price,ask_size,bid_exchange,bid_price,bid_size,conditions,indicators,"
    "participant_timestamp,sequence_number,sip_timestamp,tape,trf_timestamp"
)


def _quote(ticker, hour, minute):
    ns = int(OPEN.replace(hour=hour, minute=minute).timestamp()) * 10**9
    return f'{ticker},8,10.1,1,8,10.0,1,"1,81","2,3",{ns},1,{ns},1,0'


def _filter_quotes(tmp_path, rows):
    _write(tmp_path / "day.csv.gz", rows, header=QUOTE_HEADER)
    out = tmp_path / "out.csv.gz"
    return w.filter_day(tmp_path / "day.csv.gz", out, w.windows_ns(OPEN, CLOSE), w.QUOTES), out


def test_quotes_keep_the_windows_and_the_quote_in_force_at_each_start(tmp_path):
    rows = [
        _quote("A", 9, 0),  # replaced by the next one
        _quote("A", 14, 0),  # in force at the open
        _quote("A", 14, 30),
        _quote("A", 15, 30),
        _quote("A", 20, 0),  # in force at the close window
        _quote("A", 21, 0),
        _quote("A", 22, 0),
        _quote("B", 10, 0),  # quoted only before the open
        _quote("C", 17, 0),  # quoted only between the windows
        _quote("D", 14, 30),  # nothing between: the open row is not repeated
        _quote("D", 21, 0),
        _quote("E", 8, 0),  # the last name is flushed at the end
    ]
    counts, out = _filter_quotes(tmp_path, rows)
    assert counts == {"open_rows": 2, "close_rows": 2, "carry_rows": 5, "names": 5}
    with gzip.open(out, "rt") as fh:
        kept = fh.read().splitlines()
    assert kept == [QUOTE_HEADER] + [rows[i] for i in (1, 2, 4, 5, 7, 8, 9, 10, 11)]


@pytest.mark.parametrize(
    "later", [[("B", 14, 30), ("A", 21, 0)], [("A", 14, 29)]], ids=["name_again", "time_back"]
)
def test_quotes_out_of_order_leave_no_output(tmp_path, later):
    rows = [_quote("A", 14, 30), _quote("A", 21, 0)] if len(later) == 2 else [_quote("A", 21, 0)]
    rows += [_quote(*row) for row in later]
    with pytest.raises((RuntimeError, subprocess.CalledProcessError)):
        _filter_quotes(tmp_path, rows)
    assert [p.name for p in tmp_path.iterdir()] == ["day.csv.gz"]


@pytest.mark.parametrize("family, name", [(w.QUOTES, "tapes_windows"), (w.FAMILY, "quotes")])
def test_a_directory_of_one_family_refuses_the_other(tmp_path, family, name, capsys):
    (tmp_path / "data/massive/tapes").mkdir(parents=True)
    (tmp_path / "data/massive/tapes/manifest.jsonl").write_text("")
    other = w.FAMILY if family == w.QUOTES else w.QUOTES
    (tmp_path / "data/massive" / name).mkdir()
    (tmp_path / "data/massive" / name / "manifest.jsonl").write_text(f'{{"family": "{other}"}}\n')
    argv = ["--data-root", str(tmp_path), "--days", "2025-12-22", "--family", family]
    with pytest.raises(SystemExit):
        w.main([*argv, "--out-name", name])
    assert "another family" in capsys.readouterr().err


@pytest.mark.parametrize("name", ["tapes", "a/b", "..", "."])
def test_out_name_cannot_point_at_the_full_tapes_or_outside(tmp_path, name, capsys):
    (tmp_path / "data/massive/tapes").mkdir(parents=True)
    (tmp_path / "data/massive/tapes/manifest.jsonl").write_text("")
    with pytest.raises(SystemExit):
        w.main(["--data-root", str(tmp_path), "--days", "2025-12-22", "--out-name", name])
    assert "--out-name" in capsys.readouterr().err
