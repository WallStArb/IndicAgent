import gzip
import hashlib
import json
from datetime import date

import pytest

from scripts.infrastructure.massive import massive_tape_integrity as integrity
from scripts.infrastructure.massive import massive_tape_slice as tape
from scripts.infrastructure.massive import massive_tape_windows as windows
from src.intelligence.bars.sessions import nyse_sessions

DAY = date(2025, 12, 22)
BODY = gzip.compress(b"capture", mtime=0)
BAD = BODY[::-1]  # the recorded size, other content
NARROW = [0, 1, 2, 3]


def _current(day=DAY):
    return list(windows.windows_ns(*nyse_sessions(day, day)[day]))


def _put(root, directory, day=DAY, family="trades_v1", span=None, body=BODY, on_disk=BODY):
    """A manifest line and, unless on_disk is None, its file, in either manifest schema."""
    base = root / "data/massive" / directory
    key = tape.tape_key(family, day)
    record = {"key": key, "day": str(day), "sha256": hashlib.sha256(body).hexdigest()}
    if directory == "tapes":
        record |= {"fam": family, "size": len(body)}
    else:
        record |= {"family": family, "bytes": len(body), "size": 999, "windows_ns": span}
    path = base / key.removeprefix("us_stocks_sip/")
    path.parent.mkdir(parents=True, exist_ok=True)
    with (base / "manifest.jsonl").open("a") as manifest:
        manifest.write(json.dumps(record) + "\n")
    if on_disk is not None:
        path.write_bytes(on_disk)
    return path


def _run(root, *extra, since=DAY, through=DAY):
    (root / "data/massive/tapes").mkdir(parents=True, exist_ok=True)
    (root / "data/massive/tapes/manifest.jsonl").touch()
    return integrity.main(
        ["--data-root", str(root), "--since", str(since), "--through", str(through), *extra]
    )


def test_a_full_day_or_a_current_capture_covers_a_session(tmp_path, capsys):
    _put(tmp_path, "tapes")
    half = date(2025, 12, 24)  # an early close
    _put(tmp_path, "tapes_windows", day=half, span=_current(half))
    _put(tmp_path, "tapes_windows", day=date(2025, 12, 23), span=_current(date(2025, 12, 23)))
    # the 25th is a holiday and is not a gap
    assert _run(tmp_path, through=date(2025, 12, 25)) == 0
    assert "3 sessions: 0 missing" in capsys.readouterr().out


def test_the_day_of_mourning_is_not_a_session(tmp_path):
    for day in (date(2025, 1, 8), date(2025, 1, 10)):
        _put(tmp_path, "tapes", day=day)
    assert _run(tmp_path, since=date(2025, 1, 8), through=date(2025, 1, 10)) == 0


def test_a_narrow_capture_is_listed_until_a_current_one_exists(tmp_path, capsys):
    _put(tmp_path, "tapes_windows", span=NARROW)
    assert _run(tmp_path) == 1
    assert f"tapes_windows_w15 --days): {DAY}" in capsys.readouterr().out
    _put(tmp_path, "tapes_windows_w15", span=_current())
    assert _run(tmp_path) == 0


def test_part_and_staging_files_do_not_count(tmp_path, capsys):
    base = tmp_path / "data/massive/tapes_windows"
    for name in ("trades_v1/2025/12/2025-12-22.csv.gz.part", "staging/2025-12-22.etag.csv.gz"):
        (base / name).parent.mkdir(parents=True, exist_ok=True)
        (base / name).write_bytes(BODY)
    assert _run(tmp_path) == 1
    out = capsys.readouterr().out
    assert f"--days): {DAY}" in out and "UNRECORDED" not in out


def test_a_file_without_a_record_is_reported_and_does_not_count(tmp_path, capsys):
    path = _put(tmp_path, "tapes_windows", span=_current())
    (path.parents[3] / "manifest.jsonl").write_text("")
    assert _run(tmp_path) == 1
    out = capsys.readouterr().out
    assert f"UNRECORDED {path}" in out and "1 missing" in out


def test_a_truncated_capture_is_pulled_again(tmp_path, capsys):
    path = _put(tmp_path, "tapes_windows", span=_current(), on_disk=BODY[:3])
    assert _run(tmp_path) == 1
    out = capsys.readouterr().out
    assert f"DEFECT size {path}" in out and "1 missing" in out and "MOVE ASIDE" not in out


def test_wrong_content_at_the_right_size_is_found_only_by_hashing(tmp_path, capsys):
    path = _put(tmp_path, "tapes_windows", span=_current(), on_disk=BAD)
    assert _run(tmp_path) == 0
    assert _run(tmp_path, "--hash") == 1
    out = capsys.readouterr().out
    assert f"MOVE ASIDE BEFORE PULLING {path}" in out
    written = (tmp_path / "data/massive/tape_sha256.txt").read_text()
    assert written == (
        f"{hashlib.sha256(BODY).hexdigest()}  {path.relative_to(tmp_path / 'data/massive')}\n"
    )


def test_a_lost_full_day_is_restored_not_recaptured(tmp_path, capsys):
    _put(tmp_path, "tapes", on_disk=None)
    _put(tmp_path, "tapes", family="quotes_v1", on_disk=None)
    assert _run(tmp_path) == 1
    out = capsys.readouterr().out
    for family in tape.FAMILIES:
        assert f"--families {family} --apply --days): {DAY}" in out
    assert "0 missing" in out


def test_a_full_day_recorded_from_damaged_bytes_fails_the_hash_run(tmp_path, capsys):
    path = _put(tmp_path, "tapes", body=BAD, on_disk=BAD)
    assert _run(tmp_path) == 0
    assert _run(tmp_path, "--hash") == 1
    assert f"DEFECT gzip {path}" in capsys.readouterr().out


def test_a_defective_quote_capture_is_listed_to_capture_again(tmp_path, capsys):
    _put(tmp_path, "tapes")
    _put(tmp_path, "tapes_windows_quotes", family="quotes_v1", span=_current(), on_disk=None)
    assert _run(tmp_path) == 1
    out = capsys.readouterr().out
    assert f"--family quotes_v1 --out-name tapes_windows_quotes --days): {DAY}" in out


def test_the_last_manifest_line_of_a_key_wins(tmp_path):
    _put(tmp_path, "tapes_windows", span=NARROW, body=b"old", on_disk=None)
    _put(tmp_path, "tapes_windows", span=_current())
    assert _run(tmp_path, "--hash") == 0


@pytest.mark.parametrize("on_disk", [None, BODY[:3]])
def test_both_pull_tools_fetch_a_lost_full_day_again(tmp_path, monkeypatch, on_disk):
    path = _put(tmp_path, "tapes", on_disk=on_disk)
    tapes = tmp_path / "data/massive/tapes"
    monkeypatch.setattr(tape, "TAPES", tapes)
    key = tape.tape_key("trades_v1", DAY)
    assert windows.held_keys(tapes, tmp_path / "none") == set()
    assert tape.recorded_on_disk(tapes / "manifest.jsonl") == set()
    path.write_bytes(BODY)
    assert windows.held_keys(tapes, tmp_path / "none") == {key}
    assert tape.recorded_on_disk(tapes / "manifest.jsonl") == {key}
