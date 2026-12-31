# tests/shared/infrastructure/context/test_context_builder__law_beside_code.py
"""On live the law is kept beside the code, not inside it (#1734)."""

from __future__ import annotations

from pathlib import Path

import pytest

from shared.config import settings
from shared.infrastructure.context.builder import ContextBuilder


@pytest.mark.parametrize("beside", [True, False])
def test_law_and_code_are_read_from_where_they_are(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, beside: bool
) -> None:
    repo = tmp_path / "repo"
    law = tmp_path / "law" if beside else repo
    files = {
        law / ".intent/rules/a.yaml": "rule",
        law / ".specs/papers/b.md": "paper",
        repo / "src/c.py": "code",
    }
    for path, text in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    monkeypatch.setattr(settings, "REPO_PATH", repo)
    monkeypatch.setattr(settings, "MIND", law / ".intent")
    monkeypatch.setattr(settings, "SPECS", law / ".specs")

    builder = ContextBuilder(None, None, None, config={}, workspace=None)

    assert builder._read_source(".intent/rules/a.yaml") == "rule"
    assert builder._read_source(".specs/papers/b.md") == "paper"
    assert builder._read_source("src/c.py") == "code"
    assert builder._read_source(".intent/rules/none.yaml") is None
