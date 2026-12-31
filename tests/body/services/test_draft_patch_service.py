# tests/body/services/test_draft_patch_service.py
"""A draft's unused imports are gone from the patch (#1743).

A real git repository and the real tools; nothing is a stand-in.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

import body.atomic  # noqa: F401  -- body.atomic ↔ will.autonomy import order
from body.services.draft_patch_service import align_python_file, build_draft_patch
from shared.infrastructure.git_service import GitService


_DRAFT = """from __future__ import annotations

import pytest
import json
from typing import TYPE_CHECKING, Any
from pathlib import Path  # noqa: F401  -- others import it from here

if TYPE_CHECKING:
    from collections.abc import Iterator


def numbers(text: str) -> Iterator[Any]:
    # A line that says: import pytest
    yield from json.loads(text)
"""


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    def git(*args: str) -> None:
        subprocess.run(["git", "-C", str(tmp_path), *args], check=True)

    git("init", "-q")
    git("config", "user.name", "t")
    git("config", "user.email", "t@localhost")
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "other.py").write_text("import os\n")
    git("add", ".")
    git("commit", "-q", "-m", "start")
    return tmp_path


async def test_the_patch_has_only_the_imports_the_draft_uses(repo: Path) -> None:
    git = GitService(repo)
    patch = await build_draft_patch(
        git, {"src/numbers.py": _DRAFT}, git.get_current_commit()
    )
    added = [line[1:] for line in patch.splitlines() if line.startswith("+")]
    assert "import pytest" not in added
    assert "import json" in added
    assert "from typing import TYPE_CHECKING, Any" in added
    assert any(line.startswith("from pathlib import Path  # noqa") for line in added)
    assert "    # A line that says: import pytest" in added
    assert "other.py" not in patch  # only drafted files are touched


async def test_a_file_that_is_not_an_order_keeps_its_imports(tmp_path: Path) -> None:
    file = tmp_path / "kept.py"
    file.write_text("import os\n")
    await align_python_file(file)
    assert file.read_text() == "import os\n"
