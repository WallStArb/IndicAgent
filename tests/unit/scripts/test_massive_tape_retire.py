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
from scripts.infrastructure.massive import massive_trade_summary_extract as summary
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
    bar = summary.day_bar_path(tmp_path, DAY)
    bar.parent.mkdir(parents=True)
    # two names, eight prints of 1.5 shares each, all inside the sixteen hours
    bar.write_bytes(gzip.compress(b"ticker,volume\nA,12.0\nNA,12.0\n"))
    return root


def _summarise(massive):
    root = massive.parent.parent
    summary.extract(root, DAY, 10_000, 200_000, 0.0)
    summary.check(root, DAY, 0.0)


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
    assert (
        retire.delete(massive, "trades_v1", 1) == 1 and _source(massive).exists()
    )  # not checked yet
    retire.check(massive, DAY)
    assert retire.delete(massive, "trades_v1", 1) == 1 and _source(massive).exists()  # no summary
    _summarise(massive)
    assert (
        retire.delete(massive, "trades_v1", 2) == 1 and _source(massive).exists()
    )  # not the count expected
    assert retire.delete(massive, "trades_v1", 1) == 0 and not _source(massive).exists()
    assert _integrity(massive) == 0
    assert retire.standing(massive, "trades_v1") == ([], {})
    for path in summary.files(massive.parent.parent, str(DAY)).values():
        body = path.read_bytes()
        path.write_bytes(b"x" * len(body))
        assert _integrity(massive) == 1
        path.write_bytes(body)
    assert _integrity(massive) == 0


@pytest.mark.parametrize("damage", ["row", "drop"])
def test_an_extract_that_is_not_the_full_files_windows_fails_the_check(massive, damage):
    retire.cut(massive, DAY)
    out = _extract(massive)
    text = gzip.decompress(out.read_bytes()).decode()
    text = text.replace("1.50", "1.5", 1) if damage == "row" else text[: text.rindex("NA,")]
    out.write_bytes(gzip.compress(text.encode()))
    with pytest.raises(RuntimeError, match="not the extract"):
        retire.check(massive, DAY)
    assert retire.delete(massive, "trades_v1", 1) == 1 and _source(massive).exists()


def test_an_extract_changed_after_its_check_keeps_the_full_file(massive):
    retire.cut(massive, DAY)
    retire.check(massive, DAY)
    _summarise(massive)
    _extract(massive).write_bytes(b"x")
    assert retire.delete(massive, "trades_v1", 1) == 1 and _source(massive).exists()
    assert "windows are not held" in retire.standing(massive, "trades_v1")[1][KEY]


@pytest.mark.parametrize("kind", ["t", "a"])
def test_a_summary_changed_after_its_check_keeps_the_full_file(massive, kind):
    retire.cut(massive, DAY)
    retire.check(massive, DAY)
    _summarise(massive)
    summary.files(massive.parent.parent, str(DAY))[kind].write_bytes(b"x")
    assert retire.delete(massive, "trades_v1", 1) == 1 and _source(massive).exists()


def test_a_stop_between_the_record_and_the_removal_is_reported_and_finished(massive, monkeypatch):
    retire.cut(massive, DAY)
    retire.check(massive, DAY)
    _summarise(massive)

    def stop(self):
        raise KeyboardInterrupt

    with monkeypatch.context() as patch, pytest.raises(KeyboardInterrupt):
        patch.setattr(type(_source(massive)), "unlink", stop)
        retire.delete(massive, "trades_v1", 1)
    assert _integrity(massive) == 1  # the file left behind is unrecorded
    assert retire.delete(massive, "trades_v1", 1) == 0 and not _source(massive).exists()


def test_a_damaged_source_is_not_cut(massive):
    _source(massive).write_bytes(b"other")
    with pytest.raises(RuntimeError, match="not the file recorded"):
        retire.cut(massive, DAY)


def _quote_day(massive, names=2, checked=2, signed=True):
    key = quotes._key(DAY)
    source = massive / "tapes" / key.removeprefix("us_stocks_sip/")
    source.parent.mkdir(parents=True)
    source.write_bytes(b"quotes")
    record = {"key": key, "fam": "quotes_v1", "size": 6, "sha256": md.sha256_file(source)}
    with (massive / "tapes/manifest.jsonl").open("a") as manifest:
        manifest.write(json.dumps(record) + "\n")
    extract = massive / "tape_extracts/quote_spread" / f"q_{DAY}.npz"
    extract.parent.mkdir(parents=True)
    extract.write_bytes(b"npz")
    held = {"day": str(DAY), "names": names, "bytes": 3, "sha256": md.sha256_file(extract)}
    (extract.parent / "manifest.jsonl").write_text(json.dumps(held) + "\n")
    if checked is not None:
        line = quotes.check_record(key, record["sha256"], held["sha256"], 1, checked)
        paths = summary.files(massive.parent.parent, str(DAY))
        paths["t"].parent.mkdir(parents=True)
        for path in paths.values():
            path.write_bytes(b"summary")
        sha256 = md.sha256_file(paths["t"])
        trades = quotes.check_record(
            f"{KEY}#summary", md.sha256_file(_source(massive)), sha256, 1, 1
        )
        trades |= {"prints_sha256": sha256, "quotes_sha256": record["sha256"] if signed else None,
                   "recipe": summary.RECIPE, "check_rule": summary.CHECK_RULE, "vendor": {"equal": 1}}  # fmt: skip
        (massive / quotes.CHECKS).write_text(json.dumps(line) + "\n" + json.dumps(trades) + "\n")
    return source, extract


@pytest.mark.parametrize("checked", [None, 0, 1])
def test_a_quote_day_without_a_check_of_every_name_stays(massive, checked):
    source, _ = _quote_day(massive, checked=checked)
    assert retire.delete(massive, "quotes_v1", 1) == 1 and source.exists()


def test_quote_days_go_alone_and_their_extract_is_then_guarded(massive, capsys):
    source, extract = _quote_day(massive)
    assert retire.delete(massive, "quotes_v1", 1) == 0 and not source.exists()
    assert _source(massive).exists()  # the unchecked trade day is another family
    assert _integrity(massive) == 0
    assert extract.name in (massive / "tape_sha256.txt").read_text()
    extract.write_bytes(b"bad")
    assert _integrity(massive) == 1
    printed = capsys.readouterr().out
    assert "DEFECT sha256" in printed and "MOVE ASIDE" not in printed
    extract.unlink()
    assert _integrity(massive) == 1


def test_days_limits_a_delete_to_those_named(massive):
    source, _ = _quote_day(massive)
    other = quotes._key(date(2025, 12, 23))
    with (massive / "tapes/manifest.jsonl").open("a") as manifest:
        manifest.write(json.dumps({"key": other, "size": 1, "sha256": "x"}) + "\n")
    assert retire.delete(massive, "quotes_v1", 1) == 1  # the other day is held back
    assert retire.delete(massive, "quotes_v1", 1, {"2025-12-23"}) == 1 and source.exists()
    assert retire.delete(massive, "quotes_v1", 1, {str(DAY)}) == 0 and not source.exists()


@pytest.mark.parametrize("days", [["--days", ""], ["--days", "2025-12-23"]])
def test_an_empty_or_unknown_day_deletes_nothing(massive, days):
    source, _ = _quote_day(massive)
    root = str(massive.parent.parent)
    args = ["delete", "--data-root", root, "--family", "quotes_v1", "--expect", "1"]
    assert retire.main([*args, *days]) == 1 and source.exists()
    assert retire.main(args) == 0 and not source.exists()


def test_a_quote_day_waits_for_the_summary_of_its_trades(massive):
    source, _ = _quote_day(massive, signed=False)
    assert retire.delete(massive, "quotes_v1", 1) == 1 and source.exists()
    assert "not summarised" in next(iter(retire.standing(massive, "quotes_v1")[1].values()))


@pytest.mark.parametrize("damage", ["gone", "changed"])
def test_a_quote_day_stays_when_that_summary_is_gone_or_changed(massive, damage):
    source, _ = _quote_day(massive)
    path = summary.files(massive.parent.parent, str(DAY))["t"]
    path.unlink() if damage == "gone" else path.write_bytes(b"another")
    assert retire.delete(massive, "quotes_v1", 1) == 1 and source.exists()


def test_a_trade_day_summarised_without_its_quotes_stays(massive):
    retire.cut(massive, DAY)
    retire.check(massive, DAY)
    _summarise(massive)
    with (massive / "tapes/manifest.jsonl").open("a") as manifest:
        manifest.write(json.dumps({"key": quotes._key(DAY), "size": 1, "sha256": "q"}) + "\n")
    assert retire.delete(massive, "trades_v1", 1) == 1 and _source(massive).exists()


def test_a_trade_day_before_the_window_captures_needs_its_summary_only(massive, monkeypatch):
    assert retire.delete(massive, "trades_v1", 1) == 1
    _summarise(massive)
    assert retire.delete(massive, "trades_v1", 1) == 1  # a session the captures cover
    monkeypatch.setattr(retire, "WINDOWS_SINCE", date(2026, 1, 1))
    assert retire.delete(massive, "trades_v1", 1) == 0 and not _source(massive).exists()


def _alter_check(massive, key, **fields):
    path = massive / quotes.CHECKS
    lines = [json.loads(line) for line in path.read_text().splitlines()]
    path.write_text("".join(json.dumps(r | fields if r["key"] == key else r) + "\n" for r in lines))


def _ready_trade_day(massive):
    retire.cut(massive, DAY)
    retire.check(massive, DAY)
    _summarise(massive)
    assert retire.standing(massive, "trades_v1")[1] == {}


def test_a_quote_extract_changed_after_its_check_keeps_the_quote_day(massive):
    source, extract = _quote_day(massive)
    extract.write_bytes(b"other")
    assert retire.delete(massive, "quotes_v1", 1) == 1 and source.exists()


def test_a_check_of_an_earlier_version_of_a_quote_file_does_not_stand(massive):
    source, _ = _quote_day(massive)
    _alter_check(massive, quotes._key(DAY), source_sha256="old")
    assert retire.delete(massive, "quotes_v1", 1) == 1 and source.exists()


@pytest.mark.parametrize(
    "line, field",
    [("#summary", "source_sha256"), ("", "source_sha256"), ("", "extract_sha256")],
)
def test_a_trade_day_check_of_another_file_does_not_stand(massive, line, field):
    _ready_trade_day(massive)
    _alter_check(massive, KEY + line, **{field: "old"})
    assert retire.delete(massive, "trades_v1", 1) == 1 and _source(massive).exists()


def test_a_full_file_not_of_its_recorded_size_stays(massive):
    _ready_trade_day(massive)
    _source(massive).write_bytes(_source(massive).read_bytes() + b"\0")
    assert retire.delete(massive, "trades_v1", 1) == 1 and _source(massive).exists()
    assert "recorded size" in retire.standing(massive, "trades_v1")[1][KEY]


def test_a_summary_check_without_the_vendor_volume_test_does_not_stand(massive):
    _ready_trade_day(massive)
    path = massive / quotes.CHECKS
    lines = [json.loads(line) for line in path.read_text().splitlines()]
    for line in lines:
        line.pop("vendor", None)
    path.write_text("".join(json.dumps(line) + "\n" for line in lines))
    assert retire.delete(massive, "trades_v1", 1) == 1 and _source(massive).exists()


@pytest.mark.parametrize("rule", [None, 1])
def test_a_summary_checked_under_an_older_rule_does_not_stand(massive, rule):
    _ready_trade_day(massive)
    path = massive / quotes.CHECKS
    lines = [json.loads(line) for line in path.read_text().splitlines()]
    for line in lines:
        line.pop("check_rule", None)
        if rule:
            line["check_rule"] = rule
    path.write_text("".join(json.dumps(line) + "\n" for line in lines))
    assert retire.delete(massive, "trades_v1", 1) == 1 and _source(massive).exists()
