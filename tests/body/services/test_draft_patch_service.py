# tests/body/services/test_draft_patch_service.py
"""What ruff can fix safely is fixed in the patch, and nothing else (#1743, #1747).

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


# A project may even ask for unsafe fixes; a draft does not get them.
_SETTINGS = """[tool.ruff]
unsafe-fixes = true
[tool.ruff.lint]
select = ["F", "I", "RUF"]
"""


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    def git(*args: str) -> None:
        subprocess.run(["git", "-C", str(tmp_path), *args], check=True)

    git("init", "-q")
    git("config", "user.name", "t")
    git("config", "user.email", "t@localhost")
    (tmp_path / "pyproject.toml").write_text(_SETTINGS)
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


async def test_safe_fixes_are_made_and_unsafe_ones_are_not(repo: Path) -> None:
    git = GitService(repo)
    draft = "def ok(a, b, c):\n    unused = a\n    return a and b or c\n"
    patch = await build_draft_patch(
        git, {"src/logic.py": draft}, git.get_current_commit()
    )
    assert "+    return (a and b) or c" in patch  # RUF021, safe
    assert "+    unused = a" in patch  # F841, unsafe: left for the check


async def test_a_file_that_is_not_an_order_keeps_its_imports(tmp_path: Path) -> None:
    file = tmp_path / "kept.py"
    file.write_text("import os\n")
    await align_python_file(file)
    assert file.read_text() == "import os\n"
