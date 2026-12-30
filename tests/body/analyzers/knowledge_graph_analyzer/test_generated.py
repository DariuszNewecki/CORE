from __future__ import annotations

import asyncio
from pathlib import Path
from unittest.mock import MagicMock, patch

from body.analyzers.knowledge_graph_analyzer import KnowledgeGraphAnalyzer


# ID: 98f37644-7feb-4bfd-8b46-f746c39e70cc
def test_KnowledgeGraphAnalyzer():
    analyzer = KnowledgeGraphAnalyzer()

    # Failure case: repo_root is None -> fail fast with error result
    result_none = asyncio.run(analyzer.execute(repo_root=None))
    assert result_none.ok is False
    assert result_none.component_id == analyzer.component_id
    assert result_none.phase == analyzer.phase
    assert result_none.confidence == 0.0
    assert "repo_root" in result_none.data["error"]
    assert (
        "Body layer components must not access settings directly"
        in result_none.data["error"]
    )

    # Normal case: builder returns graph data
    graph_data = {
        "nodes": [{"id": "n1"}],
        "edges": [],
        "metadata": {"symbol_count": 2},
    }

    mock_builder = MagicMock()
    mock_builder.build.return_value = graph_data

    repo_root = Path("/tmp/some/repo")

    with patch(
        "body.analyzers.knowledge_graph_analyzer.KnowledgeGraphBuilder",
        return_value=mock_builder,
    ) as mock_builder_cls:
        result = asyncio.run(analyzer.execute(repo_root=repo_root))

    mock_builder_cls.assert_called_once_with(repo_root)
    mock_builder.build.assert_called_once_with()

    assert result.ok is True
    assert result.component_id == analyzer.component_id
    assert result.phase == analyzer.phase
    assert result.confidence == 1.0
    assert result.data == graph_data
    assert result.metadata["symbol_count"] == 2
    assert result.metadata["repo_root"] == str(repo_root)
    assert result.duration_sec >= 0.0

    # Missing metadata symbol_count defaults to 0
    mock_builder2 = MagicMock()
    mock_builder2.build.return_value = {"nodes": [], "metadata": {}}

    with patch(
        "body.analyzers.knowledge_graph_analyzer.KnowledgeGraphBuilder",
        return_value=mock_builder2,
    ):
        result2 = asyncio.run(analyzer.execute(repo_root=repo_root))

    assert result2.ok is True
    assert result2.metadata["symbol_count"] == 0
