from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

from shared.infrastructure.knowledge_graph_service import KnowledgeGraphBuilder


# ID: f9bba07f-5b29-4992-9128-95b3f5dd26c5
def test_KnowledgeGraphBuilder(tmp_path: Path) -> None:
    src_dir = tmp_path / "src"
    src_dir.mkdir()
    sample = src_dir / "sample.py"
    sample.write_text(
        "def greet(name):\n"
        '    """Say hello."""\n'
        "    return helper(name)\n\n"
        "class Greeter:\n"
        '    """A greeter class."""\n'
        "    def run(self):\n"
        '        return greet("x")\n',
        encoding="utf-8",
    )

    builder = KnowledgeGraphBuilder(root_path=tmp_path)

    with patch.object(builder, "_scan_file_v2") as mock_scan:
        graph = builder.build()

    assert graph["metadata"]["repo_root"] == str(tmp_path.resolve())
    assert graph["metadata"]["mode"] == "STANDARD"
    assert graph["metadata"]["symbol_count"] == 0
    assert graph["symbols"] == {}
    mock_scan.assert_called_once_with("src/sample.py")


# ID: d9b68e09-1df1-4100-9b30-da8af02e31ad
def test_KnowledgeGraphBuilder_shadow_mode(tmp_path: Path) -> None:
    workspace = MagicMock()
    workspace.list_files.return_value = ["src/sample.py"]
    workspace.read_text.return_value = (
        'def greet(name):\n    """Say hello."""\n    return name\n'
    )

    builder = KnowledgeGraphBuilder(root_path=tmp_path, workspace=workspace)
    graph = builder.build()

    workspace.list_files.assert_called_once_with(directory="src", pattern="*.py")
    assert graph["metadata"]["mode"] == "SHADOW"
    assert graph["metadata"]["symbol_count"] == len(graph["symbols"])
    assert "src/sample.py::greet" in graph["symbols"]


# ID: b3b765f2-ddb3-4966-9b9a-2635f8fa7dd7
def test_KnowledgeGraphBuilder_build(tmp_path: Path) -> None:
    src_dir = tmp_path / "src"
    src_dir.mkdir(parents=True)
    sample_file = src_dir / "sample.py"
    sample_file.write_text("def foo():\n    return 1\n")

    with (
        patch.object(KnowledgeGraphBuilder, "_load_domain_map", return_value={}),
        patch.object(
            KnowledgeGraphBuilder, "_load_entry_point_patterns", return_value=[]
        ),
        patch.object(
            KnowledgeGraphBuilder,
            "_scan_file_v2",
            MagicMock(side_effect=lambda rel_path: None),
        ) as mock_scan,
    ):
        builder = KnowledgeGraphBuilder(tmp_path)
        builder.symbols = {"existing": {"name": "existing"}}
        mock_scan.reset_mock()

        result = builder.build()

    assert mock_scan.call_count == 1
    assert mock_scan.call_args[0][0] == "src/sample.py"
    assert result["metadata"]["repo_root"] == str(tmp_path.resolve())
    assert result["metadata"]["symbol_count"] == 0
    assert result["metadata"]["mode"] == "STANDARD"
    assert result["symbols"] == {}
    assert "generated_at" in result["metadata"]
