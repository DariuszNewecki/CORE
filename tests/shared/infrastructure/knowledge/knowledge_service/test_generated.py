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
