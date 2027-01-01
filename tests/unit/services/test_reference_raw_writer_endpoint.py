"""--endpoint loads only those manifest lines (todo 650: the splits list without the captures)."""

from __future__ import annotations

import json

from services import reference_raw_writer as mod


class _Conn:
    def __init__(self) -> None:
        self.inserted: list[str] = []

    async def fetch(self, sql, *args):
        if sql == mod._INSERT_SQL:
            self.inserted += args[1]
            return [None] * len(args[1])
        return []


def _line(endpoint: str, page: int) -> str:
    return json.dumps(
        {
            "endpoint": endpoint,
            "key": "all",
            "page": page,
            "url": "https://example.invalid/x",
            "status": 200,
            "date": "Thu, 24 Dec 2026 13:38:06 GMT",
            "bytes": 1,
            "sha256": "0" * 64,
            "path": f"{endpoint}/p{page}.json",
        }
    )


async def test_only_the_named_endpoint_is_inserted(tmp_path, monkeypatch):
    manifest = tmp_path / "massive" / "reference" / "manifest" / "20261224.jsonl"
    manifest.parent.mkdir(parents=True)
    manifest.write_text(_line("overview", 1) + "\n" + _line("splits", 1) + "\n")
    monkeypatch.setattr(mod, "_REPO_ROOT", tmp_path)
    monkeypatch.setattr(mod, "_build_chunk", lambda captures: [[c.endpoint for c in captures]])
    writer = mod.ReferenceRawWriter(
        "postgresql://unused", [manifest.parents[1]], True, None, endpoints=["splits"]
    )
    conn = _Conn()

    outcome = await writer._load_manifest(conn, manifest, "massive")

    assert conn.inserted == ["splits"]
    assert outcome["inserted"] == 1
    assert writer._matched == 1


async def test_a_retried_capture_loads_its_newest_pages_once(tmp_path, monkeypatch):
    """A retry appends its pages again; the accepted files load once, and a stored page stays."""
    root = tmp_path / "massive" / "reference"
    manifest = root / "manifest" / "20261224.jsonl"
    manifest.parent.mkdir(parents=True)
    first, again = _line("tickers_active", 1), _line("tickers_active", 1).replace(
        "0" * 64, "1" * 64
    )
    lines = [first, _line("overview", 1), again, _line("tickers_active", 2)]
    manifest.write_text("\n".join(lines) + "\n")
    monkeypatch.setattr(mod, "_REPO_ROOT", tmp_path)
    built: list = []

    def build(captures):
        built.extend((c.page, c.manifest_line) for c in captures)
        return [[c.endpoint for c in captures]]

    monkeypatch.setattr(mod, "_build_chunk", build)
    pages = frozenset(root / "tickers_active" / f"p{n}.json" for n in (1, 2))
    writer = mod.ReferenceRawWriter(
        "postgresql://unused", [root], True, None, capture=mod.CaptureFiles(manifest, pages)
    )
    await writer._load_capture(_Conn(), "massive")
    assert built == [(1, 3), (2, 4)]

    class Stored(_Conn):
        async def fetch(self, sql, *args):
            if sql == mod._PAGES_SQL:
                return [
                    {"endpoint": "tickers_active", "request_key": "all", "page": n,
                     "file_sha256": "0" * 64}
                    for n in (1, 2)
                ]  # fmt: skip
            return await super().fetch(sql, *args)

    built.clear()
    conn = Stored()
    await writer._load_capture(conn, "massive")
    assert built == [] and conn.inserted == []
