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
