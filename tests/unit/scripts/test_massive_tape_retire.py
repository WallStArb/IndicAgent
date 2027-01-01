"""A full-day tape file goes only when its checked extract is on disk."""

import gzip
import json
from datetime import date

import pytest

from scripts.infrastructure.massive import massive_download as md
from scripts.infrastructure.massive import massive_quote_spread_extract as quotes
from scripts.infrastructure.massive import massive_tape_integrity as integrity
from scripts.infrastructure.massive import massive_tape_retire as retire
from scripts.infrastructure.massive import massive_tape_slice as tape
from scripts.infrastructure.massive import massive_tape_windows as windows
from src.intelligence.bars.sessions import nyse_sessions

DAY = date(2025, 12, 24)  # an early close
HEAD = "ticker,conditions,correction,exchange,id,participant_timestamp,price,sequence_number,sip_timestamp,size,tape,trf_id,trf_timestamp"
KEY = tape.tape_key("trades_v1", DAY)


@pytest.fixture
def massive(tmp_path):
    a, b, c, d = windows.windows_ns(*nyse_sessions(DAY, DAY)[DAY])
    at = [a - 1, a, b - 1, b, c - 1, c, d - 1, d]
    rows = [
        f'{name},"12,37",0,4,{i},1,5.{i}00,9,{t},1.50,1,,0'
        for name in ("A", "NA")
        for i, t in enumerate(at)
    ]
    root = tmp_path / "data/massive"
    source = root / "tapes" / KEY.removeprefix("us_stocks_sip/")
    source.parent.mkdir(parents=True)
    source.write_bytes(gzip.compress("\n".join([HEAD, *rows, ""]).encode()))
    record = {"key": KEY, "day": str(DAY), "family": "trades_v1", "size": source.stat().st_size,
              "etag": "e", "last_modified": "m", "sha256": md.sha256_file(source),
              "status": "downloaded"}  # fmt: skip
    (root / "tapes/manifest.jsonl").write_text(json.dumps(record) + "\n")
    return root


def _source(massive):
    return massive / "tapes" / KEY.removeprefix("us_stocks_sip/")


def _extract(massive):
    return massive / retire.WINDOWS_DIR / KEY.removeprefix("us_stocks_sip/")


def _integrity(massive):
    root = str(massive.parent.parent)
    return integrity.main(
        ["--data-root", root, "--since", str(DAY), "--through", str(DAY), "--hash"]
    )


def test_cut_check_delete_and_the_session_stays_covered(massive):
    retire.cut(massive, DAY)
    kept = gzip.decompress(_extract(massive).read_bytes()).decode().splitlines()
    assert len(kept) == 1 + 2 * 4
    assert retire.delete(massive, 1) == 1 and _source(massive).exists()  # not checked yet
    retire.check(massive, DAY)
    assert retire.delete(massive, 2) == 1 and _source(massive).exists()  # not the count expected
    assert retire.delete(massive, 1) == 0 and not _source(massive).exists()
    assert _integrity(massive) == 0
    assert retire.standing(massive) == ([], {})


@pytest.mark.parametrize("damage", ["row", "drop"])
def test_an_extract_that_is_not_the_full_files_windows_fails_the_check(massive, damage):
    retire.cut(massive, DAY)
    out = _extract(massive)
    text = gzip.decompress(out.read_bytes()).decode()
    text = text.replace("1.50", "1.5", 1) if damage == "row" else text[: text.rindex("NA,")]
    out.write_bytes(gzip.compress(text.encode()))
    with pytest.raises(RuntimeError, match="not the extract"):
        retire.check(massive, DAY)
    assert retire.delete(massive, 1) == 1 and _source(massive).exists()


def test_an_extract_changed_after_its_check_keeps_the_full_file(massive):
    retire.cut(massive, DAY)
    retire.check(massive, DAY)
    _extract(massive).write_bytes(b"x")
    assert retire.delete(massive, 1) == 1 and _source(massive).exists()
    assert "not the one checked" in retire.standing(massive)[1][KEY]


def test_a_stop_between_the_record_and_the_removal_is_reported_and_finished(massive, monkeypatch):
    retire.cut(massive, DAY)
    retire.check(massive, DAY)

    def stop(self):
        raise KeyboardInterrupt

    with monkeypatch.context() as patch, pytest.raises(KeyboardInterrupt):
        patch.setattr(type(_source(massive)), "unlink", stop)
        retire.delete(massive, 1)
    assert _integrity(massive) == 1  # the file left behind is unrecorded
    assert retire.delete(massive, 1) == 0 and not _source(massive).exists()


def test_a_damaged_source_is_not_cut(massive):
    _source(massive).write_bytes(b"other")
    with pytest.raises(RuntimeError, match="not the file recorded"):
        retire.cut(massive, DAY)


def test_a_quote_day_needs_its_own_checked_extract(massive):
    key = quotes._key(DAY)
    source = massive / "tapes" / key.removeprefix("us_stocks_sip/")
    source.parent.mkdir(parents=True)
    source.write_bytes(b"quotes")
    record = {"key": key, "fam": "quotes_v1", "size": 6, "sha256": md.sha256_file(source)}
    (massive / "tapes/manifest.jsonl").write_text(json.dumps(record) + "\n")
    assert retire.standing(massive)[1] == {key: "no passed check of this file"}
    extract = massive / "tape_extracts/quote_spread" / f"q_{DAY}.npz"
    extract.parent.mkdir(parents=True)
    extract.write_bytes(b"npz")
    line = quotes.check_record(key, record["sha256"], md.sha256_file(extract), 1)
    (massive / quotes.CHECKS).write_text(json.dumps(line) + "\n")
    assert [r["key"] for r in retire.standing(massive)[0]] == [key]
