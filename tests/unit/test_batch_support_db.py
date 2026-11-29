"""Unit tests for services/batch_support/db.py (APR loading, connect, column types)."""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

_project_root = Path(__file__).parent.parent
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))

from services.batch_support.db import connect_db_from_url, load_apr_dict_async


class TestLoadAprDictAsync:
    @pytest.mark.asyncio
    async def test_default_pattern_is_alpha_only(self) -> None:
        conn = MagicMock()
        conn.fetch = AsyncMock(return_value=[])

        await load_apr_dict_async(conn)

        args, _ = conn.fetch.call_args
        sql, params = args[0], args[1:]
        assert "config_key LIKE ANY($1::text[])" in sql
        assert params == (["alpha.%"],)

    @pytest.mark.asyncio
    async def test_extra_patterns_are_bound_as_one_array_param(self) -> None:
        conn = MagicMock()
        conn.fetch = AsyncMock(return_value=[])

        await load_apr_dict_async(conn, extra_like_patterns=["infra.ic_measure.%"])

        args, _ = conn.fetch.call_args
        sql, params = args[0], args[1:]
        assert "config_key LIKE ANY($1::text[])" in sql
        assert params == (["alpha.%", "infra.ic_measure.%"],)

    @pytest.mark.asyncio
    async def test_returns_values_decoded_by_their_schema_type(self) -> None:
        """Todo 700: the dict holds decoded values, never the raw text."""
        conn = MagicMock()
        conn.fetch = AsyncMock(
            return_value=[
                {"config_key": "alpha.ic.fdr_alpha", "config_value": "0.05", "value_type": "float"},
                {"config_key": "alpha.x.version", "config_value": "v1", "value_type": "str"},
                {"config_key": "alpha.x.on", "config_value": "false", "value_type": "bool"},
                {"config_key": "alpha.x.list", "config_value": "[1, 3]", "value_type": "json"},
            ]
        )

        result = await load_apr_dict_async(conn)

        assert result == {
            "alpha.ic.fdr_alpha": 0.05,
            "alpha.x.version": "v1",
            "alpha.x.on": False,
            "alpha.x.list": [1, 3],
        }

    @pytest.mark.asyncio
    async def test_a_value_that_does_not_parse_raises(self) -> None:
        conn = MagicMock()
        conn.fetch = AsyncMock(
            return_value=[{"config_key": "alpha.x", "config_value": "yes", "value_type": "bool"}]
        )
        with pytest.raises(ValueError):
            await load_apr_dict_async(conn)


class TestConnectDbFromUrl:
    def test_disables_autocommit(self) -> None:
        with patch("services.batch_support.db.psycopg.connect") as mock_connect:
            mock_conn = MagicMock()
            mock_connect.return_value = mock_conn

            result = connect_db_from_url("postgresql://fake")

            mock_connect.assert_called_once_with("postgresql://fake")
            assert result is mock_conn
            assert mock_conn.autocommit is False


@pytest.mark.asyncio
async def test_fetch_table_columns_reads_public_schema_names_and_types():
    from unittest.mock import AsyncMock, MagicMock

    from services.batch_support.db import _TABLE_COLUMNS_SQL, fetch_table_columns

    conn = MagicMock()
    conn.fetch = AsyncMock(
        return_value=[
            {"column_name": "symbol", "data_type": "text"},
            {"column_name": "momentum_z_fast", "data_type": "real"},
        ]
    )
    assert await fetch_table_columns(conn, "feature_vectors") == {
        "symbol": "text",
        "momentum_z_fast": "real",
    }
    conn.fetch.assert_awaited_once_with(_TABLE_COLUMNS_SQL, "feature_vectors")
    assert "table_schema = 'public'" in _TABLE_COLUMNS_SQL  # same-named internal tables excluded
