from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

from shared.infrastructure.knowledge.knowledge_service import KnowledgeGraphBuilder


# ID: 247f5c25-9291-4e49-bdbf-f8138f6b10d3
def test_KnowledgeGraphBuilder(tmp_path):
    expected_graph = {"nodes": ["a", "b"], "edges": [("a", "b")]}
    fake_builder = MagicMock()
    fake_builder.build.return_value = expected_graph

    with patch(
        "shared.infrastructure.knowledge_graph_service.KnowledgeGraphBuilder",
        return_value=fake_builder,
    ) as mock_canonical:
        wrapper = KnowledgeGraphBuilder(tmp_path)

    mock_canonical.assert_called_once_with(Path(tmp_path), workspace=None)

    result = wrapper.build()

    assert result == expected_graph
    fake_builder.build.assert_called_once_with()


# ID: cfff0324-1344-4718-b259-b651b5b30288
def test_KnowledgeGraphBuilder_build():
    from shared.infrastructure.knowledge.knowledge_service import KnowledgeGraphBuilder

    expected = {"nodes": [{"id": "a"}], "edges": []}
    mock_canonical = MagicMock()
    mock_canonical.build.return_value = expected

    with patch(
        "shared.infrastructure.knowledge_graph_service.KnowledgeGraphBuilder",
        return_value=mock_canonical,
    ):
        builder = KnowledgeGraphBuilder("/tmp/root")

    result = builder.build()

    assert result == expected
    mock_canonical.build.assert_called_once_with()


from unittest.mock import AsyncMock

from shared.infrastructure.knowledge.knowledge_service import KnowledgeService


# ID: 7bff9bd8-7200-4652-a211-8d18bc29be69
async def test_KnowledgeService():
    service = KnowledgeService(repo_path=".", workspace=None)

    mock_result = MagicMock()
    mock_result.mappings.return_value.all.return_value = [
        {
            "symbol_path": "pkg.mod.func",
            "uuid": "123e4567-e89b-12d3-a456-426614174000",
            "vector_id": 42,
            "capabilities_array": ["read", "write"],
        }
    ]
    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    service._session = session

    graph = await service.get_graph()

    session.execute.assert_awaited_once()
    assert "symbols" in graph
    assert "pkg.mod.func" in graph["symbols"]
    symbol = graph["symbols"]["pkg.mod.func"]
    assert symbol["uuid"] == "123e4567-e89b-12d3-a456-426614174000"
    assert symbol["vector_id"] == "42"
    assert symbol["capabilities"] == ["read", "write"]


import pytest


@pytest.mark.asyncio
# ID: a78da156-36b6-440a-a27c-0790624370fa
async def test_KnowledgeService_get_graph():
    mock_result = MagicMock()
    mock_result.mappings.return_value.all.return_value = [
        {
            "symbol_path": "pkg.mod.func",
            "uuid": "123",
            "vector_id": "456",
            "capabilities_array": ["read"],
        }
    ]

    mock_session = AsyncMock()
    mock_session.execute = AsyncMock(return_value=mock_result)

    service = KnowledgeService(repo_path=".", session=mock_session)

    result = await service.get_graph()

    assert "symbols" in result
    assert "pkg.mod.func" in result["symbols"]
    symbol = result["symbols"]["pkg.mod.func"]
    assert symbol["uuid"] == "123"
    assert symbol["vector_id"] == "456"
    assert symbol["capabilities"] == ["read"]
    mock_session.execute.assert_awaited_once()


# ID: 036b8041-718f-47c3-894e-b2869ec522e7
async def test_KnowledgeService_list_capabilities():
    from shared.infrastructure.knowledge.knowledge_service import KnowledgeService

    mock_result = [("alpha",), ("beta",)]
    mock_session = AsyncMock()
    mock_session.execute = AsyncMock(return_value=mock_result)

    service = KnowledgeService(repo_path=".", session=mock_session)
    capabilities = await service.list_capabilities()

    assert capabilities == ["alpha", "beta"]
    mock_session.execute.assert_awaited_once()


import pytest


@pytest.mark.asyncio
# ID: 6c945fee-083a-45c8-a045-8c1d0cc4c49f
async def test_KnowledgeService_search_capabilities():
    service = KnowledgeService(repo_path=".")
    service.list_capabilities = AsyncMock(
        return_value=["Read File", "Write File", "Execute Shell", "Search Web"]
    )

    result = await service.search_capabilities("file", limit=5)

    assert result == ["Read File", "Write File"]
    service.list_capabilities.assert_awaited_once_with()
