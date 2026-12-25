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
