"""Massive final capture: unit planning, resume, guards and the mirror comparison (HTTP stubbed)."""

from __future__ import annotations

import gzip
import json
from datetime import date

import pytest

from scripts.infrastructure.massive import massive_final_capture as mfc
from scripts.infrastructure.massive import massive_reference_capture as cap
from scripts.infrastructure.massive import massive_statement_acceptance as acceptance
from scripts.infrastructure.massive.massive_reference_capture import Response, RestConfig

BASE = "https://api.massive.com"
CFG = RestConfig(MASSIVE_API_KEY="test-key")


def _ok(payload: dict) -> Response:
    return Response(200, "Thu, 26 Nov 2026 10:00:00 GMT", json.dumps(payload).encode())


class Vendor:
    """Routes URLs to canned JSON; counts calls; ``next_url`` pagination on ``/paged``."""

    def __init__(self) -> None:
        self.calls: list[str] = []
        self.status_for: dict[str, int] = {}

    def __call__(self, url: str) -> Response:
        self.calls.append(url)
        for fragment, status in self.status_for.items():
            if fragment in url:
                return Response(status, "", b'{"status":"ERROR"}')
        if "market=fx&active=true" in url:
            return _ok({"results": [{"ticker": "C:EURUSD"}, {"ticker": "C:USDJPY"}]})
        if "market=crypto&active=true" in url:
            return _ok({"results": [{"ticker": "X:BTCUSD"}]})
        if "tickers?market=" in url:
            return _ok({"results": []})
        if "/v2/reference/news" in url and "cursor=" not in url:
            return _ok({"results": [{"id": 1}], "next_url": f"{BASE}/v2/reference/news?cursor=A"})
        return _ok({"results": [{"id": 2}]})


@pytest.fixture(autouse=True)
def _quiet(monkeypatch):
    monkeypatch.setattr(mfc, "setup_service_logging", lambda *a, **k: None)
    monkeypatch.setattr(mfc, "flush_and_shutdown_metrics", lambda: None)


MIRROR_VERIFY = ("--mirror-verify", "--mirror-host", "192.0.2.10")


def _args(tmp_path, *extra: str):
    return mfc.parse_args(
        ["--data-root", str(tmp_path), "--captured-at", "20261126", "--min-free-gb", "0", *extra]
    )


def _run(tmp_path, vendor, *extra: str) -> int:
    return mfc.run(_args(tmp_path, *extra), cfg=CFG, fetch_fn=vendor, sleep=lambda s: None)


def test_month_slices_cut_at_the_capture_date():
    slices = mfc.month_slices(date(2026, 9, 1), date(2026, 11, 27))
    assert [s[0] for s in slices] == ["2026-09", "2026-10", "2026-11"]
    assert slices[-1][1:] == (date(2026, 11, 1), date(2026, 11, 27))


def test_options_units_split_expired_and_active_around_the_capture_date():
    plan = mfc.Plan(None, "20261126", date(2026, 11, 26), "20261126")  # type: ignore[arg-type]
    keys = {u.key for u in mfc.options_contract_units(plan)}
    assert "2026-11-25@expired" in keys and "2026-11-25@active" not in keys
    assert "2026-11-27@active" in keys and "2026-11-27@expired" not in keys
    assert {"2026-11-26@expired", "2026-11-26@active"} <= keys  # both on the day
    assert not any(k.startswith("2026-11-28") for k in keys)  # a Saturday


def test_unknown_family_refused(tmp_path):
    assert _run(tmp_path, Vendor(), "--only", "nope") == 2


def test_capture_resume_verify_and_summary(tmp_path):
    vendor = Vendor()
    assert _run(tmp_path, vendor, "--only", "economy,news") == 0
    root = tmp_path / "reference"
    pages = list(root.glob("*/20261126/*.json.gz"))
    assert pages and all(not p.name.endswith(".part") for p in pages)
    news_pages = sorted((root / "news" / "20261126").glob("2026-11__p*.json.gz"))
    assert len(news_pages) == 2  # next_url followed
    assert json.loads(gzip.decompress(news_pages[0].read_bytes()))["results"] == [{"id": 1}]
    summary = json.loads((root / "final_manifest" / "20261126.summary.json").read_text())
    assert summary["endpoints"]["economy_inflation"]["pages"] == 1
    assert len(summary["manifest_sha256"]) == 64
    assert not (root / "manifest").exists()  # the reference loader's glob is untouched
    first_calls = len(vendor.calls)
    assert _run(tmp_path, vendor, "--only", "economy,news") == 0
    assert len(vendor.calls) == first_calls  # resumed, nothing refetched
    assert mfc.run(_args(tmp_path, "--verify")) == 0
    pages[0].write_bytes(gzip.compress(b'{"tampered": true}'))
    assert mfc.run(_args(tmp_path, "--verify")) == 1


def test_fx_crypto_lists_feed_the_aggregate_units(tmp_path):
    vendor = Vendor()
    assert _run(tmp_path, vendor, "--only", "fx_crypto_lists,fx_crypto_aggs") == 0
    aggs = [c for c in vendor.calls if "/v2/aggs/ticker/" in c]
    assert sorted(aggs) == sorted(
        f"{BASE}/v2/aggs/ticker/{t}/range/1/day/2000-01-01/2026-11-26?limit=50000&sort=asc"
        for t in ("C:EURUSD", "C:USDJPY", "X:BTCUSD")
    )


def test_aggregates_without_saved_lists_stop_loudly(tmp_path):
    assert _run(tmp_path, Vendor(), "--only", "fx_crypto_aggs") == 2


def test_denied_endpoint_is_reported_and_others_continue(tmp_path):
    vendor = Vendor()
    vendor.status_for["/fed/v1/inflation?"] = 403
    assert _run(tmp_path, vendor, "--only", "economy") == 1
    assert list((tmp_path / "reference" / "economy_labor_market" / "20261126").glob("*.gz"))


def test_budget_stops_the_run(tmp_path):
    assert _run(tmp_path, Vendor(), "--only", "economy", "--budget-gb", "0") == 2


def test_related_companies_skip_delisted(tmp_path):
    listing = tmp_path / "reference" / "tickers_active" / "20261126"
    listing.mkdir(parents=True)
    rows = [{"ticker": "AAA"}, {"ticker": "OLD", "delisted_utc": "2020-01-02T00:00:00Z"}]
    (listing / "all__p0001.json.gz").write_bytes(
        gzip.compress(json.dumps({"results": rows}).encode())
    )
    vendor = Vendor()
    assert _run(tmp_path, vendor, "--only", "related_companies") == 0
    assert vendor.calls == [f"{BASE}/v1/related-companies/AAA"]


def test_mirror_compare_reports_missing_and_changed(tmp_path, monkeypatch, capsys):
    assert _run(tmp_path, Vendor(), "--only", "economy") == 0
    root = tmp_path / "reference"
    local = mfc.local_inventory(root, "20261126")
    assert any(p.startswith("final_manifest/") for p in local)
    monkeypatch.setattr(mfc, "remote_inventory", lambda *a, **k: dict(local))
    assert mfc.run(_args(tmp_path, *MIRROR_VERIFY)) == 0
    broken = dict(local)
    first = sorted(broken)[0]
    broken[first] += 1
    del broken[sorted(broken)[-1]]
    monkeypatch.setattr(mfc, "remote_inventory", lambda *a, **k: broken)
    assert mfc.run(_args(tmp_path, *MIRROR_VERIFY)) == 1
    assert "missing 1, size differs 1" in capsys.readouterr().out


def test_mirror_push_refuses_under_the_spare_floor(tmp_path, monkeypatch):
    assert _run(tmp_path, Vendor(), "--only", "economy") == 0
    monkeypatch.setattr(mfc, "mirror_free_gb", lambda *a: 10.0)
    assert mfc.run(_args(tmp_path, "--mirror-push", "--mirror-host", "192.0.2.10")) == 2


def test_aggregate_family_is_paced_between_requests(tmp_path):
    sleeps: list[float] = []
    args = _args(tmp_path, "--only", "fx_crypto_lists,fx_crypto_aggs", "--concurrency", "1")
    assert mfc.run(args, cfg=CFG, fetch_fn=Vendor(), sleep=sleeps.append) == 0
    paced = [s for s in sleeps if s > 12.0]  # the stub clock does not advance
    assert len(paced) == 2  # three pairs, two waits


def _page(rows: list, next_url: str | None = None) -> Response:
    payload: dict = {"status": "OK", "results": rows}
    if next_url:
        payload["next_url"] = next_url
    return _ok(payload)


class Paged:
    """A three-page whole table per path; ``next_url`` carries an apiKey the capture must drop."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    def __call__(self, url: str) -> Response:
        self.calls.append(url)
        path = url.split("?")[0]
        page = int(url.split("cursor=")[1].split("&")[0]) if "cursor=" in url else 1
        row = {"cik": "1", "period_end": f"2026-0{page}-01", "timeframe": "quarterly"}
        following = f"{path}?cursor={page + 1}&apiKey=LEAKED" if page < 3 else None
        return _page([row], following)


def _statements(tmp_path, vendor, *extra: str) -> int:
    return _run(tmp_path, vendor, "--only", "statements_all", *extra)


def test_new_families_carry_their_own_floor_and_budget():
    by_name = {f.name: f for f in mfc.FAMILIES}
    for name in mfc.FAMILY_NAMES[3:-2]:
        assert by_name[name].min_free_gb == 300 and by_name[name].budget_gb, name
    assert by_name["holdings_13f"].budget_gb == 40


def test_fetching_needs_only_and_a_refused_path_is_never_an_answer(tmp_path):
    assert _run(tmp_path, Vendor()) == 2
    vendor = Vendor()
    vendor.status_for["income-statements"] = 400
    assert _statements(tmp_path, vendor) == 1
    manifest = (tmp_path / "reference" / "final_manifest" / "20261126.jsonl").read_text()
    assert "income_statements_all" not in manifest


@pytest.mark.parametrize(
    "body", [{"status": "ERROR", "results": []}, {"status": "OK"}, {"results": []}]
)
def test_whole_table_without_rows_is_a_failure(tmp_path, body):
    assert _statements(tmp_path, lambda url: _ok(body)) == 1


def test_whole_table_pages_verify_and_a_lost_page_is_found(tmp_path):
    assert _statements(tmp_path, Paged()) == 0
    root = tmp_path / "reference"
    manifest = root / "final_manifest" / "20261126.jsonl"
    assert "LEAKED" not in manifest.read_text()
    verify = ("--only", "statements_all", "--verify")
    assert mfc.run(_args(tmp_path, *verify)) == 0
    whole = manifest.read_text().splitlines(keepends=True)
    for lost in ("__p0002", "__p0003"):  # a middle page, then the last one
        manifest.write_text("".join(line for line in whole if lost not in line))
        assert mfc.run(_args(tmp_path, *verify)) == 1
    manifest.write_text("".join(x for x in whole if "balance_sheets_all" not in x))
    assert mfc.run(_args(tmp_path, "--verify")) == 0  # nothing planned, so nothing missed
    assert mfc.run(_args(tmp_path, *verify)) == 1


@pytest.mark.parametrize("content", [None, ""])
def test_verify_and_mirror_fail_on_a_missing_or_empty_manifest(tmp_path, content):
    if content is not None:
        (tmp_path / "reference" / "final_manifest").mkdir(parents=True)
        (tmp_path / "reference" / "final_manifest" / "20261126.jsonl").write_text(content)
    assert mfc.run(_args(tmp_path, "--verify")) == 1
    assert mfc.mirror_compare(_args(tmp_path, *MIRROR_VERIFY)) == 1


def test_budget_stops_between_pages_and_names_what_is_missing(tmp_path):
    vendor = Paged()
    assert _statements(tmp_path, vendor, "--budget-gb", "0", "--concurrency", "1") == 2
    assert len(vendor.calls) < 9
    gaps = tmp_path / "reference" / "final_manifest" / "20261126.statements_all.incomplete.json"
    assert "income_statements_all/all" in json.loads(gaps.read_text())


def test_idle_capture_is_not_resumed(tmp_path):
    assert _run(tmp_path, Vendor(), "--only", "economy") == 0
    manifest = tmp_path / "reference" / "final_manifest" / "20261126.jsonl"
    old = [json.loads(x) | {"fetched_at": "2026-01-01T00:00:00Z"} for x in manifest.open()]
    manifest.write_text("".join(json.dumps(r) + "\n" for r in old))
    vendor = Vendor()
    assert _run(tmp_path, vendor, "--only", "news") == 2 and not vendor.calls


def test_sliced_families_leave_no_date_outside_the_plan():
    plan = mfc.Plan(None, "20261226", date(2026, 12, 26), "20261226")  # type: ignore[arg-type]
    index = mfc.open_month_units(mfc.SEC_INDEX, plan)
    assert index[0].endpoint.query.endswith("filing_date.lt=1993-01-01")
    assert index[-1].key == "2026-12" and "filing_date.lt" not in index[-1].endpoint.query
    holdings = mfc.holdings_13f_units(plan)
    assert [u.key for u in holdings[:2]] == ["2026-12-26", "2026-12-25"]
    assert holdings[0].endpoint.query.endswith("filing_date.gte=2026-12-26")
    assert holdings[-1].key == "head"
    assert holdings[0].endpoint.max_pages > 1000


def test_probe_writes_no_page(tmp_path, capsys):
    assert _statements(tmp_path, Paged(), "--probe") == 0
    out = capsys.readouterr().out
    assert "next_url yes" in out and "LEAKED" not in out
    assert not list((tmp_path / "reference").rglob("*.json.gz"))


def test_statement_acceptance_catches_a_dropped_page(tmp_path):
    assert _statements(tmp_path, Paged()) == 0
    root = tmp_path / "reference"
    asked = root / "manifest" / "20261224.jsonl"
    ctx_manifest = cap.Manifest(asked)
    ctx = cap.Context(CFG, root, "20261224", ctx_manifest, Paged(), lambda s: None)
    for endpoint in cap.TICKER_ENDPOINTS:
        if endpoint.name in acceptance.PER_TICKER.values():
            cap.capture_unit(cap.ticker_unit(endpoint, cap.TickerRow("AAA", None)), ctx)
    args = acceptance.parse_args(
        ["--data-root", str(tmp_path), "--captured-at", "20261126"]
        + ["--per-ticker-captured-at", "20261224"]
    )
    assert acceptance.run(args) == 0
    manifest = root / "final_manifest" / "20261126.jsonl"
    lines = manifest.read_text().splitlines(keepends=True)
    # the vendor ending pagination early: page 2 answers without next_url and page 3 never exists
    records = [json.loads(x) for x in lines]
    short = next(r for r in records if r["endpoint"] == "income_statements_all" and r["page"] == 2)
    body = json.loads(gzip.decompress((root / short["path"]).read_bytes()))
    del body["next_url"]
    raw = json.dumps(body).encode()
    cap.write_page(root / short["path"], raw)
    short.update(bytes=len(raw), sha256=cap.sha256_bytes(raw))
    kept = [r for r in records if not (r["endpoint"] == "income_statements_all" and r["page"] == 3)]
    manifest.write_text("".join(json.dumps(r) + "\n" for r in kept))
    assert acceptance.run(args) == 1
    report = json.loads(
        (root / "final_manifest/20261126.statement_acceptance.20261224.json").read_text()
    )
    assert report["income_statements_all"]["missing"] == 1
    assert report["balance_sheets_all"]["ok"]


def test_acceptance_separates_restated_from_missing():
    row = {"cik": "1", "period_end": "2026-03-31", "timeframe": "quarterly", "revenue": 1}
    other = row | {"period_end": "2026-06-30"}
    result = acceptance.compare(iter([row, row, other]), iter([row | {"revenue": 2}]))
    assert (result.restated, result.missing, result.identical) == (1, 1, 0)
    assert result.restated_fields == {"revenue": 1} and not result.ok
    assert not acceptance.compare(iter([]), iter([row])).ok


def test_resume_after_a_new_cursor_chain_refetches_the_later_pages(tmp_path):
    assert _statements(tmp_path, Paged()) == 0
    root = tmp_path / "reference"
    path = root / "final_manifest" / "20261126.jsonl"
    records = [json.loads(x) for x in path.read_text().splitlines()]
    # page 1 was refetched with another cursor and the run stopped: pages 2 and 3 are stale
    first = next(r for r in records if r["endpoint"] == "income_statements_all" and r["page"] == 1)
    body = json.loads(gzip.decompress((root / first["path"]).read_bytes()))
    body["next_url"] = body["next_url"].replace("cursor=2", "cursor=2&chain=b")
    raw = json.dumps(body).encode()
    cap.write_page(root / first["path"], raw)
    first.update(bytes=len(raw), sha256=cap.sha256_bytes(raw))
    path.write_text("".join(json.dumps(r) + "\n" for r in records))
    assert mfc.run(_args(tmp_path, "--verify")) == 1
    assert _statements(tmp_path, Paged()) == 0
    assert mfc.run(_args(tmp_path, "--only", "statements_all", "--verify")) == 0


def test_probe_picks_last_month_and_fails_on_no_rows(tmp_path, capsys):
    empty = lambda url: _ok({"results": []})  # noqa: E731
    assert _run(tmp_path, empty, "--only", "sec_index", "--probe") == 1
    out = capsys.readouterr().out
    assert "probe sec_index 2026-10" in out and "no rows" in out


def test_verify_counts_a_full_last_page_as_suspect(tmp_path, capsys):
    full = lambda url: _ok({"results": [{"a": 1}] * 1000})  # noqa: E731
    assert _run(tmp_path, full, "--only", "categories") == 0
    assert mfc.run(_args(tmp_path, "--verify")) == 0
    assert "2 units end on a full page" in capsys.readouterr().out


def test_a_partial_run_keeps_the_full_run_gap_list(tmp_path):
    gaps = tmp_path / "reference" / "final_manifest" / "20261126.sec_index.incomplete.json"
    gaps.parent.mkdir(parents=True)
    gaps.write_text("[]")
    assert _run(tmp_path, Vendor(), "--only", "sec_index", "--key-prefix", "2026-11") == 0
    assert gaps.is_file()


def test_acceptance_reads_a_moved_fiscal_label_as_a_restatement():
    row = {"cik": "1", "period_end": "2026-03-31", "timeframe": "quarterly", "fiscal_quarter": 1}
    moved = acceptance.compare(iter([row]), iter([row | {"fiscal_quarter": 2}]))
    assert moved.ok and moved.restated_fields == {"fiscal_quarter": 1}
    gone = acceptance.compare(iter([row]), iter([row | {"cik": "2"}]))
    assert gone.missing == 1 and gone.missing_by_company == {"1": 1}


def test_an_interrupted_run_does_not_return_and_names_what_is_missing(tmp_path):
    def cut(url: str) -> Response:
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):  # uncaught, so the process exits 130
        _run(tmp_path, cut, "--only", "sec_index", "--concurrency", "1")
    gaps = tmp_path / "reference" / "final_manifest" / "20261126.sec_index.incomplete.json"
    assert json.loads(gaps.read_text())


def test_verify_writes_the_units_it_misses_and_drops_the_list_once_whole(tmp_path, capsys):
    listed = tmp_path / "reference" / "final_manifest" / "20261126.sec_index.2026-1.absent.json"
    only = ("--only", "sec_index", "--key-prefix")
    assert _run(tmp_path, Vendor(), *only, "2026-11") == 0
    capsys.readouterr()
    assert _run(tmp_path, Vendor(), *only, "2026-1", "--verify") == 1
    missing = json.loads(listed.read_text())
    assert missing and not any("2026-11" in m for m in missing)
    assert str(listed) in capsys.readouterr().out
    assert _run(tmp_path, Vendor(), *only, "2026-1") == 0
    assert _run(tmp_path, Vendor(), *only, "2026-1", "--verify") == 0
    assert not listed.exists()


def test_verify_lists_every_planned_unit_when_nothing_was_captured(tmp_path):
    only = ("--only", "sec_index", "--key-prefix", "2026-1")
    (tmp_path / "reference" / "final_manifest").mkdir(parents=True)
    assert _run(tmp_path, Vendor(), *only, "--verify") == 1
    listed = tmp_path / "reference" / "final_manifest" / "20261126.sec_index.2026-1.absent.json"
    assert json.loads(listed.read_text())
