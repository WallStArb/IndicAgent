"""EDGAR FSDS raw capture: quarters, resumability, revisions, 404 end, verify. No network."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest

from scripts.infrastructure.edgar import edgar_fsds_capture as cap

Z = b"PK\x03\x04payload"


def _fetcher(published: set[str], bodies: dict[str, bytes] | None = None):
    calls: list[str] = []

    def fetch(url: str) -> cap.Response:
        calls.append(url)
        quarter = url.rsplit("/", 1)[1][:-4]
        if quarter not in published:
            return cap.Response(404, b"", "", "")
        return cap.Response(200, (bodies or {}).get(quarter, Z + quarter.encode()), "e", "lm")

    fetch.calls = calls  # type: ignore[attr-defined]
    return fetch


def test_quarters_run_from_2009q2_through_the_current_quarter() -> None:
    qs = cap.quarters((2009, 2), date(2026, 12, 4))
    assert qs[0] == "2009q2" and qs[-1] == "2026q4"
    assert qs[:4] == ["2009q2", "2009q3", "2009q4", "2010q1"]
    assert len(qs) == 71


def test_capture_stores_manifests_and_stops_at_the_first_unpublished_quarter(
    tmp_path: Path,
) -> None:
    fetch = _fetcher({"2009q2", "2009q3", "2009q4"})
    stored = cap.capture(tmp_path, fetch, 0.0, date(2010, 2, 1), sleep=lambda _s: None)
    assert stored == 3
    # 2010q1 is the quarter of today and answers 404: the run ends there
    assert fetch.calls[-1].endswith("2010q1.zip")  # type: ignore[attr-defined]
    lines = [json.loads(x) for x in (tmp_path / "manifest.jsonl").read_text().splitlines()]
    assert [r["quarter"] for r in lines] == ["2009q2", "2009q3", "2009q4"]
    assert all(r["revision"] == 0 and len(r["sha256"]) == 64 for r in lines)
    assert cap.verify(tmp_path) == 0


def test_a_rerun_fetches_only_what_is_missing(tmp_path: Path) -> None:
    cap.capture(tmp_path, _fetcher({"2009q2"}), 0.0, date(2009, 8, 1), sleep=lambda _s: None)
    fetch = _fetcher({"2009q2", "2009q3"})
    assert cap.capture(tmp_path, fetch, 0.0, date(2009, 11, 1), sleep=lambda _s: None) == 1
    assert [u.rsplit("/", 1)[1] for u in fetch.calls] == ["2009q3.zip", "2009q4.zip"]  # type: ignore[attr-defined]


def test_refresh_keeps_a_changed_copy_as_a_revision_and_ignores_an_unchanged_one(
    tmp_path: Path,
) -> None:
    cap.capture(
        tmp_path, _fetcher({"2009q2", "2009q3"}), 0.0, date(2009, 11, 1), sleep=lambda _s: None
    )
    same = cap.capture(
        tmp_path, _fetcher({"2009q2", "2009q3"}), 0.0, date(2009, 11, 1), 2, sleep=lambda _s: None
    )
    assert same == 0
    changed = _fetcher({"2009q2", "2009q3"}, {"2009q3": Z + b"restated"})
    assert cap.capture(tmp_path, changed, 0.0, date(2009, 11, 1), 2, sleep=lambda _s: None) == 1
    assert (tmp_path / "2009q3.zip").read_bytes() == Z + b"2009q3"  # the old copy stays
    assert (tmp_path / "2009q3.r1.zip").read_bytes() == Z + b"restated"
    assert cap.verify(tmp_path) == 0


def test_a_non_zip_answer_is_refused(tmp_path: Path) -> None:
    def fetch(url: str) -> cap.Response:
        return cap.Response(200, b"<html>blocked</html>", "", "")

    with pytest.raises(RuntimeError, match="not a zip"):
        cap.capture(tmp_path, fetch, 0.0, date(2009, 8, 1), sleep=lambda _s: None)
    assert not (tmp_path / "manifest.jsonl").exists()


def test_verify_finds_a_changed_a_missing_and_an_unrecorded_file(tmp_path: Path) -> None:
    cap.capture(
        tmp_path, _fetcher({"2009q2", "2009q3"}), 0.0, date(2009, 11, 1), sleep=lambda _s: None
    )
    (tmp_path / "2009q2.zip").write_bytes(b"PKtampered")
    (tmp_path / "2009q3.zip").unlink()
    (tmp_path / "2009q4.zip").write_bytes(b"PKx")
    assert cap.verify(tmp_path) == 3
    with pytest.raises(RuntimeError, match="does not match its manifest"):
        cap.capture(tmp_path, _fetcher({"2009q2"}), 0.0, date(2009, 11, 1), sleep=lambda _s: None)
