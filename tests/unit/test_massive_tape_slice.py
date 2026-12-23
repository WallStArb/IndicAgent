from datetime import date
from types import SimpleNamespace

import pytest

from scripts.infrastructure.massive import massive_tape_slice as mod
from scripts.infrastructure.massive.massive_tape_slice import local_path, pick_last_listed, tape_key


def test_pick_last_listed_takes_the_newest_published_sessions_oldest_first():
    sessions = [date(2026, 11, d) for d in (16, 17, 18, 19, 20)]
    listed = {date(2026, 11, d) for d in (16, 17, 18, 19)}  # the 20th is not published yet
    assert pick_last_listed(sessions, listed, 2) == [date(2026, 11, 18), date(2026, 11, 19)]


def test_pick_last_listed_returns_fewer_when_few_are_published():
    assert pick_last_listed([date(2026, 11, 16)], {date(2026, 11, 16)}, 5) == [date(2026, 11, 16)]


def test_key_and_path_follow_the_bucket_layout():
    key = tape_key("quotes_v1", date(2026, 3, 9))
    assert key == "us_stocks_sip/quotes_v1/2026/03/2026-03-09.csv.gz"
    assert local_path(key).parts[-5:] == ("tapes", "quotes_v1", "2026", "03", "2026-03-09.csv.gz")


def _cfg():
    return SimpleNamespace()


def test_list_file_parses_both_etag_quote_styles(monkeypatch):
    for quoted in ("&quot;abc-12&quot;", '"abc-12"'):
        body = (
            "<ListBucketResult><Contents><Key>us_stocks_sip/trades_v1/2026/03/2026-03-09.csv.gz</Key>"
            f"<LastModified>2026-04-06T23:59:45.287Z</LastModified><ETag>{quoted}</ETag><Size>42</Size>"
            "</Contents></ListBucketResult>"
        )
        monkeypatch.setattr(
            mod, "_s3", lambda *a, _body=body.encode(), **k: SimpleNamespace(stdout=_body)
        )
        item = mod.list_file(_cfg(), "trades_v1", date(2026, 3, 9))
        assert (item.size, item.etag) == (42, "abc-12")


def test_list_file_returns_none_for_an_unpublished_day_but_raises_on_a_failed_listing(monkeypatch):
    monkeypatch.setattr(
        mod, "_s3", lambda *a, **k: SimpleNamespace(stdout=b"<ListBucketResult></ListBucketResult>")
    )
    assert mod.list_file(_cfg(), "trades_v1", date(2026, 3, 9)) is None
    monkeypatch.setattr(
        mod, "_s3", lambda *a, **k: SimpleNamespace(stdout=b"<Error><Code>403</Code></Error>")
    )
    with pytest.raises(RuntimeError):
        mod.list_file(_cfg(), "trades_v1", date(2026, 3, 9))


def test_download_retries_then_renames_a_complete_part_file(monkeypatch, tmp_path):
    monkeypatch.setattr(mod, "TAPES", tmp_path)
    monkeypatch.setattr(mod.time, "sleep", lambda _s: None)
    item = mod.TapeFile(
        tape_key("trades_v1", date(2026, 3, 9)), date(2026, 3, 9), "trades_v1", 5, "e", "t"
    )
    calls = []

    def fake_s3(cfg, suffix, extra=(), *, fail):
        assert fail  # a transfer never drops --fail
        calls.append(1)
        if len(calls) == 1:
            return SimpleNamespace(stdout=b"429")
        mod.local_path(item.key).with_name(f"{item.day}.csv.gz.{item.etag}.part").write_bytes(
            b"12345"
        )
        return SimpleNamespace(stdout=b"200")

    monkeypatch.setattr(mod, "_s3", fake_s3)
    assert mod.download(_cfg(), item, 0) == "downloaded"
    assert mod.local_path(item.key).read_bytes() == b"12345"
    assert mod.download(_cfg(), item, 0) == "present"


def _fake_list_file(published):
    def fake(cfg, family, day):
        if (family, day) not in published:
            return None
        return mod.TapeFile(tape_key(family, day), day, family, 7, "e", "t")

    return fake


def test_list_days_keeps_a_day_only_when_every_chosen_family_is_listed(monkeypatch):
    day1, day2 = date(2026, 3, 9), date(2026, 3, 10)
    published = {("trades_v1", day1), ("quotes_v1", day1), ("trades_v1", day2)}
    monkeypatch.setattr(mod, "list_file", _fake_list_file(published))
    both = mod.list_days(_cfg(), [day1, day2])
    assert list(both) == [day1] and [f.family for f in both[day1]] == ["trades_v1", "quotes_v1"]
    trades = mod.list_days(_cfg(), [day1, day2], ("trades_v1",))
    assert list(trades) == [day1, day2]
    assert [f.family for f in trades[day2]] == ["trades_v1"]


def test_parse_families_orders_dedups_and_refuses_unknown_names():
    assert mod.parse_families("quotes_v1,trades_v1,trades_v1") == ("trades_v1", "quotes_v1")
    assert mod.parse_families("trades_v1") == ("trades_v1",)
    for bad in ("", "trades_v2", "trades_v1,bars"):
        with pytest.raises(ValueError):
            mod.parse_families(bad)


def test_main_sizes_only_the_chosen_families_and_downloads_nothing_without_apply(
    monkeypatch, tmp_path, capsys
):
    day = date(2026, 3, 9)
    monkeypatch.setattr(mod, "TAPES", tmp_path)
    monkeypatch.setattr(mod.md, "S3Config", lambda **k: SimpleNamespace())
    monkeypatch.setattr(mod, "list_file", _fake_list_file({("trades_v1", day)}))
    monkeypatch.setattr(mod, "download", lambda *a, **k: pytest.fail("no download without apply"))
    assert mod.main(["--days", str(day), "--families", "trades_v1"]) == 0
    assert "1 files, 0.0 GB new" in capsys.readouterr().out
    assert mod.main(["--days", str(day)]) == 2  # both families still required by default


def test_a_restore_that_leaves_a_short_file_exits_nonzero(tmp_path, monkeypatch):
    day = date(2026, 3, 9)
    item = mod.TapeFile(tape_key("trades_v1", day), day, "trades_v1", 5, "e1", "x")
    path = tmp_path / "data/massive/tapes" / item.key.removeprefix("us_stocks_sip/")
    path.parent.mkdir(parents=True)
    path.write_bytes(b"123")
    monkeypatch.setattr(mod, "TAPES", mod.TAPES)  # main rebinds it
    monkeypatch.setattr(mod.md, "S3Config", lambda **_: None)
    monkeypatch.setattr(mod, "list_days", lambda *_: {day: [item]})
    monkeypatch.setattr(mod, "download", lambda *_: None)
    argv = ["--data-root", str(tmp_path), "--days", str(day), "--families", "trades_v1", "--apply"]
    assert mod.main(argv) == 1
