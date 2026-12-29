from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from shared.infrastructure.repositories.vector_link_repository import (
    VectorLinkRepository,
)


@pytest.mark.asyncio
# ID: 7e988f85-f6e0-4ef4-902a-f90469870de7
async def test_VectorLinkRepository():
    session = MagicMock()
    session.execute = AsyncMock(return_value=MagicMock())

    repo = VectorLinkRepository(session)

    dangling_links = [
        ("sym-1", "vec-1"),
        ("sym-2", "vec-2"),
    ]

    count = await repo.delete_dangling_links(dangling_links)

    assert count == 2
    assert session.execute.await_count == 2

    first_call = session.execute.await_args_list[0]
    assert first_call.args[1] == {"symbol_id": "sym-1", "vector_id": "vec-1"}

    second_call = session.execute.await_args_list[1]
    assert second_call.args[1] == {"symbol_id": "sym-2", "vector_id": "vec-2"}


import pytest


@pytest.mark.asyncio
# ID: a12c11c5-af08-4bbb-b666-0eb043075ae6
async def test_VectorLinkRepository_delete_dangling_links():
    session = MagicMock()
    session.execute = AsyncMock()

    repo = VectorLinkRepository(session)

    dangling_links = [
        ("symbol-1", "11111111-1111-1111-1111-111111111111"),
        ("symbol-2", "22222222-2222-2222-2222-222222222222"),
    ]

    result = await repo.delete_dangling_links(dangling_links)

    assert result == 2
    assert session.execute.await_count == 2
    session.commit.assert_not_called()
