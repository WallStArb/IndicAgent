"""The rerun controller's connection turns the role's idle_session_timeout off for its own session
(2026-12-08: a 3 h plan left the one connection idle past 60 min and the data gate died)."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from services import corpus_rerun


def test_connect_sets_the_idle_session_timeout_off_on_an_autocommit_connection():
    conn = MagicMock()
    with patch.object(corpus_rerun.psycopg, "connect", return_value=conn) as connect:
        got = corpus_rerun._connect(SimpleNamespace(database_url="postgresql://x"))
    assert got is conn
    connect.assert_called_once_with("postgresql://x", autocommit=True)
    conn.execute.assert_called_once_with("SET idle_session_timeout = 0")
