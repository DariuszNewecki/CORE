# tests/will/remediation/test_approved_example.py
"""How the one approved example is chosen (#1690)."""

from __future__ import annotations

from pathlib import Path

import pytest

from will.remediation.approved_example import find_example


_SERVICES = """
class GitService:
    def get_current_commit(self): ...
    def get_remote_url(self): ...


class FileService:
    def write(self, path, text): ...


class ServiceRegistry:
    def session(self): ...
"""
_CLEAN = {
    "src/will/a.py": """
from body.services import git_service


def head():
    return git_service.get_current_commit()


def commit(session):
    session.commit()
""",
    "src/will/b.py": """
from body.services import service_registry as service_registry


async def load():
    async with service_registry.session() as session:
        return session


def number(text):
    try:
        return int(text)
    except ValueError:
        return 0


def careless(text):
    try:
        return int(text)
    except Exception:
        return 0
""",
}


@pytest.fixture
def root(tmp_path: Path) -> Path:
    for name, text in {**_CLEAN, "src/body/services.py": _SERVICES}.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return tmp_path


def test_a_call_that_shares_the_violations_words(root: Path) -> None:
    source = 'def _head_commit():\n    return run(["git", "rev-parse", "HEAD"])\n'
    found = find_example(root, source, 2, "Forbidden 'run' (line 2).", _CLEAN)

    assert found is not None
    assert found.startswith("# src/will/a.py, line 6")
    assert "from body.services import git_service" in found
    assert "git_service.get_current_commit()" in found
    # session.commit() shares "commit" too, but it is a library's object.
    assert "session.commit" not in found


def test_a_forbidden_import_placed_only_in_the_message(root: Path) -> None:
    source = "import json\nfrom shared.db import get_session\n"
    message = "/some/head/commit/x.py:2 - Forbidden import: 'get_session'"
    found = find_example(root, source, None, message, _CLEAN)

    assert found is not None
    assert "service_registry.session()" in found


def test_an_except_is_shown_an_except_that_names_its_exception(root: Path) -> None:
    source = "try:\n    x = 1\nexcept Exception:\n    pass\n"
    found = find_example(root, source, 3, "bare", _CLEAN)

    assert found is not None
    assert "except ValueError" in found


def test_a_chance_likeness_is_no_example(root: Path) -> None:
    source = "from shared.config import settings\nprint(settings.QDRANT_URL)\n"
    assert find_example(root, source, 1, "Forbidden import", _CLEAN) is None


def test_no_clean_file_no_example(root: Path) -> None:
    assert find_example(root, "def commit():\n    git()\n", 2, "m", []) is None
