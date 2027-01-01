"""The daily tickers_active and splits capture and its refusal when stale or incomplete (todo 650)."""

from __future__ import annotations

import gzip
import json
import re
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from scripts.infrastructure.massive import massive_reference_capture as cap
from scripts.ops.bars import ops_massive_identity_check as identity
from tests.unit._source_grep_helpers import read_source

UNIT_DIR = Path(__file__).resolve().parents[2] / "production" / "systemd"
NOW = datetime(2026, 12, 28, 12, tzinfo=UTC)
FIRST = "https://api.massive.com/list?limit=2"
SECOND = "https://api.massive.com/list?cursor=2"


def _capture(root, endpoint, day, *, name=None, pages=2, last_next=None, status=200, rows=True):
    """One capture as the tool writes it: two pages, the first pointing to the second."""
    name = name or day.replace("-", "")
    manifest = cap.Manifest(root / "manifest" / f"{name}.jsonl")
    for page in range(1, pages + 1):
        body = {
            "status": "OK",
            "results": [{"ticker": f"{name}-{page}"}] if rows else [],
            "next_url": SECOND if page == 1 else last_next,
        }
        data = json.dumps(body).encode()
        path = cap.page_path(root, endpoint, name, "all", page)
        cap.write_page(path, data)
        manifest.append(
            {
                "endpoint": endpoint,
                "key": "all",
                "page": page,
                "url": FIRST if page == 1 else SECOND,
                "status": status,
                "bytes": len(data),
                "sha256": cap.sha256_bytes(data),
                "path": str(path.relative_to(root)),
                "fetched_at": f"{day}T11:00:00Z",
            }
        )


def _both(root, day, **changes):
    for endpoint in cap.FEED_ENDPOINTS:
        _capture(root, endpoint, day, **changes)


def test_a_capture_within_the_limit_passes_and_an_older_one_refuses(tmp_path):
    _both(tmp_path, "2026-12-27")
    cap.require_fresh_captures(tmp_path, NOW, 1)
    with pytest.raises(cap.CaptureError, match="tickers_active .*1 days old.*splits .*1 days old"):
        cap.require_fresh_captures(tmp_path, NOW, 0)


def test_a_capture_taken_before_the_newest_session_cannot_clear_its_file(tmp_path):
    _both(tmp_path, "2026-12-27")
    cap.require_fresh_captures(tmp_path, NOW, 1, after=date(2026, 12, 26))
    for session in (date(2026, 12, 27), date(2026, 12, 28)):
        with pytest.raises(cap.CaptureError, match="not after the newest day file"):
            cap.require_fresh_captures(tmp_path, NOW, 1, after=session)


def test_one_stale_list_refuses_whatever_the_other_is(tmp_path):
    _capture(tmp_path, "tickers_active", "2026-12-28")
    _capture(tmp_path, "splits", "2026-12-24")
    with pytest.raises(cap.CaptureError, match="splits .*4 days old"):
        cap.require_fresh_captures(tmp_path, NOW, 1)


def test_the_age_is_when_it_was_fetched_not_the_name_of_its_folder(tmp_path):
    _both(tmp_path, "2026-12-20", name="20261228")
    with pytest.raises(cap.CaptureError, match="8 days old"):
        cap.require_fresh_captures(tmp_path, NOW, 1)


@pytest.mark.parametrize(
    "broken",
    [{"pages": 1}, {"last_next": "https://api.massive.com/list?cursor=3"}, {"status": 404}]
    + [{"rows": False}],
)
def test_an_incomplete_newest_capture_refuses_and_no_older_one_stands_in(tmp_path, broken):
    _both(tmp_path, "2026-12-27")
    _capture(tmp_path, "tickers_active", "2026-12-28", **broken)
    with pytest.raises(cap.CaptureError, match="tickers_active 20261228"):
        cap.require_fresh_captures(tmp_path, NOW, 1)


def test_a_newest_capture_whose_last_page_is_full_refuses(tmp_path):
    _both(tmp_path, "2026-12-27")
    path = cap.page_path(tmp_path, "tickers_active", "20261227", "all", 2)
    data = json.dumps({"status": "OK", "results": [{"ticker": "A"}, {"ticker": "B"}]}).encode()
    cap.write_page(path, data)
    manifest = cap.Manifest(tmp_path / "manifest" / "20261227.jsonl")
    record = manifest.records["tickers_active", "all", 2]
    manifest.append(record | {"bytes": len(data), "sha256": cap.sha256_bytes(data)})
    with pytest.raises(cap.CaptureError, match="last page is full"):
        cap.require_fresh_captures(tmp_path, NOW, 1)


def test_every_refusal_status_of_the_nightly_is_alerted():
    from scripts.ops.bars import ops_massive_nightly as nightly

    source = read_source(nightly.__file__)
    emitted = set(re.findall(r'Night\(1, "(\w+)"\)', source))
    assert emitted == set(nightly.REFUSAL_STATUSES)
    rules = read_source(UNIT_DIR.parent / "alertmanager-rules.yml")
    alert = rules.split("- alert: MassiveNightlyRefused")[1].split("- alert:")[0]
    listed = re.search(r'status=~"([\w|]+)"', alert).group(1)
    # a stale map has its own alert on the gauge, which also fires when another status wins
    assert set(listed.split("|")) == set(nightly.REFUSAL_STATUSES) - {"map_stale"}
    assert 'item="map stale"' in rules.split("- alert: MassiveMapStale")[1].split("- alert:")[0]


def test_no_capture_and_a_loose_file_refuse(tmp_path):
    (tmp_path / "splits").mkdir()
    (tmp_path / "splits" / "page0000.json").write_text("{}")
    with pytest.raises(cap.CaptureError, match="no splits capture"):
        cap.newest_list_capture(tmp_path, "splits")


def test_the_listing_is_read_from_the_newest_capture_whichever_way_it_is_named(tmp_path):
    _capture(tmp_path, "tickers_active", "2026-12-19")
    _capture(tmp_path, "tickers_active", "2026-12-24", name="2026-12-24")
    assert set(identity.read_listing(tmp_path)) == {"2026-12-24-1", "2026-12-24-2"}
    page = cap.page_path(tmp_path, "tickers_active", "2026-12-24", "all", 2)
    page.write_bytes(gzip.compress(b'{"results": []}'))  # not the bytes the manifest recorded
    with pytest.raises(cap.CaptureError):
        identity.read_listing(tmp_path)


def test_the_unit_captures_both_lists_and_the_nightly_waits_for_it():
    service = (UNIT_DIR / "indicagent-massive-reference-capture.service").read_text()
    only = re.search(r"massive_reference_capture --only (\S+)$", service, re.MULTILINE)
    # the delisted list is captured for the span ends (todo 857); no load waits on it
    assert only and set(only.group(1).split(",")) == {*cap.FEED_ENDPOINTS, "tickers_delisted"}
    assert "Type=oneshot" in service
    timer = (UNIT_DIR / "indicagent-massive-reference-capture.timer").read_text()
    assert re.search(r"^OnCalendar=\*-\*-\* 11:\d\d:00 UTC$", timer, re.MULTILINE)
    nightly = (UNIT_DIR / "indicagent-massive-nightly.service").read_text()
    after = re.search(r"^After=(.*)$", nightly, re.MULTILINE).group(1).split()
    assert "indicagent-massive-reference-capture.service" in after


def test_the_age_limit_is_an_apr_key_seeded_with_the_readers_default():
    raw = read_source("production", "migrations", "704_massive_reference_capture_age_apr.sql")
    flat = re.sub(r"\s+", " ", re.sub(r"--[^\n]*", "", raw))
    key, default = identity.MAX_CAPTURE_AGE_KEY, identity.MAX_CAPTURE_AGE_DEFAULT
    assert flat.strip().startswith("BEGIN;") and flat.rstrip().endswith("COMMIT;")
    assert f"'{key}', 'int', '{default}'" in flat and f"('{key}', '{default}', 1)" in flat
    assert "[initial_estimate]" in flat and "Not an ML learning target" in flat
    assert "INSERT INTO config_history" in flat
