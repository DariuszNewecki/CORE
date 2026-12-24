from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from shared.infrastructure.context.providers.db import DBProvider


@pytest.mark.asyncio
# ID: 147ac990-8731-4ca5-9ca5-eca5f0248815
async def test_DBProvider():
    row = MagicMock()
    row.module = "shared.infrastructure"
    row.qualname = "shared.infrastructure.DBProvider"
    row.ast_signature = "class DBProvider"
    row.intent = "Provides db symbols"
    row.id = "123"
    row.kind = "class"

    scalars_result = MagicMock()
    scalars_result.all.return_value = [row]

    execute_result = MagicMock()
    execute_result.scalars.return_value = scalars_result

    db = MagicMock()
    db.execute = AsyncMock(return_value=execute_result)

    session_ctx = MagicMock()
    session_ctx.__aenter__ = AsyncMock(return_value=db)
    session_ctx.__aexit__ = AsyncMock(return_value=None)

    session_factory = MagicMock(return_value=session_ctx)

    with patch(
        "shared.infrastructure.context.providers.db._SQLRegistry.build_module_pattern",
        return_value="%",
    ):
        provider = DBProvider(session_factory=session_factory)
        result = await provider.fetch_symbols_for_scope(
            {"include": ["shared.infrastructure"]}, max_items=5
        )

    assert len(result) == 1
    assert result[0]["name"] == "shared.infrastructure.DBProvider"
    assert result[0]["path"] == "src/shared/infrastructure.py"
    assert result[0]["item_type"] == "symbol"
    assert result[0]["source"] == "database"
    assert result[0]["metadata"]["symbol_id"] == "123"
    assert result[0]["metadata"]["kind"] == "class"
    db.execute.assert_awaited_once()


from types import SimpleNamespace

import pytest


@pytest.mark.asyncio
# ID: 6462cca3-5b9a-44be-9881-fd2fedb5d0e4
async def test_DBProvider_fetch_symbols_for_scope():
    row = SimpleNamespace(name="my_symbol", module="my.module", is_public=True)
    formatted = {"name": "my_symbol", "path": "my.module"}

    scalars_result = MagicMock()
    scalars_result.all.return_value = [row]

    execute_result = MagicMock()
    execute_result.scalars.return_value = scalars_result

    db = MagicMock()
    db.execute = AsyncMock(return_value=execute_result)

    session_ctx = MagicMock()
    session_ctx.__aenter__ = AsyncMock(return_value=db)
    session_ctx.__aexit__ = AsyncMock(return_value=False)

    session_factory = MagicMock(return_value=session_ctx)

    provider = DBProvider(session_factory=session_factory)
    provider._format_symbol_row = MagicMock(return_value=formatted)

    with patch(
        "shared.infrastructure.context.providers.db._SQLRegistry.build_module_pattern",
        return_value="my.module%",
    ) as mock_pattern:
        result = await provider.fetch_symbols_for_scope(
            {"include": ["my.module"]}, max_items=10
        )

    mock_pattern.assert_called_once_with("my.module")
    assert result == [formatted]
    db.execute.assert_awaited_once()
    session_factory.assert_called_once()
