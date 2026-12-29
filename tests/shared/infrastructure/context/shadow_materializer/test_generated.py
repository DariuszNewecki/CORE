from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

from shared.infrastructure.context.shadow_materializer import (
    materialize_workspace_for_audit,
)


# ID: 899a85e0-c9f1-44cf-8041-dd2315d8e094
def test_materialize_workspace_for_audit(tmp_path, monkeypatch):
    repo_root = tmp_path / "repo"
    repo_root.mkdir()
    (repo_root / "var" / "tmp").mkdir(parents=True)

    workspace = MagicMock()
    workspace.get_crate_content.return_value = {}

    file_handler = MagicMock()

    with (
        patch(
            "shared.infrastructure.context.shadow_materializer.PathResolver"
        ) as mock_resolver_cls,
        patch(
            "shared.infrastructure.context.shadow_materializer._materialize_top_level"
        ) as mock_top,
        patch(
            "shared.infrastructure.context.shadow_materializer._materialize_src_tree"
        ) as mock_src,
        patch(
            "shared.infrastructure.context.shadow_materializer._overlay_non_src_crate_files"
        ) as mock_overlay,
    ):
        resolver = MagicMock()
        resolver.tmp_dir = repo_root / "var" / "tmp"
        mock_resolver_cls.return_value = resolver

        with materialize_workspace_for_audit(
            workspace, repo_root, file_handler
        ) as shadow_path:
            assert isinstance(shadow_path, Path)
            assert shadow_path.exists()
            file_handler.ensure_dir.assert_called_once_with("var/tmp")
            mock_top.assert_called_once()
            mock_src.assert_called_once()
            mock_overlay.assert_called_once()

    assert not shadow_path.exists()
