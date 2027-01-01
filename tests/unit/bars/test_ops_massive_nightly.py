"""The Massive nightly leaf: window arithmetic, the no-op night, the quiet refusal, exit codes."""

import io
from datetime import UTC, date, datetime, timedelta

import pytest

from scripts.infrastructure.massive.massive_download import KeyEntry
from scripts.ops.bars import ops_massive_nightly as nightly
from services.ticker_entity_map_writer import InstallRefused

D = date.fromisoformat


def entry(day: str, dataset: str) -> KeyEntry:
    y, m, _ = day.split("-")
    return KeyEntry(f"us_stocks_sip/{dataset}/{y}/{m}/{day}.csv.gz", dataset, day, 10, "e")


def both(day: str) -> list[KeyEntry]:
    return [entry(day, "day_aggs_v1"), entry(day, "minute_aggs_v1")]


class Fake:
    """A vendor listing and a manifest; the production ``absent_from_manifest`` runs over them.

    ``raw`` is the newest day of each timeframe a recorded whole load holds: every archived day up to
    it is recorded, in its month. A load that exits 0 records its month, as the loader does.
    ``absent`` dates are listed but not in the manifest even though older than its newest day;
    ``fail_once`` (dataset, date) pairs fail their first download; ``dl`` fails every download."""

    def __init__(
        self,
        listed,
        archived,
        raw,
        *,
        quiet=True,
        dl=0,
        load=0,
        bad=(),
        drift=(),
        quiet_after=None,
        absent=(),
        fail_once=(),
        load_fail=(),
        archive_end="2026-10-01",
    ):
        self.listed, self.raw = listed, dict(raw)
        self.manifest = {entry(day, ds).key: {"etag": "e"} for ds, day in _iso(archived).items()}
        self.manifest |= {
            e.key: {"etag": "e"}
            for e in listed
            if D(e.date) <= archived[e.dataset] and e.date not in absent
        }
        self.quiet, self.dl, self.load_code, self.bad = quiet, dl, load, list(bad)
        self.drift_rows, self.quiet_after, self.quiet_calls = list(drift), quiet_after, 0
        self.fail_once, self.load_fail = set(fail_once), set(load_fail)
        self.held: list[str] = []
        self.owed: dict = {}
        self.written: list = []
        self.raw_fail: set = set()
        self.raw_unreadable = False
        self.raw_raise: set = set()
        self.writes, self.write_fails = 0, set()
        self.stale: str | None = None
        self.map_result = nightly.maps.MapResult()
        self.map_runs, self.log_map = 0, False
        self.stale_months: dict = {}
        self.recorded: dict = {}  # (timeframe, month) -> when its newest whole load was recorded
        self.stale_unreadable, self.clock = False, 0
        self.calls: list = []
        self.archive_end = D(archive_end)
        self.done: dict = {tf: {} for tf in self.raw}
        for tf, newest in self.raw.items():
            for day in self.archived(nightly._TIMEFRAME_DATASET[tf]):
                if newest and day <= newest:
                    self.done[tf].setdefault((day.year, day.month), set()).add(day)

    def tick(self):
        self.clock += 1
        return datetime(2026, 12, 1, tzinfo=UTC) + timedelta(minutes=self.clock)

    def record(self, tf, month):
        self.recorded[tf, month] = self.tick()

    def run(self):
        return nightly.run_night(self.steps(), apply=True)

    def archived(self, dataset):
        return {D(k.rsplit("/", 1)[1][:10]): k for k in self.manifest if f"/{dataset}/" in k}

    def steps(self) -> nightly.Steps:
        def download(dataset, window):
            self.calls.append(("download", dataset, window))
            day = window.first.isoformat()
            if self.dl or (dataset, day) in self.fail_once:
                self.fail_once.discard((dataset, day))
                return 1
            self.manifest[entry(day, dataset).key] = {"etag": "e"}  # a good download is recorded
            return 0

        def load(tf, year, month):
            self.calls.append(("load", tf, year, month))
            code = 2 if (tf, year, month) in self.load_fail else self.load_code
            if code == 0:
                days = self.archived(nightly._TIMEFRAME_DATASET[tf])
                self.done[tf][(year, month)] = {
                    d for d in days if (d.year, d.month) == (year, month)
                }
                self.record(tf, (year, month))
            return code

        def read_stale_months():
            if self.stale_unreadable:
                raise ValueError("stale_map_months.json: bad")
            return {m: dict(v) for m, v in self.stale_months.items()}

        def write_stale_months(months):
            self.stale_months = dict(months)

        def require_quiet():
            self.calls.append(("quiet",))
            self.quiet_calls += 1
            if not self.quiet or (self.quiet_after and self.quiet_calls > self.quiet_after):
                raise InstallRefused("loader running")

        def write_report(name, rows):
            self.calls.append(("write_report", name, len(rows)))
            return "report.json"

        def load_raw(year, month):
            self.calls.append(("load_raw", year, month))
            if (year, month) in self.raw_raise:
                raise RuntimeError("loader crashed")
            if (year, month) in self.raw_fail:
                return 1, 7
            return 0, 7

        def read_raw_pending():
            if self.raw_unreadable:
                raise ValueError("raw_only_pending.json: bad")
            return dict(self.owed)

        def write_raw_pending(owed):
            self.writes += 1
            if self.writes in self.write_fails:
                raise OSError("disk full")
            self.owed = dict(owed)
            self.written.append(dict(owed))

        def update_map():
            self.map_runs += 1
            if self.log_map:
                self.calls.append(("map",))
            return self.map_result

        return nightly.Steps(
            vendor_entries=lambda: self.listed,
            archived=self.archived,
            to_download=lambda es: nightly.absent_from_manifest(es, self.manifest),
            drift=lambda es: self.drift_rows,
            write_report=write_report,
            unverified=lambda es: self.bad,
            has_raw=lambda tf: self.raw[tf] is not None,
            completed=lambda tf: dict(self.done[tf]),
            archive_end=self.archive_end,
            stale_captures=lambda: self.stale,
            require_quiet=require_quiet,
            download=download,
            load=load,
            held_in_use=lambda: self.held,
            load_raw=load_raw,
            read_raw_pending=read_raw_pending,
            write_raw_pending=write_raw_pending,
            update_map=update_map,
            recorded_at=lambda tf: {m: at for (t, m), at in self.recorded.items() if t == tf},
            unspanned=lambda year, month: ["NEWCO"],
            read_stale_months=read_stale_months,
            write_stale_months=write_stale_months,
            now=self.tick,
        )


def _iso(archived):
    return {ds: day.isoformat() for ds, day in archived.items()}


ARCHIVED = {"day_aggs_v1": D("2026-11-13"), "minute_aggs_v1": D("2026-11-13")}
RAW = {"1d": D("2026-11-13"), "5m": D("2026-11-13")}


def _days(*days):
    return [D(d) for d in days]


def test_a_month_is_asked_until_a_whole_load_of_it_holds_every_archived_day():
    archived = _days("2026-12-30", "2026-12-31", "2027-02-02")
    floor = D("2026-12-01")
    assert nightly.months_to_load(archived, {}, floor) == [(2026, 12), (2027, 2)]
    december = {(2026, 12): set(archived[:2])}
    assert nightly.months_to_load(archived, december, floor) == [(2027, 2)]
    # 12-30 loaded, 12-31 not: December is still open and is asked again
    assert nightly.months_to_load(archived[:2], {(2026, 12): {archived[0]}}, floor) == [(2026, 12)]
    # a later month went first by hand: December, never recorded, is still asked
    assert nightly.months_to_load(archived, {(2027, 2): {archived[2]}}, floor) == [(2026, 12)]


def test_a_day_posted_late_into_a_closed_month_is_never_reloaded_by_the_night():
    archived = _days("2026-12-15", "2026-12-31", "2027-01-04")
    done = {(2026, 12): {archived[1]}, (2027, 1): {archived[2]}}
    assert nightly.months_to_load(archived, done, D("2026-12-01")) == []
    assert nightly.closed_months(done) == {(2026, 12)}


def test_the_night_starts_at_the_first_month_after_the_archive_end():
    assert nightly.first_nightly_day(D("2026-11-16")) == D("2026-12-01")
    assert nightly.first_nightly_day(D("2026-12-01")) == D("2026-12-01")
    assert nightly.months_to_load(_days("2026-11-30"), {}, D("2026-12-01")) == []


def test_a_current_night_is_a_loud_no_op_with_no_quiet_check(capsys):
    fake = Fake(both("2026-11-13"), ARCHIVED, RAW)
    assert nightly.run_night(fake.steps(), apply=True) == (0, "success")
    assert fake.calls == []
    assert "nothing new" in capsys.readouterr().out


def test_a_new_day_downloads_each_dataset_then_loads_1d_before_5m():
    fake = Fake(both("2026-11-13") + both("2026-11-16"), ARCHIVED, RAW)
    assert nightly.run_night(fake.steps(), apply=True) == (0, "success")
    window = nightly.Window(D("2026-11-16"), D("2026-11-16"))
    assert fake.calls == [
        ("quiet",),
        ("download", "day_aggs_v1", window),
        ("download", "minute_aggs_v1", window),
        ("quiet",),
        ("load", "1d", 2026, 11),
        ("load", "5m", 2026, 11),
        ("load_raw", 2026, 11),
    ]
    assert fake.owed == {} and fake.written[0] == {(2026, 11): None}


def test_dry_run_reports_the_fetch_and_writes_nothing(capsys):
    fake = Fake(both("2026-11-16"), ARCHIVED, RAW, drift=[{"key": "k"}])
    assert nightly.run_night(fake.steps(), apply=False) == (0, "drift")
    assert fake.calls == []
    out = capsys.readouterr().out
    assert "fetch: 2 files" in out and "dry run" in out


def test_a_failed_quiet_check_refuses_before_any_download_or_load():
    fake = Fake(both("2026-11-16"), ARCHIVED, RAW, quiet=False)
    assert nightly.run_night(fake.steps(), apply=True) == (1, "partial")
    assert fake.calls == [("quiet",)]


def test_a_failed_download_exits_1_and_loads_nothing():
    fake = Fake(both("2026-11-16"), ARCHIVED, RAW, dl=1)
    assert nightly.run_night(fake.steps(), apply=True).code == 1
    assert not [c for c in fake.calls if c[0] == "load"]


def test_an_unverified_file_is_never_loaded_even_when_the_download_exits_0():
    fake = Fake(both("2026-11-16"), ARCHIVED, RAW, bad=["some/key"])
    assert nightly.run_night(fake.steps(), apply=True).code == 1
    assert not [c for c in fake.calls if c[0] == "load"]


def test_a_failed_load_exits_1_but_still_tries_the_other_timeframe():
    fake = Fake(both("2026-11-16"), ARCHIVED, RAW, load=2)
    assert nightly.run_night(fake.steps(), apply=True).code == 1
    assert [c[1] for c in fake.calls if c[0] == "load"] == ["1d", "5m"]


def test_a_load_left_by_an_earlier_night_heals_without_a_download():
    archived = {"day_aggs_v1": D("2026-11-16"), "minute_aggs_v1": D("2026-11-16")}
    fake = Fake(both("2026-11-16"), archived, RAW)
    assert nightly.run_night(fake.steps(), apply=True).code == 0
    assert fake.calls == [
        ("quiet",),
        ("quiet",),
        ("load", "1d", 2026, 11),
        ("load", "5m", 2026, 11),
        ("load_raw", 2026, 11),
    ]


def test_an_empty_raw_refuses():
    fake = Fake(both("2026-11-16"), ARCHIVED, {"1d": None, "5m": RAW["5m"]})
    assert nightly.run_night(fake.steps(), apply=True).code == 1
    assert fake.calls == []


def test_datasets_with_different_archived_days_each_fetch_their_own_gap():
    archived = {"day_aggs_v1": D("2026-11-16"), "minute_aggs_v1": D("2026-11-13")}
    fake = Fake(both("2026-11-16") + both("2026-11-13"), archived, RAW)
    assert nightly.run_night(fake.steps(), apply=True).code == 0
    downloads = [c for c in fake.calls if c[0] == "download"]
    assert [d[1] for d in downloads] == ["minute_aggs_v1"]


def test_a_download_crossing_a_month_loads_both_months_per_timeframe():
    archived = {"day_aggs_v1": D("2026-10-30"), "minute_aggs_v1": D("2026-10-30")}
    raw = {"1d": D("2026-10-29"), "5m": D("2026-10-29")}
    fake = Fake(both("2026-10-30") + both("2026-11-02"), archived, raw)
    assert nightly.run_night(fake.steps(), apply=True).code == 0
    assert [c for c in fake.calls if c[0] == "load"] == [
        ("load", "1d", 2026, 10),
        ("load", "1d", 2026, 11),
        ("load", "5m", 2026, 10),
        ("load", "5m", 2026, 11),
    ]


def test_drift_writes_the_report_triggers_no_download_or_load_and_exits_0():
    fake = Fake(both("2026-11-13"), ARCHIVED, RAW, drift=[{"key": "a"}, {"key": "b"}])
    assert nightly.run_night(fake.steps(), apply=True) == (0, "drift")
    assert fake.calls == [("write_report", "etag_drift", 2)]


def test_drift_does_not_stop_a_new_day_from_loading_and_stays_status_drift():
    fake = Fake(both("2026-11-16"), ARCHIVED, RAW, drift=[{"key": "a"}])
    assert nightly.run_night(fake.steps(), apply=True) == (0, "drift")
    assert ("load", "1d", 2026, 11) in fake.calls and (
        "write_report",
        "etag_drift",
        1,
    ) in fake.calls


def test_a_blank_etag_exits_1_without_a_crash(capsys):
    fake = Fake(both("2026-11-16"), ARCHIVED, RAW)
    steps = fake.steps()

    def blank():
        raise nightly.md.MissingServeFieldsError("listing entry some/key has no ETag")

    steps = nightly.Steps(**{**steps.__dict__, "vendor_entries": blank})
    assert nightly.run_night(steps, apply=True) == (1, "partial")
    assert "some/key" in capsys.readouterr().out
    assert fake.calls == []


def test_the_quiet_check_is_asked_again_before_the_load_and_refuses_it():
    fake = Fake(both("2026-11-16"), ARCHIVED, RAW, quiet_after=1)  # quiet at start, not after
    assert nightly.run_night(fake.steps(), apply=True).code == 1
    assert [c[0] for c in fake.calls] == ["quiet", "download", "download", "quiet"]


def test_last_file_day_is_per_dataset():
    from src.intelligence.bars.vendor_ingress import last_file_day

    manifest = (
        b'{"key": "us_stocks_sip/day_aggs_v1/2026/11/2026-11-13.csv.gz"}\n'
        b'{"key": "us_stocks_sip/minute_aggs_v1/2026/11/2026-11-12.csv.gz"}\n'
    )
    assert last_file_day(manifest, "minute_aggs_v1") == D("2026-11-12")
    assert last_file_day(manifest) == D("2026-11-13")
    with pytest.raises(ValueError):
        last_file_day(b"", None)


def _args(tmp_path):
    import argparse

    return argparse.Namespace(
        apply=True,
        data_root=tmp_path,
        manifest_dir=tmp_path / "manifest",
        env_file=tmp_path / ".env",
        concurrency=3,
        min_free_gb=7,
        min_standby_free_gb=60,
        prometheus_url="http://unused",
    )


def test_build_steps_passes_the_download_and_load_arguments(tmp_path, monkeypatch):
    seen = {}
    monkeypatch.setattr(nightly.md, "S3Config", lambda **_: "cfg")
    monkeypatch.setattr(
        nightly.md,
        "run",
        lambda args, cfg, **kw: seen.update(dl=args, cfg=cfg, kw=kw) or 0,
    )
    monkeypatch.setattr(nightly.loader, "run", lambda args: seen.update(load=args) or 0)
    exclude = tmp_path / "excluded.txt"
    exclude.write_text("BAD  # doubt\n")
    check = nightly.identity.IdentityCheck(
        datetime(2026, 12, 28, tzinfo=UTC),
        {"BAD": "doubt"},
        {"GONE": "not listed"},
        date(2026, 12, 25),
    )
    monkeypatch.setattr(
        nightly.identity, "write_exclusions", lambda *_: (exclude, "check.json", check)
    )
    monkeypatch.setattr(nightly, "write_tier_symbols", lambda _: "tier.txt")
    steps = nightly.build_steps(_args(tmp_path))

    assert steps.download("day_aggs_v1", nightly.Window(D("2026-11-14"), D("2026-11-16"))) == 0
    dl = seen["dl"]
    assert (dl.date_from, dl.date_to) == ("2026-11-14", "2026-11-16")
    assert dl.refresh_inventory is False and (dl.concurrency, dl.min_free_gb) == (3, 7)
    assert dl.datasets == ["day_aggs_v1"]
    assert seen["cfg"] == "cfg" and seen["kw"] == {"emit_metrics": False}

    assert steps.load("5m", 2026, 12) == 0
    load = seen["load"]
    assert (load.timeframe, load.years, load.month, load.apply) == ("5m", [2026], 12, True)
    assert load.gap_list is None and load.all_tickers is False  # the newest installed map
    assert (load.symbols_file, load.exclude_file) == ("tier.txt", None)  # flagged names load raw
    assert load.identity_file == "check.json"  # so the loader records the month
    assert steps.load("1d", 2026, 12) == 0
    assert (seen["load"].all_tickers, seen["load"].symbols_file) == (True, None)
    assert steps.load("1d", 2026, 11) == 2  # holds ranked sessions before the archive end


def test_build_steps_calls_a_missing_or_stale_etag_unverified(tmp_path, monkeypatch):
    import json

    monkeypatch.setattr(nightly.md, "S3Config", lambda **_: "cfg")
    manifest_dir = tmp_path / "manifest"
    manifest_dir.mkdir()
    good, stale, absent = (
        entry(d, "day_aggs_v1") for d in ("2026-11-13", "2026-11-14", "2026-11-15")
    )
    records = [{"key": good.key, "etag": "e"}, {"key": stale.key, "etag": "old"}]
    (manifest_dir / "manifest.jsonl").write_text("\n".join(json.dumps(r) for r in records) + "\n")
    steps = nightly.build_steps(_args(tmp_path))
    assert steps.unverified([good, stale, absent]) == [stale.key, absent.key]


def test_build_steps_to_download_is_absent_keys_and_never_a_changed_etag(tmp_path, monkeypatch):
    import json

    monkeypatch.setattr(nightly.md, "S3Config", lambda **_: "cfg")
    (tmp_path / "manifest").mkdir()
    old, new = entry("2026-11-13", "day_aggs_v1"), entry("2026-11-16", "day_aggs_v1")
    mrows = [entry(d, ds) for ds in nightly._TIMEFRAME_DATASET.values() for d in ("2026-11-13",)]
    (tmp_path / "manifest" / "manifest.jsonl").write_text(
        "\n".join(json.dumps({"key": e.key, "etag": "e", "bytes": 10}) for e in mrows) + "\n"
    )
    steps = nightly.build_steps(_args(tmp_path))
    reposted = KeyEntry(old.key, old.dataset, old.date, 10, "other-etag")  # drift, not a fetch
    assert steps.to_download([reposted, new]) == [new]
    assert [r["key"] for r in steps.drift([reposted, new])] == [old.key] + [
        e.key for e in mrows if e.key != old.key
    ]


def test_a_partial_multi_day_download_is_finished_the_next_night_and_its_month_loaded():
    archived = {"day_aggs_v1": D("2026-10-30"), "minute_aggs_v1": D("2026-10-30")}
    raw = {"1d": D("2026-10-29"), "5m": D("2026-10-29")}
    listed = both("2026-10-30") + both("2026-11-02") + both("2026-11-03") + both("2026-11-04")
    fake = Fake(listed, archived, raw, fail_once={("day_aggs_v1", "2026-11-03")})
    assert nightly.run_night(fake.steps(), apply=True) == (1, "partial")  # 11-02 landed, 11-03 not
    assert not [c for c in fake.calls if c[0] == "load"]
    assert max(fake.archived("day_aggs_v1")) == D("2026-11-02")

    fake.calls.clear()
    assert nightly.run_night(fake.steps(), apply=True) == (0, "success")
    assert (
        "download",
        "day_aggs_v1",
        nightly.Window(D("2026-11-03"), D("2026-11-03")),
    ) in fake.calls
    assert [c for c in fake.calls if c[0] == "load"] == [
        ("load", "1d", 2026, 10),
        ("load", "1d", 2026, 11),
        ("load", "5m", 2026, 10),
        ("load", "5m", 2026, 11),
    ]


def test_a_late_old_key_is_fetched_not_loaded_reported_and_exits_1_while_recent_days_load():
    archived = {"day_aggs_v1": D("2026-11-13"), "minute_aggs_v1": D("2026-11-13")}
    raw = {"1d": D("2026-10-30"), "5m": D("2026-10-30")}
    # 09-15 is a hole before October (late, not loaded); 10-29 is inside the first loadable month
    listed = both("2026-09-15") + both("2026-10-29") + both("2026-11-13")
    fake = Fake(listed, archived, raw, absent={"2026-09-15", "2026-10-29"})
    assert nightly.run_night(fake.steps(), apply=True) == (1, "manual_load")
    fetched = [(c[1], c[2].first.isoformat()) for c in fake.calls if c[0] == "download"]
    assert ("day_aggs_v1", "2026-09-15") in fetched and ("minute_aggs_v1", "2026-10-29") in fetched
    assert [c for c in fake.calls if c[0] == "load"] == [
        ("load", "1d", 2026, 10),
        ("load", "1d", 2026, 11),
        ("load", "5m", 2026, 10),
        ("load", "5m", 2026, 11),
    ]
    assert ("write_report", "late_keys", 2) in fake.calls  # both datasets of 09-15, not 10-29


def test_a_late_key_is_reported_even_when_a_load_fails_and_the_night_stays_partial():
    archived = {"day_aggs_v1": D("2026-11-13"), "minute_aggs_v1": D("2026-11-13")}
    raw = {"1d": D("2026-10-30"), "5m": D("2026-10-30")}
    listed = both("2026-09-15") + both("2026-11-13")
    fake = Fake(listed, archived, raw, absent={"2026-09-15"}, load_fail={("1d", 2026, 11)})
    assert nightly.run_night(fake.steps(), apply=True) == (1, "partial")
    assert ("write_report", "late_keys", 2) in fake.calls


def test_a_late_key_is_reported_when_a_later_download_fails_after_it_landed():
    archived = {"day_aggs_v1": D("2026-11-13"), "minute_aggs_v1": D("2026-11-13")}
    raw = {"1d": D("2026-10-30"), "5m": D("2026-10-30")}
    listed = both("2026-09-15") + both("2026-11-16")
    fake = Fake(
        listed, archived, raw, absent={"2026-09-15"}, fail_once={("day_aggs_v1", "2026-11-16")}
    )
    assert nightly.run_night(fake.steps(), apply=True) == (1, "partial")
    # day_aggs 09-15 landed before day_aggs 11-16 failed: the report names it; the night stopped
    assert ("write_report", "late_keys", 1) in fake.calls


def test_a_failed_month_stops_that_timeframe_so_no_later_month_loads_before_it():
    archived = {"day_aggs_v1": D("2026-10-30"), "minute_aggs_v1": D("2026-10-30")}
    raw = {"1d": D("2026-10-29"), "5m": D("2026-10-29")}
    fake = Fake(
        both("2026-10-30") + both("2026-11-02"), archived, raw, load_fail={("1d", 2026, 10)}
    )
    assert nightly.run_night(fake.steps(), apply=True) == (1, "partial")
    assert [c for c in fake.calls if c[0] == "load"] == [
        ("load", "1d", 2026, 10),
        ("load", "5m", 2026, 10),
        ("load", "5m", 2026, 11),
    ]


def test_a_changed_etag_on_a_recorded_key_is_never_refetched():
    listed = both("2026-11-13")
    fake = Fake(listed, ARCHIVED, RAW, drift=[{"key": listed[0].key}])
    reposted = [nightly.md.KeyEntry(e.key, e.dataset, e.date, 99, "new") for e in listed]
    assert nightly.absent_from_manifest(reposted, fake.manifest) == []


def test_an_excluded_active_or_tier_name_makes_the_night_exit_1_after_loading(capsys):
    fake = Fake(both("2026-11-13") + both("2026-11-16"), ARCHIVED, RAW)
    fake.held = ["SYY"]
    assert nightly.run_night(fake.steps(), apply=True) == (1, "excluded_names")
    assert [c[1] for c in fake.calls if c[0] == "load"] == ["1d", "5m"]
    assert "SYY" in capsys.readouterr().out


def test_a_load_that_failed_part_way_is_asked_again_the_next_night():
    """The rows it left in raw say nothing: only a load that exited 0 answers for the month."""
    fake = Fake(
        both("2026-11-30") + both("2026-12-01"), ARCHIVED, RAW, load_fail={("1d", 2026, 11)}
    )
    assert nightly.run_night(fake.steps(), apply=True) == (1, "partial")
    fake.load_fail, fake.calls = set(), []
    assert nightly.run_night(fake.steps(), apply=True) == (0, "success")
    loads = [c for c in fake.calls if c[0] == "load"]
    assert loads == [("load", "1d", 2026, 11), ("load", "1d", 2026, 12)]
    fake.calls = []
    assert nightly.run_night(fake.steps(), apply=True) == (0, "success")
    assert fake.calls == []


def test_a_late_day_stays_manual_load_every_night_until_its_month_is_loaded_by_hand():
    archived = {"day_aggs_v1": D("2026-12-01"), "minute_aggs_v1": D("2026-12-01")}
    raw = {"1d": D("2026-12-01"), "5m": D("2026-12-01")}
    fake = Fake(both("2026-11-13") + both("2026-11-16") + both("2026-12-01"), archived, raw)
    fake.done["1d"][(2026, 11)] -= {D("2026-11-13")}
    for _ in range(2):
        assert nightly.run_night(fake.steps(), apply=True) == (1, "manual_load")
    assert not [c for c in fake.calls if c[0] == "load"]
    assert fake.calls.count(("write_report", "late_keys", 1)) == 2
    fake.done["1d"][(2026, 11)].add(D("2026-11-13"))
    assert nightly.run_night(fake.steps(), apply=True) == (0, "success")


def test_the_archive_end_month_without_a_recorded_load_is_named_not_loaded(capsys):
    fake = Fake(both("2026-11-13"), ARCHIVED, RAW, archive_end="2026-11-10")
    fake.done["1d"] = {}
    assert nightly.run_night(fake.steps(), apply=True) == (0, "success")
    assert fake.calls == []
    assert "by hand: 1d 2026-11" in capsys.readouterr().out


def test_a_stale_capture_refuses_every_load_after_the_files_are_fetched(capsys):
    fake = Fake(both("2026-11-16"), ARCHIVED, RAW)
    fake.stale = "splits capture is 4 days old"
    assert nightly.run_night(fake.steps(), apply=True) == (1, "stale_captures")
    assert [c[0] for c in fake.calls] == ["quiet", "download", "download"]
    assert "splits capture is 4 days old" in capsys.readouterr().out
    fake.stale, fake.calls = None, []
    assert nightly.run_night(fake.steps(), apply=True) == (0, "success")
    assert [c[1] for c in fake.calls if c[0] == "load"] == ["1d", "5m"]


def test_no_list_keeps_two_days_waiting_and_the_next_good_night_loads_both():
    """The vendor serves no list (lead ruling 2027-01-01): the freshness guard loads nothing, no
    span changes, the files stay, and the backlog needs no hand."""
    fake = Fake(both("2026-11-16"), ARCHIVED, RAW)
    fake.stale = "tickers_active was fetched before the newest session"
    fake.map_result = nightly.maps.MapResult(refused="tickers_active: no whole capture")
    assert fake.run() == (1, "stale_captures")
    fake.listed = both("2026-11-16") + both("2026-11-17")
    assert fake.run() == (1, "stale_captures")
    assert not [c for c in fake.calls if c[0] in ("load", "load_raw")] and fake.owed == {}
    waiting = {D("2026-11-16"), D("2026-11-17")}
    assert all(waiting <= set(fake.archived(ds)) for ds in ARCHIVED)
    fake.stale, fake.map_result, fake.calls = None, nightly.maps.MapResult(), []
    assert fake.run() == (0, "success")
    assert not [c for c in fake.calls if c[0] == "download"]
    assert all(waiting <= fake.done[tf][(2026, 11)] for tf in ("1d", "5m"))


def test_a_held_name_is_reported_after_its_flag_stops(monkeypatch, tmp_path):
    # holds are sticky: a name no longer flagged but still held stays out of compute (todo 857)
    seen = []

    class Conn:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def execute(self, sql, params):
            seen.append((sql, params["names"]))
            return [("BIP",)]

    monkeypatch.setattr(nightly.md, "S3Config", lambda **_: "cfg")
    monkeypatch.setattr(nightly.psycopg, "connect", lambda *a, **k: Conn())
    assert nightly.build_steps(_args(tmp_path)).held_in_use() == ["BIP"]
    ((sql, names),) = seen
    assert "bar_hold_current" in sql and names == []


@pytest.mark.parametrize(("argv", "counted"), [([], []), (["--apply"], ["success"])])
def test_only_an_applied_night_reports_a_completion(monkeypatch, tmp_path, argv, counted):
    """A dry run's "success" would clear a real refusal in MassiveNightlyRefused."""
    seen: list[str] = []
    monkeypatch.setattr(nightly, "init_otel_providers", lambda _name: None)
    monkeypatch.setattr(nightly, "setup_service_logging", lambda _path: None)
    monkeypatch.setattr(nightly, "flush_and_shutdown_metrics", lambda: None)
    monkeypatch.setattr(nightly, "build_steps", lambda _args: Fake(*CURRENT).steps())
    monkeypatch.setattr(nightly, "run_night", lambda _s, **_k: nightly.Night(0, "success"))
    monkeypatch.setattr(
        nightly.JOB_COMPLETED_TOTAL, "add", lambda _n, attrs: seen.append(attrs["status"])
    )
    assert nightly.main([*argv, "--data-root", str(tmp_path)]) == 0
    assert seen == counted


NEXT = both("2026-11-13") + both("2026-11-16")
CURRENT = (both("2026-11-13"), ARCHIVED, RAW)


def test_a_failed_raw_only_load_leaves_the_tier_recorded_and_stays_owed():
    fake = Fake(NEXT, ARCHIVED, RAW)
    fake.raw_fail = {(2026, 11)}
    night = fake.run()
    assert night == (1, "raw_only_pending")
    assert D("2026-11-16") in fake.done["5m"][2026, 11]
    assert fake.owed == {(2026, 11): 7}


def test_an_owed_month_is_retried_on_a_night_with_nothing_new_even_when_closed():
    fake = Fake(*CURRENT)
    fake.owed = {(2026, 9): 5}
    assert fake.run() == (0, "success")
    assert ("load_raw", 2026, 9) in fake.calls and fake.owed == {}


def test_an_unreadable_pending_file_fails_the_night_and_is_not_overwritten():
    fake = Fake(NEXT, ARCHIVED, RAW)
    fake.raw_unreadable = True
    assert fake.run() == (1, "raw_only_pending")
    assert fake.written == [] and ("load", "5m", 2026, 11) in fake.calls
    assert not [c for c in fake.calls if c[0] == "load_raw"]


def test_an_unreadable_pending_file_fails_a_current_night_too():
    fake = Fake(*CURRENT)
    fake.raw_unreadable = True
    assert fake.run() == (1, "raw_only_pending")


def test_a_failed_tier_load_leaves_the_month_owed_and_runs_no_raw_only_load():
    fake = Fake(NEXT, ARCHIVED, RAW, load_fail=[("5m", 2026, 11)])
    assert fake.run() == (1, "partial")
    assert fake.owed == {(2026, 11): None}
    assert not [c for c in fake.calls if c[0] == "load_raw"]


def test_another_status_does_not_hide_an_owed_month():
    fake = Fake(NEXT, ARCHIVED, RAW)
    fake.raw_fail, fake.held = {(2026, 11)}, ["BIP"]
    assert fake.run() == (1, "excluded_names")


def test_the_pending_file_round_trips_and_refuses_garbage(tmp_path):
    path = tmp_path / "raw_only_pending.json"
    assert nightly.read_raw_pending(path) == {}
    nightly.write_raw_pending(path, {(2026, 12): 9906, (2027, 1): None})
    assert nightly.read_raw_pending(path) == {(2026, 12): 9906, (2027, 1): None}
    assert list(tmp_path.iterdir()) == [path]
    for bad in ("", "[]", '{"2026-13": 1}', '{"2026-12": "x"}'):
        path.write_text(bad)
        with pytest.raises(ValueError):
            nightly.read_raw_pending(path)


def test_a_raw_only_load_passes_the_loader_a_month_list_that_records_nothing(monkeypatch, tmp_path):
    seen = {}
    check = nightly.identity.IdentityCheck(
        datetime(2026, 12, 28, tzinfo=UTC), {}, {}, D("2026-12-25")
    )
    monkeypatch.setattr(nightly.md, "S3Config", lambda **_: "cfg")
    monkeypatch.setattr(nightly.identity, "write_exclusions", lambda *_: (None, "c.json", check))
    monkeypatch.setattr(nightly, "write_raw_only_symbols", lambda *_: ("raw.txt", 9))
    monkeypatch.setattr(nightly, "standby_free_gb", lambda _url: 200.0)
    monkeypatch.setattr(nightly.loader, "run", lambda args: seen.update(load=args) or 0)
    steps = nightly.build_steps(_args(tmp_path))
    assert steps.load_raw(2026, 12) == (0, 9)
    load = seen["load"]
    assert (load.raw_only, load.identity_file, load.last_day) == (True, None, D("2026-12-25"))
    assert (load.timeframe, load.symbols_file, load.month) == ("5m", "raw.txt", 12)
    monkeypatch.setattr(nightly, "standby_free_gb", lambda _url: 20.0)
    seen.clear()
    assert steps.load_raw(2026, 12) == (2, 9) and not seen


def _gauge(monkeypatch, item="raw_only"):
    seen: dict = {}
    monkeypatch.setattr(
        nightly.JOB_PENDING_ITEMS,
        "set",
        lambda v, attrs: attrs["item"].startswith(item) and seen.update({attrs["item"]: v}),
    )
    return seen


def _main(monkeypatch, tmp_path, fake):
    monkeypatch.setattr(nightly, "init_otel_providers", lambda _name: None)
    monkeypatch.setattr(nightly, "setup_service_logging", lambda _path: None)
    monkeypatch.setattr(nightly, "flush_and_shutdown_metrics", lambda: None)
    monkeypatch.setattr(nightly, "build_steps", lambda _args: fake.steps())
    return nightly.main(["--apply", "--data-root", str(tmp_path)])


def test_a_crashing_raw_only_load_stays_owed_and_the_tier_is_recorded():
    fake = Fake(NEXT, ARCHIVED, RAW)
    fake.raw_raise = {(2026, 11)}
    assert fake.run() == (1, "raw_only_pending")
    assert fake.owed == {(2026, 11): None}
    assert D("2026-11-16") in fake.done["5m"][2026, 11]


@pytest.mark.parametrize("failing", [1, 2])  # the mark before the loads, the save after them
def test_a_failed_pending_write_stops_no_load_and_turns_the_night_red(failing):
    fake = Fake(NEXT, ARCHIVED, RAW)
    fake.write_fails = {failing}
    assert fake.run() == (1, "raw_only_pending")
    assert [c for c in fake.calls if c[0] == "load"] == [
        ("load", "1d", 2026, 11),
        ("load", "5m", 2026, 11),
    ]
    assert ("load_raw", 2026, 11) in fake.calls


def test_the_gauge_shows_an_owed_month_when_another_status_hides_it(monkeypatch, tmp_path):
    seen = _gauge(monkeypatch)
    fake = Fake(NEXT, ARCHIVED, RAW)
    fake.raw_raise, fake.held = {(2026, 11)}, ["BIP"]
    assert _main(monkeypatch, tmp_path, fake) == 1
    assert seen == {"raw_only 2026-11": 1, "raw_only unreadable": 0}


def test_the_gauge_clears_a_month_loaded_tonight_and_shows_one_on_a_refused_night(
    monkeypatch, tmp_path
):
    seen = _gauge(monkeypatch)
    fake = Fake(*CURRENT)
    fake.owed = {(2026, 11): 9}
    assert _main(monkeypatch, tmp_path, fake) == 0
    assert seen == {"raw_only 2026-11": 0, "raw_only unreadable": 0}
    fake = Fake(*CURRENT, quiet=False)
    fake.owed = {(2026, 11): 9}
    assert _main(monkeypatch, tmp_path, fake) == 1
    assert seen["raw_only 2026-11"] == 9


def test_months_loaded_while_the_file_is_unreadable_are_named(monkeypatch, tmp_path):
    seen = _gauge(monkeypatch)
    fake = Fake(NEXT, ARCHIVED, RAW)
    fake.raw_unreadable = True
    assert _main(monkeypatch, tmp_path, fake) == 1
    assert seen == {"raw_only unmarked 2026-11": 1, "raw_only unreadable": 1}


def test_a_5m_file_posted_late_into_a_closed_month_owes_that_month():
    listed = both("2026-11-13") + both("2026-11-12") + both("2026-12-01")
    through = {"1d": D("2026-12-01"), "5m": D("2026-12-01")}
    archived = {"day_aggs_v1": D("2026-12-01"), "minute_aggs_v1": D("2026-12-01")}
    fake = Fake(listed, archived, through, absent=("2026-11-12",))
    assert fake.run() == (1, "manual_load")
    assert ("load_raw", 2026, 11) in fake.calls


class _Answer:
    def __init__(self, body):
        self.body = body

    def __enter__(self):
        return io.BytesIO(self.body)

    def __exit__(self, *exc):
        return False


def test_the_standby_query_asks_for_a_recent_probe_and_reads_the_answer(monkeypatch):
    # the live answer's shape, 2027-01-01, labels replaced
    answer = (
        b'{"status":"success","data":{"resultType":"vector","result":[{"metric":'
        b'{"__name__":"standby_filesystem_avail_bytes","instance":"i","job":"j",'
        b'"mountpoint":"/","path":"/"},"value":[1798830959.792,"210130829312"]}]}}'
    )
    urls = []
    monkeypatch.setattr(
        nightly.urllib.request, "urlopen", lambda url, timeout: urls.append(url) or _Answer(answer)
    )
    assert nightly.standby_free_gb("http://p/q") == pytest.approx(210.13, abs=0.01)
    assert "standby_probe_timestamp_seconds" in urls[0]
    empty = b'{"status":"success","data":{"resultType":"vector","result":[]}}'
    monkeypatch.setattr(nightly.urllib.request, "urlopen", lambda url, timeout: _Answer(empty))
    with pytest.raises(ValueError):
        nightly.standby_free_gb("http://p/q")


def test_the_map_steps_run_after_the_download_and_before_the_loads():
    fake = Fake(both("2026-11-13") + both("2026-11-16"), ARCHIVED, RAW)
    fake.log_map = True
    assert fake.run() == (0, "success")
    kinds = [call[0] for call in fake.calls]
    assert kinds.index("map") > max(i for i, k in enumerate(kinds) if k == "download")
    assert kinds.index("map") < kinds.index("load")


def test_a_night_with_no_new_file_still_runs_the_map_steps():
    fake = Fake(both("2026-11-13"), ARCHIVED, RAW)
    assert fake.run() == (0, "success") and fake.map_runs == 1


def test_a_stale_map_fails_the_night_after_the_loads():
    fake = Fake(both("2026-11-13") + both("2026-11-16"), ARCHIVED, RAW)
    fake.map_result = nightly.maps.MapResult(refused="tickers_active: no whole capture")
    assert fake.run() == (1, "map_stale")
    assert any(call[0] == "load" for call in fake.calls)


def test_new_securities_owe_the_raw_only_load_of_recorded_open_months():
    fake = Fake(
        both("2026-12-15"),
        {"day_aggs_v1": D("2026-12-15"), "minute_aggs_v1": D("2026-12-15")},
        {"1d": D("2026-12-15"), "5m": D("2026-12-15")},
        archive_end="2026-11-16",
    )
    fake.map_result = nightly.maps.MapResult(opened=2)
    assert fake.run() == (0, "success")
    assert ("load_raw", 2026, 12) in fake.calls and fake.owed == {}


def test_the_gauge_shows_a_stale_map_and_waiting_renames(monkeypatch, tmp_path):
    seen = _gauge(monkeypatch, item="")
    fake = Fake(both("2026-11-13"), ARCHIVED, RAW)
    fake.map_result = nightly.maps.MapResult(renames=3)
    assert _main(monkeypatch, tmp_path, fake) == 0
    assert (seen["map stale"], seen["renames proposed"]) == (0, 3)


def _month_end_night(refused):
    """The night that loads November's last session, on a map that did or did not update."""
    fake = Fake(
        both("2026-11-30"),
        {"day_aggs_v1": D("2026-11-27"), "minute_aggs_v1": D("2026-11-27")},
        {"1d": D("2026-11-27"), "5m": D("2026-11-27")},
    )
    fake.map_result = nightly.maps.MapResult(refused=refused)
    return fake


def test_a_month_closed_on_a_stale_map_stays_listed_until_a_hand_load():
    fake = _month_end_night("brake")
    assert fake.run() == (1, "map_stale")
    entry_ = fake.stale_months[2026, 11]
    assert (entry_["reason"], entry_["tickers"]) == ("brake", ["NEWCO"])
    assert set(entry_["loaded"]) == {"1d", "5m"}

    fake.listed += both("2026-12-01")
    fake.map_result, fake.calls = nightly.maps.MapResult(), []
    assert fake.run() == (1, "map_stale")  # good map, December only: November is still owed
    assert (2026, 11) in fake.stale_months
    assert [c for c in fake.calls if c[0] == "load" and c[3] == 11] == []

    fake.record("1d", (2026, 11))  # a hand load of each timeframe
    assert fake.run() == (1, "map_stale") and set(fake.stale_months[2026, 11]["loaded"]) == {"5m"}
    fake.record("5m", (2026, 11))
    assert fake.run() == (0, "success") and fake.stale_months == {}


def test_a_stale_map_before_the_months_last_session_lists_nothing():
    fake = Fake(both("2026-11-13"), ARCHIVED, RAW)
    fake.map_result = nightly.maps.MapResult(refused="brake")
    assert fake.run() == (1, "map_stale") and fake.stale_months == {}


def test_an_unreadable_stale_month_file_fails_the_night_and_is_not_overwritten():
    fake = _month_end_night("")
    fake.stale_unreadable = True
    fake.stale_months = {(2026, 9): {}}
    assert fake.run() == (1, "map_stale")
    assert fake.stale_months == {(2026, 9): {}}


def test_the_stale_month_file_round_trips(tmp_path):
    months = {
        (2026, 11): {
            "reason": "brake",
            "tickers": ["A"],
            "loaded": {"1d": "2026-12-01T12:00:00+00:00"},
        }
    }
    path = tmp_path / "stale_map_months.json"
    assert nightly.read_stale_months(path) == {}
    nightly.write_stale_months(path, months)
    assert nightly.read_stale_months(path) == months
    path.write_text("[]")
    with pytest.raises(ValueError):
        nightly.read_stale_months(path)


def test_the_gauge_names_each_month_still_listed(monkeypatch, tmp_path):
    seen = _gauge(monkeypatch, item="stale_map_month")
    fake = _month_end_night("brake")
    _main(monkeypatch, tmp_path, fake)
    assert seen == {"stale_map_month 2026-11": 1, "stale_map_month unreadable": 0}
    fake.map_result = nightly.maps.MapResult()
    _main(monkeypatch, tmp_path, fake)
    fake.record("1d", (2026, 11))
    fake.record("5m", (2026, 11))
    seen.clear()
    _main(monkeypatch, tmp_path, fake)
    assert seen == {"stale_map_month 2026-11": 0, "stale_map_month unreadable": 0}


def test_a_hand_load_while_the_map_still_refuses_does_not_clear_the_month():
    fake = _month_end_night("brake")
    fake.run()
    fake.record("1d", (2026, 11))
    fake.record("5m", (2026, 11))
    assert fake.run() == (1, "map_stale")  # still refusing: those loads missed NEWCO too
    assert set(fake.stale_months[2026, 11]["loaded"]) == {"1d", "5m"}
    fake.map_result = nightly.maps.MapResult()
    assert fake.run() == (1, "map_stale")  # the map updates; the earlier loads predate it
    fake.record("1d", (2026, 11))
    fake.record("5m", (2026, 11))
    assert fake.run() == (0, "success") and fake.stale_months == {}
