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


# ID: 418ae66e-87ae-419e-9efd-d257551db06b
async def test_KnowledgeGraphAnalyzer_execute(tmp_path: Path) -> None:
    repo_root = tmp_path / "repo"
    repo_root.mkdir()

    analyzer = KnowledgeGraphAnalyzer()
    expected_component_id = analyzer.component_id
    expected_phase = analyzer.phase

    graph_data = {
        "nodes": [{"id": "n1"}],
        "edges": [],
        "metadata": {"symbol_count": 3},
    }

    # Failure path: repo_root is required (no settings fallback).
    mock_builder_cls = MagicMock()
    with patch(
        "body.analyzers.knowledge_graph_analyzer.KnowledgeGraphBuilder",
        mock_builder_cls,
    ):
        result = await analyzer.execute(repo_root=None)

    assert result.component_id == expected_component_id
    assert result.ok is False
    assert result.confidence == 0.0
    assert result.phase == expected_phase
    assert "repo_root" in result.data["error"]
    assert "must not access settings directly" in result.data["error"]
    mock_builder_cls.assert_not_called()

    # Normal path: builder is instantiated with repo_root and build() output is returned.
    mock_builder_instance = MagicMock()
    mock_builder_instance.build.return_value = graph_data
    mock_builder_cls = MagicMock(return_value=mock_builder_instance)

    with patch(
        "body.analyzers.knowledge_graph_analyzer.KnowledgeGraphBuilder",
        mock_builder_cls,
    ):
        result = await analyzer.execute(repo_root=repo_root)

    mock_builder_cls.assert_called_once_with(repo_root)
    mock_builder_instance.build.assert_called_once_with()

    assert result.component_id == expected_component_id
    assert result.ok is True
    assert result.data is graph_data
    assert result.phase == expected_phase
    assert result.confidence == 1.0
    assert result.metadata == {
        "symbol_count": 3,
        "repo_root": str(repo_root),
    }
    assert isinstance(result.duration_sec, float)
    assert result.duration_sec >= 0.0

    # Metadata symbol_count defaults to 0 when absent.
    graph_data_no_count = {"nodes": [], "edges": [], "metadata": {}}
    mock_builder_instance = MagicMock()
    mock_builder_instance.build.return_value = graph_data_no_count
    mock_builder_cls = MagicMock(return_value=mock_builder_instance)

    with patch(
        "body.analyzers.knowledge_graph_analyzer.KnowledgeGraphBuilder",
        mock_builder_cls,
    ):
        result = await analyzer.execute(repo_root=repo_root)

    assert result.ok is True
    assert result.metadata["symbol_count"] == 0
    assert result.metadata["repo_root"] == str(repo_root)
