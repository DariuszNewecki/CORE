# tests/shared/infrastructure/context/test_context_service__no_folder.py
"""Making a ContextService writes nothing (#1698).

The cache made its folder at once, relative to the current directory, so a
read-only working directory took the whole context away.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from body.infrastructure.storage.file_handler import FileHandler
from shared.infrastructure.context.cache import ContextCache
from shared.infrastructure.context.service import ContextService


def test_constructing_the_service_creates_no_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    service = ContextService(project_root=str(tmp_path))
    assert service.available_code("import json\n") == ""
    assert service.cache.get("missing") is None
    assert service.cache.clear_all() == 0
    assert list(tmp_path.iterdir()) == []


def test_the_first_write_creates_the_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "shared.infrastructure.context.serializers._to_repo_relative_path",
        lambda path: str(Path(path).relative_to(tmp_path)),
    )
    folder = tmp_path / "work" / "context_cache"
    cache = ContextCache(str(folder), file_handler=FileHandler(str(tmp_path)))
    assert not folder.exists()
    cache.set("key", {"evidence": []})
    assert (folder / "key.yaml").is_file()
    assert cache.get("key") == {"evidence": []}
