from __future__ import annotations

from pathlib import Path

from shared.infrastructure.context.providers.ast import ASTProvider


# ID: 5701aeef-aecc-4737-9449-d87b6a237e2f
def test_ASTProvider(tmp_path: Path):
    provider = ASTProvider(project_root=tmp_path)
    assert provider.root == tmp_path.resolve()
    assert isinstance(provider.root, Path)
